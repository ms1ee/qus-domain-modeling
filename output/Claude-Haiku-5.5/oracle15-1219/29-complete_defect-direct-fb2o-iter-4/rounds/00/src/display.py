"""Text rendering for status, orders, riders, and the ASCII map."""

from grid import GRID_SIZE, MAP_SIZE
from rider import STATE_NAMES

CANVAS_SIZE = 2 * GRID_SIZE + 1


class DisplayManager:
    """Formats system information for the command line."""

    def render_map(self, riders=(), orders=(), route=None):
        """Render the 8x8 grid as ASCII.

        Symbols: 'R' rider, 'S' restaurant, 'C' customer, '.' empty cell,
        '#' street, '+' intersection, '*' planned route.

        Args:
            riders: Riders to mark on the map.
            orders: Orders whose restaurant/customer points are marked.
            route: Optional polyline of points drawn with '*'.

        Returns:
            str: Multi-line map.
        """
        n = CANVAS_SIZE
        canvas = [["."] * n for _ in range(n)]
        for r in range(n):
            for c in range(n):
                if r % 2 == 0 and c % 2 == 0:
                    canvas[r][c] = "+"
                elif r % 2 == 0 or c % 2 == 0:
                    canvas[r][c] = "#"

        if route and len(route) > 1:
            for a, b in zip(route, route[1:]):
                self._draw_leg(canvas, a, b)

        for order in orders:
            if order.status in ("completed", "rejected"):
                continue
            self._place(canvas, order.res_pos, "S")
            self._place(canvas, order.cus_pos, "C")

        for rider in riders:
            self._place(canvas, rider.position, "R")

        lines = ["".join(row) for row in canvas]
        lines.append("Legend: R=rider S=restaurant C=customer .=empty "
                     "#=street +=intersection *=route")
        return "\n".join(lines)

    @staticmethod
    def _to_canvas(x, y):
        """Convert map coordinates to (row, col) canvas indices."""
        col = min(int(x) // 50, CANVAS_SIZE - 1)
        row = min(int(y) // 50, CANVAS_SIZE - 1)
        return row, col

    def _place(self, canvas, point, symbol):
        """Place a symbol at the canvas position of ``point``."""
        row, col = self._to_canvas(*point)
        canvas[row][col] = symbol

    def _draw_leg(self, canvas, a, b):
        """Draw an L-shaped route leg from ``a`` to ``b`` using '*'."""
        ra, ca = self._to_canvas(*a)
        rb, cb = self._to_canvas(*b)
        for c in range(min(ca, cb), max(ca, cb) + 1):
            self._mark_route(canvas, ra, c)
        for r in range(min(ra, rb), max(ra, rb) + 1):
            self._mark_route(canvas, r, cb)

    @staticmethod
    def _mark_route(canvas, row, col):
        """Mark a route cell unless it holds a marker symbol."""
        if canvas[row][col] in ("#", ".", "+"):
            canvas[row][col] = "*"

    def format_status(self, snapshot):
        """Format the output of ``SystemManager.status_snapshot``."""
        lines = [
            "=== System Status ===",
            f"Tick: {snapshot['tick']}",
            f"System funds: {snapshot['funds']}",
            f"Riders: {snapshot['rider_count']}",
            f"Active orders: {snapshot['active_orders']}",
        ]
        for rider in snapshot["riders"]:
            order_ids = [order.id for order in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id}: {STATE_NAMES[rider.state]} "
                f"at ({rider.x}, {rider.y}), speed {rider.speed}, "
                f"orders {order_ids if order_ids else '[]'}"
            )
        if not snapshot["riders"]:
            lines.append("  No riders on duty.")
        return "\n".join(lines)

    def format_orders(self, orders):
        """Format a table of orders with timing and distance data."""
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Distance':>9} {'Time':>6} {'Rider':>6} {'Status':<12}")
        lines = [header, "-" * len(header)]
        for order in orders:
            rx, ry, cx, cy = order.coordinates
            rider = f"#{order.rider_id}" if order.rider_id is not None else "-"
            time_taken = order.time_taken if order.time_taken is not None else "-"
            lines.append(
                f"{order.id:>4} {order.start_time:>6} "
                f"{f'({rx},{ry})':>12} {f'({cx},{cy})':>12} "
                f"{order.distance:>9} {str(time_taken):>6} {rider:>6} "
                f"{order.status:<12}"
            )
        return "\n".join(lines)

    def format_riders(self, riders):
        """Format every status-change log entry for each rider."""
        if not riders:
            return "No riders on duty."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} (speed {rider.speed}, "
                         f"{STATE_NAMES[rider.state]}, "
                         f"travelled {rider.distance_travelled})")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = f"order #{entry['order_id']}" if entry["order_id"] else "-"
                lines.append(
                    f"  [t={entry['time']:>4}] {entry['event']:<20} {order:<12} "
                    f"pos=({entry['x']},{entry['y']}) "
                    f"state={STATE_NAMES[entry['state']]}"
                )
        return "\n".join(lines)

    def format_route_summary(self, route, speed, eta_ticks):
        """Describe the route's waypoints, speed, and estimated time."""
        length = sum(abs(a[0] - b[0]) + abs(a[1] - b[1])
                     for a, b in zip(route, route[1:]))
        path = " -> ".join(f"({x},{y})" for x, y in route)
        return (f"Route: {path}\n"
                f"Length: {length} units, speed: {speed} units/tick, "
                f"estimated time: {eta_ticks} ticks")

    @staticmethod
    def coordinate_limits():
        """Return the valid coordinate range as text."""
        return f"0-{MAP_SIZE}"
