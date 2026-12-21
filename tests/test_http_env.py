"""Proxy environment handling for the httpx clients (bracketed IPv6 in NO_PROXY)."""

from __future__ import annotations

import logging

import httpx
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from httpx._utils import get_environment_proxies

from ayorai_attractor._http_env import build_client, environment_proxies
from ayorai_attractor.auditlog.note import NoteSigner
from ayorai_attractor.auditlog.witness_client import WitnessClient, WitnessIdentity
from ayorai_attractor.providers.opensearch import OpenSearchProvider

PROXY = "http://proxy.internal:3128"
PROXY_VARS = (
    "HTTP_PROXY",
    "HTTPS_PROXY",
    "ALL_PROXY",
    "NO_PROXY",
    "REQUEST_METHOD",
)


@pytest.fixture
def proxy_env(monkeypatch: pytest.MonkeyPatch):
    for name in PROXY_VARS:
        monkeypatch.delenv(name, raising=False)
        monkeypatch.delenv(name.lower(), raising=False)

    def set_env(no_proxy: str | None, proxy: str | None = PROXY) -> None:
        if proxy is not None:
            monkeypatch.setenv("HTTPS_PROXY", proxy)
            monkeypatch.setenv("HTTP_PROXY", proxy)
        if no_proxy is not None:
            monkeypatch.setenv("NO_PROXY", no_proxy)

    return set_env


def _routes_through_proxy(client: httpx.Client, url: str) -> bool:
    return client._transport_for_url(httpx.URL(url)) is not client._transport


def test_plain_httpx_still_fails_on_bracketed_ipv6(proxy_env) -> None:
    # Guards the premise: if httpx fixes this, the workaround can be removed.
    proxy_env("localhost,[::1]")
    with pytest.raises(httpx.InvalidURL):
        httpx.Client()


def test_bracketed_ipv6_entry_is_accepted_and_bypasses_proxy(proxy_env) -> None:
    proxy_env("localhost,[::1]")
    with build_client() as client:
        assert not _routes_through_proxy(client, "https://[::1]:9200/")
        assert not _routes_through_proxy(client, "https://localhost/")
        assert _routes_through_proxy(client, "https://witness.example/")


@pytest.mark.parametrize(
    "no_proxy",
    [
        "localhost,127.0.0.1,::1,10.0.0.0/8,.example.com,internal.org",
        "",
        "*",
        "http://only-http.example",
    ],
)
def test_same_mounts_as_httpx_when_entries_are_unbracketed(proxy_env, no_proxy: str) -> None:
    proxy_env(no_proxy)
    assert environment_proxies() == get_environment_proxies()


def test_no_proxy_rules_follow_httpx(proxy_env) -> None:
    proxy_env("10.1.2.3,.corp.example,[fd00::1]")
    with build_client() as client:
        assert not _routes_through_proxy(client, "https://10.1.2.3/")
        assert not _routes_through_proxy(client, "https://search.corp.example/")
        assert not _routes_through_proxy(client, "https://[fd00::1]/")
        assert _routes_through_proxy(client, "https://11.0.0.1/")
        assert _routes_through_proxy(client, "https://corp.example.org/")


def test_star_disables_every_proxy(proxy_env) -> None:
    proxy_env("[::1],*")
    with build_client() as client:
        assert not _routes_through_proxy(client, "https://witness.example/")


def test_without_proxy_variables_nothing_is_mounted(proxy_env) -> None:
    proxy_env("[::1]", proxy=None)
    with build_client() as client:
        assert not _routes_through_proxy(client, "https://witness.example/")


def test_unparseable_entry_is_skipped_with_warning(proxy_env, caplog) -> None:
    proxy_env("localhost,bad:host:entry,[::1]")
    with caplog.at_level(logging.WARNING, logger="ayorai_attractor._http_env"):
        with build_client() as client:
            assert not _routes_through_proxy(client, "https://localhost/")
            assert not _routes_through_proxy(client, "https://[::1]/")
    assert "bad:host:entry" in caplog.text


def test_injected_transport_is_used_unchanged(proxy_env) -> None:
    proxy_env("[::1]")
    transport = httpx.MockTransport(lambda request: httpx.Response(204))
    with build_client(transport=transport) as client:
        assert client._transport is transport
        assert client.get("https://witness.example/").status_code == 204


