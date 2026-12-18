"""Display helpers: ASCII map rendering and textual status reports."""

from __future__ import annotations

from typing import Iterable, List, Optional, Sequence, Tuple

from order_model import Order
from rider import Rider

Point = Tuple[int, int]

STEP = 50          # map units represented by one character
CANVAS_SIZE = 17   # positions 0, 50, ..., 800 on each axis
SYM_STREET = "#"
SYM_BLOCK = "."
SYM_ROUTE = "*"
SYM_RIDER = "R"
SYM_RESTAURANT = "S"
SYM_CUSTOMER = "C"
LEGEND = ("Legend: R=rider S=restaurant C=customer #=street .=block "
          "*=route (1 char = 50 units, y grows downward)")


def _to_cell(point: Point) -> Tuple[int, int]:
    """Convert a map coordinate to (row, column) on the canvas.

    Args:
        point: (x, y) map coordinate.

    Returns:
        (row, column) indices clamped to the canvas.
    """
    x, y = point
    col = min(max(x // STEP, 0), CANVAS_SIZE - 1)
    row = min(max(y // STEP, 0), CANVAS_SIZE - 1)
    return row, col


class DisplayManager:
    """Renders the ASCII map and formatted status tables."""

    def render_map(self,
                   rider_positions: Iterable[Point] = (),
                   restaurants: Iterable[Point] = (),
                   customers: Iterable[Point] = (),
                   route: Optional[Sequence[Point]] = None) -> str:
        """Render the street map with riders, restaurants, customers and a route.

        Streets lie on grid lines (even canvas indices). Blocks are shown as
        '.'. Symbols are drawn in increasing priority: streets, route, S, C, R.

        Args:
            rider_positions: Positions of riders to mark with 'R'.
            restaurants: Restaurant positions to mark with 'S'.
            customers: Customer positions to mark with 'C'.
            route: Optional sequence of positions drawn with '*'.

        Returns:
            Multi-line string containing the map.
        """
        canvas: List[List[str]] = [
            [SYM_STREET if (r % 2 == 0 or c % 2 == 0) else SYM_BLOCK
             for c in range(CANVAS_SIZE)]
            for r in range(CANVAS_SIZE)
        ]
        if route:
            for point in route:
                row, col = _to_cell(point)
                canvas[row][col] = SYM_ROUTE
        for point in restaurants:
            row, col = _to_cell(point)
            canvas[row][col] = SYM_RESTAURANT
        for point in customers:
            row, col = _to_cell(point)
            canvas[row][col] = SYM_CUSTOMER
        for point in rider_positions:
            row, col = _to_cell(point)
            canvas[row][col] = SYM_RIDER

        header_chars = [" "] * (5 + 2 * CANVAS_SIZE)
        for col in range(0, CANVAS_SIZE, 2):
            label = str(col * STEP)
            start = 5 + 2 * col
            for offset, char in enumerate(label):
                header_chars[start + offset] = char
        lines = [LEGEND, "".join(header_chars).rstrip()]
        for row in range(CANVAS_SIZE):
            label = f"{row * STEP:>4} "
            lines.append(label + " ".join(canvas[row]))
        return "\n".join(lines)

    @staticmethod
    def format_position(point: Point) -> str:
        """Return a point formatted as '(x, y)'."""
        return f"({point[0]}, {point[1]})"

    def format_status(self, funds: int, riders: Sequence[Rider],
                      pending_count: int, tick: int) -> str:
        """Return the system status snapshot.

        Args:
            funds: Current system funds.
            riders: All riders.
            pending_count: Number of orders waiting for a rider.
            tick: Current simulation tick.

        Returns:
            Multi-line status text.
        """
        lines = [
            f"=== System Status (tick {tick}) ===",
            f"Funds: {funds}",
            f"Riders: {len(riders)}",
            f"Pending orders: {pending_count}",
        ]
        if not riders:
            lines.append("No riders on duty.")
        for rider in riders:
            active = rider.active_orders()
            order_ids = ", ".join(f"#{o.id}" for o in active) or "none"
            lines.append(
                f"  Rider #{rider.rider_id}: location {self.format_position(rider.position)}, "
                f"status {rider.state_name}, speed {rider.speed}, "
                f"orders {len(active)} active / {len(rider.orders)} total [{order_ids}]"
            )
        return "\n".join(lines)

    def format_orders(self, orders: Sequence[Order]) -> str:
        """Return a table of all orders with timing and distance details.

        Args:
            orders: Orders to display.

        Returns:
            Multi-line table text.
        """
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4}  {'Start':>6}  {'Restaurant':<14}  {'Customer':<14}  "
                  f"{'Distance':>8}  {'Time':>12}  {'Rider':>6}  Status")
        lines = ["=== Orders ===", header, "-" * len(header)]
        for order in orders:
            time_text = str(order.time_taken) if order.time_taken is not None else "in progress"
            rider_text = f"#{order.rider_id}" if order.rider_id is not None else "-"
            lines.append(
                f"{order.id:>4}  {order.start_time:>6}  "
                f"{self.format_position(order.res_pos):<14}  "
                f"{self.format_position(order.cus_pos):<14}  "
                f"{order.distance:>8}  {time_text:>12}  {rider_text:>6}  {order.status}"
            )
        return "\n".join(lines)

    def format_rider_logs(self, riders: Sequence[Rider]) -> str:
        """Return every recorded status change for all riders.

        Args:
            riders: Riders whose logs should be printed.

        Returns:
            Multi-line text grouped by rider.
        """
        if not riders:
            return "No riders on duty."
        lines = ["=== Rider Status Log ==="]
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} (speed {rider.speed}):")
            for entry in rider.log:
                order_text = f"order #{entry['order_id']}" if entry["order_id"] else "-"
                lines.append(
                    f"  t={entry['time']:<5} {entry['event']:<20} {order_text:<12} "
                    f"at ({entry['x']}, {entry['y']}) state={entry['state']}"
                )
        return "\n".join(lines)
