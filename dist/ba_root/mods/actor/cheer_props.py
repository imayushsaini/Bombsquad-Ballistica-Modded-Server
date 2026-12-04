# Released under the MIT License. See LICENSE for details.
"""Reusable Ball and Puck props for Cheer Park and other hangout modes."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, override

import bascenev1 as bs
from bascenev1lib.actor.bomb import BombFactory
from bascenev1lib.gameutils import SharedObjects

if TYPE_CHECKING:
    from typing import Any, Sequence


@dataclass
class BallDiedMessage:
    """Informs an activity that a Ball has died."""

    ball: Ball


@dataclass
class PuckDiedMessage:
    """Informs an activity that a Puck has died."""

    puck: Puck


class Ball(bs.Actor):
    """A bouncy, kickable ball prop that resets if knocked out of bounds."""

    def __init__(self, position: Sequence[float] = (0.0, 2.5, 0.0)) -> None:
        super().__init__()
        shared = SharedObjects.get()
        self._spawn_pos = (position[0], position[1] + 1.0, position[2])
        self.last_players_to_touch: dict[int, bs.Player] = {}

        impact_sound = bs.getsound('impactMedium2')
        self._material = bs.Material()
        self._material.add_actions(actions=('modify_part_collision', 'friction', 0.75))
        self._material.add_actions(
            conditions=('they_have_material', shared.pickup_material),
            actions=('modify_part_collision', 'collide', True),
        )
        self._material.add_actions(
            conditions=(
                ('we_are_younger_than', 100),
                'and',
                ('they_have_material', shared.object_material),
            ),
            actions=('modify_node_collision', 'collide', True),
        )
        self._material.add_actions(
            conditions=('they_have_material', shared.footing_material),
            actions=('impact_sound', impact_sound, 2, 0.8),
        )

        self.node = bs.newnode(
            'prop',
            delegate=self,
            attrs={
                'mesh': bs.getmesh('shield'),
                'color_texture': bs.gettexture('eggTex1'),
                'body': 'sphere',
                'reflection': 'soft',
                'body_scale': 1.4,
                'mesh_scale': 0.5,
                'density': 0.25,
                'reflection_scale': [0.12],
                'shadow_size': 0.3,
                'position': self._spawn_pos,
                'materials': [shared.object_material, self._material],
            },
        )

    @override
    def handlemessage(self, msg: Any) -> Any:
        if isinstance(msg, bs.DieMessage):
            if self.node:
                self.node.delete()
            activity = self.getactivity()
            if not activity.expired and not msg.immediate:
                activity.handlemessage(BallDiedMessage(self))
        elif isinstance(msg, bs.OutOfBoundsMessage):
            if self.node:
                self.node.position = self._spawn_pos
        elif isinstance(msg, bs.HitMessage):
            if not self.node:
                return None
            assert msg.force_direction is not None
            self.node.handlemessage(
                'impulse',
                msg.pos[0],
                msg.pos[1],
                msg.pos[2],
                msg.velocity[0],
                msg.velocity[1],
                msg.velocity[2],
                1.0 * msg.magnitude,
                1.0 * msg.velocity_magnitude,
                msg.radius,
                0,
                msg.force_direction[0],
                msg.force_direction[1],
                msg.force_direction[2],
            )
            s_player = msg.get_source_player(bs.Player)
            if s_player is not None:
                activity = self.getactivity()
                if s_player in activity.players:
                    self.last_players_to_touch[s_player.team.id] = s_player
        else:
            return super().handlemessage(msg)
        return None


class Puck(bs.Actor):
    """A heavy hockey-puck prop that resets if knocked out of bounds."""

    def __init__(self, position: Sequence[float] = (0.0, 1.0, 0.0)) -> None:
        super().__init__()
        shared = SharedObjects.get()
        bomb_factory = BombFactory.get()
        self._spawn_pos = (position[0], position[1] + 1.0, position[2])
        self.last_players_to_touch: dict[int, bs.Player] = {}

        puck_mat = bs.Material()
        puck_mat.add_actions(
            conditions=('they_have_material', shared.footing_material),
            actions=('modify_part_collision', 'friction', 9999),
        )
        puck_mat.add_actions(
            conditions=('they_have_material', shared.pickup_material),
            actions=('modify_part_collision', 'collide', True),
        )

        self.node = bs.newnode(
            'prop',
            delegate=self,
            attrs={
                'position': self._spawn_pos,
                'velocity': (0.0, 0.0, 0.0),
                'mesh': bs.getmesh('puck'),
                'light_mesh': bomb_factory.tnt_mesh,
                'body': 'puck',
                'shadow_size': 0.5,
                'gravity_scale': 5.5,
                'color_texture': bs.gettexture('ouyaOButton'),
                'reflection': 'soft',
                'reflection_scale': [0.23],
                'materials': (
                    bomb_factory.bomb_material,
                    shared.footing_material,
                    shared.object_material,
                    puck_mat,
                ),
            },
        )

    @override
    def handlemessage(self, msg: Any) -> Any:
        if isinstance(msg, bs.DieMessage):
            if self.node:
                self.node.delete()
            activity = self.getactivity()
            if not activity.expired and not msg.immediate:
                activity.handlemessage(PuckDiedMessage(self))
        elif isinstance(msg, bs.OutOfBoundsMessage):
            if self.node:
                self.node.position = self._spawn_pos
        else:
            return super().handlemessage(msg)
        return None
