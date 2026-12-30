import logging
import time
from collections.abc import Callable

from celery.exceptions import SoftTimeLimitExceeded

from app.scanner.checks import dnsrec, exposure, mail, web
from app.scanner.dns import Dns
from app.scanner.net import SafeClient, ScanBlocked
from app.scanner.types import CheckResult, Outcome

log = logging.getLogger("sentriq.scanner")
MODULES = ("email", "dns", "website", "exposure")


def scope_for(domain: str) -> dict:
    return {"hosts": [domain, f"www.{domain}"], "ports": [80, 443],
            "methods": ["DNS lookups", "GET requests", "TLS handshakes"]}


def run_all(domain: str, selectors: list[str], on_module: Callable[[str, str, int, str | None], None],
            on_log: Callable[[str, str, str], None] = lambda area, kind, text: None) -> list[CheckResult]:
    """Run each module on its own, so one failure never hides the others."""
    area = MODULES[0]

    def note(kind: str, text: str) -> None:
        on_log(area, kind, text)

    dns, client = Dns(note), SafeClient(frozenset(scope_for(domain)["hosts"]), note=note)
    home, results = None, []

    def website():
        nonlocal home
        found, home = web.run(client, domain)
        return found

    steps = {"email": lambda: mail.run(dns, domain, selectors), "dns": lambda: dnsrec.run(dns, domain),
             "website": website, "exposure": lambda: exposure.run(
                 client, domain, home, not any(r.check_id == "website.none" for r in results))}
    for name in MODULES:
        area, before = name, len(results)
        on_module(name, "RUNNING", 0, None)
        start = time.monotonic()
        error = None
        try:
            results += steps[name]()
        except SoftTimeLimitExceeded:
            raise
        except ScanBlocked as exc:
            error = str(exc)
        except Exception as exc:  # noqa: BLE001 - isolate module faults
            log.exception("module %s failed", name)
            error = f"Internal error ({type(exc).__name__})"
        if error:
            results.append(CheckResult(f"{name}.module", name, Outcome.UNKNOWN, domain,
                                       "This part of the assessment did not finish", error))
        for r in results[before:]:
            on_log(name, r.outcome.value.lower(), r.title)
        on_module(name, "FAILED" if error else "COMPLETED", int((time.monotonic() - start) * 1000), error)
    return results
