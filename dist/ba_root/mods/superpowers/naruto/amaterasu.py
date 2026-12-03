# ba_meta require api 9
from __future__ import annotations

import math
import random
from typing import TYPE_CHECKING, Callable

import babase
from babase import CallStrict
import bascenev1 as bs
from bascenev1lib.actor.spaz import Spaz
from bascenev1lib.actor.spazbot import SpazBot

if TYPE_CHECKING:
    from typing import Sequence


# =====================================================================
# CONFIGURATION
# =====================================================================
AMATERASU_DURATION = 5.0         # Seconds heavy black flames burn on a target
SPREAD_DURATION = 3.5            # Seconds black flames burn when spread by contact
AMATERASU_COOLDOWN = 11.0        # Seconds before Amaterasu can be cast again
FACING_RANGE = 7.0               # Max forward facing lock distance (meters)
NEARBY_RANGE = 5.5               # 360-degree fallback lock distance if not facing an enemy
GROUND_PATCH_DURATION = 5.0      # Seconds ground black flames persist if no enemy is around

COMBO_STEP_WINDOW = 0.45         # Max seconds between Bomb -> Punch -> Bomb presses
TICK_INTERVAL = 0.40             # Seconds between burn damage ticks
TICK_DAMAGE = 42                 # HP damage per tick (~525 total over 5.0s)
SPREAD_RADIUS = 1.55             # Distance at which black flames spread to nearby enemies

CRIMSON_COLOR = (0.95, 0.12, 0.18)  # Mangekyo Sharingan broadcast accent


# =====================================================================
# TARGET ACQUISITION & STARTER-BOMB CLEANUP
# =====================================================================
def _get_facing_xz(node: bs.Node) -> tuple[float, float]:
    """Extracts the horizontal facing direction vector of a Spaz node."""
    try:
        fwd = node.position_forward
        mag = math.hypot(fwd[0], fwd[2])
        if mag > 0.01:
            return fwd[0] / mag, fwd[2] / mag
    except Exception:
        pass

    lr = getattr(node, 'move_left_right', 0.0)
    ud = getattr(node, 'move_up_down', 0.0)
    mag = math.hypot(lr, ud)
    if mag > 0.1:
        return lr / mag, -ud / mag

    vel = node.velocity
    v_mag = math.hypot(vel[0], vel[2])
    if v_mag > 0.1:
        return vel[0] / v_mag, vel[2] / v_mag

    return 0.0, -1.0


def _find_amaterasu_target(caster: Spaz) -> Spaz | None:
    """Finds the enemy the caster is facing, or the nearest enemy around them if not facing one."""
    if not caster.node or not caster.node.exists():
        return None

    c_node = caster.node
    c_pos = c_node.position
    dir_x, dir_z = _get_facing_xz(c_node)
    caster_team = getattr(caster.source_player, 'team', None)

    facing_target: Spaz | None = None
    facing_score = 999.0

    nearby_target: Spaz | None = None
    nearby_dist = 999.0

    for n in bs.getnodes():
        if not n.exists() or n == c_node or n.getnodetype() != 'spaz':
            continue

        delegate = n.getdelegate(object)
        if not isinstance(delegate, Spaz):
            continue
        if getattr(delegate, 'is_clone', False) or not delegate.is_alive():
            continue
        if getattr(delegate, '_amaterasu_burning', False):
            continue

        target_player = getattr(delegate, 'source_player', None)
        if caster_team is not None and target_player is not None:
            if getattr(target_player, 'team', None) == caster_team:
                continue

        t_pos = n.position
        dx = t_pos[0] - c_pos[0]
        dy = t_pos[1] - c_pos[1]
        dz = t_pos[2] - c_pos[2]
        dist = math.hypot(dx, dz)

        if dist > FACING_RANGE or abs(dy) > 2.4:
            continue

        if dist <= NEARBY_RANGE and dist < nearby_dist:
            nearby_dist = dist
            nearby_target = delegate

        dot = ((dx / dist) * dir_x) + ((dz / dist) * dir_z) if dist > 0.05 else 1.0
        if dot >= 0.25:
            score = dist * (1.35 - (0.35 * dot))
            if score < facing_score:
                facing_score = score
                facing_target = delegate

    return facing_target if facing_target is not None else nearby_target


