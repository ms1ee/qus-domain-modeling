"""Status text and ASCII map rendering."""

from constants import LATTICE_MAX, LATTICE_STEP, STATE_NAMES
from path_planner import PathPlanner
import globalvar


class DisplayManager:
    """Formats the system state for the command line."""

    def render_map(self, riders=None, orders=None, route=None):
        """Render the 8x8 grid as ASCII art.

        Symbols: ``+`` street intersection, ``R`` restaurant, ``C`` customer,
        ``.`` empty cell center, ``O`` rider, ``*`` route, ``-``/``|``
        segments. The top row is y=800 and the left column is x=0.

        Args:
            riders: Riders to draw (defaults to the global rider list).
            orders: Orders whose locations are marked (defaults to all).
            route: Optional polyline of points to highlight.

        Returns:
            The map as a multi-line string.
        """
        if riders is None:
            riders = globalvar.get_value("riders", []) or []
        if orders is None:
            orders = globalvar.get_value("orders", []) or []

        n = LATTICE_MAX
        size = 2 * n + 1
        canvas = [[" "] * size for _ in range(size)]

        restaurants = {o.res_pos for o in orders if o.status != "completed"}
        customers = {o.cus_pos for o in orders if o.status != "completed"}

        def cell(i, j):
            return 2 * (n - j), 2 * i

        for i in range(n + 1):
            for j in range(n + 1):
                x, y = i * LATTICE_STEP, j * LATTICE_STEP
                row, col = cell(i, j)
                if PathPlanner.is_street(x, y):
                    char = "+"
                elif (x, y) in restaurants:
                    char = "R"
                elif (x, y) in customers:
                    char = "C"
                else:
                    char = "."
                canvas[row][col] = char

        for i in range(n + 1):
            for j in range(n + 1):
                row, col = cell(i, j)
                if i < n:
                    canvas[row][col + 1] = "-"
                if j < n:
                    canvas[row - 1][col] = "|"

        if route:
            points = [PathPlanner.snap_point(p) for p in route]
            for x, y in points:
                row, col = cell(x // LATTICE_STEP, y // LATTICE_STEP)
                if canvas[row][col] not in "RCO":
                    canvas[row][col] = "*"
            for (xa, ya), (xb, yb) in zip(points, points[1:]):
                ra, ca = cell(xa // LATTICE_STEP, ya // LATTICE_STEP)
                rb, cb = cell(xb // LATTICE_STEP, yb // LATTICE_STEP)
                row = (ra + rb) // 2
                col = (ca + cb) // 2
                if canvas[row][col] in "-|":
                    canvas[row][col] = "*"

        for rider in riders:
            i = min(n, max(0, round(rider.x / LATTICE_STEP)))
            j = min(n, max(0, round(rider.y / LATTICE_STEP)))
            row, col = cell(i, j)
            canvas[row][col] = "O"

        lines = []
        for row in range(size):
            if row % 2 == 0:
                y_value = (n - row // 2) * LATTICE_STEP
                label = f"{y_value:>4} "
            else:
                label = "     "
            lines.append(label + "".join(canvas[row]))
        lines.append("     x: 0 .. 800 (left to right, 50 units per character pair)")
        lines.append(self.legend())
        return "\n".join(lines)

    @staticmethod
    def legend():
        """Return the map symbol legend."""
        return ("Legend: + street  R restaurant  C customer  . cell center  "
                "O rider  * route")

    def format_status(self, funds, riders, issues=None):
        """Return the system snapshot text.

        Args:
            funds: Current fund balance.
            riders: List of riders.
            issues: Optional list of consistency issues.

        Returns:
            Multi-line status text.
        """
        lines = [f"System funds: {funds}", f"Riders: {len(riders)}"]
        for rider in riders:
            order_ids = [o.id for o in rider.orders] or "none"
            lines.append(
                f"  Rider {rider.rider_id}: position=({rider.x}, {rider.y}) "
                f"state={STATE_NAMES.get(rider.state, rider.state)} "
                f"orders={order_ids} speed={rider.speed}"
                f"{' [special]' if rider.special_case else ''}"
            )
        if issues:
            lines.append("Consistency issues:")
            lines.extend(f"  - {issue}" for issue in issues)
        else:
            lines.append("Consistency: OK")
        return "\n".join(lines)

    def format_orders(self, orders):
        """Return a table-like listing of all orders.

        Args:
            orders: Iterable of ``Order`` objects.

        Returns:
            Multi-line text.
        """
        orders = list(orders)
        if not orders:
            return "No orders yet."
        lines = []
        for o in orders:
            rider = o.rider_id if o.rider_id is not None else "-"
            time_taken = o.time_taken if o.time_taken is not None else "-"
            efficiency = o.efficiency if o.efficiency is not None else "-"
            lines.append(
                f"Order {o.id}: start_tick={o.created_tick} "
                f"restaurant={o.res_pos} customer={o.cus_pos} "
                f"distance={o.distance} status={o.status} rider={rider} "
                f"time_taken={time_taken} efficiency={efficiency}"
            )
        return "\n".join(lines)

    def format_rider_log(self, riders):
        """Return all rider status-change records in chronological order.

        Args:
            riders: Iterable of ``Rider`` objects.

        Returns:
            Multi-line text.
        """
        entries = []
        for rider in riders:
            entries.extend(rider.log)
        if not entries:
            return "No rider events recorded."
        entries.sort(key=lambda e: (e["tick"], e["rider_id"]))
        lines = []
        for e in entries:
            order_id = e["order_id"] if e["order_id"] is not None else "-"
            lines.append(
                f"[tick {e['tick']:>4}] Rider {e['rider_id']:>2} | "
                f"{e['event']:<22} | order={order_id} | "
                f"pos=({e['x']}, {e['y']}) | "
                f"state={STATE_NAMES.get(e['state'], e['state'])}"
            )
        return "\n".join(lines)

    def format_help(self):
        """Return the command help text."""
        return "\n".join([
            "Commands:",
            "  start [rx ry cx cy]  (n)  Create an order; prompts if no args",
            "  status               (s)  Funds, riders and their orders",
            "  orders               (o)  All order details",
            "  riders               (r)  Rider status-change log",
            "  map                  (m)  Show the ASCII map",
            "  tick [n]             (t)  Advance the simulation n ticks (default 1)",
            "  history              (hist) Show command history",
            "  help                 (h)  Show this help",
            "  quit / exit          (q)  Exit the program",
            "  !!                        Repeat the last command",
            "Coordinates are integers in 0-800.",
        ])
