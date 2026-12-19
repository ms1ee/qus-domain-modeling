"""Grid-based path planning that prioritises streets.

Routes are built from axis-aligned legs that run along street lines between
intersections. A restaurant or customer cell centre is reached through one of
its four corner intersections, with a short final approach into the centre.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from grid import GridMap, Location

logger = logging.getLogger(__name__)


@dataclass
class Route:
    """A planned route.

    Attributes:
        waypoints: Ordered points the rider visits, excluding the start point.
        total_distance: Sum of Manhattan lengths of all segments.
        estimated_time: Ticks needed at the planned speed (rounded up).
        stop_indices: Indices into ``waypoints`` of each requested stop.
    """

    waypoints: List[Location]
    total_distance: int
    estimated_time: int
    stop_indices: List[int] = field(default_factory=list)


class PathPlanner:
    """Plans multi-stop routes along the street grid."""

    def __init__(self, grid_map: Optional[GridMap] = None, allow_diagonal: bool = False) -> None:
        """Create a planner.

        Args:
            grid_map: Map to plan on (a default 800x800 map if omitted).
            allow_diagonal: Reserved flag. Routes always follow streets, so
                diagonal movement is never used.
        """
        self.grid_map = grid_map or GridMap()
        self.allow_diagonal = allow_diagonal

    @staticmethod
    def aligned_vertically(a: Location, b: Location) -> bool:
        """Return True when ``b`` is directly above or below ``a``.

        Used for the special case of moving straight along one axis.
        """
        return a.x == b.x and a.y != b.y

    def plan_route(self, start: Location, stops: List[Location], speed: int = 1) -> Route:
        """Plan a route that visits ``stops`` in order, starting at ``start``.

        Each stop's access corner is chosen to minimise the total length of
        the continuous path from the previous point.

        Args:
            start: Current location of the rider.
            stops: Ordered list of cell-centre stops (restaurant, customer).
            speed: Rider speed in units per tick, used for the time estimate.

        Returns:
            A :class:`Route`.

        Raises:
            ValueError: If ``speed`` is not positive.
        """
        if speed <= 0:
            raise ValueError("speed must be positive")

        path: List[Location] = [start]
        stop_positions: List[int] = []
        current = start
        for stop in stops:
            for point in self._best_leg(current, stop):
                self._append(path, point)
            self._append(path, stop, is_stop=True)
            stop_positions.append(len(path) - 1)
            current = stop

        total = sum(path[i].manhattan(path[i + 1]) for i in range(len(path) - 1))
        estimated = -(-total // speed)
        waypoints = path[1:]
        stop_indices = [pos - 1 for pos in stop_positions]
        logger.debug("planned route of %d units over %d waypoints", total, len(waypoints))
        return Route(waypoints, total, estimated, stop_indices)

    @staticmethod
    def _append(path: List[Location], point: Location, is_stop: bool = False) -> None:
        """Append ``point`` unless it duplicates the previous non-stop point."""
        if path and path[-1] == point and not is_stop:
            return
        path.append(point)

    def _best_leg(self, current: Location, stop: Location) -> List[Location]:
        """Return the street points leading from ``current`` towards ``stop``.

        The returned list does not include ``stop`` itself.
        """
        best: Optional[Tuple[int, Location, Location]] = None
        for s in self.grid_map.anchor_points(current):
            for g in self.grid_map.anchor_points(stop):
                cost = current.manhattan(s) + s.manhattan(g) + g.manhattan(stop)
                if best is None or cost < best[0]:
                    best = (cost, s, g)
        assert best is not None
        _, entry, exit_corner = best

        leg: List[Location] = [entry]
        if exit_corner.x != entry.x and exit_corner.y != entry.y:
            leg.append(Location(exit_corner.x, entry.y))
        if exit_corner != entry:
            leg.append(exit_corner)
        return leg
