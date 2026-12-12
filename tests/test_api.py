"""Exercise real aiohttp against a loopback server without Home Assistant."""

import asyncio

import aiohttp
import pytest
from aiohttp import web

from custom_components.go2rtc_monitor.api import (
    ApiClient,
    ApiError,
    AuthenticationError,
    normalize_url,
)


@pytest.mark.parametrize(
    "url,expected",
    [
        ("http://EXAMPLE.invalid:80/", "http://example.invalid"),
        ("https://example.invalid/prefix/api/go2rtc/streams", "https://example.invalid/prefix"),
        ("http://[::1]:1984/api/streams", "http://[::1]:1984"),
    ],
)
def test_url(url, expected):
    assert normalize_url(url) == expected


@pytest.mark.parametrize(
    "url",
    [
        "file:///tmp/test",
        "http://user:secret@example.invalid",
        "https://example.invalid?token=secret",
        "http://",
        "http://example.invalid:bad",
    ],
)
def test_reject_unsafe_url(url):
    with pytest.raises(ValueError, match="Invalid base URL"):
        normalize_url(url)


def test_http_boundary():
    async def scenario():
        requests = []
        status = 200

        async def handler(request):
            requests.append((request.method, request.path, request.headers.get("Authorization")))
            if status != 200:
                return web.Response(status=status, text="synthetic-secret")
            return web.json_response(
                {"camera": {"consumers": [{"format_name": "webrtc", "source": "synthetic-secret"}]}}
            )

        app = web.Application()
        app.router.add_get("/api/streams", handler)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]
        try:
            async with aiohttp.ClientSession() as session:
                client = ApiClient(
                    session,
                    {
                        "url": f"http://127.0.0.1:{port}",
                        "auth_type": "bearer",
                        "token": "test-token",
                    },
                )
                streams, latency = await client.streams()
                assert latency >= 0
                assert client.mode == "standalone"
                assert "synthetic-secret" not in repr(streams)
                assert requests == [("GET", "/api/streams", "Bearer test-token")]
                for code, exception in (
                    (401, AuthenticationError),
                    (403, AuthenticationError),
                    (500, ApiError),
                    (302, ApiError),
                ):
                    status = code
                    with pytest.raises(exception) as error:
                        await client.streams()
                    assert "synthetic-secret" not in str(error.value)
                    assert "127.0.0.1" not in str(error.value)
        finally:
            await runner.cleanup()

    asyncio.run(scenario())


def test_network_failure():
    async def scenario():
        async with aiohttp.ClientSession() as session:
            client = ApiClient(session, {"url": "http://127.0.0.1:1"})
            with pytest.raises(ApiError, match="Unable to read"):
                await client.streams()

    asyncio.run(scenario())


def test_detection_malformed_and_size_limit():
    async def scenario():
        calls = []
        response = b"{}"

        async def handler(request):
            calls.append(request.path)
            if request.path == "/prefix/api/streams":
                return web.Response(status=404)
            return web.Response(body=response, content_type="application/json")

        app = web.Application()
        app.router.add_get("/{tail:.*}", handler)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]
        try:
            async with aiohttp.ClientSession() as session:
                client = ApiClient(session, {"url": f"http://127.0.0.1:{port}/prefix"})
                streams, _ = await client.streams()
                assert streams == {}
                assert client.mode == "frigate"
                assert calls == ["/prefix/api/streams", "/prefix/api/go2rtc/streams"]
                for body in (
                    b"<html>synthetic-secret</html>",
                    b"null",
                    b"[]",
                    b"x" * (8 * 1024 * 1024 + 1),
                ):
                    response = body
                    with pytest.raises(ApiError) as error:
                        await client.streams()
                    assert "synthetic-secret" not in str(error.value)
        finally:
            await runner.cleanup()

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "auth_type,header,value",
    [
        ("basic", "Authorization", "Basic dXNlcjpwYXNz"),
        ("frigate_cookie", "Cookie", "frigate_token=synthetic-token"),
    ],
)
def test_authentication_headers(auth_type, header, value):
    async def scenario():
        async def handler(request):
            assert request.headers[header] == value
            return web.json_response({})

        app = web.Application()
        app.router.add_get("/api/streams", handler)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]
        try:
            async with aiohttp.ClientSession() as session:
                client = ApiClient(
                    session,
                    {
                        "url": f"http://127.0.0.1:{port}",
                        "auth_type": auth_type,
                        "username": "user",
                        "password": "pass",
                        "token": "synthetic-token",
                    },
                )
                assert (await client.streams())[0] == {}
        finally:
            await runner.cleanup()

    asyncio.run(scenario())
