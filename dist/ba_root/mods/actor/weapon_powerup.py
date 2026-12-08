# Released under the MIT License. See LICENSE for details.
"""Custom weapon powerup box and shared weapon-granting helpers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, override

import bascenev1 as bs
from bascenev1lib.actor.popuptext import PopupText
from bascenev1lib.actor.powerupbox import DEFAULT_POWERUP_INTERVAL, PowerupBoxFactory
from bascenev1lib.actor.spaz import Spaz
from bascenev1lib.gameutils import SharedObjects

from actor.katana import Katana
from actor.railgun import Railgun
from actor.rocket_launcher import RocketLauncher
import setting

if TYPE_CHECKING:
    from typing import Any, Callable, Sequence


WEAPON_SPECS: dict[str, tuple[type[Railgun | RocketLauncher | Katana], str, str, tuple[float, float, float]]] = {
    'railgun': (Railgun, 'Railgun', 'tex_ice_bombs', (0.3, 0.9, 1.0)),
    'rocket_launcher': (RocketLauncher, 'Rocket Launcher', 'tex_impact_bombs', (1.0, 0.45, 0.2)),
    'katana': (Katana, 'Katana', 'tex_punch', (1.0, 0.85, 0.3)),
}


def are_custom_weapons_enabled() -> bool:
    """Return whether custom weapons are enabled in server settings."""
    try:
        return bool(setting.get_settings_data().get('enable_custom_weapons', True))
    except Exception:
        return True


def give_weapon(spaz: Spaz, weapon_type: str, *, force: bool = False) -> bool:
    """Equip a custom weapon on a Spaz if enabled in settings (or forced).

    Returns True if the weapon was granted, False otherwise.
    """
    if not force and not are_custom_weapons_enabled():
        return False
    spec = WEAPON_SPECS.get(weapon_type)
    if spec is None:
        raise ValueError(f'Unknown weapon_type: {weapon_type!r}')
    if not spaz.node:
        return False
    weapon_cls, _label, _tex_attr, _color = spec
    weapon_cls().give(spaz)
    return True


@dataclass
class WeaponPowerupDiedMessage:
    """Informs an activity that a WeaponPowerupBox has been collected or expired."""

    box: WeaponPowerupBox
    weapon_type: str


class _TouchedMessage:
    """Internal collision message when a Spaz touches a WeaponPowerupBox."""


class WeaponPowerupBox(bs.Actor):
    """A pickable powerup box that equips a custom weapon (railgun, rocket_launcher, katana)."""

    def __init__(
        self,
        position: Sequence[float] = (0.0, 1.0, 0.0),
        weapon_type: str = 'railgun',
        expire: bool = True,
        force_enable: bool = False,
        on_die: Callable[[WeaponPowerupBox], Any] | None = None,
    ) -> None:
        super().__init__()
        if weapon_type not in WEAPON_SPECS:
            raise ValueError(f'Invalid weapon_type: {weapon_type!r}')

        self.weapon_type = weapon_type
        self._force_enable = force_enable
        self._on_die = on_die
        self._powers_given = False
        self._is_dead = False

        shared = SharedObjects.get()
        factory = PowerupBoxFactory.get()
        _cls, label, tex_attr, color = WEAPON_SPECS[weapon_type]
        tex = getattr(factory, tex_attr)

        self._pickup_material = bs.Material()
        self._pickup_material.add_actions(
            conditions=('they_have_material', factory.powerup_accept_material),
            actions=(
                ('modify_part_collision', 'collide', True),
                ('modify_part_collision', 'physical', False),
                ('message', 'our_node', 'at_connect', _TouchedMessage()),
            ),
        )

        self.node = bs.newnode(
            'prop',
            delegate=self,
            attrs={
                'body': 'box',
                'position': position,
                'mesh': factory.mesh,
                'light_mesh': factory.mesh_simple,
                'shadow_size': 0.5,
                'color_texture': tex,
                'reflection': 'powerup',
                'reflection_scale': [1.0],
                'materials': (
                    factory.powerup_material,
                    self._pickup_material,
                    shared.object_material,
                ),
            },
        )

        self._label_node = bs.newnode(
            'text',
            owner=self.node,
            attrs={
                'text': label,
                'in_world': True,
                'shadow': 1.0,
                'flatness': 1.0,
                'color': color,
                'scale': 0.016,
                'h_align': 'center',
            },
        )
        self._offset_node = bs.newnode(
            'math',
            owner=self.node,
            attrs={'input1': (0.0, 0.75, 0.0), 'operation': 'add'},
        )
        self.node.connectattr('position', self._offset_node, 'input2')
        self._offset_node.connectattr('output', self._label_node, 'position')

        curve = bs.animate(self.node, 'mesh_scale', {0: 0, 0.14: 1.6, 0.2: 1})
        bs.timer(0.2, curve.delete)

        if expire:
            bs.timer(
                DEFAULT_POWERUP_INTERVAL - 2.5,
                bs.WeakCallStrict(self._start_flashing),
            )
            bs.timer(
                DEFAULT_POWERUP_INTERVAL - 1.0,
                bs.WeakCallStrict(self.handlemessage, bs.DieMessage()),
            )

    @override
    def exists(self) -> bool:
        return bool(self.node)

    def _start_flashing(self) -> None:
        if self.node:
            self.node.flashing = True

    def _apply_pickup(self, spaz: Spaz) -> None:
        if self._is_dead or not self.node or not spaz.is_alive():
            self._powers_given = False
            return
        if not give_weapon(spaz, self.weapon_type, force=self._force_enable):
            self._powers_given = False
            return
        factory = PowerupBoxFactory.get()
        factory.powerup_sound.play(3, position=self.node.position)
        _cls, label, _tex, color = WEAPON_SPECS[self.weapon_type]
        PopupText(
            f'{label}!',
            color=color,
            scale=1.2,
            position=self.node.position,
        ).autoretain()
        self.handlemessage(bs.DieMessage())

    @override
    def handlemessage(self, msg: Any) -> Any:
        if isinstance(msg, _TouchedMessage):
            if self._powers_given or not self.node:
                return None
            try:
                opposing = bs.getcollision().opposingnode
            except bs.NotFoundError:
                return None
            delegate = opposing.getdelegate(object) if opposing else None
            if not isinstance(delegate, Spaz) or not delegate.is_alive():
                return None
            self._powers_given = True
            bs.timer(0.0, bs.WeakCallStrict(self._apply_pickup, delegate))

        elif isinstance(msg, bs.DieMessage):
            if not self._is_dead:
                self._is_dead = True
                if self.node:
                    if msg.immediate:
                        self.node.delete()
                    else:
                        bs.animate(self.node, 'mesh_scale', {0: 1, 0.1: 0})
                        bs.timer(0.1, self.node.delete)
                if self._on_die is not None:
                    self._on_die(self)
                elif not msg.immediate:
                    activity = self.getactivity()
                    if not activity.expired:
                        activity.handlemessage(
                            WeaponPowerupDiedMessage(self, self.weapon_type)
                        )

        elif isinstance(msg, bs.OutOfBoundsMessage):
            if not self._is_dead:
                self.handlemessage(bs.DieMessage())

        elif isinstance(msg, bs.HitMessage):
            if not self._is_dead and msg.hit_type != 'punch':
                self.handlemessage(bs.DieMessage())
        else:
            return super().handlemessage(msg)
        return None
