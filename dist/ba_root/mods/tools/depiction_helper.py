"""Depiction helper utilities for customizing party roster entries on the fly.

Features:
- Modifying existing player depictions in-place without losing original textures/icons.
- Safe color formatting (3-float RGB for text, 4-float RGBA for capsule/icons).
- Disabling client UI color overrides (ot: []) so custom colors are strictly rendered.
- Ready-to-use color presets (Gold, Cyan, Crimson, Royal Purple, Emerald, etc.).
- Function to refresh the party roster message across all clients.
"""

from __future__ import annotations

import copy
import logging
from typing import Any, Dict, List, Optional, Tuple, Union

# Standard Ballistica V2 Asset Package references:
# Package 1243 contains the glowing circle capsule (index 10) and account v2 icon (index 7).
V2_DEFAULT_PK = [1243]
V2_DEFAULT_DG = "eb3b"
V2_DEFAULT_CAPSULE_TEXTURE = 10  # textures/glow_circle
V2_DEFAULT_ICON_TEXTURE = 7      # textures/account_v2_icon

# Available textures in common package 1243:
TEXTURE_ACCOUNT_V2_ICON = 7      # or {"a": 1243, "n": "textures/account_v2_icon"}
TEXTURE_GLOW_CIRCLE = 10         # or {"a": 1243, "n": "textures/glow_circle"}
TEXTURE_SOFT_RECT = 11           # or {"a": 1243, "n": "textures/soft_rect"}
TEXTURE_SOFT_RECT2 = 12          # or {"a": 1243, "n": "textures/soft_rect2"}
TEXTURE_BLACK = 8                # or {"a": 1243, "n": "textures/black"}
TEXTURE_WHITE = 13               # or {"a": 1243, "n": "textures/white"}


def make_texture_ref(name: str, package_id: int = 1243) -> Dict[str, Any]:
    """Create an explicit named package asset reference.

    Using named references avoids integer index dependencies:
    e.g. make_texture_ref('glow_circle') -> {'a': 1243, 'n': 'textures/glow_circle'}
    """
    if not name.startswith('textures/'):
        name = f"textures/{name}"
    return {'a': package_id, 'n': name}


def mark_roster_dirty() -> None:
    """Trigger the server to rebuild and broadcast the party roster to all clients."""
    try:
        import _baclassic
        if hasattr(_baclassic, 'mark_roster_dirty'):
            _baclassic.mark_roster_dirty()
    except Exception:
        logging.exception('Failed to mark roster dirty')


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, float(val)))


def _format_rgb(color: Union[Tuple[float, float, float], List[float]]) -> List[float]:
    """Ensure color is an exact 3-float list [r, g, b] clamped to [0.0, 2.0]."""
    c = list(color)[:3]
    while len(c) < 3:
        c.append(1.0)
    return [_clamp(x, 0.0, 2.0) for x in c]


def _format_rgba(color: Union[Tuple[float, ...], List[float]]) -> List[float]:
    """Ensure color is an exact 4-float list [r, g, b, a]."""
    c = list(color)[:4]
    while len(c) < 3:
        c.append(1.0)
    if len(c) < 4:
        c.append(1.0)
    return [_clamp(c[0], 0.0, 2.0), _clamp(c[1], 0.0, 2.0), _clamp(c[2], 0.0, 2.0), _clamp(c[3], 0.0, 1.0)]


def _format_texture_ref(tex: Union[int, str, Dict[str, Any]]) -> Union[int, Dict[str, Any]]:
    if isinstance(tex, int):
        return tex
    if isinstance(tex, str):
        return make_texture_ref(tex)
    return tex


