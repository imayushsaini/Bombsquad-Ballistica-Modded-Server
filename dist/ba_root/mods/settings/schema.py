# Released under the MIT License. See LICENSE for details.
"""Pure snake_case schema definition and metadata for server settings."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Union


@dataclass
class FieldMeta:
    """Metadata for a setting field describing constraints, choices, and documentation."""

    name: str
    default: Any
    type_name: str
    description: str = ""
    choices: Optional[List[Any]] = None
    min_value: Optional[Union[int, float]] = None
    max_value: Optional[Union[int, float]] = None
    category: str = "General"

    def validate(self, value: Any) -> Any:
        """Validate a value against this field's constraints. Returns coerced/clean value."""
        if self.choices is not None and value not in self.choices:
            raise ValueError(
                f"Invalid value '{value}' for setting '{self.name}'. "
                f"Allowed choices are: {self.choices}"
            )

        if isinstance(value, (int, float)):
            if self.min_value is not None and value < self.min_value:
                raise ValueError(
                    f"Value {value} for '{self.name}' is below minimum ({self.min_value})"
                )
            if self.max_value is not None and value > self.max_value:
                raise ValueError(
                    f"Value {value} for '{self.name}' exceeds maximum ({self.max_value})"
                )

        return value

    def to_schema_dict(self) -> Dict[str, Any]:
        """Convert metadata to JSON-schema compatible dictionary for web clients."""
        d: Dict[str, Any] = {
            "type": self.type_name,
            "title": self.name.replace("_", " ").title(),
            "description": self.description,
            "default": self.default,
            "category": self.category,
        }
        if self.choices:
            d["enum"] = self.choices
            d["choices"] = self.choices
        if self.min_value is not None:
            d["minimum"] = self.min_value
        if self.max_value is not None:
            d["maximum"] = self.max_value
        return d


