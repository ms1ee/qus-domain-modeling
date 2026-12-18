"""Status display and ASCII map visualisation."""

import math

from config import CONFIG
from order_model import STATUS_COMPLETED
from path_planner import PathPlanner
from rider import STATE_NAMES


class DisplayManager:
    """Renders the map, status, order list and rider logs as text.

    Map legend:
        ``+`` location (restaurant/customer intersection)
        ``.`` road point
        ``-`` / ``|`` street segment (horizontal / vertical)
        ``R`` restaurant of an active order
        ``C`` customer of an active order
        ``@`` rider
        ``*`` node on the highlighted route
        ``=`` / ``!`` highlighted route segment (horizontal / vertical)
    """

    def render_map(self, riders=(), orders=(), route=None):
        """Render the street grid as an ASCII picture.

        Lattice nodes are spaced two characters apart so that street
        segments appear between them.

        Args:
            riders: Iterable of riders to mark on the map.
            orders: Iterable of orders; active ones show R and C markers.
            route: Optional list of consecutive lattice points to highlight.

        Returns:
            Multi-line string.
        """
        step = CONFIG["step"]
        size = CONFIG["map_size"]
        cell = CONFIG["grid_cell"]
        nodes = size // step + 1
        dim = 2 * nodes - 1
        canvas = [[" "] * dim for _ in range(dim)]

        def canvas_pos(x, y):
            return 2 * (nodes - 1 - y // step), 2 * (x // step)

        for i in range(nodes):
            for j in range(nodes):
                x, y = i * step, j * step
                if not PathPlanner.is_street(x, y):
                    continue
                row, col = canvas_pos(x, y)
                canvas[row][col] = ("+" if PathPlanner.is_location(x, y)
                                    else ".")
                if i + 1 < nodes and PathPlanner.is_street(x + step, y):
                    canvas[row][col + 1] = "-"
                if j + 1 < nodes and PathPlanner.is_street(x, y + step):
                    canvas[row - 1][col] = "|"

        if route:
            for a, b in zip(route, route[1:]):
                row_a, col_a = canvas_pos(*a)
                row_b, col_b = canvas_pos(*b)
                if row_a == row_b:
                    canvas[row_a][(col_a + col_b) // 2] = "="
                else:
                    canvas[(row_a + row_b) // 2][col_a] = "!"
            for node in route:
                row, col = canvas_pos(*node)
                if not PathPlanner.is_location(*node):
                    canvas[row][col] = "*"

        for order in orders:
            if order.status == STATUS_COMPLETED:
                continue
            row, col = canvas_pos(*order.res_pos)
            canvas[row][col] = "R"
            row, col = canvas_pos(*order.cus_pos)
            canvas[row][col] = "C"

        for rider in riders:
            row, col = canvas_pos(rider.x, rider.y)
            canvas[row][col] = "@"

        lines = []
        for row_index, row in enumerate(canvas):
            if row_index % 2 == 0:
                y = (nodes - 1 - row_index // 2) * step
                label = f"{y:>4} " if y % cell == 0 else "     "
            else:
                label = "     "
            lines.append(label + "".join(row).rstrip())

        axis = [" "] * (dim + 5)
        for x in range(0, size + 1, cell):
            text = str(x)
            start = 5 + 2 * (x // step)
            for offset, char in enumerate(text):
                if start + offset < len(axis):
                    axis[start + offset] = char
        lines.append("".join(axis).rstrip())
        return "\n".join(lines)

    def render_route_info(self, rider, route):
        """Describe speed, distance and estimated time for a route.

        Args:
            rider: The assigned ``Rider``.
            route: Consecutive lattice points starting after the rider.

        Returns:
            Multi-line string.
        """
        distance = len(route) * CONFIG["step"]
        ticks = math.ceil(distance / rider.speed) if rider.speed else 0
        return "\n".join([
            f"Rider #{rider.rider_id}: speed {rider.speed} units/tick",
            f"Route length: {distance} units",
            f"Estimated time: {ticks} tick(s) (ignores queued orders)",
        ])

    def render_status(self, riders, funds, tick):
        """Render the system snapshot.

        Args:
            riders: List of riders.
            funds: Current system funds.
            tick: Current simulated tick.

        Returns:
            Multi-line string.
        """
        lines = [
            f"Tick: {tick}",
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
        ]
        for rider in riders:
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id:<3} at ({rider.x},{rider.y})"
                f"  speed={rider.speed}"
                f"  state={rider.state}({STATE_NAMES.get(rider.state)})"
                f"  orders={order_ids}"
                f"  special={rider.special_case}")
        return "\n".join(lines)

    def render_orders(self, orders):
        """Render a table of orders.

        Args:
            orders: Iterable of ``Order`` objects.

        Returns:
            Multi-line string.
        """
        orders = list(orders)
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} "
                  f"{'Customer':>12} {'Dist':>6} {'Time':>6} "
                  f"{'Rider':>6} {'Status':<12}")
        lines = [header]
        for order in orders:
            time_taken = ("-" if order.time_taken is None
                          else str(order.time_taken))
            rider = "-" if order.rider_id is None else str(order.rider_id)
            lines.append(
                f"{order.id:>4} {order.created_tick:>6} "
                f"{str(order.res_pos):>12} {str(order.cus_pos):>12} "
                f"{order.distance:>6} {time_taken:>6} "
                f"{rider:>6} {order.status:<12}")
        return "\n".join(lines)

    def render_rider_log(self, riders):
        """Render every status-change event of every rider.

        Args:
            riders: Iterable of riders.

        Returns:
            Multi-line string.
        """
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = ("-" if entry["order_id"] is None
                         else f"#{entry['order_id']}")
                lines.append(
                    f"  t={entry['time']:<5} {entry['event']:<22} "
                    f"order={order:<5} at=({entry['x']},{entry['y']}) "
                    f"state={entry['state']}")
        return "\n".join(lines) if lines else "No riders yet."
