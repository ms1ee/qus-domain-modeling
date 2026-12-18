"""Display helpers: status text, order and rider tables, and the ASCII map.

The ASCII map shows the 8x8 cell grid. Cell centres are drawn on even
row/column indices, and street segments between cells are drawn on odd
indices. Symbols: 'R' rider, 'S' restaurant, 'C' customer, '.' cell,
'#' street, '+' intersection, '*' route line.
"""

import config
from path_planner import PathPlanner, manhattan
from rider import STATE_NAMES


def _axis_index(value):
    """Map a raw coordinate to a canvas index.

    The mapping places cell centres at even indices and grid lines at odd
    indices: ``idx = round(value / (CELL/2)) - 1``, clamped to the canvas.

    Args:
        value: Raw coordinate (0-800).

    Returns:
        Canvas index in ``0..2*GRID_SIZE-2``.
    """
    size = 2 * config.GRID_SIZE - 1
    idx = int(value * 2 / config.CELL_SIZE + 0.5) - 1
    return max(0, min(size - 1, idx))


class DisplayManager:
    """Formats simulator output for the command line."""

    def render_map(self, riders=(), orders=(), route=None):
        """Render the ASCII map.

        Args:
            riders: Riders whose current positions are shown as 'R'.
            orders: Orders whose restaurants ('S') and customers ('C') are shown.
            route: Optional list of positions drawn as a connected line ('*').

        Returns:
            Multi-line string containing the map and a legend.
        """
        size = 2 * config.GRID_SIZE - 1
        canvas = []
        for r in range(size):
            row = []
            for c in range(size):
                if r % 2 == 0 and c % 2 == 0:
                    row.append('.')
                elif r % 2 == 1 and c % 2 == 1:
                    row.append('+')
                else:
                    row.append('#')
            canvas.append(row)

        def mark(point, symbol):
            col = _axis_index(point[0])
            row = _axis_index(point[1])
            canvas[row][col] = symbol

        if route:
            points = [tuple(p) for p in route]
            for a, b in zip(points, points[1:]):
                if a[0] == b[0]:
                    lo, hi = sorted((_axis_index(a[1]), _axis_index(b[1])))
                    col = _axis_index(a[0])
                    for row in range(lo, hi + 1):
                        canvas[row][col] = '*'
                elif a[1] == b[1]:
                    lo, hi = sorted((_axis_index(a[0]), _axis_index(b[0])))
                    row = _axis_index(a[1])
                    for col in range(lo, hi + 1):
                        canvas[row][col] = '*'
            if points:
                mark(points[0], '*')
                mark(points[-1], '*')

        for order in orders:
            mark(order.res_center, 'S')
            mark(order.cus_center, 'C')
        for rider in riders:
            mark(rider.position, 'R')

        lines = ["    " + "".join(str(c // 2) if c % 2 == 0 else " "
                                   for c in range(size))]
        for r in range(size):
            prefix = f"{r // 2} " if r % 2 == 0 else "  "
            lines.append(prefix + " " + "".join(canvas[r]))
        lines.append("Legend: R=Rider S=Restaurant C=Customer "
                     ".=cell #=street +=intersection *=route")
        return "\n".join(lines)

    def format_status(self, funds, riders, active_orders):
        """Build the status snapshot text.

        Args:
            funds: Current system funds.
            riders: List of Rider objects.
            active_orders: List of uncompleted Order objects.

        Returns:
            Multi-line status string.
        """
        lines = [
            "=== System Status ===",
            f"System funds  : {funds}",
            f"Rider count   : {len(riders)}",
            f"Active orders : {len(active_orders)}",
        ]
        for rider in riders:
            order_text = ", ".join(f"#{o.id}({o.status})" for o in rider.orders) or "none"
            lines.append(
                f"  Rider {rider.rider_id:>3} | pos ({rider.x},{rider.y}) | "
                f"{STATE_NAMES.get(rider.state, 'unknown'):<11} | "
                f"speed {rider.speed} | orders: {order_text}")
        return "\n".join(lines)

    def format_orders(self, orders):
        """Build a table of order details.

        Args:
            orders: Iterable of Order objects.

        Returns:
            Multi-line table string.
        """
        orders = list(orders)
        if not orders:
            return "No orders yet."
        header = (f"{'ID':<5}{'Start':<8}{'Restaurant':<14}{'Customer':<14}"
                  f"{'Distance':<10}{'Time':<7}{'Rider':<7}{'Status':<12}")
        lines = ["=== Orders ===", header, "-" * len(header)]
        for o in orders:
            time_text = str(o.time_taken) if o.time_taken is not None else "-"
            rider_text = str(o.rider_id) if o.rider_id is not None else "-"
            lines.append(
                f"{o.id:<5}{o.start_time:<8}{str(o.res_pos):<14}{str(o.cus_pos):<14}"
                f"{o.distance:<10}{time_text:<7}{rider_text:<7}{o.status:<12}")
        return "\n".join(lines)

    def format_riders(self, riders):
        """Build the chronological status-change log for all riders.

        Args:
            riders: Iterable of Rider objects.

        Returns:
            Multi-line string of log entries.
        """
        entries = []
        for rider in riders:
            entries.extend(rider.log)
        if not entries:
            return "No rider events recorded."
        entries.sort(key=lambda e: (e.get("tick", 0), e.get("rider_id", 0)))
        lines = ["=== Rider Event Log ==="]
        for e in entries:
            order_text = e["order_id"] if e["order_id"] is not None else "-"
            lines.append(
                f"[tick {e.get('tick', 0):>5}] Rider {e.get('rider_id', '?'):>3} | "
                f"{e['event']:<20} | order {order_text} | "
                f"pos ({e.get('x')},{e.get('y')}) | "
                f"state {STATE_NAMES.get(e.get('state', 0), 'unknown')}")
        return "\n".join(lines)

    def format_order_result(self, result):
        """Build the summary shown after an order is processed.

        Args:
            result: Dictionary returned by SystemManager.process_order.

        Returns:
            Multi-line summary string.
        """
        order = result["order"]
        rider = result["rider"]
        travelled = PathPlanner.route_length(order.route[0], order.route[1:]) \
            if order.route else 0
        efficiency = order.efficiency if order.efficiency is not None else 0
        lines = [
            f"Order #{order.id} created at tick {order.start_time}.",
            f"  Restaurant input {tuple(order.res_pos)} -> grid centre {order.res_center}",
            f"  Customer   input {tuple(order.cus_pos)} -> grid centre {order.cus_center}",
            f"  New rider recruited : {'yes' if result['new_rider'] else 'no'}",
            f"  Assigned rider      : {rider.rider_id} (speed {rider.speed} units/tick)",
            f"  Distance (centres)  : {order.distance}",
            f"  Travelled           : {travelled} units",
            f"  Time taken          : {result['ticks']} tick(s)",
            f"  Delivery efficiency : {efficiency} units/tick",
            f"  Status              : {order.status}",
        ]
        return "\n".join(lines)

    def format_tick(self, tick, riders):
        """Build a short summary after manual ticks.

        Args:
            tick: Current simulated tick.
            riders: List of Rider objects.

        Returns:
            Summary string.
        """
        busy = sum(1 for r in riders if r.state != 0)
        return f"Current tick: {tick} | riders: {len(riders)} | busy: {busy}"

    def format_history(self, history):
        """Format the input command history.

        Args:
            history: List of command strings.

        Returns:
            Numbered history string.
        """
        if not history:
            return "No command history."
        return "\n".join(f"{i:>3}  {cmd}" for i, cmd in enumerate(history, 1))