def _clear_starter_bomb(caster: Spaz) -> None:
    """Deletes any bomb dropped or held during the Bomb -> Punch -> Bomb combo."""
    if not caster.node or not caster.node.exists():
        return

    try:
        held = getattr(caster.node, 'hold_node', None)
        if held and held.exists() and held.getnodetype() == 'bomb':
            held.delete()
    except Exception:
        pass

    c_pos = caster.node.position
    for n in bs.getnodes():
        if not n.exists() or n.getnodetype() != 'bomb':
            continue
        delegate = n.getdelegate(object)
        b_player = getattr(delegate, 'source_player', None) or getattr(delegate, 'owner', None)
        if b_player == caster.source_player:
            bp = n.position
            if math.hypot(bp[0] - c_pos[0], bp[2] - c_pos[2]) <= 5.5:
                try:
                    n.delete()
                except Exception:
                    pass


# =====================================================================
# PITCH-BLACK FLAME ENGINE (POOL-SAFE CONTINUOUS EMISSION)
# =====================================================================
def _emit_black_flame_column(pos: Sequence[float], heavy: bool = True) -> None:
    """Emits a continuous rising column of black embers without saturating the particle pool."""
    bs.emitfx(
        position=(
            pos[0] + random.uniform(-0.15, 0.15),
            pos[1] + 0.30,
            pos[2] + random.uniform(-0.15, 0.15),
        ),
        velocity=(
            random.uniform(-0.22, 0.22),
            random.uniform(3.0, 5.2),
            random.uniform(-0.22, 0.22),
        ),
        count=4 if heavy else 2,
        scale=0.82 if heavy else 0.62,
        spread=0.16,
        chunk_type='rock',
    )
    bs.emitfx(
        position=(
            pos[0] + random.uniform(-0.14, 0.14),
            pos[1] + 0.55,
            pos[2] + random.uniform(-0.14, 0.14),
        ),
        velocity=(
            random.uniform(-0.20, 0.20),
            random.uniform(2.8, 4.8),
            random.uniform(-0.20, 0.20),
        ),
        count=3 if heavy else 1,
        scale=0.72 if heavy else 0.52,
        spread=0.14,
        chunk_type='metal',
    )


