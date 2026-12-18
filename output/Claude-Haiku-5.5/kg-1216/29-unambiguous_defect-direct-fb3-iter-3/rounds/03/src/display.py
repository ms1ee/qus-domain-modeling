"""Status displays and ASCII map visualization."""

from __future__ import annotations

import math
from typing import Optional

import globalvar
from grid import CELL_SIZE, GRID_DIMENSION, MAX_COORD, cell_of
from order_model import Order
from path_planner import Point, route_length
from rider import STATE_NAMES, Rider

CANVAS_SIZE = 2 * GRID_DIMENSION + 1  # 17 characters: 9 nodes plus 8 cells between them
CANVAS_STEP = CELL_SIZE // 2          # 50 units per character

SYMBOL_INTERSECTION = "+"
SYMBOL_STREET_H = "-"
SYMBOL_STREET_V = "|"
SYMBOL_EMPTY = " "
SYMBOL_RESTAURANT = "R"
SYMBOL_CUSTOMER = "C"
SYMBOL_ROUTE = "*"

LEGEND = (
    "Legend: R restaurant | C customer | 1-9, A-Z riders | "
    "* planned route | + intersection | -,| streets | blank = empty space"
)


def rider_symbol(rider_id: int) -> str:
    """Return the single-character map symbol for a rider.

    IDs 1-9 are shown as digits. IDs 10 and above are shown as letters.
    """
    if 1 <= rider_id <= 9:
        return str(rider_id)
    return chr(ord("A") + (rider_id - 10) % 26)


