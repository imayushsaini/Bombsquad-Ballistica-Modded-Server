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
from bascenev1lib.actor.spazbot import SpazBot

if TYPE_CHECKING:
    from typing import Tuple


# =====================================================================
# CONFIGURATION
# =====================================================================
CLONE_COUNT = 4              # Number of shadow clones spawned
CLONE_LIFETIME = 6.5         # Seconds clones stay active before poofing
JUTSU_COOLDOWN = 9.0         # Seconds before jutsu can be cast again
DOUBLE_GRAB_WINDOW = 0.40    # Max seconds between two grab presses
BOMB_COMBO_WINDOW = 0.50     # Max seconds to hit bomb after double grab


# =====================================================================
# CHARACTER RESOLVER
# =====================================================================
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

        try:
            full_name = player.getname(full=True)
            profiles = babase.app.config.get('Player Profiles', {})
            for prof_name, prof_data in profiles.items():
                if isinstance(prof_data, dict):
                    if prof_name in full_name or full_name in prof_name or 'Uchiha' in prof_name:
                        c = prof_data.get('character') or prof_data.get('CHARACTER') or prof_data.get('Character')
                        if c:
                            return c
        except Exception:
            pass

    try:
        apps = getattr(spazappearance, 'appearances', {})
        for name in apps.keys():
            nl = name.lower()
            if any(k in nl for k in ['uchiha', 'sasuke', 'ninja']):
                return name
    except Exception:
        pass

    return 'Spaz'


def _copy_spaz_visuals(src_node: bs.Node, dst_node: bs.Node, char_name: str) -> None:
    """Clones every mesh, texture, scale, and color directly onto the clone node."""
    if not dst_node or not dst_node.exists():
        return

    try:
        apps = getattr(spazappearance, 'appearances', {})
        app = apps.get(char_name)
        if app:
            mesh_map = [
                ('head_mesh', app.head_mesh),
                ('torso_mesh', app.torso_mesh),
                ('pelvis_mesh', app.pelvis_mesh),
                ('upper_arm_mesh', app.upper_arm_mesh),
                ('forearm_mesh', app.forearm_mesh),
                ('hand_mesh', app.hand_mesh),
                ('upper_leg_mesh', app.upper_leg_mesh),
                ('lower_leg_mesh', app.lower_leg_mesh),
                ('toes_mesh', app.toes_mesh),
            ]
            for attr, mname in mesh_map:
                try:
                    if mname:
                        setattr(dst_node, attr, bs.getmesh(mname))
                except Exception:
                    pass

            try:
                if app.color_texture:
                    dst_node.color_texture = bs.gettexture(app.color_texture)
                if app.color_mask_texture:
                    dst_node.color_mask_texture = bs.gettexture(app.color_mask_texture)
            except Exception:
                pass
    except Exception:
        pass

    if src_node and src_node.exists():
        attrs = [
            'head_mesh',
            'torso_mesh',
            'pelvis_mesh',
            'upper_arm_mesh',
            'forearm_mesh',
            'hand_mesh',
            'upper_leg_mesh',
            'lower_leg_mesh',
            'toes_mesh',
            'color_texture',
            'color_mask_texture',
            'color',
            'highlight',
            'style',
            'head_mesh_scale',
            'torso_mesh_scale',
            'pelvis_mesh_scale',
        ]
        for attr in attrs:
            try:
                val = getattr(src_node, attr, None)
                if val is not None:
                    setattr(dst_node, attr, val)
            except Exception:
                pass


