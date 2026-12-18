"""Text rendering: ASCII street map, status, order and rider reports."""

import config
from rider import STATE_NAMES


class DisplayManager:
    """Produces plain-text views of the simulation for the command line.

    Map symbols:
        ``+`` road intersection, ``-`` and ``|`` streets, ``=`` and ``:``
        planned route segments, ``*`` route node, ``R`` restaurant,
        ``C`` customer, ``r`` rider, blank space inside a cell.
    """

    def render_map(self, riders, orders=None, route=None):
        """Render the 8x8 cell map as an ASCII string.

        Args:
            riders: Riders to draw.
            orders: Orders whose restaurant and customer points are marked
                (completed orders are skipped).
            route: Optional list of road nodes to draw as a connected line.

        Returns:
            str: Multi-line map with row and column labels and a legend.
        """
        step = config.CELL_SIZE
        cells = config.GRID_CELLS
        size = 2 * cells + 1
        canvas = [[" "] * size for _ in range(size)]

        def node_rc(x, y):
            """Map a coordinate to canvas (row, col); y increases upward."""
            col = int(round(2 * x / step))
            row = int(round(2 * (config.MAP_SIZE - y) / step))
            return row, col

        for i in range(cells + 1):
            for j in range(cells + 1):
                row, col = node_rc(i * step, j * step)
                canvas[row][col] = "+"
                if i < cells:
                    canvas[row][col + 1] = "-"
                if j < cells:
                    canvas[row - 1][col] = "|"

        if route:
            for a, b in zip(route, route[1:]):
                ra, ca = node_rc(*a)
                rb, cb = node_rc(*b)
                if ra == rb:
                    canvas[ra][(ca + cb) // 2] = "="
                else:
                    canvas[(ra + rb) // 2][ca] = ":"
            for point in route:
                row, col = node_rc(*point)
                canvas[row][col] = "*"

        for order in orders or []:
            if order.status == "completed":
                continue
            row, col = node_rc(*order.res_pos)
            canvas[row][col] = "R"
            row, col = node_rc(*order.cus_pos)
            canvas[row][col] = "C"

        for rider in riders:
            row, col = node_rc(rider.x, rider.y)
            canvas[row][col] = "r"

        lines = ["      " + self._column_header(size, cells)]
        for row_index, row in enumerate(canvas):
            if row_index % 2 == 0:
                y_value = config.MAP_SIZE - (row_index // 2) * step
                label = f"{y_value:>4} "
            else:
                label = "     "
            lines.append(label + "".join(row).rstrip())
        lines.append("")
        lines.append("Legend: + intersection  - | streets  = : route  "
                     "* route node")
        lines.append("        R restaurant  C customer  r rider  "
                     "(labels in map units; axes in 100-unit steps)")
        return "\n".join(lines)

    @staticmethod
    def _column_header(size, cells):
        """Build the x-axis index header aligned with the map columns."""
        header = [" "] * size
        for i in range(cells + 1):
            header[2 * i] = str(i)
        return "".join(header)

    def status_text(self, funds, tick, riders, pending_count):
        """Return a snapshot of funds, tick, and every rider.

        Args:
            funds: Current system funds.
            tick: Current simulated tick.
            riders: List of riders.
            pending_count: Number of queued orders.

        Returns:
            str: Formatted status report.
        """
        lines = [
            f"Simulated tick : {tick}",
            f"System funds   : {funds}",
            f"Riders         : {len(riders)}",
            f"Pending orders : {pending_count}",
        ]
        for rider in riders:
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider {rider.rider_id:>3} | pos ({rider.x:>3},{rider.y:>3})"
                f" | {rider.status_name:<11} | orders {order_ids}"
                f" | speed {rider.speed}"
                f"{' | special' if rider.special_case else ''}")
        return "\n".join(lines)

    def orders_text(self, orders):
        """Return a table of order details.

        Args:
            orders: Iterable of :class:`order_model.Order` objects.

        Returns:
            str: Formatted table, or a notice if there are no orders.
        """
        orders = list(orders)
        if not orders:
            return "No orders recorded yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>11} "
                  f"{'Customer':>11} {'Distance':>8} {'Time':>6} "
                  f"{'Rider':>5} {'Status':<11} {'Eff':>6}")
        lines = [header, "-" * len(header)]
        for order in orders:
            rider = "-" if order.rider_id is None else str(order.rider_id)
            taken = "-" if order.time_taken is None else str(order.time_taken)
            eff = "-" if order.efficiency is None \
                else f"{order.efficiency:.2f}"
            lines.append(
                f"{order.id:>4} {order.created_tick:>6} "
                f"{str(order.res_pos):>11} {str(order.cus_pos):>11} "
                f"{order.distance:>8} {taken:>6} {rider:>5} "
                f"{order.status:<11} {eff:>6}")
        return "\n".join(lines)

    def riders_text(self, riders):
        """Return every recorded status change for all riders.

        Args:
            riders: Iterable of riders whose logs are shown.

        Returns:
            str: Chronological event listing.
        """
        events = []
        for rider in riders:
            events.extend(rider.log)
        if not events:
            return "No rider events recorded yet."
        events.sort(key=lambda e: (e["time"], e["rider_id"]))
        lines = []
        for entry in events:
            order_text = "-" if entry["order_id"] is None \
                else str(entry["order_id"])
            state = STATE_NAMES.get(entry["state"], "?")
            lines.append(
                f"[t={entry['time']:>5}] Rider {entry['rider_id']:>3} "
                f"{entry['event']:<22} order={order_text:<5} "
                f"pos=({entry['x']:>3},{entry['y']:>3}) state={state}")
        return "\n".join(lines)
