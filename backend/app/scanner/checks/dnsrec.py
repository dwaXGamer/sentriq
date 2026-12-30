"""MX, DNSSEC, CAA and nameservers."""
from app.models import Severity as S
from app.scanner.dns import Dns, DnsUnknown
from app.scanner.types import CheckResult, Outcome as O


def run(dns: Dns, domain: str) -> list[CheckResult]:
    def r(cid, outcome, title, why, fix="", sev=S.INFORMATIONAL, refs=(), **ev):
        return CheckResult(cid, "dns", outcome, domain, title, why, fix, sev, evidence=ev, references=list(refs))

    out = []
    try:
        mx = sorted((x.preference, x.exchange.to_text().rstrip(".")) for x in dns.query(domain, "MX"))
        hosts = [h for _, h in mx if h]
        if not hosts:
            out.append(r("mx.valid", O.NOT_APPLICABLE, "Domain does not receive email",
                         "There are no mail servers for this domain. That is fine if you do not use it for email."))
        else:
            dead = [h for h in hosts if not dns.query(h, "A") and not dns.query(h, "AAAA")]
            if dead:
                out.append(r("mx.valid", O.FAIL, "A mail server does not exist",
                             "One of your mail servers has no address, so some email to you may be lost.",
                             "Correct or remove the MX record.", S.MEDIUM, missing=dead, mail_servers=hosts))
            else:
                out.append(r("mx.valid", O.PASS, "Mail servers are valid", "Every mail server has an address.",
                             mail_servers=hosts))
    except DnsUnknown as exc:
        out.append(r("mx.valid", O.UNKNOWN, "Mail servers could not be checked", str(exc)))

    ref = ["https://www.icann.org/resources/pages/dnssec-what-is-it-why-important-2019-03-05-en"]
    try:
        if dns.query(domain, "DS"):
            out.append(r("dnssec.enabled", O.PASS, "DNSSEC is on", "Answers about your domain can be proven genuine.",
                         refs=ref))
        else:
            out.append(r("dnssec.enabled", O.FAIL, "DNSSEC is off",
                         "DNSSEC lets others check that answers about your domain were not tampered with.",
                         "Switch on DNSSEC with your DNS provider, then give the DS record to your registrar. Check "
                         "first that your registrar supports it.", S.LOW, ref))
    except DnsUnknown as exc:
        out.append(r("dnssec.enabled", O.UNKNOWN, "DNSSEC could not be checked", str(exc)))

    ref = ["https://www.rfc-editor.org/rfc/rfc8659"]
    try:
        labels, caa, where = domain.split("."), [], domain
        for i in range(len(labels) - 1):
            where = ".".join(labels[i:])
            caa = [x.to_text() for x in dns.query(where, "CAA")]
            if caa:
                break
        if caa:
            out.append(r("caa.present", O.PASS, "CAA record found",
                         "Only the certificate companies you listed may issue certificates.", refs=ref, records=caa,
                         found_at=where))
        else:
            out.append(r("caa.present", O.FAIL, "No CAA record",
                         "Any certificate company may issue a certificate for your domain.",
                         "Add a CAA record naming the company you use, for example letsencrypt.org.", S.LOW, ref))
    except DnsUnknown as exc:
        out.append(r("caa.present", O.UNKNOWN, "CAA could not be checked", str(exc)))

    try:
        ns = sorted(x.target.to_text().rstrip(".") for x in dns.query(domain, "NS"))
        if not ns:
            out.append(r("ns.redundant", O.NOT_APPLICABLE, "Nameservers are set on the parent domain",
                         "This name does not have its own nameservers."))
        elif len(ns) == 1:
            out.append(r("ns.redundant", O.FAIL, "Only one nameserver",
                         "If that server stops, your website and email stop too.",
                         "Use a DNS provider with at least two nameservers.", S.MEDIUM, nameservers=ns))
        else:
            out.append(r("ns.redundant", O.PASS, "More than one nameserver", "Your DNS has a backup.",
                         nameservers=ns))
    except DnsUnknown as exc:
        out.append(r("ns.redundant", O.UNKNOWN, "Nameservers could not be checked", str(exc)))
    return out
