"""Status display and ASCII map visualization."""

from grid_map import GridMap
from rider import STATE_NAMES


class DisplayManager:
    """Renders the ASCII map, status snapshot, order table and rider logs.

    The map is drawn at half-cell resolution so that cell centers, streets
    and intersections are all distinguishable. Streets lie on even indices.

    Attributes:
        map_symbols (dict[str, str]): Symbols used on the map.
        grid_map (GridMap): Map geometry.
    """

    def __init__(self, grid_map=None):
        """Create a display manager.

        Args:
            grid_map (GridMap, optional): Map geometry to render.
        """
        self.grid_map = grid_map if grid_map is not None else GridMap()
        self.map_symbols = {
            "rider": "R",
            "restaurant": "S",
            "customer": "C",
            "empty": ".",
            "street": "#",
            "route": "*",
        }
        self.scale = self.grid_map.cell_size // 2
        self.canvas_size = self.grid_map.map_size // self.scale + 1

    def _index(self, value):
        """Convert a coordinate to a canvas index.

        Args:
            value (int): Coordinate in map units.

        Returns:
            int: Clamped canvas index.
        """
        index = int(round(value / self.scale))
        return max(0, min(index, self.canvas_size - 1))

    def _cell(self, point):
        """Convert an (x, y) point to a (column, row) canvas cell.

        Args:
            point (tuple[int, int]): Map coordinates.

        Returns:
            tuple[int, int]: (column, row) indices.
        """
        return self._index(point[0]), self._index(point[1])

    def _background(self, row, col):
        """Return the base symbol for a canvas cell.

        Args:
            row (int): Row index.
            col (int): Column index.

        Returns:
            str: Street or empty symbol.
        """
        if row % 2 == 0 or col % 2 == 0:
            return self.map_symbols["street"]
        return self.map_symbols["empty"]

    def _segment(self, start, end):
        """Return canvas cells on the straight line between two points.

        Args:
            start (tuple[int, int]): Start point in map units.
            end (tuple[int, int]): End point in map units.

        Returns:
            list[tuple[int, int]]: (column, row) cells along the segment.
        """
        ax, ay = self._cell(start)
        bx, by = self._cell(end)
        steps = max(abs(bx - ax), abs(by - ay))
        if steps == 0:
            return [(ax, ay)]
        return [
            (ax + round((bx - ax) * i / steps), ay + round((by - ay) * i / steps))
            for i in range(steps + 1)
        ]

    def render_map(self, riders, orders=(), route=()):
        """Render the ASCII map with riders, orders and an optional route.

        Args:
            riders (list[Rider]): Riders to mark with 'R'.
            orders (iterable[Order]): Orders whose restaurant ('S') and
                customer ('C') locations are marked.
            route (list[tuple[int, int]]): Ordered positions to connect with
                line segments.

        Returns:
            str: Multi-line map with a legend.
        """
        size = self.canvas_size
        canvas = [
            [self._background(row, col) for col in range(size)]
            for row in range(size)
        ]

        route_cells = []
        if len(route) == 1:
            route_cells.append(self._cell(route[0]))
        for start, end in zip(route, route[1:]):
            route_cells.extend(self._segment(start, end))
        for col, row in route_cells:
            if canvas[row][col] in (self.map_symbols["street"], self.map_symbols["empty"]):
                canvas[row][col] = self.map_symbols["route"]

        for order in orders:
            col, row = self._cell((order.restaurant_x, order.restaurant_y))
            canvas[row][col] = self.map_symbols["restaurant"]
            col, row = self._cell((order.customer_x, order.customer_y))
            canvas[row][col] = self.map_symbols["customer"]

        for rider in riders:
            col, row = self._cell((rider.x, rider.y))
            canvas[row][col] = self.map_symbols["rider"]

        lines = [" ".join(row) for row in canvas]
        legend = (
            "Legend: R rider, S restaurant, C customer, "
            "# street, . empty cell, * route"
        )
        return "\n".join(lines + [legend])

    def render_status(self, funds, riders, pending_count):
        """Render the system status snapshot.

        Args:
            funds (int): Current system funds.
            riders (list[Rider]): All riders.
            pending_count (int): Number of orders waiting for a rider.

        Returns:
            str: Status report text.
        """
        lines = [
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
            f"Pending orders: {pending_count}",
        ]
        for rider in riders:
            order_ids = [order.id for order in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id}: position ({rider.x}, {rider.y}), "
                f"status {STATE_NAMES.get(rider.state, 'unknown')}, "
                f"orders {len(order_ids)} {order_ids}"
            )
        return "\n".join(lines)

    def render_orders(self, orders):
        """Render a table of all orders.

        Args:
            orders (list[Order]): Orders to display.

        Returns:
            str: Formatted table.
        """
        if not orders:
            return "No orders."
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Distance':>9} {'Taken':>6} {'Rider':>6} {'Status':>11}"
        )
        lines = [header, "-" * len(header)]
        for order in orders:
            rider = "-" if order.rider_id is None else str(order.rider_id)
            restaurant = f"({order.restaurant_x},{order.restaurant_y})"
            customer = f"({order.customer_x},{order.customer_y})"
            taken = str(order.time_taken) if order.status == "completed" else "-"
            lines.append(
                f"{order.id:>4} {order.start_time:>6} {restaurant:>12} "
                f"{customer:>12} {order.distance:>9.1f} {taken:>6} "
                f"{rider:>6} {order.status:>11}"
            )
        return "\n".join(lines)

    def render_rider_log(self, riders):
        """Render every recorded status change for all riders.

        Args:
            riders (list[Rider]): Riders whose logs are displayed.

        Returns:
            str: Chronological log text per rider.
        """
        if not riders:
            return "No riders."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"  t={entry['time']:<5} {entry['event']:<22} "
                    f"order={order:<5} state={STATE_NAMES.get(entry['state'], '?'):<10} "
                    f"pos=({entry['x']},{entry['y']})"
                )
        return "\n".join(lines)
