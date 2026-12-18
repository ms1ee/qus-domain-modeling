"""Status displays and ASCII map visualisation."""

from location import GRID_DIMENSION, grid_index
from order_model import STATUS_COMPLETED


class DisplayManager:
    """Renders the map, status snapshots, order tables and rider logs.

    Attributes:
        symbol_rider: Character for riders ('R').
        symbol_restaurant: Character for restaurants ('S').
        symbol_customer: Character for customers ('C').
        symbol_empty: Character for empty cells ('.').
        symbol_street: Character for streets ('#').
        symbol_route: Character for planned route segments ('*').
        grid_dimension: Number of cells per axis.
    """

    def __init__(self, grid_dimension=GRID_DIMENSION):
        """Create a display manager with the standard symbols.

        Args:
            grid_dimension: Number of grid cells per side.
        """
        self.symbol_rider = "R"
        self.symbol_restaurant = "S"
        self.symbol_customer = "C"
        self.symbol_empty = "."
        self.symbol_street = "#"
        self.symbol_route = "*"
        self.grid_dimension = grid_dimension

    def _canvas_pos(self, gx, gy):
        """Return the canvas ``(row, col)`` of grid cell ``(gx, gy)``.

        Higher y values are drawn toward the top of the map.
        """
        row = 2 * (self.grid_dimension - 1 - gy)
        col = 2 * gx
        return row, col

    def _draw_route_segment(self, canvas, start_cell, end_cell):
        """Draw a route between two grid cells along streets.

        Args:
            canvas: 2D list of characters.
            start_cell: Tuple ``(gx, gy)``.
            end_cell: Tuple ``(gx, gy)``.
        """
        gx, gy = start_cell
        tx, ty = end_cell
        while (gx, gy) != (tx, ty):
            ngx, ngy = gx, gy
            if gx != tx:
                ngx = gx + 1 if tx > gx else gx - 1
            else:
                ngy = gy + 1 if ty > gy else gy - 1
            r1, c1 = self._canvas_pos(gx, gy)
            r2, c2 = self._canvas_pos(ngx, ngy)
            canvas[(r1 + r2) // 2][(c1 + c2) // 2] = self.symbol_route
            gx, gy = ngx, ngy

    def render_map(self, riders=None, orders=None, route_points=None,
                   route_start=None):
        """Render the 8x8 grid with riders, restaurants, customers and routes.

        Args:
            riders: Iterable of Rider objects to show.
            orders: Iterable of Order objects; only active orders are shown.
            route_points: Optional list of ``(x, y)`` waypoints to draw.
            route_start: Optional ``(x, y)`` where the route begins.

        Returns:
            Multi-line string containing the map.
        """
        dim = self.grid_dimension
        size = 2 * dim - 1
        canvas = [[" "] * size for _ in range(size)]

        for gy in range(dim):
            for gx in range(dim):
                r, c = self._canvas_pos(gx, gy)
                canvas[r][c] = self.symbol_empty
                if gx + 1 < dim:
                    canvas[r][c + 1] = self.symbol_street
                if gy + 1 < dim:
                    r_up, _ = self._canvas_pos(gx, gy + 1)
                    canvas[(r + r_up) // 2][c] = self.symbol_street

        if route_points:
            points = list(route_points)
            if route_start is not None:
                points = [route_start] + points
            for a, b in zip(points, points[1:]):
                self._draw_route_segment(
                    canvas,
                    (grid_index(a[0]), grid_index(a[1])),
                    (grid_index(b[0]), grid_index(b[1])),
                )

        for order in orders or []:
            if order.status == STATUS_COMPLETED:
                continue
            r, c = self._canvas_pos(order.customer.grid_x,
                                    order.customer.grid_y)
            canvas[r][c] = self.symbol_customer
            r, c = self._canvas_pos(order.restaurant.grid_x,
                                    order.restaurant.grid_y)
            canvas[r][c] = self.symbol_restaurant

        for rider in riders or []:
            r, c = self._canvas_pos(grid_index(rider.x), grid_index(rider.y))
            canvas[r][c] = self.symbol_rider

        lines = ["    " + "".join(
            str(c // 2) if c % 2 == 0 else " " for c in range(size))]
        for row_index, row in enumerate(canvas):
            if row_index % 2 == 0:
                gy = dim - 1 - row_index // 2
                prefix = f"{gy} | "
            else:
                prefix = "    "
            lines.append(prefix + "".join(row))
        lines.append("")
        lines.append(
            f"Legend: {self.symbol_rider}=Rider {self.symbol_restaurant}="
            f"Restaurant {self.symbol_customer}=Customer "
            f"{self.symbol_empty}=Empty {self.symbol_street}=Street "
            f"{self.symbol_route}=Route   (x: columns, y: rows, top=high y)")
        return "\n".join(lines)

    def render_status(self, system):
        """Render a snapshot of funds, time, riders and their orders.

        Args:
            system: SystemManager instance (duck-typed).

        Returns:
            Multi-line status string.
        """
        lines = [
            f"Simulated time : {system.simulated_time} tick(s)",
            f"System funds   : {system.funds}",
            f"Rider count    : {len(system.riders)}",
        ]
        for rider in system.riders:
            order_text = ", ".join(
                f"#{order.id}({order.status})" for order in rider.orders
                if order.status != STATUS_COMPLETED) or "none"
            lines.append(
                f"  Rider #{rider.rider_id}: state={rider.state_name} "
                f"pos=({rider.x}, {rider.y}) speed={rider.speed} "
                f"orders={order_text}")
        pending = len(system.order_manager.pending)
        lines.append(f"Pending orders: {pending}")
        return "\n".join(lines)

    def render_orders(self, orders):
        """Render a table with the details of every order.

        Args:
            orders: Iterable of Order objects.

        Returns:
            Multi-line table string.
        """
        orders = list(orders)
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>14} "
                  f"{'Customer':>14} {'Distance':>9} {'Taken':>6} "
                  f"{'Rider':>6} {'Status':<12}")
        lines = [header, "-" * len(header)]
        for order in orders:
            restaurant = f"({order.restaurant.x},{order.restaurant.y})"
            customer = f"({order.customer.x},{order.customer.y})"
            taken = "-" if order.time_taken is None else str(order.time_taken)
            rider = "-" if order.rider_id is None else f"#{order.rider_id}"
            lines.append(
                f"{order.id:>4} {order.start_time:>6} {restaurant:>14} "
                f"{customer:>14} {order.distance:>9.1f} {taken:>6} "
                f"{rider:>6} {order.status:<12}")
        return "\n".join(lines)

    def render_rider_logs(self, riders):
        """Render every recorded status change for all riders.

        Args:
            riders: Iterable of Rider objects.

        Returns:
            Multi-line log string.
        """
        riders = list(riders)
        if not riders:
            return "No riders yet."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_id = entry.get("order_id")
                order_text = "-" if order_id is None else f"order #{order_id}"
                lines.append(
                    f"  t={entry['time']:>4} {entry['event']:<22} "
                    f"{order_text:<12} pos=({entry['x']}, {entry['y']}) "
                    f"state={entry['state']}")
        return "\n".join(lines)
