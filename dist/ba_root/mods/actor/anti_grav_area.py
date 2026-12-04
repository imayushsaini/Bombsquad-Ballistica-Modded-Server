# Released under the MIT License. See LICENSE for details.
"""Reusable AntiGravArea actor that lifts players inside a spherical region."""

from __future__ import annotations

import random
from typing import TYPE_CHECKING, override

import bascenev1 as bs
from bascenev1lib.gameutils import SharedObjects

if TYPE_CHECKING:
    from typing import Any, Sequence


class AntiGravArea(bs.Actor):
    """Spherical anti-gravity zone that applies upward impulses to players."""

    def __init__(
        self,
        position: Sequence[float] = (0.0, 1.0, 0.0),
        radius: float = 2.8,
        duration: float | None = 60.0,
    ) -> None:
        super().__init__()
        shared = SharedObjects.get()
        self.position = (position[0], position[1] + 1.5, position[2])
        self.radius = radius
        self._active_nodes: set[bs.Node] = set()

        self._material = bs.Material()
        self._material.add_actions(
            conditions=('they_have_material', shared.player_material),
            actions=(
                ('modify_part_collision', 'collide', True),
                ('modify_part_collision', 'physical', False),
                ('call', 'at_connect', bs.WeakCallStrict(self._on_enter)),
                ('call', 'at_disconnect', bs.WeakCallStrict(self._on_exit)),
            ),
        )

        self.node = bs.newnode(
            'region',
            delegate=self,
            attrs={
                'position': self.position,
                'scale': (self.radius, self.radius, self.radius),
                'type': 'sphere',
                'materials': [self._material],
            },
        )
        bs.animate_array(
            self.node,
            'scale',
            3,
            {0.0: (0.0, 0.0, 0.0), 0.5: (self.radius, self.radius, self.radius)},
        )

        # Visual ring locators on the ground.
        self._locators: list[bs.Node] = []
        ring_specs = (
            ('circle', 0.5, 0.0, 0.2, 2.0),
            ('circleOutline', 0.3, 0.05, 0.25, 3.0),
            ('circleOutline', 0.4, 0.1, 0.3, 4.0),
        )
        for shape, opacity, t_start, t_end, size in ring_specs:
            loc = bs.newnode(
                'locator',
                owner=self.node,
                attrs={
                    'shape': shape,
                    'position': position,
                    'color': (random.random(), random.random(), random.random()),
                    'opacity': opacity,
                    'draw_beauty': False,
                    'additive': True,
                },
            )
            bs.animate_array(loc, 'size', 1, {t_start: [0.0], t_end: [size]})
            self._locators.append(loc)

        self._pulse_timer: bs.Timer | None = bs.Timer(
            0.08, bs.WeakCallStrict(self._pulse_gravity), repeat=True
        )
        self._expire_timer: bs.Timer | None = (
            bs.Timer(duration, bs.WeakCallStrict(self.handlemessage, bs.DieMessage()))
            if duration is not None
            else None
        )

    def _on_enter(self) -> None:
        try:
            node = bs.getcollision().opposingnode
        except bs.NotFoundError:
            return
        if node:
            self._active_nodes.add(node)

    def _on_exit(self) -> None:
        try:
            node = bs.getcollision().opposingnode
        except bs.NotFoundError:
            return
        self._active_nodes.discard(node)

    def _pulse_gravity(self) -> None:
        if not self.node:
            return
        dead: list[bs.Node] = []
        for node in list(self._active_nodes):
            if not node:
                dead.append(node)
                continue
            delegate = node.getdelegate(object)
            if delegate is not None and hasattr(delegate, 'is_alive') and not delegate.is_alive():
                continue
            pos = node.position
            node.handlemessage(
                'impulse',
                pos[0],
                pos[1] + 0.3,
                pos[2],
                0.0,
                6.5,
                0.0,
                4.0,
                12.5,
                0.0,
                0,
                0.0,
                6.5,
                0.0,
            )
        for node in dead:
            self._active_nodes.discard(node)

    @override
    def handlemessage(self, msg: Any) -> Any:
        if isinstance(msg, bs.DieMessage):
            self._active_nodes.clear()
            self._pulse_timer = None
            self._expire_timer = None
            if self.node:
                self.node.delete()
        else:
            return super().handlemessage(msg)
        return None
