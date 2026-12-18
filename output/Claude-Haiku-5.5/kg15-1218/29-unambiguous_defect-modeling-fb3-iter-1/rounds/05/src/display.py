"""Status displays and ASCII map visualisation."""

import globalvar
from grid_map import GridMap
from order_model import STATUS_ASSIGNED, STATUS_PICKED_UP
from rider import STATE_NAMES


class DisplayManager:
    """Renders the map, rider status, order table and rider logs as text.

    Map symbols:
        ``+`` street intersection, ``-`` / ``|`` street segment,
        ``*`` planned route, ``R`` restaurant, ``C`` customer,
        ``0``-``9`` rider (last digit of its id).
    """

    def __init__(self, grid_map=None):
        """Create a display manager.

        Args:
            grid_map: Optional ``GridMap``; defaults to the 800x800 map.
        """
        self.grid = grid_map or GridMap()
        self.symbol_map = {
            "empty": " ",
            "road_h": "-",
            "road_v": "|",
            "intersection": "+",
            "route": "*",
            "restaurant": "R",
            "customer": "C",
            "rider": "0-9",
        }
        self.cols_per_cell = 4
        self.rows_per_cell = 2

    def _to_cell(self, point):
        """Convert a map point to (row, col) canvas indices."""
        x, y = point
        col = int(round(x * self.cols_per_cell / self.grid.cell_size))
        row = int(round((self.grid.map_size - y) * self.rows_per_cell
                        / self.grid.cell_size))
        return row, col

    def _put(self, canvas, point, char):
        row, col = self._to_cell(point)
        if 0 <= row < len(canvas) and 0 <= col < len(canvas[0]):
            canvas[row][col] = char

    def _draw(self, canvas, a, b, char):
        """Draw an axis-aligned line between two map points."""
        r1, c1 = self._to_cell(a)
        r2, c2 = self._to_cell(b)
        if r1 == r2:
            for col in range(min(c1, c2), max(c1, c2) + 1):
                canvas[r1][col] = char
        elif c1 == c2:
            for row in range(min(r1, r2), max(r1, r2) + 1):
                canvas[row][c1] = char

    def render_map(self, route_rider=None):
        """Render the street map with riders, orders and an optional route.

        Args:
            route_rider: If given, its planned route is drawn as a connected
                line of ``*`` characters.

        Returns:
            A multi-line string containing the ASCII map and a legend.
        """
        rows = self.grid.grid_dimension * self.rows_per_cell + 1
        cols = self.grid.grid_dimension * self.cols_per_cell + 1
        canvas = [[" "] * cols for _ in range(rows)]

        nodes = self.grid.intersections()
        for node in nodes:
            for neighbour in self.grid.neighbors(node):
                if neighbour > node:
                    char = (self.symbol_map["road_h"] if neighbour[1] == node[1]
                            else self.symbol_map["road_v"])
                    self._draw(canvas, node, neighbour, char)
        for node in nodes:
            self._put(canvas, node, self.symbol_map["intersection"])

        if route_rider is not None:
            points = route_rider.route_points()
            for a, b in zip(points, points[1:]):
                self._draw(canvas, a, b, self.symbol_map["route"])
            for point in points:
                self._put(canvas, point, self.symbol_map["route"])

        for order in globalvar.get_value("orders", []):
            if order.status == STATUS_ASSIGNED:
                self._put(canvas, order.res_pos, self.symbol_map["restaurant"])
            if order.status in (STATUS_ASSIGNED, STATUS_PICKED_UP):
                self._put(canvas, order.cus_pos, self.symbol_map["customer"])

        for rider in globalvar.get_value("riders", []):
            self._put(canvas, (rider.x, rider.y), str(rider.rider_id % 10))

        header = [" "] * (cols + 4)
        for x in range(0, self.grid.map_size + 1, self.grid.cell_size):
            label = str(x)
            start = int(x * self.cols_per_cell / self.grid.cell_size)
            for offset, char in enumerate(label):
                header[start + offset] = char
        lines = ["     " + "".join(header).rstrip()]
        for index, row in enumerate(canvas):
            y = self.grid.map_size - index * (self.grid.cell_size // self.rows_per_cell)
            label = f"{y:>4} " if index % self.rows_per_cell == 0 else "     "
            lines.append(label + "".join(row).rstrip())
        lines.append("Legend: + intersection, - | street, * route, R restaurant, "
                     "C customer, 0-9 rider (id mod 10)")
        return "\n".join(lines)

    def render_status(self):
        """Return the system snapshot: funds, tick and every rider."""
        riders = globalvar.get_value("riders", [])
        lines = [
            f"Tick: {globalvar.get_value('current_tick', 0)}",
            f"Funds: {globalvar.get_value('funds', 0)}",
            f"Riders: {len(riders)}",
        ]
        for rider in riders:
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider {rider.rider_id}: position=({rider.x}, {rider.y}) "
                f"status={STATE_NAMES.get(rider.state, 'unknown')} "
                f"speed={rider.speed} orders={len(rider.orders)} {order_ids}"
            )
        if not riders:
            lines.append("  No riders on duty.")
        return "\n".join(lines)

    def render_orders(self):
        """Return a table of all orders with timing and assignment data."""
        orders = globalvar.get_value("orders", [])
        if not orders:
            return "No orders yet."
        lines = ["ID   Start  Restaurant   Customer     Dist  Taken  Rider  Status"]
        for order in orders:
            taken = order.duration if order.duration is not None else "-"
            rider = order.rider_id if order.rider_id is not None else "-"
            lines.append(
                f"{order.id:<5}{order.start_time:<7}{str(order.res_pos):<13}"
                f"{str(order.cus_pos):<13}{order.distance:<6}{str(taken):<7}"
                f"{str(rider):<7}{order.status}"
            )
        return "\n".join(lines)

    def render_rider_log(self):
        """Return every recorded status-change entry for all riders."""
        riders = globalvar.get_value("riders", [])
        lines = []
        for rider in riders:
            for entry in rider.log:
                order = entry["order_id"] if entry["order_id"] is not None else "-"
                lines.append(
                    f"t={entry['time']:<5} rider={rider.rider_id:<3} "
                    f"event={entry['event']:<20} order={order!s:<5} "
                    f"pos=({entry['x']}, {entry['y']}) "
                    f"state={STATE_NAMES.get(entry['state'], 'unknown')}"
                )
        return "\n".join(lines) if lines else "No rider events recorded."
