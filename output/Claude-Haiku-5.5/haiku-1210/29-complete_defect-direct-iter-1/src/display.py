"""Text rendering: ASCII map, status snapshot, order and rider tables."""

import config
from order_model import STATUS_COMPLETED
from path_planner import PathPlanner
from rider import STATE_NAMES


class DisplayManager:
    """Builds the textual output shown to the user.

    Map legend:
        R  rider            S  restaurant (active order)
        C  customer         .  grid cell centre
        #  street segment   *  planned/travelled route
    """

    def _canvas_pos(self, cell):
        """Return the ``(row, col)`` canvas position of a grid cell.

        Row 0 is the top of the map, so higher Y values are drawn higher.
        """
        n = config.SETTINGS["grid_size"]
        cx, cy = cell
        return 2 * (n - 1 - cy), 2 * cx

    def _base_canvas(self):
        """Create the canvas with cell centres and street segments."""
        n = config.SETTINGS["grid_size"]
        size = 2 * n - 1
        canvas = [[" "] * size for _ in range(size)]
        for row in range(size):
            for col in range(size):
                row_even = row % 2 == 0
                col_even = col % 2 == 0
                if row_even and col_even:
                    canvas[row][col] = "."
                elif row_even != col_even:
                    canvas[row][col] = "#"
        return canvas

    def render_map(self, riders=(), orders=(), route=None):
        """Render the 8x8 grid as an ASCII map.

        Args:
            riders: Riders to draw as 'R'.
            orders: Orders whose restaurants ('S') and customers ('C') are
                drawn when not yet completed.
            route: Optional list of ``(x, y)`` positions to draw as a
                connected line graph using '*'.

        Returns:
            Multi-line string containing the map and legend.
        """
        n = config.SETTINGS["grid_size"]
        canvas = self._base_canvas()

        if route:
            cells = [PathPlanner.cell_of(x, y) for x, y in route]
            previous = None
            for cell in cells:
                if previous is not None and cell != previous:
                    if PathPlanner.manhattan(previous, cell) == 1:
                        r1, c1 = self._canvas_pos(previous)
                        r2, c2 = self._canvas_pos(cell)
                        canvas[(r1 + r2) // 2][(c1 + c2) // 2] = "*"
                row, col = self._canvas_pos(cell)
                if canvas[row][col] == ".":
                    canvas[row][col] = "*"
                previous = cell

        for order in orders or []:
            if order.status == STATUS_COMPLETED:
                continue
            row, col = self._canvas_pos(PathPlanner.cell_of(*order.res_pos))
            canvas[row][col] = "S"
            row, col = self._canvas_pos(PathPlanner.cell_of(*order.cus_pos))
            canvas[row][col] = "C"

        for rider in riders or []:
            row, col = self._canvas_pos(PathPlanner.cell_of(rider.x, rider.y))
            canvas[row][col] = "R"

        header = [" "] * (3 + 4 * n)
        for cx in range(n):
            label = str(cx)
            header[3 + 4 * cx:3 + 4 * cx + len(label)] = list(label)
        lines = ["".join(header).rstrip()]
        for row in range(len(canvas)):
            if row % 2 == 0:
                label = f"{n - 1 - row // 2:>2} "
            else:
                label = "   "
            lines.append(label + " ".join(canvas[row]).rstrip())
        lines.append("Legend: R=rider S=restaurant C=customer .=cell #=street *=route")
        lines.append("Columns are X (0-7), rows are Y (7 at top).")
        return "\n".join(lines)

    def format_status(self, tick, funds, riders, pending_count):
        """Return a snapshot of system funds, riders and their orders.

        Args:
            tick: Current simulated tick.
            funds: Current fund balance.
            riders: List of Rider objects.
            pending_count: Number of orders waiting for a rider.

        Returns:
            Multi-line status string.
        """
        lines = [
            f"Simulation tick : {tick}",
            f"System funds    : {funds}",
            f"Riders          : {len(riders)}",
            f"Pending orders  : {pending_count}",
        ]
        if not riders:
            lines.append("  (no riders)")
        for rider in riders:
            orders = ", ".join(f"#{o.id}({o.status})" for o in rider.orders) or "none"
            lines.append(
                f"  Rider #{rider.rider_id:<3} state={STATE_NAMES[rider.state]:<11} "
                f"pos=({rider.x:>3},{rider.y:>3}) speed={rider.speed} orders={orders}"
            )
        return "\n".join(lines)

    def format_orders(self, orders):
        """Return a table of all orders.

        Args:
            orders: Iterable of Order objects.

        Returns:
            Multi-line table string.
        """
        orders = list(orders or [])
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4}  {'Start':>6}  {'Restaurant':<12}  {'Customer':<12}  "
                  f"{'Dist':>5}  {'Time':>5}  {'Rider':>6}  {'Status':<11}")
        lines = [header, "-" * len(header)]
        for order in orders:
            restaurant = f"({order.res_center[0]},{order.res_center[1]})"
            customer = f"({order.cus_center[0]},{order.cus_center[1]})"
            taken = "-" if order.time_taken is None else str(order.time_taken)
            rider = "-" if order.rider_id is None else f"#{order.rider_id}"
            lines.append(
                f"{order.id:>4}  {order.start_tick:>6}  {restaurant:<12}  {customer:<12}  "
                f"{order.distance:>5}  {taken:>5}  {rider:>6}  {order.status:<11}"
            )
        return "\n".join(lines)

    def format_rider_logs(self, riders):
        """Return all rider status-change events ordered by time.

        Args:
            riders: Iterable of Rider objects.

        Returns:
            Multi-line table string.
        """
        entries = []
        for rider in riders or []:
            entries.extend(rider.log)
        if not entries:
            return "No rider events recorded."
        entries.sort(key=lambda e: (e["tick"], e["rider_id"]))
        header = (f"{'Tick':>6}  {'Rider':>6}  {'Event':<22}  {'Order':>6}  "
                  f"{'Position':<12}  State")
        lines = [header, "-" * len(header)]
        for entry in entries:
            order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
            position = f"({entry['x']},{entry['y']})"
            lines.append(
                f"{entry['tick']:>6}  #{entry['rider_id']:<5}  {entry['event']:<22}  "
                f"{order:>6}  {position:<12}  {STATE_NAMES[entry['state']]}"
            )
        return "\n".join(lines)
