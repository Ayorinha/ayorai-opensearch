"""httpx clients that read the proxy environment without crashing on valid entries.

httpx (0.28 and 0.29) turns each ``NO_PROXY`` entry into a URL pattern when a
client is built. An IPv6 entry written in brackets, such as ``[::1]``, becomes
``all://[[::1]]`` and the constructor raises ``httpx.InvalidURL`` (``Invalid
port: ':1]'``) whenever a proxy variable is also set. Bracketed IPv6 entries are
common (curl accepts them), so a deployment behind a proxy could not build the
witness or OpenSearch clients at all.

``build_client`` keeps httpx's own proxy semantics (``HTTP_PROXY``,
``HTTPS_PROXY``, ``ALL_PROXY``, ``NO_PROXY`` with ``*``, domains, IPv4 and IPv6
hosts) and the ``SSL_CERT_FILE``/``SSL_CERT_DIR`` trust settings. Like httpx, it
does not apply CIDR ranges: an entry such as ``10.0.0.0/8`` matches no host. It
differs only in that it removes the brackets of an IPv6 entry and skips, with a
warning, an entry httpx cannot parse, instead of refusing to build the client.
"""

from __future__ import annotations

import ipaddress
import logging
from typing import Any
from urllib.request import getproxies

import httpx

_LOG = logging.getLogger(__name__)


def _is_ip(hostname: str, kind: type[ipaddress.IPv4Address | ipaddress.IPv6Address]) -> bool:
    try:
        kind(hostname.split("/")[0])
    except ValueError:
        return False
    return True


def _no_proxy_pattern(entry: str) -> str:
    """Return the httpx mount pattern for one ``NO_PROXY`` entry (httpx's rules)."""
    if "://" in entry:
        return entry
    if entry.startswith("[") and entry.endswith("]"):
        entry = entry[1:-1]
    if _is_ip(entry, ipaddress.IPv4Address) or entry.lower() == "localhost":
        return f"all://{entry}"
    if _is_ip(entry, ipaddress.IPv6Address):
        return f"all://[{entry}]"
    return f"all://*{entry}"


def _valid_pattern(pattern: str) -> bool:
    # httpx.Client parses every mount key with httpx.URL; a key it rejects would
    # make the whole client fail to build.
    try:
        httpx.URL(pattern)
    except (httpx.InvalidURL, ValueError):
        return False
    return True


def environment_proxies() -> dict[str, str | None]:
    """Map httpx mount patterns to proxy URLs (``None`` = no proxy) from the env."""
    info = getproxies()
    mounts: dict[str, str | None] = {}
    for scheme in ("http", "https", "all"):
        value = info.get(scheme)
        if value:
            mounts[f"{scheme}://"] = value if "://" in value else f"http://{value}"
    for raw in info.get("no", "").split(","):
        entry = raw.strip()
        if entry == "*":
            return {}
        if not entry:
            continue
        pattern = _no_proxy_pattern(entry)
        if _valid_pattern(pattern):
            mounts[pattern] = None
        else:
            _LOG.warning("ignoring NO_PROXY entry that httpx cannot parse: %r", entry)
    return mounts


def build_client(*, transport: httpx.BaseTransport | None = None, **kwargs: Any) -> httpx.Client:
    """Build an ``httpx.Client`` that honours the proxy environment safely.

    With an injected ``transport`` httpx ignores proxy variables, so the client
    is built unchanged. Otherwise environment proxies are mounted explicitly and
    httpx's own environment parsing is turned off.
    """
    if transport is not None:
        return httpx.Client(transport=transport, **kwargs)
    verify = httpx.create_ssl_context(trust_env=True)
    mounts: dict[str, httpx.BaseTransport | None] = {
        pattern: None if proxy is None else httpx.HTTPTransport(proxy=proxy, verify=verify)
        for pattern, proxy in environment_proxies().items()
    }
    return httpx.Client(trust_env=False, verify=verify, mounts=mounts, **kwargs)
