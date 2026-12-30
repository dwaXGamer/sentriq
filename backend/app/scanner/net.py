"""The only way scanner code may touch the network over HTTP or TLS.

Rules enforced here:
- Only hosts in the approved scope, only ports 80 and 443.
- The name is resolved once, every address must be public, and the connection goes
  to that exact address. A second DNS answer (rebinding) can never change the target.
- Redirects are never followed automatically. Each hop comes back through these checks.
- Size, time and request count are all limited.
"""
import ipaddress
import socket
import ssl
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlsplit

import httpx

from app.core.config import get_settings

NAT64 = ipaddress.ip_network("64:ff9b::/96")
NAT64_LOCAL = ipaddress.ip_network("64:ff9b:1::/48")


class ScanBlocked(Exception):
    """The destination is not allowed."""


class ScanUnreachable(Exception):
    """The destination is allowed but could not be reached."""


class NoAddress(ScanUnreachable):
    """The name certainly has no address, so there is no website here."""


class TlsInvalid(ScanUnreachable):
    """The server answered but its certificate was not trusted."""


def is_public_address(value: str) -> bool:
    try:
        ip = ipaddress.ip_address(value)
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped:
            return is_public_address(str(ip.ipv4_mapped))
        if ip.sixtofour or ip.teredo or ip in NAT64 or ip in NAT64_LOCAL or ip.is_site_local:
            return False
    return ip.is_global and not (ip.is_multicast or ip.is_reserved or ip.is_unspecified
                                 or ip.is_loopback or ip.is_link_local or ip.is_private)


def resolve_public(host: str) -> list[str]:
    try:
        infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError) as exc:
        missing = isinstance(exc, socket.gaierror) and exc.errno in (socket.EAI_NONAME, socket.EAI_NODATA)
        raise (NoAddress if missing else ScanUnreachable)(f"{host} does not resolve") from exc
    addresses = list(dict.fromkeys(i[4][0] for i in infos))
    if not addresses:
        raise ScanUnreachable(f"{host} does not resolve")
    # One private answer is enough to refuse the whole name.
    if not all(is_public_address(a) for a in addresses):
        raise ScanBlocked(f"{host} points to a private or reserved address")
    return sorted(addresses, key=lambda a: ":" in a)  # IPv4 first


@dataclass
class Page:
    url: str
    status: int
    headers: httpx.Headers
    body: bytes
    truncated: bool = False

    @property
    def text(self) -> str:
        return self.body.decode("utf-8", "replace")

    @property
    def challenged(self) -> bool:
        """A firewall answered instead of the website."""
        return self.status == 429 or any(h in self.headers for h in ("x-vercel-mitigated", "cf-mitigated"))

    @property
    def location(self) -> str | None:
        loc = self.headers.get("location")
        return urljoin(self.url, loc) if loc and 300 <= self.status < 400 else None


@dataclass
class SafeClient:
    allowed_hosts: frozenset[str]
    requests_made: int = 0
    note: Callable[[str, str], None] = lambda kind, text: None
    _pins: dict[str, list[str]] = field(default_factory=dict)

    def __post_init__(self):
        self.s = get_settings()

    def in_scope(self, url: str) -> bool:
        try:
            p = urlsplit(url)
            port = p.port
        except ValueError:
            return False
        return (p.scheme in ("http", "https") and p.hostname in self.allowed_hosts
                and p.username is None and port in (None, 443 if p.scheme == "https" else 80))

    def addresses(self, host: str) -> list[str]:
        if host not in self.allowed_hosts:
            raise ScanBlocked(f"{host} is outside the approved scope")
        if host not in self._pins:
            self._pins[host] = resolve_public(host)
        return self._pins[host]

    def _count(self):
        if self.requests_made >= self.s.scan_max_requests:
            raise ScanBlocked("Request limit for this assessment reached")
        if self.requests_made:
            time.sleep(self.s.scan_request_delay)
        self.requests_made += 1

    def get(self, url: str, max_bytes: int | None = None) -> Page:
        if not self.in_scope(url):
            raise ScanBlocked(f"{url} is outside the approved scope")
        host = urlsplit(url).hostname
        addresses = self.addresses(host)
        self._count()
        shown = url.split("?")[0][:200]  # queries can hold private values
        last: Exception | None = None
        for address in addresses[:2]:
            try:
                page = self._get_from(address, host, url, max_bytes or self.s.scan_max_bytes)
                self.note("step", f"GET {shown}: "
                                  + ("the firewall asked us to stop" if page.challenged else str(page.status)))
                return page
            except httpx.ConnectError as exc:
                if "CERTIFICATE_VERIFY_FAILED" in str(exc):
                    self.note("step", f"GET {shown}: certificate not trusted")
                    raise TlsInvalid(f"{host} has an untrusted certificate") from exc
                last = exc
            except (httpx.HTTPError, ValueError) as exc:
                last = exc
        self.note("step", f"GET {shown}: no answer")
        raise ScanUnreachable(f"{host} did not respond ({type(last).__name__})") from last

    def _get_from(self, address: str, host: str, url: str, limit: int) -> Page:
        target = httpx.URL(url).copy_with(host=address)
        deadline = time.monotonic() + self.s.scan_request_timeout * 2
        with (
            httpx.Client(trust_env=False, follow_redirects=False, timeout=self.s.scan_request_timeout) as client,
            client.stream("GET", target, headers={
                "Host": host, "User-Agent": self.s.scan_user_agent,
                "Accept": "*/*", "Accept-Encoding": "identity",
            }, extensions={"sni_hostname": host}) as r,
        ):
            body, truncated = bytearray(), False
            # iter_raw: never decompress, so a tiny reply cannot expand into a huge one.
            for chunk in r.iter_raw():
                body += chunk
                if len(body) >= limit or time.monotonic() > deadline:
                    truncated = True
                    break
            return Page(url, r.status_code, r.headers, bytes(body[:limit]), truncated)

    def get_following(self, url: str, max_hops: int = 5) -> tuple[Page, list[str], str | None]:
        """Follow in-scope redirects. Returns (last page, hops, out-of-scope destination)."""
        hops = [url]
        page = self.get(url)
        for _ in range(max_hops):
            nxt = page.location
            if not nxt:
                return page, hops, None
            if not self.in_scope(nxt):
                return page, hops, nxt
            hops.append(nxt)
            page = self.get(nxt)
        raise ScanUnreachable("Too many redirects")

    def tls_handshake(self, host: str, context: ssl.SSLContext) -> tuple[bytes, str]:
        """Return (certificate in DER form, protocol version)."""
        addresses = self.addresses(host)
        self._count()
        last: Exception | None = None
        for address in addresses[:2]:
            try:
                with (socket.create_connection((address, 443), self.s.scan_request_timeout) as raw,
                      context.wrap_socket(raw, server_hostname=host) as tls):
                    self.note("step", f"Secure handshake with {host}: {tls.version()}")
                    return tls.getpeercert(binary_form=True) or b"", tls.version() or ""
            except ssl.SSLError:
                raise
            except OSError as exc:
                last = exc
        raise ScanUnreachable(f"{host} did not answer on port 443") from last
