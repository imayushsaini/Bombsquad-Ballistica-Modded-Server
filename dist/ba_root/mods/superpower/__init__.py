# Released under the MIT License. See LICENSE for details.
"""Centralized superpower registry, trigger dispatcher, and permission manager.

Usage from chat commands or mini-games:
    import superpower

    # Grant all Naruto powers (or a specific one like 'chidori') to a player:
    superpower.grant_power(player, 'all')
    superpower.grant_power(player, 'chidori')

    # Revoke a power or all powers:
    superpower.revoke_power(player, 'chidori')
    superpower.revoke_power(player, 'all')

    # Or enable all powers for everyone in a specific mini-game activity:
    activity.allow_all_superpowers = True
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import bascenev1 as bs
from bascenev1lib.actor.playerspaz import PlayerSpaz
from bascenev1lib.actor.spaz import Spaz
from bascenev1lib.actor.spazbot import SpazBot

import setting
from superpower.naruto import amaterasu, chidori, feel_pain, tsukuyomi

if TYPE_CHECKING:
    from typing import Any, Callable


@dataclass(frozen=True)
class PowerSpec:
    """Trigger callbacks for a registered superpower."""

    power_id: str
    on_punch_press: Callable[[Spaz], bool] | None = None
    on_pickup_press: Callable[[Spaz], bool] | None = None
    on_bomb_press: Callable[[Spaz], bool] | None = None
    on_die: Callable[[Spaz], None] | None = None


_hooks_installed = False
_raw_punch_press: Callable[[Spaz], None] = Spaz.on_punch_press
_raw_punch_release: Callable[[Spaz], None] = Spaz.on_punch_release
_raw_pickup_press: Callable[[Spaz], None] = Spaz.on_pickup_press
_raw_bomb_press: Callable[[Spaz], None] = Spaz.on_bomb_press
_raw_handlemessage: Callable[[Spaz, Any], Any] = Spaz.handlemessage

# Per-account/player granted power IDs (persists across respawns).
_granted_by_player: dict[str, set[str]] = {}


def _amaterasu_bomb_press(spaz: Spaz) -> bool:
    return amaterasu.try_bomb_press(spaz, _raw_punch_press, _raw_punch_release)


POWER_REGISTRY: dict[str, PowerSpec] = {
    'feel_pain': PowerSpec(
        power_id='feel_pain',
        on_punch_press=feel_pain.try_punch_press,
        on_pickup_press=feel_pain.try_pickup_press,
    ),
    'chidori': PowerSpec(
        power_id='chidori',
        on_punch_press=chidori.try_punch_press,
        on_pickup_press=chidori.try_pickup_press,
        on_die=chidori.on_die,
    ),
    'amaterasu': PowerSpec(
        power_id='amaterasu',
        on_punch_press=amaterasu.try_punch_press,
        on_bomb_press=_amaterasu_bomb_press,
    ),
    'tsukuyomi': PowerSpec(
        power_id='tsukuyomi',
        on_pickup_press=tsukuyomi.try_pickup_press,
        on_bomb_press=tsukuyomi.try_bomb_press,
    ),
}


def _resolve_power_ids(power_id: str) -> set[str]:
    if power_id == 'all':
        return set(POWER_REGISTRY.keys())
    if power_id not in POWER_REGISTRY:
        raise ValueError(
            f"Unknown superpower '{power_id}'. "
            f"Available: {sorted(POWER_REGISTRY.keys())}"
        )
    return {power_id}


def _get_player_key(player: bs.Player) -> str:
    try:
        acc_id = player.sessionplayer.get_account_id()
        if acc_id:
            return str(acc_id)
    except Exception:
        pass
    return f'session:{id(player)}'


def _get_spaz_player(spaz: Spaz) -> bs.Player | None:
    try:
        if isinstance(spaz, PlayerSpaz):
            return spaz.getplayer(bs.Player, doraise=False)
        return spaz.source_player
    except Exception:
        return None


def grant_power(target: bs.Player | Spaz, power_id: str = 'all') -> None:
    """Grant one or all superpowers to a Player or Spaz."""
    install_hooks()
    ids = _resolve_power_ids(power_id)

    if isinstance(target, Spaz):
        allowed: set[str] = getattr(target, '_allowed_superpowers', set())
        allowed = set(allowed) | ids
        setattr(target, '_allowed_superpowers', allowed)
        player = _get_spaz_player(target)
        if player is not None:
            key = _get_player_key(player)
            _granted_by_player.setdefault(key, set()).update(ids)
        return

    if isinstance(target, bs.Player):
        key = _get_player_key(target)
        _granted_by_player.setdefault(key, set()).update(ids)
        actor = target.actor
        if isinstance(actor, Spaz):
            allowed = set(getattr(actor, '_allowed_superpowers', set())) | ids
            setattr(actor, '_allowed_superpowers', allowed)


def revoke_power(target: bs.Player | Spaz, power_id: str = 'all') -> None:
    """Revoke one or all superpowers from a Player or Spaz."""
    ids = _resolve_power_ids(power_id)

    if isinstance(target, Spaz):
        allowed = set(getattr(target, '_allowed_superpowers', set())) - ids
        setattr(target, '_allowed_superpowers', allowed)
        player = _get_spaz_player(target)
        if player is not None:
            key = _get_player_key(player)
            if key in _granted_by_player:
                _granted_by_player[key].difference_update(ids)
        return

    if isinstance(target, bs.Player):
        key = _get_player_key(target)
        if key in _granted_by_player:
            _granted_by_player[key].difference_update(ids)
        actor = target.actor
        if isinstance(actor, Spaz):
            allowed = set(getattr(actor, '_allowed_superpowers', set())) - ids
            setattr(actor, '_allowed_superpowers', allowed)


def clear_all_powers() -> None:
    """Remove all per-player superpower grants."""
    _granted_by_player.clear()


def _is_global_enabled() -> bool:
    try:
        if setting.get_settings_data().get('enable_superpowers_for_all', False):
            return True
    except Exception:
        pass
    activity = bs.getactivity(doraise=False)
    if activity is not None and getattr(activity, 'allow_all_superpowers', False):
        return True
    return False


def get_player_powers(spaz: Spaz) -> set[str]:
    """Return the set of superpower IDs currently enabled for this Spaz."""
    if _is_global_enabled():
        return set(POWER_REGISTRY.keys())

    allowed = set(getattr(spaz, '_allowed_superpowers', set()))
    player = _get_spaz_player(spaz)
    if player is not None:
        key = _get_player_key(player)
        if key in _granted_by_player:
            allowed |= _granted_by_player[key]
    return allowed


def has_power(spaz: Spaz, power_id: str) -> bool:
    """Return True if the Spaz is allowed to use the given superpower."""
    return power_id in get_player_powers(spaz)


def _is_eligible_spaz(spaz: Spaz) -> bool:
    return (
        not getattr(spaz, 'is_clone', False)
        and not isinstance(spaz, SpazBot)
        and spaz.is_alive()
    )


def install_hooks() -> None:
    """Install centralized Spaz input hooks once for all registered superpowers."""
    global _hooks_installed
    global _raw_punch_press, _raw_punch_release
    global _raw_pickup_press, _raw_bomb_press, _raw_handlemessage

    if _hooks_installed:
        return
    _hooks_installed = True

    _raw_punch_press = Spaz.on_punch_press
    _raw_punch_release = Spaz.on_punch_release
    _raw_pickup_press = Spaz.on_pickup_press
    _raw_bomb_press = Spaz.on_bomb_press
    _raw_handlemessage = Spaz.handlemessage

    def _dispatch_punch_press(self: Spaz) -> None:
        if _is_eligible_spaz(self):
            allowed = get_player_powers(self)
            for pid in allowed:
                spec = POWER_REGISTRY.get(pid)
                if spec is not None and spec.on_punch_press is not None:
                    if spec.on_punch_press(self):
                        return
        _raw_punch_press(self)

    def _dispatch_pickup_press(self: Spaz) -> None:
        if _is_eligible_spaz(self):
            allowed = get_player_powers(self)
            for pid in allowed:
                spec = POWER_REGISTRY.get(pid)
                if spec is not None and spec.on_pickup_press is not None:
                    if spec.on_pickup_press(self):
                        return
        _raw_pickup_press(self)

    def _dispatch_bomb_press(self: Spaz) -> None:
        if _is_eligible_spaz(self):
            allowed = get_player_powers(self)
            for pid in allowed:
                spec = POWER_REGISTRY.get(pid)
                if spec is not None and spec.on_bomb_press is not None:
                    if spec.on_bomb_press(self):
                        return
        _raw_bomb_press(self)

    def _dispatch_handlemessage(self: Spaz, msg: Any) -> Any:
        if isinstance(msg, bs.HitMessage):
            if msg.radius > 0.0 and msg.velocity_magnitude > 0.0:
                msg.radius = 0.0
        elif isinstance(msg, bs.DieMessage):
            for spec in POWER_REGISTRY.values():
                if spec.on_die is not None:
                    spec.on_die(self)
        return _raw_handlemessage(self, msg)

    Spaz.on_punch_press = _dispatch_punch_press  # type: ignore[method-assign]
    Spaz.on_pickup_press = _dispatch_pickup_press  # type: ignore[method-assign]
    Spaz.on_bomb_press = _dispatch_bomb_press  # type: ignore[method-assign]
    Spaz.handlemessage = _dispatch_handlemessage  # type: ignore[method-assign]
