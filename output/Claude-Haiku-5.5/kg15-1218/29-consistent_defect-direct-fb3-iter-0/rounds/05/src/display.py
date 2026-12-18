"""Status display and ASCII map rendering."""

import logging

from path_planner import CELL_SIZE, MAP_SIZE
from rider import IDLE

logger = logging.getLogger(__name__)

MAP_STEP = 50
MAP_DIM = MAP_SIZE // MAP_STEP + 1  # 17 characters per side

LEGEND = (
    "Legend: R rider  S restaurant  C customer  # street  "
    ". empty  * route    (each character = 50 units)"
)


class DisplayManager:
    """Formats status information and the ASCII map for the console."""

    def render_status(self, funds, riders):
        """Render the system snapshot.

        Args:
            funds: Current system funds.
            riders: List of Rider objects.

        Returns:
            str: Multi-line status text.
        """
        idle = sum(1 for r in riders if r.state == IDLE)
        lines = [
            f"System funds: {funds}",
            f"Riders: {len(riders)} (idle: {idle}, busy: {len(riders) - idle})",
        ]
        if not riders:
            lines.append("  No riders recruited yet.")
        for rider in riders:
            active = rider.active_orders()
            order_text = ", ".join(f"#{o.id}({o.status})" for o in rider.orders) or "none"
            lines.append(
                f"  Rider #{rider.rider_id} at {rider.position} | "
                f"{rider.state_name} | active orders: {len(active)} | "
                f"orders: {order_text}"
            )
        return "\n".join(lines)

    def render_orders(self, orders):
        """Render a table of order details.

        Args:
            orders: Iterable of Order objects.

        Returns:
            str: Table text.
        """
        orders = list(orders)
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Dist':>5} {'Time':>5} {'Rider':>6} {'Status':<12}"
        )
        lines = [header, "-" * len(header)]
        for o in orders:
            time_taken = "-" if o.time_taken is None else str(o.time_taken)
            rider = "-" if o.rider_id is None else f"#{o.rider_id}"
            lines.append(
                f"{o.id:>4} {o.start_time:>6} {str(o.res_pos):>12} "
                f"{str(o.cus_pos):>12} {o.distance:>5} {time_taken:>5} "
                f"{rider:>6} {o.status:<12}"
            )
        return "\n".join(lines)

    def render_rider_logs(self, riders):
        """Render every status-change record of every rider.

        Args:
            riders: List of Rider objects.

        Returns:
            str: Log text.
        """
        if not riders:
            return "No riders recruited yet."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} records:")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"  t={entry['time']:>4}  {entry['event']:<22} order={order:<5} "
                    f"pos=({entry['x']},{entry['y']})  state={entry['state']}"
                )
        return "\n".join(lines)

    def render_map(self, riders=(), orders=(), routes=()):
        """Render the ASCII map with riders, orders and routes.

        Args:
            riders: Riders to mark with 'R'.
            orders: Orders whose restaurant ('S') and customer ('C') are shown.
            routes: Lists of ``(x, y)`` points drawn as '*' route lines.

        Returns:
            str: Map text including a legend.
        """
        grid = [
            [
                "#" if (col * MAP_STEP) % CELL_SIZE == 0 or (row * MAP_STEP) % CELL_SIZE == 0 else "."
                for col in range(MAP_DIM)
            ]
            for row in range(MAP_DIM)
        ]
        for route in routes:
            for (ax, ay), (bx, by) in zip(route, route[1:]):
                for px, py in self._interpolate(ax, ay, bx, by):
                    self._put(grid, px, py, "*")
        for order in orders:
            self._put(grid, *order.res_pos, "S")
            self._put(grid, *order.cus_pos, "C")
        for rider in riders:
            self._put(grid, rider.x, rider.y, "R")

        lines = ["    " + " ".join(f"{(c * MAP_STEP) // 100}" for c in range(MAP_DIM))]
        for row_index, row in enumerate(grid):
            label = f"{row_index * MAP_STEP:>3} "
            lines.append(label + " ".join(row))
        lines.append(LEGEND)
        return "\n".join(lines)

    @staticmethod
    def _put(grid, x, y, symbol):
        """Place ``symbol`` at the map cell nearest to ``(x, y)``."""
        col = min(max(round(x / MAP_STEP), 0), MAP_DIM - 1)
        row = min(max(round(y / MAP_STEP), 0), MAP_DIM - 1)
        grid[row][col] = symbol

    @staticmethod
    def _interpolate(ax, ay, bx, by):
        """Return points every MAP_STEP units from ``a`` to ``b`` (inclusive)."""
        dx = bx - ax
        dy = by - ay
        steps = max(abs(dx), abs(dy)) // MAP_STEP
        if steps == 0:
            return [(ax, ay)]
        return [(ax + dx * k // steps, ay + dy * k // steps) for k in range(steps + 1)]
