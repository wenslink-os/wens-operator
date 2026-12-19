"""Real Chromium network regression using only an ephemeral local HTTPS server."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import ssl
import subprocess
import tempfile
from threading import Event, Thread
import unittest

from playwright.sync_api import sync_playwright, Error
from operator_core.workflow import exact_document_route, check_page


class BrowserNetworkSmoke(unittest.TestCase):
    def test_exact_https_document_and_redirect_denial(self):
        hits = []
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                hits.append(self.path)
                if self.path == "/redirect":
                    self.send_response(302)
                    self.send_header("Location", "/unapproved")
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write(b"<body>WENS test fixture<img src='/unapproved'></body>")

            def log_message(self, *_args):
                pass

        with tempfile.TemporaryDirectory() as tmp:
            cert, key = Path(tmp)/"cert.pem", Path(tmp)/"key.pem"
            subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048",
                            "-nodes", "-days", "1", "-subj", "/CN=localhost",
                            "-keyout", str(key), "-out", str(cert)],
                           check=True, capture_output=True)
            server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            try:
                tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                tls.load_cert_chain(cert, key)
                server.socket = tls.wrap_socket(server.socket, server_side=True)
                thread = Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    base = f"https://127.0.0.1:{server.server_port}"
                    with sync_playwright() as driver:
                        browser = driver.chromium.launch(headless=True)
                        try:
                            # Trust the ephemeral test certificate ONLY in this fixture.
                            for path, expected in (("/valid", True), ("/redirect", False)):
                                with self.subTest(path=path):
                                    hits.clear()
                                    page = browser.new_page(java_script_enabled=False,
                                                            accept_downloads=False,
                                                            service_workers="block",
                                                            ignore_https_errors=True)
                                    try:
                                        url = base + path
                                        stop = Event()
                                        page.context.route("**/*", exact_document_route(page, url, stop))
                                        if expected:
                                            result = check_page(page, url, "WENS test fixture", stop)
                                            self.assertEqual(result[0], "verified")
                                        else:
                                            with self.assertRaises(Error):
                                                page.goto(url, wait_until="domcontentloaded", timeout=12000)
                                        self.assertEqual(hits, [path])
                                    finally:
                                        page.context.close()
                        finally:
                            browser.close()
                finally:
                    server.shutdown()
                    thread.join()
            finally:
                server.server_close()
