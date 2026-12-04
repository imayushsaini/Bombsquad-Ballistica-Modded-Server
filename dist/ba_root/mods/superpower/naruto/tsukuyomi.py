# ba_meta require api 9
from __future__ import annotations

import math
import random
from typing import TYPE_CHECKING, Any

import babase
from babase import CallStrict
import bascenev1 as bs
from bascenev1lib.actor import spazappearance
from bascenev1lib.actor.spaz import Spaz

if TYPE_CHECKING:
    from typing import Sequence, Tuple


# =====================================================================
# CONFIGURATION
# =====================================================================
TSUKUYOMI_DURATION = 3.0         # Seconds victim is trapped in the Red Moon realm
TSUKUYOMI_COOLDOWN = 10.0        # Seconds before Tsukuyomi can be cast again
TSUKUYOMI_RANGE = 5.5            # Max targeting distance (meters)

COMBO_STEP_WINDOW = 0.45         # Max seconds between Bomb -> Grab -> Bomb presses
STRIKE_INTERVAL = 0.40           # Seconds between shadow clone strikes
TICK_DAMAGE = 65                 # Damage per ghost strike wave (~390 total over 3.0s)
EXHAUSTION_KNOCKOUT_MS = 1500.0  # 1.5s knockout stun when genjutsu shatters

ENABLE_ARENA_RED_TINT = True     # Set False if you don't want other players' screens tinted red
CRIMSON_TINT = (0.85, 0.28, 0.28)   # Balanced blood-red sky/arena tint
CRIMSON_COLOR = (0.95, 0.12, 0.15)  # Mangekyo Sharingan text & spark accent


# =====================================================================
# CHARACTER RESOLVER & VISUAL DUPLICATOR (API 9 *_model COMPATIBLE)
# =====================================================================
def _get_player_client_id(spaz: Spaz) -> int | None:
    """Extracts the network client_id for a human Spaz player if available."""
    player = getattr(spaz, 'source_player', None) or getattr(spaz, 'player', None)
    if player is None:
        return None
    splayer = getattr(player, 'sessionplayer', None)
    if splayer is None:
        return None
    inp = getattr(splayer, 'inputdevice', None)
    if inp is None:
        return None
    cid = getattr(inp, 'client_id', None)
    return cid if isinstance(cid, int) else None


def _resolve_character_name(owner_spaz: Spaz) -> str:
    """Finds the true character profile name used by the player."""
    for attr in ['character', '_character']:
        val = getattr(owner_spaz, attr, None)
        if val and val != 'Spaz':
            return val

    player = getattr(owner_spaz, 'player', None) or getattr(owner_spaz, 'source_player', None)
    if player is not None:
        char = getattr(player, 'character', None)
        if char and char != 'Spaz':
            return char

        splayer = getattr(player, 'sessionplayer', None)
        if splayer is not None:
            char = getattr(splayer, 'character', None)
            if char and char != 'Spaz':
                return char

        if getattr(player, 'is_local', False):
            try:
                full_name = player.getname(full=True)
                profiles = babase.app.config.get('Player Profiles', {})
                for prof_name, prof_data in profiles.items():
                    if isinstance(prof_data, dict):
                        if prof_name in full_name or full_name in prof_name:
                            c = (
                                prof_data.get('character')
                                or prof_data.get('CHARACTER')
                                or prof_data.get('Character')
                            )
                            if c:
                                return c
            except Exception:
                pass

    return 'Spaz'