def modify_depiction(
    depiction: Optional[Dict[str, Any]],
    text: Optional[str] = None,
    flag: Optional[str] = None,
    text_color: Optional[Union[Tuple[float, float, float], List[float]]] = None,
    capsule_color: Optional[Union[Tuple[float, float, float, float], List[float]]] = None,
    capsule_texture: Optional[Union[int, str, Dict[str, Any]]] = None,
    icon_color: Optional[Union[Tuple[float, float, float, float], List[float]]] = None,
    icon_texture: Optional[Union[int, str, Dict[str, Any]]] = None,
    text_glow: Optional[float] = None,
    radius: Optional[float] = None,
    capsule_edge: Optional[float] = None,
    icon_scale: Optional[float] = None,
    remove_icon: bool = False,
    clear_overrides: bool = True,
) -> Dict[str, Any]:
    """Modify an incoming player depiction in-place while preserving textures and icons.

    Args:
        depiction: The raw depiction dict received in filter_roster_depiction (or None).
        text: Optional new display text. If None and flag is given, appends flag to existing name.
        flag: Optional country flag emoji to append to the existing name.
        text_color: Optional (R, G, B) text color (3 floats, 0.0 to 2.0).
        capsule_color: Optional (R, G, B, A) capsule border/glow color (4 floats).
        capsule_texture: Texture for capsule (e.g. 10, 'glow_circle', or 'soft_rect').
        icon_color: Optional (R, G, B, A) badge icon color (4 floats).
        icon_texture: Texture for badge icon (e.g. 7, 'account_v2_icon', etc.).
        text_glow: Optional glow intensity for text (e.g. 1.1 or 1.5).
        radius: Corner radius (1.6 = pill capsule, 0.5 = rounded rect, 0.0 = sharp tag).
        capsule_edge: Glow bleed boundary ratio (default 0.8).
        icon_scale: Scale factor for badge icon (default 0.8).
        remove_icon: If True, removes the badge icon completely.
        clear_overrides: If True (default), sets ot=[] so client UI overrides do not
            overwrite your custom colors.

    Returns:
        The updated depiction dictionary.
    """
    if depiction is None or not isinstance(depiction, dict):
        d: Dict[str, Any] = {
            'b': {'t': text if text is not None else 'Player'},
            'c': {
                'r': 1.6,
                'ce': 0.8,
                'ct': V2_DEFAULT_CAPSULE_TEXTURE,
                'it': V2_DEFAULT_ICON_TEXTURE,
                'is': 0.8,
                'ie': 1.1,
                'tg': 1.1,
                'ts': 0.0,
                'pk': list(V2_DEFAULT_PK),
                'dg': V2_DEFAULT_DG,
            }
        }
    else:
        d = copy.deepcopy(depiction)

    # 1. Basic Tier ('b')
    if 'b' not in d or not isinstance(d['b'], dict):
        d['b'] = {'t': text if text is not None else 'Player'}
    b_tier = d['b']

    if text is not None:
        b_tier['t'] = text
    elif flag is not None and flag.strip():
        existing_text = b_tier.get('t', 'Player')
        flag_clean = flag.strip()
        if not existing_text.endswith(flag_clean):
            b_tier['t'] = f"{existing_text} {flag_clean}".strip()

    if text_color is not None:
        b_tier['c'] = _format_rgb(text_color)

    # 2. Capsule Tier ('c')
    if 'c' not in d or not isinstance(d['c'], dict):
        d['c'] = {
            'r': 1.6,
            'ce': 0.8,
            'ct': V2_DEFAULT_CAPSULE_TEXTURE,
            'it': V2_DEFAULT_ICON_TEXTURE,
            'is': 0.8,
            'ie': 1.1,
            'tg': 1.1,
            'ts': 0.0,
            'pk': list(V2_DEFAULT_PK),
            'dg': V2_DEFAULT_DG,
        }
    c_tier = d['c']

    # Ensure package manifest is preserved for texture loading
    if 'pk' not in c_tier:
        c_tier['pk'] = list(V2_DEFAULT_PK)
    if 'dg' not in c_tier:
        c_tier['dg'] = V2_DEFAULT_DG
    if 'ct' not in c_tier:
        c_tier['ct'] = V2_DEFAULT_CAPSULE_TEXTURE
    if 'it' not in c_tier and not remove_icon:
        c_tier['it'] = V2_DEFAULT_ICON_TEXTURE

    if radius is not None:
        c_tier['r'] = float(radius)

    if capsule_edge is not None:
        c_tier['ce'] = float(capsule_edge)

    if capsule_color is not None:
        c_tier['cc'] = _format_rgba(capsule_color)

    if capsule_texture is not None:
        c_tier['ct'] = _format_texture_ref(capsule_texture)

    if remove_icon:
        c_tier.pop('it', None)
        c_tier.pop('ic', None)
        c_tier.pop('is', None)
    else:
        if icon_texture is not None:
            c_tier['it'] = _format_texture_ref(icon_texture)
        if icon_color is not None:
            c_tier['ic'] = _format_rgba(icon_color)
        if icon_scale is not None:
            c_tier['is'] = float(icon_scale)

    if text_glow is not None:
        c_tier['tg'] = float(text_glow)

    # 3. Override Targets ('ot')
    # Default is ['t', 'c'] which allows UI states to override custom colors.
    # Clearing to [] ensures the client renders our exact custom colors.
    if clear_overrides:
        c_tier['ot'] = []

    return d


# Built-in Presets
PRESET_GOLD = {
    'text_color': (1.4, 1.2, 0.4),          # Glowing Gold
    'capsule_color': (1.0, 0.84, 0.0, 1.0),  # Bright Gold border
    'icon_color': (1.0, 0.8, 0.1, 1.0),     # Gold badge
    'text_glow': 1.2,
}

PRESET_CYAN = {
    'text_color': (0.3, 1.2, 1.4),          # Neon Cyan
    'capsule_color': (0.0, 0.8, 1.0, 1.0),  # Cyan border
    'icon_color': (0.0, 1.0, 1.0, 1.0),     # Cyan badge
    'text_glow': 1.2,
}

PRESET_CRIMSON = {
    'text_color': (1.5, 0.3, 0.3),          # Neon Red
    'capsule_color': (1.0, 0.15, 0.2, 1.0), # Crimson border
    'icon_color': (1.0, 0.2, 0.2, 1.0),     # Crimson badge
    'text_glow': 1.2,
}

PRESET_ROYAL_PURPLE = {
    'text_color': (1.3, 0.5, 1.5),          # Neon Purple
    'capsule_color': (0.7, 0.2, 0.9, 1.0),  # Purple border
    'icon_color': (0.8, 0.3, 1.0, 1.0),     # Purple badge
    'text_glow': 1.2,
}

PRESET_EMERALD = {
    'text_color': (0.3, 1.4, 0.4),          # Neon Green
    'capsule_color': (0.1, 1.0, 0.2, 1.0),  # Emerald border
    'icon_color': (0.2, 1.0, 0.3, 1.0),     # Green badge
    'text_glow': 1.2,
}
