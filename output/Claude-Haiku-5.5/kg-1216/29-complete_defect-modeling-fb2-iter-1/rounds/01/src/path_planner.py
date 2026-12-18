"""Grid map and grid-based path planning.

The city is an 8x8 grid of 100x100 unit cells (an 800x800 coordinate system).
Odd grid rows and odd grid columns are streets; even-even cells are blocks.
Riders travel between cell centers using axis-aligned segments, and the
planner prefers corners that lie on street cells.
"""

import math
from dataclasses import dataclass, field
from typing import List, Tuple

GRID_SIZE = 8
CELL_SIZE = 100
MAP_SIZE = GRID_SIZE * CELL_SIZE

Point = Tuple[int, int]


def clamp_coordinate(value: int) -> int:
    """Clamp a coordinate into the valid map range 0-800.

    Args:
        value: Raw coordinate.

    Returns:
        Integer coordinate within [0, MAP_SIZE].
    """
    return max(0, min(MAP_SIZE, int(value)))


def grid_index(value: int) -> int:
    """Return the grid index (0-7) that contains a coordinate.

    Coordinates equal to 800 belong to the last cell.

    Args:
        value: Coordinate in units.

    Returns:
        Grid index along one axis.
    """
    return min(clamp_coordinate(value) // CELL_SIZE, GRID_SIZE - 1)


def cell_center(value: int) -> int:
    """Convert a coordinate to the center of its grid cell.

    Implements ``center = (grid // 100) * 100 + 50``.

    Args:
        value: Coordinate in units.

    Returns:
        Center coordinate of the containing cell.
    """
    return grid_index(value) * CELL_SIZE + CELL_SIZE // 2


def to_cell_center(point: Point) -> Point:
    """Convert an (x, y) point to the center of its grid cell.

    Args:
        point: Coordinate pair.

    Returns:
        Cell-center coordinate pair.
    """
    return (cell_center(point[0]), cell_center(point[1]))


def cell_indices(point: Point) -> Tuple[int, int]:
    """Return the (grid_x, grid_y) cell indices of a point.

    Args:
        point: Coordinate pair.

    Returns:
        Tuple of grid indices.
    """
    return grid_index(point[0]), grid_index(point[1])


def is_street_cell(grid_x: int, grid_y: int) -> bool:
    """Return True if the grid cell lies on a street.

    Args:
        grid_x: Column index.
        grid_y: Row index.

    Returns:
        True for cells in odd rows or odd columns.
    """
    return grid_x % 2 == 1 or grid_y % 2 == 1


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan distance between two points.

    Args:
        a: First point.
        b: Second point.

    Returns:
        Sum of absolute coordinate differences.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


@dataclass
class GridCell:
    """A single cell of the 8x8 grid map.

    Attributes:
        grid_x: Column index (0-7).
        grid_y: Row index (0-7).
        center_x: X coordinate of the cell center.
        center_y: Y coordinate of the cell center.
        is_street: Whether the cell belongs to a street.
    """

    grid_x: int
    grid_y: int
    center_x: int
    center_y: int
    is_street: bool


class GridMap:
    """The 8x8 grid representing the 800x800 coordinate system."""

    def __init__(self) -> None:
        """Create all 64 grid cells."""
        self.width = GRID_SIZE
        self.height = GRID_SIZE
        self.map_size = MAP_SIZE
        self.cells: List[List[GridCell]] = [
            [
                GridCell(
                    gx,
                    gy,
                    gx * CELL_SIZE + CELL_SIZE // 2,
                    gy * CELL_SIZE + CELL_SIZE // 2,
                    is_street_cell(gx, gy),
                )
                for gy in range(GRID_SIZE)
            ]
            for gx in range(GRID_SIZE)
        ]

    def get_cell(self, grid_x: int, grid_y: int) -> GridCell:
        """Return the cell at the given indices.

        Args:
            grid_x: Column index.
            grid_y: Row index.

        Returns:
            The matching GridCell.
        """
        return self.cells[grid_x][grid_y]

    def cell_at(self, x: int, y: int) -> GridCell:
        """Return the cell containing a coordinate.

        Args:
            x: X coordinate in units.
            y: Y coordinate in units.

        Returns:
            The matching GridCell.
        """
        gx, gy = cell_indices((x, y))
        return self.cells[gx][gy]


@dataclass
class Route:
    """A planned route.

    Attributes:
        waypoints: Ordered points to visit, excluding the start point.
        total_distance: Total Manhattan length of the route in units.
        estimated_ticks: Ticks needed at the given speed.
    """

    waypoints: List[Point] = field(default_factory=list)
    total_distance: float = 0.0
    estimated_ticks: int = 0


class PathPlanner:
    """Grid-based path planner that prefers streets and straight lines."""

    def __init__(self) -> None:
        """Create the planner and its grid map."""
        self.grid_size = GRID_SIZE
        self.cell_size = CELL_SIZE
        self.grid_map = GridMap()

    def plan(self, start: Point, goal: Point) -> List[Point]:
        """Plan an axis-aligned path from start to goal.

        Special cases:
            * Same point: no movement is needed.
            * Same x or same y (rider directly above/below or beside the
              target): a straight line is used.
            * Otherwise a single right-angle turn is used. The corner that
              travels over more street cells is preferred.

        Riders never block one another, so path conflicts cannot cause
        deadlocks; riders may share a cell.

        Args:
            start: Current position.
            goal: Destination position.

        Returns:
            List of waypoints to visit in order, excluding ``start`` and
            ending with ``goal`` (empty if already there).
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            return []
        if start[0] == goal[0] or start[1] == goal[1]:
            return [goal]
        horizontal_first = (goal[0], start[1])
        vertical_first = (start[0], goal[1])
        score_h = self._street_score(start, horizontal_first) + self._street_score(
            horizontal_first, goal
        )
        score_v = self._street_score(start, vertical_first) + self._street_score(
            vertical_first, goal
        )
        corner = horizontal_first if score_h >= score_v else vertical_first
        return [corner, goal]

    @staticmethod
    def _street_score(a: Point, b: Point) -> int:
        """Count street cells crossed by an axis-aligned segment.

        Args:
            a: Segment start.
            b: Segment end.

        Returns:
            Number of street cells on the segment, or 0 if not axis-aligned.
        """
        ax, ay = cell_indices(a)
        bx, by = cell_indices(b)
        if ax == bx:
            cells = [(ax, gy) for gy in range(min(ay, by), max(ay, by) + 1)]
        elif ay == by:
            cells = [(gx, ay) for gx in range(min(ax, bx), max(ax, bx) + 1)]
        else:
            return 0
        return sum(1 for gx, gy in cells if is_street_cell(gx, gy))

    @staticmethod
    def route_length(start: Point, waypoints: List[Point]) -> int:
        """Return the total Manhattan length of a chain of waypoints.

        Args:
            start: Starting point.
            waypoints: Points visited in order.

        Returns:
            Total distance in units.
        """
        total = 0
        previous = start
        for point in waypoints:
            total += manhattan(previous, point)
            previous = point
        return total

    def plan_route(self, start: Point, goal: Point, speed: int) -> Route:
        """Plan a route and compute its length and estimated ticks.

        Args:
            start: Starting point.
            goal: Destination point.
            speed: Rider speed in units per tick.

        Returns:
            A Route describing the planned path.
        """
        waypoints = self.plan(start, goal)
        length = self.route_length(start, waypoints)
        ticks = math.ceil(length / speed) if speed > 0 and length else 0
        return Route(waypoints=waypoints, total_distance=float(length), estimated_ticks=ticks)

    def plan_trip(self, start: Point, restaurant: Point, customer: Point) -> List[Point]:
        """Plan the continuous path start -> restaurant -> customer.

        Args:
            start: Rider position.
            restaurant: Pickup point.
            customer: Delivery point.

        Returns:
            Ordered waypoints excluding the start point.
        """
        return self.plan(start, restaurant) + self.plan(restaurant, customer)
