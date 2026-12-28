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

    def card(self, card_id: str) -> Card:
        raise NotImplementedError

    def search(self, text: str) -> list[tuple[str, str, str]]:
        """(id, name, set name) of the cards whose name contains the text."""
        raise NotImplementedError

    def sets(self) -> list[CardSet]:
        raise NotImplementedError

    def set_ids(self, set_id: str) -> list[str]:
        """Ids of the cards in a set that have an image."""
        raise NotImplementedError

    def all_ids(self) -> list[str]:
        """Ids of every card that has an image."""
        raise NotImplementedError
