"""Status display and ASCII map rendering."""

import math

import config
from path_planner import PathPlanner
from rider import STATE_NAMES


class DisplayManager:
    """Formats status tables, logs and the ASCII street map.

    Map legend:
        +      intersection (grid node)
        - |    street segments
        R      restaurant
        C      customer
        *      planned route
        0-9    rider (last digit of rider id)

    Canvas coordinates: each canvas character spans 50 units. The map is
    drawn with y increasing upward and x increasing to the right.
    """

    EMPTY = " "
    NODE = "+"
    H_ROAD = "-"
    V_ROAD = "|"
    ROUTE = "*"
    RESTAURANT = "R"
    CUSTOMER = "C"
    HALF = config.CELL_SIZE // 2
    CANVAS_SIZE = 2 * config.GRID_SIZE + 1

    def _to_canvas(self, x, y):
        """Convert map coordinates to (row, col) canvas indices."""
        col = min(max(x, 0) // self.HALF, self.CANVAS_SIZE - 1)
        row = min(max(config.MAP_SIZE - y, 0) // self.HALF, self.CANVAS_SIZE - 1)
        return row, col

    def render_map(self, riders=(), orders=(), route=None):
        """Render the 8x8 grid map as text.

        Args:
            riders: Riders to draw at their current positions.
            orders: Orders whose restaurant and customer should be marked.
            route: Optional list of (x, y) intersections to highlight as a
                connected line segment graph.

        Returns:
            str: Multi-line map text.
        """
        size = self.CANVAS_SIZE
        canvas = [[self.EMPTY] * size for _ in range(size)]
        nodes = config.NODES_PER_SIDE
        grid = config.GRID_SIZE
        cell = config.CELL_SIZE

        for gy in range(nodes):
            for gx in range(nodes):
                row, col = self._to_canvas(gx * cell, gy * cell)
                canvas[row][col] = self.NODE
                if gx < grid:
                    row_h, col_h = self._to_canvas(gx * cell + self.HALF, gy * cell)
                    canvas[row_h][col_h] = self.H_ROAD
                if gy < grid:
                    row_v, col_v = self._to_canvas(gx * cell, gy * cell + self.HALF)
                    canvas[row_v][col_v] = self.V_ROAD

        if route:
            points = list(route)
            for index, point in enumerate(points):
                row, col = self._to_canvas(*point)
                canvas[row][col] = self.ROUTE
                if index + 1 < len(points):
                    nxt = points[index + 1]
                    mid_row, mid_col = self._to_canvas(
                        (point[0] + nxt[0]) // 2, (point[1] + nxt[1]) // 2)
                    canvas[mid_row][mid_col] = self.ROUTE

        for order in orders:
            if order.status in ("completed", "rejected"):
                continue
            row, col = self._to_canvas(*order.res_pos)
            canvas[row][col] = self.RESTAURANT
            row, col = self._to_canvas(*order.cus_pos)
            canvas[row][col] = self.CUSTOMER

        for rider in riders:
            row, col = self._to_canvas(rider.x, rider.y)
            canvas[row][col] = str(rider.rider_id % 10)

        lines = []
        for index, row_chars in enumerate(canvas):
            y_value = config.MAP_SIZE - index * self.HALF
            label = f"{y_value:>4} " if index % 2 == 0 else "     "
            lines.append(label + "".join(row_chars))
        lines.append("     x: 0 (left) .. 800 (right); y: 0 (bottom) .. 800 (top)")
        lines.append("     Legend: + intersection  - | street  R restaurant  "
                     "C customer  * route  0-9 riders")
        return "\n".join(lines)

    @staticmethod
    def estimate_ticks(points, speed):
        """Estimate ticks to traverse consecutive points at ``speed``.

        Args:
            points: Ordered list of (x, y) intersections.
            speed: Rider speed in units per tick.

        Returns:
            tuple: (total_distance, estimated_ticks).
        """
        total = 0
        ticks = 0
        speed = max(int(speed), 1)
        for a, b in zip(points, points[1:]):
            length = abs(a[0] - b[0]) + abs(a[1] - b[1])
            total += length
            ticks += math.ceil(length / speed)
        return total, ticks

    def format_route_summary(self, points, speed, rider_id):
        """Return a one-line description of a planned route.

        Args:
            points: Route points including the starting point.
            speed: Rider speed.
            rider_id: Assigned rider identifier.

        Returns:
            str: Summary text.
        """
        total, ticks = self.estimate_ticks(points, speed)
        segments = max(len(points) - 1, 0)
        return (f"Planned route for rider #{rider_id}: {segments} street segments, "
                f"distance {total} units, speed {speed} units/tick, "
                f"estimated time {ticks} ticks.")

    def format_status(self, funds, tick, riders):
        """Return the system status snapshot text.

        Args:
            funds: Current system funds.
            tick: Current simulated tick.
            riders: Riders to list.

        Returns:
            str: Multi-line status text.
        """
        lines = [f"Tick: {tick}", f"System funds: {funds}", f"Riders: {len(riders)}"]
        for rider in riders:
            order_ids = ", ".join(f"#{order.id}" for order in rider.orders) or "none"
            lines.append(
                f"  Rider #{rider.rider_id:<3} pos ({rider.x:>3},{rider.y:>3})  "
                f"{STATE_NAMES.get(rider.state, 'unknown'):<11} "
                f"speed {rider.speed:<3} orders {len(rider.orders)} [{order_ids}]")
        return "\n".join(lines)

    def format_orders(self, orders):
        """Return a table of all orders with timing and assignment details.

        Args:
            orders: Iterable of Order objects.

        Returns:
            str: Multi-line table text.
        """
        orders = list(orders)
        if not orders:
            return "No orders yet."
        lines = []
        for order in orders:
            duration = "-" if order.duration is None else f"{order.duration} ticks"
            rider = "-" if order.rider_id is None else f"#{order.rider_id}"
            lines.append(
                f"Order #{order.id:<4} start t={order.start_time:<5} "
                f"restaurant {order.res_pos} customer {order.cus_pos} "
                f"distance {order.distance:<5} time {duration:<10} "
                f"rider {rider:<5} status {order.status}")
        return "\n".join(lines)

    def format_rider_log(self, riders):
        """Return every recorded status change for all riders in time order.

        Args:
            riders: Iterable of Rider objects.

        Returns:
            str: Multi-line log text.
        """
        entries = []
        for rider in riders:
            entries.extend(rider.log)
        if not entries:
            return "No rider activity recorded."
        entries.sort(key=lambda item: (item["time"], item["rider_id"]))
        lines = []
        for entry in entries:
            order_text = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
            lines.append(
                f"t={entry['time']:>5}  rider #{entry['rider_id']:<3} "
                f"{entry['event']:<20} order {order_text:<6} "
                f"pos ({entry['x']:>3},{entry['y']:>3}) "
                f"state {STATE_NAMES.get(entry['state'], 'unknown')}")
        return "\n".join(lines)
