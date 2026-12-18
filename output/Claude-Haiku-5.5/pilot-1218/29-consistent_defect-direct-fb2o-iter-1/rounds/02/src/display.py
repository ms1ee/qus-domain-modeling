"""Presentation layer: status text, order tables, rider history, and ASCII map."""

import math

from constants import CELL_SIZE, GRID_CELLS, STATE_NAMES
from order_model import ORDER_COMPLETED
from path_planner import PathPlanner

# The map is drawn with one character per 50 units. Intersections (multiples
# of 100) fall on even character indices, cell centres on odd indices.
CANVAS_UNIT = CELL_SIZE // 2
CANVAS_SIZE = GRID_CELLS * 2 + 1

SYM_EMPTY = "."
SYM_STREET = "#"
SYM_ROUTE = "*"
SYM_RIDER = "R"
SYM_RESTAURANT = "S"
SYM_CUSTOMER = "C"

MAP_LEGEND = ("Legend: R rider | S restaurant | C customer | "
              "# street | . cell interior | * planned route")


class DisplayManager:
    """Renders simulator state as plain text."""

    @staticmethod
    def to_canvas(pos):
        """Return the (row, col) canvas index for a map coordinate.

        Args:
            pos: (x, y) map coordinate (0-800).
        """
        col = min(max(pos[0] // CANVAS_UNIT, 0), CANVAS_SIZE - 1)
        row = min(max(pos[1] // CANVAS_UNIT, 0), CANVAS_SIZE - 1)
        return row, col

    def _segment_cells(self, start, end):
        """Return canvas cells covered by an axis-aligned route segment."""
        r1, c1 = self.to_canvas(start)
        r2, c2 = self.to_canvas(end)
        if r1 == r2:
            return [(r1, c) for c in range(min(c1, c2), max(c1, c2) + 1)]
        if c1 == c2:
            return [(r, c1) for r in range(min(r1, r2), max(r1, r2) + 1)]
        return [(r1, c1), (r2, c2)]

    def render_map(self, riders=(), orders=(), route=None):
        """Render the ASCII map with riders, active orders, and an optional route.

        Args:
            riders: Iterable of Rider objects.
            orders: Iterable of Order objects; completed orders are hidden.
            route: Optional list of waypoints drawn as a connected line.

        Returns:
            Multi-line string including a legend.
        """
        canvas = [[SYM_EMPTY] * CANVAS_SIZE for _ in range(CANVAS_SIZE)]
        for row in range(CANVAS_SIZE):
            for col in range(CANVAS_SIZE):
                if row % 2 == 0 or col % 2 == 0:
                    canvas[row][col] = SYM_STREET

        if route:
            for start, end in zip(route, route[1:]):
                for row, col in self._segment_cells(start, end):
                    canvas[row][col] = SYM_ROUTE

        for order in orders:
            if order.status == ORDER_COMPLETED:
                continue
            row, col = self.to_canvas(order.res_pos)
            canvas[row][col] = SYM_RESTAURANT
            row, col = self.to_canvas(order.cus_pos)
            canvas[row][col] = SYM_CUSTOMER

        for rider in riders:
            row, col = self.to_canvas(rider.position)
            canvas[row][col] = SYM_RIDER

        lines = ["".join(row) for row in canvas]
        lines.append(MAP_LEGEND)
        return "\n".join(lines)

    def render_status(self, funds, riders, issues=()):
        """Render the system snapshot.

        Args:
            funds: Current system funds.
            riders: Iterable of Rider objects.
            issues: Consistency issues from SystemManager.check_consistency.

        Returns:
            Multi-line status string.
        """
        riders = list(riders)
        lines = [f"System funds: {funds}", f"Riders: {len(riders)}"]
        for rider in riders:
            active = rider.active_orders()
            lines.append(
                f"  Rider #{rider.rider_id:<3} at ({rider.x:>3}, {rider.y:>3})  "
                f"status: {STATE_NAMES[rider.state]:<11} "
                f"active orders: {len(active)}  "
                f"orders: {[order.id for order in rider.orders]}")
        if issues:
            lines.append("Consistency issues:")
            lines.extend(f"  - {issue}" for issue in issues)
        else:
            lines.append("Consistency check: OK")
        return "\n".join(lines)

    def render_orders(self, orders):
        """Render a table of all orders.

        Args:
            orders: Iterable of Order objects.

        Returns:
            Multi-line table string.
        """
        orders = list(orders)
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Dist':>5} {'Taken':>6} {'Eff':>6} {'Rider':>6} {'Status':<10}")
        lines = [header, "-" * len(header)]
        for order in orders:
            rider = "-" if order.rider_id is None else f"#{order.rider_id}"
            taken = "-" if order.time_taken is None else str(order.time_taken)
            eff = "-" if order.efficiency is None else f"{order.efficiency:.2f}"
            lines.append(
                f"{order.id:>4} {order.start_time:>6} "
                f"{str(order.res_pos):>12} {str(order.cus_pos):>12} "
                f"{order.distance:>5} {taken:>6} {eff:>6} {rider:>6} "
                f"{order.status:<10}")
        return "\n".join(lines)

    def render_rider_history(self, riders):
        """Render the status-change history of every rider.

        Args:
            riders: Iterable of Rider objects.

        Returns:
            Multi-line history string.
        """
        blocks = []
        for rider in riders:
            blocks.append(f"Rider #{rider.rider_id}:")
            if not rider.log:
                blocks.append("  (no events)")
            for entry in rider.log:
                order_text = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                state = STATE_NAMES.get(entry["state"], "unknown")
                blocks.append(
                    f"  t={entry['tick']:<5} {entry['event']:<20} "
                    f"order={order_text:<5} pos=({entry['x']},{entry['y']}) "
                    f"state={state}")
        return "\n".join(blocks) if blocks else "No riders yet."

    def render_route_summary(self, route, speed):
        """Render the route text: waypoints, length, speed, and estimated time.

        Args:
            route: List of (x, y) waypoints.
            speed: Rider speed in units per tick.

        Returns:
            List of text lines.
        """
        length = PathPlanner.route_length(route)
        ticks = math.ceil(length / speed) if speed > 0 else 0
        path_text = " -> ".join(f"({x},{y})" for x, y in route)
        return [
            f"Route: {path_text}",
            f"Length: {length} units | Speed: {speed} units/tick | "
            f"Estimated time: {ticks} tick(s)",
        ]
