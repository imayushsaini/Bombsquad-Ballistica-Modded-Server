# Released under the MIT License. See LICENSE for details.
# Author: Dliwk (ported to bascenev1 API 9)
"""Reusable Katana weapon actor that unleashes a damaging energy slash arc."""

from __future__ import annotations

from math import sqrt
from typing import TYPE_CHECKING, override

import bascenev1 as bs
from bascenev1lib.actor.spaz import Spaz
from bascenev1lib.gameutils import SharedObjects

if TYPE_CHECKING:
    from typing import Any


class Katana:
    """Weapon controller that binds a katana slash to a Spaz punch callback."""

    def __init__(self, cooldown: float = 0.6) -> None:
        self.cooldown = cooldown
        self.last_slash: float = 0.0

    def give(self, spaz: Spaz) -> None:
        """Equip this katana on the given Spaz."""
        spaz.punch_callback = self.slash
        self.last_slash = bs.time()

    def slash(self, spaz: Spaz) -> None:
        """Trigger a katana slash arc in front of the Spaz."""
        if not spaz.node:
            return
        if spaz.node.knockout or spaz.node.frozen:
            return
        now = bs.time()
        if now - self.last_slash <= self.cooldown:
            return
        self.last_slash = now
        Whiplash(spaz.node).autoretain()


class WhiplashHitMessage:
    """Sent when a Katana slash region overlaps a target."""


class Whiplash(bs.Actor):
    """Animated sweeping slash arc that deals punch damage to hit targets."""

    def __init__(self, owner: bs.Node) -> None:
        super().__init__()
        self.owner = owner
        self.color = self.owner.color
        self.duration = 0.25
        self.anim_count = 20
        self.blast_radius = 0.5
        self.radius = 1.5
        self.hit_nodes: list[bs.Node] = []

        shared = SharedObjects.get()
        self.collide_material = bs.Material()
        self.collide_material.add_actions(
            conditions=(
                ('they_have_material', shared.player_material),
                'or',
                ('they_have_material', shared.object_material),
            ),
            actions=(
                ('modify_part_collision', 'collide', True),
                ('modify_part_collision', 'physical', False),
                ('message', 'our_node', 'at_connect', WhiplashHitMessage()),
            ),
        )

        bs.timer(0.0, bs.WeakCallStrict(self._spark, 0))

    def _spark(self, i: int = 0) -> None:
        if not self.owner:
            return

        ratio = i / self.anim_count
        radius = self.radius
        pos = bs.Vec3(self.owner.position) + bs.Vec3(0.0, ratio + 0.2, 0.0)

        direction_vec = (
            bs.Vec3(self.owner.position_center)
            - bs.Vec3(self.owner.position_forward)
        )
        direction_vec.y = 0.0
        if direction_vec.length() <= 1e-5:
            return
        f = direction_vec.normalized()
        u = bs.Vec3(0.0, 1.0, 0.0)
        r = f.cross(u).normalized()
        u = r.cross(f).normalized()

        start = pos + u * radius
        end = pos - u * radius
        t = self.duration / self.anim_count
        cosine = abs(0.5 - ratio) * 2.0
        sine = sqrt(max(0.0, 1.0 - cosine**2))
        slash_pos = start + (end - start) * ratio + (f * (1.0 + radius * 0.25)) * sine * radius

        anim = {0.0: tuple(slash_pos), t: tuple(slash_pos)}
        if i == 0:
            anim[0.0] = tuple(start)

        exp = bs.NodeActor(
            bs.newnode(
                'explosion',
                delegate=self,
                attrs={
                    'position': slash_pos,
                    'radius': self.blast_radius,
                    'color': self.color,
                },
            )
        )
        reg = bs.NodeActor(
            bs.newnode(
                'region',
                delegate=self,
                attrs={
                    'position': slash_pos,
                    'type': 'sphere',
                    'scale': (
                        self.blast_radius,
                        self.blast_radius,
                        self.blast_radius,
                    ),
                    'materials': (self.collide_material,),
                },
            )
        )
        bs.animate_array(exp.node, 'position', 3, anim)
        bs.animate_array(reg.node, 'position', 3, anim)
        bs.timer(0.25, bs.WeakCallStrict(exp.handlemessage, bs.DieMessage()))
        bs.timer(0.25, bs.WeakCallStrict(reg.handlemessage, bs.DieMessage()))
        exp.autoretain()
        reg.autoretain()

        if i < self.anim_count - 1:
            bs.timer(t, bs.WeakCallStrict(self._spark, i + 1))

    @override
    def handlemessage(self, msg: Any) -> Any:
        if isinstance(msg, bs.DieMessage):
            return None
        if isinstance(msg, WhiplashHitMessage):
            try:
                collision = bs.getcollision()
                node = collision.opposingnode
                srcn = collision.sourcenode
            except bs.NotFoundError:
                return None
            if not self.owner or not node or node is self.owner or node in self.hit_nodes:
                return None
            self.hit_nodes.append(node)

            delegate = self.owner.getdelegate(object)
            source_player = (
                delegate.getplayer(bs.Player, doraise=False)
                if isinstance(delegate, Spaz)
                else None
            )
            direction_vec = (
                bs.Vec3(self.owner.position_center)
                - bs.Vec3(self.owner.position_forward)
            )
            direction_vec.y = 0.0
            direction = (
                tuple(direction_vec.normalized())
                if direction_vec.length() > 1e-5
                else (1.0, 0.0, 0.0)
            )
            ang = getattr(self.owner, 'punch_momentum_angular', 0.0)
            magnitude = max(250.0, 250.0 * (ang + 1.0))
            node.handlemessage(
                bs.HitMessage(
                    pos=srcn.position,
                    velocity=direction,
                    magnitude=magnitude,
                    velocity_magnitude=10.0,
                    radius=0.0,
                    srcnode=srcn,
                    source_player=source_player,
                    force_direction=direction,
                    hit_type='punch',
                )
            )
            return None
        return super().handlemessage(msg)
