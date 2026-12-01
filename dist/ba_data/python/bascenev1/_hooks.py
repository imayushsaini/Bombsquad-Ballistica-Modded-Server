# Released under the MIT License. See LICENSE for details.
#
"""Snippets of code for use by the c++ layer."""

# (most of these are self-explanatory)
# pylint: disable=missing-function-docstring

from typing import TYPE_CHECKING

import babase

import _bascenev1
from bascenev1._assetref import texture_from_ref

if TYPE_CHECKING:
    from typing import Any

    import bascenev1


def launch_main_menu_session() -> None:
    assert babase.app.classic is not None

    _bascenev1.new_host_session(babase.app.classic.get_main_menu_session())


def _icon_texture(ref: str) -> Optional[bascenev1.Texture]:
    # Our own icons are qualified refs; a mod's set_icon_info() may
    # still pass a legacy texture name, which loads through the same
    # legacy-name path as bs.gettexture() rather than failing.
    if not ref:
        try:
            return _bascenev1.gettexture('neoSpazIcon')
        except Exception:
            return None
    try:
        if ':' in ref:
            return texture_from_ref(ref)
        return _bascenev1.gettexture(ref)
    except Exception:
        try:
            return _bascenev1.gettexture('neoSpazIcon')
        except Exception:
            return None


def _get_player_icon_impl(sessionplayer: bascenev1.SessionPlayer) -> dict[str, Any]:
    try:
        info = sessionplayer.get_icon_info()
    except Exception:
        info = None
    if not isinstance(info, dict):
        return {}
    tex = _icon_texture(info.get('texture', ''))
    tint_tex = _icon_texture(info.get('tint_texture', ''))
    if tex is None or tint_tex is None:
        return {}
    return {
        'texture': tex,
        'tint_texture': tint_tex,
        'tint_color': info.get('tint_color', (1.0, 1.0, 1.0)),
        'tint2_color': info.get('tint2_color', (1.0, 1.0, 1.0)),
        'tint3_color': info.get('tint3_color', (1.0, 1.0, 1.0)),
    }


def get_player_icon(sessionplayer: bascenev1.SessionPlayer) -> dict[str, Any]:
    ctx = None
    try:
        activity = _bascenev1.get_foreground_host_activity()
        if activity is not None:
            ctx = activity.context
        if ctx is None:
            session = _bascenev1.get_foreground_host_session()
            if session is not None:
                ctx = session.context
    except Exception:
        ctx = None

    if ctx is not None:
        with ctx:
            return _get_player_icon_impl(sessionplayer)
    try:
        return _get_player_icon_impl(sessionplayer)
    except Exception:
        return {}


def filter_chat_message(msg: str, client_id: int) -> str | None:
    try:
        import custom_hooks as chooks
    except:
        pass
    """Intercept/filter chat messages.

    Called for all chat messages while hosting.
    Messages originating from the host will have clientID -1.
    Should filter and return the string to be displayed, or return None
    to ignore the message.
    """
    try:
        return chooks.filter_chat_message(msg, client_id)
    except:
        return msg


def bcs_verify_client_account_ip(account_id: str, ip: str, client_id: int) -> str | None:
    try:
        import custom_hooks as chooks
    except:
        pass
    """Verify a client account ID and IP address.

    This is called when a client connects while using BCS servers.
    If you return None, the connection is dropped
    If you return a string, the connection proceeds as normal.
    TODO make this actually do something. For now we have to disconnect client manually

    Here account_id is display_string of account ~ V2 account tag not pb-id (which can be spoofed easily).

    """
    try:
        return chooks.bcs_verify_client_account_ip(account_id, ip, client_id)
    except Exception as e:
        print(e)
        return


def kick_vote_started(by: str, to: str) -> bool:
    """Called from C++ when a kick vote is attempted. Return True to allow or False to reject."""
    by_id = (by or '').strip('"')
    to_id = (to or '').strip('"')
    try:
        import custom_hooks as chooks
        if hasattr(chooks, 'kick_vote_started'):
            res = chooks.kick_vote_started(by_id, to_id)
            if res is not None:
                return bool(res)
    except Exception as e:
        print(f'Error in custom_hooks.kick_vote_started: {e}')
    return True


def host_ui_message_from_host(msg: str) -> None:
    """Handle a host-ui message from the host we're connected to."""
    classic = babase.app.classic
    if classic is not None:
        classic.host_ui.on_message_from_host(msg)


def host_ui_message_from_client(msg: str, client_id: int) -> None:
    """Handle a host-ui message from one of our clients."""
    classic = babase.app.classic
    if classic is not None:
        classic.host_ui.on_message_from_client(msg, client_id)


def local_chat_message(msg: str) -> None:
    classic = babase.app.classic
    assert classic is not None
    party_window = (
        None if classic.party_window is None else classic.party_window()
    )

    if party_window is not None:
        party_window.on_chat_message(msg)


def player_entered_server(
    client_id: int,
    account_id: str,
    display_name: str,
    ip: str,
    device_id: str,
) -> bool | None:
    """Called when a client has successfully authenticated and entered the server."""
    try:
        import custom_hooks as chooks
    except Exception:
        return True

    try:
        if hasattr(chooks, 'player_entered_server'):
            return chooks.player_entered_server(
                client_id=client_id,
                account_id=account_id,
                display_name=display_name,
                ip=ip,
                device_id=device_id,
            )
        if hasattr(chooks, 'on_player_enter_server'):
            return chooks.on_player_enter_server(
                client_id=client_id,
                account_id=account_id,
                display_name=display_name,
                ip=ip,
                device_id=device_id,
            )
    except Exception as e:
        print(f"Error in player_entered_server hook: {e}")
        return True
    return True

