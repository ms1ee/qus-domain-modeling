"""Location value object used for positions on the 800x800 map.

A Location exposes ``x`` and ``y`` attributes and also behaves like an
``(x, y)`` pair (indexing, iteration, equality with tuples and lists).
"""

from typing import Iterator, Tuple, Union


class Location:
    """An integer ``(x, y)`` position on the map."""

    __slots__ = ("x", "y")

    def __init__(self, x: int, y: int) -> None:
        """Create a location at ``(x, y)``."""
        self.x = int(x)
        self.y = int(y)

    def as_tuple(self) -> Tuple[int, int]:
        """Return the location as a plain ``(x, y)`` tuple."""
        return (self.x, self.y)

    def __iter__(self) -> Iterator[int]:
        yield self.x
        yield self.y

    def __getitem__(self, index: int) -> int:
        return self.as_tuple()[index]

    def __len__(self) -> int:
        return 2

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Location):
            return self.as_tuple() == other.as_tuple()
        if isinstance(other, (tuple, list)) and len(other) == 2:
            return self.as_tuple() == (other[0], other[1])
        return NotImplemented

    def __hash__(self) -> int:
        return hash(self.as_tuple())

    def __repr__(self) -> str:
        return f"Location(x={self.x}, y={self.y})"
