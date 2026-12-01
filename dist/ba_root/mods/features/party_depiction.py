"""Custom Party Roster Depiction Feature.

Handles custom depictions in the client party window:
- Server host (client_id == -1) retains default vanilla depiction.
- Remote clients (client_id != -1) get custom frame & character depictions:
  - Capsule texture: {'a': 1418, 'n': 'textures/frame_inset'}
  - Character icon: {'a': 1230, 'n': 'textures/<char>_icon'}
  - Color shading: Shaded using primary player's color (players[0]).
  - Text: '/' separated player names if multiple players, trimmed to avoid UI break.
  - Country flag: Added as prefix (e.g. "🇮🇳 Alice/Bob").
- Settings in setting.toml & schema (custom_party_depiction, enable_roster_country_flag).
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Tuple

import bascenev1 as bs
import setting

# Character icon names in package 1230
KNOWN_PACKAGE_1230_ICONS = {
    'agent': 'textures/agent_icon',
    'agent_icon': 'textures/agent_icon',
    'assassin': 'textures/assassin_icon',
    'assassin_icon': 'textures/assassin_icon',
    'bear': 'textures/bear_icon',
    'bear_icon': 'textures/bear_icon',
    'bones': 'textures/bones_icon',
    'bones_icon': 'textures/bones_icon',
    'bunny': 'textures/bunny_icon',
    'bunny_icon': 'textures/bunny_icon',
    'cyborg': 'textures/cyborg_icon',
    'cyborg_icon': 'textures/cyborg_icon',
    'frosty': 'textures/frosty_icon',
    'frosty_icon': 'textures/frosty_icon',
    'gladiator': 'textures/gladiator_icon',
    'gladiator_icon': 'textures/gladiator_icon',
    'jack': 'textures/jack_icon',
    'jack_icon': 'textures/jack_icon',
    'kronk': 'textures/kronk_icon',
    'kronk_icon': 'textures/kronk_icon',
    'mel': 'textures/mel_icon',
    'mel_icon': 'textures/mel_icon',
    'neo_spaz': 'textures/neo_spaz_icon',
    'neo_spaz_icon': 'textures/neo_spaz_icon',
    'spaz': 'textures/neo_spaz_icon',
    'spaz_icon': 'textures/neo_spaz_icon',
    'ninja': 'textures/ninja_icon',
    'ninja_icon': 'textures/ninja_icon',
    'old_lady': 'textures/old_lady_icon',
    'old_lady_icon': 'textures/old_lady_icon',
    'penguin': 'textures/penguin_icon',
    'penguin_icon': 'textures/penguin_icon',
    'pixie': 'textures/pixie_icon',
    'pixie_icon': 'textures/pixie_icon',
    'robot': 'textures/robot_icon',
    'robot_icon': 'textures/robot_icon',
    'santa': 'textures/santa_icon',
    'santa_icon': 'textures/santa_icon',
    'warrior': 'textures/warrior_icon',
    'warrior_icon': 'textures/warrior_icon',
    'wizard': 'textures/wizard_icon',
    'wizard_icon': 'textures/wizard_icon',
    'zoe': 'textures/zoe_icon',
    'zoe_icon': 'textures/zoe_icon',
}

DEFAULT_CHARACTER_ICON = 'textures/agent_icon'
FRAME_INSET_TEXTURE = {'a': 1418, 'n': 'textures/frame_inset'}
MAX_DISPLAY_NAME_LENGTH = 16


def strip_icon_glyphs(text: str) -> str:
    """Strip private-use unicode icon glyphs (e.g. \\ue000-\\uf8ff) from text."""
    if not text:
        return ""
    return "".join(ch for ch in text if not (0xE000 <= ord(ch) <= 0xF8FF)).strip()


def get_players_for_client(client_id: int) -> List[Any]:
    """Retrieve all active in-game player objects belonging to a given client_id."""
    players: List[Any] = []
    try:
        activity = bs.get_foreground_host_activity()
        if activity is not None and hasattr(activity, 'players'):
            for p in activity.players:
                sp = getattr(p, 'sessionplayer', None)
                if sp is not None and hasattr(sp, 'inputdevice') and sp.inputdevice:
                    if sp.inputdevice.client_id == client_id:
                        players.append(p)
    except Exception:
        pass
    return players


def get_player_name(player: Any) -> str:
    """Extract clean player name without icon characters."""
    name: Optional[str] = None
    if hasattr(player, 'getname'):
        try:
            name = player.getname(full=False, icon=False)
        except Exception:
            try:
                name = player.getname(full=False)
            except Exception:
                pass
    if not name:
        sp = getattr(player, 'sessionplayer', None)
        if sp and hasattr(sp, 'getname'):
            try:
                name = sp.getname(full=False, icon=False)
            except Exception:
                try:
                    name = sp.getname(full=False)
                except Exception:
                    pass
    if not name:
        name = getattr(player, 'name', None)
    return str(name).strip() if name else "Player"


def get_player_color(player: Optional[Any]) -> Tuple[float, float, float]:
    """Extract player color RGB tuple (floats 0.0 to 1.0) safely without triggering C++ warnings."""
    if player is not None:
        # 1. First try get_icon_info() on player or sessionplayer (cleanest source for icon tint)
        for obj in (player, getattr(player, 'sessionplayer', None)):
            if obj is not None and hasattr(obj, 'get_icon_info'):
                try:
                    info = obj.get_icon_info()
                    if isinstance(info, dict):
                        tint = info.get('tint_color') or info.get('tint2_color')
                        if tint and len(tint) >= 3:
                            return (float(tint[0]), float(tint[1]), float(tint[2]))
                except Exception:
                    pass

        # 2. Check .color only if has_py_data is true (or not a SessionPlayer)
        for obj in (player, getattr(player, 'sessionplayer', None)):
            if obj is not None:
                if hasattr(obj, 'has_py_data') and not getattr(obj, 'has_py_data', False):
                    continue
                try:
                    color = getattr(obj, 'color', None)
                    if color and len(color) >= 3:
                        return (float(color[0]), float(color[1]), float(color[2]))
                except Exception:
                    pass

    # Fallback to vibrant cyan
    return (0.3, 0.8, 1.0)


def get_player_icon_texture(player: Optional[Any]) -> str:
    """Resolve player character icon texture path in package 1230."""
    if player is not None:
        # 1. Try get_icon_info() on player and sessionplayer (lightweight native dict)
        for obj in (player, getattr(player, 'sessionplayer', None)):
            if obj is not None and hasattr(obj, 'get_icon_info'):
                try:
                    info = obj.get_icon_info()
                    if isinstance(info, dict) and 'texture' in info:
                        tex_str = str(info['texture'])
                        if ':' in tex_str:
                            tex_str = tex_str.split(':')[-1]
                        clean = tex_str.replace('textures/', '').replace('.ktx', '').replace('.dds', '')
                        if clean in KNOWN_PACKAGE_1230_ICONS:
                            return KNOWN_PACKAGE_1230_ICONS[clean]
                except Exception:
                    pass

        # 2. Try character attribute only if has_py_data is True
        for obj in (player, getattr(player, 'sessionplayer', None)):
            if obj is not None:
                if hasattr(obj, 'has_py_data') and not getattr(obj, 'has_py_data', False):
                    continue
                try:
                    char = getattr(obj, 'character', None)
                    if char:
                        char_key = str(char).lower().strip()
                        if char_key in KNOWN_PACKAGE_1230_ICONS:
                            return KNOWN_PACKAGE_1230_ICONS[char_key]
                except Exception:
                    pass

    return DEFAULT_CHARACTER_ICON


def filter_roster_depiction(
    client_id: int,
    account_id: str,
    display_name: str,
    depiction: Optional[Dict[str, Any]],
    flag: str,
) -> Optional[Dict[str, Any]]:
    """Hook implementation for party roster depiction customization.

    - client_id == -1: Keep default, don't override.
    - Other clients: Use player color, package 1230 character icon, package 1418 frame_inset.
    - Multiple players: '/' separated names, trimmed to safe length.
    - Flag: Placed as prefix.
    """
    # 1. Server Host (client_id == -1): Keep default, do not override
    if client_id == -1:
        return depiction

    # 2. Read settings
    try:
        settings_data = setting.get_settings_data()
    except Exception:
        settings_data = {}

    use_custom = settings_data.get('custom_party_depiction', True)
    enable_flag = settings_data.get('enable_roster_country_flag', True)

    flag_clean = flag.strip() if enable_flag and flag else ""

    # If custom depiction is disabled, keep vanilla styling (optionally with prefix flag)
    if not use_custom:
        if flag_clean and depiction and isinstance(depiction, dict) and 'b' in depiction:
            b_tier = depiction.get('b', {})
            cur_t = b_tier.get('t', display_name or 'Player')
            if not cur_t.startswith(flag_clean):
                b_tier['t'] = f"{flag_clean} {cur_t}".strip()
            return depiction
        return depiction

    # 3. Find client players (only real, joined players)
    players = get_players_for_client(client_id)

    # 4. If no real player joined yet (in lobby choosing character, spectator, etc.):
    # Use account depiction original text (without icon glyphs) to avoid duplicate icons,
    # and use our modified frame_inset texture for capsule even when player is not yet in server.
    if not players:
        # Extract clean text from client's original depiction (without icon glyphs)
        if (
            depiction
            and isinstance(depiction, dict)
            and 'b' in depiction
            and isinstance(depiction['b'], dict)
            and 't' in depiction['b']
        ):
            orig_text = str(depiction['b']['t']).strip()
        else:
            orig_text = strip_icon_glyphs(display_name) or "Player"

        # Apply country flag prefix if enabled
        if flag_clean:
            if not orig_text.startswith(flag_clean):
                final_text = f"{flag_clean} {orig_text}".strip()
            else:
                final_text = orig_text
        else:
            final_text = orig_text

        # Base depiction to modify
        base_dep = depiction if (depiction and isinstance(depiction, dict)) else {}
        b_dict = dict(base_dep.get('b', {}))
        c_dict = dict(base_dep.get('c', {}))

        # Set clean text (no icon glyph) with original or standard text color
        b_dict['t'] = final_text
        if 'c' not in b_dict or not (isinstance(b_dict['c'], list) and len(b_dict['c']) == 3):
            b_dict['c'] = [1.0, 1.0, 1.0]

        # Use our modified frame_inset texture for capsule even when player is not in server
        c_dict['ct'] = dict(FRAME_INSET_TEXTURE)
        c_dict['r'] = 0.5
        c_dict['cf'] = 1.0
        c_dict['cx'] = [2.0, 1.0]

        # Ensure valid capsule color
        if 'cc' not in c_dict or not (isinstance(c_dict['cc'], list) and len(c_dict['cc']) == 4):
            c_dict['cc'] = [0.3, 0.8, 1.0, 1.0]

        # If client original depiction had an icon badge (e.g. it: 7), keep it;
        # if not, do not add one (no icon is fine pre-join, avoiding standins).
        if 'it' in c_dict:
            if 'ic' not in c_dict or not (isinstance(c_dict['ic'], list) and len(c_dict['ic']) == 4):
                c_dict['ic'] = [1.0, 1.0, 1.0, 1.0]
            if 'is' not in c_dict:
                c_dict['is'] = 0.8
            if 'ie' not in c_dict:
                c_dict['ie'] = 1.1

        # Prevent UI state overrides
        c_dict['ot'] = []

        # Ensure package 1418 is included in package list
        pk_list = c_dict.get('pk', [])
        if not isinstance(pk_list, list):
            pk_list = []
        c_dict['pk'] = list(dict.fromkeys(pk_list + [1418]))

        return {
            'b': b_dict,
            'c': c_dict,
        }

    # 5. Real players exist: determine display name ('/' separated if multiple, trimmed)
    names = [get_player_name(p) for p in players]
    base_name = "/".join(names)

    # Trim to safe length to prevent UI breaking
    if len(base_name) > MAX_DISPLAY_NAME_LENGTH:
        base_name = base_name[:MAX_DISPLAY_NAME_LENGTH - 1] + "…"

    # Place flag as prefix
    if flag_clean:
        if not base_name.startswith(flag_clean):
            final_text = f"{flag_clean} {base_name}".strip()
        else:
            final_text = base_name
    else:
        final_text = base_name

    # 6. Extract color and character icon from players[0]
    primary_player = players[0]
    p_color = get_player_color(primary_player)
    icon_tex_name = get_player_icon_texture(primary_player)

    # Shading calculations:
    # Text: Brightened shade of player color for clear readability
    text_c = [
        min(2.0, max(0.0, p_color[0] * 1.3)),
        min(2.0, max(0.0, p_color[1] * 1.3)),
        min(2.0, max(0.0, p_color[2] * 1.3)),
    ]
    # Capsule border: Player's primary color
    capsule_cc = [
        min(2.0, max(0.0, p_color[0])),
        min(2.0, max(0.0, p_color[1])),
        min(2.0, max(0.0, p_color[2])),
        1.0,
    ]

    # 7. Construct customized depiction
    # Frame texture: {'a': 1418, 'n': 'textures/frame_inset'}
    # Character icon texture: {'a': 1230, 'n': icon_tex_name}
    custom_dep: Dict[str, Any] = {
        'b': {
            't': final_text,
            'c': text_c,
        },
        'c': {
            'r': 0.5,
            'cc': capsule_cc,
            'ce': 0.8,
            'cf': 1.0,
            'cx': [2.0, 1.0],
            'ct': dict(FRAME_INSET_TEXTURE),
            'it': {'a': 1230, 'n': icon_tex_name},
            'ic': [1.0, 1.0, 1.0, 1.0],  # Full natural icon colors
            'is': 0.85,
            'ie': 1.1,
            'tg': 1.2,
            'ts': 0.0,
            'ot': [],  # Do not allow UI states to override custom colors
            'pk': [1230, 1418],
        },
    }

    return custom_dep