def _copy_spaz_visuals(src_node: bs.Node, dst_node: bs.Node, char_name: str) -> None:
    """Clones every API 9 model, texture, scale, and color directly onto the clone node."""
    if not dst_node or not dst_node.exists():
        return

    # 1. Fallback from spazappearance registry if available on server
    try:
        apps = getattr(spazappearance, 'appearances', {})
        app = apps.get(char_name)
        if app:
            get_model_fn = getattr(bs, 'getmodel', None) or getattr(bs, 'getmesh', None)
            model_pairs = [
                ('head_model', getattr(app, 'head_model', None) or getattr(app, 'head_mesh', None)),
                ('torso_model', getattr(app, 'torso_model', None) or getattr(app, 'torso_mesh', None)),
                ('pelvis_model', getattr(app, 'pelvis_model', None) or getattr(app, 'pelvis_mesh', None)),
                ('upper_arm_model', getattr(app, 'upper_arm_model', None) or getattr(app, 'upper_arm_mesh', None)),
                ('forearm_model', getattr(app, 'forearm_model', None) or getattr(app, 'forearm_mesh', None)),
                ('hand_model', getattr(app, 'hand_model', None) or getattr(app, 'hand_mesh', None)),
                ('upper_leg_model', getattr(app, 'upper_leg_model', None) or getattr(app, 'upper_leg_mesh', None)),
                ('lower_leg_model', getattr(app, 'lower_leg_model', None) or getattr(app, 'lower_leg_mesh', None)),
                ('toes_model', getattr(app, 'toes_model', None) or getattr(app, 'toes_mesh', None)),
            ]
            if get_model_fn is not None:
                for attr, mname in model_pairs:
                    if mname:
                        try:
                            setattr(dst_node, attr, get_model_fn(mname))
                        except Exception:
                            pass

            try:
                if getattr(app, 'color_texture', None):
                    dst_node.color_texture = bs.gettexture(app.color_texture)
                if getattr(app, 'color_mask_texture', None):
                    dst_node.color_mask_texture = bs.gettexture(app.color_mask_texture)
            except Exception:
                pass
    except Exception:
        pass

    # 2. Direct live node copy (works for all custom server characters & skins)
    if src_node and src_node.exists():
        attrs = [
            'head_model',
            'torso_model',
            'pelvis_model',
            'upper_arm_model',
            'forearm_model',
            'hand_model',
            'upper_leg_model',
            'lower_leg_model',
            'toes_model',
            'color_texture',
            'color_mask_texture',
            'color',
            'highlight',
            'style',
            'head_model_scale',
            'torso_model_scale',
            'pelvis_model_scale',
        ]
        for attr in attrs:
            try:
                val = getattr(src_node, attr, None)
                if val is not None:
                    setattr(dst_node, attr, val)
            except Exception:
                pass


# =====================================================================
# TSUKUYOMI ILLUSION CLONE ACTOR
# =====================================================================
class TsukuyomiClone(Spaz):
    def __init__(
        self,
        owner_spaz: Spaz,
        position: Tuple[float, float, float],
        angle: float = 0.0,
    ) -> None:
        self.is_clone = True
        self.owner_spaz = owner_spaz
        self._despawned = False

        owner_node = owner_spaz.node
        char_name = _resolve_character_name(owner_spaz)

        color = (1.0, 1.0, 1.0)
        highlight = (1.0, 1.0, 1.0)
        if owner_node and owner_node.exists():
            try:
                color = owner_node.color
                highlight = owner_node.highlight
            except Exception:
                pass

        super().__init__(
            color=color,
            highlight=highlight,
            character=char_name,
            source_player=None,
            start_invincible=True,
            can_accept_powerups=False,
        )

        self.autoretain()
        self.hitpoints = 9999
        self.hitpoints_max = 9999

        if self.node and self.node.exists():
            # Copy exact API 9 models, textures, scales, and colors from caster
            _copy_spaz_visuals(owner_node, self.node, char_name)

            # Apply a subtle crimson-shadow illusion shade over the copied colors
            try:
                c = self.node.color
                h = self.node.highlight
                self.node.color = (max(0.15, c[0] * 0.55), max(0.08, c[1] * 0.40), max(0.08, c[2] * 0.40))
                self.node.highlight = (min(1.0, h[0] * 0.70 + 0.20), max(0.08, h[1] * 0.40), max(0.08, h[2] * 0.40))
            except Exception:
                pass

            self.node.handlemessage('stand', position[0], position[1], position[2], angle)

        bs.emitfx(position=position, count=12, scale=0.8, spread=0.3, chunk_type='spark')

    def despawn(self) -> None:
        if self._despawned:
            return
        self._despawned = True
        if self.node and self.node.exists():
            pos = self.node.position
            bs.emitfx(position=pos, count=12, scale=0.75, spread=0.3, chunk_type='spark')
            try:
                self.node.delete()
            except Exception:
                pass

    def handlemessage(self, msg: Any) -> Any:
        if isinstance(msg, bs.DieMessage):
            self.despawn()
            return None
        if isinstance(msg, bs.HitMessage):
            return None
        return super().handlemessage(msg)


