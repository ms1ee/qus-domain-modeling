"""Status display and ASCII map visualisation."""

from path_planner import path_length

CELLS = 8
CANVAS = CELLS * 2 + 1  # streets and cell centers on a 17x17 character canvas
UNIT_PER_CANVAS = 50    # 800 units / 16 canvas steps


class DisplayManager:
    """Formats status, order and rider information and renders the map.

    Map legend:
        R rider, S restaurant, C customer, * route, # street, . cell center.
    """

    LEGEND = "Legend: R rider | S restaurant | C customer | * route | # street | . cell"

    def render_map(self, riders=(), orders=(), routes=()):
        """Render the 8x8 grid map as ASCII text.

        Each 100x100 cell is drawn as one '.' at its center; streets (grid
        lines) are drawn as '#'. Routes are drawn as connected '*' segments.

        Args:
            riders: Riders to mark with 'R'.
            orders: Orders whose restaurant ('S') and customer ('C') are shown.
            routes: Iterables of waypoints, each starting from the rider
                position used for planning (the first point of each route
                is connected from its start point, given as the first element
                of the tuple ``(start, points)``).

        Returns:
            Multi-line string containing the map.
        """
        grid = [["#" if (r % 2 == 0 or c % 2 == 0) else "."
                 for c in range(CANVAS)] for r in range(CANVAS)]
        for route in routes:
            if not route:
                continue
            start, points = route
            prev = start
            for point in points:
                self._draw_segment(grid, prev, point)
                prev = point
        for order in orders:
            self._put(grid, order.res_pos, "S")
            self._put(grid, order.cus_pos, "C")
        for rider in riders:
            self._put(grid, rider.position, "R")

        lines = ["    x: 0 (left) .. 800 (right), y: 0 (top) .. 800 (bottom)"]
        lines.append("   " + "".join(str((c * UNIT_PER_CANVAS) // 100 % 10)
                                     if c % 2 == 0 else " "
                                     for c in range(CANVAS)))
        for r, row in enumerate(grid):
            label = f"{(r * UNIT_PER_CANVAS):>3}"
            lines.append(label + " " + "".join(row))
        lines.append(self.LEGEND)
        return "\n".join(lines)

    @staticmethod
    def _to_canvas(point):
        """Convert a map coordinate to (column, row) on the canvas."""
        return point[0] // UNIT_PER_CANVAS, point[1] // UNIT_PER_CANVAS

    def _put(self, grid, point, symbol):
        """Place a symbol at the canvas position of ``point``."""
        col, row = self._to_canvas(point)
        if 0 <= row < CANVAS and 0 <= col < CANVAS:
            grid[row][col] = symbol

    def _draw_segment(self, grid, a, b):
        """Draw an axis-aligned route segment from a to b using '*'."""
        c0, r0 = self._to_canvas(a)
        c1, r1 = self._to_canvas(b)
        if r0 == r1:
            for c in range(min(c0, c1), max(c0, c1) + 1):
                grid[r0][c] = "*"
        elif c0 == c1:
            for r in range(min(r0, r1), max(r0, r1) + 1):
                grid[r][c0] = "*"
        else:
            # Non-axis segment (should not occur): horizontal then vertical.
            for c in range(min(c0, c1), max(c0, c1) + 1):
                grid[r0][c] = "*"
            for r in range(min(r0, r1), max(r0, r1) + 1):
                grid[r][c1] = "*"

    def format_status(self, snapshot):
        """Format the system snapshot for the 'status' command.

        Args:
            snapshot: dict with keys "tick", "funds", "riders".

        Returns:
            Multi-line string.
        """
        riders = snapshot["riders"]
        lines = [
            f"Tick: {snapshot['tick']}",
            f"System funds: {snapshot['funds']}",
            f"Riders: {len(riders)}",
        ]
        for rider in riders:
            order_ids = [str(o.id) for o in rider.orders] or ["none"]
            lines.append(
                f"  Rider #{rider.rider_id}: pos=({rider.x},{rider.y}) "
                f"state={rider.state_name()} speed={rider.speed} "
                f"orders=[{', '.join(order_ids)}]")
        if not riders:
            lines.append("  No riders yet.")
        return "\n".join(lines)

    def format_orders(self, orders):
        """Format order details for the 'orders' command.

        Args:
            orders: Iterable of Order objects.

        Returns:
            Multi-line string table.
        """
        orders = list(orders)
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Dist':>6} {'Taken':>6} {'Rider':>6} {'Status':<11}")
        lines = [header, "-" * len(header)]
        for o in orders:
            taken = str(o.time_taken) if o.time_taken is not None else "-"
            rider = f"#{o.rider_id}" if o.rider_id is not None else "-"
            lines.append(
                f"{o.id:>4} {o.start_time:>6} "
                f"{str(o.res_input):>12} {str(o.cus_input):>12} "
                f"{o.distance:>6} {taken:>6} {rider:>6} {o.status:<11}")
        return "\n".join(lines)

    def format_riders(self, riders):
        """Format every recorded status change for all riders.

        Args:
            riders: Iterable of Rider objects.

        Returns:
            Multi-line string.
        """
        riders = list(riders)
        if not riders:
            return "No riders yet."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} (speed {rider.speed}):")
            for entry in rider.log:
                order = entry["order_id"] if entry["order_id"] is not None else "-"
                state = {0: "idle", 1: "picking up", 2: "delivering"}.get(
                    entry["state"], "unknown")
                lines.append(
                    f"  t={entry['tick']:>5} {entry['event']:<22} "
                    f"order={order!s:<5} pos=({entry['x']},{entry['y']}) "
                    f"state={state}")
        return "\n".join(lines)

    def format_submission(self, result, raw_res, raw_cus):
        """Format the response to an accepted 'start' command.

        Args:
            result: dict returned by OrderManager.submit_order.
            raw_res: Restaurant coordinate as entered.
            raw_cus: Customer coordinate as entered.

        Returns:
            Multi-line string.
        """
        order = result["order"]
        rider = result["rider"]
        new_rider = "yes" if result["new_rider"] else "no"
        return "\n".join([
            f"Order #{order.id} accepted.",
            f"Restaurant: input {tuple(raw_res)} -> grid center {order.res_pos}",
            f"Customer:   input {tuple(raw_cus)} -> grid center {order.cus_pos}",
            f"New rider added: {new_rider}",
            f"Assigned rider: #{rider.rider_id} at ({rider.x},{rider.y}), "
            f"speed {rider.speed} units/tick, state {rider.state_name()}",
            f"Projected route length: {result['distance']} units, "
            f"estimated time: {result['eta']} ticks",
        ])

    def format_rider_summary(self, rider):
        """Return a one-line summary for a rider."""
        return (f"Rider #{rider.rider_id} ({rider.x},{rider.y}) "
                f"{rider.state_name()}")

    def help_text(self):
        """Return the help text listing commands and shortcuts."""
        return "\n".join([
            "Commands:",
            "  start [rx ry cx cy]  submit an order (restaurant, customer)  [s]",
            "  status               show funds, riders and their orders  [st]",
            "  orders               list all orders  [o]",
            "  riders               list every rider status change  [r]",
            "  map                  show the ASCII grid map  [m]",
            "  tick [n]             advance simulated time by n ticks  [t]",
            "  save [path]          save state to a JSON file  [sv]",
            "  history              show recent commands",
            "  help                 show this help  [h, ?]",
            "  quit / exit          leave the program  [q, x]",
            "Coordinates are integers in 0-800.",
            "Each command is followed by one simulated tick.",
        ])
