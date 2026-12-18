"""Display helpers: status panels, order tables, rider logs and ASCII maps.

ASCII map symbols:
    'R' rider, 'S' restaurant, 'C' customer, '.' empty intersection,
    '#' street segment, '*' planned route (nodes and segments).
"""

import math

from config import GRID_DIM
from path_planner import cell_of
from rider import STATE_NAMES


class DisplayManager:
    """Formats simulator state for the command line."""

    EMPTY = "."
    STREET = "#"
    RIDER = "R"
    RESTAURANT = "S"
    CUSTOMER = "C"
    ROUTE = "*"

    @staticmethod
    def _node_pos(cell):
        """Return the canvas ``(row, col)`` of a grid cell node.

        Row 0 is the top of the map, which corresponds to y index 7.
        """
        return 2 * (GRID_DIM - 1 - cell[1]), 2 * cell[0]

    def render_map(self, riders=(), orders=(), route=None):
        """Render the 8x8 grid as ASCII.

        Args:
            riders: Riders whose current cells are marked 'R'.
            orders: Active orders whose restaurant and customer cells are
                marked 'S' and 'C'.
            route: Optional list of waypoints drawn as a connected '*' line.

        Returns:
            Multi-line string.
        """
        size = 2 * GRID_DIM - 1
        canvas = [[" "] * size for _ in range(size)]

        for cy in range(GRID_DIM):
            for cx in range(GRID_DIM):
                row, col = self._node_pos((cx, cy))
                canvas[row][col] = self.EMPTY
                if cx + 1 < GRID_DIM:
                    canvas[row][col + 1] = self.STREET
                if cy + 1 < GRID_DIM:
                    canvas[row - 1][col] = self.STREET

        if route:
            cells = [cell_of(x, y) for x, y in route]
            for cell in cells:
                row, col = self._node_pos(cell)
                canvas[row][col] = self.ROUTE
            for first, second in zip(cells, cells[1:]):
                if first == second:
                    continue
                if abs(first[0] - second[0]) + abs(first[1] - second[1]) != 1:
                    continue
                r1, c1 = self._node_pos(first)
                r2, c2 = self._node_pos(second)
                canvas[(r1 + r2) // 2][(c1 + c2) // 2] = self.ROUTE

        for order in orders:
            self._place(canvas, order.restaurant_cell, self.RESTAURANT)
            self._place(canvas, order.customer_cell, self.CUSTOMER)
        for rider in riders:
            self._place(canvas, cell_of(rider.x, rider.y), self.RIDER)

        lines = ["Map (y increases upward, x increases rightward):"]
        for r in range(size):
            if r % 2 == 0:
                label = f"{GRID_DIM - 1 - r // 2:>2} "
            else:
                label = "   "
            lines.append(label + "".join(canvas[r]))
        header = "   " + "".join(str(c // 2) if c % 2 == 0 else " " for c in range(size))
        lines.append(header)
        lines.append("Legend: R=rider S=restaurant C=customer .=intersection "
                     "#=street *=planned route")
        return "\n".join(lines)

    def _place(self, canvas, cell, symbol):
        """Write a symbol into the canvas at a grid cell node."""
        row, col = self._node_pos(cell)
        canvas[row][col] = symbol

    def render_route_summary(self, route, speed):
        """Describe a route's length, speed and estimated time.

        Args:
            route: List of waypoints.
            speed: Rider speed in map units per tick.

        Returns:
            Multi-line summary string.
        """
        from path_planner import PathPlanner

        length = PathPlanner.route_length(route)
        ticks = math.ceil(length / speed) if speed else 0
        return (
            f"Planned route: {len(route)} waypoints, length {length} units, "
            f"speed {speed} units/tick, estimated time {ticks} ticks."
        )

    def render_status(self, funds, riders, pending_count, tick, active_orders=()):
        """Render the system status snapshot.

        Args:
            funds: Current fund balance.
            riders: List of riders.
            pending_count: Number of orders waiting for a rider.
            tick: Current simulation tick.
            active_orders: Orders not yet completed.

        Returns:
            Multi-line string.
        """
        lines = [
            f"=== System status (tick {tick}) ===",
            f"Funds: {funds}",
            f"Riders: {len(riders)}",
            f"Pending orders: {pending_count}",
        ]
        for rider in riders:
            order_ids = [o.id for o in rider.orders]
            cell = cell_of(rider.x, rider.y)
            lines.append(
                f"  Rider #{rider.rider_id}: state={STATE_NAMES.get(rider.state, 'unknown')} "
                f"pos=({rider.x},{rider.y}) cell={cell} speed={rider.speed} "
                f"orders={order_ids}"
            )
        if active_orders:
            lines.append("Active orders:")
            for order in active_orders:
                rider_text = f"rider #{order.rider_id}" if order.rider_id else "unassigned"
                lines.append(f"  Order #{order.id}: {order.status} ({rider_text})")
        return "\n".join(lines)

    def render_orders(self, orders):
        """Render a table of all orders.

        Args:
            orders: Iterable of Order objects.

        Returns:
            Multi-line table string.
        """
        orders = list(orders)
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Dist':>6} {'Time':>6} {'Rider':>6} {'Status':<11}")
        lines = [header, "-" * len(header)]
        for order in orders:
            start = order.start_tick if order.start_tick is not None else order.created_tick
            taken = "-" if order.time_taken is None else str(order.time_taken)
            rider = "-" if order.rider_id is None else str(order.rider_id)
            lines.append(
                f"{order.id:>4} {start:>6} {str(order.res_pos):>12} {str(order.cus_pos):>12} "
                f"{order.distance:>6} {taken:>6} {rider:>6} {order.status:<11}"
            )
        return "\n".join(lines)

    def render_rider_logs(self, riders):
        """Render the status-change log of every rider.

        Args:
            riders: Iterable of Rider objects.

        Returns:
            Multi-line string.
        """
        riders = list(riders)
        if not riders:
            return "No riders recruited yet."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} (speed {rider.speed}):")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_text = f"order #{entry['order_id']}" if entry["order_id"] else "-"
                lines.append(
                    f"  tick {entry['tick']:>5} | {entry['event']:<22} | {order_text:<10} "
                    f"| pos ({entry['x']},{entry['y']}) | state {entry['state']}"
                )
        return "\n".join(lines)
