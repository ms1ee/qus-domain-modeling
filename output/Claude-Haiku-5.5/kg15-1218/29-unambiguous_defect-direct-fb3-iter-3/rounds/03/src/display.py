"""Status display and ASCII map visualisation."""

import math

import config
from path_planner import PathPlanner

SCALE = 50  # map units per character on the ASCII canvas


class DisplayManager:
    """Builds text output for the status, orders, logs and map views.

    The ASCII canvas has one character per 50 units.  Intersections fall on
    even row/column indices, cell centres on odd ones.
    """

    SYMBOLS = {
        "intersection": "+",
        "h_street": "-",
        "v_street": "|",
        "block": ".",
        "restaurant": "R",
        "customer": "C",
        "rider": "@",
        "route": "*",
    }

    # ------------------------------------------------------------------
    # Map
    # ------------------------------------------------------------------
    @staticmethod
    def _sample_segment(start, end, step=SCALE):
        """Return points sampled every ``step`` units along an axis-aligned segment."""
        x0, y0 = start
        x1, y1 = end
        distance = abs(x1 - x0) + abs(y1 - y0)
        count = max(1, distance // step)
        points = []
        for k in range(count + 1):
            points.append((x0 + (x1 - x0) * k // count, y0 + (y1 - y0) * k // count))
        return points

    def render_map(self, riders=(), orders=(), route=None):
        """Render the 8x8 grid as an ASCII map.

        Args:
            riders: Iterable of Rider objects to show as ``@``.
            orders: Iterable of active Order objects; their restaurants (``R``)
                and customers (``C``) are shown.
            route: Optional list of route points drawn as ``*``.

        Returns:
            Multi-line string.
        """
        cells = config.MAP_SIZE // SCALE
        size = cells + 1
        canvas = []
        for row in range(size):
            line = []
            for col in range(size):
                street_row = row % 2 == 0
                street_col = col % 2 == 0
                if street_row and street_col:
                    line.append(self.SYMBOLS["intersection"])
                elif street_row:
                    line.append(self.SYMBOLS["h_street"])
                elif street_col:
                    line.append(self.SYMBOLS["v_street"])
                else:
                    line.append(self.SYMBOLS["block"])
            canvas.append(line)

        def plot(point, symbol):
            col = min(max(point[0] // SCALE, 0), cells)
            row = cells - min(max(point[1] // SCALE, 0), cells)
            canvas[row][col] = symbol

        if route:
            for start, end in zip(route, route[1:]):
                for point in self._sample_segment(start, end):
                    plot(point, self.SYMBOLS["route"])
            if len(route) == 1:
                plot(route[0], self.SYMBOLS["route"])

        for order in orders:
            if order.status == "completed":
                continue
            plot(order.restaurant, self.SYMBOLS["restaurant"])
            plot(order.customer, self.SYMBOLS["customer"])

        for rider in riders:
            plot(rider.position, self.SYMBOLS["rider"])

        lines = []
        for row in range(size):
            value = (cells - row) * SCALE
            label = f"{value:>4} " if row % 2 == 0 else "     "
            lines.append(label + " ".join(canvas[row]))
        lines.append("")
        lines.append("Legend: + intersection  -/| street  . block  R restaurant  "
                     "C customer  @ rider  * route")
        lines.append("Axes: x grows to the right (0-800), y grows upwards (0-800).")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Text views
    # ------------------------------------------------------------------
    @staticmethod
    def format_cell(point):
        """Return the grid cell index ``(col, row)`` of a point."""
        return (min(point[0] // config.CELL_SIZE, config.GRID_SIZE - 1),
                min(point[1] // config.CELL_SIZE, config.GRID_SIZE - 1))

    def format_status(self, funds, riders, orders):
        """Return the status snapshot text."""
        lines = [f"System funds: {funds}", f"Riders: {len(riders)}"]
        if not riders:
            lines.append("  (no riders recruited yet)")
        for rider in riders:
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id:<3} | pos ({rider.x}, {rider.y}) | "
                f"state: {rider.state_name:<10} | speed: {rider.speed} | "
                f"orders: {len(rider.orders)} {order_ids}"
            )
        active = [o for o in orders if o.status != "completed"]
        lines.append(f"Active orders: {len(active)}")
        return "\n".join(lines)

    def format_orders(self, orders):
        """Return a table with details for all orders."""
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} | {'start':>6} | {'restaurant':<12} | {'customer':<12} | "
                  f"{'distance':>8} | {'time':>6} | {'rider':>5} | status")
        lines = [header, "-" * len(header)]
        for order in orders:
            time_text = "-" if order.time_taken is None else str(order.time_taken)
            rider_text = "-" if order.rider_id is None else str(order.rider_id)
            lines.append(
                f"{order.id:>4} | {order.start_time:>6} | "
                f"{str(order.restaurant):<12} | {str(order.customer):<12} | "
                f"{order.distance:>8} | {time_text:>6} | {rider_text:>5} | {order.status}"
            )
        return "\n".join(lines)

    def format_rider_logs(self, riders):
        """Return every recorded status change for all riders."""
        if not riders:
            return "No riders recruited yet."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} (speed {rider.speed}):")
            for entry in rider.log:
                order_text = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"  tick {entry['tick']:>5} | {entry['event']:<20} | "
                    f"order {order_text:<5} | pos ({entry['x']}, {entry['y']}) | "
                    f"state {entry['state']}"
                )
        return "\n".join(lines)

    def format_assignment(self, order, rider, new_rider, route, length, eta):
        """Return the order acceptance summary text."""
        recruited = " (newly recruited)" if new_rider else ""
        lines = [
            f"Order #{order.id} assigned to rider #{rider.rider_id}{recruited}.",
            f"Restaurant input {order.raw_restaurant} -> grid point {order.restaurant} "
            f"(cell {self.format_cell(order.restaurant)})",
            f"Customer   input {order.raw_customer} -> grid point {order.customer} "
            f"(cell {self.format_cell(order.customer)})",
            f"Rider speed: {rider.speed} units/tick",
            f"Route length: {length} units, estimated time: {eta} tick(s)",
            "Route map:",
        ]
        return "\n".join(lines)

    @staticmethod
    def estimate_ticks(length, speed):
        """Return the number of ticks needed to cover ``length`` at ``speed``."""
        if speed <= 0:
            return 0
        return int(math.ceil(length / speed))
