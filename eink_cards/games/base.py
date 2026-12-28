"""What every game provides. See CLAUDE.md for how to add one."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Card:
    game: str
    id: str
    name: str
    set_name: str
    number: str  # as printed, such as 4/102
    rarity: str | None
    image_url: str | None
    kind: str = ""  # one of the game's kinds; only needed if kind_unknown is used

    @property
    def ref(self) -> str:
        return f"{self.game}:{self.id}"

    def lines(self) -> list[str]:
        lines = [self.name, f"{self.set_name} · {self.number}"]
        return [*lines, self.rarity] if self.rarity else lines


@dataclass(frozen=True)
class CardSet:
    id: str
    name: str
    count: int


class Game:
    name: str  # used in card ids, such as pokemon:base1-4
    title: str
    kinds: tuple[str, ...]  # the types of card, such as pokemon, item and energy
    default_kinds: tuple[str, ...]
    unaltered = False  # the image service forbids stretching, cropping and sharpening

    def card(self, card_id: str) -> Card:
        raise NotImplementedError

    def search(self, text: str) -> list[tuple[str, str, str]]:
        """(id, name, set name) of the cards whose name contains the text."""
        raise NotImplementedError

    def sets(self) -> list[CardSet]:
        raise NotImplementedError

    def set_ids(self, set_id: str, kinds: tuple[str, ...]) -> list[str]:
        """Ids of the cards of these kinds in a set that have an image."""
        raise NotImplementedError

    def all_ids(self, kinds: tuple[str, ...]) -> list[str]:
        """Ids of every card of these kinds that has an image."""
        raise NotImplementedError

    def kind_unknown(self, card_id: str) -> bool:
        """True if all_ids could not tell this card's kind, so check when drawing."""
        return False
