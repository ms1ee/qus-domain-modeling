"""Status displays and ASCII map rendering.

Map rendering uses a 17x17 character canvas covering the 800x800 map.
Street intersections are shown as '+', street segments as '-' and '|',
empty cell centers as '.'. Active restaurants are 'R', customers 'C',
riders 'B', and route polylines '*'. Row and column labels show cell indices.
"""

from typing import Iterable, List, Sequence

from grid import GRID_CELLS, MAP_SIZE, Point
from rider import STATE_NAMES

CANVAS_LAST = GRID_CELLS * 2
EMPTY_CELL = "."
INTERSECTION = "+"
H_STREET = "-"
V_STREET = "|"
ROUTE = "*"
RESTAURANT = "R"
CUSTOMER = "C"
RIDER = "B"
ROUTE_OVERWRITABLE = {EMPTY_CELL, INTERSECTION, H_STREET, V_STREET, ROUTE}

LEGEND = ("Legend: + intersection  -| street  . empty cell  "
          "R restaurant  C customer  B rider  * route\n"
          "Cell labels show indices; column 0 is the left edge, "
          "row 0 is the bottom edge.")


def _clamp_index(value: int) -> int:
    """Clamp a canvas index into ``[0, CANVAS_LAST]``."""
    return max(0, min(CANVAS_LAST, value))


def to_canvas(x: int, y: int) -> Point:
    """Map a map coordinate to a ``(column, row)`` canvas position.

    Args:
        x: Map x coordinate (0-800).
        y: Map y coordinate (0-800), increasing upwards.

    Returns:
        ``(column, row)`` with row 0 at the top of the canvas.
    """
    col = _clamp_index(int(x) * CANVAS_LAST // MAP_SIZE)
    row = CANVAS_LAST - _clamp_index(int(y) * CANVAS_LAST // MAP_SIZE)
    return col, row


class DisplayManager:
    """Renders status tables, order tables, rider logs and the ASCII map."""

    def render_map(self, riders: Iterable = (), orders: Iterable = (),
                   routes: Iterable[Sequence[Point]] = ()) -> str:
        """Render the 8x8 grid map with riders, orders and routes.

        Args:
            riders: Riders to show as 'B'.
            orders: Orders whose restaurant/customer markers are shown when
                not completed or rejected.
            routes: Polylines (sequences of intersections) drawn as '*'.

        Returns:
            Multi-line string containing the map and a legend.
        """
        size = CANVAS_LAST + 1
        canvas = self._base_canvas(size)
        for route in routes:
            self._draw_route(canvas, route)
        for order in orders:
            if order.status in ("completed", "rejected"):
                continue
            col, row = to_canvas(*order.restaurant)
            canvas[row][col] = RESTAURANT
            col, row = to_canvas(*order.customer)
            canvas[row][col] = CUSTOMER
        for rider in riders:
            col, row = to_canvas(rider.x, rider.y)
            canvas[row][col] = RIDER
        return self._frame(canvas)

    @staticmethod
    def _base_canvas(size: int) -> List[List[str]]:
        """Create the empty street grid canvas."""
        canvas = []
        for row in range(size):
            line = []
            for col in range(size):
                if row % 2 == 0 and col % 2 == 0:
                    line.append(INTERSECTION)
                elif row % 2 == 0:
                    line.append(H_STREET)
                elif col % 2 == 0:
                    line.append(V_STREET)
                else:
                    line.append(EMPTY_CELL)
            canvas.append(line)
        return canvas

    def _draw_route(self, canvas: List[List[str]], route: Sequence[Point]) -> None:
        """Draw connected axis-aligned segments of ``route`` on the canvas."""
        points = [to_canvas(*p) for p in route]
        for (c1, r1), (c2, r2) in zip(points, points[1:]):
            if c1 == c2:
                for row in range(min(r1, r2), max(r1, r2) + 1):
                    self._mark(canvas, c1, row)
            elif r1 == r2:
                for col in range(min(c1, c2), max(c1, c2) + 1):
                    self._mark(canvas, col, r1)
        if points:
            self._mark(canvas, *points[0])
            self._mark(canvas, *points[-1])

    @staticmethod
    def _mark(canvas: List[List[str]], col: int, row: int) -> None:
        """Place a route symbol unless a marker already occupies the cell."""
        if canvas[row][col] in ROUTE_OVERWRITABLE:
            canvas[row][col] = ROUTE

    @staticmethod
    def _frame(canvas: List[List[str]]) -> str:
        """Add row/column labels and a legend around the canvas."""
        size = len(canvas)
        lines = ["Map (8x8 cells, 100 units per cell)"]
        for row_index, row in enumerate(canvas):
            if row_index % 2 == 1:
                label = str((size - row_index - 2) // 2)
            else:
                label = " "
            lines.append(f"{label} " + "".join(row))
        footer = "  " + "".join(
            str((col - 1) // 2) if col % 2 == 1 else " "
            for col in range(size))
        lines.append(footer)
        lines.append(LEGEND)
        return "\n".join(lines)

    def render_status(self, funds: int, tick: int, riders: Sequence) -> str:
        """Render the system snapshot: funds, tick and every rider.

        Args:
            funds: Current fund balance.
            tick: Current simulated time.
            riders: Rider list.

        Returns:
            Multi-line status text.
        """
        lines = [f"Tick: {tick}",
                 f"System funds: {funds}",
                 f"Riders: {len(riders)}"]
        if not riders:
            lines.append("  (no riders recruited yet)")
        for rider in riders:
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id}: position=({rider.x}, {rider.y}) "
                f"status={STATE_NAMES.get(rider.state, rider.state)} "
                f"speed={rider.speed} units/tick "
                f"special_case={rider.special_case} "
                f"active orders={len(rider.orders)} "
                f"order list={order_ids if order_ids else '[]'}")
        return "\n".join(lines)

    @staticmethod
    def _fmt(value) -> str:
        """Format optional values for tables."""
        if value is None:
            return "-"
        if isinstance(value, float):
            return f"{value:.2f}"
        return str(value)

    def render_orders(self, orders: Sequence) -> str:
        """Render a table with details for every order.

        Args:
            orders: Orders to display.

        Returns:
            Multi-line table text.
        """
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Dist':>6} {'Taken':>6} {'Eff':>6} {'Rider':>6} "
                  f"{'Status':>10}")
        lines = [header, "-" * len(header)]
        for order in orders:
            restaurant = f"({order.restaurant[0]},{order.restaurant[1]})"
            customer = f"({order.customer[0]},{order.customer[1]})"
            lines.append(
                f"{order.id:>4} {order.start_time:>6} {restaurant:>12} "
                f"{customer:>12} {order.distance:>6} "
                f"{self._fmt(order.time_taken):>6} "
                f"{self._fmt(order.efficiency):>6} "
                f"{self._fmt(order.rider_id):>6} {order.status:>10}")
        return "\n".join(lines)

    def render_rider_log(self, riders: Sequence) -> str:
        """Render every recorded status change for every rider.

        Args:
            riders: Riders whose logs should be shown.

        Returns:
            Multi-line log text.
        """
        if not riders:
            return "No riders recruited yet."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} log:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = entry["order_id"] if entry["order_id"] is not None \
                    else "-"
                lines.append(
                    f"  t={entry['time']:<5} {entry['event']:<22} "
                    f"order={order!s:<5} location={entry['location']} "
                    f"state={STATE_NAMES.get(entry['state'], entry['state'])}")
        return "\n".join(lines)
