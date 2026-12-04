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
    from typing import Sequence


# =====================================================================
# CONFIGURATION
# =====================================================================
CHARGE_DURATION = 0.45           # Short grounded Rinnegan charge before blast
PAIN_COOLDOWN = 8.0             # Seconds before Shinra Tensei can be cast again
PUSH_RANGE = 8.5                 # Outward Almighty Push radius (meters)

COMBO_STEP_WINDOW = 0.45         # Max seconds between Punch -> Grab -> Punch
CHAR_LAUNCH_SPEED = 32.0         # Launch velocity for characters
CHAR_PUSH_FORCE = 2200.0         # Direct torso impulse magnitude for characters
ITEM_LAUNCH_SPEED = 26.0         # Launch velocity for powerups, bombs, and crates
ITEM_PUSH_FORCE = 1400.0         # Impulse magnitude for powerups, bombs, and crates
PUSH_DAMAGE = 420                # Max HP damage at center (scales with distance)
KNOCKOUT_MS = 1400.0             # Ragdoll stun duration while flying

DARK_TINT = (0.45, 0.26, 0.52)   # Brief Rinnegan atmosphere shift
PURPLE_COLOR = (0.78, 0.20, 1.0) # Rinnegan aura & text color


# =====================================================================
# EXPANDING 3D SHIELD DOME & SHOCKWAVE PARTICLES
# =====================================================================
def _spawn_expanding_shield(center: Sequence[float], caster: Spaz) -> None:
    """Expands a 3D spherical Rinnegan force-field dome outward across the arena."""
    shield = bs.newnode(
        'shield',
        attrs={
            'position': (center[0], center[1] + 0.25, center[2]),
            'color': (1.5, 0.65, 2.8),
            'radius': 1.3,
        },
    )

    step = [0]
    total_steps = 12

    def _expand_step() -> None:
        if not shield or not shield.exists():
            caster._pain_shield_timer = None
            return

        step[0] += 1
        progress = step[0] / total_steps
        if progress >= 1.0:
            try:
                shield.delete()
            except Exception:
                pass
            caster._pain_shield_timer = None
            return

        shield.radius = 1.3 + (progress * (PUSH_RANGE + 0.7 - 1.3))
        fade = 1.0 - (progress * 0.65)
        shield.color = (1.5 * fade, 0.65 * fade, 2.8 * fade)

    caster._pain_shield_timer = bs.Timer(0.02, CallStrict(_expand_step), repeat=True)


def _emit_shockwave_ring(center: Sequence[float], radius: float) -> None:
    """Emits an expanding outward ring of shockwave sparks."""
    num_particles = max(14, int(radius * 8))
    for i in range(num_particles):
        angle = (2.0 * math.pi * i) / num_particles
        dx = math.cos(angle) * radius
        dz = math.sin(angle) * radius
        pos = (center[0] + dx, center[1] - 0.2, center[2] + dz)

        bs.emitfx(
            position=pos,
            velocity=(dx * 4.2, random.uniform(0.6, 2.4), dz * 4.2),
            count=1,
            scale=1.15,
            spread=0.1,
            chunk_type='spark',
        )


def _apply_char_launch(
    node: bs.Node,
    fx: float,
    fz: float,
    speed: float,
    force: float,
) -> None:
    """Applies a direct center-of-mass velocity impulse to launch a Spaz ragdoll."""
    if not node or not node.exists():
        return
    try:
        torso = getattr(node, 'torso_position', None)
        if torso and len(torso) == 3:
            ix, iy, iz = torso[0], torso[1], torso[2]
        else:
            p = node.position
            ix, iy, iz = p[0], p[1] + 0.45, p[2]

        node.handlemessage(
            'impulse',
            ix, iy, iz,
            fx * speed, 15.0, fz * speed,
            force, speed, 0, 0,
            fx * 0.85, 0.55, fz * 0.85,
        )
    except Exception:
        pass


