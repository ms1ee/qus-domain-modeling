"""Status displays and ASCII map visualization."""

from order_model import MAP_SIZE, Order
from rider import Rider

STEP = 50                          # map units per canvas cell
CANVAS_SIZE = MAP_SIZE // STEP + 1  # 17 characters per side

LEGEND = "Legend: R rider  S restaurant  C customer  # street  . block  * route"


class DisplayManager:
    """Renders status text, order tables, rider logs, and the ASCII map."""

    def render_status(self, tick, funds, riders, pending_count):
        """Render a snapshot of funds, riders, and their order lists.

        Args:
            tick: Current simulated tick.
            funds: System fund balance.
            riders: List of Rider objects.
            pending_count: Number of orders waiting for a rider.

        Returns:
            Multi-line string.
        """
        lines = [
            "=== System Status ===",
            f"Tick: {tick}",
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
            f"Pending orders: {pending_count}",
        ]
        if not riders:
            lines.append("No riders on duty.")
        for rider in riders:
            active = rider.active_orders()
            order_text = ", ".join(f"#{o.id}({o.status})" for o in active) or "none"
            lines.append(
                f"  Rider {rider.rider_id:>3} | pos ({rider.x}, {rider.y}) | "
                f"{Rider.STATE_NAMES[rider.state]:<11} | "
                f"active orders: {len(active)} [{order_text}]"
            )
        return "\n".join(lines)

    def render_orders(self, orders):
        """Render a table of all orders.

        Args:
            orders: Iterable of Order objects.

        Returns:
            Multi-line string.
        """
        orders = list(orders)
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Distance':>8} {'Taken':>6} {'Eff':>6} {'Rider':>6} {'Status':<12}"
        )
        lines = [header, "-" * len(header)]
        for order in orders:
            taken = order.time_taken if order.time_taken is not None else "-"
            efficiency = order.efficiency if order.efficiency is not None else "-"
            rider = order.rider_id if order.rider_id is not None else "-"
            lines.append(
                f"{order.id:>4} {order.created_tick:>6} {str(order.res_pos):>12} "
                f"{str(order.cus_pos):>12} {order.distance:>8} {str(taken):>6} "
                f"{str(efficiency):>6} {str(rider):>6} {order.status:<12}"
            )
        return "\n".join(lines)

    def render_rider_logs(self, riders):
        """Render every recorded status change for all riders.

        Args:
            riders: List of Rider objects.

        Returns:
            Multi-line string.
        """
        if not riders:
            return "No riders on duty."
        lines = []
        for rider in riders:
            lines.append(f"Rider {rider.rider_id}:")
            for entry in rider.log:
                order_text = f"order #{entry['order_id']}" if entry["order_id"] else "-"
                lines.append(
                    f"  tick {entry['tick']:>5} | {entry['event']:<20} | "
                    f"{order_text:<12} | at ({entry['x']}, {entry['y']}) | "
                    f"state {entry['state']}"
                )
        return "\n".join(lines)

    def render_map(self, riders=(), orders=(), route=None):
        """Render the street map with riders, orders, and an optional route.

        Canvas cell (row, col) covers map point (col*50, row*50). Even
        row/column indices are streets; points where both are even are
        intersections.

        Args:
            riders: Riders to draw as 'R'.
            orders: Orders whose restaurant ('S') and customer ('C') are
                drawn while the order is not completed.
            route: Optional list of (x, y) points, starting with the rider's
                position, drawn as a connected line of '*'.

        Returns:
            Multi-line string containing the ASCII map and legend.
        """
        canvas = [
            ["#" if (row % 2 == 0 or col % 2 == 0) else "." for col in range(CANVAS_SIZE)]
            for row in range(CANVAS_SIZE)
        ]
        if route:
            self._draw_route(canvas, route)
        for order in orders:
            if order.status != Order.COMPLETED:
                self._put(canvas, order.res_pos, "S")
                self._put(canvas, order.cus_pos, "C")
        for rider in riders:
            self._put(canvas, rider.position, "R")
        rows = [" ".join(row) for row in canvas]
        return "\n".join(rows + [LEGEND])

    @staticmethod
    def _cell(point):
        """Return the (row, col) canvas index for a map point."""
        col = max(0, min(int(round(point[0] / STEP)), CANVAS_SIZE - 1))
        row = max(0, min(int(round(point[1] / STEP)), CANVAS_SIZE - 1))
        return row, col

    def _put(self, canvas, point, symbol):
        """Place a symbol at the canvas cell for a map point."""
        row, col = self._cell(point)
        canvas[row][col] = symbol

    def _draw_route(self, canvas, route):
        """Draw connected line segments through the route points."""
        for start, end in zip(route, route[1:]):
            dx = end[0] - start[0]
            dy = end[1] - start[1]
            steps = max(1, (abs(dx) + abs(dy)) // STEP)
            for k in range(1, steps + 1):
                point = (start[0] + dx * k // steps, start[1] + dy * k // steps)
                row, col = self._cell(point)
                if canvas[row][col] in ("#", "."):
                    canvas[row][col] = "*"
        if route:
            row, col = self._cell(route[0])
            if canvas[row][col] in ("#", "."):
                canvas[row][col] = "*"
