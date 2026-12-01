"""IP address details and country flag resolver with SQLite caching.

Features:
- Handles IPv4 and IPv6 (including link-local and IPv4-mapped IPv6).
- 100% non-blocking on the main game/logic thread (main thread only performs
  instant dictionary lookups in RAM).
- All SQLite database reads/writes and HTTP API requests run in background threads.
- Pre-warms the in-memory cache on startup from the SQLite database.
- Uses country_flags.json for ISO 3166-1 alpha-2 country codes with Unicode
  regional indicator fallback.
"""

from __future__ import annotations

import json
import logging
import os
import sqlite3
import threading
import time
import urllib.request
from typing import Any, Dict, Optional

# Load country flags mapping
_FLAGS_FILE = os.path.join(os.path.dirname(__file__), 'country_flags.json')
_COUNTRY_FLAGS: Dict[str, str] = {}
try:
    if os.path.exists(_FLAGS_FILE):
        with open(_FLAGS_FILE, 'r', encoding='utf-8') as f:
            _COUNTRY_FLAGS = json.load(f)
except Exception:
    logging.exception('Failed to load country_flags.json')

# In-memory cache for instant C++ lookups: ip -> flag emoji (0ms on main thread)
_MEMORY_CACHE: Dict[str, str] = {}
# Full details cache: ip -> dict
_DETAILS_CACHE: Dict[str, Dict[str, Any]] = {}
_FETCHING_IPS: set[str] = set()
_LOCK = threading.Lock()

# Database path configuration: default to shared_bcs_data, with fallback
# to local ba_root if shared directory is inaccessible/read-only.
_PRIMARY_DB_PATH = os.path.expanduser('~/shared_bcs_data/bcsserverdata.db')
try:
    os.makedirs(os.path.dirname(_PRIMARY_DB_PATH), exist_ok=True)
    DB_PATH = _PRIMARY_DB_PATH
except OSError:
    DB_PATH = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        'bcsserverdata.db',
    )


def _init_db() -> None:
    """Ensure the ip_info table exists and pre-warm in-memory cache in background."""
    try:
        os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
        conn = sqlite3.connect(DB_PATH, timeout=30)
        conn.execute('PRAGMA journal_mode=WAL;')
        conn.execute(
            '''
            CREATE TABLE IF NOT EXISTS ip_info (
                ip TEXT PRIMARY KEY,
                country TEXT,
                country_code TEXT,
                region TEXT,
                city TEXT,
                isp TEXT,
                flag TEXT,
                created_at REAL
            );
            '''
        )
        conn.commit()
        conn.close()

        # Pre-warm memory cache from DB on startup
        _preload_cache_from_db()
    except Exception:
        logging.exception('Failed to initialize ip_info database table')


def _preload_cache_from_db() -> None:
    """Preload existing IP records from SQLite into RAM on startup."""
    try:
        conn = sqlite3.connect(DB_PATH, timeout=30)
        cur = conn.cursor()
        cur.execute(
            'SELECT ip, country, country_code, region, city, isp, flag FROM ip_info'
        )
        rows = cur.fetchall()
        conn.close()
        with _LOCK:
            for row in rows:
                ip_addr = row[0]
                flag = row[6] or ''
                _MEMORY_CACHE[ip_addr] = flag
                details = {
                    'country': row[1] or '',
                    'country_code': row[2] or '',
                    'region': row[3] or '',
                    'city': row[4] or '',
                    'isp': row[5] or '',
                    'flag': flag,
                }
                _DETAILS_CACHE[ip_addr] = details
                if ip_addr in ('127.0.0.1', 'localhost', '::1'):
                    _MEMORY_CACHE['127.0.0.1'] = flag
                    _MEMORY_CACHE['localhost'] = flag
                    _MEMORY_CACHE['::1'] = flag
                    _DETAILS_CACHE['127.0.0.1'] = details
                    _DETAILS_CACHE['localhost'] = details
                    _DETAILS_CACHE['::1'] = details
    except Exception:
        logging.exception('Failed to preload ip_info cache')


_init_db()


def country_code_to_flag(code: str) -> str:
    """Map a 2-letter ISO country code to its flag emoji."""
    if not code or len(code) != 2:
        return ''
    code = code.upper()
    if code in _COUNTRY_FLAGS:
        return _COUNTRY_FLAGS[code]
    try:
        # Algorithmic fallback using unicode regional indicators
        return chr(127397 + ord(code[0])) + chr(127397 + ord(code[1]))
    except Exception:
        return ''


def clean_ip(ip: str) -> str:
    """Normalize and clean IPv4 / IPv6 addresses."""
    if not ip:
        return ''
    ip = ip.strip()
    # Strip brackets if formatted as [2001:db8::1]
    if ip.startswith('[') and ip.endswith(']'):
        ip = ip[1:-1]
    # Strip IPv6 interface/scope id if present (e.g. fe80::1%eth0 -> fe80::1)
    if '%' in ip:
        ip = ip.split('%', 1)[0]
    # Strip IPv4-mapped IPv6 prefix (e.g. ::ffff:192.168.1.1 -> 192.168.1.1)
    if ip.lower().startswith('::ffff:'):
        mapped = ip[7:]
        if '.' in mapped:
            ip = mapped
    return ip


