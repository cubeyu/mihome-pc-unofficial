"""Built-in capability plugins shipped with the desktop client."""

from .account import AccountPlugin
from .core import CorePlugin
from .devices import DevicesPlugin
from .favorites import FavoritesPlugin
from .homes import HomesPlugin
from .messages import MessagesPlugin
from .scenes import ScenesPlugin
from .timers import TimersPlugin


def builtin_plugins():
    """Fresh plugin instances, registration order is also default order."""
    return (
        CorePlugin(),
        AccountPlugin(),
        DevicesPlugin(),
        FavoritesPlugin(),
        HomesPlugin(),
        ScenesPlugin(),
        TimersPlugin(),
        MessagesPlugin(),
    )


__all__ = ["builtin_plugins", "AccountPlugin", "CorePlugin", "DevicesPlugin",
           "FavoritesPlugin", "HomesPlugin", "MessagesPlugin", "ScenesPlugin",
           "TimersPlugin"]
