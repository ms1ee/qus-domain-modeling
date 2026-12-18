"""Display helpers: ASCII map rendering and text reports.

The ASCII map is a 17x17 character canvas for the 8x8 grid. Street lines
(coordinates that are multiples of 100) are drawn with '#', cell interiors
with '.'. Cell centers hold map symbols:

    R - rider, S - restaurant, C - customer, * - planned route.
"""

from __future__ import annotations

import math

from rider import STATE_NAMES

CANVAS_STEP = 50
CANVAS_SIZE = 17
STREET_CHAR = "#"
EMPTY_CHAR = "."
ROUTE_CHAR = "*"
RIDER_CHAR = "R"
RESTAURANT_CHAR = "S"
CUSTOMER_CHAR = "C"
SYMBOLS = {RIDER_CHAR, RESTAURANT_CHAR, CUSTOMER_CHAR}


def to_canvas(point) -> tuple[int, int]:
    """Convert a map point to canvas ``(row, col)`` indices.

    Args:
        point: ``(x, y)`` map coordinates in 0-800.

    Returns:
        Row and column indices within the canvas.
    """
    x, y = point
    col = min(max(int(x) // CANVAS_STEP, 0), CANVAS_SIZE - 1)
    row = min(max(int(y) // CANVAS_STEP, 0), CANVAS_SIZE - 1)
    return row, col


def _fmt(value) -> str:
    """Format an optional value for display."""
    return "-" if value is None else str(value)


class DisplayManager:
    """Renders the map and formats status, order and event reports."""

    def render_map(self, riders=(), restaurants=(), customers=(), route=None) -> str:
        """Render the 8x8 grid as ASCII text.

        Args:
            riders: Riders to mark with 'R'.
            restaurants: Restaurant positions to mark with 'S'.
            customers: Customer positions to mark with 'C'.
            route: Optional ordered list of waypoints; consecutive points are
                connected with '*' line segments.

        Returns:
            Multi-line string containing the map and a legend.
        """
        grid = [
            [STREET_CHAR if (r % 2 == 0 or c % 2 == 0) else EMPTY_CHAR for c in range(CANVAS_SIZE)]
            for r in range(CANVAS_SIZE)
        ]
        if route:
            for a, b in zip(route, route[1:]):
                self._draw_segment(grid, a, b)
        for pos in restaurants:
            self._place(grid, pos, RESTAURANT_CHAR)
        for pos in customers:
            self._place(grid, pos, CUSTOMER_CHAR)
        for rider in riders:
            self._place(grid, rider.position, RIDER_CHAR)
        lines = ["".join(row) for row in grid]
        legend = "Legend: R=rider S=restaurant C=customer .=cell #=street *=route"
        return "\n".join(lines) + "\n" + legend

    @staticmethod
    def _place(grid: list[list[str]], pos, symbol: str) -> None:
        """Place a symbol on the canvas at the map position ``pos``."""
        row, col = to_canvas(pos)
        grid[row][col] = symbol

    @staticmethod
    def _draw_segment(grid: list[list[str]], a, b) -> None:
        """Draw an axis-aligned route segment from ``a`` to ``b``."""
        if a[0] == b[0]:
            lo, hi = sorted((a[1], b[1]))
            points = [(a[0], v) for v in range(lo, hi + 1, 10)]
        elif a[1] == b[1]:
            lo, hi = sorted((a[0], b[0]))
            points = [(v, a[1]) for v in range(lo, hi + 1, 10)]
        else:
            return
        for pos in points:
            row, col = to_canvas(pos)
            if grid[row][col] not in SYMBOLS:
                grid[row][col] = ROUTE_CHAR

    def format_status(self, funds: int, riders) -> str:
        """Format the system status snapshot.

        Args:
            funds: Current fund balance.
            riders: Iterable of Rider objects.

        Returns:
            Multi-line status text.
        """
        riders = list(riders)
        lines = [f"System funds: {funds}", f"Riders: {len(riders)}"]
        if not riders:
            lines.append("  (no riders)")
        for rider in riders:
            order_text = ", ".join(f"#{o.id}({o.status})" for o in rider.orders) or "none"
            waiting = " [waiting for path]" if rider.special_case else ""
            lines.append(
                f"  Rider #{rider.rider_id}: {STATE_NAMES.get(rider.state, 'unknown')}, "
                f"position=({rider.x},{rider.y}), speed={rider.speed}, "
                f"orders=[{order_text}]{waiting}"
            )
        return "\n".join(lines)

    def format_orders(self, orders) -> str:
        """Format details for every order.

        Args:
            orders: Iterable of Order objects.

        Returns:
            Multi-line order report.
        """
        orders = list(orders)
        if not orders:
            return "No orders yet."
        lines = []
        for o in orders:
            lines.append(
                f"Order #{o.id} | start tick {o.start_tick} | restaurant {o.res_pos} | "
                f"customer {o.cus_pos} | distance {o.distance} | "
                f"time taken {_fmt(o.time_taken)} | rider {_fmt(o.rider_id)} | "
                f"status {o.status}"
            )
        return "\n".join(lines)

    def format_rider_log(self, riders) -> str:
        """Format the status change history of all riders.

        Args:
            riders: Iterable of Rider objects.

        Returns:
            Multi-line event report.
        """
        riders = list(riders)
        if not riders:
            return "No riders."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} ({STATE_NAMES.get(rider.state, 'unknown')})")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                lines.append(
                    f"  tick {entry['tick']:>4} | {entry['event']:<20} | "
                    f"order {_fmt(entry['order_id'])} | pos ({entry['x']},{entry['y']})"
                )
        return "\n".join(lines)

    def format_route_summary(self, rider, order, distance: int) -> str:
        """Format the route preview shown after an order is accepted.

        Args:
            rider: Assigned Rider.
            order: The new Order.
            distance: Total route length in map units.

        Returns:
            Multi-line summary text.
        """
        eta = math.ceil(distance / rider.speed) if distance else 0
        queue_note = ""
        if len(rider.orders) > 1:
            queue_note = f" (queued behind {len(rider.orders) - 1} order(s))"
        return (
            f"Route for rider #{rider.rider_id}{queue_note}: speed {rider.speed} units/tick, "
            f"distance {distance} units, estimated time {eta} tick(s) "
            f"(order #{order.id}: rider -> restaurant -> customer)"
        )
