"""Turn whatever a customer types into one safe, canonical domain name."""
import ipaddress
import re
from urllib.parse import urlsplit

import idna

RESERVED = {"local", "localhost", "internal", "intranet", "lan", "home", "corp", "test", "example",
            "invalid", "onion", "arpa", "alt"}
LABEL = re.compile(r"^(?!-)[a-z0-9-]{1,63}(?<!-)$")


class InvalidDomain(ValueError):
    pass


def normalise_domain(raw: str) -> str:
    value = raw.strip()
    if not value or len(value) > 500 or any(c.isspace() for c in value):
        raise InvalidDomain("Enter a domain such as example.co.zw")
    try:
        parts = urlsplit(value if "://" in value else f"//{value}")
        host = parts.hostname
        port = parts.port
    except ValueError as exc:
        raise InvalidDomain("That does not look like a domain") from exc
    if not host or parts.username is not None or port not in (None, 80, 443):
        raise InvalidDomain("Enter only the domain, without a login or port")
    host = host.rstrip(".")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        raise InvalidDomain("Enter a domain name, not an IP address")
    try:
        host = idna.encode(host, uts46=True).decode("ascii").lower()
    except idna.IDNAError as exc:
        raise InvalidDomain("That domain contains characters that are not allowed") from exc
    labels = host.split(".")
    if len(labels) < 2 or len(host) > 253 or not all(LABEL.match(x) for x in labels) or labels[-1].isdigit():
        raise InvalidDomain("Enter a full domain such as example.co.zw")
    if labels[-1] in RESERVED:
        raise InvalidDomain("That is a private or reserved name, which cannot be assessed")
    return host[4:] if host.startswith("www.") and len(labels) > 2 else host
