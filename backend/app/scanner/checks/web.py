"""HTTPS, certificates, security headers and technology."""
import re
import ssl
from datetime import UTC, datetime

from cryptography import x509

from app.models import Confidence as C, Severity as S
from app.scanner.net import NoAddress, Page, SafeClient, ScanBlocked, ScanUnreachable, TlsInvalid
from app.scanner.types import CheckResult, Outcome as O

TLS_REF = ["https://ssl-config.mozilla.org/"]
HDR = "https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/"


def _r(domain, cid, outcome, title, why, fix="", sev=S.INFORMATIONAL, conf=C.CONFIRMED, refs=(), group=None, **ev):
    return CheckResult(cid, "website", outcome, domain, title, why, fix, sev, conf, ev, list(refs), group)


def check_tls(client: SafeClient, domain: str) -> list[CheckResult]:
    def r(*a, **k):
        return _r(domain, *a, refs=TLS_REF, group="tls", **k)

    trusted, reason, version = True, "", ""
    try:
        der, version = client.tls_handshake(domain, ssl.create_default_context())
    except ssl.SSLCertVerificationError as exc:
        trusted, reason = False, exc.verify_message
        loose = ssl.create_default_context()
        loose.check_hostname, loose.verify_mode = False, ssl.CERT_NONE  # only to read the bad certificate
        try:
            der, version = client.tls_handshake(domain, loose)
        except (ssl.SSLError, ScanUnreachable):
            der = b""
    except (ssl.SSLError, ScanUnreachable) as exc:
        return [r("https.available", O.FAIL, "HTTPS is not available",
                  "We could not make a secure connection to the website from our location. Anything visitors type "
                  "could be read or changed on the way.",
                  "Install a certificate with your hosting provider. Let's Encrypt certificates are free.", S.HIGH,
                  C.HIGH, reason=type(exc).__name__)]
    out = [r("https.available", O.PASS, "HTTPS is available", "The website accepts secure connections.",
             protocol=version)]
    cert = x509.load_der_x509_certificate(der) if der else None
    days = (cert.not_valid_after_utc - datetime.now(UTC)).days if cert else None
    info = {"expires": cert.not_valid_after_utc.date().isoformat(), "days_left": days,
            "issuer": cert.issuer.rfc4514_string()[:200]} if cert else {}
    if not trusted:
        out.append(r("cert.trusted", O.FAIL, "The certificate is not trusted",
                     "Visitors see a security warning before they reach your website.",
                     "Renew or reinstall the certificate, and make sure it covers this exact domain.", S.HIGH,
                     reason=reason, **info))
    else:
        out.append(r("cert.trusted", O.PASS, "The certificate is trusted",
                     "It is valid, matches your domain and comes from a trusted company.", **info))
        if days is not None and days <= 14:
            out.append(r("cert.expiry", O.FAIL, "The certificate expires soon",
                         f"It expires in {days} days. After that, visitors see a security warning.",
                         "Renew it now and switch on automatic renewal.", S.HIGH if days <= 3 else S.MEDIUM, **info))
        else:
            out.append(r("cert.expiry", O.PASS, "The certificate is not close to expiry", "No action needed.", **info))

    old = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    old.check_hostname, old.verify_mode = False, ssl.CERT_NONE
    try:
        old.set_ciphers("ALL:@SECLEVEL=0")
        old.minimum_version, old.maximum_version = ssl.TLSVersion.TLSv1, ssl.TLSVersion.TLSv1_1
        _, legacy = client.tls_handshake(domain, old)
        out.append(r("tls.legacy", O.FAIL, "Old TLS versions are still allowed",
                     "The server accepts TLS 1.0 or 1.1, which are retired.", "Allow only TLS 1.2 and TLS 1.3.",
                     S.MEDIUM, accepted=legacy))
    except ssl.SSLError:
        out.append(r("tls.legacy", O.PASS, "Old TLS versions are refused",
                     "The server did not accept TLS 1.0 or 1.1."))
    except (ScanUnreachable, ScanBlocked, ValueError, OSError):
        out.append(r("tls.legacy", O.UNKNOWN, "Old TLS versions could not be tested", "The connection was closed."))
    return out


