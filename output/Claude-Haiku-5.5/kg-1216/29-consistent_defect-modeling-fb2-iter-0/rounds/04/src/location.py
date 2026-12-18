"""Location value object for the food delivery dispatch system.

A Location is an immutable-style pair of integer coordinates on the 800x800
unit map. It is used by riders (current position) and orders (restaurant and
customer locations) as described in the domain model.
"""

from typing import Iterator, Tuple


class Location:
    """A point on the map.

    Attributes:
        x: Horizontal coordinate in units.
        y: Vertical coordinate in units.
    """

    def __init__(self, x: int, y: int) -> None:
        """Create a location.

        Args:
            x: Horizontal coordinate.
            y: Vertical coordinate.
        """
        self.x: int = int(x)
        self.y: int = int(y)

    def as_tuple(self) -> Tuple[int, int]:
        """Return the location as an (x, y) tuple."""
        return self.x, self.y

    def __iter__(self) -> Iterator[int]:
        """Allow unpacking as ``x, y = location``."""
        yield self.x
        yield self.y

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Location):
            return self.x == other.x and self.y == other.y
        if isinstance(other, tuple) and len(other) == 2:
            return (self.x, self.y) == other
        return NotImplemented

    def __hash__(self) -> int:
        return hash((self.x, self.y))

    def __repr__(self) -> str:
        return f"Location(x={self.x}, y={self.y})"
