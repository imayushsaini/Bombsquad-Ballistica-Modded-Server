# ba_meta require api 9
from __future__ import annotations

import math
import random
from typing import TYPE_CHECKING, Any

import babase
from babase import CallStrict
import bascenev1 as bs
from bascenev1lib.actor.spaz import Spaz
from bascenev1lib.actor.spazbot import SpazBot

if TYPE_CHECKING:
    from typing import Tuple


# =====================================================================
# CONFIGURATION
# =====================================================================
CHIDORI_DURATION = 4.5        # Seconds Chidori stays charged in hand
CHIDORI_COOLDOWN = 5.0        # Seconds before Chidori can be used again
DOUBLE_GRAB_WINDOW = 0.40     # Max seconds between two grab presses
PUNCH_COMBO_WINDOW = 0.50     # Max seconds to press punch after double grab

CHIDORI_COLOR = (0.25, 0.85, 1.0)  # Lightning blue chakra
CHIDORI_DAMAGE = 95.0              # Direct piercing strike damage
CHIDORI_IMPULSE = 1750.0           # Knockback force launching enemies
STRIKE_REACH = 3.0                 # Target detection radius (meters)


# =====================================================================
# CHIDORI CONTROLLER
# =====================================================================
def _cleanup_chidori(spaz: Spaz) -> None:
    """Removes all ongoing Chidori timers, lights, and effects."""
    spaz._chidori_active = False
    spaz._chidori_window_timer = None

    light = getattr(spaz, '_chidori_light', None)
    if light and light.exists():
        light.delete()
    spaz._chidori_light = None

    spaz._chidori_fx_timer = None
    spaz._chidori_speed_timer = None
    spaz._chidori_end_timer = None

    if spaz.node and spaz.node.exists():
        try:
            spaz.node.run = 0.0
        except Exception:
            pass


def _activate_chidori(spaz: Spaz) -> None:
    """Arms the user with subtle lightning chakra and smooth auto-sprint."""
    if not spaz.is_alive() or not spaz.node or not spaz.node.exists():
        return

    _cleanup_chidori(spaz)
    spaz._chidori_active = True

    pos = spaz.node.position

    # 1. Activation sound & broadcast
    try:
        bs.getsound('laser').play(position=pos)
        bs.getsound('swish').play(position=pos)
    except Exception:
        pass

    bs.broadcastmessage("⚡ CHIDORI (ONE THOUSAND BIRDS)! ⚡", color=CHIDORI_COLOR, transient=True)

    # 2. Low-glow chakra light (soft radius, zero arena glare)
    light = bs.newnode('light', owner=spaz.node, attrs={
        'color': CHIDORI_COLOR,
        'radius': 0.35,
        'intensity': 0.45,
        'volume_intensity_scale': 0.0
    })
    spaz.node.connectattr('torso_position', light, 'position')
    spaz._chidori_light = light

    # 3. Trailing electric crackle sparks
    def _emit_sparks() -> None:
        if not spaz.is_alive() or not spaz.node or not spaz.node.exists():
            _cleanup_chidori(spaz)
            return
        p = spaz.node.position
        bs.emitfx(
            position=(p[0], p[1] + 0.1, p[2]),
            velocity=(random.uniform(-1.5, 1.5), random.uniform(0.5, 2.0), random.uniform(-1.5, 1.5)),
            count=6,
            scale=0.85,
            spread=0.25,
            chunk_type='spark'
        )

    spaz._chidori_fx_timer = bs.Timer(0.08, CallStrict(_emit_sparks), repeat=True)

    # 4. Smooth auto-sprint: boots stay planted, zero ragdoll tripping
    def _speed_step() -> None:
        if not spaz.is_alive() or not spaz.node or not spaz.node.exists():
            return
        node = spaz.node
        lr = getattr(node, 'move_left_right', 0.0)
        ud = getattr(node, 'move_up_down', 0.0)
        mag = math.hypot(lr, ud)

        if mag > 0.15:
            node.run = 1.0
            dx = lr / mag
            dz = -ud / mag
            p = node.position
            # Gentle impulse applied at feet level prevents any upper-body tipping
            node.handlemessage(
                'impulse',
                p[0], p[1] - 0.15, p[2],
                0.0, 0.0, 0.0,
                22.0, 0.0, 0.0, 0,
                dx, 0.01, dz
            )
        else:
            node.run = 0.0

    spaz._chidori_speed_timer = bs.Timer(0.028, CallStrict(_speed_step), repeat=True)

    # 5. Auto-expiration timer
    spaz._chidori_end_timer = bs.Timer(CHIDORI_DURATION, CallStrict(_cleanup_chidori, spaz))


