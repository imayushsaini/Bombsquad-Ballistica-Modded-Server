# ba_meta require api 9
from __future__ import annotations

import math
import random
from typing import TYPE_CHECKING

import babase
from babase import CallStrict
import bascenev1 as bs
from bascenev1lib.actor.spaz import Spaz
from bascenev1lib.actor.spazbot import SpazBot

if TYPE_CHECKING:
    from typing import Sequence, Tuple


# =====================================================================
# CONFIGURATION
# =====================================================================
# Maximum seconds between two jump presses to trigger the technique
DOUBLE_TAP_WINDOW = 0.35

# Cooldown (seconds) before Shunshin can be used again
SHUNSHIN_COOLDOWN = 4.0

# Duration (seconds) of protective chakra barrier upon reappearing
CHAKRA_SHIELD_DURATION = 1.0

# Chakra theme color (Bright Cyan Chakra)
CHAKRA_COLOR = (0.2, 0.85, 1.0)


# =====================================================================
# SAFE COORDINATE SCANNER
# =====================================================================
def _find_shunshin_destination(spaz: Spaz) -> Tuple[float, float, float]:
    """Finds the optimal destination point away from active hazards and bombs."""
    act = bs.getactivity()
    if not act or not spaz.node:
        return spaz.node.position if (spaz.node and spaz.node.exists()) else (0.0, 2.5, 0.0)

    current_pos = spaz.node.position
    candidates: list[Tuple[float, float, float]] = []

    # 1. Harvest map spawnpoints
    if getattr(act, 'spawnpoints', None):
        for pt in act.spawnpoints:
            candidates.append((float(pt[0]), float(pt[1]), float(pt[2])))

    # 2. Harvest map definition markers (spawns, flags, points)
    map_obj = getattr(act, 'map', None)
    if map_obj and hasattr(map_obj, 'defs') and hasattr(map_obj.defs, 'points'):
        for key, val in map_obj.defs.points.items():
            k_low = key.lower()
            if any(term in k_low for term in ['spawn', 'flag', 'point']):
                candidates.append((float(val[0]), float(val[1]), float(val[2])))

    # 3. Arena center fallback
    if not candidates:
        if map_obj and hasattr(map_obj, 'get_def_bound_box'):
            try:
                b = map_obj.get_def_bound_box('map_bounds')
                cx = (b[0] + b[3]) * 0.5
                cy = max(b[1], b[4]) + 1.0
                cz = (b[2] + b[5]) * 0.5
                candidates.append((cx, cy, cz))
            except Exception:
                pass
        if not candidates:
            candidates.append((0.0, 2.5, 0.0))

    # Detect all active bombs and enemy nodes
    active_bombs: list[Sequence[float]] = []
    enemy_positions: list[Sequence[float]] = []

    try:
        for node in bs.getnodes():
            if not node.exists():
                continue
            ntype = node.getnodetype()
            if ntype == 'bomb':
                active_bombs.append(node.position)
            elif ntype == 'spaz' and node != spaz.node:
                enemy_positions.append(node.position)
    except Exception:
        pass

    # Score candidates for hazard-free landing
    scored: list[Tuple[float, Tuple[float, float, float]]] = []
    for cand in candidates:
        score = 100.0

        # Avoid flickering back onto the exact same position
        dist_curr = math.hypot(cand[0] - current_pos[0], cand[2] - current_pos[2])
        if dist_curr < 2.5:
            score -= 60.0

        # Heavily penalize landing directly on ticking bombs
        for bp in active_bombs:
            dist_b = math.hypot(cand[0] - bp[0], cand[2] - bp[2])
            if dist_b < 2.5:
                score -= 350.0
            elif dist_b < 4.5:
                score -= (4.5 - dist_b) * 40.0

        # Avoid teleporting directly inside enemy punch reach
        for ep in enemy_positions:
            dist_e = math.hypot(cand[0] - ep[0], cand[2] - ep[2])
            if dist_e < 2.2:
                score -= 40.0

        score += random.uniform(0.0, 8.0)
        scored.append((score, cand))

    scored.sort(key=lambda item: item[0], reverse=True)
    best_spot = scored[0][1]

    # Lift slightly above floor surface to ensure a clean upright landing
    return (best_spot[0], best_spot[1] + 0.15, best_spot[2])


# =====================================================================
# SHUNSHIN NO JUTSU EXECUTION
# =====================================================================
def _execute_shunshin(spaz: Spaz) -> None:
    if not spaz.is_alive() or not spaz.node:
        return

    old_pos = spaz.node.position
    dest = _find_shunshin_destination(spaz)

    # 1. Departure chakra burst & body flicker sound
    bs.emitfx(position=old_pos, count=32, scale=1.5, spread=0.6, chunk_type='spark')
    try:
        bs.getsound('swish').play(position=old_pos)
        bs.getsound('shieldDown').play(position=old_pos)
    except Exception:
        pass

    departure_ring = bs.newnode('shield', attrs={
        'position': old_pos,
        'color': CHAKRA_COLOR,
        'radius': 0.3
    })
    bs.animate(departure_ring, 'radius', {0.0: 0.3, 0.18: 1.6})
    bs.timer(0.18, departure_ring.delete)

    # 2. Relocate character ('stand' resets velocity cleanly without read-only errors)
    spaz.node.handlemessage('stand', dest[0], dest[1], dest[2], random.uniform(0, 360))

    # 3. Arrival chakra flare
    bs.emitfx(position=dest, count=35, scale=1.7, spread=0.6, chunk_type='spark')
    try:
        bs.getsound('swish').play(position=dest)
        bs.getsound('shieldUp').play(position=dest)
    except Exception:
        pass

    flash = bs.newnode('flash', attrs={
        'position': (dest[0], dest[1] + 0.5, dest[2]),
        'size': 1.6,
        'color': CHAKRA_COLOR
    })
    bs.timer(0.16, flash.delete)

    # 4. Protective arrival chakra shield
    shield = bs.newnode('shield', owner=spaz.node, attrs={
        'color': CHAKRA_COLOR,
        'radius': 1.15
    })
    spaz.node.connectattr('position', shield, 'position')
    spaz.invincible = True

    def _remove_shield() -> None:
        if shield and shield.exists():
            shield.delete()
        if spaz and spaz.is_alive():
            spaz.invincible = False

    bs.timer(CHAKRA_SHIELD_DURATION, CallStrict(_remove_shield))
    bs.broadcastmessage("🍃 SHUNSHIN NO JUTSU! 🍃", color=CHAKRA_COLOR, transient=True)


# =====================================================================
# PLUGIN ENTRY
# =====================================================================
# ba_meta export babase.Plugin
class ShunshinNoJutsuPlugin(babase.Plugin):
    def on_app_running(self) -> None:
        _old_jump_press = Spaz.on_jump_press

        def _new_jump_press(self: Spaz) -> None:
            if not isinstance(self, SpazBot) and self.is_alive():
                t = bs.time()
                last_jump = getattr(self, '_last_shunshin_jump_time', 0.0)
                last_success = getattr(self, '_last_shunshin_success_time', 0.0)
                self._last_shunshin_jump_time = t

                if (t - last_jump <= DOUBLE_TAP_WINDOW) and (t - last_success >= SHUNSHIN_COOLDOWN):
                    self._last_shunshin_success_time = t
                    self._last_shunshin_jump_time = 0.0
                    _execute_shunshin(self)

            _old_jump_press(self)

        Spaz.on_jump_press = _new_jump_press
        print("=== SHUNSHIN NO JUTSU PLUGIN LOADED ===")
