"""A short, fixed list of harmless GET requests for files that should not be public.

Each match needs proof in the content, not just a 200 reply. Contents are never stored.
"""
import re
import secrets
from urllib.parse import urlsplit

from app.models import Confidence as C, Severity as S
from app.scanner.net import Page, SafeClient, ScanBlocked, ScanUnreachable
from app.scanner.types import CheckResult, Outcome as O

REFS = ["https://owasp.org/Top10/A05_2021-Security_Misconfiguration/"]
ENV_LINE = re.compile(rb"^[A-Z][A-Z0-9_]{2,}=", re.M)


def _not_html(p: Page) -> bool:
    return b"<html" not in p.body[:2000].lower() and b"<!doctype" not in p.body[:2000].lower()


FILES = [
    ("env", ["/.env"], S.CRITICAL, "A settings file with secrets is public",
     "Files like this usually hold database passwords and keys.",
     "Remove it from the public folder, then change every password and key inside it.",
     lambda p: _not_html(p) and len(ENV_LINE.findall(p.body)) >= 2),
    ("git", ["/.git/HEAD"], S.HIGH, "The code history folder is public",
     "Your source code, and any secrets once saved in it, may be downloadable.",
     "Block access to /.git and remove the folder from the server.",
     lambda p: bool(re.match(rb"(ref: refs/|[0-9a-f]{40}\s*$)", p.body))),
    ("config_backup", ["/wp-config.php.bak", "/wp-config.php~", "/config.php.bak"], S.CRITICAL,
     "A backup of a configuration file is public", "It may show your database password.",
     "Delete the backup file and change the database password.",
     lambda p: _not_html(p) and b"<?php" in p.body[:500]),
    ("backup", ["/backup.zip", "/backup.sql", "/database.sql", "/site.zip"], S.CRITICAL,
     "A backup file is public", "It may contain your whole website or customer database.",
     "Move backups out of the public folder.",
     lambda p: p.body[:4] == b"PK\x03\x04" or bool(re.search(rb"CREATE TABLE|INSERT INTO|-- MySQL dump|PostgreSQL "
                                                              rb"database dump", p.body[:4096])) and _not_html(p)),
    ("phpinfo", ["/phpinfo.php", "/info.php"], S.MEDIUM, "A PHP information page is public",
     "It shows detailed server settings that help an attacker.", "Delete the file.",
     lambda p: b"phpinfo()" in p.body and b"PHP Version" in p.body),
    ("server_status", ["/server-status"], S.MEDIUM, "The server status page is public",
     "It shows live visitor addresses and requested pages.", "Limit /server-status to the server itself.",
     lambda p: b"Apache Server Status" in p.body),
    ("listing", ["/uploads/", "/backup/", "/files/", "/wp-content/uploads/"], S.MEDIUM,
     "A folder shows its full list of files", "Anyone can browse and download what is inside.",
     "Turn off directory listing in your hosting settings.",
     lambda p: bool(re.search(rb"<title>\s*(Index of /|Directory listing for)", p.body, re.I))),
]
LABELS = {"env": "settings files", "git": "code history", "config_backup": "configuration backups",
          "backup": "backup files", "phpinfo": "PHP information page", "server_status": "server status page",
          "listing": "file lists"}
ADMIN = [("/wp-login.php", rb"wp-submit|user_login", "WordPress"),
         ("/administrator/", rb"com_login", "Joomla"),
         ("/phpmyadmin/", rb"pma_username|phpMyAdmin", "phpMyAdmin")]


def run(client: SafeClient, domain: str, home: Page | None, has_site: bool = True) -> list[CheckResult]:
    if not has_site:
        return [CheckResult("exposure.scan", "exposure", O.NOT_APPLICABLE, domain, "No website to check",
                            "Exposure checks look for files on a website.")]
    if home is None:
        return [CheckResult("exposure.scan", "exposure", O.UNKNOWN, domain, "Exposure checks were skipped",
                            "The website could not be read, or it is outside the verified scope.")]
    p = urlsplit(home.url)
    base, out, stopped = f"{p.scheme}://{p.netloc}", [], False

    def get(path: str) -> Page | None:
        """The page, or None when the request could not be answered."""
        nonlocal stopped
        if stopped:
            return None
        try:
            page = client.get(base + path, max_bytes=65_536)
        except (ScanUnreachable, ScanBlocked):
            return None
        if page.challenged:
            stopped = True  # the firewall said no, so we leave the site alone
            return None
        return page

    control = get(f"/{secrets.token_hex(8)}.txt")
    # A random address should be "not found". If it is refused, refusals tell us nothing about real files.
    refuses_all = control is None or control.status in (401, 403, 406)

    control_status = control.status if control else None
    for key, paths, sev, title, why, fix, proof in FILES:
        hits, unanswered = [], 0
        for path in paths:
            page = get(path)
            if page is None or page.status >= 500 or (refuses_all and page.status == control_status):
                unanswered += 1
            elif page.status == 200 and proof(page) and not (control and control.status == 200
                                                             and control.body == page.body):
                hits.append(path)
        cid = f"exposure.{key}"
        if hits:
            out.append(CheckResult(cid, "exposure", O.FAIL, domain, title, why, fix, sev, C.HIGH,
                                   {"paths": hits, "note": "Contents were checked but not stored."}, REFS))
        elif unanswered:
            out.append(CheckResult(cid, "exposure", O.UNKNOWN, domain, f"Not fully checked: {LABELS[key]}",
                                   "Some requests were not answered.", evidence={"unanswered": unanswered}))
        else:
            out.append(CheckResult(cid, "exposure", O.PASS, domain, f"No public {LABELS[key]} found",
                                   "We tried the common locations and found nothing.", confidence=C.MEDIUM,
                                   evidence={"paths_tried": paths}))

    admin, missed = [], 0
    for path, sign, name in ADMIN:
        page = get(path)
        if page is None or page.status >= 500 or (refuses_all and page.status == control_status):
            missed += 1
        elif page.status == 200 and re.search(sign, page.body):
            admin.append({"path": path, "product": name})
    if admin:
        pma = any(a["product"] == "phpMyAdmin" for a in admin)
        out.append(CheckResult("exposure.admin", "exposure", O.FAIL, domain, "An admin login page is public",
                               "This is common, but it lets anyone try passwords.",
                               "Use strong passwords and two-step login. Limit the page to your own addresses if you "
                               "can.", S.MEDIUM if pma else S.LOW, C.CONFIRMED, {"pages": admin}, REFS))
    else:
        out.append(CheckResult("exposure.admin", "exposure", O.UNKNOWN if missed else O.PASS, domain,
                               "Admin login pages could not be checked" if missed else "No common admin login page found",
                               "We looked at three common locations.",
                               confidence=C.MEDIUM))
    return out
