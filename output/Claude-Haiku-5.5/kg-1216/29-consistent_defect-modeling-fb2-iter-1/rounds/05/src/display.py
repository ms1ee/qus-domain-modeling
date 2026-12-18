"""Display manager: status tables, order/rider listings and ASCII map."""

import config
from rider import STATE_NAMES


def _segment_points(start, end):
    """Yield points sampled along a street-aligned segment."""
    (x1, y1), (x2, y2) = start, end
    distance = abs(x2 - x1) + abs(y2 - y1)
    steps = max(1, distance // 10)
    for i in range(steps + 1):
        t = i / steps
        yield (round(x1 + (x2 - x1) * t), round(y1 + (y2 - y1) * t))


class DisplayManager:
    """Renders simulation state as text for the command line.

    Attributes:
        system: The SystemManager whose state is displayed.
        map_size: Size of the map in units.
    """

    def __init__(self, system):
        self.system = system
        self.map_size = config.MAP_SIZE

    def render_status(self):
        """Return the system snapshot: funds, riders and their orders."""
        system = self.system
        riders = system.riders
        idle_count = len(system.idle_riders())
        lines = [
            f"=== System status (tick {system.current_tick}) ===",
            f"System funds: {system.funds}",
            f"Riders: {len(riders)} (idle: {idle_count})",
            f"Pending orders: {system.order_manager.pending_count()}",
        ]
        for rider in riders:
            order_ids = ", ".join(
                f"#{o.id}({o.status})" for o in rider.orders
            ) or "none"
            lines.append(
                f"  Rider {rider.rider_id}: location ({rider.x}, {rider.y}) | "
                f"status: {rider.state_name()} | "
                f"assigned orders: {len(rider.active_orders())} | "
                f"order list: {order_ids}"
            )
        return "\n".join(lines)

    def render_orders(self):
        """Return a table with details of every order."""
        orders = self.system.order_manager.orders
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Distance':>9} {'Taken':>6} {'Rider':>6} {'Status':>11}"
        )
        lines = [header, "-" * len(header)]
        for order in orders:
            taken = "-" if order.time_taken is None else str(order.time_taken)
            rider = "-" if order.rider_id is None else str(order.rider_id)
            lines.append(
                f"{order.id:>4} {order.start_time:>6} "
                f"{str((order.restaurant_x, order.restaurant_y)):>12} "
                f"{str((order.customer_x, order.customer_y)):>12} "
                f"{order.distance:>9.1f} {taken:>6} {rider:>6} "
                f"{order.status:>11}"
            )
        return "\n".join(lines)

    def render_rider_log(self):
        """Return every recorded status change of every rider, in time order."""
        entries = []
        for rider in self.system.riders:
            entries.extend(rider.details)
        if not entries:
            return "No rider events recorded."
        entries.sort(key=lambda e: (e["tick"], e["rider_id"]))
        lines = []
        for entry in entries:
            order = "-" if entry["order_id"] is None else entry["order_id"]
            lines.append(
                f"[tick {entry['tick']}] Rider {entry['rider_id']} | "
                f"{entry['event']} | order {order} | "
                f"location ({entry['x']}, {entry['y']}) | "
                f"state {STATE_NAMES.get(entry['state'], '?')}"
            )
        return "\n".join(lines)

    def render_map(self, route=None):
        """Return an ASCII map of streets, orders, riders and an optional route.

        Each grid line (multiple of 100) is drawn with '#'; block interiors are
        '.'. Canvas indices are doubled so that 8 cells map onto a 17x17
        character canvas whose even indices are the grid lines.

        Symbols: 'R' rider, 'S' restaurant, 'C' customer, '.' empty,
        '#' street, '*' planned route.

        Args:
            route: Optional list of ``(x, y)`` waypoints to overlay.

        Returns:
            str: The rendered map with a legend.
        """
        cells = config.GRID_CELLS
        size = 2 * cells + 1
        canvas = [["." for _ in range(size)] for _ in range(size)]
        for line in range(cells + 1):
            index = 2 * line
            for k in range(size):
                canvas[index][k] = "#"
                canvas[k][index] = "#"

        if route:
            for start, end in zip(route, route[1:]):
                for x, y in _segment_points(start, end):
                    row, col = self._to_canvas(x, y)
                    if canvas[row][col] == "#":
                        canvas[row][col] = "*"

        for order in self.system.order_manager.active_orders():
            row, col = self._to_canvas(order.restaurant_x, order.restaurant_y)
            canvas[row][col] = "S"
            row, col = self._to_canvas(order.customer_x, order.customer_y)
            canvas[row][col] = "C"

        for rider in self.system.riders:
            row, col = self._to_canvas(rider.x, rider.y)
            canvas[row][col] = "R"

        lines = [" ".join(row) for row in canvas]
        lines.append("Legend: R=Rider S=Restaurant C=Customer "
                     ". =empty # =street *=route")
        return "\n".join(lines)

    @staticmethod
    def _to_canvas(x, y):
        """Convert a map coordinate to ``(row, col)`` canvas indices."""
        size = config.CELL_SIZE
        col = (x * 2 + size // 2) // size
        row = (y * 2 + size // 2) // size
        limit = 2 * config.GRID_CELLS
        return min(max(row, 0), limit), min(max(col, 0), limit)
