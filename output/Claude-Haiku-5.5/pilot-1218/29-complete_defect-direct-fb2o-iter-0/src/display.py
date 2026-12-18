"""Status displays and ASCII map visualisation."""

from path_planner import PathPlanner
from order_model import ORDER_CANCELLED, ORDER_COMPLETED
import config


class DisplayManager:
    """Builds text output for the command-line interface."""

    @staticmethod
    def _cell_row(cy):
        """Return the canvas row index for a cell's Y index."""
        return 2 * (config.GRID_SIZE - 1 - cy)

    def _mark(self, canvas, point, symbol):
        """Place a symbol on the canvas at the cell containing ``point``."""
        cx, cy = PathPlanner.cell_of(*point)
        canvas[self._cell_row(cy)][2 * cx] = symbol

    def render_map(self, riders=(), orders=(), route_cells=None):
        """Render the 8x8 grid as ASCII.

        Symbols:
            '.' empty cell, 'S' restaurant, 'C' customer, 'R' rider,
            '#' planned street segment between two cells.

        Args:
            riders (iterable[Rider]): Riders to display.
            orders (iterable[Order]): Orders whose endpoints are displayed.
            route_cells (list[tuple[int, int]] | None): Route to highlight.

        Returns:
            str: Multi-line map text.
        """
        n = config.GRID_SIZE
        size = 2 * n - 1
        canvas = [[" "] * size for _ in range(size)]
        for cx in range(n):
            for cy in range(n):
                canvas[self._cell_row(cy)][2 * cx] = "."

        for a, b in PathPlanner.segments(route_cells or []):
            col = a[0] + b[0]
            row = (n - 1 - a[1]) + (n - 1 - b[1])
            canvas[row][col] = "#"

        for order in orders:
            if order.status in (ORDER_COMPLETED, ORDER_CANCELLED):
                continue
            self._mark(canvas, order.res_pos, "S")
            self._mark(canvas, order.cus_pos, "C")

        for rider in riders:
            self._mark(canvas, rider.position, "R")

        lines = ["   " + "".join(str(c // 2) if c % 2 == 0 else " " for c in range(size))]
        for row in range(size):
            if row % 2 == 0:
                label = f"{n - 1 - row // 2:>2} "
            else:
                label = "   "
            lines.append(label + "".join(canvas[row]))
        lines.append("Legend: R=rider S=restaurant C=customer .=empty #=planned route")
        return "\n".join(lines)

    def render_status(self, funds, tick, riders, active_orders):
        """Render a snapshot of funds, time, riders and active orders.

        Returns:
            str: Status text.
        """
        lines = [
            "=== System Status ===",
            f"Tick: {tick}",
            f"Funds: {funds}",
            f"Riders: {len(riders)}",
        ]
        for rider in riders:
            order_ids = [f"#{o.id}({o.status})" for o in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id}: pos=({rider.x},{rider.y}) "
                f"state={rider.state_name} orders={order_ids if order_ids else '[]'}"
            )
        lines.append(f"Active orders: {len(active_orders)}")
        return "\n".join(lines)

    def render_orders(self, orders):
        """Render a table of all orders.

        Returns:
            str: Table text.
        """
        if not orders:
            return "No orders recorded."
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Dist':>6} {'Taken':>6} {'Rider':>6} {'Status':<12}"
        )
        lines = [header, "-" * len(header)]
        for o in orders:
            taken = "-" if o.time_taken is None else str(o.time_taken)
            rider = "-" if o.rider_id is None else f"#{o.rider_id}"
            lines.append(
                f"{o.id:>4} {o.start_tick:>6} {str(o.res_pos):>12} {str(o.cus_pos):>12} "
                f"{o.distance:>6} {taken:>6} {rider:>6} {o.status:<12}"
            )
        return "\n".join(lines)

    def render_rider_logs(self, riders):
        """Render every recorded status change for all riders.

        Returns:
            str: Log text.
        """
        if not riders:
            return "No riders in the system."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} (current state: {rider.state_name})")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"  tick={entry['tick']:<5} event={entry['event']:<20} "
                    f"order={order:<6} pos=({entry['x']},{entry['y']})"
                )
        return "\n".join(lines)

    def render_route_summary(self, rider, order, distance, eta):
        """Render the assignment summary shown after an order is accepted.

        Args:
            rider (Rider): Assigned rider.
            order (Order): Assigned order.
            distance (int): Total route length in units.
            eta (int | None): Estimated ticks to delivery.

        Returns:
            str: Summary text.
        """
        eta_text = "unknown" if eta is None else f"{eta} ticks"
        return "\n".join(
            [
                f"Order #{order.id} assigned to rider #{rider.rider_id}.",
                f"  Restaurant grid center: {order.res_pos}",
                f"  Customer grid center:   {order.cus_pos}",
                f"  Rider speed: {rider.speed} units/tick",
                f"  Route length: {distance} units, estimated time: {eta_text}",
            ]
        )
