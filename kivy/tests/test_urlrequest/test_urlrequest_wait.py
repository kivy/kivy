'''Tests for UrlRequest.wait().'''

import socket
import threading

import pytest
from werkzeug.wrappers import Response

from kivy.network.urlrequest import UrlRequestRequests, UrlRequestUrllib

BACKENDS = [UrlRequestUrllib, UrlRequestRequests]


def _unused_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


@pytest.mark.timeout(5)
@pytest.mark.parametrize('backend', BACKENDS)
def test_wait_connection_error(backend, kivy_clock):
    events = []

    def on_error(req, error):
        events.append('error')

    def on_finish(req):
        events.append('finish')

    req = backend(
        f'http://127.0.0.1:{_unused_port()}/',
        on_error=on_error, on_finish=on_finish, timeout=0.5,
    )
    req.wait(delay=0.01)
    req.join(timeout=2)

    assert req.is_finished
    assert req.error is not None
    assert events == ['error', 'finish']


@pytest.mark.timeout(5)
@pytest.mark.parametrize('backend', BACKENDS)
def test_wait_cancel(backend, httpserver, kivy_clock):
    events = []
    started = threading.Event()
    release = threading.Event()

    def handler(_request):
        started.set()
        release.wait(timeout=5)
        return Response('ok', status=200)

    def on_cancel(req):
        events.append('cancel')

    def on_finish(req):
        events.append('finish')

    httpserver.expect_request('/cancel').respond_with_handler(handler)
    req = backend(
        httpserver.url_for('/cancel'),
        on_cancel=on_cancel, on_finish=on_finish, timeout=5,
    )
    try:
        assert started.wait(timeout=5)
        req.cancel()
        release.set()
        req.wait(delay=0.01)
    finally:
        release.set()
        req.join(timeout=2)

    assert req.is_finished
    assert events == ['cancel', 'finish']


@pytest.mark.timeout(5)
@pytest.mark.parametrize('backend', BACKENDS)
def test_wait_http_failure(backend, httpserver, kivy_clock):
    events = []

    def on_failure(req, result):
        events.append('failure')

    httpserver.expect_request('/fail').respond_with_data(
        'error', status=500, content_type='text/plain',
    )
    req = backend(
        httpserver.url_for('/fail'), on_failure=on_failure, timeout=2,
    )
    req.wait(delay=0.01)
    req.join(timeout=2)

    assert req.is_finished
    assert events == ['failure']