# =====================================================================
# PURE ALMIGHTY PUSH (SHINRA TENSEI)
# =====================================================================
def _trigger_almighty_push(caster: Spaz) -> None:
    """Unleashes a pure 360-degree outward Shinra Tensei blast from the ground."""
    if not caster.node or not caster.node.exists():
        return

    c_node = caster.node
    cp = tuple(c_node.position)
    caster_team = getattr(caster.source_player, 'team', None)

    try:
        bs.getsound('explosion01').play(position=cp)
        bs.getsound('shatter').play(position=cp)
        bs.getsound('shieldDown').play(position=cp)
    except Exception:
        pass

    try:
        bs.cameraflash(duration=1)
    except Exception:
        pass

    bs.broadcastmessage("💥 SHINRA TENSEI! 💥", color=(1.0, 0.15, 0.20), transient=True)

    # 1. Expanding 3D spherical shield dome + shockwave spark rings
    _spawn_expanding_shield(cp, caster)
    for i in range(5):
        rad = (i + 1) * 1.65
        bs.timer(i * 0.025, CallStrict(_emit_shockwave_ring, cp, rad))

    # 2. Launch & damage every enemy, powerup, bomb, and crate in range
    for n in bs.getnodes():
        if not n.exists() or n == c_node:
            continue

        nodetype = n.getnodetype()
        if nodetype not in ('spaz', 'bomb', 'prop', 'crate'):
            continue

        delegate = n.getdelegate(object)
        if nodetype == 'spaz':
            if not isinstance(delegate, Spaz) or not delegate.is_alive():
                continue
            if caster_team is not None:
                tp_p = getattr(delegate, 'source_player', None)
                if tp_p is not None and getattr(tp_p, 'team', None) == caster_team:
                    continue

        tp = n.position
        dx = tp[0] - cp[0]
        dy = tp[1] - cp[1]
        dz = tp[2] - cp[2]
        dist = math.hypot(dx, dz)

        if dist > PUSH_RANGE or abs(dy) > 4.5:
            continue

        if dist > 0.05:
            fx = dx / dist
            fz = dz / dist
        else:
            ang = random.uniform(0.0, math.pi * 2.0)
            fx = math.cos(ang)
            fz = math.sin(ang)

        falloff = max(0.45, 1.0 - (dist / PUSH_RANGE))

        if nodetype == 'spaz' and isinstance(delegate, Spaz):
            dmg = int(PUSH_DAMAGE * falloff)
            launch_speed = CHAR_LAUNCH_SPEED * falloff
            force_mag = CHAR_PUSH_FORCE * falloff
            prev_hp = getattr(delegate, 'hitpoints', None)

            # 1) Apply HP damage, red hurt flash, and kill attribution
            try:
                delegate.handlemessage(
                    bs.HitMessage(
                        flat_damage=dmg,
                        pos=tp,
                        velocity=(0.0, 0.0, 0.0),
                        magnitude=0.0,
                        velocity_magnitude=0.0,
                        radius=0.0,
                        srcnode=c_node,
                        source_player=caster.source_player,
                        force_direction=(fx * 0.85, 0.55, fz * 0.85),
                        hit_type='explosion',
                        hit_subtype='normal',
                    )
                )
            except Exception:
                pass

            # Ensure HP deduction also applies on custom modded bots
            cur_hp = getattr(delegate, 'hitpoints', None)
            if isinstance(prev_hp, (int, float)) and isinstance(cur_hp, (int, float)):
                if cur_hp > prev_hp - dmg:
                    delegate.hitpoints = prev_hp - dmg
                    if delegate.hitpoints <= 0:
                        try:
                            delegate.handlemessage(bs.DieMessage(how=bs.DeathType.IMPACT))
                        except Exception:
                            pass

            # 2) Knockout + unconditional torso launch so characters fly away like powerups
            if n.exists():
                try:
                    if delegate.is_alive():
                        n.handlemessage('knockout', KNOCKOUT_MS)
                except Exception:
                    pass

                _apply_char_launch(n, fx, fz, launch_speed, force_mag)
                bs.timer(0.03, CallStrict(_apply_char_launch, n, fx, fz, launch_speed * 0.85, force_mag * 0.85))
        else:
            # Fling powerups ('prop'), bombs, and crates outward
            obj_speed = ITEM_LAUNCH_SPEED * falloff
            try:
                n.handlemessage(
                    'impulse',
                    tp[0], tp[1], tp[2],
                    fx * obj_speed, 11.5, fz * obj_speed,
                    ITEM_PUSH_FORCE * falloff, obj_speed, 0, 0,
                    fx * 0.85, 0.55, fz * 0.85,
                )
            except Exception:
                pass


