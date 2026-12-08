
"""Welcome banner module visible only to joining client."""

# ba_meta require api 9

from __future__ import annotations
import logging
from typing import TYPE_CHECKING

import bascenev1 as bs
import babase
import bcsbasics
from docui import private_hud

if TYPE_CHECKING:
    from typing import Any

_bg_node: bs.Node | None = None


def nodes_exist() -> bool:
    """Check if the welcome background image node currently exists."""
    global _bg_node
    return _bg_node is not None and _bg_node.exists()


def ensure_nodes() -> bool:
    """Ensure welcome image node exists in session.context, recreating if dead."""
    global _bg_node
    if nodes_exist():
        return True

    session = bs.getsession(doraise=False)
    if session is None:
        return False

    try:
        with session.context:
            if _bg_node is None or not _bg_node.exists():
                _bg_node = bs.newnode(
                    'image',
                    attrs={
                        'fill_screen': False,
                        'front': True,
                        'texture': bcsbasics.textures.welcome.get(),
                        'tilt_translate': -0.3,
                        'has_alpha_channel': False,
                        'color': (1, 1, 1),
                    },
                )
                bs.welcome_bg_node = _bg_node
        return True
    except Exception as e:
        logging.exception(
            f"Error creating welcome banner node in session.context: {e}")
        return False


def is_game_in_progress() -> bool:
    """Returns True if ongoing activity is a game (not join activity or score screen)."""
    activity = bs.get_foreground_host_activity()
    if activity is None or activity.has_ended():
        return False
    if isinstance(activity, bs.ScoreScreenActivity):
        return False
    if isinstance(activity, bs.JoinActivity) or getattr(activity, 'is_joining_activity', False):
        return False
    if not isinstance(activity, bs.GameActivity):
        return False
    return True


def show_welcome_banner(
    client_id: int,
    display_name: str = '',
    duration: float = 3.5,
) -> None:
    """Targeted display of welcome banner to client_id, then revert after duration."""
    if client_id is None or client_id < 0:
        return

    if not ensure_nodes():
        return

    try:
        if _bg_node and _bg_node.exists():
            private_hud.set_node_attr_for_client(
                _bg_node, 'fill_screen', True, client_id
            )
    except Exception as e:
        logging.warning(
            f"Failed to set targeted welcome banner for client {client_id}: {e}"
        )
        return

    def _revert() -> None:
        try:
            if _bg_node and _bg_node.exists():
                private_hud.set_node_attr_for_client(
                    _bg_node, 'fill_screen', False, client_id
                )
        except Exception as e:
            logging.warning(
                f"Failed to revert welcome banner for client {client_id}: {e}"
            )

    babase.apptimer(duration, _revert)


def on_player_entered_server(
    client_id: int,
    display_name: str = '',
    delay: float = 1.0,
    duration: float = 3.5,
) -> None:
    """Hook called when a player enters the server.

    Shows welcome banner only to client_id if ongoing activity is a game.
    """
    if client_id is None or client_id < 0:
        return

    # Check if ongoing activity is game (not join activity or score screen activity)
    if not is_game_in_progress():
        return

    # Ensure nodes exist in session.context
    ensure_nodes()

    def _display() -> None:
        if not is_game_in_progress():
            return
        show_welcome_banner(client_id, display_name, duration=duration)

    if delay > 0:
        babase.apptimer(delay, _display)
    else:
        _display()


# Attempt initialization if session is already running
try:
    ensure_nodes()
except Exception:
    pass