# =====================================================================
# TARGET ACQUISITION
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


def _find_tsukuyomi_target(caster: Spaz) -> Spaz | None:
    """Prioritizes enemies in front within 5.5m, falling back to nearest within 5.5m."""
    if not caster.node or not caster.node.exists():
        return None

    c_node = caster.node
    c_pos = c_node.position
    dir_x, dir_z = _get_facing_xz(c_node)
    caster_team = getattr(caster.source_player, 'team', None)

    front_target: Spaz | None = None
    front_score = 999.0

    any_target: Spaz | None = None
    any_dist = 999.0

    for n in bs.getnodes():
        if not n.exists() or n == c_node or n.getnodetype() != 'spaz':
            continue

        delegate = n.getdelegate(object)
        if not isinstance(delegate, Spaz):
            continue
        if getattr(delegate, 'is_clone', False) or not delegate.is_alive():
            continue
        if getattr(delegate, '_tsukuyomi_trapped', False):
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

        if dist > TSUKUYOMI_RANGE or abs(dy) > 2.2:
            continue

        if dist < any_dist:
            any_dist = dist
            any_target = delegate

        dot = ((dx / dist) * dir_x) + ((dz / dist) * dir_z) if dist > 0.05 else 1.0
        if dot >= 0.0:
            score = dist * (1.3 - (0.3 * dot))
            if score < front_score:
                front_score = score
                front_target = delegate

    return front_target if front_target is not None else any_target


def _clear_starter_bomb(caster: Spaz) -> None:
    """Deletes any bomb dropped or held during the Bomb -> Grab -> Bomb combo."""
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
            if math.hypot(bp[0] - c_pos[0], bp[2] - c_pos[2]) <= 4.0:
                try:
                    n.delete()
                except Exception:
                    pass


# =====================================================================
# TSUKUYOMI REALM CONTROLLER
# =====================================================================
def _face_clone_toward(clone: TsukuyomiClone, target_pos: Sequence[float]) -> None:
    """Orients a shadow clone directly toward the victim's position."""
    if not clone or not clone.node or not clone.node.exists():
        return
    cp = clone.node.position
    dx = target_pos[0] - cp[0]
    dz = target_pos[2] - cp[2]
    mag = math.hypot(dx, dz)
    if mag > 0.02:
        clone.node.move_left_right = dx / mag
        clone.node.move_up_down = -dz / mag


def _swing_clone_punch(clone: TsukuyomiClone, target_pos: Sequence[float]) -> None:
    """Executes a grounded punch swing from a clone toward the victim."""
    if not clone or not clone.node or not clone.node.exists():
        return
    _face_clone_toward(clone, target_pos)
    try:
        clone.on_punch_press()

        def _release() -> None:
            if clone and clone.node and clone.node.exists():
                try:
                    clone.on_punch_release()
                except Exception:
                    pass

        bs.timer(0.08, CallStrict(_release))
    except Exception:
        pass


