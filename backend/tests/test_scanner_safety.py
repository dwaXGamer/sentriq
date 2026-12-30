import http.server
import socket
import threading

import pytest

from app.scanner import net
from app.scanner.domains import InvalidDomain, normalise_domain
from app.scanner.net import SafeClient, ScanBlocked, is_public_address


@pytest.mark.parametrize("ip", [
    "127.0.0.1", "10.0.0.1", "172.16.5.4", "192.168.1.1", "169.254.169.254", "100.64.0.1", "0.0.0.0", "224.0.0.1",
    "255.255.255.255", "::1", "::", "fe80::1", "fc00::1", "fd00:ec2::254", "::ffff:127.0.0.1", "::ffff:169.254.169.254",
    "64:ff9b::7f00:1", "2002:7f00:1::", "ff02::1", "not-an-ip"])
def test_private_addresses_are_refused(ip):
    assert not is_public_address(ip)


@pytest.mark.parametrize("ip", ["1.1.1.1", "76.76.21.21", "2606:4700:4700::1111"])
def test_public_addresses_are_allowed(ip):
    assert is_public_address(ip)


def fake_dns(monkeypatch, *answers):
    calls = []

    def lookup(host, *a, **k):
        calls.append(host)
        ips = answers[min(len(calls) - 1, len(answers) - 1)]
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 0)) for ip in ips]
    monkeypatch.setattr(net.socket, "getaddrinfo", lookup)
    return calls


def test_one_private_answer_blocks_the_whole_name(monkeypatch):
    fake_dns(monkeypatch, ["1.1.1.1", "10.0.0.5"])
    with pytest.raises(ScanBlocked):
        SafeClient(frozenset({"a.co.zw"})).get("https://a.co.zw/")


def test_rebinding_cannot_change_the_target(monkeypatch):
    calls = fake_dns(monkeypatch, ["1.1.1.1"], ["127.0.0.1"])
    c, used = SafeClient(frozenset({"a.co.zw"})), []
    monkeypatch.setattr(SafeClient, "_get_from",
                        lambda self, ip, host, url, n: used.append(ip) or net.Page(url, 200, net.httpx.Headers(), b""))
    c.get("http://a.co.zw/")
    c.get("http://a.co.zw/again")
    assert used == ["1.1.1.1", "1.1.1.1"] and len(calls) == 1


@pytest.mark.parametrize("url", ["http://other.co.zw/", "http://a.co.zw:8080/", "http://a.co.zw:443/", "ftp://a.co.zw/",
                                 "http://u:p@a.co.zw/", "http://127.0.0.1/", "http://a.co.zw.evil.com/", "file:///etc/passwd"])
def test_out_of_scope_urls_are_refused(url):
    with pytest.raises(ScanBlocked):
        SafeClient(frozenset({"a.co.zw"})).get(url)


@pytest.fixture
def server(monkeypatch):
    """A real local web server. Only the address rules are relaxed, for this test alone."""
    seen = []

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append((self.path, self.headers["Host"]))
            if self.path == "/away":
                self.send_response(302)
                self.send_header("Location", "http://169.254.169.254/latest/meta-data/")
                self.end_headers()
                return
            self.send_response(200)
            self.end_headers()
            try:
                for _ in range(200):
                    self.wfile.write(b"x" * 10_000)
            except OSError:
                pass

        def log_message(self, *a):
            pass
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    real = SafeClient._get_from
    monkeypatch.setattr(net, "resolve_public", lambda h: ["127.0.0.1"])

    def with_port(self, ip, host, url, n):
        page = real(self, ip, host, url.replace(host, f"{host}:{s.server_port}"), n)
        page.url = url
        return page
    monkeypatch.setattr(SafeClient, "_get_from", with_port)
    yield seen
    s.shutdown()


def test_redirect_to_metadata_is_reported_not_followed(server):
    page, hops, outside = SafeClient(frozenset({"a.co.zw"})).get_following("http://a.co.zw/away")
    assert outside.startswith("http://169.254.169.254") and server == [("/away", "a.co.zw")]


def test_large_replies_are_cut_off(server):
    page = SafeClient(frozenset({"a.co.zw"})).get("http://a.co.zw/", max_bytes=5000)
    assert len(page.body) == 5000 and page.truncated


def test_request_count_is_limited(server, monkeypatch):
    c = SafeClient(frozenset({"a.co.zw"}))
    c.requests_made = c.s.scan_max_requests
    with pytest.raises(ScanBlocked):
        c.get("http://a.co.zw/")
    assert not server


@pytest.mark.parametrize("raw,want", [
    (" https://www.Example.co.zw/path?q=1".strip(), "example.co.zw"), ("example.co.zw.", "example.co.zw"),
    ("shop.example.co.zw", "shop.example.co.zw"), ("bücher.de", "xn--bcher-kva.de")])
def test_domains_are_cleaned(raw, want):
    assert normalise_domain(raw) == want


@pytest.mark.parametrize("raw", ["", "localhost", "127.0.0.1", "http://[::1]/", "printer.local", "db.internal", "a b.com",
                                 "x.com:22", "u@x.com", "-a.com", "2130706433", "0x7f.1", "x.com\nHost: y.com"])
def test_bad_domains_are_refused(raw):
    with pytest.raises(InvalidDomain):
        normalise_domain(raw)
