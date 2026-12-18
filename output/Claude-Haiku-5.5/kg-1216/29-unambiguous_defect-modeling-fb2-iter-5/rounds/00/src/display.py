"""ASCII map, status and log rendering.

The map canvas has 17x17 characters: one character per 50 units in each
axis. Streets (x or y multiple of 100) are drawn with ``+``. Restaurant and
customer cell centers are ``R`` and ``C``; a point that is both is ``&``.
Riders are ``@`` and planned routes are ``*``. The y axis increases upward.
"""

from __future__ import annotations

import math
from typing import Any, Iterable, List, Optional, Sequence, Tuple

from path_planner import (
    CELL_SIZE,
    MAP_SIZE,
    SAMPLE_STEP,
    Point,
    PathPlanner,
    is_on_street,
    path_length,
)
from rider import STATE_NAMES

GRID_POINTS = MAP_SIZE // SAMPLE_STEP + 1


def _interpolate(points: Sequence[Point], step: int = SAMPLE_STEP // 2) -> List[Point]:
    """Densify a polyline so that every segment is sampled.

    Args:
        points: Waypoints of the polyline.
        step: Sampling distance in map units.

    Returns:
        Points sampled along every segment.
    """
    result: List[Point] = []
    for (ax, ay), (bx, by) in zip(points, points[1:]):
        distance = abs(bx - ax) + abs(by - ay)
        count = max(1, distance // step)
        for k in range(count + 1):
            t = k / count
            result.append((round(ax + (bx - ax) * t), round(ay + (by - ay) * t)))
    if len(points) == 1:
        result.append(tuple(points[0]))
    return result


class DisplayManager:
    """Renders the map, status tables, order tables and rider logs.

    Attributes:
        rider_symbol: Character used for riders.
        restaurant_symbol: Character used for restaurants.
        customer_symbol: Character used for customers.
        both_symbol: Character used when restaurant and customer share a cell.
        street_symbol: Character used for streets.
        empty_symbol: Character used for empty space.
        route_symbol: Character used for planned routes.
    """

    def __init__(self) -> None:
        """Initialise the default symbol set."""
        self.rider_symbol = "@"
        self.restaurant_symbol = "R"
        self.customer_symbol = "C"
        self.both_symbol = "&"
        self.street_symbol = "+"
        self.empty_symbol = " "
        self.route_symbol = "*"

    @staticmethod
    def _index(x: float, y: float) -> Tuple[int, int]:
        """Map a coordinate to canvas indices ``(column, row)``."""
        i = min(max(int(round(x)) // SAMPLE_STEP, 0), GRID_POINTS - 1)
        j = min(max(int(round(y)) // SAMPLE_STEP, 0), GRID_POINTS - 1)
        return i, j

    def render_map(
        self,
        riders: Iterable[Any],
        orders: Iterable[Any],
        route: Optional[Sequence[Point]] = None,
    ) -> str:
        """Render the ASCII map.

        Args:
            riders: Objects with ``x`` and ``y`` attributes.
            orders: Orders whose restaurant and customer points are shown.
                Completed orders are omitted.
            route: Optional polyline drawn with the route symbol.

        Returns:
            Multi-line string containing the map and a legend.
        """
        n = GRID_POINTS
        grid = [[self.empty_symbol] * n for _ in range(n)]
        for j in range(n):
            for i in range(n):
                if is_on_street(i * SAMPLE_STEP, j * SAMPLE_STEP):
                    grid[j][i] = self.street_symbol

        if route:
            for px, py in _interpolate(list(route)):
                i, j = self._index(px, py)
                grid[j][i] = self.route_symbol

        labels: dict = {}
        for order in orders:
            if order.status == "completed":
                continue
            for point, symbol in (
                (order.restaurant, self.restaurant_symbol),
                (order.customer, self.customer_symbol),
            ):
                labels.setdefault(self._index(*point), set()).add(symbol)
        for (i, j), symbols in labels.items():
            if len(symbols) == 2:
                grid[j][i] = self.both_symbol
            else:
                grid[j][i] = next(iter(symbols))

        for rider in riders:
            i, j = self._index(rider.x, rider.y)
            grid[j][i] = self.rider_symbol

        rows = []
        for j in reversed(range(n)):
            y = j * SAMPLE_STEP
            label = f"{y:>4} " if y % CELL_SIZE == 0 else "     "
            rows.append(label + " ".join(grid[j]))
        rows.append(
            "Legend: @ rider  R restaurant  C customer  & restaurant+customer  "
            "+ street  * route"
        )
        rows.append("Grid: x 0->800 left to right, y 0->800 bottom to top, lines every 100 units")
        return "\n".join(rows)

    def render_route_map(self, rider: Any, order: Any) -> str:
        """Render the route a rider will follow to serve an order.

        The route is rider -> restaurant -> customer, drawn as connected
        line segments.

        Args:
            rider: Rider object assigned to the order.
            order: The order being served.

        Returns:
            Map string showing the route.
        """
        start = (rider.x, rider.y)
        stops = [order.restaurant, order.customer]
        path = self.path_planner_for_display().plan_sequence(start, stops)
        return self.render_map([rider], [order], route=[start] + path)

    def path_planner_for_display(self) -> PathPlanner:
        """Return a planner used for route rendering."""
        return PathPlanner()

    def render_status(self, funds: int, riders: Sequence[Any], tick: int) -> str:
        """Render system funds and per-rider details.

        Args:
            funds: Current fund balance.
            riders: All riders.
            tick: Current simulation tick.

        Returns:
            Multi-line status report.
        """
        lines = [
            f"=== System Status (tick {tick}) ===",
            f"Funds : {funds}",
            f"Riders: {len(riders)}",
        ]
        if not riders:
            lines.append("No riders recruited yet.")
        for rider in riders:
            order_ids = [order.id for order in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id:<3} pos=({rider.x},{rider.y})  "
                f"state={STATE_NAMES.get(rider.state, 'unknown'):<10} "
                f"speed={rider.speed:<3} orders={len(order_ids)} {order_ids}"
            )
        return "\n".join(lines)

    def render_orders(self, orders: Sequence[Any]) -> str:
        """Render a table of all orders.

        Args:
            orders: Orders to display.

        Returns:
            Multi-line table.
        """
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Distance':>9} {'Time':>6} {'Rider':>6} {'Status':<12}"
        )
        lines = [header, "-" * len(header)]
        for order in orders:
            time_text = str(order.time_taken) if order.time_taken is not None else "-"
            rider_text = str(order.rider_id) if order.rider_id is not None else "-"
            lines.append(
                f"{order.id:>4} {order.start_time:>6} "
                f"{str(order.restaurant):>12} {str(order.customer):>12} "
                f"{order.distance:>9} {time_text:>6} {rider_text:>6} "
                f"{order.status:<12}"
            )
        return "\n".join(lines)

    def render_rider_logs(self, riders: Sequence[Any]) -> str:
        """Render every recorded status change for all riders.

        Args:
            riders: Riders whose logs should be shown.

        Returns:
            Multi-line log report.
        """
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} log:")
            if not rider.log:
                lines.append("  (no records)")
            for entry in rider.log:
                order_text = (
                    f"order #{entry['order_id']}" if entry["order_id"] is not None else "-"
                )
                lines.append(
                    f"  t={entry['tick']:<5} {entry['event']:<22} "
                    f"state={STATE_NAMES.get(entry['state'], '?'):<10} "
                    f"pos=({entry['x']},{entry['y']}) {order_text}"
                )
        return "\n".join(lines) if lines else "No riders recruited yet."