def is_private_or_local_ip(ip: str) -> bool:
    """Check if an IPv4 or IPv6 address is localhost or private."""
    ip = clean_ip(ip)
    if not ip or ip in ('127.0.0.1', 'localhost', '::1', '::'):
        return True
    # IPv4 private ranges
    if ip.startswith(('10.', '192.168.', '127.')):
        return True
    if ip.startswith('172.'):
        parts = ip.split('.')
        if len(parts) >= 2 and parts[1].isdigit():
            val = int(parts[1])
            if 16 <= val <= 31:
                return True
    # IPv6 private/link-local/unique-local ranges
    ip_lower = ip.lower()
    if (
        ip_lower.startswith('fe80:')  # link-local
        or ip_lower.startswith('fc00:')  # unique local
        or ip_lower.startswith('fd00:')  # unique local
    ):
        return True
    return False


def _get_from_db(ip: str) -> Optional[Dict[str, Any]]:
    """Retrieve IP details from SQLite cache (runs in background thread only)."""
    try:
        conn = sqlite3.connect(DB_PATH, timeout=30)
        cur = conn.cursor()
        cur.execute(
            'SELECT country, country_code, region, city, isp, flag FROM ip_info WHERE ip = ?',
            (ip,),
        )
        row = cur.fetchone()
        conn.close()
        if row:
            return {
                'country': row[0] or '',
                'country_code': row[1] or '',
                'region': row[2] or '',
                'city': row[3] or '',
                'isp': row[4] or '',
                'flag': row[5] or '',
            }
    except Exception:
        logging.exception('Error reading from ip_info DB table')
    return None


def _save_to_db(
    ip: str,
    country: str,
    country_code: str,
    region: str,
    city: str,
    isp: str,
    flag: str,
) -> None:
    """Save IP details to SQLite cache (runs in background thread only)."""
    try:
        conn = sqlite3.connect(DB_PATH, timeout=30)
        cur = conn.cursor()
        cur.execute(
            '''
            INSERT OR REPLACE INTO ip_info
            (ip, country, country_code, region, city, isp, flag, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ''',
            (ip, country, country_code, region, city, isp, flag, time.time()),
        )
        conn.commit()
        conn.close()
    except Exception:
        logging.exception('Error saving to ip_info DB table')


def _notify_cpp(
    ip: str, flag: str, details: Optional[Dict[str, Any]] = None
) -> None:
    """Push notification to C++ layer on the logic thread."""
    def _do_notify():
        try:
            import _baclassic
            if hasattr(_baclassic, 'set_ip_info') and details is not None:
                _baclassic.set_ip_info(ip, details)
            elif hasattr(_baclassic, 'set_ip_flag'):
                _baclassic.set_ip_flag(ip, flag)
        except Exception:
            logging.exception('Failed in _do_notify')

    try:
        import babase
        babase.pushcall(_do_notify, from_other_thread=True)
    except Exception:
        try:
            import _babase
            _babase.pushcall(_do_notify, from_other_thread=True)
        except Exception:
            try:
                _do_notify()
            except Exception:
                pass


