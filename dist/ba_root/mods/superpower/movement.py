# Released under the MIT License. See LICENSE for details.
"""Movement superpowers: Hockey Dash (double-jump + hold) and Air Dash (double-jump + double-punch)."""

from __future__ import annotations

import bascenev1 as bs
from bascenev1lib.actor.spaz import Spaz

# Hockey Dash timings
HOCKEY_DOUBLE_JUMP_WINDOW = 0.45
HOCKEY_HOLD_DELAY = 0.12

# Air Dash timings & tuning
AIR_DASH_JUMP_WINDOW = 0.60
AIR_DASH_PUNCH_START_WINDOW = 1.00
AIR_DASH_DOUBLE_PUNCH_WINDOW = 0.50
AIR_DASH_COOLDOWN = 1.00
AIR_DASH_MAGNITUDE = 12.0
AIR_DASH_VELOCITY_MAGNITUDE = 15.0
AIR_DASH_GLIDE_DURATION = 0.45


def _emit_hockey_sparks(spaz: Spaz) -> None:
    if (
        not spaz.is_alive()
        or not spaz.node
        or not getattr(spaz, '_hockey_dash_active', False)
    ):
        spaz._hockey_spark_timer = None
        return
    pos = spaz.node.position
    bs.emitfx(
        position=(pos[0], pos[1] - 0.15, pos[2]),
        velocity=spaz.node.velocity,
        count=4,
        scale=0.5,
        spread=0.2,
        chunk_type='spark',
    )


def _activate_hockey(spaz: Spaz) -> None:
    if not spaz.is_alive() or not spaz.node:
        return
    if not getattr(spaz, '_hockey_jump_held', False):
        return
    if getattr(spaz, '_hockey_dash_active', False):
        return
    spaz._hockey_dash_prev = bool(spaz.node.hockey)
    spaz.node.hockey = True
    spaz._hockey_dash_active = True
    _emit_hockey_sparks(spaz)
    spaz._hockey_spark_timer = bs.Timer(
        0.06, bs.WeakCallStrict(_emit_hockey_sparks, spaz), repeat=True
    )


def try_hockey_jump_press(spaz: Spaz) -> bool:
    """Detect double-press + hold of Jump to enable spaz.node.hockey speed boost."""
    if not spaz.is_alive() or not spaz.node:
        return False
    t = bs.time()
    prev = getattr(spaz, '_hockey_last_jump_press', 0.0)
    spaz._hockey_last_jump_press = t
    spaz._hockey_jump_held = True
    spaz._hockey_hold_timer = None

    if t - prev <= HOCKEY_DOUBLE_JUMP_WINDOW:
        spaz._hockey_hold_timer = bs.Timer(
            HOCKEY_HOLD_DELAY, bs.WeakCallStrict(_activate_hockey, spaz)
        )
    return False


def try_hockey_jump_release(spaz: Spaz) -> bool:
    """Restore spaz.node.hockey when Jump is released."""
    spaz._hockey_jump_held = False
    spaz._hockey_hold_timer = None
    spaz._hockey_spark_timer = None
    if getattr(spaz, '_hockey_dash_active', False):
        spaz._hockey_dash_active = False
        if spaz.node:
            spaz.node.hockey = getattr(spaz, '_hockey_dash_prev', False)
    return False


def on_hockey_die(spaz: Spaz) -> None:
    """Clean up Hockey Dash state when Spaz dies."""
    spaz._hockey_jump_held = False
    spaz._hockey_hold_timer = None
    spaz._hockey_spark_timer = None
    spaz._hockey_dash_active = False


def _end_air_dash_glide(spaz: Spaz) -> None:
    if not getattr(spaz, '_air_dash_glide_active', False):
        return
    spaz._air_dash_glide_active = False
    # Do not override hockey if hockey_dash is currently held.
    if getattr(spaz, '_hockey_dash_active', False):
        return
    if spaz.node:
        spaz.node.hockey = getattr(spaz, '_air_dash_prev_hockey', False)


