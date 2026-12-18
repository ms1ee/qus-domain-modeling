"""Status reports and ASCII map rendering for the dispatch simulator.

Map legend:
    +  street intersection          -  horizontal street
    |  vertical street              R  restaurant (active order)
    C  customer (active order)      @  rider
    *  planned route

The map is drawn with a 17x17 character grid: intersections sit on even
character indices and each cell interior is blank (empty space).
"""

import config
import globalvar

SYMBOLS = {
    "node": "+",
    "h_street": "-",
    "v_street": "|",
    "empty": " ",
    "restaurant": "R",
    "customer": "C",
    "rider": "@",
    "route": "*",
}

LEGEND = ("Legend: + intersection  - | street  R restaurant  C customer  "
          "@ rider  * planned route")


class DisplayManager:
    """Renders text reports and the ASCII map."""

    def __init__(self):
        self.size = 2 * config.GRID_CELLS + 1  # 17 characters per axis

    @staticmethod
    def _cell(x, y):
        """Convert map coordinates to ``(row, col)`` in the character grid."""
        col = min(max(int(x) // 50, 0), 16)
        row = 16 - min(max(int(y) // 50, 0), 16)
        return row, col

    def _mark(self, grid, x, y, symbol):
        row, col = self._cell(x, y)
        grid[row][col] = symbol

    def _draw_route(self, grid, points):
        """Overlay a polyline of axis-aligned points onto the character grid."""
        prev = None
        for point in points:
            x, y = int(point[0]), int(point[1])
            if prev is not None:
                px, py = prev
                if px == x and py != y:
                    step = 50 if y > py else -50
                    for yy in range(py, y + step, step):
                        self._mark(grid, x, yy, SYMBOLS["route"])
                elif py == y and px != x:
                    step = 50 if x > px else -50
                    for xx in range(px, x + step, step):
                        self._mark(grid, xx, y, SYMBOLS["route"])
            self._mark(grid, x, y, SYMBOLS["route"])
            prev = (x, y)

    def render_map(self, riders=None, orders=None, route=None):
        """Render the 8x8 cell map as ASCII text.

        Args:
            riders: Riders to display; defaults to the global rider list.
            orders: Orders whose restaurant/customer markers are shown; defaults
                to every order that is not completed.
            route: Optional list of ``(x, y)`` points drawn as a connected line.

        Returns:
            Multi-line string containing the map and legend.
        """
        if riders is None:
            riders = globalvar.get_value("riders", []) or []
        if orders is None:
            orders = [o for o in (globalvar.get_value("orders", []) or [])
                      if o.status != "completed"]

        grid = [[SYMBOLS["empty"]] * self.size for _ in range(self.size)]
        steps = config.GRID_CELLS
        step = config.NODE_STEP
        for i in range(steps + 1):
            for j in range(steps + 1):
                self._mark(grid, i * step, j * step, SYMBOLS["node"])
        for i in range(steps):
            for j in range(steps + 1):
                self._mark(grid, i * step + step // 2, j * step, SYMBOLS["h_street"])
        for i in range(steps + 1):
            for j in range(steps):
                self._mark(grid, i * step, j * step + step // 2, SYMBOLS["v_street"])

        if route:
            self._draw_route(grid, route)

        for order in orders:
            self._mark(grid, order.res_pos[0], order.res_pos[1], SYMBOLS["restaurant"])
            self._mark(grid, order.cus_pos[0], order.cus_pos[1], SYMBOLS["customer"])

        for rider in riders:
            self._mark(grid, rider.x, rider.y, SYMBOLS["rider"])

        lines = ["y=800 " + "".join(row) if False else None]
        lines = []
        for index, row in enumerate(grid):
            y_label = (config.MAP_SIZE - index * 50)
            label = f"{y_label:>4} " if y_label % 100 == 0 else "     "
            lines.append(label + "".join(row))
        lines.append("     " + "".join(
            f"{x:<2}"[:1] if (x // 50) % 2 == 0 and x % 100 == 0 else " "
            for x in range(0, config.MAP_SIZE + 1, 50)))
        lines.append(LEGEND)
        return "\n".join(lines)

    @staticmethod
    def status_report(funds, riders, tick):
        """Return the system snapshot: funds, tick, and every rider's state."""
        lines = [f"Tick: {tick}", f"System funds: {funds}",
                 f"Riders: {len(riders)}"]
        if not riders:
            lines.append("  (no riders recruited yet)")
        for rider in riders:
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id}: position ({rider.x}, {rider.y}), "
                f"state {rider.state_name()}, speed {rider.speed}, "
                f"orders {len(rider.orders)} {order_ids}")
        return "\n".join(lines)

    @staticmethod
    def orders_report(orders):
        """Return a table with details of every order."""
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Dist':>6} {'Time':>6} {'Eff':>6} {'Rider':>6} {'Status':<10}")
        lines = [header, "-" * len(header)]
        for order in orders:
            time_text = "-" if order.time_taken is None else str(order.time_taken)
            eff_text = "-" if order.efficiency is None else f"{order.efficiency:.2f}"
            rider_text = "-" if order.rider_id is None else f"#{order.rider_id}"
            lines.append(
                f"{order.id:>4} {order.start_tick:>6} "
                f"{str(order.res_pos):>12} {str(order.cus_pos):>12} "
                f"{order.distance:>6} {time_text:>6} {eff_text:>6} "
                f"{rider_text:>6} {order.status:<10}")
        return "\n".join(lines)

    @staticmethod
    def riders_report(riders):
        """Return every recorded status change for all riders."""
        if not riders:
            return "No riders recruited yet."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} (speed {rider.speed}):")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_text = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                state_names = {0: "idle", 1: "picking up", 2: "delivering"}
                lines.append(
                    f"  tick {entry['tick']:>4} | {entry['event']:<20} | "
                    f"order {order_text:>4} | pos ({entry['x']}, {entry['y']}) | "
                    f"state {state_names.get(entry['state'], '?')}")
        return "\n".join(lines)
