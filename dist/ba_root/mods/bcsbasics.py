# Released under the MIT License. See LICENSE for details.
#
# Auto-generated; do not edit by hand.
"""Asset-package wrapper for ``a-4.bcsbasics.261129`` (bascenev1)."""

# ba_meta require api 9
# ba_meta require asset-package 1514

# pylint: disable=useless-suppression
# pylint: disable=too-many-lines
# pylint: disable=too-few-public-methods, disallowed-name

from typing import TYPE_CHECKING

from bacommon.assetpackage import ApverNum

from bascenev1._assetref import AssetGroup

# a-4.bcsbasics.261129
_ASSET_PACKAGE = ApverNum(1514)

if TYPE_CHECKING:
    from bascenev1._assetref import MeshHandle, TextureHandle

    class MeshGroup:
        """Asset-group type; see source for the full list."""

        ferraicar: MeshHandle

    class TexturesGroup:
        """Asset-group type; see source for the full list."""

        bcsbg: TextureHandle
        cartexture: TextureHandle
        cferraricarlowpolytexture: TextureHandle
        welcome: TextureHandle

    #: The ``mesh`` group - 1 asset (``ferraicar``). Full list in source.
    mesh: MeshGroup

    #: The ``textures`` group - 4 assets (``bcsbg``, ``cartexture``,
    #: ``cferraricarlowpolytexture``, ``welcome``). Full list in source.
    textures: TexturesGroup

_TREE = {
    'mesh': {'ferraicar': 'm'},
    'textures': {
        'bcsbg': 't',
        'cartexture': 't',
        'cferraricarlowpolytexture': 't',
        'welcome': 't',
    },
}


if not TYPE_CHECKING:
    mesh = AssetGroup(_ASSET_PACKAGE, _TREE['mesh'], 'mesh')
    textures = AssetGroup(_ASSET_PACKAGE, _TREE['textures'], 'textures')