def _apply_air_dash_pulse(
    spaz: Spaz, dir_x: float, dir_z: float, vel_y: float
) -> None:
    if not spaz.is_alive() or not spaz.node:
        return
    pos = spaz.node.torso_position
    spaz.node.handlemessage(
        'impulse',
        pos[0],
        pos[1],
        pos[2],
        dir_x * 16.0,
        vel_y,
        dir_z * 16.0,
        AIR_DASH_MAGNITUDE,
        AIR_DASH_VELOCITY_MAGNITUDE,
        0.0,
        0,
        dir_x,
        0.18,
        dir_z,
    )
    bs.emitfx(
        position=spaz.node.position,
        count=5,
        scale=0.5,
        spread=0.2,
        chunk_type='spark',
    )


def _execute_air_dash(spaz: Spaz) -> None:
    if not spaz.is_alive() or not spaz.node:
        return
    center = spaz.node.position_center
    forward = spaz.node.position_forward
    dir_vec = bs.Vec3(center[0] - forward[0], 0.0, center[2] - forward[2])
    if dir_vec.length() <= 1e-5:
        return
    dir_norm = dir_vec.normalized()

    # Briefly enable hockey during dash + landing so feet glide instead of catching friction.
    if not getattr(spaz, '_air_dash_glide_active', False):
        spaz._air_dash_prev_hockey = (
            getattr(spaz, '_hockey_dash_prev', False)
            if getattr(spaz, '_hockey_dash_active', False)
            else bool(spaz.node.hockey)
        )
        spaz._air_dash_glide_active = True
    spaz.node.hockey = True
    spaz._air_dash_glide_timer = bs.Timer(
        AIR_DASH_GLIDE_DURATION, bs.WeakCallStrict(_end_air_dash_glide, spaz)
    )

    _apply_air_dash_pulse(spaz, dir_norm.x, dir_norm.z, 3.0)
    bs.timer(
        0.06,
        bs.WeakCallStrict(_apply_air_dash_pulse, spaz, dir_norm.x, dir_norm.z, 2.0),
    )
    bs.timer(
        0.12,
        bs.WeakCallStrict(_apply_air_dash_pulse, spaz, dir_norm.x, dir_norm.z, 1.5),
    )
    try:
        bs.getsound('swip').play(position=spaz.node.position)
    except Exception:
        pass


def try_air_dash_jump_press(spaz: Spaz) -> bool:
    """Track double-jump to arm the Air Dash combo window."""
    if not spaz.is_alive() or not spaz.node:
        return False
    t = bs.time()
    prev = getattr(spaz, '_air_dash_last_jump', 0.0)
    spaz._air_dash_last_jump = t
    if t - prev <= AIR_DASH_JUMP_WINDOW:
        spaz._air_dash_double_jump_time = t
        spaz._air_dash_punch1_time = 0.0
    return False


def try_air_dash_punch_press(spaz: Spaz) -> bool:
    """Detect double-punch after double-jump to launch forward in facing direction."""
    if not spaz.is_alive() or not spaz.node:
        return False
    t = bs.time()
    dj_time = getattr(spaz, '_air_dash_double_jump_time', 0.0)
    if t - dj_time > AIR_DASH_PUNCH_START_WINDOW:
        return False

    p1_time = getattr(spaz, '_air_dash_punch1_time', 0.0)
    if p1_time > 0.0 and (t - p1_time) <= AIR_DASH_DOUBLE_PUNCH_WINDOW:
        spaz._air_dash_double_jump_time = 0.0
        spaz._air_dash_punch1_time = 0.0
        last_used = getattr(spaz, '_air_dash_last_used', 0.0)
        if t - last_used < AIR_DASH_COOLDOWN:
            return False
        spaz._air_dash_last_used = t
        _execute_air_dash(spaz)
        return True

    spaz._air_dash_punch1_time = t
    return False
