"""Status tables and ASCII map rendering for the command-line interface."""

import config
from path_planner import PathPlanner
from rider import Rider


class DisplayManager:
    """Formats system status, order tables, rider logs and the ASCII map."""

    @staticmethod
    def rider_symbol(rider_id):
        """Return the single-letter map symbol for a rider (A-Z cycling)."""
        return chr(ord("A") + (rider_id - 1) % 26)

    def format_status(self, funds, tick, riders):
        """Build the status snapshot shown by the ``status`` command.

        Args:
            funds: Current system fund balance.
            tick: Current simulation tick.
            riders: Iterable of Rider objects.

        Returns:
            Multi-line string.
        """
        riders = list(riders)
        lines = [
            f"Tick: {tick}",
            f"System funds: {funds}",
            f"Riders: {len(riders)}/{config.MAX_RIDERS}",
        ]
        for rider in riders:
            order_ids = ", ".join(f"#{o.id}" for o in rider.orders) or "none"
            lines.append(
                f"  Rider #{rider.rider_id} at ({rider.x}, {rider.y}) | "
                f"state: {rider.state_name()} | speed: {rider.speed} | "
                f"orders: {len(rider.orders)} [{order_ids}]")
        return "\n".join(lines)

    def format_orders(self, orders):
        """Build the table shown by the ``orders`` command.

        Args:
            orders: Iterable of Order objects.

        Returns:
            Multi-line string.
        """
        orders = list(orders)
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Dist':>6} {'Taken':>6} {'Rider':>6} {'Status':<11}")
        if not orders:
            return header + "\n(no orders)"
        lines = [header]
        for order in orders:
            taken = order.time_taken
            rider = f"#{order.rider_id}" if order.rider_id is not None else "-"
            lines.append(
                f"{order.id:>4} {order.created_tick:>6} "
                f"{str(order.res_pos):>12} {str(order.cus_pos):>12} "
                f"{order.distance:>6} {'-' if taken is None else taken:>6} "
                f"{rider:>6} {order.status:<11}")
        return "\n".join(lines)

    def format_rider_logs(self, riders):
        """Build the event history shown by the ``riders`` command.

        Args:
            riders: Iterable of Rider objects.

        Returns:
            Multi-line string with one line per recorded status change.
        """
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} (speed {rider.speed}):")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                state = Rider.STATE_NAMES.get(entry["state"], "unknown")
                lines.append(
                    f"  tick {entry['tick']:>5} | {entry['event']:<22} | "
                    f"order {order:>5} | at ({entry['x']}, {entry['y']}) | {state}")
        if not lines:
            return "No riders on the roster."
        return "\n".join(lines)

    def render_map(self, riders=(), orders=(), route=None):
        """Render the 8x8-cell street map as ASCII art.

        The canvas has one character per 50 map units, so intersections (every
        100 units) fall on even rows and columns. Legend:
            + intersection, - and | streets, R restaurant, C customer,
            * planned route, A..Z riders.

        Args:
            riders: Riders to draw at their current positions.
            orders: Active orders whose restaurant and customer are drawn.
            route: Optional waypoint list drawn as a connected route.

        Returns:
            Multi-line string containing the map and a legend.
        """
        size = config.MAP_SIZE
        step = 50
        n = size // step + 1
        canvas = [[" "] * n for _ in range(n)]

        for r in range(n):
            for c in range(n):
                if r % 2 == 0 and c % 2 == 0:
                    canvas[r][c] = "+"
                elif r % 2 == 0:
                    canvas[r][c] = "-"
                elif c % 2 == 0:
                    canvas[r][c] = "|"

        def to_cell(x, y):
            col = min(max(int(x) // step, 0), n - 1)
            row = min(max((size - int(y)) // step, 0), n - 1)
            return row, col

        if route:
            for x, y in PathPlanner.sample_points(route, step):
                row, col = to_cell(x, y)
                canvas[row][col] = "*"

        for order in orders:
            row, col = to_cell(*order.res_pos)
            canvas[row][col] = "R"
            row, col = to_cell(*order.cus_pos)
            canvas[row][col] = "C"

        for rider in riders:
            row, col = to_cell(rider.x, rider.y)
            canvas[row][col] = self.rider_symbol(rider.rider_id)

        lines = []
        for r in range(n):
            label = f"{size - r * step:>4} " if r % 2 == 0 else "     "
            lines.append(label + " ".join(canvas[r]))
        axis = "     " + " ".join(
            f"{x:<1}" if (i % 2 == 0) else " " for i, x in enumerate(range(n)))
        lines.append("     " + "x: 0 .. " + str(size) + " (step 100 per node)")
        lines.append("Legend: + intersection  - | streets  R restaurant  C customer  "
                     "* route  A-Z riders")
        return "\n".join(lines)
