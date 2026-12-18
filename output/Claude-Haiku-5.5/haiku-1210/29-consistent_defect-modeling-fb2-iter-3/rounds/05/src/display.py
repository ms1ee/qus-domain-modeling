"""Display manager: status text, tables and the ASCII map.

The map is a 16x16 character grid covering the 800x800 coordinate system.
Each character represents 50 x 50 units. Symbols:

* ``R`` rider, ``S`` restaurant, ``C`` customer
* ``#`` street (grid line), ``.`` empty space
* ``*`` route of the assigned rider
"""

from rider import STATE_NAMES


class DisplayManager:
    """Renders system state as plain text for the command line.

    Attributes:
        map_size: Side length of the coordinate system (800).
    """

    MAP_CHARS = 16
    CELL_STEP = 50
    STREET_STEP = 100

    def __init__(self, map_size=800):
        """Create a display manager.

        Args:
            map_size: Side length of the coordinate system.
        """
        self.map_size = map_size

    # ------------------------------------------------------------------
    # Text reports
    # ------------------------------------------------------------------
    def render_status(self, system):
        """Return a snapshot of funds, riders and their active orders.

        Args:
            system: A :class:`system.SystemManager` instance.

        Returns:
            Multi-line string.
        """
        lines = [
            f"System funds : {system.funds}",
            f"Current tick : {system.current_tick}",
            f"Riders       : {len(system.riders)}",
        ]
        if not system.riders:
            lines.append("  No riders recruited yet.")
        for rider in system.riders:
            active = rider.active_orders()
            order_text = ", ".join(f"#{o.id}" for o in active) or "none"
            lines.append(
                f"  Rider {rider.rider_id}: location ({rider.x}, {rider.y}), "
                f"status {STATE_NAMES[rider.state]}, "
                f"active orders {len(active)} [{order_text}]"
            )
        return "\n".join(lines)

    def render_orders(self, orders):
        """Return a table with the details of every order.

        Args:
            orders: Iterable of :class:`order_model.Order`.

        Returns:
            Multi-line string.
        """
        orders = list(orders)
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Distance':>9} {'Time':>6} {'Rider':>6} {'Status':>11}"
        )
        lines = [header, "-" * len(header)]
        for order in orders:
            rider = "-" if order.rider_id is None else str(order.rider_id)
            lines.append(
                f"{order.id:>4} {order.start_time:>6} "
                f"{str(order.res_pos):>12} {str(order.cus_pos):>12} "
                f"{order.distance:>9.1f} {order.time_taken:>6} "
                f"{rider:>6} {order.status:>11}"
            )
        return "\n".join(lines)

    def render_rider_log(self, riders):
        """Return the recorded status-change history for every rider.

        Args:
            riders: Iterable of :class:`rider.Rider`.

        Returns:
            Multi-line string.
        """
        riders = list(riders)
        if not riders:
            return "No riders recruited yet."
        lines = []
        for rider in riders:
            lines.append(f"Rider {rider.rider_id} (speed {rider.speed}):")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_text = "-" if entry["order_id"] is None else str(entry["order_id"])
                lines.append(
                    f"  tick {entry['tick']:>4} | {entry['event']:<22} | "
                    f"order {order_text:>3} | ({entry['x']}, {entry['y']}) | "
                    f"{STATE_NAMES[entry['state']]}"
                )
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # ASCII map
    # ------------------------------------------------------------------
    def render_map(self, riders, orders=(), route=None, start=None):
        """Render the 16x16 ASCII map.

        Args:
            riders: Riders to draw as ``R``.
            orders: Orders whose restaurant (``S``) and customer (``C``)
                points are drawn; completed orders are skipped.
            route: Optional list of waypoints drawn as ``*``.
            start: Starting point of ``route``.

        Returns:
            Multi-line string containing the map and a legend.
        """
        size = self.MAP_CHARS
        grid = [["." for _ in range(size)] for _ in range(size)]
        for row in range(size):
            for col in range(size):
                px = col * self.CELL_STEP
                py = row * self.CELL_STEP
                if px % self.STREET_STEP == 0 or py % self.STREET_STEP == 0:
                    grid[row][col] = "#"
        if route:
            previous = start if start is not None else route[0]
            for waypoint in route:
                self._draw_segment(grid, previous, waypoint)
                previous = waypoint
        for order in orders:
            if order.status == "completed":
                continue
            self._put(grid, order.res_pos, "S")
            self._put(grid, order.cus_pos, "C")
        for rider in riders:
            self._put(grid, (rider.x, rider.y), "R")

        lines = ["Map (each character = 50 units; origin top-left):"]
        for row in range(size):
            label = f"{row * self.CELL_STEP:>4} "
            lines.append(label + "".join(grid[row]))
        lines.append("Legend: R=rider S=restaurant C=customer "
                     "#=street .=empty *=route")
        return "\n".join(lines)

    def _put(self, grid, point, symbol):
        """Place ``symbol`` in the grid cell containing ``point``."""
        col = min(max(int(point[0]) // self.CELL_STEP, 0), self.MAP_CHARS - 1)
        row = min(max(int(point[1]) // self.CELL_STEP, 0), self.MAP_CHARS - 1)
        grid[row][col] = symbol

    def _draw_segment(self, grid, start, end):
        """Draw a straight route segment with ``*`` characters."""
        sx, sy = start
        ex, ey = end
        length = abs(ex - sx) + abs(ey - sy)
        if length == 0:
            return
        step_x = (ex > sx) - (ex < sx)
        step_y = (ey > sy) - (ey < sy)
        for distance in range(0, length + 1, 10):
            if sx != ex:
                px = sx + step_x * distance
                py = sy
            else:
                px = sx
                py = sy + step_y * distance
            col = min(max(px // self.CELL_STEP, 0), self.MAP_CHARS - 1)
            row = min(max(py // self.CELL_STEP, 0), self.MAP_CHARS - 1)
            if grid[row][col] in ("#", "."):
                grid[row][col] = "*"
