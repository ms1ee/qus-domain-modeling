"""Status display and ASCII map visualization.

Map layout: the 8x8 grid is drawn as a 15x15 character canvas. Cell centers
are placed at even row and column positions. The gaps between neighbouring
cells are streets ('#'). Route segments are drawn as '*'.
"""

from order_model import Order
from path_planner import PathPlanner


class DisplayManager:
    """Produce formatted text for the command-line interface.

    Attributes:
        system: The SystemManager whose state is displayed.
    """

    LEGEND = "Legend: R rider | S restaurant | C customer | . empty | # street | * route"

    def __init__(self, system):
        """Create a display bound to a system manager.

        Args:
            system: SystemManager instance.
        """
        self.system = system

    @staticmethod
    def _row(cell_y):
        """Canvas row for a cell row (row 0 is the top, the highest y)."""
        return 2 * (PathPlanner.GRID_SIZE - 1 - cell_y)

    @staticmethod
    def _col(cell_x):
        """Canvas column for a cell column."""
        return 2 * cell_x

    @staticmethod
    def grid_label(position):
        """Return the grid cell label ``(cx, cy)`` for a position."""
        cx, cy = PathPlanner.cell_of(position[0], position[1])
        return f"({cx},{cy})"

    def render_map(self, route_points=None):
        """Render the map with riders, restaurants, customers, and a route.

        Args:
            route_points: Optional list of waypoints to draw. Pass the start
                position first so the route begins at the rider.

        Returns:
            Multi-line string containing the map.
        """
        size = PathPlanner.GRID_SIZE
        dim = 2 * size - 1
        canvas = [[" "] * dim for _ in range(dim)]
        for cell_y in range(size):
            for cell_x in range(size):
                row = self._row(cell_y)
                col = self._col(cell_x)
                canvas[row][col] = "."
                if cell_x < size - 1:
                    canvas[row][col + 1] = "#"
                if cell_y < size - 1:
                    canvas[row - 1][col] = "#"

        if route_points:
            cells = [PathPlanner.cell_of(p[0], p[1]) for p in route_points]
            for a, b in zip(cells, cells[1:]):
                if a == b:
                    continue
                ra, ca = self._row(a[1]), self._col(a[0])
                rb, cb = self._row(b[1]), self._col(b[0])
                canvas[(ra + rb) // 2][(ca + cb) // 2] = "*"
            for cell_x, cell_y in cells:
                canvas[self._row(cell_y)][self._col(cell_x)] = "*"

        for order in self.system.order_manager.active_orders():
            cx, cy = PathPlanner.cell_of(order.res_pos[0], order.res_pos[1])
            canvas[self._row(cy)][self._col(cx)] = "S"
            cx, cy = PathPlanner.cell_of(order.cus_pos[0], order.cus_pos[1])
            canvas[self._row(cy)][self._col(cx)] = "C"

        for rider in self.system.riders:
            cx, cy = PathPlanner.cell_of(rider.x, rider.y)
            canvas[self._row(cy)][self._col(cx)] = "R"

        header = [" "] * dim
        for cell_x in range(size):
            header[self._col(cell_x)] = str(cell_x)
        lines = ["   " + "".join(header) + "   <- x cell", ]
        for row_index, row in enumerate(canvas):
            if row_index % 2 == 0:
                label = str(size - 1 - row_index // 2) + "  "
            else:
                label = "   "
            lines.append(label + "".join(row))
        lines.append("(rows are y cells, shown top = highest y)")
        lines.append(self.LEGEND)
        return "\n".join(lines)

    def format_status(self):
        """Return the status snapshot shown by the ``status`` command."""
        manager = self.system
        lines = [
            f"Simulated tick: {manager.tick_count}",
            f"System funds: {manager.funds}",
            f"Riders: {len(manager.riders)}",
            f"Pending orders: {len(manager.order_manager.pending_orders())}",
        ]
        for rider in manager.riders:
            order_ids = [f"#{o.id}" for o in rider.orders] or ["none"]
            lines.append(
                f"  Rider #{rider.rider_id} | state: {rider.state_name} | "
                f"position: ({rider.x},{rider.y}) | speed: {rider.speed} | "
                f"orders: {', '.join(order_ids)}")
            for order in rider.orders:
                lines.append(
                    f"      order #{order.id}: {order.status} "
                    f"(restaurant {order.res_input}, customer {order.cus_input})")
        for order in manager.order_manager.pending_orders():
            lines.append(f"  Pending order #{order.id} (restaurant {order.res_input}, "
                         f"customer {order.cus_input})")
        issues = manager.check_consistency()
        if issues:
            lines.append("Consistency issues:")
            lines.extend(f"  - {issue}" for issue in issues)
        else:
            lines.append("Consistency: OK")
        return "\n".join(lines)

    def format_orders(self):
        """Return the order table shown by the ``orders`` command."""
        orders = self.system.order_manager.all_orders()
        if not orders:
            return "No orders yet."
        lines = []
        for order in orders:
            time_taken = order.time_taken if order.time_taken is not None else "-"
            rider = f"#{order.rider_id}" if order.rider_id is not None else "-"
            lines.append(
                f"Order #{order.id} | start tick {order.start_tick} | "
                f"restaurant {order.res_input} | customer {order.cus_input} | "
                f"status {order.status} | distance {order.distance} "
                f"(direct {order.direct_distance}) | time taken {time_taken} | "
                f"rider {rider}")
        return "\n".join(lines)

    def format_rider_logs(self):
        """Return the status-change history shown by the ``riders`` command."""
        riders = self.system.riders
        if not riders:
            return "No riders yet."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} (delivered {rider.delivered_count}):")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_text = f"order #{entry['order_id']}" if entry["order_id"] else "-"
                lines.append(
                    f"  t={entry['time']:<5} | {entry['event']:<22} | {order_text:<10} | "
                    f"at ({entry['x']},{entry['y']}) | state {entry['state']}")
        return "\n".join(lines)

    def format_assignment(self, order, rider, new_riders, route_points, length, ticks):
        """Return the result text for a newly created order.

        Args:
            order: The created order.
            rider: The rider the order was assigned to.
            new_riders: List of riders recruited for this order.
            route_points: Route waypoints starting at the rider's position.
            length: Total route length in map units.
            ticks: Estimated travel time in ticks.

        Returns:
            Multi-line string.
        """
        if new_riders:
            ids = ", ".join(f"#{r.rider_id}" for r in new_riders)
            new_text = f"yes ({ids})"
        else:
            new_text = "no"
        lines = [
            f"Order #{order.id} accepted at tick {order.start_tick}.",
            f"Restaurant grid cell: {self.grid_label(order.res_pos)} (input {order.res_input})",
            f"Customer grid cell: {self.grid_label(order.cus_pos)} (input {order.cus_input})",
            f"New rider added: {new_text}",
            f"Assigned rider: #{rider.rider_id} (state: {rider.state_name}, "
            f"position {rider.position}, speed {rider.speed} units/tick)",
            f"Route length: {length} units, estimated time: {ticks} tick(s)",
            "Route map:",
            self.render_map(route_points),
        ]
        return "\n".join(lines)
