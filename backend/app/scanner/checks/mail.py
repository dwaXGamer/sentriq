"""SPF, DKIM and DMARC."""
import base64
import re

from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import load_der_public_key

from app.models import Confidence as C, Severity as S
from app.scanner.dns import Dns, DnsUnknown
from app.scanner.types import CheckResult, Outcome as O

COMMON_SELECTORS = ["default", "google", "selector1", "selector2", "k1", "k2", "k3", "s1", "s2", "mail", "dkim",
                    "resend", "zoho", "zmail", "cf2024-1", "mandrill", "smtp", "email", "fm1", "fm2", "fm3",
                    "protonmail", "titan1", "hostingermail1", "20230601"]
SPF_REF = ["https://www.rfc-editor.org/rfc/rfc7208"]
DKIM_REF = ["https://www.rfc-editor.org/rfc/rfc6376"]
DMARC_REF = ["https://dmarc.org/overview/"]


def tags(record: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for part in record.split(";"):
        k, sep, v = part.partition("=")
        if sep:
            out.setdefault(k.strip().lower(), v.strip())
    return out


def is_spf(record: str) -> bool:
    return record.lower() == "v=spf1" or record.lower().startswith("v=spf1 ")


def count_spf_lookups(dns: Dns, record: str, seen: set[str], depth: int = 0) -> int:
    """Count the DNS lookups that RFC 7208 limits to 10."""
    total = 0
    for term in record.lower().split()[1:]:
        t = term.lstrip("+-~?")
        name = re.split(r"[:/=]", t, maxsplit=1)[0]
        if name in ("a", "mx", "ptr", "exists", "include", "redirect"):
            total += 1
        if name in ("include", "redirect") and depth < 10 and total <= 20:
            target = re.split(r"[:=]", t, maxsplit=1)[-1]
            if "%" in target or target in seen:
                continue
            seen.add(target)
            nested = [r for r in dns.txt(target) if is_spf(r)]
            if nested:
                total += count_spf_lookups(dns, nested[0], seen, depth + 1)
    return total


def check_spf(dns: Dns, domain: str) -> list[CheckResult]:
    def r(cid, outcome, title, why, fix="", sev=S.INFORMATIONAL, **ev):
        return CheckResult(cid, "email", outcome, domain, title, why, fix, sev, evidence=ev, references=SPF_REF,
                           group="spf")

    try:
        records = [t for t in dns.txt(domain) if is_spf(t)]
    except DnsUnknown as exc:
        return [r("spf.present", O.UNKNOWN, "SPF could not be checked", str(exc))]
    if not records:
        return [r("spf.present", O.FAIL, "No SPF record",
                  "SPF lists the servers allowed to send email for your domain. Without it, it is easier for "
                  "someone to send email that pretends to come from you.",
                  "Add one TXT record on your domain that lists your email provider and ends in -all or ~all. If the "
                  'domain never sends email, use "v=spf1 -all".', S.HIGH, records_found=0)]
    if len(records) > 1:
        return [r("spf.present", O.FAIL, "More than one SPF record",
                  "A domain may only have one SPF record. With two or more, receiving servers treat SPF as broken.",
                  "Combine them into a single TXT record and delete the others.", S.HIGH, records=records)]
    record = records[0]
    out = [r("spf.present", O.PASS, "SPF record found", "Your domain publishes one SPF record.", record=record)]

    terms = record.lower().split()[1:]
    final = next((t for t in terms if t.lstrip("+-~?") == "all"), None)
    redirect = any(t.startswith("redirect=") for t in terms)
    if final in ("all", "+all"):
        out.append(r("spf.policy", O.FAIL, "SPF allows anyone to send as you",
                     "The record ends in +all, which approves every server on the internet.",
                     "Change the ending to -all or ~all.", S.HIGH, record=record))
    elif final == "?all" or (final is None and not redirect):
        out.append(r("spf.policy", O.FAIL, "SPF does not say what to do with unlisted senders",
                     "The record has no clear ending, so mail from unlisted servers is treated as neutral.",
                     "End the record with ~all, then move to -all once all your senders are listed.", S.MEDIUM,
                     record=record))
    else:
        out.append(r("spf.policy", O.PASS, "SPF restricts unlisted senders",
                     "Mail from servers you have not listed is marked as suspicious.", record=record))

    broad = [t for t in terms if (m := re.match(r"^\+?ip4:[\d.]+/(\d+)$", t)) and int(m[1]) < 16]
    if broad:
        out.append(r("spf.broad", O.FAIL, "SPF approves a very large range of servers",
                     "The record approves an address range far bigger than one business normally needs.",
                     "Replace the range with the exact addresses your email provider gives you.", S.MEDIUM,
                     ranges=broad))
    try:
        n = count_spf_lookups(dns, record, {domain})
    except DnsUnknown as exc:
        out.append(r("spf.lookups", O.UNKNOWN, "SPF lookup count could not be measured", str(exc)))
    else:
        if n > 10:
            out.append(r("spf.lookups", O.FAIL, "SPF needs too many lookups",
                         "Receivers stop after 10 DNS lookups and then treat the record as broken.",
                         "Remove services you no longer use from the record.", S.MEDIUM, lookups=n, limit=10))
        else:
            out.append(r("spf.lookups", O.PASS, "SPF is within the lookup limit",
                         "Receivers can process the whole record.", lookups=n, limit=10))
    return out


def check_dkim(dns: Dns, domain: str, supplied: list[str]) -> list[CheckResult]:
    def r(cid, outcome, title, why, fix="", sev=S.INFORMATIONAL, conf=C.CONFIRMED, **ev):
        return CheckResult(cid, "email", outcome, domain, title, why, fix, sev, conf, ev, DKIM_REF, "dkim")

    found: dict[str, dict] = {}
    failed = 0
    for sel in dict.fromkeys([*supplied, *COMMON_SELECTORS]):
        try:
            for txt in dns.txt(f"{sel}._domainkey.{domain}"):
                t = tags(txt)
                if t.get("p") and t.get("v", "DKIM1").upper() == "DKIM1":
                    found[sel] = t
                    break
        except DnsUnknown:
            failed += 1
    if not found:
        return [r("dkim.present", O.UNKNOWN, "No DKIM key discovered",
                  "We tried common selector names and found no key. DKIM may still be in use under another name, so "
                  "this does not count against your score.",
                  "Ask your email provider for your DKIM selector and add it to this domain in Sentriq.",
                  selectors_tried=len(set(supplied) | set(COMMON_SELECTORS)), lookups_failed=failed)]
    out = [r("dkim.present", O.PASS, "DKIM key found", "Your domain publishes a key for signing email.",
             selectors=list(found))]
    weak, bits_seen = {}, {}
    for sel, t in found.items():
        if t.get("k", "rsa").lower() != "rsa":
            continue
        try:
            key = load_der_public_key(base64.b64decode(re.sub(r"\s", "", t["p"])))
        except Exception:
            out.append(CheckResult("dkim.valid", "email", O.FAIL, f"{sel}._domainkey.{domain}", "A DKIM key cannot be read",
                         "The published key is damaged, so signatures made with it cannot be checked.",
                         "Copy the key again from your email provider.", S.MEDIUM, C.HIGH, {"selector": sel},
                         DKIM_REF, "dkim"))
            continue
        if isinstance(key, rsa.RSAPublicKey):
            bits_seen[sel] = key.key_size
            if key.key_size < 2048:
                weak[sel] = key.key_size
    if weak:
        out.append(r("dkim.strength", O.FAIL, "DKIM key is shorter than recommended",
                     "Keys of 2048 bits are the current recommendation.",
                     "Create a 2048-bit key with your email provider and replace the old one.",
                     S.HIGH if min(weak.values()) < 1024 else S.LOW, key_bits=weak))
    elif bits_seen:
        out.append(r("dkim.strength", O.PASS, "DKIM key strength is good", "Your keys are 2048 bits or longer.",
                     key_bits=bits_seen))
    return out


def check_dmarc(dns: Dns, domain: str) -> list[CheckResult]:
    def r(cid, outcome, title, why, fix="", sev=S.INFORMATIONAL, **ev):
        return CheckResult(cid, "email", outcome, domain, title, why, fix, sev, evidence=ev, references=DMARC_REF,
                           group="dmarc")

    labels, records, where = domain.split("."), [], domain
    try:
        for i in range(len(labels) - 1):
            where = ".".join(labels[i:])
            records = [t for t in dns.txt(f"_dmarc.{where}") if re.match(r"v=DMARC1\s*(;|$)", t)]
            if records:
                break
    except DnsUnknown as exc:
        return [r("dmarc.present", O.UNKNOWN, "DMARC could not be checked", str(exc))]
    if not records:
        return [r("dmarc.present", O.FAIL, "No DMARC record",
                  "DMARC tells other mail servers what to do with email that fakes your domain. Without it, fake "
                  "invoices and payment requests in your name are more likely to be delivered.",
                  f'Add a TXT record at _dmarc.{domain} with the value "v=DMARC1; p=none; rua=mailto:YOUR-ADDRESS". '
                  "Read the reports for a few weeks, then move to p=quarantine and p=reject.", S.HIGH)]
    if len(records) > 1:
        return [r("dmarc.present", O.FAIL, "More than one DMARC record",
                  "Receivers ignore DMARC completely when there is more than one record.",
                  "Keep one record and delete the rest.", S.HIGH, records=records)]
    record, t = records[0], tags(records[0])
    out = [r("dmarc.present", O.PASS, "DMARC record found", "Your domain publishes a DMARC policy.", record=record,
             found_at=where)]
    policy = (t.get("sp") or t.get("p", "") if where != domain else t.get("p", "")).lower()
    if policy in ("quarantine", "reject"):
        out.append(r("dmarc.policy", O.PASS, "DMARC policy is enforced",
                     "Email that fakes your domain is sent to spam or refused.", policy=policy))
    elif policy == "none":
        out.append(r("dmarc.policy", O.FAIL, "DMARC only watches, it does not block",
                     "The policy is p=none. Email that fakes your domain is reported but still delivered.",
                     "Once reports show your real email passes, change to p=quarantine and later p=reject.", S.MEDIUM,
                     policy=policy))
    else:
        out.append(r("dmarc.policy", O.FAIL, "DMARC policy is not valid",
                     "The record has no usable p= value, so receivers may ignore it.",
                     "Set p=none, p=quarantine or p=reject.", S.HIGH, record=record))
    if "rua" in t:
        out.append(r("dmarc.reports", O.PASS, "DMARC reports are switched on",
                     "You receive summaries of who sends email as your domain."))
    else:
        out.append(r("dmarc.reports", O.FAIL, "DMARC reports are switched off",
                     "You have no view of who is sending email as your domain.",
                     "Add rua=mailto: with an address you read.", S.LOW, record=record))
    return out


def run(dns: Dns, domain: str, selectors: list[str]) -> list[CheckResult]:
    return check_spf(dns, domain) + check_dkim(dns, domain, selectors) + check_dmarc(dns, domain)
