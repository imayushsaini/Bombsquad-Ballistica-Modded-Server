# Released under the MIT License. See LICENSE for details.
#
"""Hooks for C++ layer to use for ClassicAppMode."""

import logging

import babase


def on_engine_will_reset() -> None:
    """Called just before classic resets the engine."""
    from baclassic._appmode import ClassicAppMode

    appmode = babase.app.mode

    # Just pass this along to our mode instance for handling.
    if isinstance(appmode, ClassicAppMode):
        appmode.on_engine_will_reset()
    else:
        logging.error(
            'on_engine_will_reset called without ClassicAppMode active.'
        )


def on_engine_did_reset() -> None:
    """Called just after classic resets the engine."""
    from baclassic._appmode import ClassicAppMode

    appmode = babase.app.mode

    # Just pass this along to our mode instance for handling.
    if isinstance(appmode, ClassicAppMode):
        appmode.on_engine_did_reset()
    else:
        logging.error(
            'on_engine_did_reset called without ClassicAppMode active.'
        )


def request_main_ui() -> None:
    """Called to bring up in-game menu."""

    if babase.app.classic is None:
        logging.exception('Classic not present.')
        return

    babase.app.classic.request_main_ui()


def get_ip_info(ip: str) -> dict:
    """Retrieve IP info from tools.ip_resolver."""
    try:
        from tools import ip_resolver
        return ip_resolver.get_ip_info(ip)
    except Exception:
        logging.exception('Failed to get IP info')
        return {}


def filter_roster_depiction(
    client_id: int,
    account_id: str,
    display_name: str,
    depiction: dict | None,
    flag: str,
) -> dict | str | None:
    """Hook to modify player name depiction in the party window on the fly.

    Called when the server builds the party roster for clients.
    - If it returns None: default depiction (with flag) is used.
    - If it returns a dict: it is serialized into the depiction JSON.
    - If it returns a str: it is used as the depiction JSON directly.
    """
    try:
        import custom_hooks
        if hasattr(custom_hooks, 'filter_roster_depiction'):
            return custom_hooks.filter_roster_depiction(
                client_id=client_id,
                account_id=account_id,
                display_name=display_name,
                depiction=depiction,
                flag=flag,
            )
    except Exception:
        logging.exception('Error in custom_hooks.filter_roster_depiction')
    return None
