"""Status text formatting and ASCII map rendering.

Map layout: the 800x800 map is drawn on a 17x17 character canvas, one
character per 50 units. Street lines (multiples of 100) fall on even indexes,
cell centres (50 + 100k) on odd indexes, so streets render as '#' and cell
interiors as '.'.
"""

from rider import STATE_NAMES

CANVAS_SIZE = 17
UNITS_PER_CHAR = 50
LEGEND = ("Legend: R=rider  S=restaurant  C=customer  "
          "#=street  .=empty  *=route")


def _to_index(value):
    """Map a coordinate in 0-800 to a canvas index (0-16)."""
    return max(0, min(CANVAS_SIZE - 1, (int(value) + UNITS_PER_CHAR // 2) // UNITS_PER_CHAR))


class DisplayManager:
    """Produces human-readable text for the command line interface."""

    # ------------------------------------------------------------------ #
    # Map rendering
    # ------------------------------------------------------------------ #
    def render_map(self, riders=(), restaurants=(), customers=(), route=()):
        """Render the 8x8 ASCII map.

        Args:
            riders: Iterable of Rider objects (drawn as 'R').
            restaurants: Iterable of (x, y) restaurant points ('S').
            customers: Iterable of (x, y) customer points ('C').
            route: Ordered (x, y) waypoints drawn as connected '*' segments.

        Returns:
            Multi-line string containing the map.
        """
        canvas = [
            ["#" if (row % 2 == 0 or col % 2 == 0) else "."
             for col in range(CANVAS_SIZE)]
            for row in range(CANVAS_SIZE)
        ]
        self._draw_route(canvas, route)
        for x, y in customers:
            self._put(canvas, x, y, "C")
        for x, y in restaurants:
            self._put(canvas, x, y, "S")
        for rider in riders:
            self._put(canvas, rider.x, rider.y, "R")

        lines = []
        header = [" "] * CANVAS_SIZE
        for cell in range(8):
            header[2 * cell + 1] = str(cell)
        lines.append("  " + " ".join(header))
        for row in range(CANVAS_SIZE):
            label = str(row // 2) if row % 2 == 1 else " "
            lines.append(f"{label} " + " ".join(canvas[row]))
        lines.append(LEGEND)
        return "\n".join(lines)

    @staticmethod
    def _put(canvas, x, y, symbol):
        """Place a marker symbol at the canvas position of (x, y)."""
        canvas[_to_index(y)][_to_index(x)] = symbol

    @staticmethod
    def _mark_route(canvas, row, col):
        """Mark a route cell with '*' unless a marker already occupies it."""
        if canvas[row][col] in ("#", "."):
            canvas[row][col] = "*"

    def _draw_route(self, canvas, route):
        """Draw connected line segments for the waypoints of a route."""
        points = [(_to_index(x), _to_index(y)) for x, y in route]
        for (c1, r1), (c2, r2) in zip(points, points[1:]):
            if r1 == r2:
                for col in range(min(c1, c2), max(c1, c2) + 1):
                    self._mark_route(canvas, r1, col)
            elif c1 == c2:
                for row in range(min(r1, r2), max(r1, r2) + 1):
                    self._mark_route(canvas, row, c1)
            else:
                self._mark_route(canvas, r1, c1)
                self._mark_route(canvas, r2, c2)

    # ------------------------------------------------------------------ #
    # Text reports
    # ------------------------------------------------------------------ #
    @staticmethod
    def format_status(funds, tick, riders, pending_count):
        """Format the system snapshot shown by the ``status`` command.

        Args:
            funds: Current fund balance.
            tick: Current simulated time.
            riders: List of Rider objects.
            pending_count: Number of orders waiting for a rider.

        Returns:
            Multi-line string.
        """
        lines = [
            f"Simulation tick : {tick}",
            f"System funds    : {funds}",
            f"Riders          : {len(riders)}",
            f"Pending orders  : {pending_count}",
        ]
        for rider in riders:
            order_ids = [o.id for o in rider.orders]
            flag = " [special case: waiting]" if rider.special_case else ""
            lines.append(
                f"  Rider {rider.rider_id}: {rider.state_name} "
                f"at ({rider.x},{rider.y}) speed={rider.speed} "
                f"orders={order_ids}{flag}"
            )
        return "\n".join(lines)

    @staticmethod
    def format_orders(orders):
        """Format the order table shown by the ``orders`` command.

        Args:
            orders: Iterable of Order objects.

        Returns:
            Multi-line string.
        """
        orders = list(orders)
        if not orders:
            return "No orders yet."
        lines = []
        for order in orders:
            time_taken = "-" if order.time_taken is None else f"{order.time_taken} ticks"
            rider = "-" if order.rider_id is None else str(order.rider_id)
            lines.append(
                f"Order {order.id}: start=t{order.start_time} "
                f"restaurant={order.res_pos} customer={order.cus_pos} "
                f"distance={order.distance} time={time_taken} "
                f"rider={rider} status={order.status}"
            )
        return "\n".join(lines)

    @staticmethod
    def format_rider_logs(riders):
        """Format the status change history of every rider.

        Args:
            riders: List of Rider objects.

        Returns:
            Multi-line string.
        """
        if not riders:
            return "No riders yet."
        lines = []
        for rider in riders:
            lines.append(f"Rider {rider.rider_id} (speed {rider.speed}):")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else str(entry["order_id"])
                state = STATE_NAMES.get(entry["state"], "unknown")
                lines.append(
                    f"  t={entry['time']} {entry['event']} order={order} "
                    f"pos=({entry['x']},{entry['y']}) state={state}"
                )
        return "\n".join(lines)

    @staticmethod
    def format_events(events):
        """Format the events produced by one or more simulation ticks.

        Args:
            events: List of event dictionaries from SystemManager.tick.

        Returns:
            Multi-line string (empty string when there are no events).
        """
        lines = []
        for event in events:
            order = "-" if event["order_id"] is None else str(event["order_id"])
            lines.append(
                f"  [t={event['time']}] rider {event['rider_id']}: "
                f"{event['event']} order={order} at ({event['x']},{event['y']})"
            )
        return "\n".join(lines)

    @staticmethod
    def format_help():
        """Return the help text listing all commands and shortcuts."""
        return "\n".join([
            "Commands:",
            "  start [rx ry cx cy]  Create an order (restaurant, then customer)   [s]",
            "  status               Show funds, riders and their orders          [st]",
            "  orders               Show all orders and their details            [o]",
            "  riders               Show every rider status change log           [r]",
            "  map                  Show the map with riders and active orders   [m]",
            "  tick [n]             Advance simulated time by n ticks (default 1) [t]",
            "  drain                Advance time until all orders are completed  [d]",
            "  save [file]          Save state to JSON                            [sv]",
            "  load [file]          Load state from JSON                          [ld]",
            "  history              Show command history                          [hist]",
            "  help                 Show this help                                [h, ?]",
            "  quit / exit          Leave the program                             [q, x]",
            "Shortcut: '!!' repeats the previous command.",
        ])
