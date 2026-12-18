"""Exercise Playwright with a local test document instead of an external site."""
import unittest
from threading import Event
from playwright.sync_api import sync_playwright
from operator_core.workflow import check_page


class ChromiumSmoke(unittest.TestCase):
    def test_fixture(self):
        with sync_playwright() as driver:
            browser = driver.chromium.launch(headless=True)
            try:
                page = browser.new_page(java_script_enabled=False,accept_downloads=False)
                page.route("**/*",lambda route:route.fulfill(
                    status=200,content_type="text/html",body="<body>WENS browser check</body>"))
                result=check_page(page,"https://example.invalid/","WENS browser check",Event())
                self.assertEqual(result[0],"verified")
            finally:
                browser.close()
