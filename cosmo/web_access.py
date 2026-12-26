"""LAN console access: the dedicated /api/web view and the rebind it drives.

Maintenance answer A7 (spec section 13) places this endpoint family beside
the generic settings route. The settings keys web_lan and web_token stay
readable and writable through /api/settings; what this module adds is:

  * GET  /api/web -> {lan, token(masked), port, urls}: a read-only summary
    of how the console is currently reachable;
  * POST /api/web {enabled, token?} -> apply the two keys and swap the
    listening socket, so a web_lan flip takes effect without restarting
    the launcher.

The token is masked with the same rule the settings public view uses
(PROGRESS design decision 5): six bullet characters for a non-empty
secret, empty stays empty.
"""

from __future__ import annotations

import socket

from .settings_schema import SettingsValueError
from .settings_store import mask_secret
from .webserver import ApiError


def local_ipv4_addresses() -> list:
    """Non-loopback IPv4 addresses of this host, best effort.

    Two stdlib strategies are tried in order; a machine whose host name
    does not resolve simply falls through to the route-probe socket.
    """
    found = []
    try:
        _, _, addresses = socket.gethostbyname_ex(socket.gethostname())
        found.extend(addresses)
    except OSError:
        pass
    if not found:
        try:
            probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                # a UDP connect sends no packet; it only selects the
                # source address the default route would use
                probe.connect(("192.0.2.1", 9))
                found.append(probe.getsockname()[0])
            finally:
                probe.close()
        except OSError:
            pass
    unique = []
    for address in found:
        if address and not address.startswith("127.") and address not in unique:
            unique.append(address)
    return unique


def console_urls(port: int, lan: bool) -> list:
    """Reachable console URLs: loopback always, LAN addresses when exposed."""
    urls = ["http://127.0.0.1:%d/" % int(port)]
    if lan:
        for address in local_ipv4_addresses():
            urls.append("http://%s:%d/" % (address, int(port)))
    return urls


def build_view(app) -> dict:
    """The GET /api/web payload: current settings plus the live socket."""
    store = app.settings
    lan = bool(store.get("web_lan"))
    port = app.console_port()
    return {
        "lan": lan,
        "token": mask_secret(str(store.get("web_token") or "")),
        "port": port,
        "urls": console_urls(port, lan),
    }


def apply_request(app, body: dict) -> dict:
    """POST /api/web: validate, persist, let the settings listener rebind.

    Returns the refreshed view with an ok flag. A rebind failure is carried
    as rebind_error instead of failing the whole call, because the settings
    write itself already succeeded.
    """
    if not isinstance(body.get("enabled"), bool):
        raise ApiError(400, "enabled must be true or false")
    token = body.get("token")
    if token is not None and not isinstance(token, str):
        raise ApiError(400, "token must be a string when present")
    changes = {"web_lan": body["enabled"]}
    if token is not None:
        changes["web_token"] = token
    try:
        app.settings.update(changes)
    except SettingsValueError as exc:
        raise ApiError(400, str(exc))
    view = build_view(app)
    result = {"ok": True}
    result.update(view)
    if app.rebind_error:
        result["rebind_error"] = app.rebind_error
    return result
