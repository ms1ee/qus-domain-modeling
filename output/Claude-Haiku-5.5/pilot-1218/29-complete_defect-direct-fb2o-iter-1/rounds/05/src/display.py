"""Status reports, rider logs and ASCII map rendering."""

from grid import CELL_HALF, CELL_SIZE, GRID_SIZE
from order_model import STATUS_COMPLETED
from rider import STATE_NAMES

_NODE_SYMBOLS = ("S", "C", "R")


class DisplayManager:
    """Formats system information for the command line.

    The ASCII map uses a canvas of ``2 * GRID_SIZE - 1`` characters per side.
    Even rows and columns hold grid intersections ('.'); odd positions hold
    streets ('#'). Routes are drawn with '-' and '|' (crossings '+'), and
    markers are 'S' restaurant, 'C' customer, 'R' rider.
    """

    def render_map(self, riders, orders=None, path=None):
        """Render the 8x8 grid with riders, orders and an optional route.

        Args:
            riders: Riders to mark with 'R'.
            orders: Orders whose restaurant ('S') and customer ('C') are shown.
            path: Optional list of ``(x, y)`` positions forming a route.

        Returns:
            Multi-line string ready for printing.
        """
        size = 2 * GRID_SIZE - 1
        canvas = [
            [self._base_char(r, c) for c in range(size)] for r in range(size)
        ]
        if path:
            previous = None
            for point in path:
                if previous is not None and previous != point:
                    self._draw_segment(
                        canvas,
                        self._to_canvas(*previous),
                        self._to_canvas(*point),
                    )
                previous = point
        for order in orders or []:
            self._place(canvas, order.res_pos, "S")
            self._place(canvas, order.cus_pos, "C")
        for rider in riders or []:
            self._place(canvas, rider.position, "R")

        lines = ["   " + "".join(
            str(c // 2) if c % 2 == 0 else " " for c in range(size)
        )]
        for r in range(size):
            label = f"{GRID_SIZE - 1 - r // 2:>2} " if r % 2 == 0 else "   "
            lines.append(label + "".join(canvas[r]))
        lines.append(
            "Legend: R rider | S restaurant | C customer | . intersection | "
            "# street | -,| route | + route crossing"
        )
        lines.append("Columns: grid x index (top), rows: grid y index (left)")
        return "\n".join(lines)

    @staticmethod
    def _base_char(r, c):
        """Return the background character for canvas position (r, c)."""
        if r % 2 == 0 and c % 2 == 0:
            return "."
        if r % 2 == 0 or c % 2 == 0:
            return "#"
        return " "

    @staticmethod
    def _to_canvas(x, y):
        """Convert a map coordinate to a canvas ``(row, col)`` pair."""
        size = 2 * GRID_SIZE - 1
        half_cell = CELL_SIZE // 2
        col = int(round((x - CELL_HALF) / half_cell))
        row_from_bottom = int(round((y - CELL_HALF) / half_cell))
        col = min(max(col, 0), size - 1)
        row = min(max(size - 1 - row_from_bottom, 0), size - 1)
        return row, col

    def _place(self, canvas, position, symbol):
        """Place a marker symbol at a map position."""
        row, col = self._to_canvas(*position)
        canvas[row][col] = symbol

    def _draw_segment(self, canvas, start, end):
        """Draw an L-shaped route segment between two canvas positions."""
        r0, c0 = start
        r1, c1 = end
        for c in range(min(c0, c1), max(c0, c1) + 1):
            self._route_put(canvas, r0, c, "-")
        if r0 != r1:
            for r in range(min(r0, r1), max(r0, r1) + 1):
                self._route_put(canvas, r, c1, "|")

    @staticmethod
    def _route_put(canvas, row, col, char):
        """Write a route character unless a marker already occupies the cell."""
        if canvas[row][col] in _NODE_SYMBOLS:
            return
        if row % 2 == 0 and col % 2 == 0:
            char = "+"
        canvas[row][col] = char

    def format_status(self, snapshot):
        """Format the output of ``SystemManager.snapshot``."""
        lines = [
            f"=== System Status (tick {snapshot['tick']}) ===",
            f"System funds: {snapshot['funds']}",
            f"Riders: {snapshot['rider_count']}",
            f"Pending orders: {snapshot['pending_orders']}",
        ]
        if not snapshot["riders"]:
            lines.append("No riders recruited yet.")
        for rider in snapshot["riders"]:
            orders = ", ".join(
                f"#{o['id']}({o['status']})" for o in rider["orders"]
            ) or "none"
            lines.append(
                f"  Rider #{rider['rider_id']}: {rider['state_name']} at "
                f"({rider['x']},{rider['y']}), speed {rider['speed']}, "
                f"orders: {orders}"
            )
        return "\n".join(lines)

    def format_orders(self, orders):
        """Format a table of orders with timing and assignment details."""
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Dist':>6} {'Time':>6} {'Rider':>6} {'Status':>10}"
        )
        rows = [header, "-" * len(header)]
        for order in orders:
            time_text = (
                str(order.time_taken) if order.time_taken is not None else "-"
            )
            rider_text = (
                f"#{order.rider_id}" if order.rider_id is not None else "-"
            )
            rows.append(
                f"{order.id:>4} {order.created_tick:>6} "
                f"{str(order.res_pos):>12} {str(order.cus_pos):>12} "
                f"{order.distance:>6} {time_text:>6} {rider_text:>6} "
                f"{order.status:>10}"
            )
        return "\n".join(rows)

    def format_rider_logs(self, riders):
        """Format the full status-change history of every rider."""
        if not riders:
            return "No riders recruited yet."
        lines = []
        for rider in riders:
            lines.append(
                f"Rider #{rider.rider_id} (currently "
                f"{STATE_NAMES.get(rider.state, 'unknown')})"
            )
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_text = (
                    f"order #{entry['order_id']}"
                    if entry["order_id"] is not None else "order -"
                )
                lines.append(
                    f"  tick {entry['tick']:>5} | {entry['event']:<20} | "
                    f"{order_text:<12} | ({entry['x']},{entry['y']}) | "
                    f"{STATE_NAMES.get(entry['state'], 'unknown')}"
                )
        return "\n".join(lines)

    def format_route_summary(self, order, rider_speed, ticks):
        """Format the summary shown after a delivery run."""
        if order.status != STATUS_COMPLETED:
            return (
                f"Order #{order.id} is not completed after {ticks} ticks "
                f"(status: {order.status})."
            )
        return (
            f"Order #{order.id} delivered by rider #{order.rider_id} "
            f"at speed {rider_speed} units/tick in {ticks} ticks. "
            f"Distance {order.distance} units, efficiency "
            f"{order.efficiency:.2f} units/tick"
            f"{', LATE' if order.late else ''}."
        )
