# Released under the MIT License. See LICENSE for details.
"""Additional custom superpowers: Energy Beam, Ground Slam, Shadow Step, and Frost Nova."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

import bascenev1 as bs
from bascenev1lib.actor.bomb import Blast
from bascenev1lib.actor.spaz import Spaz

if TYPE_CHECKING:
    from typing import Iterator

COMBO_STEP_WINDOW = 0.50

ENERGY_BEAM_COOLDOWN = 7.0
GROUND_SLAM_COOLDOWN = 8.0
SHADOW_STEP_COOLDOWN = 5.0
FROST_NOVA_COOLDOWN = 9.0


def _facing_dir(spaz: Spaz) -> bs.Vec3:
    center = spaz.node.position_center
    forward = spaz.node.position_forward
    vec = bs.Vec3(center[0] - forward[0], 0.0, center[2] - forward[2])
    if vec.length() <= 1e-5:
        return bs.Vec3(0.0, 0.0, 1.0)
    return vec.normalized()


def _check_cooldown(spaz: Spaz, attr: str, cooldown: float, label: str) -> bool:
    t = bs.time()
    last = getattr(spaz, attr, 0.0)
    if t - last < cooldown:
        rem = int(math.ceil(cooldown - (t - last)))
        bs.broadcastmessage(
            f'{label} recharging ({rem}s)',
            color=(0.9, 0.5, 0.2),
            transient=True,
        )
        return False
    setattr(spaz, attr, t)
    return True


def _iter_enemies(
    caster: Spaz, center_pos: tuple[float, float, float], max_radius: float
) -> Iterator[tuple[bs.Node, Spaz, float, float, float]]:
    """Yield (node, delegate, dx, dz, dist) for living non-teammate Spaz nodes in range."""
    caster_player = getattr(caster, 'source_player', None)
    caster_team = getattr(caster_player, 'team', None)

    for node in bs.getnodes():
        if not node or node is caster.node or node.getnodetype() != 'spaz':
            continue
        delegate = node.getdelegate(object)
        if not isinstance(delegate, Spaz) or not delegate.is_alive():
            continue
        if getattr(delegate, 'is_clone', False):
            continue
        target_player = getattr(delegate, 'source_player', None)
        if (
            caster_team is not None
            and target_player is not None
            and getattr(target_player, 'team', None) is caster_team
        ):
            continue

        tp = node.position
        dx = tp[0] - center_pos[0]
        dy = tp[1] - center_pos[1]
        dz = tp[2] - center_pos[2]
        dist = math.hypot(dx, dz)
        if dist <= max_radius and abs(dy) <= 3.0:
            yield node, delegate, dx, dz, dist


def _cleanup_nearby_bombs(caster: Spaz) -> None:
    if not caster.node:
        return
    c_pos = caster.node.position
    caster_player = getattr(caster, 'source_player', None)
    for node in bs.getnodes():
        if not node or node.getnodetype() != 'bomb':
            continue
        delegate = node.getdelegate(object)
        if getattr(delegate, 'owner', None) is caster_player:
            bp = node.position
            if math.hypot(bp[0] - c_pos[0], bp[2] - c_pos[2]) <= 3.5:
                try:
                    node.delete()
                except Exception:
                    pass


# =====================================================================
# 1. ENERGY BEAM  (Trigger: Punch -> Punch -> Grab)
# =====================================================================
def _fire_energy_beam(caster: Spaz) -> None:
    if not caster.is_alive() or not caster.node:
        return
    direction = _facing_dir(caster)
    pos = bs.Vec3(caster.node.torso_position) + direction * 0.8
    source_player = caster.getplayer(bs.Player, doraise=False)

    try:
        bs.getsound('laser').play(position=pos)
    except Exception:
        pass

    light = bs.newnode(
        'light',
        attrs={'position': pos, 'color': (0.2, 0.75, 1.0), 'radius': 0.45, 'intensity': 0.9},
    )
    bs.timer(0.45, light.delete)

    step = direction * 0.6
    cur = bs.Vec3(pos)
    for _ in range(32):
        bs.newnode(
            'explosion',
            owner=light,
            attrs={'position': cur, 'radius': 0.25, 'color': (0.2, 0.8, 1.0)},
        )
        bs.emitfx(position=cur, count=2, scale=0.45, spread=0.1, chunk_type='spark')

        hit_any = False
        for target_node, _delegate, _dx, _dz, _dist in _iter_enemies(caster, tuple(cur), 1.05):
            hit_any = True
            Blast(
                position=target_node.position,
                blast_radius=1.8,
                source_player=source_player,
            ).autoretain()
            break
        if hit_any:
            break
        cur = cur + step


def try_energy_beam_punch(spaz: Spaz) -> bool:
    t = bs.time()
    p1 = getattr(spaz, '_ebeam_punch1_time', 0.0)
    if p1 > 0.0 and (t - p1) <= COMBO_STEP_WINDOW:
        spaz._ebeam_punch1_time = 0.0
        spaz._ebeam_punch2_time = t
    else:
        spaz._ebeam_punch1_time = t
        spaz._ebeam_punch2_time = 0.0
    return False


def try_energy_beam_pickup(spaz: Spaz) -> bool:
    t = bs.time()
    p2 = getattr(spaz, '_ebeam_punch2_time', 0.0)
    if t - p2 <= COMBO_STEP_WINDOW:
        spaz._ebeam_punch1_time = 0.0
        spaz._ebeam_punch2_time = 0.0
        if not _check_cooldown(spaz, '_ebeam_last_used', ENERGY_BEAM_COOLDOWN, 'Energy Beam'):
            return True
        _fire_energy_beam(spaz)
        return True
    return False


# =====================================================================
# 2. GROUND SLAM  (Trigger: Jump -> Bomb -> Bomb)
# =====================================================================
def _detonate_ground_slam(caster: Spaz) -> None:
    if not caster.is_alive() or not caster.node:
        return
    pos = caster.node.position
    source_player = caster.getplayer(bs.Player, doraise=False)
    bs.camerashake(1.0)
    bs.emitfx(position=pos, count=30, scale=1.2, spread=0.9, chunk_type='spark')
    try:
        bs.getsound('explosion01').play(position=pos)
    except Exception:
        pass

    Blast(
        position=pos,
        blast_radius=3.5,
        blast_type='normal',
        source_player=source_player,
    ).autoretain()

    for target_node, _delegate, dx, dz, dist in _iter_enemies(caster, pos, 4.5):
        mag = max(dist, 0.1)
        nx, nz = dx / mag, dz / mag
        target_node.handlemessage(
            'impulse',
            target_node.position[0],
            target_node.position[1],
            target_node.position[2],
            nx * 10.0,
            10.0,
            nz * 10.0,
            40.0,
            12.0,
            0.0,
            0,
            nx,
            0.7,
            nz,
        )


def _execute_ground_slam(caster: Spaz) -> None:
    if not caster.is_alive() or not caster.node:
        return
    _cleanup_nearby_bombs(caster)
    pos = caster.node.torso_position
    caster.node.handlemessage(
        'impulse',
        pos[0],
        pos[1],
        pos[2],
        0.0,
        -18.0,
        0.0,
        30.0,
        15.0,
        0.0,
        0,
        0.0,
        -1.0,
        0.0,
    )
    bs.timer(0.22, bs.WeakCallStrict(_detonate_ground_slam, caster))


def try_ground_slam_jump(spaz: Spaz) -> bool:
    spaz._gslam_jump_time = bs.time()
    spaz._gslam_bomb1_time = 0.0
    return False


def try_ground_slam_bomb(spaz: Spaz) -> bool:
    t = bs.time()
    b1 = getattr(spaz, '_gslam_bomb1_time', 0.0)
    if b1 > 0.0 and (t - b1) <= COMBO_STEP_WINDOW:
        spaz._gslam_jump_time = 0.0
        spaz._gslam_bomb1_time = 0.0
        if not _check_cooldown(spaz, '_gslam_last_used', GROUND_SLAM_COOLDOWN, 'Ground Slam'):
            return True
        _execute_ground_slam(spaz)
        return True

    jt = getattr(spaz, '_gslam_jump_time', 0.0)
    if t - jt <= COMBO_STEP_WINDOW:
        spaz._gslam_bomb1_time = t
    return False


# =====================================================================
# 3. SHADOW STEP  (Trigger: Grab -> Bomb -> Grab)
# =====================================================================
def _execute_shadow_step(caster: Spaz) -> None:
    if not caster.is_alive() or not caster.node:
        return
    _cleanup_nearby_bombs(caster)
    old_pos = caster.node.position
    direction = _facing_dir(caster)
    new_pos = (
        old_pos[0] + direction.x * 5.0,
        old_pos[1] + 0.35,
        old_pos[2] + direction.z * 5.0,
    )

    bs.emitfx(position=old_pos, count=18, scale=0.9, spread=0.4, chunk_type='spark')
    try:
        bs.getsound('swip').play(position=old_pos)
    except Exception:
        pass

    caster.node.handlemessage(bs.StandMessage(position=new_pos))
    bs.emitfx(position=new_pos, count=18, scale=0.9, spread=0.4, chunk_type='spark')


def try_shadow_step_pickup(spaz: Spaz) -> bool:
    t = bs.time()
    b1 = getattr(spaz, '_sstep_bomb_time', 0.0)
    if b1 > 0.0 and (t - b1) <= COMBO_STEP_WINDOW:
        spaz._sstep_grab1_time = 0.0
        spaz._sstep_bomb_time = 0.0
        if not _check_cooldown(spaz, '_sstep_last_used', SHADOW_STEP_COOLDOWN, 'Shadow Step'):
            return True
        _execute_shadow_step(spaz)
        return True

    spaz._sstep_grab1_time = t
    return False


def try_shadow_step_bomb(spaz: Spaz) -> bool:
    t = bs.time()
    g1 = getattr(spaz, '_sstep_grab1_time', 0.0)
    if g1 > 0.0 and (t - g1) <= COMBO_STEP_WINDOW:
        spaz._sstep_grab1_time = 0.0
        spaz._sstep_bomb_time = t
        return True
    return False


# =====================================================================
# 4. FROST NOVA  (Trigger: Grab -> Punch -> Grab)
# =====================================================================
def _execute_frost_nova(caster: Spaz) -> None:
    if not caster.is_alive() or not caster.node:
        return
    pos = caster.node.position
    bs.emitfx(position=pos, count=36, scale=1.1, spread=0.9, chunk_type='ice')
    try:
        bs.getsound('freeze').play(position=pos)
    except Exception:
        pass

    light = bs.newnode(
        'light',
        attrs={'position': pos, 'color': (0.3, 0.85, 1.0), 'radius': 1.2, 'intensity': 1.0},
    )
    bs.animate(light, 'radius', {0.0: 0.2, 0.25: 2.2, 0.5: 0.0})
    bs.timer(0.5, light.delete)

    for target_node, _delegate, dx, dz, dist in _iter_enemies(caster, pos, 4.5):
        target_node.handlemessage(bs.FreezeMessage())
        mag = max(dist, 0.1)
        nx, nz = dx / mag, dz / mag
        target_node.handlemessage(
            'impulse',
            target_node.position[0],
            target_node.position[1],
            target_node.position[2],
            nx * 6.0,
            4.0,
            nz * 6.0,
            15.0,
            8.0,
            0.0,
            0,
            nx,
            0.3,
            nz,
        )


def try_frost_nova_pickup(spaz: Spaz) -> bool:
    t = bs.time()
    p1 = getattr(spaz, '_fnova_punch_time', 0.0)
    if p1 > 0.0 and (t - p1) <= COMBO_STEP_WINDOW:
        spaz._fnova_grab1_time = 0.0
        spaz._fnova_punch_time = 0.0
        if not _check_cooldown(spaz, '_fnova_last_used', FROST_NOVA_COOLDOWN, 'Frost Nova'):
            return True
        _execute_frost_nova(spaz)
        return True

    spaz._fnova_grab1_time = t
    return False


def try_frost_nova_punch(spaz: Spaz) -> bool:
    t = bs.time()
    g1 = getattr(spaz, '_fnova_grab1_time', 0.0)
    if g1 > 0.0 and (t - g1) <= COMBO_STEP_WINDOW:
        spaz._fnova_grab1_time = 0.0
        spaz._fnova_punch_time = t
    return False
