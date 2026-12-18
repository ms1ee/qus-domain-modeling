"""Status displays and ASCII map visualisation."""

from grid import GRID_SIZE, cell_index
from order_model import ACTIVE_STATUSES, STATUS_COMPLETED
from rider import STATE_NAMES


def _fmt(point):
    """Format a coordinate tuple as ``(x, y)``."""
    return f"({point[0]}, {point[1]})"


class DisplayManager:
    """Renders system state, order tables, rider logs and the ASCII map."""

    def render_banner(self):
        """Return the welcome banner shown at program start."""
        return ("=" * 60 + "\n"
                "Food Delivery Order Dispatch Simulator\n"
                "Type 'help' for commands. Each 'tick' is one unit of time.\n"
                + "=" * 60)

    def render_map(self, riders=(), orders=()):
        """Render the 8x8 ASCII map.

        Symbols: ``R`` rider, ``S`` restaurant, ``C`` customer, ``#`` street
        cell traversed by an active route, ``.`` empty cell. Each grid cell
        is shown at its centre point.

        Args:
            riders: Riders whose positions are shown.
            orders: Orders whose restaurants, customers and routes are shown.

        Returns:
            A multi-line string.
        """
        canvas = [["." for _ in range(GRID_SIZE)] for _ in range(GRID_SIZE)]
        active = [order for order in orders if order.status in ACTIVE_STATUSES]

        for order in active:
            for point in order.route_points:
                self._mark(canvas, point, "#", overwrite=False)
        for order in active:
            self._mark(canvas, order.res_pos, "S")
            self._mark(canvas, order.cus_pos, "C")
        for rider in riders:
            self._mark(canvas, rider.position, "R")

        lines = ["    " + " ".join(str(i) for i in range(GRID_SIZE))]
        for row in range(GRID_SIZE - 1, -1, -1):
            lines.append(f"{row:>2}  " + " ".join(canvas[row]))
        lines.append("Columns: grid x (0-7). Rows: grid y (0-7). "
                     "100 units per cell.")
        lines.append("Legend: R=rider S=restaurant C=customer "
                     "#=route/street .=empty")
        return "\n".join(lines)

    @staticmethod
    def _mark(canvas, point, symbol, overwrite=True):
        """Place ``symbol`` in the canvas cell containing ``point``."""
        col = cell_index(point[0])
        row = cell_index(point[1])
        if overwrite or canvas[row][col] == ".":
            canvas[row][col] = symbol

    def render_status(self, funds, riders, pending_count, tick):
        """Return the system snapshot shown by the ``status`` command.

        Args:
            funds: Current fund balance.
            riders: List of riders.
            pending_count: Number of orders waiting for a rider.
            tick: Current simulated tick.

        Returns:
            A multi-line string.
        """
        lines = [
            f"Simulated tick: {tick}",
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
            f"Pending orders: {pending_count}",
        ]
        for rider in riders:
            order_ids = [order.id for order in rider.orders] or "none"
            lines.append(
                f"  Rider #{rider.rider_id}: {STATE_NAMES[rider.state]} "
                f"at {_fmt(rider.position)}, speed {rider.speed}, "
                f"orders {order_ids}")
        return "\n".join(lines)

    def render_orders(self, orders):
        """Return a table of all orders.

        Args:
            orders: Iterable of :class:`order_model.Order`.

        Returns:
            A multi-line string.
        """
        orders = list(orders)
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':<12} "
                  f"{'Customer':<12} {'Dist':>6} {'Taken':>6} "
                  f"{'Rider':>6} {'Status':<12}")
        lines = [header, "-" * len(header)]
        for order in orders:
            taken = order.time_taken if order.time_taken is not None else "-"
            rider = order.rider_id if order.rider_id is not None else "-"
            lines.append(
                f"{order.id:>4} {order.start_time:>6} "
                f"{_fmt(order.res_raw):<12} {_fmt(order.cus_raw):<12} "
                f"{order.distance:>6} {str(taken):>6} "
                f"{str(rider):>6} {order.status:<12}")
        return "\n".join(lines)

    def render_riders(self, riders):
        """Return the event history of every rider.

        Args:
            riders: List of riders.

        Returns:
            A multi-line string listing each rider and its log entries.
        """
        if not riders:
            return "No riders in the system."
        lines = []
        for rider in riders:
            lines.append(
                f"Rider #{rider.rider_id} | state: "
                f"{STATE_NAMES[rider.state]} | position {_fmt(rider.position)}"
                f" | speed {rider.speed} | special_case {rider.special_case}")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = entry["order_id"] if entry["order_id"] is not None \
                    else "-"
                lines.append(
                    f"  t={entry['time']:<6} {entry['event']:<20} "
                    f"order={order!s:<5} pos=({entry['x']}, {entry['y']}) "
                    f"state={STATE_NAMES.get(entry['state'], '?')}")
        return "\n".join(lines)

    def render_order_placed(self, order, rider, new_rider):
        """Return the summary printed right after an order is submitted.

        Args:
            order: The created order.
            rider: The assigned rider, or None.
            new_rider: True if a rider was recruited for this order.

        Returns:
            A multi-line string.
        """
        lines = [
            f"Order #{order.id} created at tick {order.start_time}",
            f"Restaurant: input {_fmt(order.res_raw)} -> grid cell centre "
            f"{_fmt(order.res_pos)}",
            f"Customer:   input {_fmt(order.cus_raw)} -> grid cell centre "
            f"{_fmt(order.cus_pos)}",
            f"New rider recruited: {'yes' if new_rider else 'no'}",
        ]
        if rider is not None:
            lines.append(
                f"Assigned to rider #{rider.rider_id} (speed {rider.speed} "
                f"units/tick, delivery distance {order.distance} units)")
        else:
            lines.append("No rider assigned: order is pending.")
        return "\n".join(lines)

    def render_order_result(self, order, rider, elapsed):
        """Return the delivery result shown after a ``start`` command.

        Args:
            order: The order that was simulated.
            rider: The rider that handled the order.
            elapsed: Ticks simulated while waiting for completion.

        Returns:
            A multi-line string.
        """
        lines = [f"Order #{order.id} status: {order.status}"]
        if order.status == STATUS_COMPLETED:
            lines.append(
                f"Start tick {order.start_time}, pickup tick "
                f"{order.pickup_time}, delivered tick {order.complete_time}")
            lines.append(
                f"Time taken: {order.time_taken} ticks | distance "
                f"{order.distance} units | efficiency "
                f"{order.efficiency:.2f} units/tick | income {order.income}")
        else:
            lines.append(f"Still in progress after {elapsed} tick(s).")
        if rider is not None:
            lines.append(
                f"Rider #{rider.rider_id} speed: {rider.speed} units/tick | "
                f"route waypoints recorded: {len(order.route_points)}")
        return "\n".join(lines)

    def render_tick_report(self, tick, completed):
        """Return a one-line-per-event report for the ``tick`` command.

        Args:
            tick: Current tick after advancing.
            completed: Orders completed during the tick.

        Returns:
            A multi-line string.
        """
        lines = [f"Now at tick {tick}."]
        for order in completed:
            lines.append(f"  Order #{order.id} delivered by rider "
                         f"#{order.rider_id} (income {order.income})")
        return "\n".join(lines)

    def render_help(self):
        """Return the command reference."""
        return "\n".join([
            "Commands:",
            "  start [rx ry cx cy]  Place an order (restaurant then customer, 0-800)",
            "  status (s)           Show funds, riders and their orders",
            "  orders (o)           Show all orders",
            "  riders (r)           Show every rider's status change log",
            "  map (m)              Show the ASCII map of active orders and riders",
            "  tick [n] (t)         Advance the simulation by n ticks (default 1)",
            "  save [path] (w)      Save state to a JSON file (default state.json)",
            "  history              Show previously entered commands",
            "  !!                   Repeat the previous command",
            "  help (h, ?)          Show this help",
            "  quit (q) / exit (e)  Leave the program",
        ])