def to_canvas(x: int, y: int) -> tuple[int, int]:
    """Map a map coordinate to a ``(row, column)`` cell on the ASCII canvas."""
    col = min(CANVAS_SIZE - 1, max(0, (x + CANVAS_STEP // 2) // CANVAS_STEP))
    row = min(CANVAS_SIZE - 1, max(0, (y + CANVAS_STEP // 2) // CANVAS_STEP))
    return row, col


class DisplayManager:
    """Renders system status, order tables, rider logs and the ASCII map."""

    # ------------------------------------------------------------------
    # Textual reports
    # ------------------------------------------------------------------
    def render_status(self) -> str:
        """Return a snapshot of funds, riders, their states and order lists."""
        riders: list[Rider] = globalvar.get_value("riders") or []
        orders: list[Order] = globalvar.get_value("orders") or []
        active = [o for o in orders if o.status != Order.COMPLETED]
        lines = [
            "=== System Status ===",
            f"Tick: {globalvar.get_value('tick', 0)}",
            f"System funds: {globalvar.get_value('funds', 0)}",
            f"Riders: {len(riders)}",
            f"Active orders: {len(active)}",
        ]
        if not riders:
            lines.append("No riders recruited yet.")
        for rider in riders:
            order_ids = ", ".join(f"#{o.id}" for o in rider.orders) or "none"
            lines.append(
                f"Rider #{rider.rider_id} | location ({rider.x}, {rider.y}) | "
                f"status: {STATE_NAMES[rider.state]} | speed: {rider.speed} | "
                f"orders: {len(rider.orders)} [{order_ids}]"
            )
        return "\n".join(lines)

    def render_orders(self) -> str:
        """Return a table of all orders with timing, distance and rider data."""
        orders: list[Order] = globalvar.get_value("orders") or []
        if not orders:
            return "No orders have been placed yet."
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Distance':>9} {'Time':>6} {'Rider':>7} {'Status':>12}"
        )
        lines = ["=== Orders ===", header, "-" * len(header)]
        for order in orders:
            taken = order.time_taken()
            rider_text = f"#{order.rider_id}" if order.rider_id is not None else "-"
            lines.append(
                f"{order.id:>4} {order.start_tick:>6} "
                f"{str(order.res_pos):>12} {str(order.cus_pos):>12} "
                f"{order.distance_travelled:>9} "
                f"{(str(taken) if taken is not None else '-'):>6} "
                f"{rider_text:>7} {order.status:>12}"
            )
        return "\n".join(lines)

    def render_riders(self) -> str:
        """Return the status-change log of every rider."""
        riders: list[Rider] = globalvar.get_value("riders") or []
        if not riders:
            return "No riders recruited yet."
        lines = ["=== Rider Event Log ==="]
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} (speed {rider.speed}):")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_text = f"order #{entry['order_id']}" if entry["order_id"] else "-"
                lines.append(
                    f"  [tick {entry['tick']:>4}] {entry['event']:<20} {order_text:<12} "
                    f"at ({entry['x']}, {entry['y']}) state={STATE_NAMES[entry['state']]}"
                )
        return "\n".join(lines)

    def render_route(self, start: Point, route: list[Point], speed: int) -> str:
        """Return a route summary with distance, speed and time, plus the map.

        Args:
            start: Rider position where the route begins.
            route: Waypoints of the planned route.
            speed: Rider speed in units per tick.
        """
        distance = route_length(start, route)
        ticks = math.ceil(distance / speed) if (speed > 0 and distance > 0) else 0
        summary = [
            f"Route distance: {distance} units",
            f"Rider speed: {speed} units/tick",
            f"Estimated time: {ticks} tick(s)",
        ]
        return "\n".join(summary) + "\n" + self.render_map(route=route, route_start=start)

    # ------------------------------------------------------------------
    # ASCII map
    # ------------------------------------------------------------------
    def render_map(
        self,
        route: Optional[list[Point]] = None,
        route_start: Optional[Point] = None,
    ) -> str:
        """Render the 8x8 grid as ASCII art.

        The canvas has 9x9 intersections joined by streets. Each canvas
        character is 50 units, so restaurants and customers (multiples of 100)
        sit on even rows and columns, and riders between nodes are rounded to
        the nearest character.

        Args:
            route: Optional waypoints to draw as a connected line graph.
            route_start: Starting point for ``route``.

        Returns:
            Multi-line string containing the map and legend.
        """
        canvas = [[SYMBOL_EMPTY] * CANVAS_SIZE for _ in range(CANVAS_SIZE)]
        for row in range(CANVAS_SIZE):
            for col in range(CANVAS_SIZE):
                if row % 2 == 0 and col % 2 == 0:
                    canvas[row][col] = SYMBOL_INTERSECTION
                elif row % 2 == 0:
                    canvas[row][col] = SYMBOL_STREET_H
                elif col % 2 == 0:
                    canvas[row][col] = SYMBOL_STREET_V

        if route and route_start is not None:
            points = [route_start] + list(route)
            for a, b in zip(points, points[1:]):
                row_a, col_a = to_canvas(*a)
                row_b, col_b = to_canvas(*b)
                if row_a == row_b:
                    for col in range(min(col_a, col_b), max(col_a, col_b) + 1):
                        canvas[row_a][col] = SYMBOL_ROUTE
                elif col_a == col_b:
                    for row in range(min(row_a, row_b), max(row_a, row_b) + 1):
                        canvas[row][col_a] = SYMBOL_ROUTE

        for order in globalvar.get_value("orders") or []:
            if order.status == Order.COMPLETED:
                continue
            r, c = to_canvas(*order.res_pos)
            canvas[r][c] = SYMBOL_RESTAURANT
            r, c = to_canvas(*order.cus_pos)
            canvas[r][c] = SYMBOL_CUSTOMER

        for rider in globalvar.get_value("riders") or []:
            r, c = to_canvas(rider.x, rider.y)
            canvas[r][c] = rider_symbol(rider.rider_id)

        lines = ["=== Map (x and y in units, 0-800; each character = 50 units) ==="]
        lines.append("     " + "".join(
            str(col * CANVAS_STEP // 100) if col % 2 == 0 else " " for col in range(CANVAS_SIZE)
        ).rstrip())
        for row in range(CANVAS_SIZE):
            label = f"{row * CANVAS_STEP:>4} " if row % 2 == 0 else "     "
            lines.append(label + "".join(canvas[row]))
        lines.append(f"Columns/rows marked every 100 units (max {MAX_COORD}).")
        lines.append(LEGEND)
        return "\n".join(lines)

    def cell_label(self, x: int, y: int) -> str:
        """Return a human-readable grid cell label such as ``(3, 2)``."""
        col, row = cell_of(x, y)
        return f"({col}, {row})"
