# Released under the MIT License. See LICENSE for details.
"""Reusable MagicBox actor (floaty TNT-style crate)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, override

import bascenev1 as bs
from bascenev1lib.actor.bomb import Bomb

if TYPE_CHECKING:
    from typing import Any, Callable, Sequence


@dataclass
class MagicBoxDiedMessage:
    """Informs an activity that a MagicBox has died."""

    box: MagicBox


class MagicBox(Bomb):
    """A pickable TNT crate that floats upward when held by players."""

    def __init__(
        self,
        position: Sequence[float] = (0.0, 1.0, 0.0),
        velocity: Sequence[float] = (0.0, 0.0, 0.0),
        blast_radius: float = 2.0,
        source_player: bs.Player | None = None,
        owner: bs.Node | None = None,
        texture_name: str = 'tnt',
        on_die: Callable[[MagicBox], Any] | None = None,
    ) -> None:
        super().__init__(
            position=position,
            velocity=velocity,
            bomb_type='tnt',
            blast_radius=blast_radius,
            source_player=source_player,
            owner=owner,
        )
        assert self.node
        self.node.color_texture = bs.gettexture(texture_name)  # type: ignore[attr-defined]

        self._light = bs.newnode(
            'light',
            owner=self.node,
            attrs={
                'intensity': -0.1,
                'radius': 0.3,
                'color': (0.2, 0.2, 0.2),
            },
        )
        self.node.connectattr('position', self._light, 'position')

        self._holders: set[bs.Node] = set()
        self._is_dead = False
        self._on_die = on_die
        self._floatyness_update_pending = False

    @property
    def held_by(self) -> int:
        """Number of living nodes currently holding this box."""
        self._holders = {n for n in self._holders if n}
        return len(self._holders)

    def update_floatyness(self) -> None:
        """Animate upward extra acceleration based on how many players hold it."""
        if not self.node:
            return
        old_y = self.node.extra_acceleration[1]  # type: ignore[attr-defined]
        count = self.held_by
        new_y = 0.0 if count <= 0 else (39.0 if count == 1 else 19.0 + 20.0 * count)
        duration = 0.3 if old_y >= new_y else 1.0
        bs.animate_array(
            self.node,
            'extra_acceleration',
            3,
            {0.0: (0.0, old_y, 0.0), duration: (0.0, new_y, 0.0)},
        )

    def _schedule_floatyness_update(self) -> None:
        if self._floatyness_update_pending:
            return
        self._floatyness_update_pending = True
        bs.timer(0.0, bs.WeakCallStrict(self._run_floatyness_update))

    def _run_floatyness_update(self) -> None:
        self._floatyness_update_pending = False
        self.update_floatyness()

    @override
    def handlemessage(self, msg: Any) -> Any:
        if isinstance(msg, bs.PickedUpMessage):
            if msg.node:
                self._holders.add(msg.node)
            self._schedule_floatyness_update()
        elif isinstance(msg, bs.DroppedMessage):
            self._holders.discard(msg.node)
            self._schedule_floatyness_update()
        elif isinstance(msg, bs.HitMessage):
            if msg.radius > 0.0 and msg.velocity_magnitude > 0.0:
                msg.radius = 0.0
        elif isinstance(msg, bs.DieMessage):
            if not self._is_dead:
                self._is_dead = True
                if self._on_die is not None:
                    self._on_die(self)
                elif not msg.immediate:
                    activity = self.getactivity()
                    if not activity.expired:
                        activity.handlemessage(MagicBoxDiedMessage(self))
        return super().handlemessage(msg)
