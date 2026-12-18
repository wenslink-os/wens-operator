"""Exercise Playwright with a local test document instead of an external site."""
import unittest
from threading import Event
from playwright.sync_api import sync_playwright
from operator_core.workflow import check_page
from operator_core.form import fill_form, fill_fields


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
                page.unroute("**/*")
                page.route("**/*",lambda route:route.fulfill(
                    status=200,content_type="text/html",body='<label for="n">Name</label><input id="n" type="text">'))
                status,evidence=fill_form(page,"https://example.invalid/","Name","Demo",lambda:None)
                self.assertEqual(status,"verified")
                self.assertFalse(evidence["submitted"])
                page.unroute("**/*")
                page.route("**/*",lambda route:route.fulfill(
                    status=200,content_type="text/html",body='<label for="n">Name</label><input id="n"><label for="c">City</label><input id="c">'))
                status,evidence=fill_fields(page,"https://example.invalid/",{"Name":"Demo","City":"Demo City"},lambda:None)
                self.assertEqual(status,"verified")
                self.assertEqual(len(evidence["fields"]),2)
                self.assertFalse(evidence["submitted"])
            finally:
                browser.close()