def check_redirect(client: SafeClient, domain: str) -> CheckResult:
    refs = [HDR + "Location"]
    try:
        page, hops, outside = client.get_following(f"http://{domain}/")
    except TlsInvalid:
        return _r(domain, "https.redirect", O.PASS, "HTTP moves visitors to HTTPS",
                  "Plain connections are sent to the secure address.", group="https_use", refs=refs)
    except ScanUnreachable:
        return _r(domain, "https.redirect", O.NOT_APPLICABLE, "Plain HTTP does not answer",
                  "There is no insecure version of the site to redirect.", group="https_use", refs=refs)
    if (outside or page.url).startswith("https://"):
        return _r(domain, "https.redirect", O.PASS, "HTTP moves visitors to HTTPS",
                  "Plain connections are sent to the secure address.", group="https_use", refs=refs, path=hops)
    return _r(domain, "https.redirect", O.FAIL, "The site works without encryption",
              "Visitors who use the http:// address stay on an insecure connection.",
              "Redirect all http:// addresses to https:// in your hosting settings.", S.MEDIUM,
              group="https_use", refs=refs, path=hops)


def check_headers(domain: str, page: Page) -> list[CheckResult]:
    h, out = page.headers, []
    html = "html" in h.get("content-type", "")
    csp = h.get("content-security-policy", "")

    def add(cid, ok, name, good, bad, why, fix, sev, applicable=True, **ev):
        o = O.NOT_APPLICABLE if not applicable else O.PASS if ok else O.FAIL
        out.append(_r(domain, cid, o, good if ok or not applicable else bad, why, "" if ok else fix, sev,
                      refs=[HDR + name], page=page.url, **ev))

    m = re.search(r"max-age\s*=\s*\"?(\d+)", h.get("strict-transport-security", ""), re.I)
    add("header.hsts", bool(m and int(m[1]) >= 15_552_000), "Strict-Transport-Security", "HSTS is on",
        "HSTS is missing or too short", "HSTS tells browsers to always use the secure version of your site.",
        "Send Strict-Transport-Security: max-age=31536000 once every page works on HTTPS.", S.LOW,
        page.url.startswith("https://"), value=h.get("strict-transport-security"))
    add("header.csp", bool(csp), "Content-Security-Policy", "Content Security Policy found",
        "No Content Security Policy", "This header limits which scripts can run, which reduces the damage of an "
        "injected script. It matters most on sites with logins or forms.",
        "Start with Content-Security-Policy-Report-Only, fix what it reports, then enforce it.", S.LOW, html)
    framed = "frame-ancestors" in csp.lower() or h.get("x-frame-options", "").upper() in ("DENY", "SAMEORIGIN")
    add("header.frame", framed, "X-Frame-Options", "The site cannot be framed by others",
        "Other sites can place yours in a frame", "A hidden frame can trick your visitors into clicking things they "
        "did not mean to.", "Send Content-Security-Policy: frame-ancestors 'self'.", S.LOW, html)
    add("header.nosniff", h.get("x-content-type-options", "").lower() == "nosniff", "X-Content-Type-Options",
        "File type guessing is off", "File type guessing is on",
        "Browsers may treat an uploaded file as a script.", "Send X-Content-Type-Options: nosniff.", S.LOW)
    add("header.referrer", bool(h.get("referrer-policy")), "Referrer-Policy", "Referrer policy is set",
        "No referrer policy", "Modern browsers already use a safe default, so this is a small improvement.",
        "Send Referrer-Policy: strict-origin-when-cross-origin.", S.INFORMATIONAL, html)
    add("header.permissions", bool(h.get("permissions-policy")), "Permissions-Policy", "Permissions policy is set",
        "No permissions policy", "This header can switch off browser features your site does not use, such as the "
        "camera.", "Send Permissions-Policy: camera=(), microphone=(), geolocation=().", S.INFORMATIONAL, html)
    return out


