"""Text rendering: ASCII street map, status, rider and order reports."""

import config
from rider import STATE_NAMES

SYMBOL_INTERSECTION = "+"
SYMBOL_HORIZONTAL = "-"
SYMBOL_VERTICAL = "|"
SYMBOL_EMPTY = " "
SYMBOL_RESTAURANT = "R"
SYMBOL_CUSTOMER = "C"
SYMBOL_ROUTE = "*"

LEGEND = (
    "Legend: + intersection  - | street  R restaurant  C customer  "
    "0-9 rider id (last digit)  * route"
)


class DisplayManager:
    """Produce textual views of the simulation state."""

    def __init__(self):
        """Create a display manager for the configured grid size."""
        self.size = 2 * config.GRID_CELLS + 1

    @staticmethod
    def _cell(point):
        """Map a street coordinate to ``(row, col)`` on the character canvas."""
        step = config.INTERSECTION_STEP
        size = 2 * config.GRID_CELLS + 1
        row = int(2 * point[1] / step + 0.5)
        col = int(2 * point[0] / step + 0.5)
        return min(max(row, 0), size - 1), min(max(col, 0), size - 1)

    def _draw_route(self, canvas, route):
        """Mark every street segment of *route* with ``*``."""
        if not route:
            return
        r0, c0 = self._cell(route[0])
        canvas[r0][c0] = SYMBOL_ROUTE
        for a, b in zip(route, route[1:]):
            r1, c1 = self._cell(a)
            r2, c2 = self._cell(b)
            if r1 == r2:
                for col in range(min(c1, c2), max(c1, c2) + 1):
                    canvas[r1][col] = SYMBOL_ROUTE
            elif c1 == c2:
                for row in range(min(r1, r2), max(r1, r2) + 1):
                    canvas[row][c1] = SYMBOL_ROUTE
            else:
                canvas[r1][c1] = SYMBOL_ROUTE
                canvas[r2][c2] = SYMBOL_ROUTE

    def render_map(self, riders=(), orders=(), route=None):
        """Render the 8x8 grid map as ASCII text.

        Args:
            riders: Riders to draw, shown by the last digit of their id.
            orders: Orders whose restaurant (R) and customer (C) points are
                drawn; completed orders are skipped.
            route: Optional list of ``(x, y)`` points drawn as ``*``.

        Returns:
            Multi-line string.
        """
        size = self.size
        canvas = [[SYMBOL_EMPTY] * size for _ in range(size)]
        for row in range(size):
            for col in range(size):
                if row % 2 == 0 and col % 2 == 0:
                    canvas[row][col] = SYMBOL_INTERSECTION
                elif row % 2 == 0:
                    canvas[row][col] = SYMBOL_HORIZONTAL
                elif col % 2 == 0:
                    canvas[row][col] = SYMBOL_VERTICAL

        self._draw_route(canvas, route)

        for order in orders:
            if order.status == "completed":
                continue
            r, c = self._cell(order.res_pos)
            canvas[r][c] = SYMBOL_RESTAURANT
            r, c = self._cell(order.cus_pos)
            canvas[r][c] = SYMBOL_CUSTOMER

        for rider in riders:
            r, c = self._cell(rider.position)
            canvas[r][c] = str(rider.rider_id % 10)

        lines = ["Map: x runs right (units of 100), y runs down (units of 100)."]
        header = " " * 5 + "".join(
            str(col // 2) if col % 2 == 0 else SYMBOL_EMPTY for col in range(size)
        )
        lines.append(header)
        step = config.INTERSECTION_STEP
        for row in range(size):
            label = f"{(row // 2) * step:>4} " if row % 2 == 0 else " " * 5
            lines.append(label + "".join(canvas[row]))
        lines.append(LEGEND)
        return "\n".join(lines)

    def status_text(self, funds, time, riders):
        """Return a snapshot of funds, clock and every rider.

        Args:
            funds: Current fund balance.
            time: Current simulated tick.
            riders: Iterable of Rider objects.
        """
        riders = list(riders)
        lines = [
            f"Time: {time}",
            f"Funds: {funds}",
            f"Riders: {len(riders)}",
        ]
        if not riders:
            lines.append("No riders recruited yet.")
        for rider in riders:
            order_ids = ", ".join(f"#{o.id}" for o in rider.orders) or "none"
            lines.append(
                f"  Rider {rider.rider_id}: pos=({rider.x},{rider.y}) "
                f"state={rider.state_name} speed={rider.speed} "
                f"orders={len(rider.orders)} [{order_ids}]"
            )
        return "\n".join(lines)

    def riders_text(self, riders):
        """Return the status-change history of every rider.

        Args:
            riders: Iterable of Rider objects.
        """
        riders = list(riders)
        if not riders:
            return "No riders recruited yet."
        lines = []
        for rider in riders:
            lines.append(
                f"Rider {rider.rider_id} (speed {rider.speed}, "
                f"now {rider.state_name} at ({rider.x},{rider.y}))"
            )
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else f"order #{entry['order_id']}"
                state = STATE_NAMES.get(entry["state"], "unknown")
                lines.append(
                    f"  t={entry['time']:<5} {entry['event']:<22} {order:<12} "
                    f"at ({entry['x']},{entry['y']}) state={state}"
                )
        return "\n".join(lines)

    def orders_text(self, orders):
        """Return a table of order details.

        Args:
            orders: Iterable of Order objects.
        """
        orders = list(orders)
        if not orders:
            return "No orders yet."
        lines = [
            f"{'ID':<5}{'Start':<7}{'Restaurant':<13}{'Customer':<13}"
            f"{'Dist':<6}{'Taken':<7}{'Eff':<8}{'Rider':<7}Status"
        ]
        for order in orders:
            taken = order.time_taken()
            eff = order.efficiency()
            taken_text = "-" if taken is None else str(taken)
            eff_text = "-" if eff is None else f"{eff:.2f}"
            rider_text = "-" if order.rider_id is None else str(order.rider_id)
            lines.append(
                f"{order.id:<5}{order.start_time:<7}{str(order.res_pos):<13}"
                f"{str(order.cus_pos):<13}{order.distance:<6}{taken_text:<7}"
                f"{eff_text:<8}{rider_text:<7}{order.status}"
            )
        return "\n".join(lines)