# All top-level settings defined purely in snake_case
TOP_LEVEL_SCHEMA: Dict[str, FieldMeta] = {
    "host_name": FieldMeta(
        name="host_name",
        default="\ue047 BCSv2 \ue047",
        type_name="string",
        description="Public display name of the server shown in the lobby and server list.",
        category="General",
    ),
    "whitelist": FieldMeta(
        name="whitelist",
        default=False,
        type_name="boolean",
        description="When enabled, only accounts in whitelist can join the server.",
        category="Security",
    ),
    "use_v2_account": FieldMeta(
        name="use_v2_account",
        default=True,
        type_name="boolean",
        description="Whether to use BombSquad V2 account system.",
        category="Security",
    ),
    "use_sqlite": FieldMeta(
        name="use_sqlite",
        default=True,
        type_name="boolean",
        description="Use SQLite database engine for storing player data and statistics.",
        category="Storage",
    ),
    "anti_id_revealer": FieldMeta(
        name="anti_id_revealer",
        default=False,
        type_name="boolean",
        description="Mask account IDs in game roster to protect privacy.",
        category="Security",
    ),
    "contribute_data": FieldMeta(
        name="contribute_data",
        default=True,
        type_name="boolean",
        description="Allow sending anonymized gameplay stats to community server list.",
        category="General",
    ),
    "max_account_per_ip": FieldMeta(
        name="max_account_per_ip",
        default=3,
        type_name="integer",
        min_value=1,
        max_value=20,
        description="Maximum simultaneous player connections allowed from a single IP address.",
        category="Limits",
    ),
    "max_players_per_device": FieldMeta(
        name="max_players_per_device",
        default=2,
        type_name="integer",
        min_value=1,
        max_value=10,
        description="Maximum simultaneous connections allowed from a single hardware device UUID.",
        category="Limits",
    ),
    "min_age_to_join_in_hours": FieldMeta(
        name="min_age_to_join_in_hours",
        default=24,
        type_name="integer",
        min_value=0,
        description="Minimum account age in hours required to join the server (prevents ban evasion).",
        category="Moderation",
    ),
    "min_age_to_chat_in_hours": FieldMeta(
        name="min_age_to_chat_in_hours",
        default=78,
        type_name="integer",
        min_value=0,
        description="Minimum account age in hours required to send public chat messages.",
        category="Moderation",
    ),
    "max_warn_count": FieldMeta(
        name="max_warn_count",
        default=2,
        type_name="integer",
        min_value=1,
        max_value=10,
        description="Maximum warnings a player can receive before being kicked/banned.",
        category="Moderation",
    ),
    "warn_cooldown_minutes": FieldMeta(
        name="warn_cooldown_minutes",
        default=30,
        type_name="integer",
        min_value=1,
        description="Minutes before a warning expires.",
        category="Moderation",
    ),
    "warn_msg": FieldMeta(
        name="warn_msg",
        default="WARNING !!!",
        type_name="string",
        description="Prefix text shown when warning a player.",
        category="Moderation",
    ),
    "after_warn_kick_msg": FieldMeta(
        name="after_warn_kick_msg",
        default="Enough warnings, Goodbye have a nice day :)",
        type_name="string",
        description="Disconnect message sent when a player exceeds max warnings.",
        category="Moderation",
    ),
    "first_time_join_msg": FieldMeta(
        name="first_time_join_msg",
        default="Welcome to the server,we r saving all your account details and chats",
        type_name="string",
        description="Message shown to a player joining the server for the very first time.",
        category="Messages",
    ),
    "regular_welcome_msg": FieldMeta(
        name="regular_welcome_msg",
        default="Welcome Back",
        type_name="string",
        description="Welcome message prefix shown when an existing player rejoins.",
        category="Messages",
    ),
    "allow_in_game_chat": FieldMeta(
        name="allow_in_game_chat",
        default=True,
        type_name="boolean",
        description="Allow players to send messages in in-game chat.",
        category="Chat",
    ),
    "allow_team_chat": FieldMeta(
        name="allow_team_chat",
        default=True,
        type_name="boolean",
        description="Allow team-only chat channels.",
        category="Chat",
    ),
    "allow_votes": FieldMeta(
        name="allow_votes",
        default=True,
        type_name="boolean",
        description="Allow chat-based voting (e.g. 'end' to vote skip).",
        category="Chat",
    ),
    "kick_vote_msg_type": FieldMeta(
        name="kick_vote_msg_type",
        default="chat",
        type_name="string",
        choices=["chat", "screen", "both"],
        description="How kick vote prompts are displayed to players.",
        category="Moderation",
    ),
    "show_kick_vote_starter_name": FieldMeta(
        name="show_kick_vote_starter_name",
        default=True,
        type_name="boolean",
        description="Show who initiated a kick vote.",
        category="Moderation",
    ),
    "victory_score_screen": FieldMeta(
        name="victory_score_screen",
        default="stumbled",
        type_name="string",
        choices=["stumbled", "classic", "none"],
        description="Score screen animation style shown after a match victory.",
        category="ScoreScreen",
    ),
    "round_score_screen": FieldMeta(
        name="round_score_screen",
        default="replay",
        type_name="string",
        choices=["replay", "classic", "none"],
        description="Score screen animation style shown after intermediate rounds.",
        category="ScoreScreen",
    ),
    "stumbled_score_screen": FieldMeta(
        name="stumbled_score_screen",
        default=True,
        type_name="boolean",
        description="Enable Stumbled Guys score screen animation.",
        category="ScoreScreen",
    ),
    "new_result_board": FieldMeta(
        name="new_result_board",
        default=True,
        type_name="boolean",
        description="Use modern stylized result board display.",
        category="ScoreScreen",
    ),
    "auto_team_balance": FieldMeta(
        name="auto_team_balance",
        default=True,
        type_name="boolean",
        description="Automatically balance team counts when players join.",
        category="Gameplay",
    ),
    "same_character_for_team": FieldMeta(
        name="same_character_for_team",
        default=False,
        type_name="boolean",
        description="Enforce that all teammates wear the same character appearance.",
        category="Gameplay",
    ),
    "colorfull_map": FieldMeta(
        name="colorfull_map",
        default=True,
        type_name="boolean",
        description="Enable colorful ambient lighting and map tints.",
        category="Visuals",
    ),
    "enable_hit_texts": FieldMeta(
        name="enable_hit_texts",
        default=True,
        type_name="boolean",
        description="Show popup damage / hit text when punching or bombing players.",
        category="Visuals",
    ),
    "enable_tag_animation": FieldMeta(
        name="enable_tag_animation",
        default=True,
        type_name="boolean",
        description="Enable animated color transitions for player tags.",
        category="Visuals",
    ),
    "enable_tags": FieldMeta(
        name="enable_tags",
        default=True,
        type_name="boolean",
        description="Show player rank/custom tags above character heads.",
        category="Visuals",
    ),
    "enable_rank": FieldMeta(
        name="enable_rank",
        default=True,
        type_name="boolean",
        description="Display top-player rank number above character heads.",
        category="Visuals",
    ),
    "enable_hp_tag": FieldMeta(
        name="enable_hp_tag",
        default=True,
        type_name="boolean",
        description="Display remaining player health percentage above character heads.",
        category="Visuals",
    ),
    "custom_party_depiction": FieldMeta(
        name="custom_party_depiction",
        default=True,
        type_name="boolean",
        description="Enable custom party roster depictions with player colors, character icons, and frames.",
        category="Visuals",
    ),
    "enable_roster_country_flag": FieldMeta(
        name="enable_roster_country_flag",
        default=True,
        type_name="boolean",
        description="Show player country flag in party window roster.",
        category="Visuals",
    ),
    "enable_stats": FieldMeta(
        name="enable_stats",
        default=True,
        type_name="boolean",
        description="Track and record player statistics (kills, deaths, scores).",
        category="Stats",
    ),
    "stats_reset_after_days": FieldMeta(
        name="stats_reset_after_days",
        default=31,
        type_name="integer",
        min_value=1,
        description="Days before seasonal stats leaderboard automatically resets.",
        category="Stats",
    ),
    "enable_effects": FieldMeta(
        name="enable_effects",
        default=True,
        type_name="boolean",
        description="Enable cosmetic particle and aura effects.",
        category="Effects",
    ),
    "enable_top5_effects": FieldMeta(
        name="enable_top5_effects",
        default=True,
        type_name="boolean",
        description="Automatically grant exclusive cosmetic aura to top 5 players.",
        category="Effects",
    ),
    "max_equipped_effects": FieldMeta(
        name="max_equipped_effects",
        default=3,
        type_name="integer",
        min_value=1,
        max_value=10,
        description="Maximum simultaneous cosmetic effects a player can equip.",
        category="Effects",
    ),
    "rank_effect_duration_days": FieldMeta(
        name="rank_effect_duration_days",
        default=3,
        type_name="integer",
        min_value=1,
        description="Duration in days rank-based effects remain active.",
        category="Effects",
    ),
    "shop_effect_duration_days": FieldMeta(
        name="shop_effect_duration_days",
        default=6,
        type_name="integer",
        min_value=1,
        description="Duration in days shop-purchased effects remain active.",
        category="Effects",
    ),
    "enable_superpowers_for_all": FieldMeta(
        name="enable_superpowers_for_all",
        default=False,
        type_name="boolean",
        description="Automatically allow all players to trigger superpowers without explicit grants.",
        category="Effects",
    ),
    "enable_custom_weapons": FieldMeta(
        name="enable_custom_weapons",
        default=True,
        type_name="boolean",
        description="Enable custom weapon pickups and chat commands (railgun, rocket launcher, katana).",
        category="Effects",
    ),
}