# =====================================================================
# SHADOW CLONE ACTOR
# =====================================================================
class ShadowClone(Spaz):
    def __init__(
        self,
        owner_spaz: Spaz,
        position: Tuple[float, float, float],
        angle: float = 0.0,
    ) -> None:
        self.is_clone = True
        self.owner_spaz = owner_spaz
        self._dead_or_poofed = False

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
            start_invincible=False,
            can_accept_powerups=False,
        )

        self.autoretain()

        # Enforce exact visual duplication
        if self.node and self.node.exists():
            _copy_spaz_visuals(owner_node, self.node, char_name)

            # Safeguard: provide damage_smoothed if custom node wrapper permits
            try:
                self.node.damage_smoothed = 0.0
            except Exception:
                pass

            # Replicate player's floating nametag
            player = getattr(owner_spaz, 'player', None) or getattr(owner_spaz, 'source_player', None)
            player_name = None
            if player is not None:
                try:
                    player_name = player.getname(full=True)
                except Exception:
                    pass

            if player_name:
                math_node = bs.newnode(
                    'math',
                    owner=self.node,
                    attrs={'input1': (0.0, 1.3, 0.0), 'operation': 'add'}
                )
                self.node.connectattr('torso_position', math_node, 'input2')
                self._name_node = bs.newnode(
                    'text',
                    owner=self.node,
                    attrs={
                        'text': player_name,
                        'in_world': True,
                        'scale': 0.01,
                        'color': (1.0, 1.0, 1.0),
                        'h_align': 'center'
                    }
                )
                math_node.connectattr('output', self._name_node, 'position')

            self.node.handlemessage('stand', position[0], position[1], position[2], angle)

        weak_call = getattr(babase, 'WeakCallStrict', getattr(babase, 'WeakCall', CallStrict))
        self._ai_timer = bs.Timer(0.12, weak_call(self._update_ai), repeat=True)
        self._lifetimer = bs.Timer(CLONE_LIFETIME, weak_call(self.poof_away))

    def poof_away(self) -> None:
        if self._dead_or_poofed:
            return
        self._dead_or_poofed = True

        self._ai_timer = None
        self._lifetimer = None

        if self.owner_spaz and hasattr(self.owner_spaz, '_my_clones'):
            try:
                self.owner_spaz._my_clones.remove(self)
            except ValueError:
                pass

        if self.node and self.node.exists():
            pos = self.node.position

            bs.emitfx(
                position=pos,
                count=30,
                scale=1.4,
                spread=0.6,
                chunk_type='spark'
            )
            flash = bs.newnode('flash', attrs={
                'position': (pos[0], pos[1] + 0.4, pos[2]),
                'size': 1.3,
                'color': (1.0, 1.0, 1.0)
            })
            bs.timer(0.15, flash.delete)

            try:
                bs.getsound('pop01').play(position=pos)
                bs.getsound('swish').play(position=pos)
            except Exception:
                pass

            self.node.delete()

    def handlemessage(self, msg: Any) -> Any:
        if isinstance(msg, bs.DieMessage):
            self.poof_away()
            return None

        # Intercept HitMessage to poof on heavy damage and silence damage_smoothed errors
        if isinstance(msg, bs.HitMessage):
            dmg = getattr(msg, 'damage', 0.0) or getattr(msg, 'flat_damage', 0.0) or 0.0
            # Direct punches or blast damage dispel shadow clones immediately
            if dmg > 45.0:
                self.poof_away()
                return None
            try:
                return super().handlemessage(msg)
            except AttributeError:
                return None

        return super().handlemessage(msg)

    # =================================================================
    # CLONE COMBAT AI
    # =================================================================
    def _update_ai(self) -> None:
        if self._dead_or_poofed or not self.is_alive() or not self.node or not self.node.exists():
            return

        my_pos = self.node.position
        closest_enemy = None
        min_dist = 999.0

        for node in bs.getnodes():
            if not node.exists() or node.getnodetype() != 'spaz':
                continue
            if node == self.node:
                continue

            delegate = node.getdelegate(object)

            if self.owner_spaz and (node == getattr(self.owner_spaz, 'node', None) or delegate == self.owner_spaz):
                continue

            if getattr(delegate, 'is_clone', False):
                continue

            if hasattr(delegate, 'is_alive') and not delegate.is_alive():
                continue

            epos = node.position
            dx = epos[0] - my_pos[0]
            dy = epos[1] - my_pos[1]
            dz = epos[2] - my_pos[2]
            dist = math.hypot(dx, dz)

            if abs(dy) < 3.0 and dist < min_dist:
                min_dist = dist
                closest_enemy = (node, dx, dz, dist)

        if closest_enemy is not None:
            _, dx, dz, dist = closest_enemy
            nx = dx / dist if dist > 0.05 else 0.0
            nz = dz / dist if dist > 0.05 else 0.0

            self.node.move_left_right = max(-1.0, min(1.0, nx * 1.4))
            self.node.move_up_down = max(-1.0, min(1.0, -nz * 1.4))
            self.node.run = 1.0

            if dist < 1.35:
                self.on_punch_press()
                bs.timer(0.08, babase.CallStrict(self.on_punch_release))
                if random.random() < 0.28:
                    self.on_jump_press()
                    bs.timer(0.1, babase.CallStrict(self.on_jump_release))
            elif dist < 2.3 and random.random() < 0.16:
                self.on_jump_press()
                bs.timer(0.08, babase.CallStrict(self.on_jump_release))
                bs.timer(0.12, babase.CallStrict(self.on_punch_press))
                bs.timer(0.20, babase.CallStrict(self.on_punch_release))
        else:
            if self.owner_spaz and self.owner_spaz.is_alive() and self.owner_spaz.node and self.owner_spaz.node.exists():
                opos = self.owner_spaz.node.position
                odx = opos[0] - my_pos[0]
                odz = opos[2] - my_pos[2]
                odist = math.hypot(odx, odz)

                if odist > 2.2:
                    nx = odx / odist
                    nz = odz / odist
                    self.node.move_left_right = max(-1.0, min(1.0, nx))
                    self.node.move_up_down = max(-1.0, min(1.0, -nz))
                    self.node.run = 1.0 if odist > 4.0 else 0.0
                else:
                    self.node.move_left_right = 0.0
                    self.node.move_up_down = 0.0
                    self.node.run = 0.0
            else:
                self.node.move_left_right = 0.0
                self.node.move_up_down = 0.0


