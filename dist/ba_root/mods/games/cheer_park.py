# Released under the MIT License. See LICENSE for details.
"""Cheer Park: an endless social hangout mini-game with interactive props and bots."""

# ba_meta require api 9
# (see https://ballistica.net/wiki/meta-tag-system)

from __future__ import annotations

import logging
import random
from typing import TYPE_CHECKING, override

import bascenev1 as bs
from bascenev1lib.actor.bomb import BombFactory
from bascenev1lib.actor.flag import Flag
from bascenev1lib.actor.powerupbox import PowerupBox, PowerupBoxFactory
from bascenev1lib.actor.scoreboard import Scoreboard
from bascenev1lib.actor.spaz import Spaz
from bascenev1lib.actor.spazbot import SpazBot, SpazBotDiedMessage, SpazBotSet
from bascenev1lib.gameutils import SharedObjects

from actor.anti_grav_area import AntiGravArea
from actor.cheer_props import Ball, BallDiedMessage, Puck, PuckDiedMessage
from actor.magic_box import MagicBox, MagicBoxDiedMessage
from actor.weapon_powerup import (
    WeaponPowerupBox,
    WeaponPowerupDiedMessage,
    are_custom_weapons_enabled,
)

if TYPE_CHECKING:
    from typing import Any, Sequence

EXCLUDED_POWERUPS = ['triple_bombs', 'ice_bombs', 'shield', 'curse']
MAX_LIVING_BOTS = 4
TARGET_DURATION_SECONDS = 30.0


def _pick_character(preferred: str, fallback: str) -> str:
    """Return preferred character if registered, otherwise a vanilla fallback."""
    classic = getattr(bs.app, 'classic', None)
    appearances = getattr(classic, 'spaz_appearances', None)
    if appearances and preferred in appearances:
        return preferred
    return fallback


class ZombieBot(SpazBot):
    """Fast melee bot that charges any targeted player."""

    character = _pick_character('zombie', 'Bones')
    charge_dist_max = 9999.0
    throw_dist_min = 9999.0
    throw_dist_max = 9999.0
    color = (0.2, 0.3, 0.3)
    highlight = (0.0, 0.3, 0.2)
    run = True
    punchiness = 1.2
    charge_speed_min = 4.0
    charge_speed_max = 15.0


class DogBot(SpazBot):
    """Fast melee companion bot variant."""

    character = _pick_character('dog', 'Jack Morgan')
    charge_dist_max = 9999.0
    throw_dist_min = 9999.0
    throw_dist_max = 9999.0
    color = (0.2, 0.3, 0.3)
    highlight = (0.0, 0.3, 0.2)
    run = True
    punchiness = 1.2
    charge_speed_min = 4.0
    charge_speed_max = 15.0


class TargetedBotSet(SpazBotSet):
    """BotSet that only targets players currently marked as killer_target."""

    @override
    def _update(self) -> None:
        try:
            bot_list = self._bot_lists[self._bot_update_list] = [
                b for b in self._bot_lists[self._bot_update_list] if b
            ]
        except Exception:
            bot_list = []
            logging.exception(
                'Error updating bot list: %s',
                self._bot_lists[self._bot_update_list],
            )
        self._bot_update_list = (
            self._bot_update_list + 1
        ) % self._bot_list_count

        player_pts: list[tuple[bs.Vec3, bs.Vec3]] = []
        activity = bs.getactivity(doraise=False)
        if activity is not None:
            for player in activity.players:
                if not isinstance(player, Player):
                    continue
                try:
                    if player.is_alive() and player.killer_target:
                        assert isinstance(player.actor, Spaz)
                        assert player.actor.node
                        player_pts.append(
                            (
                                bs.Vec3(player.actor.node.position),
                                bs.Vec3(player.actor.node.velocity),
                            )
                        )
                except Exception:
                    logging.exception('Error updating targeted bot player_pts.')

        for bot in bot_list:
            bot.set_player_points(player_pts)
            bot.update_ai()


