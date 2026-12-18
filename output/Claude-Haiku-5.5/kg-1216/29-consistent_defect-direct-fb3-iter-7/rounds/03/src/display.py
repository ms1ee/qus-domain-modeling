"""Status display and ASCII map rendering."""

from rider import STATE_NAMES

CANVAS_SIZE = 17          # 0..800 at 50-unit resolution
CELL_UNITS = 50


class DisplayManager:
    """Builds text output for status, order, rider log and map views."""

    def format_status(self, funds: int, sim_time: int, riders: list) -> str:
        """Return a snapshot of funds and every rider.

        Args:
            funds: Current system funds.
            sim_time: Current simulation tick.
            riders: List of riders.

        Returns:
            Multi-line status text.
        """
        idle = sum(1 for rider in riders if rider.state == 0)
        lines = [
            f"=== System Status (tick {sim_time}) ===",
            f"System funds : {funds}",
            f"Riders       : {len(riders)} (idle: {idle})",
        ]
        if not riders:
            lines.append("  No riders yet.")
        for rider in riders:
            order_ids = [str(order.id) for order in rider.orders
                         if order.status != "completed"]
            lines.append(
                f"  Rider #{rider.rider_id:<3} at ({rider.x}, {rider.y})  "
                f"state: {STATE_NAMES.get(rider.state, 'unknown'):<11} "
                f"active orders: {len(order_ids)}"
                + (f" [{', '.join(order_ids)}]" if order_ids else "")
            )
        return "\n".join(lines)

    def format_orders(self, orders: list) -> str:
        """Return a table of all orders.

        Args:
            orders: List of ``Order`` objects.

        Returns:
            Multi-line table text.
        """
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'start':>6} {'restaurant':>12} {'customer':>12} "
                  f"{'distance':>9} {'taken':>6} {'rider':>6} {'status':<11} {'eff':>6}")
        lines = [header, "-" * len(header)]
        for order in orders:
            rider = f"#{order.rider_id}" if order.rider_id is not None else "-"
            taken = "-" if order.time_taken is None else str(order.time_taken)
            eff = "-" if order.efficiency is None else f"{order.efficiency:.2f}"
            lines.append(
                f"{order.id:>4} {order.start_time:>6} {str(order.res_pos):>12} "
                f"{str(order.cus_pos):>12} {order.distance:>9} {taken:>6} "
                f"{rider:>6} {order.status:<11} {eff:>6}"
            )
        return "\n".join(lines)

    def format_rider_log(self, riders: list) -> str:
        """Return every recorded status change for all riders.

        Args:
            riders: List of riders.

        Returns:
            Multi-line log text ordered by rider then time.
        """
        if not riders:
            return "No riders yet."
        lines = []
        for rider in riders:
            lines.append(f"--- Rider #{rider.rider_id} ---")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = f"order #{entry['order_id']}" if entry["order_id"] is not None else "-"
                lines.append(
                    f"  t={entry['time']:<5} {entry['event']:<22} {order:<12} "
                    f"at ({entry['x']}, {entry['y']}) state={STATE_NAMES.get(entry['state'], '?')}"
                )
        return "\n".join(lines)

    @staticmethod
    def _to_cell(x: int, y: int) -> tuple:
        """Convert map units to canvas character coordinates."""
        cx = min(max(round(x / CELL_UNITS), 0), CANVAS_SIZE - 1)
        cy = min(max(round(y / CELL_UNITS), 0), CANVAS_SIZE - 1)
        return cx, cy

    @staticmethod
    def _segment_cells(c1: tuple, c2: tuple) -> list:
        """Return canvas cells along an axis-aligned segment."""
        if c1[0] == c2[0]:
            lo, hi = sorted((c1[1], c2[1]))
            return [(c1[0], cy) for cy in range(lo, hi + 1)]
        if c1[1] == c2[1]:
            lo, hi = sorted((c1[0], c2[0]))
            return [(cx, c1[1]) for cx in range(lo, hi + 1)]
        return [c1, c2]

    def render_map(self, riders: list, orders: list, route: list = None) -> str:
        """Render the ASCII map.

        Symbols: ``R`` rider, ``S`` restaurant, ``C`` customer, ``#`` street,
        ``.`` empty space, ``*`` planned route. Each character covers 50 units,
        so the 800x800 map is drawn on a 17x17 canvas with y increasing downward.

        Args:
            riders: Riders to plot.
            orders: Orders whose restaurant and customer points are plotted
                (only active orders are shown).
            route: Optional list of ``(x, y)`` waypoints to draw as a line.

        Returns:
            Multi-line string.
        """
        size = CANVAS_SIZE
        canvas = [["#" if (cx % 2 == 0 or cy % 2 == 0) else "."
                   for cx in range(size)] for cy in range(size)]

        if route:
            for (x1, y1), (x2, y2) in zip(route, route[1:]):
                for cx, cy in self._segment_cells(self._to_cell(x1, y1),
                                                  self._to_cell(x2, y2)):
                    if canvas[cy][cx] in "#.":
                        canvas[cy][cx] = "*"

        for order in orders:
            if not order.is_active():
                continue
            rx, ry = self._to_cell(*order.res_pos)
            cx, cy = self._to_cell(*order.cus_pos)
            canvas[ry][rx] = "S"
            canvas[cy][cx] = "C"

        for rider in riders:
            rx, ry = self._to_cell(rider.x, rider.y)
            canvas[ry][rx] = "R"

        lines = ["Map (800x800, 1 char = 50 units, x right, y down)"]
        lines.extend("".join(row) for row in canvas)
        lines.append("Legend: R rider  S restaurant  C customer  # street  "
                     ". empty  * route")
        return "\n".join(lines)
