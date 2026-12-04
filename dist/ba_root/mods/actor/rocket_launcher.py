# Released under the MIT License. See LICENSE for details.
# Author: Dliwk (ported to bascenev1 API 9)
"""Reusable RocketLauncher weapon actor that fires exploding rockets."""

from __future__ import annotations

from typing import TYPE_CHECKING, override

import bascenev1 as bs
from bascenev1lib.actor.bomb import Blast
from bascenev1lib.gameutils import SharedObjects

if TYPE_CHECKING:
    from typing import Any, Sequence
    from bascenev1lib.actor.spaz import Spaz


class RocketFactory:
    """Shared materials for Rocket projectiles within an activity."""

    _STORENAME = bs.storagename()

    def __init__(self) -> None:
        shared = SharedObjects.get()
        self.ball_material = bs.Material()

        self.ball_material.add_actions(
            conditions=(
                (('we_are_younger_than', 5), 'or', ('they_are_younger_than', 5)),
                'and',
                ('they_have_material', shared.object_material),
            ),
            actions=('modify_node_collision', 'collide', False),
        )
        self.ball_material.add_actions(
            conditions=('they_have_material', shared.pickup_material),
            actions=('modify_part_collision', 'use_node_collide', False),
        )
        self.ball_material.add_actions(
            actions=('modify_part_collision', 'friction', 0)
        )
        self.ball_material.add_actions(
            conditions=(
                ('they_have_material', shared.footing_material),
                'or',
                ('they_have_material', shared.object_material),
            ),
            actions=('message', 'our_node', 'at_connect', ImpactMessage()),
        )

    @classmethod
    def get(cls) -> RocketFactory:
        """Return the shared RocketFactory for the current activity."""
        activity = bs.getactivity()
        factory = activity.customdata.get(cls._STORENAME)
        if factory is None:
            factory = cls()
            activity.customdata[cls._STORENAME] = factory
        assert isinstance(factory, RocketFactory)
        return factory


class ImpactMessage:
    """Sent when a Rocket collides with world geometry or objects."""


class RocketLauncher:
    """Weapon controller that binds rocket firing to a Spaz punch callback."""

    def __init__(self, cooldown: float = 0.6) -> None:
        self.cooldown = cooldown
        self.last_shot: float = 0.0

    def give(self, spaz: Spaz) -> None:
        """Equip this rocket launcher on the given Spaz."""
        spaz.punch_callback = self.shot
        self.last_shot = bs.time()

    def shot(self, spaz: Spaz) -> None:
        """Launch a rocket in the direction the Spaz is facing."""
        if not spaz.node:
            return
        now = bs.time()
        if now - self.last_shot <= self.cooldown:
            return
        self.last_shot = now

        center = spaz.node.position_center
        forward = spaz.node.position_forward
        direction = bs.Vec3(
            center[0] - forward[0],
            0.0,
            center[2] - forward[2],
        )
        if direction.length() <= 1e-5:
            return

        vel = direction.normalized() * 10.0
        source_player = spaz.getplayer(bs.Player, doraise=False)
        Rocket(
            position=spaz.node.position,
            velocity=vel,
            source_player=source_player,
            color=spaz.node.color,
        ).autoretain()


class Rocket(bs.Actor):
    """Rocket projectile that leaves an explosion trail and detonates on impact."""

    def __init__(
        self,
        position: Sequence[float] = (0.0, 5.0, 0.0),
        velocity: Sequence[float] = (1.0, 0.0, 0.0),
        source_player: bs.Player | None = None,
        color: Sequence[float] = (1.0, 0.2, 0.2),
    ) -> None:
        super().__init__()
        self.source_player = source_player
        self._color = tuple(color)
        factory = RocketFactory.get()
        shared = SharedObjects.get()

        self.node = bs.newnode(
            'prop',
            delegate=self,
            attrs={
                'position': position,
                'velocity': velocity,
                'mesh': bs.getmesh('impactBomb'),
                'body': 'sphere',
                'color_texture': bs.gettexture('bunnyColor'),
                'mesh_scale': 0.2,
                'is_area_of_interest': True,
                'body_scale': 0.8,
                'materials': [shared.object_material, factory.ball_material],
            },
        )
        self.node.extra_acceleration = (
            self.node.velocity[0] * 200.0,
            0.0,
            self.node.velocity[2] * 200.0,
        )

        self._life_timer: bs.Timer | None = bs.Timer(
            5.0, bs.WeakCallStrict(self.handlemessage, bs.DieMessage())
        )
        self._emit_timer: bs.Timer | None = bs.Timer(
            0.03, bs.WeakCallStrict(self.emit), repeat=True
        )
        self.base_pos_y = self.node.position[1]
        bs.camerashake(0.2)

    def emit(self) -> None:
        """Emit spark and explosion trail particles along the rocket path."""
        if not self.node:
            return
        bs.emitfx(
            position=self.node.position,
            scale=0.4,
            spread=0.01,
            chunk_type='spark',
        )
        self.node.position = (
            self.node.position[0],
            self.base_pos_y,
            self.node.position[2],
        )
        bs.newnode(
            'explosion',
            owner=self.node,
            attrs={
                'position': self.node.position,
                'radius': 0.2,
                'color': self._color,
            },
        )

    @override
    def handlemessage(self, msg: Any) -> Any:
        if isinstance(msg, ImpactMessage):
            if self.node:
                self.node.handlemessage(bs.DieMessage())
        elif isinstance(msg, bs.DieMessage):
            self._emit_timer = None
            self._life_timer = None
            if self.node:
                Blast(
                    position=self.node.position,
                    blast_radius=2.0,
                    source_player=self.source_player,
                ).autoretain()
                self.node.delete()
        elif isinstance(msg, bs.OutOfBoundsMessage):
            self.handlemessage(bs.DieMessage())
        else:
            return super().handlemessage(msg)
        return None
