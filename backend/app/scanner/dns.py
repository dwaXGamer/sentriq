import dns.exception
import dns.flags
import dns.resolver

from app.core.config import get_settings


class DnsUnknown(Exception):
    """The lookup failed, so we cannot say whether the record exists."""


class Dns:
    def __init__(self, note=lambda kind, text: None):
        self.note = note  # called with what was really asked and answered
        self.r = dns.resolver.Resolver(configure=False)
        self.r.nameservers = [s.strip() for s in get_settings().dns_servers.split(",") if s.strip()]
        self.r.timeout, self.r.lifetime = 3, 8
        self.r.use_edns(0, dns.flags.DO, 1232)
        self.cache: dict[tuple[str, str], list] = {}

    def query(self, name: str, kind: str) -> list:
        """Records, or [] when they definitely do not exist."""
        key = (name.lower(), kind)
        if key not in self.cache:
            try:
                self.cache[key] = list(self.r.resolve(name, kind, search=False))
                self.note("step", f"DNS {kind} {name}: {len(self.cache[key])} found")
            except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer):
                self.cache[key] = []
                self.note("step", f"DNS {kind} {name}: none")
            except (dns.exception.DNSException, ValueError) as exc:
                self.note("step", f"DNS {kind} {name}: no answer")
                raise DnsUnknown(f"{kind} lookup for {name} failed ({type(exc).__name__})") from exc
        return self.cache[key]

    def txt(self, name: str) -> list[str]:
        return [b"".join(r.strings).decode("utf-8", "replace") for r in self.query(name, "TXT")]
