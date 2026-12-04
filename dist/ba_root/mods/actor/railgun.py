# Released under the MIT License. See LICENSE for details.
# Author: Dliwk (ported to bascenev1 API 9)
"""Reusable Railgun weapon actor that fires an instant beam of explosion nodes."""

from __future__ import annotations

from typing import TYPE_CHECKING, override

import bascenev1 as bs
from bascenev1lib.actor.bomb import Blast

if TYPE_CHECKING:
    from typing import Any, Sequence
    from bascenev1lib.actor.spaz import Spaz


class Railgun:
    """Weapon controller that binds a railgun shot to a Spaz punch callback."""

    def __init__(self, cooldown: float = 0.6) -> None:
        self.cooldown = cooldown
        self.last_shot: float = 0.0

    def give(self, spaz: Spaz) -> None:
        """Equip this railgun on the given Spaz."""
        spaz.punch_callback = self.shot
        self.last_shot = bs.time()

    def shot(self, spaz: Spaz) -> None:
        """Fire a railgun beam in the direction the Spaz is facing."""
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

        source_player = spaz.getplayer(bs.Player, doraise=False)
        RailBullet(
            position=spaz.node.position,
            direction=direction,
            source_player=source_player,
            owner_node=spaz.node,
            color=spaz.node.color,
        ).autoretain()


class RailBullet(bs.Actor):
    """Instantaneous railgun beam composed of explosion nodes."""

    def __init__(
        self,
        position: Sequence[float] = (0.0, 5.0, 0.0),
        direction: Sequence[float] = (1.0, 0.0, 0.0),
        source_player: bs.Player | None = None,
        owner_node: bs.Node | None = None,
        color: Sequence[float] = (1.0, 1.0, 1.0),
        max_steps: int = 60,
        step_size: float = 0.5,
    ) -> None:
        super().__init__()
        self._color = tuple(color)
        self.source_player = source_player
        self.owner_node = owner_node

        self.node = bs.newnode(
            'light',
            delegate=self,
            attrs={
                'position': position,
                'color': self._color,
                'radius': 0.0,
            },
        )
        self._life_timer = bs.Timer(
            0.5, bs.WeakCallStrict(self.handlemessage, bs.DieMessage())
        )

        dir_vec = bs.Vec3(direction)
        if dir_vec.length() <= 1e-5:
            return
        step = dir_vec.normalized() * step_size
        pos = bs.Vec3(position)

        spaz_nodes = [
            n
            for n in bs.getnodes()
            if n and n.getnodetype() == 'spaz' and n != self.owner_node
        ]

        for _ in range(max_steps):
            bs.newnode(
                'explosion',
                owner=self.node,
                attrs={
                    'position': pos,
                    'radius': 0.2,
                    'color': self._color,
                },
            )
            hit_target = False
            for target_node in spaz_nodes:
                if not target_node:
                    continue
                if (pos - bs.Vec3(target_node.position)).length() >= 1.0:
                    continue

                delegate = target_node.getdelegate(object)
                target_player = (
                    delegate.getplayer(bs.Player, doraise=False)
                    if delegate is not None and hasattr(delegate, 'getplayer')
                    else None
                )
                if (
                    self.source_player is not None
                    and target_player is self.source_player
                ):
                    continue

                hit_target = True
                same_team = (
                    self.source_player is not None
                    and target_player is not None
                    and target_player.team is self.source_player.team
                )
                if not same_team:
                    target_node.handlemessage(bs.FreezeMessage())
                    Blast(
                        position=target_node.position,
                        blast_radius=1.0,
                        source_player=self.source_player,
                    ).autoretain()
                break

            if hit_target:
                break
            pos = pos + step

    @override
    def handlemessage(self, msg: Any) -> Any:
        if isinstance(msg, bs.DieMessage):
            self._life_timer = None
            if self.node:
                self.node.delete()
        elif isinstance(msg, bs.OutOfBoundsMessage):
            self.handlemessage(bs.DieMessage())
        else:
            return super().handlemessage(msg)
        return None
