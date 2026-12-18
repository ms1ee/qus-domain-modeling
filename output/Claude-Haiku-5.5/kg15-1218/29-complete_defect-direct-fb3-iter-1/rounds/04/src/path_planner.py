"""Grid-based path planning for the 8x8 food delivery map.

The map is 800x800 units with 100x100 unit cells. Streets are the grid lines
where an x or y coordinate is a multiple of 100. Riders move along axis-aligned
segments only.

Candidate routes are shortest (Manhattan-length) paths that consist of at
most two or three axis-aligned segments. The planner selects the candidate
that travels the greatest distance along streets, so riders prefer the street
network and only leave it for the short final approach into a cell.
"""

from __future__ import annotations

MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = 8

Point = tuple[int, int]


class PathPlanner:
    """Computes waypoint routes between two map positions."""

    @staticmethod
    def is_street(x: int, y: int) -> bool:
        """Return True if the point lies on a street (grid line).

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            True when x or y is a multiple of the cell size.
        """
        return x % CELL_SIZE == 0 or y % CELL_SIZE == 0

    @staticmethod
    def check_point(point, label: str = "point") -> Point:
        """Validate a map point and return it as an integer tuple.

        Args:
            point: Sequence of two values ``(x, y)``.
            label: Name used in error messages.

        Returns:
            The validated point.

        Raises:
            ValueError: If the point is malformed or out of the map range.
        """
        try:
            x, y = point
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{label} must be an (x, y) pair") from exc
        for value in (x, y):
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"{label} coordinates must be integers")
            if not 0 <= value <= MAP_SIZE:
                raise ValueError(f"{label} coordinate {value} is outside 0-{MAP_SIZE}")
        return (x, y)

    @staticmethod
    def street_lines_around(value: int) -> list[int]:
        """Return the street lines bordering the cell that contains ``value``.

        Args:
            value: A coordinate along one axis.

        Returns:
            Street coordinates on the low and high side of the containing cell
            (one value when ``value`` already lies on a street).
        """
        low = (value // CELL_SIZE) * CELL_SIZE
        if low == value:
            return [value]
        lines = [low]
        high = low + CELL_SIZE
        if high <= MAP_SIZE:
            lines.append(high)
        return lines

    @classmethod
    def plan(cls, start, goal) -> list[Point]:
        """Plan an axis-aligned route from ``start`` to ``goal``.

        Special cases:
            * Same position: an empty route.
            * Directly above/below/left/right of the target: a straight line.

        Otherwise every monotone candidate route is evaluated (both L-shaped
        routes plus routes that run along the street lines bordering the
        target cell) and the one with the largest street-travel length is
        chosen. Ties favour the earlier candidate.

        Args:
            start: Current ``(x, y)`` position.
            goal: Destination ``(x, y)`` position.

        Returns:
            List of waypoints to visit in order, ending at ``goal``. The start
            point is not included.

        Raises:
            ValueError: If either point is invalid.
        """
        s = cls.check_point(start, "start")
        g = cls.check_point(goal, "goal")
        if s == g:
            return []
        if s[0] == g[0] or s[1] == g[1]:
            return [g]

        candidates: list[list[Point]] = [
            [(g[0], s[1]), g],
            [(s[0], g[1]), g],
        ]
        for xs in cls.street_lines_around(g[0]):
            candidates.append([(xs, s[1]), (xs, g[1]), g])
        for ys in cls.street_lines_around(g[1]):
            candidates.append([(s[0], ys), (g[0], ys), g])

        shortest = abs(g[0] - s[0]) + abs(g[1] - s[1])
        best: list[Point] | None = None
        best_score = -1
        for path in candidates:
            if cls.path_length([s] + path) != shortest:
                continue
            score = cls._street_length(s, path)
            if score > best_score:
                best = path
                best_score = score
        return best if best is not None else [g]

    @classmethod
    def _street_length(cls, start: Point, path: list[Point]) -> int:
        """Return the total length of ``path`` segments that lie on streets.

        Args:
            start: Starting point of the path.
            path: Waypoints in order.

        Returns:
            Sum of street-aligned segment lengths.
        """
        total = 0
        current = start
        for nxt in path:
            length = abs(nxt[0] - current[0]) + abs(nxt[1] - current[1])
            if current[1] == nxt[1]:
                on_street = current[1] % CELL_SIZE == 0
            else:
                on_street = current[0] % CELL_SIZE == 0
            if on_street:
                total += length
            current = nxt
        return total

    @staticmethod
    def path_length(points: list[Point]) -> int:
        """Return the total Manhattan length of a chain of waypoints.

        Args:
            points: Ordered list of points (first element is the start).

        Returns:
            Total travel distance in map units.
        """
        total = 0
        for a, b in zip(points, points[1:]):
            total += abs(b[0] - a[0]) + abs(b[1] - a[1])
        return total
