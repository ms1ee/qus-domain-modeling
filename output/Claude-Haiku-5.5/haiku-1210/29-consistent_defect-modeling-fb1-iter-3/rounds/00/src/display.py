"""Status display and ASCII map rendering."""

from grid_map import MAP_SIZE
from rider import STATE_NAMES

SCALE = 50
MAP_CELLS = MAP_SIZE // SCALE + 1  # 17 characters per side


class DisplayManager:
    """Formats system status, order tables, rider logs and the ASCII map.

    Attributes:
        system (SystemManager): Source of riders, orders and funds.
        map_grid_size (int): Side length of the ASCII map in characters.
    """

    def __init__(self, system):
        """Create a display manager bound to a system.

        Args:
            system: SystemManager instance to read data from.
        """
        self.system = system
        self.map_grid_size = MAP_CELLS

    def _to_cell(self, x, y):
        """Convert map coordinates into (row, col) character indices."""
        last = self.map_grid_size - 1
        col = min(max(int(x) // SCALE, 0), last)
        row = min(max(int(y) // SCALE, 0), last)
        return row, col

    def render_map(self, riders=None, orders=None, routes=None):
        """Render the street map with riders, orders and optional routes.

        Symbols: 'R' rider, 'S' restaurant, 'C' customer, '.' empty space,
        '#' street, '*' planned route.

        Args:
            riders: Riders to draw; defaults to all system riders.
            orders: Orders whose endpoints are drawn; defaults to active orders.
            routes: Optional list of polylines (lists of (x, y) points).

        Returns:
            str: Multi-line map text.
        """
        n = self.map_grid_size
        grid = [["." for _ in range(n)] for _ in range(n)]
        for k in range(MAP_SIZE // 100 + 1):
            line = 2 * k
            for c in range(n):
                grid[line][c] = "#"
            for r in range(n):
                grid[r][line] = "#"

        for polyline in routes or []:
            for a, b in zip(polyline, polyline[1:]):
                dx, dy = b[0] - a[0], b[1] - a[1]
                length = abs(dx) + abs(dy)
                sx = (dx > 0) - (dx < 0)
                sy = (dy > 0) - (dy < 0)
                for d in range(0, length + 1, SCALE):
                    x = a[0] + sx * min(d, abs(dx))
                    y = a[1] + sy * min(d, abs(dy))
                    row, col = self._to_cell(x, y)
                    if grid[row][col] in (".", "#"):
                        grid[row][col] = "*"
                row, col = self._to_cell(b[0], b[1])
                if grid[row][col] in (".", "#"):
                    grid[row][col] = "*"

        if orders is None:
            orders = self.system.order_manager.active_orders()
        for order in orders:
            row, col = self._to_cell(order.restaurant_x, order.restaurant_y)
            grid[row][col] = "S"
            row, col = self._to_cell(order.customer_x, order.customer_y)
            grid[row][col] = "C"

        if riders is None:
            riders = self.system.riders
        for rider in riders:
            row, col = self._to_cell(rider.x, rider.y)
            grid[row][col] = "R"

        lines = [" ".join(row) for row in grid]
        lines.append("Legend: R rider  S restaurant  C customer  "
                     "# street  * route  . empty")
        return "\n".join(lines)

    def format_status(self):
        """Return a snapshot of funds, riders and their assigned orders."""
        s = self.system
        lines = [
            f"System funds: {s.funds}",
            f"Current tick: {s.current_tick}",
            f"Rider count: {len(s.riders)}",
            f"Pending orders: {s.pending_order_count()}",
        ]
        if not s.riders:
            lines.append("No riders on duty.")
        for rider in s.riders:
            lines.append(
                f"Rider #{rider.rider_id} | location ({rider.x}, {rider.y}) | "
                f"state: {STATE_NAMES[rider.state]} | speed: {rider.speed} | "
                f"assigned orders: {len(rider.orders)} | "
                f"active: {rider.active_order_count()}")
            for order in rider.active_orders():
                lines.append(
                    f"    - Order #{order.id} [{order.status}] "
                    f"restaurant {order.restaurant} -> customer {order.customer}")
        return "\n".join(lines)

    def format_orders(self):
        """Return a table with details for every order."""
        orders = self.system.order_manager.orders
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Distance':>9} {'Time':>6} {'Rider':>6} {'Status':<12}")
        lines = [header, "-" * len(header)]
        for o in orders:
            time_taken = "-" if o.time_taken is None else str(o.time_taken)
            rider = "-" if o.rider_id is None else f"#{o.rider_id}"
            lines.append(
                f"{o.id:>4} {o.start_time:>6} {str(o.restaurant):>12} "
                f"{str(o.customer):>12} {o.distance:>9.2f} {time_taken:>6} "
                f"{rider:>6} {o.status:<12}")
        return "\n".join(lines)

    def format_rider_log(self):
        """Return every recorded status change for all riders."""
        riders = self.system.riders
        if not riders:
            return "No riders on duty."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"  tick {entry['tick']:>5} | {entry['event']:<22} | "
                    f"order {order:<5} | ({entry['x']}, {entry['y']}) | "
                    f"{STATE_NAMES.get(entry['state'], '?')}")
        return "\n".join(lines)