def _execute_strike_on_target(spaz: Spaz, target_node: bs.Node, t_pos: Sequence[float], dir_x: float, dir_z: float) -> None:
    """Delivers high-voltage piercing damage and knockback to the victim."""
    bs.emitfx(
        position=(t_pos[0], t_pos[1] + 0.3, t_pos[2]),
        velocity=(dir_x * 5.0, 3.0, dir_z * 5.0),
        count=45,
        scale=1.6,
        spread=0.7,
        chunk_type='spark'
    )

    flash = bs.newnode('flash', attrs={
        'position': (t_pos[0], t_pos[1] + 0.5, t_pos[2]),
        'size': 1.6,
        'color': CHIDORI_COLOR
    })
    bs.timer(0.2, flash.delete)

    try:
        bs.getsound('explosion01').play(position=t_pos)
        bs.getsound('laser').play(position=t_pos)
    except Exception:
        pass

    # Launch enemy across the arena
    target_node.handlemessage(
        'impulse',
        t_pos[0], t_pos[1] + 0.1, t_pos[2],
        0.0, 0.0, 0.0,
        CHIDORI_IMPULSE, 0.0, 0.0, 0,
        dir_x, 0.45, dir_z
    )

    try:
        target_node.handlemessage(
            bs.HitMessage(
                srcnode=spaz.node,
                pos=t_pos,
                magnitude=CHIDORI_IMPULSE,
                velocity_magnitude=18.0,
                radius=1.5,
                force_direction=(dir_x, 0.3, dir_z),
                hit_type='punch',
                hit_subtype='default'
            )
        )
    except Exception:
        pass

    _cleanup_chidori(spaz)


def _check_and_strike(spaz: Spaz) -> bool:
    """Scans for an enemy within the strike zone and unleashes Chidori."""
    if not getattr(spaz, '_chidori_active', False):
        return False
    if not spaz.is_alive() or not spaz.node or not spaz.node.exists():
        return False

    node = spaz.node
    pos = node.position

    lr = getattr(node, 'move_left_right', 0.0)
    ud = getattr(node, 'move_up_down', 0.0)
    mag = math.hypot(lr, ud)

    if mag > 0.15:
        dir_x = lr / mag
        dir_z = -ud / mag
    else:
        vel = node.velocity
        v_mag = math.hypot(vel[0], vel[2])
        if v_mag > 0.1:
            dir_x = vel[0] / v_mag
            dir_z = vel[2] / v_mag
        else:
            dir_x, dir_z = 0.0, -1.0

    target_node = None
    target_pos = None
    min_dist = 999.0

    for n in bs.getnodes():
        if not n.exists() or n == node:
            continue
        ntype = n.getnodetype()
        if ntype not in ('spaz', 'bomb'):
            continue

        delegate = n.getdelegate(object)
        if getattr(delegate, 'is_clone', False) and getattr(delegate, 'owner_spaz', None) == spaz:
            continue
        if hasattr(delegate, 'is_alive') and not delegate.is_alive():
            continue

        tp = n.position
        dx = tp[0] - pos[0]
        dy = tp[1] - pos[1]
        dz = tp[2] - pos[2]
        dist = math.hypot(dx, dz)

        if dist <= STRIKE_REACH and abs(dy) < 1.6:
            dot = (dx * dir_x) + (dz * dir_z)
            if (dot > -0.3 or dist < 1.8) and dist < min_dist:
                min_dist = dist
                nx = dx / dist if dist > 0.05 else dir_x
                nz = dz / dist if dist > 0.05 else dir_z
                target_node = n
                target_pos = tp
                final_dir_x, final_dir_z = nx, nz

    if target_node is not None and target_pos is not None:
        _execute_strike_on_target(spaz, target_node, target_pos, final_dir_x, final_dir_z)
        return True

    return False


