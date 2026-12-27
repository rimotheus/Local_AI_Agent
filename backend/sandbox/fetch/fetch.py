"""Fetch one public web page and print it as Markdown. Runs inside a container."""
import http.client, ipaddress, socket, ssl, sys, urllib.parse, urllib.request

LIMIT = 2_000_000


def check_url(url):
    u = urllib.parse.urlsplit(url)
    if u.scheme not in ("http", "https") or not u.hostname or u.username or u.password:
        raise ValueError("only plain http/https addresses are allowed")
    if u.port not in (None, 80, 443):
        raise ValueError("only ports 80 and 443 are allowed")


def public_ip(host, port):
    """Resolve once and connect to that address, so DNS cannot be swapped later."""
    found = [i[4][0] for i in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)]
    for text in found:
        ip = ipaddress.ip_address(text)
        ip = getattr(ip, "ipv4_mapped", None) or ip
        if not ip.is_global or ip.is_multicast:
            raise ValueError("address is private or local")
    return found[0]


class Plain(http.client.HTTPConnection):
    def connect(self):
        self.sock = socket.create_connection((public_ip(self.host, self.port), self.port), self.timeout)


class Secure(http.client.HTTPSConnection):
    def connect(self):
        raw = socket.create_connection((public_ip(self.host, self.port), self.port), self.timeout)
        self.sock = ssl.create_default_context().wrap_socket(raw, server_hostname=self.host)


class PlainHandler(urllib.request.HTTPHandler):
    def http_open(self, req):
        return self.do_open(Plain, req)


class SecureHandler(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(Secure, req)


class Redirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def main(url):
    import trafilatura
    check_url(url)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}),
                                         PlainHandler, SecureHandler, Redirects)
    opener.addheaders = [("User-Agent", "local-agent/1.0")]
    with opener.open(url, timeout=20) as reply:
        if reply.headers.get_content_type() not in ("text/html", "text/plain"):
            raise ValueError("not a web page")
        data = reply.read(LIMIT)
    text = trafilatura.extract(data, output_format="markdown", include_links=False)
    if not text:
        raise ValueError("no readable text (the page may need JavaScript)")
    sys.stdout.buffer.write(text[:200_000].encode())


if __name__ == "__main__":
    try:
        main(sys.argv[1])
    except Exception as e:
        sys.exit(f"fetch failed: {e}")