# Descriptions for all nested sections
TABLE_DESCRIPTIONS: Dict[str, str] = {
    "server_info": "Server information displayed in host DocUI, help pages, and links.",
    "afk_remover": "Automated AFK kicker settings for lobby and active games.",
    "auto_night_mode": "Scheduled day/night cycle lighting and firefly effects.",
    "instant_replay": "Slow-motion instant replay camera displayed after round ends.",
    "leaderboard": "Leaderboard overlay settings displayed during matches.",
    "ballistica_web": "Web dashboard connection and server password credentials.",
    "discord_bot": "Discord bot integration for live chat, stats, and server logging.",
    "discord_webhook": "Discord webhook notification URL for server events and errors.",
    "mfa": "Multi-Factor Authentication settings enforcing IP verification for admins.",
    "character_chooser": "Custom character selection plugin from game lobby.",
    "custom_characters": "Enable loading custom server characters and appearances.",
    "colorful_explosions": "Enable multi-colored bomb explosions.",
    "mikirog_quick_turn": "Mikirog responsive quick turn movement physics.",
    "chat_commands": "In-game chat command permissions.",
    "coop_mode": "Coop mode exit thresholds when player count decreases.",
    "score_screen_announcement": "Periodic announcements shown on the score screen.",
    "player_mod": "Default player spawn equipment (boxing gloves, shields, bomb count).",
    "playlists": "Default playlist IDs for each game mode.",
    "text_on_map": "Watermarks and center highlight broadcast messages displayed on map.",
    "el_patron_powerups": "Custom powerup distribution and settings for El Patron mod.",
}
