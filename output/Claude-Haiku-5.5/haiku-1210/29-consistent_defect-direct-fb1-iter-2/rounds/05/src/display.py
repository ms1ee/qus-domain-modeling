"""Status display and ASCII map visualisation."""

from path_planner import CELL_SIZE, GRID_SIZE
from rider import STATE_NAMES

STEP = 50  # map resolution: one character per 50 units


class DisplayManager:
    """Formats status reports, order tables, logs, and the ASCII map."""

    def __init__(self, grid_size=GRID_SIZE):
        """Create a display manager for a map of ``grid_size`` units."""
        self.size = grid_size
        self.count = grid_size // STEP + 1  # 17 nodes -> 16x16 cells

    def _cell(self, point):
        return int(round(point[0] / STEP)), int(round(point[1] / STEP))

    def _place(self, grid, point, symbol):
        col, row = self._cell(point)
        if 0 <= row < self.count and 0 <= col < self.count:
            grid[row][col] = symbol

    def _draw_segment(self, grid, start, end):
        """Mark a straight route segment with '*' on non-symbol cells."""
        (x1, y1), (x2, y2) = start, end
        if x1 == x2:
            values = range(min(y1, y2), max(y1, y2) + 1, STEP)
            points = [(x1, v) for v in values]
        else:
            values = range(min(x1, x2), max(x1, x2) + 1, STEP)
            points = [(v, y1) for v in values]
        for point in points:
            col, row = self._cell(point)
            if 0 <= row < self.count and 0 <= col < self.count:
                if grid[row][col] in ("#", "."):
                    grid[row][col] = "*"

    def render_map(self, riders=(), orders=(), route=None):
        """Render the ASCII map.

        Symbols: 'R' rider, 'S' restaurant, 'C' customer, '#' street,
        '.' empty space, '*' route line.

        Args:
            riders: Riders to plot.
            orders: Orders whose restaurant and customer markers are plotted
                (completed orders are skipped).
            route: Optional list of waypoints drawn as a connected line.

        Returns:
            The map as a multi-line string.
        """
        n = self.count
        grid = [["." for _ in range(n)] for _ in range(n)]
        for row in range(n):
            for col in range(n):
                x, y = col * STEP, row * STEP
                if x % CELL_SIZE == 0 or y % CELL_SIZE == 0:
                    grid[row][col] = "#"
        if route:
            for start, end in zip(route, route[1:]):
                self._draw_segment(grid, start, end)
        for order in orders:
            if order.status == "completed":
                continue
            self._place(grid, order.res_pos, "S")
            self._place(grid, order.cus_pos, "C")
        for rider in riders:
            self._place(grid, rider.position(), "R")

        header = "     " + " ".join(
            str((col * STEP) // 100) if col % 2 == 0 else " "
            for col in range(n))
        lines = [header]
        for row in range(n):
            y = row * STEP
            label = f"{y:>4} " if y % CELL_SIZE == 0 else "     "
            lines.append(label + " ".join(grid[row]))
        lines.append("Legend: R rider  S restaurant  C customer  "
                     "# street  * route  . empty")
        lines.append("Axis labels: x in hundreds across top, y in units at left.")
        return "\n".join(lines)

    def format_status(self, funds, riders, tick, pending_count):
        """Return a snapshot of funds, riders, and their order lists."""
        lines = [
            f"Tick: {tick}",
            f"System funds: {funds}",
            f"Riders: {len(riders)}    Pending orders: {pending_count}",
        ]
        for rider in riders:
            active = len(rider.active_orders())
            lines.append(
                f"Rider #{rider.rider_id}: location ({rider.x}, {rider.y}), "
                f"status {STATE_NAMES.get(rider.state, rider.state)}, "
                f"speed {rider.speed}, active orders {active}")
            if not rider.orders:
                lines.append("    (no orders)")
            for order in rider.orders:
                lines.append(
                    f"    order #{order.id}: {order.status}  "
                    f"restaurant {order.res_pos} -> customer {order.cus_pos}")
        return "\n".join(lines)

    def format_orders(self, orders):
        """Return a table of all orders with timing and distance details."""
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} | {'Start':>6} | {'Restaurant':>12} | "
                  f"{'Customer':>12} | {'Dist':>5} | {'Time':>5} | "
                  f"{'Rider':>5} | {'Status':<10} | {'Eff':>6}")
        lines = [header, "-" * len(header)]
        for order in orders:
            time_taken = "-" if order.time_taken is None else order.time_taken
            rider = "-" if order.rider_id is None else order.rider_id
            eff = "-" if order.efficiency is None else order.efficiency
            lines.append(
                f"{order.id:>4} | {order.start_time:>6} | "
                f"{str(order.res_pos):>12} | {str(order.cus_pos):>12} | "
                f"{order.distance:>5} | {str(time_taken):>5} | "
                f"{str(rider):>5} | {order.status:<10} | {str(eff):>6}")
        return "\n".join(lines)

    def format_rider_logs(self, riders):
        """Return every recorded status change for all riders."""
        if not riders:
            return "No riders."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} history:")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else \
                    f"#{entry['order_id']}"
                lines.append(
                    f"  tick {entry['tick']:>5}  {entry['event']:<22} "
                    f"order {order:<5} at ({entry['x']}, {entry['y']}) "
                    f"state {STATE_NAMES.get(entry['state'], entry['state'])}")
        return "\n".join(lines)
