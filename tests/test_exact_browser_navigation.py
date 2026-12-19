"""Regression tests for the single-document network approval boundary."""
import unittest
from threading import Event
from unittest.mock import Mock

from operator_core.workflow import exact_document_route


class ExactBrowserNavigation(unittest.TestCase):
    def setUp(self):
        self.page = Mock()
        self.stop = Event()
        self.url = "https://approved.example/"
        self.handle = exact_document_route(self.page, self.url, self.stop)

    def route(self, url=None, status=200, method="GET", resource="document", frame=None):
        route = Mock()
        route.request.url = url or self.url
        route.request.method = method
        route.request.resource_type = resource
        route.request.frame = self.page.main_frame if frame is None else frame
        route.fetch.return_value.status = status
        route.fetch.return_value.url = route.request.url
        return route

    def assert_blocked(self, route):
        route.abort.assert_called_once()
        route.fetch.assert_not_called()
        route.fulfill.assert_not_called()
        route.continue_.assert_not_called()

    def test_exact_document_only_once(self):
        route = self.route()
        self.handle(route)
        route.fetch.assert_called_once_with(max_redirects=0, timeout=10000)
        route.fulfill.assert_called_once_with(response=route.fetch.return_value)
        route.fetch.return_value.dispose.assert_called_once()
        route.continue_.assert_not_called()
        route.abort.assert_not_called()
        self.assert_blocked_after_call(self.route())
        self.assert_blocked_after_call(self.route("https://other.example/"))

    def assert_blocked_after_call(self, route):
        self.handle(route)
        self.assert_blocked(route)

    def test_other_destinations_resources_methods_and_frames(self):
        for route in (self.route("http://approved.example/"),
                      self.route("https://other.example/"),
                      self.route("https://approved.example/other"),
                      self.route(method="POST"), self.route(resource="image"),
                      self.route(frame=Mock())):
            with self.subTest(route=route):
                self.assert_blocked_after_call(route)

    def test_redirect_and_error_never_fulfilled_or_retried(self):
        for status in (301, 302, 303, 307, 308, 404, 500):
            with self.subTest(status=status):
                handler = exact_document_route(self.page, self.url, self.stop)
                route = self.route(status=status)
                handler(route)
                route.fetch.assert_called_once_with(max_redirects=0, timeout=10000)
                route.abort.assert_called_once()
                route.fulfill.assert_not_called()
                route.continue_.assert_not_called()
                route.fetch.return_value.dispose.assert_called_once()
                second = self.route()
                handler(second)
                self.assert_blocked(second)

    def test_fetch_exception_fails_closed(self):
        route = self.route()
        route.fetch.side_effect = RuntimeError("failed network operation")
        self.handle(route)
        route.abort.assert_called_once()
        route.continue_.assert_not_called()
        route.fulfill.assert_not_called()
        self.assert_blocked_after_call(self.route())

    def test_stop_before_and_during_fetch(self):
        self.stop.set()
        self.assert_blocked_after_call(self.route())
        self.stop.clear()
        route = self.route()
        response = route.fetch.return_value
        def fetch(**kwargs):
            self.stop.set()
            return response
        route.fetch.side_effect = fetch
        self.handle(route)
        route.abort.assert_called_once()
        route.fulfill.assert_not_called()
        response.dispose.assert_called_once()

    def test_unexpected_response_url_refused(self):
        route = self.route()
        route.fetch.return_value.url = "https://other.example/"
        self.handle(route)
        route.abort.assert_called_once()
        route.fulfill.assert_not_called()
