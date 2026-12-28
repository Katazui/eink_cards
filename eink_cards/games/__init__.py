"""Every supported game. To add one, write a Game and list it here."""

from .base import Card, CardSet, Game
from .onepiece import OnePiece
from .pokemon import Pokemon

GAMES: dict[str, Game] = {game.name: game for game in (Pokemon(), OnePiece())}
DEFAULT = "pokemon"  # used for ids without a game, such as base1-4

__all__ = ["Card", "CardSet", "DEFAULT", "GAMES", "Game"]
