"""Status display and ASCII map visualisation."""

import config


class DisplayManager:
    """Renders maps, status reports, order tables and rider logs as text.

    Map symbols:
        'R' rider, 'S' restaurant, 'C' customer, '.' empty cell,
        '#' street segment used by a route.
    """

    def __init__(self, cell_size=config.CELL_SIZE,
                 grid_size=config.GRID_SIZE):
        """Create the display manager.

        Args:
            cell_size (int): Map units per grid cell.
            grid_size (int): Cells per row and column.
        """
        self.cell_size = cell_size
        self.grid_size = grid_size

    def _cell_index(self, value):
        """Map a coordinate to a cell index in [0, grid_size-1]."""
        return max(0, min(int(value) // self.cell_size, self.grid_size - 1))

    def render_grid(self, riders=(), orders=()):
        """Render the 8x8 grid with riders and order endpoints.

        Args:
            riders (iterable[Rider]): Riders to mark with 'R'.
            orders (iterable[Order]): Active orders; restaurants are marked
                'S' and customers 'C'.

        Returns:
            str: Multi-line map text.
        """
        n = self.grid_size
        grid = [["." for _ in range(n)] for _ in range(n)]

        for order in orders:
            if order.status == order.COMPLETED:
                continue
            rc, rr = self._cell_index(order.res_pos[0]), \
                self._cell_index(order.res_pos[1])
            cc, cr = self._cell_index(order.cus_pos[0]), \
                self._cell_index(order.cus_pos[1])
            grid[cr][cc] = "C"
            grid[rr][rc] = "S"

        for rider in riders:
            grid[self._cell_index(rider.y)][self._cell_index(rider.x)] = "R"

        lines = ["Map (y increases upward; cells are 100x100 units)"]
        for row in range(n - 1, -1, -1):
            cells = " ".join(grid[row][col] for col in range(n))
            lines.append(f"y{row * self.cell_size + self.cell_size // 2:>4} "
                         f"| {cells}")
        header = " " * 9 + " ".join(
            f"{col * self.cell_size + self.cell_size // 2:>1}"[-1]
            for col in range(n))
        lines.append(" " * 6 + "+" + "-" * (2 * n - 1))
        lines.append(header.rstrip())
        lines.append("Legend: R=Rider S=Restaurant C=Customer .=Empty")
        return "\n".join(lines)

    def _canvas_pos(self, point):
        """Convert a map point into canvas (row, col) indices.

        Nodes sit on even canvas indices; odd indices are street edges.
        """
        n = self.grid_size
        col = self._cell_index(point[0]) * 2
        row = (n - 1 - self._cell_index(point[1])) * 2
        return row, col

    def render_route(self, start, route, restaurant, customer,
                     rider_id=None, speed=None, estimated_ticks=None):
        """Render a rider's planned route as a connected line graph.

        Args:
            start (tuple): Rider position (x, y).
            route (list[tuple]): Route waypoints.
            restaurant (tuple): Restaurant position.
            customer (tuple): Customer position.
            rider_id (int or None): Rider identifier for the caption.
            speed (int or None): Rider speed in units per tick.
            estimated_ticks (int or None): Estimated ticks to finish.

        Returns:
            str: Multi-line route map text.
        """
        n = self.grid_size
        size = 2 * n - 1
        canvas = [[" " for _ in range(size)] for _ in range(size)]
        for row in range(n):
            for col in range(n):
                canvas[2 * row][2 * col] = "."

        points = [tuple(start)] + [tuple(p) for p in route]
        for first, second in zip(points, points[1:]):
            r1, c1 = self._canvas_pos(first)
            r2, c2 = self._canvas_pos(second)
            for row in range(min(r1, r2), max(r1, r2) + 1):
                for col in range(min(c1, c2), max(c1, c2) + 1):
                    canvas[row][col] = "#"

        r, c = self._canvas_pos(start)
        canvas[r][c] = "R"
        r, c = self._canvas_pos(restaurant)
        canvas[r][c] = "S"
        r, c = self._canvas_pos(customer)
        canvas[r][c] = "C"

        lines = []
        if rider_id is not None:
            lines.append(f"Route for rider #{rider_id}")
        if speed is not None:
            lines.append(f"Speed: {speed} units/tick")
        if estimated_ticks is not None:
            lines.append(f"Estimated time: {estimated_ticks} tick(s)")
        for row in range(size):
            label = ""
            if row % 2 == 0:
                cell_row = n - 1 - row // 2
                label = f"y{cell_row * self.cell_size + self.cell_size // 2:>4}"
            lines.append(f"{label:>6} " + "".join(canvas[row]))
        lines.append("Legend: R=Rider S=Restaurant C=Customer "
                     "#=Route street .=Intersection")
        return "\n".join(lines)

    def render_status(self, snapshot):
        """Render a system status snapshot.

        Args:
            snapshot (dict): Output of ``SystemManager.status_snapshot``.

        Returns:
            str: Status report text.
        """
        lines = [
            f"Simulation tick : {snapshot['tick']}",
            f"System funds    : {snapshot['funds']}",
            f"Rider count     : {snapshot['rider_count']}",
        ]
        if not snapshot["riders"]:
            lines.append("No riders on duty.")
        for rider in snapshot["riders"]:
            order_ids = ", ".join(f"#{oid}" for oid in rider["orders"]) \
                or "-"
            lines.append(
                f"  Rider #{rider['rider_id']:<3} state: "
                f"{rider['state_name']:<11} position: "
                f"({rider['x']}, {rider['y']})  speed: {rider['speed']}  "
                f"orders: {order_ids}")
        return "\n".join(lines)

    def render_orders(self, orders):
        """Render a table of order details.

        Args:
            orders (list[Order]): Orders to display.

        Returns:
            str: Table text.
        """
        if not orders:
            return "No orders recorded."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} "
                  f"{'Customer':>12} {'Distance':>9} {'Taken':>7} "
                  f"{'Rider':>6} {'Status':<11}")
        lines = [header, "-" * len(header)]
        for order in orders:
            data = order.to_dict()
            taken = "-" if data["time_taken"] is None else data["time_taken"]
            rider = "-" if data["rider_id"] is None else f"#{data['rider_id']}"
            lines.append(
                f"{data['id']:>4} {data['start_time']:>6} "
                f"{str(tuple(data['restaurant'])):>12} "
                f"{str(tuple(data['customer'])):>12} "
                f"{data['distance']:>9} {str(taken):>7} "
                f"{rider:>6} {data['status']:<11}")
        return "\n".join(lines)

    def render_rider_logs(self, riders):
        """Render the status-change history of every rider.

        Args:
            riders (list[Rider]): Riders whose logs are displayed.

        Returns:
            str: Log text.
        """
        if not riders:
            return "No riders on duty."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None \
                    else f"#{entry['order_id']}"
                lines.append(
                    f"  t={entry['time']:<5} {entry['event']:<20} "
                    f"order={order:<6} at ({entry['x']}, {entry['y']})")
        return "\n".join(lines)
