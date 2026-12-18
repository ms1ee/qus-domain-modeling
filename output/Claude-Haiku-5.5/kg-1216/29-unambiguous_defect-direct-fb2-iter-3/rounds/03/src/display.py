"""Status display and ASCII map visualisation for the dispatch simulator."""

import logging
import math

from order_model import STATUS_COMPLETED
from path_planner import CELL_SIZE, MAP_SIZE, PathPlanner
from rider import STATE_NAMES, Rider

logger = logging.getLogger(__name__)

SYMBOL_EMPTY = " "
SYMBOL_INTERSECTION = "+"
SYMBOL_HORIZONTAL = "-"
SYMBOL_VERTICAL = "|"
SYMBOL_RESTAURANT = "M"
SYMBOL_CUSTOMER = "C"
SYMBOL_ROUTE = "*"

LEGEND = (
    "Legend: + intersection  - | street  M restaurant  C customer  "
    "0-9 rider id (mod 10)  * planned route  blank = empty cell"
)


class DisplayManager:
    """Builds textual views of the simulation state.

    The ASCII map uses a canvas with two characters per 100-unit block, so the
    8x8 cell grid is drawn with 9x9 intersections and street segments between
    them. Points are mapped with ``col = x * 2 // 100`` and
    ``row = (800 - y) * 2 // 100``.
    """

    @staticmethod
    def canvas_position(x, y):
        """Return the ``(row, col)`` canvas index for a map point."""
        row = ((MAP_SIZE - y) * 2) // CELL_SIZE
        col = (x * 2) // CELL_SIZE
        return row, col

    def render_map(self, riders=(), orders=(), route=None):
        """Render the 8x8 grid map with riders, orders and an optional route.

        Args:
            riders: Riders to draw as their id digit.
            orders: Orders whose restaurant (M) and customer (C) points are shown
                when not completed.
            route: Optional list of ``(x, y)`` nodes to highlight with ``*``.

        Returns:
            Multi-line string containing the map and a legend.
        """
        size = MAP_SIZE * 2 // CELL_SIZE + 1
        canvas = [[SYMBOL_EMPTY] * size for _ in range(size)]
        nodes = PathPlanner.all_nodes()

        for x, y in nodes:
            row, col = self.canvas_position(x, y)
            canvas[row][col] = SYMBOL_INTERSECTION
            if x < MAP_SIZE:
                row, col = self.canvas_position(x + CELL_SIZE // 2, y)
                canvas[row][col] = SYMBOL_HORIZONTAL
            if y > 0:
                row, col = self.canvas_position(x, y - CELL_SIZE // 2)
                canvas[row][col] = SYMBOL_VERTICAL

        if route:
            previous = None
            for node in route:
                row, col = self.canvas_position(*node)
                canvas[row][col] = SYMBOL_ROUTE
                if previous is not None and previous != node:
                    mid = ((previous[0] + node[0]) // 2, (previous[1] + node[1]) // 2)
                    row, col = self.canvas_position(*mid)
                    canvas[row][col] = SYMBOL_ROUTE
                previous = node

        for order in orders:
            if order.status == STATUS_COMPLETED:
                continue
            row, col = self.canvas_position(*order.res_pos)
            canvas[row][col] = SYMBOL_RESTAURANT
            row, col = self.canvas_position(*order.cus_pos)
            canvas[row][col] = SYMBOL_CUSTOMER

        for rider in riders:
            row, col = self.canvas_position(rider.x, rider.y)
            canvas[row][col] = str(rider.rider_id % 10)

        lines = ["Map (x: 0 -> 800 left to right, y: 800 -> 0 top to bottom)"]
        for row_index, row in enumerate(canvas):
            y_value = MAP_SIZE - row_index * CELL_SIZE // 2
            label = f"{y_value:>4} " if row_index % 2 == 0 else "     "
            lines.append(label + "".join(row))
        lines.append(LEGEND)
        return "\n".join(lines)

    def estimate_route(self, rider, order):
        """Estimate the route and travel time for ``order`` if ``rider`` starts now.

        Returns:
            Tuple ``(nodes, ticks, units)``: intersections of the route
            (starting at the rider's next node), estimated ticks and travel units.
        """
        start = rider.next_node()
        route = Rider.build_route(start, order.res_pos, order.cus_pos)
        nodes = [node for node, _ in route]
        units = PathPlanner.manhattan((rider.x, rider.y), start) + CELL_SIZE * (len(nodes) - 1)
        ticks = math.ceil(units / rider.speed)
        return nodes, ticks, units

    def format_status(self, funds, time, riders):
        """Return the system snapshot text: funds, clock and every rider."""
        idle = sum(1 for r in riders if not r.orders)
        lines = [
            f"Simulated time : {time} ticks",
            f"System funds   : {funds}",
            f"Riders         : {len(riders)} (idle {idle}, busy {len(riders) - idle})",
        ]
        for rider in riders:
            order_ids = [order.id for order in rider.orders] or "-"
            lines.append(
                f"  Rider #{rider.rider_id}: position ({rider.x}, {rider.y}), "
                f"status {STATE_NAMES[rider.state]}, speed {rider.speed}, "
                f"orders {len(rider.orders)} {order_ids}"
            )
            for order in rider.orders:
                lines.append(
                    f"      order #{order.id} [{order.status}] "
                    f"{order.res_pos} -> {order.cus_pos}"
                )
        return "\n".join(lines)

    def format_orders(self, orders):
        """Return a table with details for every order."""
        if not orders:
            return "No orders yet."
        lines = []
        for order in orders:
            taken = order.time_taken
            lines.append(
                f"#{order.id:<4} start={order.start_time:<6} "
                f"restaurant={str(order.res_pos):<12} customer={str(order.cus_pos):<12} "
                f"distance={order.distance:<5} "
                f"time_taken={str(taken) if taken is not None else 'in progress':<12} "
                f"rider={order.rider_id if order.rider_id is not None else '-'} "
                f"status={order.status}"
            )
        return "\n".join(lines)

    def format_rider_logs(self, riders):
        """Return the status-change log of every rider."""
        if not riders:
            return "No riders yet."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_text = entry["order_id"] if entry["order_id"] is not None else "-"
                lines.append(
                    f"  t={entry['time']:<6} {entry['event']:<22} order={order_text:<5} "
                    f"at ({entry['x']}, {entry['y']}) state={STATE_NAMES[entry['state']]}"
                )
        return "\n".join(lines)
