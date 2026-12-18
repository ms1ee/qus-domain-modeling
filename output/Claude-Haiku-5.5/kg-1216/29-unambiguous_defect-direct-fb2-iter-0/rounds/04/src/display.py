"""Text rendering for status, order, rider-log and ASCII map views."""

import logging

from path_planner import CELL_SIZE, GRID_SIZE, HALF_CELL
from rider import STATE_NAMES

logger = logging.getLogger(__name__)

SYMBOL_EMPTY = "."
SYMBOL_RESTAURANT = "M"
SYMBOL_CUSTOMER = "C"
SYMBOL_RIDER = "R"
SYMBOL_STREET_H = "-"
SYMBOL_STREET_V = "|"
SYMBOL_BLANK = " "


class DisplayManager:
    """Builds human-readable strings for all monitoring commands."""

    @staticmethod
    def _to_canvas(point):
        """Map a map point to (row, column) on the character canvas.

        Cell centres occupy even canvas positions; odd positions are the
        street gaps between neighbouring cells. Row 0 is the top (largest y).

        Args:
            point: (x, y) map coordinate.

        Returns:
            tuple[int, int]: (row, column).
        """
        gx = int(round((point[0] - HALF_CELL) / CELL_SIZE))
        gy = int(round((point[1] - HALF_CELL) / CELL_SIZE))
        gx = max(0, min(GRID_SIZE - 1, gx))
        gy = max(0, min(GRID_SIZE - 1, gy))
        return (GRID_SIZE - 1 - gy) * 2, gx * 2

    @staticmethod
    def _draw_route(canvas, points):
        """Draw street segments between consecutive route points.

        Args:
            canvas: 2D list of characters, modified in place.
            points: Ordered list of (x, y) points.
        """
        for a, b in zip(points, points[1:]):
            r1, c1 = DisplayManager._to_canvas(a)
            r2, c2 = DisplayManager._to_canvas(b)
            if r1 == r2:
                for c in range(min(c1, c2) + 1, max(c1, c2)):
                    canvas[r1][c] = SYMBOL_STREET_H
            elif c1 == c2:
                for r in range(min(r1, r2) + 1, max(r1, r2)):
                    canvas[r][c1] = SYMBOL_STREET_V

    def render_map(self, riders=(), orders=(), route=None):
        """Render the 8x8 ASCII map.

        Args:
            riders: Objects with x and y attributes to display as riders.
            orders: Objects with res_pos and cus_pos to display as
                restaurants and customers.
            route: Optional ordered list of (x, y) points drawn as streets.

        Returns:
            str: Multi-line map with axis labels and a legend.
        """
        size = 2 * GRID_SIZE - 1
        canvas = [[SYMBOL_BLANK] * size for _ in range(size)]
        if route:
            self._draw_route(canvas, route)
        for gx in range(GRID_SIZE):
            for gy in range(GRID_SIZE):
                row, col = self._to_canvas(
                    (gx * CELL_SIZE + HALF_CELL, gy * CELL_SIZE + HALF_CELL))
                canvas[row][col] = SYMBOL_EMPTY
        for order in orders:
            r, c = self._to_canvas(order.res_pos)
            canvas[r][c] = SYMBOL_RESTAURANT
            r, c = self._to_canvas(order.cus_pos)
            if canvas[r][c] != SYMBOL_RESTAURANT:
                canvas[r][c] = SYMBOL_CUSTOMER
        for rider in riders:
            r, c = self._to_canvas((rider.x, rider.y))
            canvas[r][c] = SYMBOL_RIDER

        lines = ["     " + "".join(
            str(gx) if (2 * gx) % 2 == 0 else " " for gx in range(GRID_SIZE))]
        for row in range(size):
            if row % 2 == 0:
                gy = GRID_SIZE - 1 - row // 2
                label = f"{gy * CELL_SIZE + HALF_CELL:>4} "
            else:
                label = "     "
            lines.append(label + "".join(canvas[row]))
        lines.append("")
        lines.append("Legend: . empty  M restaurant  C customer  "
                     "R rider  -,| street")
        lines.append("Columns: grid x index (0-7, left to right)   "
                     "Rows: cell-centre y (top to bottom)")
        return "\n".join(lines)

    @staticmethod
    def format_status(funds, riders, tick, active_order_count=0):
        """Format the system snapshot shown by the ``status`` command.

        Args:
            funds: Current fund balance.
            riders: List of Rider objects.
            tick: Current simulated tick.
            active_order_count: Number of unfinished orders.

        Returns:
            str: Multi-line status report.
        """
        lines = [
            f"Simulated tick : {tick}",
            f"System funds   : {funds}",
            f"Rider count    : {len(riders)}",
            f"Active orders  : {active_order_count}",
        ]
        for rider in riders:
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id:<3} position=({rider.x:>3},{rider.y:>3})"
                f"  status={STATE_NAMES[rider.state]:<11}"
                f"  speed={rider.speed:<4}"
                f"  orders={order_ids if order_ids else 'none'}"
            )
        return "\n".join(lines)

    @staticmethod
    def format_orders(orders):
        """Format the table shown by the ``orders`` command.

        Args:
            orders: List of Order objects.

        Returns:
            str: Table text.
        """
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Dist':>5} {'Taken':>6} {'Eff':>6} {'Rider':>6} "
                  f"{'Status':>10}")
        lines = [header, "-" * len(header)]
        for o in orders:
            taken = "-" if o.time_taken is None else str(o.time_taken)
            eff = "-" if o.efficiency is None else f"{o.efficiency:.2f}"
            rider = "-" if o.rider_id is None else str(o.rider_id)
            lines.append(
                f"{o.id:>4} {o.start_time:>6} {str(o.res_pos):>12} "
                f"{str(o.cus_pos):>12} {o.distance:>5} {taken:>6} {eff:>6} "
                f"{rider:>6} {o.status:>10}"
            )
        return "\n".join(lines)

    @staticmethod
    def format_event(entry):
        """Format a single rider log entry as one line.

        Args:
            entry: Dict with keys time, rider_id, event, order_id, x, y, state.

        Returns:
            str: Human readable line.
        """
        order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
        return (f"[t={entry['time']:>4}] rider #{entry['rider_id']:<3} "
                f"{entry['event']:<22} order {order:<6} "
                f"pos=({entry['x']},{entry['y']}) state={entry['state']}")

    @classmethod
    def format_rider_log(cls, riders):
        """Format every status change of every rider in time order.

        Args:
            riders: List of Rider objects.

        Returns:
            str: Chronological log text.
        """
        entries = []
        for rider in riders:
            entries.extend(rider.log)
        if not entries:
            return "No rider events recorded."
        entries.sort(key=lambda e: (e["time"], e["rider_id"]))
        return "\n".join(cls.format_event(e) for e in entries)

    @staticmethod
    def format_assignment(rider, order, distance, eta):
        """Format the summary printed after an order is accepted.

        Args:
            rider: Assigned Rider.
            order: The Order.
            distance: Route distance from rider to customer.
            eta: Estimated ticks to finish the route.

        Returns:
            str: Summary text.
        """
        return "\n".join([
            f"Rider #{rider.rider_id} speed={rider.speed} units/tick",
            f"Route distance={distance} units, estimated time={eta} ticks "
            "(queued orders not included)",
            f"Order #{order.id}: restaurant {order.res_pos}, "
            f"customer {order.cus_pos}",
        ])