def _cast_tsukuyomi(caster: Spaz, target: Spaz) -> None:
    """Pulls the target into the blood-red Tsukuyomi illusion dimension."""
    if not caster.is_alive() or not target.is_alive():
        return
    if not caster.node or not caster.node.exists() or not target.node or not target.node.exists():
        return

    act = bs.get_foreground_host_activity() or bs.getactivity()
    if not act:
        return

    _clear_starter_bomb(caster)
    target._tsukuyomi_trapped = True
    target._tsukuyomi_ended = False
    t_node = target.node
    anchor_pos = tuple(t_node.position)
    c_pos = caster.node.position

    # 1. Piercing Mangekyo audio & private screen message to caster + victim only
    try:
        bs.getsound('laser').play(position=c_pos)
        bs.getsound('powerdown01').play(position=anchor_pos)
    except Exception:
        pass

    private_clients = [
        cid for cid in (_get_player_client_id(caster), _get_player_client_id(target))
        if cid is not None
    ]
    if private_clients:
        bs.screenmessage("👁️ TSUKUYOMI! 👁️", color=CRIMSON_COLOR, transient=True, clients=private_clients)
    else:
        bs.screenmessage("👁️ TSUKUYOMI! 👁️", color=CRIMSON_COLOR, transient=True)

    # 2. Shift arena atmosphere to balanced blood-red (optional)
    gnode = getattr(act, 'globalsnode', None) if ENABLE_ARENA_RED_TINT else None
    orig_tint = None
    if gnode and gnode.exists():
        if not getattr(act, '_tsukuyomi_tint_active', False):
            act._tsukuyomi_orig_tint = tuple(gnode.tint)
        act._tsukuyomi_tint_active = True
        orig_tint = act._tsukuyomi_orig_tint
        gnode.tint = CRIMSON_TINT

    # 3. Localized crimson light on the trapped target
    light = bs.newnode('light', owner=t_node, attrs={
        'color': CRIMSON_COLOR,
        'radius': 1.15,
        'intensity': 0.95,
        'volume_intensity_scale': 0.0
    })
    t_node.connectattr('torso_position', light, 'position')

    # 4. Spawn 3 Tsukuyomi clones once on the ground around the victim
    clones: list[TsukuyomiClone] = []
    radius = 0.85
    with act.context:
        for i in range(3):
            angle = (2.0 * math.pi * i) / 3.0
            ox = math.cos(angle) * radius
            oz = math.sin(angle) * radius
            cpos = (anchor_pos[0] + ox, anchor_pos[1] + 0.02, anchor_pos[2] + oz)
            face_deg = math.degrees(math.atan2(-ox, -oz))
            clone = TsukuyomiClone(owner_spaz=caster, position=cpos, angle=face_deg)
            clones.append(clone)

    # 5. Cleanup routine
    def _end_tsukuyomi() -> None:
        if getattr(target, '_tsukuyomi_ended', False):
            return
        target._tsukuyomi_ended = True
        target._tsukuyomi_trapped = False
        target._tsukuyomi_timers = []

        if light and light.exists():
            light.delete()

        for cl in clones:
            cl.despawn()
        clones.clear()

        if gnode and gnode.exists() and orig_tint is not None:
            gnode.tint = orig_tint
        if act is not None:
            act._tsukuyomi_tint_active = False

        if target.is_alive() and t_node.exists():
            end_pos = t_node.position
            try:
                t_node.hold_position_pressed = False
                bs.getsound('shieldDown').play(position=end_pos)
                t_node.handlemessage('knockout', EXHAUSTION_KNOCKOUT_MS)
            except Exception:
                pass

    # 6. Sensory paralysis + grounded clone ring lock (no mid-air StandMessage resets)
    def _trance_lock() -> None:
        if getattr(target, '_tsukuyomi_ended', False):
            return
        if not target.is_alive() or not t_node.exists():
            _end_tsukuyomi()
            return

        t_node.move_left_right = 0.0
        t_node.move_up_down = 0.0
        t_node.run = 0.0
        t_node.jump_pressed = False
        t_node.punch_pressed = False
        t_node.bomb_pressed = False
        t_node.pickup_pressed = False
        t_node.hold_position_pressed = True

        vel = t_node.velocity
        cur_p = t_node.position
        dx = anchor_pos[0] - cur_p[0]
        dz = anchor_pos[2] - cur_p[2]

        force_x = (dx * 45.0) - (vel[0] * 14.0)
        force_z = (dz * 45.0) - (vel[2] * 14.0)
        mag = math.hypot(force_x, force_z)
        if mag > 0.2:
            t_node.handlemessage(
                'impulse',
                cur_p[0], cur_p[1] - 0.15, cur_p[2],
                0.0, 0.0, 0.0,
                min(mag, 80.0), 0.0, 0.0, 0,
                force_x / mag, 0.0, force_z / mag
            )

        # Keep clones smoothly anchored on the ground around the victim
        for i, cl in enumerate(clones):
            if not cl or not cl.node or not cl.node.exists():
                continue
            angle = (2.0 * math.pi * i) / 3.0
            ideal_x = anchor_pos[0] + math.cos(angle) * radius
            ideal_z = anchor_pos[2] + math.sin(angle) * radius
            cp = cl.node.position
            cvel = cl.node.velocity
            cdx = ideal_x - cp[0]
            cdz = ideal_z - cp[2]
            c_fx = (cdx * 38.0) - (cvel[0] * 12.0)
            c_fz = (cdz * 38.0) - (cvel[2] * 12.0)
            c_mag = math.hypot(c_fx, c_fz)
            if c_mag > 0.25:
                cl.node.handlemessage(
                    'impulse',
                    cp[0], cp[1] - 0.15, cp[2],
                    0.0, 0.0, 0.0,
                    min(c_mag, 55.0), 0.0, 0.0, 0,
                    c_fx / c_mag, 0.0, c_fz / c_mag
                )
            _face_clone_toward(cl, cur_p)

    # 7. Active grounded clone punch assault every 0.40s
    def _ghost_strike() -> None:
        if getattr(target, '_tsukuyomi_ended', False):
            return
        if not target.is_alive() or not t_node.exists():
            _end_tsukuyomi()
            return

        cur_tp = t_node.position
        for cl in clones:
            if cl and cl.node and cl.node.exists():
                _swing_clone_punch(cl, cur_tp)

        bs.emitfx(
            position=(cur_tp[0], cur_tp[1] + 0.35, cur_tp[2]),
            velocity=(random.uniform(-1.8, 1.8), random.uniform(0.8, 2.2), random.uniform(-1.8, 1.8)),
            count=14,
            scale=0.85,
            spread=0.35,
            chunk_type='spark'
        )
        try:
            bs.getsound('punch01').play(position=cur_tp)
        except Exception:
            pass

        try:
            if hasattr(target, 'hitpoints') and target.hitpoints is not None:
                target.hitpoints -= TICK_DAMAGE
                if target.hitpoints <= 0:
                    target.handlemessage(bs.DieMessage())
                    _end_tsukuyomi()
        except AttributeError:
            pass
        except Exception:
            pass

    lock_timer = bs.Timer(0.02, CallStrict(_trance_lock), repeat=True)
    strike_timer = bs.Timer(STRIKE_INTERVAL, CallStrict(_ghost_strike), repeat=True)
    target._tsukuyomi_timers = [lock_timer, strike_timer]

    _ghost_strike()
    bs.timer(TSUKUYOMI_DURATION, CallStrict(_end_tsukuyomi))


