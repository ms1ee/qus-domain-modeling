"""Status displays and ASCII map rendering."""

from __future__ import annotations

import math
from typing import Iterable, List, Optional, Sequence, Tuple

from order_model import ORDER_COMPLETED, Order
from path_planner import GridMap, Coordinate, path_length
from rider import STATE_NAMES, Rider

MAP_STEP = 50  # map units represented by one character


def _segment_samples(a: Tuple[int, int],
                     b: Tuple[int, int]) -> List[Tuple[int, int]]:
    """Return points sampled every ``MAP_STEP`` units along an axis segment."""
    (ax, ay), (bx, by) = a, b
    dist = abs(bx - ax) + abs(by - ay)
    dx = (bx > ax) - (bx < ax)
    dy = (by > ay) - (by < ay)
    samples = []
    for i in range(dist // MAP_STEP + 1):
        t = min(i * MAP_STEP, dist)
        samples.append((ax + dx * t, ay + dy * t))
    return samples


class DisplayManager:
    """Renders reports and the command-line map.

    The map uses one character per 50 units, so the 800x800 area becomes a
    17x17 character canvas. Street grid lines are drawn with ``#``, cell
    interiors with ``.``, riders with ``R``, restaurants with ``S``,
    customers with ``C`` and planned routes with ``*``.
    """

    def __init__(self, grid: Optional[GridMap] = None) -> None:
        """Create the display manager.

        Args:
            grid: Map geometry; the default 8x8 map is used when omitted.
        """
        self.grid = grid if grid is not None else GridMap()

    def _canvas_size(self) -> int:
        """Return the number of characters along one canvas side."""
        return self.grid.size // MAP_STEP + 1

    @staticmethod
    def _mark(canvas: List[List[str]], x: int, y: int, symbol: str) -> None:
        """Place ``symbol`` at the canvas position of map point ``(x, y)``."""
        n = len(canvas)
        row = min(max(y // MAP_STEP, 0), n - 1)
        col = min(max(x // MAP_STEP, 0), n - 1)
        canvas[row][col] = symbol

    def render_map(self, riders: Iterable[Rider], orders: Iterable[Order],
                   route: Optional[Sequence[Tuple[int, int]]] = None) -> str:
        """Render the ASCII map with riders, active orders and an optional route.

        Args:
            riders: Riders to show.
            orders: Orders; completed orders are not shown.
            route: Optional sequence of points (start first) drawn as a
                connected line graph.

        Returns:
            The multi-line map text including a legend.
        """
        n = self._canvas_size()
        canvas = [["#" if (row % 2 == 0 or col % 2 == 0) else "."
                   for col in range(n)] for row in range(n)]
        if route and len(route) > 1:
            for a, b in zip(route, route[1:]):
                for x, y in _segment_samples(tuple(a), tuple(b)):
                    self._mark(canvas, x, y, "*")
        for order in orders:
            if order.status == ORDER_COMPLETED:
                continue
            self._mark(canvas, order.restaurant_x, order.restaurant_y, "S")
            self._mark(canvas, order.customer_x, order.customer_y, "C")
        for rider in riders:
            self._mark(canvas, rider.x, rider.y, "R")
        lines = ["".join(row) for row in canvas]
        lines.append("Legend: R rider  S restaurant  C customer  "
                     "# street  . empty  * planned route")
        return "\n".join(lines)

    def status_report(self, system, riders: Sequence[Rider]) -> str:
        """Return the system snapshot: funds, rider count and each rider.

        Args:
            system: The ``SystemManager``.
            riders: Riders to list.

        Returns:
            The report text.
        """
        lines = [
            f"Tick: {system.current_tick}",
            f"System funds: {system.funds}",
            f"Riders: {len(riders)}",
        ]
        for rider in riders:
            active = rider.active_orders()
            ids = ", ".join(f"#{o.id}" for o in active) or "none"
            lines.append(
                f"  Rider #{rider.rider_id}: position ({rider.x}, {rider.y}), "
                f"status {STATE_NAMES.get(rider.state, 'unknown')}, "
                f"orders {len(active)} [{ids}]")
        return "\n".join(lines)

    def orders_report(self, orders: Sequence[Order]) -> str:
        """Return a table of all orders.

        Args:
            orders: Orders to display.

        Returns:
            The report text.
        """
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} "
                  f"{'Customer':>12} {'Dist':>6} {'Time':>6} "
                  f"{'Rider':>6} {'Status':<10}")
        lines = [header, "-" * len(header)]
        for order in orders:
            restaurant = f"({order.restaurant_x},{order.restaurant_y})"
            customer = f"({order.customer_x},{order.customer_y})"
            time_text = "-" if order.time_taken is None else str(order.time_taken)
            rider_text = "-" if order.rider_id is None else f"#{order.rider_id}"
            lines.append(
                f"{order.id:>4} {order.start_tick:>6} {restaurant:>12} "
                f"{customer:>12} {order.distance:>6} {time_text:>6} "
                f"{rider_text:>6} {order.status:<10}")
        return "\n".join(lines)

    def riders_report(self, riders: Sequence[Rider]) -> str:
        """Return every recorded status change for every rider.

        Args:
            riders: Riders whose logs are shown.

        Returns:
            The report text.
        """
        if not riders:
            return "No riders."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            for entry in rider.log:
                order_text = ("-" if entry["order_id"] is None
                              else f"#{entry['order_id']}")
                lines.append(
                    f"  t={entry['tick']:>4} | {entry['event']:<22} | "
                    f"order {order_text:<5} | position ({entry['x']}, "
                    f"{entry['y']}) | state "
                    f"{STATE_NAMES.get(entry['state'], 'unknown')}")
        return "\n".join(lines)

    def start_report(self, order: Order, rider: Optional[Rider],
                     recruited: bool, route: Sequence[Coordinate],
                     funds: int, map_text: str) -> str:
        """Return the response shown after an order is accepted.

        Args:
            order: The newly created order.
            rider: Rider assigned to the order, or None when queued.
            recruited: Whether a new rider was recruited for this order.
            route: Waypoints of the planned route, starting at the rider.
            funds: Current system funds.
            map_text: Pre-rendered map showing the route.

        Returns:
            The report text.
        """
        res_cell = self.grid.cell_at(order.restaurant_x, order.restaurant_y)
        cus_cell = self.grid.cell_at(order.customer_x, order.customer_y)
        lines = [
            f"Order #{order.id} accepted at tick {order.start_tick}.",
            f"Restaurant: ({order.restaurant_x}, {order.restaurant_y}) "
            f"[cell ({res_cell.grid_x}, {res_cell.grid_y}), "
            f"centre ({res_cell.center_x}, {res_cell.center_y})]",
            f"Customer: ({order.customer_x}, {order.customer_y}) "
            f"[cell ({cus_cell.grid_x}, {cus_cell.grid_y}), "
            f"centre ({cus_cell.center_x}, {cus_cell.center_y})]",
            f"New rider added: {'yes' if recruited else 'no'} "
            f"(system funds: {funds})",
        ]
        if rider is None:
            lines.append("No rider available: order is queued as pending.")
            return "\n".join(lines)
        speed = rider.speed if rider.speed > 0 else 1
        length = path_length(rider.position, route)
        eta = math.ceil(length / speed) if length else 0
        lines.extend([
            f"Assigned rider: #{rider.rider_id} at ({rider.x}, {rider.y}), "
            f"status {STATE_NAMES.get(rider.state, 'unknown')}, "
            f"active orders {len(rider.active_orders())}",
            f"Route: rider -> restaurant -> customer, distance {length}",
            f"Speed: {speed} units/tick, estimated time: {eta} ticks",
            "Route map:",
            map_text,
        ])
        return "\n".join(lines)