def _ignite_target(
    caster: Spaz,
    target: Spaz,
    duration: float = AMATERASU_DURATION,
    is_spread: bool = False,
) -> None:
    """Engulfs a target in pitch-black Amaterasu flames without shield bars or color overrides."""
    if not target.is_alive() or not target.node or not target.node.exists():
        return
    if getattr(target, '_amaterasu_burning', False):
        return

    t_node = target.node
    target._amaterasu_burning = True
    target._amaterasu_ended = False
    caster_team = getattr(caster.source_player, 'team', None)

    dark_light = bs.newnode(
        'light',
        owner=t_node,
        attrs={
            'color': (-7.5, -7.5, -7.5),
            'radius': 1.45,
            'intensity': 2.6,
            'volume_intensity_scale': 0.0,
        },
    )
    t_node.connectattr('torso_position', dark_light, 'position')

    tp = t_node.position
    _emit_black_flame_column(tp, heavy=True)
    try:
        bs.getsound('powerdown01').play(position=tp)
        if not is_spread:
            bs.getsound('laser').play(position=tp)
    except Exception:
        pass

    def _extinguish() -> None:
        if getattr(target, '_amaterasu_ended', False):
            return
        target._amaterasu_ended = True
        target._amaterasu_burning = False
        target._amaterasu_timers = []

        if dark_light and dark_light.exists():
            try:
                dark_light.delete()
            except Exception:
                pass

    def _visual_tick() -> None:
        if getattr(target, '_amaterasu_ended', False):
            return
        if not target.is_alive() or not t_node.exists():
            _extinguish()
            return

        if dark_light and dark_light.exists():
            dark_light.radius = random.uniform(1.25, 1.65)
            dark_light.intensity = random.uniform(2.3, 3.0)

        _emit_black_flame_column(t_node.position, heavy=True)

    def _damage_and_spread_tick() -> None:
        if getattr(target, '_amaterasu_ended', False):
            return
        if not target.is_alive() or not t_node.exists():
            _extinguish()
            return

        cur_tp = t_node.position
        prev_hp = getattr(target, 'hitpoints', None)

        try:
            target.handlemessage(
                bs.HitMessage(
                    flat_damage=TICK_DAMAGE,
                    pos=cur_tp,
                    velocity=(0.0, 0.0, 0.0),
                    magnitude=0.0,
                    velocity_magnitude=0.0,
                    radius=0.0,
                    srcnode=caster.node if (caster.node and caster.node.exists()) else None,
                    source_player=caster.source_player,
                    force_direction=(0.0, 1.0, 0.0),
                    hit_type='explosion',
                    hit_subtype='normal',
                )
            )
        except Exception:
            pass

        cur_hp = getattr(target, 'hitpoints', None)
        if isinstance(prev_hp, (int, float)) and isinstance(cur_hp, (int, float)):
            if cur_hp > prev_hp - TICK_DAMAGE:
                target.hitpoints = prev_hp - TICK_DAMAGE
                if target.hitpoints <= 0:
                    try:
                        target.handlemessage(bs.DieMessage(how=bs.DeathType.IMPACT))
                    except Exception:
                        pass

        if not target.is_alive():
            _extinguish()
            return

        for n in bs.getnodes():
            if not n.exists() or n == t_node or n.getnodetype() != 'spaz':
                continue
            if caster.node and n == caster.node:
                continue

            other = n.getdelegate(object)
            if not isinstance(other, Spaz) or not other.is_alive():
                continue
            if getattr(other, 'is_clone', False) or getattr(other, '_amaterasu_burning', False):
                continue

            other_player = getattr(other, 'source_player', None)
            if caster_team is not None and other_player is not None:
                if getattr(other_player, 'team', None) == caster_team:
                    continue

            op = n.position
            if math.hypot(op[0] - cur_tp[0], op[2] - cur_tp[2]) <= SPREAD_RADIUS and abs(op[1] - cur_tp[1]) <= 1.8:
                _ignite_target(caster, other, duration=SPREAD_DURATION, is_spread=True)

    vis_timer = bs.Timer(0.12, CallStrict(_visual_tick), repeat=True)
    dmg_timer = bs.Timer(TICK_INTERVAL, CallStrict(_damage_and_spread_tick), repeat=True)
    target._amaterasu_timers = [vis_timer, dmg_timer]

    _damage_and_spread_tick()
    bs.timer(duration, CallStrict(_extinguish))


def _spawn_ground_black_flames(caster: Spaz, pos: Sequence[float]) -> None:
    """Ignites a heavy patch of black flames on the floor if no enemy is within range."""
    activity = bs.get_foreground_host_activity() or bs.getactivity()
    if activity is None:
        return

    caster_team = getattr(caster.source_player, 'team', None)
    patch_pos = (pos[0], pos[1], pos[2])

    dark_light = bs.newnode(
        'light',
        attrs={
            'position': (patch_pos[0], patch_pos[1] + 0.30, patch_pos[2]),
            'color': (-7.5, -7.5, -7.5),
            'radius': 1.65,
            'intensity': 2.6,
            'volume_intensity_scale': 0.0,
        },
    )

    _emit_black_flame_column(patch_pos, heavy=True)
    try:
        bs.getsound('laser').play(position=patch_pos)
        bs.getsound('powerdown01').play(position=patch_pos)
    except Exception:
        pass

    if not hasattr(activity, '_amaterasu_ground_timers'):
        activity._amaterasu_ground_timers = []

    ended = [False]
    patch_timer_ref: list[bs.Timer | None] = [None]

    def _cleanup_patch() -> None:
        if ended[0]:
            return
        ended[0] = True
        t_obj = patch_timer_ref[0]
        if t_obj in getattr(activity, '_amaterasu_ground_timers', []):
            activity._amaterasu_ground_timers.remove(t_obj)
        patch_timer_ref[0] = None

        if dark_light and dark_light.exists():
            try:
                dark_light.delete()
            except Exception:
                pass

    def _patch_tick() -> None:
        if ended[0]:
            return
        if dark_light and dark_light.exists():
            dark_light.radius = random.uniform(1.45, 1.85)

        _emit_black_flame_column(patch_pos, heavy=True)

        for n in bs.getnodes():
            if not n.exists() or n.getnodetype() != 'spaz':
                continue
            if caster.node and n == caster.node:
                continue

            other = n.getdelegate(object)
            if not isinstance(other, Spaz) or not other.is_alive():
                continue
            if getattr(other, 'is_clone', False) or getattr(other, '_amaterasu_burning', False):
                continue

            other_player = getattr(other, 'source_player', None)
            if caster_team is not None and other_player is not None:
                if getattr(other_player, 'team', None) == caster_team:
                    continue

            op = n.position
            if math.hypot(op[0] - patch_pos[0], op[2] - patch_pos[2]) <= 1.50 and abs(op[1] - patch_pos[1]) <= 1.8:
                _ignite_target(caster, other, duration=AMATERASU_DURATION, is_spread=False)

    p_timer = bs.Timer(0.13, CallStrict(_patch_tick), repeat=True)
    patch_timer_ref[0] = p_timer
    activity._amaterasu_ground_timers.append(p_timer)
    bs.timer(GROUND_PATCH_DURATION, CallStrict(_cleanup_patch))