# =====================================================================
# TRIGGER HANDLERS (BOMB -> GRAB -> BOMB)
# =====================================================================
def try_bomb_press(spaz: Spaz) -> bool:
    """Handle bomb press for Tsukuyomi combo. Returns True if consumed."""
    t = bs.time()
    grab_time = getattr(spaz, '_tsukuyomi_grab_time', 0.0)

    if t - grab_time <= COMBO_STEP_WINDOW:
        spaz._tsukuyomi_grab_time = 0.0
        spaz._tsukuyomi_bomb1_time = 0.0

        last_cast = getattr(spaz, '_last_tsukuyomi_time', 0.0)
        if t - last_cast < TSUKUYOMI_COOLDOWN:
            rem = int(math.ceil(TSUKUYOMI_COOLDOWN - (t - last_cast)))
            cid = _get_player_client_id(spaz)
            bs.screenmessage(
                f"MANGEKYO RECHARGING ({rem}s)",
                color=(1.0, 0.35, 0.35),
                transient=True,
                clients=[cid] if cid is not None else None,
            )
            return True

        target = _find_tsukuyomi_target(spaz)
        if target is None:
            cid = _get_player_client_id(spaz)
            bs.screenmessage(
                "NO TARGET IN RANGE (5.5m)",
                color=(0.9, 0.4, 0.4),
                transient=True,
                clients=[cid] if cid is not None else None,
            )
            try:
                if spaz.node and spaz.node.exists():
                    bs.getsound('error').play(position=spaz.node.position)
            except Exception:
                pass
            return True

        spaz._last_tsukuyomi_time = t
        _cast_tsukuyomi(spaz, target)
        return True

    spaz._tsukuyomi_bomb1_time = t
    return False


def try_pickup_press(spaz: Spaz) -> bool:
    """Handle grab press for Tsukuyomi combo. Returns True if consumed."""
    t = bs.time()
    bomb1_time = getattr(spaz, '_tsukuyomi_bomb1_time', 0.0)

    if t - bomb1_time <= COMBO_STEP_WINDOW:
        spaz._tsukuyomi_bomb1_time = 0.0
        spaz._tsukuyomi_grab_time = t
        if spaz.node and spaz.node.exists():
            bs.emitfx(
                position=spaz.node.position,
                count=8,
                scale=0.65,
                chunk_type='spark',
            )

    return False