def identify(domain: str, page: Page) -> CheckResult:
    """Inferred from public clues. Never linked to a CVE as a confirmed problem."""
    found: dict[str, dict] = {}

    def add(name, version=None, confidence="HIGH", source=""):
        found.setdefault(name, {"version": version, "confidence": confidence, "source": source})

    for header in ("server", "x-powered-by"):
        for name, version in re.findall(r"([A-Za-z][\w.+-]*)(?:/([\d][\w.]*))?", page.headers.get(header, "")[:200]):
            add(name, version or None, "HIGH", f"{header} header")
    html = page.text
    for tag in re.findall(r"<meta[^>]{0,300}>", html, re.I):
        if re.search(r"name=[\"']generator[\"']", tag, re.I) and (m := re.search(r"content=[\"']([^\"']{1,80})", tag, re.I)):
            name, _, version = m[1].partition(" ")
            add(name, version if re.match(r"\d", version) else None, "HIGH", "generator tag")
    for name, pattern in {"WordPress": r"/wp-(?:content|includes)/", "Next.js": r"/_next/static/",
                          "Shopify": r"cdn\.shopify\.com", "Wix": r"static\.wixstatic\.com",
                          "Joomla": r"/media/jui/|/components/com_", "Drupal": r"/sites/default/files/"}.items():
        if re.search(pattern, html):
            add(name, None, "MEDIUM", "page source")
    versions = {k: v["version"] for k, v in found.items() if v["version"]}
    if versions:
        return _r(domain, "tech.version", O.FAIL, "Software versions are visible",
                  "Showing exact versions helps attackers look up known problems. This alone does not mean the "
                  "software is vulnerable.", "Hide version numbers, and keep the software up to date.", S.LOW, C.HIGH,
                  technologies=found)
    return _r(domain, "tech.version", O.PASS, "No software versions shown",
              "We did not see exact version numbers on the home page.", conf=C.MEDIUM, technologies=found)


def run(client: SafeClient, domain: str) -> tuple[list[CheckResult], Page | None]:
    for host in (domain, f"www.{domain}"):
        try:
            client.addresses(host)
            domain = host
            break
        except NoAddress:
            continue
        except ScanUnreachable as exc:
            return [_r(domain, "website.reachable", O.UNKNOWN, "The website's address could not be looked up",
                       str(exc))], None
    else:
        return [_r(domain, "website.none", O.NOT_APPLICABLE, "No website on this domain",
                   "The domain has no web address, so website checks do not apply.")], None
    out = check_tls(client, domain)
    out.append(check_redirect(client, domain))
    page = None
    for scheme in ("https", "http"):
        try:
            page, _, outside = client.get_following(f"{scheme}://{domain}/")
        except ScanUnreachable:
            continue
        if outside:
            out.append(_r(domain, "website.scope", O.NOT_APPLICABLE, "The website lives on another domain",
                          "This domain sends visitors to an address outside the verified scope, which we did not "
                          "assess. Verify that domain to include it.", destination=outside[:200]))
            return out, None
        break
    if page is None:
        out.append(_r(domain, "website.reachable", O.UNKNOWN, "The home page could not be read",
                      "Header and content checks were skipped."))
        return out, None
    if page.challenged:
        out.append(_r(domain, "website.reachable", O.UNKNOWN, "The website's firewall stopped our check",
                      "This is not a problem with your site. Its protection asked for a browser check, so we stopped. "
                      "Try again later, or ask your web developer to allow SentriqScanner.", status=page.status))
        return out, None
    if page.status >= 400:
        out.append(_r(domain, "website.reachable", O.UNKNOWN, "The home page returned an error",
                      "Header and content checks were skipped because an error or block page is not your real site.",
                      status=page.status))
        return out, None
    return out + check_headers(domain, page) + [identify(domain, page)], page
