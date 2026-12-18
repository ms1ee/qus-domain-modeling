"""Text rendering: status, orders, rider logs and the ASCII map.

The ASCII map uses a 17x17 canvas: even indices are streets ('#') and odd
indices are grid cell interiors ('.'). Symbols: R = rider, S = restaurant,
C = customer, * = planned route.
"""

import math
from typing import Iterable, List, Optional, Sequence, Tuple

from grid_map import GridMap
from path_planner import PathPlanner
from rider import STATE_NAMES

Point = Tuple[int, int]

EMPTY = "."
STREET = "#"
ROUTE = "*"
RESTAURANT = "S"
CUSTOMER = "C"
RIDER = "R"


class DisplayManager:
    """Produces human readable output for the command-line interface."""

    def __init__(self, grid_map: Optional[GridMap] = None) -> None:
        """Create the display manager.

        Args:
            grid_map: Map geometry. Defaults to the standard 8x8 grid.
        """
        self.grid = grid_map or GridMap()
        self.planner = PathPlanner(self.grid)

    def _index(self, value: int) -> int:
        """Convert a map coordinate to a canvas index."""
        step = self.grid.cell_size // 2
        return min(self.grid.clamp(value) // step, 2 * self.grid.grid_dimension)

    def _blank_canvas(self) -> List[List[str]]:
        """Return a canvas with streets and empty cell interiors."""
        size = 2 * self.grid.grid_dimension + 1
        return [
            [STREET if (r % 2 == 0 or c % 2 == 0) else EMPTY for c in range(size)]
            for r in range(size)
        ]

    def _paint_route(self, canvas: List[List[str]], row: int, col: int) -> None:
        """Paint a route symbol unless a higher priority symbol is present."""
        if canvas[row][col] in (EMPTY, STREET):
            canvas[row][col] = ROUTE

    def _draw_route(self, canvas: List[List[str]], points: Sequence[Point]) -> None:
        """Draw connected line segments through the given points."""
        if len(points) == 1:
            self._paint_route(canvas, self._index(points[0][1]), self._index(points[0][0]))
            return
        for a, b in zip(points, points[1:]):
            c1, r1 = self._index(a[0]), self._index(a[1])
            c2, r2 = self._index(b[0]), self._index(b[1])
            if c1 == c2:
                for row in range(min(r1, r2), max(r1, r2) + 1):
                    self._paint_route(canvas, row, c1)
            elif r1 == r2:
                for col in range(min(c1, c2), max(c1, c2) + 1):
                    self._paint_route(canvas, r1, col)
            else:
                self._paint_route(canvas, r1, c1)
                self._paint_route(canvas, r2, c2)

    def _mark(self, canvas: List[List[str]], point: Point, symbol: str) -> None:
        """Place a symbol at the canvas position of a map point."""
        canvas[self._index(point[1])][self._index(point[0])] = symbol

    def render_map(self, riders: Iterable = (), orders: Iterable = (),
                   route: Optional[Sequence[Point]] = None) -> str:
        """Render the ASCII map with riders, active orders and an optional route.

        Args:
            riders: Riders to display.
            orders: Orders whose restaurant and customer should be shown.
            route: Optional list of route points to draw as connected segments.

        Returns:
            The map as a multi-line string.
        """
        canvas = self._blank_canvas()
        if route:
            self._draw_route(canvas, route)
        for order in orders:
            if order.status == "completed":
                continue
            self._mark(canvas, order.restaurant, RESTAURANT)
            self._mark(canvas, order.customer, CUSTOMER)
        for rider in riders:
            self._mark(canvas, (rider.x, rider.y), RIDER)
        rows = ["".join(row) for row in canvas]
        legend = "Legend: R=rider S=restaurant C=customer .=empty #=street *=route"
        return "\n".join(rows + [legend])

    def render_route(self, rider, order) -> str:
        """Render the route a rider will take to serve an order.

        Includes speed, total distance and the estimated number of ticks.

        Args:
            rider: The assigned rider.
            order: The order being served.

        Returns:
            Map text plus route summary lines.
        """
        start = (rider.x, rider.y)
        restaurant = order.restaurant
        customer = order.customer
        points: List[Point] = [start]
        points += self.planner.plan(start, restaurant)
        points += self.planner.plan(restaurant, customer)
        distance = sum(
            abs(b[0] - a[0]) + abs(b[1] - a[1]) for a, b in zip(points, points[1:])
        )
        speed = max(1, rider.speed)
        ticks = int(math.ceil(distance / speed))
        summary = (
            f"Rider #{rider.rider_id} route for order #{order.id}: "
            f"speed={rider.speed} units/tick, distance={distance} units, "
            f"estimated time={ticks} tick(s)"
        )
        return self.render_map([rider], [order], points) + "\n" + summary

    def render_status(self, funds: int, riders: Sequence, tick: int,
                      pending_count: int = 0) -> str:
        """Render the system snapshot.

        Args:
            funds: Current system fund balance.
            riders: All riders.
            tick: Current simulated time.
            pending_count: Number of orders waiting for a rider.

        Returns:
            Multi-line status text.
        """
        lines = [
            f"Tick: {tick}",
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
            f"Pending orders: {pending_count}",
        ]
        for rider in riders:
            order_ids = [o.id for o in rider.orders] or "none"
            lines.append(
                f"  Rider #{rider.rider_id}: pos=({rider.x},{rider.y}) "
                f"state={STATE_NAMES.get(rider.state, 'unknown')} speed={rider.speed} "
                f"special_case={rider.special_case} orders={order_ids}"
            )
        return "\n".join(lines)

    def render_orders(self, orders: Sequence) -> str:
        """Render details for every order.

        Args:
            orders: All orders.

        Returns:
            Multi-line text, one line per order.
        """
        if not orders:
            return "No orders yet."
        lines = []
        for o in orders:
            time_taken = o.time_taken if o.time_taken is not None else "-"
            rider = o.rider_id if o.rider_id is not None else "-"
            lines.append(
                f"Order #{o.id}: start={o.start_time} restaurant=({o.restaurant_x},{o.restaurant_y}) "
                f"customer=({o.customer_x},{o.customer_y}) distance={o.distance:.0f} "
                f"time_taken={time_taken} rider={rider} status={o.status}"
            )
        return "\n".join(lines)

    def render_rider_log(self, riders: Sequence) -> str:
        """Render every recorded rider status change in time order.

        Args:
            riders: All riders.

        Returns:
            Multi-line text, one line per event.
        """
        entries = []
        for rider in riders:
            entries.extend(rider.log)
        if not entries:
            return "No rider events recorded."
        entries.sort(key=lambda e: (e["time"], e["rider_id"]))
        lines = []
        for e in entries:
            order_text = e["order_id"] if e["order_id"] is not None else "-"
            lines.append(
                f"[t={e['time']}] Rider #{e['rider_id']} {e['event']} "
                f"order={order_text} pos=({e['x']},{e['y']}) "
                f"state={STATE_NAMES.get(e['state'], 'unknown')}"
            )
        return "\n".join(lines)
