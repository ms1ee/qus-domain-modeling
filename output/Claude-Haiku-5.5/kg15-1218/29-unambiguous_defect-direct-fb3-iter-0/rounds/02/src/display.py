"""Status displays and ASCII map visualisation."""

import math

import config
from order_model import Order
from rider import STATE_NAMES

MAP_SIZE = config.MAP_MAX
CELL = config.CELL_SIZE
SIZE = 2 * config.GRID_DIM + 1

SYMBOLS = {
    "intersection": "+",
    "street_h": "-",
    "street_v": "|",
    "restaurant": "M",
    "customer": "C",
    "rider": "@",
    "route": "*",
    "empty": " ",
}


class DisplayManager:
    """Renders the system state, order tables and route maps as text.

    The 8x8 grid is drawn as a 17x17 character canvas. Intersections sit at
    even rows and columns; streets occupy the odd positions between them.
    """

    @staticmethod
    def _cell(x, y):
        """Map a map coordinate to a canvas ``(row, col)`` pair."""
        col = min(max(x * 2 // CELL, 0), SIZE - 1)
        row = min(max((MAP_SIZE - y) * 2 // CELL, 0), SIZE - 1)
        return row, col

    def _put(self, canvas, x, y, symbol):
        """Place ``symbol`` on the canvas at map coordinate ``(x, y)``."""
        row, col = self._cell(x, y)
        canvas[row][col] = symbol

    def render_map(self, riders=(), orders=(), route=None):
        """Render the city map with streets, riders, orders and a route.

        Args:
            riders: Riders to mark with the rider symbol.
            orders: Orders whose restaurants and customers are marked.
            route: Optional list of intersections drawn as a connected line.

        Returns:
            str: Multi-line map text.
        """
        canvas = [[SYMBOLS["empty"]] * SIZE for _ in range(SIZE)]
        half = CELL // 2
        for x in range(0, MAP_SIZE + 1, CELL):
            for y in range(0, MAP_SIZE + 1, CELL):
                self._put(canvas, x, y, SYMBOLS["intersection"])
        for x in range(0, MAP_SIZE, CELL):
            for y in range(0, MAP_SIZE + 1, CELL):
                self._put(canvas, x + half, y, SYMBOLS["street_h"])
        for x in range(0, MAP_SIZE + 1, CELL):
            for y in range(0, MAP_SIZE, CELL):
                self._put(canvas, x, y + half, SYMBOLS["street_v"])

        if route:
            for a, b in zip(route, route[1:]):
                mid = ((a[0] + b[0]) // 2, (a[1] + b[1]) // 2)
                self._put(canvas, a[0], a[1], SYMBOLS["route"])
                self._put(canvas, b[0], b[1], SYMBOLS["route"])
                self._put(canvas, mid[0], mid[1], SYMBOLS["route"])
            if len(route) == 1:
                self._put(canvas, route[0][0], route[0][1], SYMBOLS["route"])

        for order in orders:
            if order.status == Order.COMPLETED:
                continue
            self._put(canvas, order.res_pos[0], order.res_pos[1],
                      SYMBOLS["restaurant"])
            self._put(canvas, order.cus_pos[0], order.cus_pos[1],
                      SYMBOLS["customer"])

        for rider in riders:
            self._put(canvas, rider.x, rider.y, SYMBOLS["rider"])

        lines = ["     " + "".join(
            str(c // 2) if c % 2 == 0 else " " for c in range(SIZE))]
        for row_index, row in enumerate(canvas):
            y_value = MAP_SIZE - row_index * CELL // 2
            label = f"{y_value:>4} " if row_index % 2 == 0 else "     "
            lines.append(label + "".join(row))
        lines.append("x index: x/100 (0-8, left to right); "
                     "y: 0-800 (bottom to top)")
        return "\n".join(lines)

    @staticmethod
    def legend():
        """Return the legend describing the map symbols."""
        return ("Legend: + intersection  - | street  M restaurant  "
                "C customer  @ rider  * route")

    @staticmethod
    def render_status(funds, tick, riders, max_riders, issues=()):
        """Render the system snapshot shown by the ``status`` command.

        Args:
            funds: Current fund balance.
            tick: Current simulated tick.
            riders: List of riders.
            max_riders: Configured rider limit.
            issues: Consistency issues to display.

        Returns:
            str: Formatted status text.
        """
        lines = [
            f"Funds: {funds} | Tick: {tick} | "
            f"Riders: {len(riders)}/{max_riders}",
        ]
        if not riders:
            lines.append("No riders recruited yet.")
        for rider in riders:
            order_ids = ", ".join(f"#{o.id}" for o in rider.orders) or "-"
            lines.append(
                f"  Rider {rider.rider_id:>2} | pos ({rider.x},{rider.y}) | "
                f"{STATE_NAMES.get(rider.state, 'unknown'):<11} | "
                f"orders {len(rider.orders)} [{order_ids}]"
            )
        if issues:
            lines.append("Consistency issues:")
            lines.extend(f"  ! {issue}" for issue in issues)
        else:
            lines.append("System state: consistent")
        return "\n".join(lines)

    @staticmethod
    def render_orders(orders):
        """Render a table of all orders.

        Args:
            orders: Iterable of :class:`order_model.Order`.

        Returns:
            str: Formatted table text.
        """
        orders = list(orders)
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':<12} "
                  f"{'Customer':<12} {'Dist':>5} {'Time':>6} "
                  f"{'Rider':>6} {'Status':<12}")
        lines = [header, "-" * len(header)]
        for order in orders:
            restaurant = f"({order.res_pos[0]},{order.res_pos[1]})"
            customer = f"({order.cus_pos[0]},{order.cus_pos[1]})"
            time_text = (str(order.time_taken)
                         if order.time_taken is not None else "-")
            rider_text = (str(order.rider_id)
                          if order.rider_id is not None else "-")
            lines.append(
                f"{order.id:>4} {order.start_time:>6} {restaurant:<12} "
                f"{customer:<12} {order.distance:>5} {time_text:>6} "
                f"{rider_text:>6} {order.status:<12}"
            )
        return "\n".join(lines)

    @staticmethod
    def render_rider_logs(riders):
        """Render the status-change history of every rider.

        Args:
            riders: Iterable of riders.

        Returns:
            str: Formatted log text.
        """
        riders = list(riders)
        if not riders:
            return "No riders recruited yet."
        lines = []
        for rider in riders:
            lines.append(f"Rider {rider.rider_id} (speed {rider.speed}):")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_text = (f"order #{entry['order_id']}"
                              if entry["order_id"] is not None else "-")
                state_name = STATE_NAMES.get(entry["state"], "unknown")
                lines.append(
                    f"  tick {entry['tick']:>5} | {entry['event']:<22} | "
                    f"{order_text:<10} | pos ({entry['x']},{entry['y']}) | "
                    f"{state_name}"
                )
        return "\n".join(lines)

    @staticmethod
    def render_route_summary(rider, route):
        """Describe a rider's route including length and estimated time.

        Args:
            rider: The rider the route belongs to.
            route: Ordered intersections returned by ``build_route``.

        Returns:
            str: One or more lines of summary text.
        """
        from path_planner import PathPlanner

        length = PathPlanner.route_length(route)
        speed = max(1, rider.speed)
        ticks = math.ceil(length / speed) if length else 0
        return (f"Rider {rider.rider_id} route: speed {rider.speed} units/tick, "
                f"distance {length} units, estimated time {ticks} tick(s)")
