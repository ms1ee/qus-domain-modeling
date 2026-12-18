"""Status display and ASCII map visualisation."""

from path_planner import MAP_SIZE, CELL_SIZE
from rider import STATE_NAMES

HALF = CELL_SIZE // 2
CANVAS_SIZE = (MAP_SIZE // HALF) + 1  # 17 characters per side

SYMBOL_EMPTY = " "
SYMBOL_INTERSECTION = "+"
SYMBOL_STREET_H = "-"
SYMBOL_STREET_V = "|"
SYMBOL_RIDER = "@"
SYMBOL_RESTAURANT = "R"
SYMBOL_CUSTOMER = "C"
SYMBOL_ROUTE = "*"

MAP_LEGEND = (
    "Legend: + intersection  -/| street  R restaurant  C customer  "
    "@ rider  * route  (x right, y down; grid lines every 100 units)"
)


def _sign(value):
    """Return -1, 0 or 1 according to the sign of ``value``."""
    return (value > 0) - (value < 0)


def _fmt(pos):
    """Format a position as ``(x,y)``."""
    return f"({pos[0]},{pos[1]})"


class DisplayManager:
    """Renders the system status, orders, logs and the ASCII map."""

    @staticmethod
    def _blank_canvas():
        """Create the 17x17 street canvas (intersections and street segments)."""
        canvas = []
        for row in range(CANVAS_SIZE):
            line = []
            for col in range(CANVAS_SIZE):
                if row % 2 == 0 and col % 2 == 0:
                    line.append(SYMBOL_INTERSECTION)
                elif row % 2 == 0:
                    line.append(SYMBOL_STREET_H)
                elif col % 2 == 0:
                    line.append(SYMBOL_STREET_V)
                else:
                    line.append(SYMBOL_EMPTY)
            canvas.append(line)
        return canvas

    @staticmethod
    def _place(canvas, pos, symbol):
        """Draw ``symbol`` at the canvas cell corresponding to ``pos``."""
        col = pos[0] // HALF
        row = pos[1] // HALF
        if 0 <= row < CANVAS_SIZE and 0 <= col < CANVAS_SIZE:
            canvas[row][col] = symbol

    @staticmethod
    def _to_text(canvas):
        """Convert a canvas to text with y-axis labels and the legend."""
        lines = []
        for row in range(CANVAS_SIZE):
            label = f"{row * HALF:>4} " if row % 2 == 0 else "     "
            lines.append(label + "".join(canvas[row]))
        lines.append(MAP_LEGEND)
        return "\n".join(lines)

    def render_map(self, riders, orders):
        """Render the city map with active restaurants, customers and riders.

        Args:
            riders: Iterable of Rider objects.
            orders: Iterable of active Order objects.

        Returns:
            Multi-line string.
        """
        canvas = self._blank_canvas()
        for order in orders:
            self._place(canvas, order.res_pos, SYMBOL_RESTAURANT)
            self._place(canvas, order.cus_pos, SYMBOL_CUSTOMER)
        for rider in riders:
            self._place(canvas, rider.position, SYMBOL_RIDER)
        return "=== Map (800x800, 8x8 cells) ===\n" + self._to_text(canvas)

    def render_route(self, route, rider, order):
        """Render a rider's planned route as a connected line graph.

        Args:
            route: List of points from the rider's position to the customer.
            rider: The assigned Rider.
            order: The Order being routed.

        Returns:
            Multi-line string.
        """
        canvas = self._blank_canvas()
        for start, end in zip(route, route[1:]):
            dx = _sign(end[0] - start[0])
            dy = _sign(end[1] - start[1])
            dist = abs(end[0] - start[0]) + abs(end[1] - start[1])
            for offset in range(0, dist + 1, HALF):
                point = (start[0] + dx * offset, start[1] + dy * offset)
                self._place(canvas, point, SYMBOL_ROUTE)
            self._place(canvas, end, SYMBOL_ROUTE)
        self._place(canvas, order.res_pos, SYMBOL_RESTAURANT)
        self._place(canvas, order.cus_pos, SYMBOL_CUSTOMER)
        self._place(canvas, rider.position, SYMBOL_RIDER)
        return (f"=== Route for rider {rider.rider_id} "
                f"(order {order.id}) ===\n" + self._to_text(canvas))

    @staticmethod
    def render_status(funds, riders, tick, warnings=()):
        """Render system funds, rider count and per-rider details.

        Args:
            funds: Current system funds.
            riders: List of Rider objects.
            tick: Current simulation tick.
            warnings: Optional consistency warnings.

        Returns:
            Multi-line string.
        """
        lines = [
            f"=== System Status (tick {tick}) ===",
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
        ]
        if not riders:
            lines.append("No riders on duty.")
        else:
            header = (f"{'ID':>4} {'Position':>12} {'Speed':>6} "
                      f"{'State':<12} {'Orders':>6}  Order IDs")
            lines.append(header)
            lines.append("-" * len(header))
            for rider in riders:
                order_ids = ", ".join(str(o.id) for o in rider.orders) or "-"
                lines.append(
                    f"{rider.rider_id:>4} {_fmt(rider.position):>12} "
                    f"{rider.speed:>6} {STATE_NAMES.get(rider.state, '?'):<12} "
                    f"{len(rider.orders):>6}  {order_ids}"
                )
        for warning in warnings:
            lines.append(f"WARNING: {warning}")
        return "\n".join(lines)

    @staticmethod
    def render_orders(orders):
        """Render a table of all orders.

        Args:
            orders: List of Order objects.

        Returns:
            Multi-line string.
        """
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Dist':>5} {'Time':>5} {'Rider':>6} {'Status':<11}")
        lines = [header, "-" * len(header)]
        for order in orders:
            rider = "-" if order.rider_id is None else str(order.rider_id)
            taken = "-" if order.time_taken is None else str(order.time_taken)
            lines.append(
                f"{order.id:>4} {order.start_tick:>6} {_fmt(order.res_pos):>12} "
                f"{_fmt(order.cus_pos):>12} {order.distance:>5} {taken:>5} "
                f"{rider:>6} {order.status:<11}"
            )
        return "\n".join(lines)

    @staticmethod
    def render_rider_logs(riders):
        """Render every status-change record of every rider.

        Args:
            riders: List of Rider objects.

        Returns:
            Multi-line string.
        """
        if not riders:
            return "No riders on duty."
        lines = []
        for rider in riders:
            lines.append(f"--- Rider {rider.rider_id} ---")
            if not rider.log:
                lines.append("  (no records)")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else str(entry["order_id"])
                lines.append(
                    f"  t={entry['time']:<5} {entry['event']:<22} "
                    f"order={order:<5} pos=({entry['x']},{entry['y']}) "
                    f"state={STATE_NAMES.get(entry['state'], '?')}"
                )
        return "\n".join(lines)
