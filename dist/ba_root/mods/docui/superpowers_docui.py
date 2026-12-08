# Released under the MIT License. See LICENSE for details.
"""Host DocUI page and pause menu button displaying all superpower triggers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, override
import logging

from efro.dataclassio import ioprepped
from bacommon.docui.routes import DocUIRoute, DocUIRouteError, family_members
import bacommon.docui.v2 as dui2
from baclassic._hostuihandler import HostUIHandler
from baclassic._hostuibutton import HostUIButton
from baclassic._hostuiparts import host_ui_text

import babase
import bascenev1 as bs

import setting
import superpower

if TYPE_CHECKING:
    from typing import Awaitable

logger = logging.getLogger('ba.superpowers_docui')

# (category, display_name, trigger_combo, description)
SUPERPOWER_DOCS: tuple[tuple[str, str, str, str], ...] = (
    (
        'Naruto Powers',
        'Shinra Tensei (Feel Pain)',
        'Punch -> Grab -> Punch',
        'Repulse nearby enemies and bombs with an Almighty Push shockwave.',
    ),
    (
        'Naruto Powers',
        'Chidori',
        'Grab -> Grab -> Punch',
        'Charge lightning in hand, then punch to dash and strike enemies.',
    ),
    (
        'Naruto Powers',
        'Amaterasu',
        'Bomb -> Punch -> Bomb',
        'Ignite black flames on the nearest enemy in front.',
    ),
    (
        'Naruto Powers',
        'Tsukuyomi',
        'Bomb -> Grab -> Bomb',
        'Trap an enemy in a crimson illusion with 3 attacking clones.',
    ),
    (
        'Movement & Custom Powers',
        'Hockey Dash',
        'Jump -> Jump (hold) -> Release',
        'Hold Jump after double-tapping to skate fast with floor sparks.',
    ),
    (
        'Movement & Custom Powers',
        'Air Dash',
        'Jump -> Jump -> Punch -> Punch',
        'Burst forward in mid-air while maintaining height.',
    ),
    (
        'Movement & Custom Powers',
        'Energy Beam',
        'Punch -> Punch -> Grab',
        'Fire a straight cyan energy beam that blasts the first enemy hit.',
    ),
    (
        'Movement & Custom Powers',
        'Ground Slam',
        'Jump -> Bomb -> Bomb',
        'Slam downward from the air to detonate an area shockwave.',
    ),
    (
        'Movement & Custom Powers',
        'Shadow Step',
        'Grab -> Bomb -> Grab',
        'Body-flicker teleport 5m forward in your facing direction.',
    ),
    (
        'Movement & Custom Powers',
        'Frost Nova',
        'Grab -> Punch -> Grab',
        'Release an icy shockwave that freezes and pushes nearby enemies.',
    ),
)


class SuperpowersRoute(DocUIRoute):
    """Family class for Superpowers DocUI routes."""

    @override
    @classmethod
    def get_route_types(cls) -> tuple[type[DocUIRoute], ...]:
        return family_members(AnySuperpowersRoute)


@ioprepped
@dataclass
class SuperpowersMainRoute(SuperpowersRoute, path='/superpowers'):
    """Main DocUI page listing all active superpower triggers."""


AnySuperpowersRoute = SuperpowersMainRoute


def _are_superpowers_enabled() -> bool:
    try:
        if setting.get_settings_data().get('enable_superpowers_for_all', False):
            return True
    except Exception:
        pass
    try:
        act = bs.get_foreground_host_activity()
        if act is not None and getattr(act, 'allow_all_superpowers', False):
            return True
    except Exception:
        pass
    return False


class SuperpowersHostUIHandler(HostUIHandler):
    """Serves the Superpowers trigger reference DocUI page."""

    def __init__(self, prev_handler: HostUIHandler | None = None) -> None:
        super().__init__()
        self.prev_handler = prev_handler

    @override
    def fulfill_request(
        self, request: dui2.Request, client_id: int
    ) -> dui2.Response | Awaitable[dui2.Response]:
        try:
            route = SuperpowersRoute.from_request(request)
        except DocUIRouteError:
            if self.prev_handler is not None:
                return self.prev_handler.fulfill_request(request, client_id)
            return super().fulfill_request(request, client_id)

        if isinstance(route, SuperpowersMainRoute):
            return self._build_superpowers_page()
        raise DocUIRouteError(f'Unknown route: {route}')

    def _build_superpowers_page(self) -> dui2.Response:
        rows: list[dui2.Row] = []

        if not _are_superpowers_enabled():
            rows.append(
                dui2.TitleRow(
                    text=host_ui_text('Superpowers Disabled'),
                    size=dui2.TitleSize.HEADING,
                    color=(1.0, 0.4, 0.4, 1.0),
                    attach=False,
                )
            )
            rows.append(
                dui2.SubtitleRow(
                    text=host_ui_text(
                        'Superpowers are currently disabled in server settings.'
                    ),
                    attach=False,
                )
            )
        else:
            rows.append(
                dui2.TitleRow(
                    text=host_ui_text('Superpower Triggers'),
                    size=dui2.TitleSize.HEADING,
                    attach=False,
                )
            )
            rows.append(
                dui2.SubtitleRow(
                    text=host_ui_text(
                        f'{len(superpower.POWER_REGISTRY)} powers active. '
                        'Press the button combos below in sequence:'
                    ),
                    attach=False,
                )
            )

            last_category: str | None = None
            for category, name, combo, desc in SUPERPOWER_DOCS:
                if category != last_category:
                    last_category = category
                    rows.append(
                        dui2.TitleRow(
                            text=host_ui_text(category),
                            size=dui2.TitleSize.HEADING,
                            color=(0.45, 0.85, 1.0, 1.0),
                            attach=False,
                        )
                    )
                rows.append(
                    dui2.TitleRow(
                        text=host_ui_text(f'{name}  [{combo}]'),
                        color=(1.0, 0.9, 0.45, 1.0),
                        attach=False,
                    )
                )
                rows.append(
                    dui2.SubtitleRow(
                        text=host_ui_text(desc),
                        attach=False,
                    )
                )

        rows.append(
            dui2.ButtonRow(
                buttons=[
                    dui2.Button(
                        label=host_ui_text('Refresh'),
                        action=SuperpowersMainRoute().replace(),
                        color=(0.22, 0.45, 0.75, 1.0),
                        size=(140.0, 36.0),
                    )
                ],
                layout=dui2.ButtonRowLayout.FIXED,
            )
        )

        return dui2.Response(
            page=dui2.Page(
                title=host_ui_text('Superpowers'),
                rows=rows,
                center_vertically=False,
            )
        )


def setup_superpowers_host_ui() -> None:
    """Install the Superpowers DocUI handler and pause menu button when enabled."""
    try:
        classic = getattr(babase.app, 'classic', None)
        if classic is None or getattr(classic, 'host_ui', None) is None:
            return

        host_ui = classic.host_ui
        if not isinstance(host_ui.handler, SuperpowersHostUIHandler):
            host_ui.handler = SuperpowersHostUIHandler(host_ui.handler)

        if not _are_superpowers_enabled():
            return

        current_buttons = host_ui.get_buttons()
        has_btn = any(
            getattr(b, 'label', None) == 'Superpowers'
            or (
                getattr(getattr(b, 'browse', None), 'request', None) is not None
                and getattr(b.browse.request, 'path', '').startswith('/superpowers')
            )
            for b in current_buttons
        )
        if not has_btn:
            current_buttons.append(
                HostUIButton(
                    label='Superpowers',
                    browse=SuperpowersMainRoute().browse(
                        layout=dui2.WindowLayout.WIDE_TALL,
                    ),
                    placement='in_game_menu',
                )
            )
            host_ui.set_buttons(current_buttons)
            logger.info('Registered Superpowers button on host_ui in-game menu.')
    except Exception as exc:
        logger.exception('Failed to setup superpowers host UI: %s', exc)
