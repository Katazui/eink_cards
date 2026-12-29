"""Every supported game. To add one, write a Game and list it here."""

from .base import Card, CardSet, Game
from .lorcana import Lorcana
from .magic import Magic
from .onepiece import OnePiece
from .pokemon import Pokemon
from .yugioh import YuGiOh

GAMES: dict[str, Game] = {game.name: game for game in (
    Pokemon(), OnePiece(), Magic(), YuGiOh(), Lorcana())}
DEFAULT = "pokemon"  # used for ids without a game, such as base1-4
SHOWN = ("pokemon", "onepiece")  # shown until someone chooses other games

__all__ = ["Card", "CardSet", "DEFAULT", "GAMES", "Game", "SHOWN"]