def test_witness_client_builds_behind_proxy_with_bracketed_ipv6(proxy_env) -> None:
    proxy_env("localhost,[::1]")
    pub = (
        Ed25519PrivateKey.from_private_bytes(bytes(range(32, 64)))
        .public_key()
        .public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    )
    signer = NoteSigner("example.com/log", bytes(range(32)))
    client = WitnessClient(
        "https://witness.example/submit",
        signer.verifier_key,
        WitnessIdentity("witness.example", pub),
    )
    try:
        assert _routes_through_proxy(client._client, "https://witness.example/add-checkpoint")
    finally:
        client.close()


def test_opensearch_search_builds_behind_proxy_with_bracketed_ipv6(proxy_env, monkeypatch) -> None:
    proxy_env("localhost,[::1]")
    built: list[httpx.Client] = []
    original = build_client

    def recording_build_client(**kwargs):
        client = original(**kwargs)
        built.append(client)
        return client

    monkeypatch.setattr(
        "ayorai_attractor.providers.opensearch.build_client", recording_build_client
    )

    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("offline in tests", request=request)

    monkeypatch.setattr(
        httpx.HTTPTransport, "handle_request", lambda self, request: refuse(request)
    )
    provider = OpenSearchProvider("https://[::1]:9200", "docs")
    with pytest.raises(httpx.ConnectError):
        provider.execute("query")
    assert built
    assert not _routes_through_proxy(built[0], "https://[::1]:9200/docs/_search")


# --- Matrix: loopback forms, with and without proxy, upper and lower case ------------------

LOOPBACK_TARGETS = (
    "http://localhost:8000/",
    "http://127.0.0.1:8000/",
    "http://[::1]:8000/",
)


@pytest.mark.parametrize(
    "no_proxy",
    [
        "localhost,127.0.0.1,::1",
        "localhost,127.0.0.1,[::1]",
        " localhost , 127.0.0.1 , [::1] ",
        "LOCALHOST,127.0.0.1,[::1]",
    ],
)
def test_loopback_bypasses_proxy_in_every_notation(proxy_env, no_proxy: str) -> None:
    proxy_env(no_proxy)
    with build_client() as client:
        for target in LOOPBACK_TARGETS:
            assert not _routes_through_proxy(client, target), target
        assert _routes_through_proxy(client, "https://witness.example/")
        assert _routes_through_proxy(client, "http://witness.example/")


def test_loopback_goes_through_proxy_when_not_excluded(proxy_env) -> None:
    proxy_env("")
    with build_client() as client:
        for target in LOOPBACK_TARGETS:
            assert _routes_through_proxy(client, target), target


def test_without_any_proxy_variable_every_target_is_direct(proxy_env) -> None:
    proxy_env(None, proxy=None)
    with build_client() as client:
        for target in (*LOOPBACK_TARGETS, "https://witness.example/"):
            assert not _routes_through_proxy(client, target), target


def test_lowercase_variables_are_honoured(proxy_env, monkeypatch) -> None:
    proxy_env(None, proxy=None)
    monkeypatch.setenv("https_proxy", PROXY)
    monkeypatch.setenv("no_proxy", "localhost,[::1]")
    with build_client() as client:
        assert _routes_through_proxy(client, "https://witness.example/")
        assert not _routes_through_proxy(client, "https://[::1]/")
        assert not _routes_through_proxy(client, "https://localhost/")


def test_only_https_proxy_leaves_plain_http_direct(proxy_env, monkeypatch) -> None:
    proxy_env("[::1]", proxy=None)
    monkeypatch.setenv("HTTPS_PROXY", PROXY)
    with build_client() as client:
        assert _routes_through_proxy(client, "https://witness.example/")
        assert not _routes_through_proxy(client, "http://witness.example/")


def test_proxy_url_without_scheme_defaults_to_http(proxy_env) -> None:
    proxy_env("[::1]", proxy="proxy.internal:3128")
    assert environment_proxies()["https://"] == "http://proxy.internal:3128"


def test_unreachable_proxy_fails_as_transport_error_not_at_construction(proxy_env) -> None:
    # Building the client never touches the network; a dead proxy surfaces as an
    # httpx.TransportError on use, which callers already map to provider/witness errors.
    proxy_env("[::1]", proxy="http://127.0.0.1:9")
    with build_client(timeout=2.0) as client:
        with pytest.raises(httpx.TransportError):
            client.get("https://witness.example/")


def test_cidr_entries_are_not_applied_like_httpx(proxy_env) -> None:
    proxy_env("10.0.0.0/8")
    with build_client() as client:
        assert _routes_through_proxy(client, "https://10.1.2.3/")