# =====================================================================
# ANIMATED FIRE THROW & AMATERASU ACTIVATOR
# =====================================================================
def _animate_caster_throw(
    caster: Spaz,
    aim_pos: Sequence[float],
    dist: float,
    raw_punch_press: Callable[[Spaz], None],
    raw_punch_release: Callable[[Spaz], None],
) -> None:
    """Turns the caster toward the target and plays a forward fire-throwing motion."""
    if not caster.is_alive() or not caster.node or not caster.node.exists():
        return

    c_node = caster.node
    cp = c_node.position
    dx = aim_pos[0] - cp[0]
    dz = aim_pos[2] - cp[2]
    mag = math.hypot(dx, dz)
    if mag > 0.05:
        c_node.move_left_right = dx / mag
        c_node.move_up_down = -dz / mag

        def _stop_turn() -> None:
            if caster.node and caster.node.exists():
                caster.node.move_left_right = 0.0
                caster.node.move_up_down = 0.0

        bs.timer(0.08, CallStrict(_stop_turn))

    if dist > 1.5:
        try:
            raw_punch_press(caster)

            def _rel() -> None:
                if caster.is_alive() and caster.node and caster.node.exists():
                    try:
                        raw_punch_release(caster)
                    except Exception:
                        pass

            bs.timer(0.09, CallStrict(_rel))
        except Exception:
            pass


def _launch_black_flame_stream(
    caster: Spaz,
    target: Spaz | None,
    fallback_ground_pos: Sequence[float],
) -> None:
    """Throws an animated stream of pitch-black fire from the caster to the target."""
    if not caster.node or not caster.node.exists():
        return

    start_p = caster.node.position
    start_pos = (start_p[0], start_p[1] + 0.45, start_p[2])

    proj_light = bs.newnode(
        'light',
        attrs={
            'position': start_pos,
            'color': (-7.5, -7.5, -7.5),
            'radius': 1.25,
            'intensity': 2.5,
            'volume_intensity_scale': 0.0,
        },
    )

    try:
        bs.getsound('swish').play(position=start_pos)
    except Exception:
        pass

    steps = 7
    step_idx = [0]
    proj_timer_ref: list[bs.Timer | None] = [None]

    def _finish_proj() -> None:
        proj_timer_ref[0] = None
        if proj_light and proj_light.exists():
            try:
                proj_light.delete()
            except Exception:
                pass

    def _step() -> None:
        step_idx[0] += 1
        frac = min(1.0, step_idx[0] / steps)

        if target is not None and target.is_alive() and target.node and target.node.exists():
            tp = target.node.position
            end_pos = (tp[0], tp[1] + 0.35, tp[2])
        else:
            end_pos = (fallback_ground_pos[0], fallback_ground_pos[1] + 0.25, fallback_ground_pos[2])

        arc_y = math.sin(frac * math.pi) * 0.38
        cur_pos = (
            start_pos[0] + (end_pos[0] - start_pos[0]) * frac,
            start_pos[1] + (end_pos[1] - start_pos[1]) * frac + arc_y,
            start_pos[2] + (end_pos[2] - start_pos[2]) * frac,
        )

        if proj_light and proj_light.exists():
            proj_light.position = cur_pos

        _emit_black_flame_column(cur_pos, heavy=False)

        if frac >= 1.0:
            _finish_proj()
            if target is not None and target.is_alive() and target.node and target.node.exists():
                _ignite_target(caster, target, duration=AMATERASU_DURATION, is_spread=False)
            else:
                _spawn_ground_black_flames(caster, fallback_ground_pos)

    p_timer = bs.Timer(0.03, CallStrict(_step), repeat=True)
    proj_timer_ref[0] = p_timer
    bs.timer(steps * 0.03 + 0.05, CallStrict(_finish_proj))