# =====================================================================
# GROUNDED SHINRA TENSEI SEQUENCE
# =====================================================================
def _cast_shinra_tensei(caster: Spaz) -> None:
    """Grounded Rinnegan shield surge followed immediately by Almighty Push."""
    if not caster.is_alive() or not caster.node or not caster.node.exists():
        return

    c_node = caster.node
    cp = c_node.position

    # Shift arena tint briefly
    activity = bs.get_foreground_host_activity() or bs.getactivity()
    gnode = getattr(activity, 'globalsnode', None)
    orig_tint = None
    if gnode and gnode.exists():
        if not getattr(activity, '_pain_tint_active', False):
            activity._pain_orig_tint = tuple(gnode.tint)
        activity._pain_tint_active = True
        orig_tint = activity._pain_orig_tint
        gnode.tint = DARK_TINT

    # Grounded Rinnegan shield barrier + aura light during charge
    charge_shield = bs.newnode(
        'shield',
        owner=c_node,
        attrs={'color': (1.1, 0.35, 2.2), 'radius': 1.25},
    )
    c_node.connectattr('position_center', charge_shield, 'position')

    light = bs.newnode(
        'light',
        owner=c_node,
        attrs={
            'color': PURPLE_COLOR,
            'radius': 0.55,
            'intensity': 0.75,
            'volume_intensity_scale': 0.0,
        },
    )
    c_node.connectattr('torso_position', light, 'position')

    bs.broadcastmessage("👁️ FEEL PAIN... ACCEPT PAIN... KNOW PAIN...", color=PURPLE_COLOR, transient=True)
    try:
        bs.getsound('powerdown01').play(position=cp)
    except Exception:
        pass

    bs.emitfx(position=cp, count=18, scale=0.9, spread=0.35, chunk_type='spark')

    def _detonate() -> None:
        if charge_shield and charge_shield.exists():
            charge_shield.delete()
        if light and light.exists():
            light.delete()

        if gnode and gnode.exists() and orig_tint is not None:
            gnode.tint = orig_tint
        if activity is not None:
            activity._pain_tint_active = False

        if caster.is_alive() and c_node.exists():
            _trigger_almighty_push(caster)

    bs.timer(CHARGE_DURATION, CallStrict(_detonate))


# =====================================================================
# PLUGIN INPUT HOOKS (PUNCH -> GRAB -> PUNCH)
# =====================================================================
# ba_meta export babase.Plugin
class FeelPainPlugin(babase.Plugin):
    def on_app_running(self) -> None:
        _old_punch_press = Spaz.on_punch_press
        _old_pickup_press = Spaz.on_pickup_press

        def _new_punch_press(self: Spaz) -> None:
            if getattr(self, 'is_clone', False) or isinstance(self, SpazBot) or not self.is_alive():
                _old_punch_press(self)
                return

            t = bs.time()
            grab_time = getattr(self, '_pain_grab2_time', 0.0)

            # Step 3: Second Punch after Punch -> Grab unleashes Shinra Tensei
            if t - grab_time <= COMBO_STEP_WINDOW:
                self._pain_grab2_time = 0.0
                self._pain_punch1_time = 0.0

                last_cast = getattr(self, '_last_pain_time', 0.0)
                if t - last_cast < PAIN_COOLDOWN:
                    rem = int(math.ceil(PAIN_COOLDOWN - (t - last_cast)))
                    bs.broadcastmessage(f"RINNEGAN RECHARGING ({rem}s)", color=(1.0, 0.45, 0.45), transient=True)
                    return

                self._last_pain_time = t
                _cast_shinra_tensei(self)
                return

            # Step 1: First Punch primes the sequence
            self._pain_punch1_time = t
            _old_punch_press(self)

        def _new_pickup_press(self: Spaz) -> None:
            if getattr(self, 'is_clone', False) or isinstance(self, SpazBot) or not self.is_alive():
                _old_pickup_press(self)
                return

            t = bs.time()
            punch1 = getattr(self, '_pain_punch1_time', 0.0)

            # Step 2: Grab after first Punch advances the combo
            if t - punch1 <= COMBO_STEP_WINDOW:
                self._pain_punch1_time = 0.0
                self._pain_grab2_time = t
                if self.node and self.node.exists():
                    bs.emitfx(position=self.node.position, count=8, scale=0.6, chunk_type='spark')

            _old_pickup_press(self)

        Spaz.on_punch_press = _new_punch_press
        Spaz.on_pickup_press = _new_pickup_press

        print("=== FEEL PAIN / SHINRA TENSEI JUTSU PLUGIN LOADED ===")