def _trigger_chidori_strike_window(spaz: Spaz) -> None:
    """Opens a 0.35s active window that connects with enemies as you rush them."""
    if _check_and_strike(spaz):
        return

    # Check repeatedly over the next 0.35 seconds while your punch is swinging
    steps = 10
    interval = 0.035

    def _step(remaining: int) -> None:
        if not getattr(spaz, '_chidori_active', False):
            return
        if _check_and_strike(spaz):
            return
        if remaining > 1:
            spaz._chidori_window_timer = bs.Timer(interval, CallStrict(_step, remaining - 1))

    _step(steps)


# =====================================================================
# PLUGIN HOOKS (GRAB -> GRAB -> PUNCH)
# =====================================================================
# ba_meta export babase.Plugin
class ChidoriPlugin(babase.Plugin):
    def on_app_running(self) -> None:
        _old_pickup_press = Spaz.on_pickup_press

        def _new_pickup_press(self: Spaz) -> None:
            if getattr(self, 'is_clone', False) or isinstance(self, SpazBot) or not self.is_alive():
                _old_pickup_press(self)
                return

            t = bs.time()
            last_grab = getattr(self, '_last_chidori_grab_time', 0.0)
            self._last_chidori_grab_time = t

            if t - last_grab <= DOUBLE_GRAB_WINDOW:
                self._chidori_combo_armed_time = t
                if self.node:
                    bs.emitfx(position=self.node.position, count=8, scale=0.7, chunk_type='spark')

            _old_pickup_press(self)

        Spaz.on_pickup_press = _new_pickup_press

        _old_punch_press = Spaz.on_punch_press

        def _new_punch_press(self: Spaz) -> None:
            if getattr(self, 'is_clone', False) or isinstance(self, SpazBot) or not self.is_alive():
                _old_punch_press(self)
                return

            # If Chidori is charged, open the active strike window and throw a normal punch
            if getattr(self, '_chidori_active', False):
                _trigger_chidori_strike_window(self)
                _old_punch_press(self)
                return

            # Check for Grab -> Grab -> Punch charge combo
            t = bs.time()
            armed_time = getattr(self, '_chidori_combo_armed_time', 0.0)
            last_chidori = getattr(self, '_last_chidori_success', 0.0)

            if t - armed_time <= PUNCH_COMBO_WINDOW:
                self._chidori_combo_armed_time = 0.0

                if t - last_chidori >= CHIDORI_COOLDOWN:
                    self._last_chidori_success = t
                    _activate_chidori(self)
                else:
                    rem = int(math.ceil(CHIDORI_COOLDOWN - (t - last_chidori)))
                    bs.broadcastmessage(f"CHAKRA RECHARGING ({rem}s)", color=(1, 0.4, 0.4), transient=True)

            _old_punch_press(self)

        Spaz.on_punch_press = _new_punch_press

        _old_handlemessage = Spaz.handlemessage

        def _new_handlemessage(self: Spaz, msg: Any) -> Any:
            if isinstance(msg, bs.DieMessage) and getattr(self, '_chidori_active', False):
                _cleanup_chidori(self)
            return _old_handlemessage(self, msg)

        Spaz.handlemessage = _new_handlemessage

        print("=== CHIDORI LIGHTNING BLADE PLUGIN LOADED ===")