class Player(bs.Player['Team']):
    """Player state for Cheer Park."""

    def __init__(self) -> None:
        super().__init__()
        self.killer_target: bool = False
        self.target_timer: bs.Timer | None = None


class Team(bs.Team[Player]):
    """Team state for Cheer Park."""

    def __init__(self) -> None:
        super().__init__()
        self.score: int = 0


# ba_meta export bascenev1.GameActivity
class CheerParkGame(bs.TeamGameActivity[Player, Team]):
    """Endless hangout mini-game with toys, anti-gravity zones, and bots."""

    name = 'Cheer Park'
    description = (
        'After a tough match, take some time to\n'
        'hang with your friends, HAVE FUN !!'
    )
    default_music = bs.MusicType.FLAG_CATCHER
    available_settings = [
        bs.IntChoiceSetting(
            'Bot Aggro Duration',
            choices=[
                ('15 Seconds', 15),
                ('30 Seconds', 30),
                ('60 Seconds', 60),
            ],
            default=30,
        ),
        bs.BoolSetting('Enable Weapons', default=True),
        bs.BoolSetting('Epic Mode', default=False),
    ]

    @override
    @classmethod
    def supports_session_type(cls, sessiontype: type[bs.Session]) -> bool:
        return issubclass(
            sessiontype, (bs.FreeForAllSession, bs.DualTeamSession)
        )

    @override
    @classmethod
    def get_supported_maps(cls, sessiontype: type[bs.Session]) -> list[str]:
        return ['Football Stadium']

    def __init__(self, settings: dict) -> None:
        super().__init__(settings)
        self._scoreboard = Scoreboard()
        self._target_duration = float(
            settings.get('Bot Aggro Duration', TARGET_DURATION_SECONDS)
        )
        self._epic_mode = bool(settings.get('Epic Mode', False))
        self._enable_weapons = bool(settings.get('Enable Weapons', True))
        self.slow_motion = self._epic_mode
        self._weapon_positions: dict[str, tuple[float, float, float]] = {
            'railgun': (-5.0, 1.5, -2.5),
            'rocket_launcher': (0.0, 1.5, -3.5),
            'katana': (5.0, 1.5, -2.5),
        }
        self._weapon_boxes: dict[str, WeaponPowerupBox] = {}

        self._swip_sound = bs.getsound('swip')
        self._bots: TargetedBotSet | None = None
        self._zombie_queue: int = 1
        self._flag: Flag | None = None
        self._ball: Ball | None = None
        self._puck: Puck | None = None
        self._box: MagicBox | None = None
        self._anti_grav_area: AntiGravArea | None = None
        self._ufo_node: bs.Node | None = None
        self._hud_text: bs.Node | None = None

        self._bot_spawn_timer: bs.Timer | None = None
        self._antizone_timer: bs.Timer | None = None

    @override
    def get_instance_description(self) -> str | Sequence:
        return (
            'Hang with your friends, play with props,\n'
            'or fight bots (they remember who attacks them!).'
        )

    @override
    def get_instance_description_short(self) -> str | Sequence:
        return 'Hang with your friends, HAVE FUN !!'

    @override
    def on_team_join(self, team: Team) -> None:
        team.score = 0
        if self.has_begun():
            self._update_scoreboard()

    @override
    def _standard_drop_powerup(self, index: int, expire: bool = True) -> None:
        PowerupBox(
            position=self.map.powerup_spawn_points[index],
            poweruptype=PowerupBoxFactory.get().get_random_powerup_type(
                excludetypes=EXCLUDED_POWERUPS
            ),
            expire=expire,
        ).autoretain()

    @override
    def on_begin(self) -> None:
        super().on_begin()
        self.setup_standard_powerup_drops(enable_tnt=True)

        self._bots = TargetedBotSet()
        self._zombie_queue = 1

        self._flag = Flag(
            color=(1.0, 1.0, 1.0),
            position=(0.5, 1.0, 2.25),
            touchable=True,
        )
        self._spawn_ball()
        self._spawn_puck()
        self._spawn_box()
        self._spawn_ufo()
        self._spawn_anti_grav_zone()
        if self._enable_weapons and are_custom_weapons_enabled():
            for weapon_type in self._weapon_positions:
                self._spawn_weapon_powerup(weapon_type)
        self._update_scoreboard()

        self._hud_text = bs.newnode(
            'text',
            attrs={
                'h_attach': 'center',
                'v_attach': 'top',
                'h_align': 'center',
                'v_align': 'center',
                'position': (0, -40),
                'maxwidth': 600,
                'vr_depth': 2,
                'scale': 0.9,
                'text': 'Beware of bots',
                'shadow': 1.0,
                'flatness': 1.0,
                'color': (0.9, 0.9, 0.9),
            },
        )

        self._bot_spawn_timer = bs.Timer(
            1.0, bs.WeakCallStrict(self._update_bots), repeat=True
        )
        self._antizone_timer = bs.Timer(
            25.0, bs.WeakCallStrict(self._spawn_anti_grav_zone), repeat=True
        )

    def _mark_player_target(self, player: Player) -> None:
        """Mark a player as a bot target for _target_duration seconds."""
        if not player:
            return
        player.killer_target = True
        player.target_timer = bs.Timer(
            self._target_duration,
            bs.WeakCallStrict(self._clear_player_target, player),
        )

    def _clear_player_target(self, player: Player) -> None:
        if player:
            player.killer_target = False
            player.target_timer = None

    @override
    def handlemessage(self, msg: Any) -> Any:
        if isinstance(msg, bs.PlayerDiedMessage):
            super().handlemessage(msg)
            player = msg.getplayer(Player)
            self.respawn_player(player)
            killer = msg.getkillerplayer(Player)
            if killer is not None and killer is not player and killer in self.players:
                self._mark_player_target(killer)
                killer.team.score -= 1
                self._update_scoreboard()

        elif isinstance(msg, BallDiedMessage):
            bs.timer(0.3, bs.WeakCallStrict(self._spawn_ball))

        elif isinstance(msg, PuckDiedMessage):
            bs.timer(0.3, bs.WeakCallStrict(self._spawn_puck))

        elif isinstance(msg, MagicBoxDiedMessage):
            bs.timer(1.0, bs.WeakCallStrict(self._spawn_box))

        elif isinstance(msg, WeaponPowerupDiedMessage):
            if self._enable_weapons and are_custom_weapons_enabled():
                bs.timer(
                    8.0,
                    bs.WeakCallStrict(
                        self._spawn_weapon_powerup, msg.weapon_type
                    ),
                )

        elif isinstance(msg, SpazBotDiedMessage):
            self._on_spaz_bot_died(msg)

        else:
            return super().handlemessage(msg)
        return None

    def _update_bots(self) -> None:
        if self._zombie_queue > 0:
            self._zombie_queue -= 1
            self._spawn_zombie()

    def _spawn_zombie(self) -> None:
        if self._bots is None:
            return
        pos = list(self._get_random_point_in_play())
        ffa_pos = self.map.get_ffa_start_position(self.players)
        pos[1] = ffa_pos[1]
        bot_cls = ZombieBot if random.randint(0, 1) else DogBot
        bs.timer(
            0.1,
            bs.WeakCallStrict(
                self._bots.spawn_bot,
                bot_cls,
                pos=tuple(pos),
                spawn_time=1.0,
            ),
        )

    def _on_spaz_bot_died(self, msg: SpazBotDiedMessage) -> None:
        if self._bots is None:
            return
        if len(self._bots.get_living_bots()) < MAX_LIVING_BOTS:
            self._zombie_queue += 1

        killer = msg.killerplayer
        if killer is not None and isinstance(killer, Player) and killer in self.players:
            self._mark_player_target(killer)
            killer.team.score += 1
            if len(self._bots.get_living_bots()) < MAX_LIVING_BOTS:
                self._zombie_queue += 1
            self._update_scoreboard()

    def _update_scoreboard(self) -> None:
        for team in self.teams:
            self._scoreboard.set_team_value(team, team.score, 9999)

    def _spawn_ball(self) -> None:
        self._ball = Ball(position=(4.0, 3.0, 0.0))

    def _spawn_puck(self) -> None:
        self._puck = Puck(position=(3.0, 1.0, 3.0))

    def _spawn_box(self) -> None:
        self._swip_sound.play()
        self._flash_box_spawn()
        self._box = MagicBox(position=(-3.0, 4.0, 0.0))

    def _spawn_weapon_powerup(self, weapon_type: str) -> None:
        pos = self._weapon_positions.get(weapon_type)
        if pos is None:
            return
        existing = self._weapon_boxes.get(weapon_type)
        if existing is not None and existing.exists():
            return
        self._weapon_boxes[weapon_type] = WeaponPowerupBox(
            position=pos,
            weapon_type=weapon_type,
            expire=False,
        )

    def _flash_box_spawn(self) -> None:
        light = bs.newnode(
            'light',
            attrs={
                'position': (-3.0, 1.0, 0.0),
                'color': (1.0, 1.0, 1.0),
                'radius': 0.3,
                'height_attenuated': False,
            },
        )
        bs.animate(light, 'intensity', {0.0: 0.0, 0.25: 0.5, 0.5: 0.0}, loop=True)
        bs.timer(1.0, light.delete)

    def _spawn_anti_grav_zone(self) -> None:
        if self._anti_grav_area is not None and self._anti_grav_area.exists():
            self._anti_grav_area.handlemessage(bs.DieMessage(immediate=True))
        self._anti_grav_area = AntiGravArea(
            position=(random.randint(-11, 11), 1.0, random.randint(-4, 4)),
            radius=2.8,
            duration=25.0,
        )

    def _spawn_ufo(self) -> None:
        shared = SharedObjects.get()
        bomb_factory = BombFactory.get()

        ufo_mat = bs.Material()
        ufo_mat.add_actions(actions=('modify_part_collision', 'friction', 22))
        ufo_mat.add_actions(
            conditions=('they_have_material', shared.pickup_material),
            actions=('modify_part_collision', 'collide', True),
        )
        ufo_mat.add_actions(
            conditions=(
                ('we_are_younger_than', 100),
                'or',
                ('they_have_material', shared.object_material),
            ),
            actions=('modify_node_collision', 'collide', True),
        )
        ufo_mat.add_actions(
            conditions=('they_have_material', shared.footing_material),
            actions=('modify_part_collision', 'friction', 9999),
        )

        self._ufo_node = bs.newnode(
            'prop',
            delegate=self,
            attrs={
                'mesh': bomb_factory.land_mine_mesh,
                'color_texture': bs.gettexture('puckColor'),
                'body': 'box',
                'reflection': 'soft',
                'reflection_scale': [0.2],
                'body_scale': 0.001,
                'shadow_size': 0.3,
                'gravity_scale': 0.05,
                'density': 9.0,
                'is_area_of_interest': True,
                'position': (1.0, 1.0, -3.0),
                'materials': [shared.object_material, ufo_mat],
            },
        )
        bs.animate_array(
            self._ufo_node,
            'position',
            3,
            {
                0.0: (11.0, 7.0, 0.0),
                2.0: (11.0, 1.0, 0.0),
                4.0: (11.0, 1.0, 0.0),
                6.0: (11.0, 7.0, 0.0),
                14.0: (-11.0, 7.0, 0.0),
                16.0: (-11.0, 1.0, 0.0),
                18.0: (-11.0, 1.0, 0.0),
                20.0: (-11.0, 7.0, 0.0),
                28.0: (11.0, 7.0, 0.0),
            },
            loop=True,
        )

    def _get_random_point_in_play(self) -> tuple[float, float, float]:
        map_name = self.map.getname()
        if map_name == 'Football Stadium':
            return (
                random.uniform(-12.5, 12.5),
                8.0,
                random.uniform(-5.0, 5.5),
            )
        return (
            random.uniform(-5.0, 5.0),
            8.0,
            random.uniform(-6.0, 0.0),
        )