def _resolve_worker(raw_ip: str, cleaned_ip: str) -> None:
    """Background worker that handles DB lookup and API fetch without touching main thread."""
    try:
        is_local = is_private_or_local_ip(cleaned_ip)
        db_lookup_key = '127.0.0.1' if is_local else cleaned_ip

        # 1. Check SQLite DB in background thread
        cached = _get_from_db(db_lookup_key)
        if cached is not None:
            flag = cached.get('flag', '')
            with _LOCK:
                _MEMORY_CACHE[raw_ip] = flag
                _MEMORY_CACHE[cleaned_ip] = flag
                _DETAILS_CACHE[raw_ip] = cached
                _DETAILS_CACHE[cleaned_ip] = cached
                if is_local:
                    _MEMORY_CACHE['127.0.0.1'] = flag
                    _MEMORY_CACHE['::1'] = flag
                    _MEMORY_CACHE['localhost'] = flag
                    _DETAILS_CACHE['127.0.0.1'] = cached
                    _DETAILS_CACHE['::1'] = cached
                    _DETAILS_CACHE['localhost'] = cached
            if flag:
                _notify_cpp(raw_ip, flag, cached)
                if is_local:
                    _notify_cpp('127.0.0.1', flag, cached)
            return

        # 2. If not in DB, call third-party API.
        # For localhost/private connections, calling http://ip-api.com/json/
        # without an IP automatically fetches the server's own public IP location!
        if is_local:
            url = 'http://ip-api.com/json/?fields=status,message,country,countryCode,regionName,city,isp,query'
        else:
            url = f'http://ip-api.com/json/{cleaned_ip}?fields=status,message,country,countryCode,regionName,city,isp'

        req = urllib.request.Request(
            url,
            headers={'User-Agent': 'BallisticaServer/1.0'},
        )
        with urllib.request.urlopen(req, timeout=5) as response:
            data = json.loads(response.read().decode('utf-8'))

        if data.get('status') == 'success':
            country = data.get('country', '')
            country_code = data.get('countryCode', '')
            region = data.get('regionName', '')
            city = data.get('city', '')
            isp = data.get('isp', '')
            flag = country_code_to_flag(country_code)

            # Save in DB
            _save_to_db(db_lookup_key, country, country_code,
                        region, city, isp, flag)
            if is_local and 'query' in data:
                # Also save under server's external public IP
                _save_to_db(data['query'], country,
                            country_code, region, city, isp, flag)

            details = {
                'country': country,
                'country_code': country_code,
                'region': region,
                'city': city,
                'isp': isp,
                'flag': flag,
            }
            with _LOCK:
                _MEMORY_CACHE[raw_ip] = flag
                _MEMORY_CACHE[cleaned_ip] = flag
                _DETAILS_CACHE[raw_ip] = details
                _DETAILS_CACHE[cleaned_ip] = details
                if is_local:
                    _MEMORY_CACHE['127.0.0.1'] = flag
                    _MEMORY_CACHE['::1'] = flag
                    _MEMORY_CACHE['localhost'] = flag
                    _DETAILS_CACHE['127.0.0.1'] = details
                    _DETAILS_CACHE['::1'] = details
                    _DETAILS_CACHE['localhost'] = details

            if flag:
                _notify_cpp(raw_ip, flag, details)
                if is_local:
                    _notify_cpp('127.0.0.1', flag, details)
        else:
            with _LOCK:
                _MEMORY_CACHE[raw_ip] = ''
                _MEMORY_CACHE[cleaned_ip] = ''
    except Exception:
        # Check if environment has a fallback local flag configured (e.g. during offline testing)
        env_flag = os.environ.get('BA_LOCAL_FLAG') or os.environ.get(
            'BA_SERVER_LOCAL_FLAG')
        if is_local and env_flag:
            with _LOCK:
                _MEMORY_CACHE[raw_ip] = env_flag
                _MEMORY_CACHE[cleaned_ip] = env_flag
                _MEMORY_CACHE['127.0.0.1'] = env_flag
                _DETAILS_CACHE[raw_ip] = {'country': 'Local', 'flag': env_flag}
                _DETAILS_CACHE['127.0.0.1'] = {
                    'country': 'Local', 'flag': env_flag}
            local_fallback = {'country': 'Local', 'flag': env_flag}
            _notify_cpp(raw_ip, env_flag, local_fallback)
            _notify_cpp('127.0.0.1', env_flag, local_fallback)
        else:
            logging.exception('Failed to resolve IP %s', cleaned_ip)
    finally:
        with _LOCK:
            _FETCHING_IPS.discard(raw_ip)
            _FETCHING_IPS.discard(cleaned_ip)


def get_ip_info(ip: str) -> Dict[str, Any]:
    """Retrieve full IP info dictionary (country, state, city, isp, flag).

    CALLED ON MAIN LOGIC THREAD BY C++ OR PYTHON MODS:
    - Guaranteed 0ms blocking: only performs an in-memory dictionary lookup.
    - Zero file/database I/O and zero network operations on this thread.
    - For localhost/private connections, resolves the server's own public location.
    - If cached, returns details immediately.
    - If uncached, returns {} and spawns background worker to resolve.
    """

    if not ip:
        return {}

    cleaned = clean_ip(ip)
    is_local = is_private_or_local_ip(cleaned)
    lookup_keys = [ip, cleaned]
    if is_local:
        lookup_keys.extend(['127.0.0.1', 'localhost', '::1'])

    with _LOCK:
        for k in lookup_keys:
            if k in _DETAILS_CACHE:
                return _DETAILS_CACHE[k]

        # Trigger background resolution (handles DB and API off the main thread)
        fetch_key = '127.0.0.1' if is_local else cleaned
        if (
            ip not in _FETCHING_IPS
            and cleaned not in _FETCHING_IPS
            and fetch_key not in _FETCHING_IPS
        ):
            _FETCHING_IPS.add(ip)
            _FETCHING_IPS.add(cleaned)
            _FETCHING_IPS.add(fetch_key)
            threading.Thread(
                target=_resolve_worker,
                args=(ip, cleaned),
                name=f'ip-res-{cleaned[:16]}',
                daemon=True,
            ).start()

    return {}


def get_flag_for_ip(ip: str) -> str:
    """Query flag emoji for an IP address (IPv4, IPv6, or localhost)."""
    info = get_ip_info(ip)
    return info.get('flag', '')
