# Released under the MIT License. See LICENSE for details.
"""DocUI components and custom server interfaces."""

from . import private_hud
from .customize_server_docui import (
    setup_customize_server_host_ui,
    CustomizeServerRoute,
    CustomizeServerMainRoute,
    CustomizeServerToggleRoute,
    CustomizeServerPresetRoute,
    CustomizeServerDayNightRoute,
    CustomizeServerZoomRoute,
    CustomizeServerHostUIHandler,
)
from .server_host_docui import (
    get_server_title,
    build_server_host_page,
    handle_server_action,
)
from .superpowers_docui import (
    setup_superpowers_host_ui,
    SuperpowersRoute,
    SuperpowersMainRoute,
    SuperpowersHostUIHandler,
)

__all__ = [
    'private_hud',
    'setup_customize_server_host_ui',
    'CustomizeServerRoute',
    'CustomizeServerMainRoute',
    'CustomizeServerToggleRoute',
    'CustomizeServerPresetRoute',
    'CustomizeServerDayNightRoute',
    'CustomizeServerZoomRoute',
    'CustomizeServerHostUIHandler',
    'get_server_title',
    'build_server_host_page',
    'handle_server_action',
    'setup_superpowers_host_ui',
    'SuperpowersRoute',
    'SuperpowersMainRoute',
    'SuperpowersHostUIHandler',
]