def _cast_amaterasu(
    caster: Spaz,
    raw_punch_press: Callable[[Spaz], None],
    raw_punch_release: Callable[[Spaz], None],
) -> None:
    """Animates throwing heavy black Amaterasu fire onto the facing or nearest enemy."""
    if not caster.is_alive() or not caster.node or not caster.node.exists():
        return

    _clear_starter_bomb(caster)
    bs.timer(0.04, CallStrict(_clear_starter_bomb, caster))

    c_pos = caster.node.position
    bs.broadcastmessage("🔥 AMATERASU! 🔥", color=CRIMSON_COLOR, transient=True)

    target = _find_amaterasu_target(caster)
    if target is not None and target.node and target.node.exists():
        aim_pos = tuple(target.node.position)
        dist = math.hypot(aim_pos[0] - c_pos[0], aim_pos[2] - c_pos[2])
    else:
        dir_x, dir_z = _get_facing_xz(caster.node)
        aim_pos = (c_pos[0] + dir_x * 2.8, c_pos[1], c_pos[2] + dir_z * 2.8)
        dist = 2.8

    _animate_caster_throw(caster, aim_pos, dist, raw_punch_press, raw_punch_release)
    _launch_black_flame_stream(caster, target, aim_pos)


# =====================================================================
# PLUGIN INPUT HOOKS (BOMB -> PUNCH -> BOMB)
# =====================================================================
# ba_meta export babase.Plugin
class AmaterasuPlugin(babase.Plugin):
    def on_app_running(self) -> None:
        _old_bomb_press = Spaz.on_bomb_press
        _old_punch_press = Spaz.on_punch_press
        _old_punch_release = Spaz.on_punch_release

        def _new_bomb_press(self: Spaz) -> None:
            if getattr(self, 'is_clone', False) or isinstance(self, SpazBot) or not self.is_alive():
                _old_bomb_press(self)
                return

            t = bs.time()
            punch2 = getattr(self, '_amaterasu_punch2_time', 0.0)

            # Step 3: Second Bomb press after Bomb -> Punch throws Amaterasu
            if t - punch2 <= COMBO_STEP_WINDOW:
                self._amaterasu_punch2_time = 0.0
                self._amaterasu_bomb1_time = 0.0

                last_cast = getattr(self, '_last_amaterasu_time', 0.0)
                if t - last_cast < AMATERASU_COOLDOWN:
                    rem = int(math.ceil(AMATERASU_COOLDOWN - (t - last_cast)))
                    bs.broadcastmessage(f"MANGEKYO RECHARGING ({rem}s)", color=(1.0, 0.35, 0.35), transient=True)
                    return

                self._last_amaterasu_time = t
                _cast_amaterasu(self, _old_punch_press, _old_punch_release)
                return

            # Step 1: First Bomb press primes the sequence
            self._amaterasu_bomb1_time = t
            _old_bomb_press(self)

        def _new_punch_press(self: Spaz) -> None:
            if getattr(self, 'is_clone', False) or isinstance(self, SpazBot) or not self.is_alive():
                _old_punch_press(self)
                return

            t = bs.time()
            bomb1 = getattr(self, '_amaterasu_bomb1_time', 0.0)

            # Step 2: Punch press after first Bomb advances the combo
            if t - bomb1 <= COMBO_STEP_WINDOW:
                self._amaterasu_bomb1_time = 0.0
                self._amaterasu_punch2_time = t

            _old_punch_press(self)

        Spaz.on_bomb_press = _new_bomb_press
        Spaz.on_punch_press = _new_punch_press

        print("=== AMATERASU BLACK FLAMES PLUGIN LOADED ===")
