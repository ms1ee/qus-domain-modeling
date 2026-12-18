"""Status displays and ASCII map visualisation.

The ASCII map uses a 17x17 character canvas: 8x8 cells plus street lines.
Each canvas character represents 50 map units. Symbols:
    R  rider          S  restaurant       C  customer
    .  empty cell     #  street           -,|,+  route segments/vertices
"""

import math

import config
import globalvar
from order import OrderManager
from path_planner import PathPlanner
from rider import STATE_NAMES

CANVAS_SIZE = 2 * config.GRID_SIZE + 1
UNITS_PER_CHAR = config.MAP_SIZE // (CANVAS_SIZE - 1)  # 50


class DisplayManager:
    """Render status reports and the command-line map."""

    @staticmethod
    def to_canvas(point):
        """Convert a map point to a canvas ``(row, col)`` position."""
        x, y = point
        col = min(max(x, 0) // UNITS_PER_CHAR, CANVAS_SIZE - 1)
        row = min(max(y, 0) // UNITS_PER_CHAR, CANVAS_SIZE - 1)
        return row, col

    @staticmethod
    def order_route_points(start, order):
        """Build the full route ``start -> restaurant -> customer``.

        Args:
            start: ``(x, y)`` starting position.
            order: The order to deliver.

        Returns:
            List of points including the start point.
        """
        planner = PathPlanner()
        points = [start]
        points += planner.plan(start, order.restaurant_point)
        points += planner.plan(order.restaurant_point, order.customer_point)
        return points

    @staticmethod
    def route_length(points):
        """Return the total Manhattan length of a point sequence."""
        return PathPlanner.path_length(points[0], points[1:]) if points else 0

    @staticmethod
    def eta_ticks(points, speed):
        """Return the number of ticks needed to traverse a route."""
        if speed <= 0:
            return 0
        return math.ceil(DisplayManager.route_length(points) / speed)

    def _draw_route(self, canvas, points):
        """Draw a connected line-segment graph of the route on the canvas."""
        if len(points) < 2:
            return
        for index in range(len(points) - 1):
            row_a, col_a = self.to_canvas(points[index])
            row_b, col_b = self.to_canvas(points[index + 1])
            if row_a == row_b:
                for col in range(min(col_a, col_b), max(col_a, col_b) + 1):
                    canvas[row_a][col] = "-"
            elif col_a == col_b:
                for row in range(min(row_a, row_b), max(row_a, row_b) + 1):
                    canvas[row][col_a] = "|"
        for point in points[1:-1]:
            row, col = self.to_canvas(point)
            canvas[row][col] = "+"

    def render_map(self, riders=(), orders=(), route=None):
        """Render the ASCII map.

        Args:
            riders: Iterable of Rider objects to mark with 'R'.
            orders: Iterable of Order objects; active ones are marked.
            route: Optional list of route points to draw.

        Returns:
            Multi-line string containing the map and a legend.
        """
        size = CANVAS_SIZE
        canvas = [
            ["#" if (row % 2 == 0 or col % 2 == 0) else "." for col in range(size)]
            for row in range(size)
        ]
        if route:
            self._draw_route(canvas, route)
        for order in orders:
            if order.status == "completed":
                continue
            if order.pickup_tick is None:
                row, col = self.to_canvas(order.restaurant_point)
                canvas[row][col] = "S"
            row, col = self.to_canvas(order.customer_point)
            canvas[row][col] = "C"
        for rider in riders:
            row, col = self.to_canvas(rider.position())
            canvas[row][col] = "R"
        lines = ["".join(row) for row in canvas]
        lines.append(
            "Legend: R=Rider S=Restaurant C=Customer .=empty #=street "
            "-|=route +=waypoint"
        )
        return "\n".join(lines)

    def render_order_route(self, rider, order):
        """Render the route map for a freshly assigned order.

        Args:
            rider: The assigned Rider.
            order: The Order being routed.

        Returns:
            Multi-line map string.
        """
        points = self.order_route_points(rider.position(), order)
        return self.render_map(riders=[rider], orders=[order], route=points)

    def status_report(self, system, order_manager=None):
        """Return a snapshot of funds, riders and active orders.

        Args:
            system: The SystemManager instance.
            order_manager: Optional OrderManager for pending info.

        Returns:
            Multi-line string.
        """
        lines = [
            f"Tick: {system.tick_count}",
            f"System funds: {system.funds}",
            f"Riders: {len(system.riders)}",
        ]
        for rider in system.riders:
            order_ids = [order.id for order in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id} at ({rider.x},{rider.y}) "
                f"state={STATE_NAMES.get(rider.state, rider.state)} "
                f"speed={rider.speed} orders={order_ids}"
            )
        active = OrderManager.active_orders()
        lines.append(f"Active orders: {len(active)}")
        for order in active:
            lines.append(
                f"  Order #{order.id} status={order.status} "
                f"rider={order.rider_id}"
            )
        if order_manager is not None and order_manager.pending:
            pending_ids = [order.id for order in order_manager.pending]
            lines.append(f"Pending (no rider): {pending_ids}")
        return "\n".join(lines)

    def orders_report(self, orders):
        """Return a table with details for all orders.

        Args:
            orders: Iterable of Order objects.

        Returns:
            Multi-line string.
        """
        orders = list(orders)
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Distance':>8} {'Time':>6} {'Rider':>6} {'Status':<11}"
        )
        lines = [header, "-" * len(header)]
        for order in orders:
            time_text = "-" if order.time_taken is None else str(order.time_taken)
            rider_text = "-" if order.rider_id is None else str(order.rider_id)
            lines.append(
                f"{order.id:>4} {order.start_tick:>6} "
                f"{str(tuple(order.res_pos)):>12} "
                f"{str(tuple(order.cus_pos)):>12} "
                f"{order.distance:>8} {time_text:>6} {rider_text:>6} "
                f"{order.status:<11}"
            )
        return "\n".join(lines)

    def riders_report(self, riders):
        """Return the status-change log of every rider.

        Args:
            riders: Iterable of Rider objects.

        Returns:
            Multi-line string.
        """
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} (speed={rider.speed})")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_text = (
                    "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                )
                lines.append(
                    f"  [t={entry['tick']:>4}] {entry['event']:<22} "
                    f"order={order_text:<5} at ({entry['x']},{entry['y']}) "
                    f"state={STATE_NAMES.get(entry['state'], entry['state'])}"
                )
        return "\n".join(lines) if lines else "No riders."

    @staticmethod
    def grid_text(point):
        """Return the grid-cell representation of a raw coordinate pair."""
        return f"({config.cell_index(point[0])},{config.cell_index(point[1])})"

    @staticmethod
    def current_tick():
        """Return the current tick from the global store."""
        return globalvar.get_value("tick") or 0