# =====================================================================
# JUTSU ACTIVATOR
# =====================================================================
def _cast_shadow_clone_jutsu(spaz: Spaz) -> None:
    if not spaz.is_alive() or not spaz.node:
        return

    act = bs.getactivity()
    if not act:
        return

    pos = spaz.node.position

    bs.emitfx(position=pos, count=35, scale=1.8, spread=0.7, chunk_type='spark')
    try:
        bs.getsound('pop01').play(position=pos)
        bs.getsound('swish').play(position=pos)
    except Exception:
        pass

    bs.broadcastmessage("⚡ KAGE BUNSHIN NO JUTSU! ⚡", color=(1.0, 0.85, 0.2), transient=True)

    offsets = [
        (1.2, 0.0),
        (-1.2, 0.0),
        (0.0, 1.2),
        (0.0, -1.2),
    ]

    if not hasattr(spaz, '_my_clones'):
        spaz._my_clones = []

    with act.context:
        for ox, oz in offsets:
            cpos = (pos[0] + ox, pos[1] + 0.15, pos[2] + oz)

            bs.emitfx(position=cpos, count=25, scale=1.4, spread=0.5, chunk_type='spark')
            flash = bs.newnode('flash', attrs={
                'position': (cpos[0], cpos[1] + 0.4, cpos[2]),
                'size': 1.2,
                'color': (1.0, 1.0, 1.0)
            })
            bs.timer(0.16, flash.delete)

            angle = math.degrees(math.atan2(-ox, -oz))
            clone = ShadowClone(owner_spaz=spaz, position=cpos, angle=angle)
            spaz._my_clones.append(clone)


# =====================================================================
# PLUGIN INPUT HOOKS (GRAB -> GRAB -> BOMB)
# =====================================================================
# ba_meta export babase.Plugin
class ShadowClonePlugin(babase.Plugin):
    def on_app_running(self) -> None:
        _old_pickup_press = Spaz.on_pickup_press

        def _new_pickup_press(self: Spaz) -> None:
            if getattr(self, 'is_clone', False):
                _old_pickup_press(self)
                return

            if not isinstance(self, SpazBot) and self.is_alive():
                t = bs.time()
                last_grab = getattr(self, '_last_grab_time', 0.0)
                self._last_grab_time = t

                if t - last_grab <= DOUBLE_GRAB_WINDOW:
                    self._clone_combo_armed_time = t
                    if self.node:
                        bs.emitfx(position=self.node.position, count=6, scale=0.6, chunk_type='spark')

            _old_pickup_press(self)

        Spaz.on_pickup_press = _new_pickup_press

        _old_bomb_press = Spaz.on_bomb_press

        def _new_bomb_press(self: Spaz) -> None:
            if getattr(self, 'is_clone', False):
                _old_bomb_press(self)
                return

            if not isinstance(self, SpazBot) and self.is_alive():
                t = bs.time()
                armed_time = getattr(self, '_clone_combo_armed_time', 0.0)
                last_jutsu = getattr(self, '_last_jutsu_success', 0.0)

                if (t - armed_time <= BOMB_COMBO_WINDOW):
                    self._clone_combo_armed_time = 0.0

                    if t - last_jutsu >= JUTSU_COOLDOWN:
                        self._last_jutsu_success = t
                        _cast_shadow_clone_jutsu(self)
                        return
                    else:
                        rem = int(math.ceil(JUTSU_COOLDOWN - (t - last_jutsu)))
                        bs.broadcastmessage(f"CHAKRA RECHARGING ({rem}s)", color=(1, 0.4, 0.4), transient=True)

            _old_bomb_press(self)

        Spaz.on_bomb_press = _new_bomb_press
        print("=== STANDALONE SHADOW CLONE JUTSU PLUGIN LOADED ===")
