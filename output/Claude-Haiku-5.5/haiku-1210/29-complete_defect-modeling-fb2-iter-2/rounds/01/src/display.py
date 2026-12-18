"""Text rendering for status, order tables, rider logs and the ASCII map.

The ASCII map is drawn on a 17x17 character canvas. Each character represents
50 units, so street intersections (multiples of 100) fall on even
rows/columns, and the odd/odd positions are cell interiors, which correspond
to the 8x8 grid cells.
"""

from __future__ import annotations

from config import CELL_SIZE, MAP_SIZE
from rider import STATE_NAMES  # noqa: F401  (re-exported for convenience)

SCALE = CELL_SIZE // 2
CANVAS_SIZE = MAP_SIZE // SCALE + 1
LEGEND = ("Legend: R rider | S restaurant | C customer | # street | "
          ". cell interior | * planned route")


class DisplayManager:
    """Renders simulation state as human-readable text."""

    @staticmethod
    def _canvas_pos(x, y):
        """Convert a map coordinate into a (row, col) canvas index."""
        col = (int(round(x)) + SCALE // 2) // SCALE
        row = (int(round(y)) + SCALE // 2) // SCALE
        col = max(0, min(CANVAS_SIZE - 1, col))
        row = max(0, min(CANVAS_SIZE - 1, row))
        return row, col

    @staticmethod
    def _segment(a, b):
        """Yield sample points along an axis-aligned segment from a to b."""
        (x0, y0), (x1, y1) = a, b
        dist = abs(x1 - x0) + abs(y1 - y0)
        steps = max(1, dist // SCALE)
        for i in range(steps + 1):
            t = i / steps
            yield (x0 + (x1 - x0) * t, y0 + (y1 - y0) * t)

    def render_map(self, riders=(), orders=(), route=None, route_start=None) -> str:
        """Render the ASCII map with streets, riders, restaurants, customers and route.

        Args:
            riders: Riders to mark with 'R'.
            orders: Orders whose restaurant ('S') and customer ('C') are marked.
            route: Optional Route whose points are drawn with '*'.
            route_start: (x, y) start point of the route.

        Returns:
            Multi-line string containing the map.
        """
        canvas = [
            ["#" if (r % 2 == 0 or c % 2 == 0) else "." for c in range(CANVAS_SIZE)]
            for r in range(CANVAS_SIZE)
        ]

        if route is not None and route_start is not None:
            current = tuple(route_start)
            for point in route.points:
                for px, py in self._segment(current, point):
                    row, col = self._canvas_pos(px, py)
                    canvas[row][col] = "*"
                current = tuple(point)

        for order in orders:
            for cell, symbol in ((order.restaurant_cell, "S"), (order.customer_cell, "C")):
                row, col = self._canvas_pos(cell.center_x, cell.center_y)
                canvas[row][col] = symbol

        for rider in riders:
            row, col = self._canvas_pos(rider.x, rider.y)
            canvas[row][col] = "R"

        lines = ["     " + " ".join(f"{c * SCALE // 100:>0}" if c % 2 == 0 else " "
                                    for c in range(CANVAS_SIZE))]
        for r, row in enumerate(canvas):
            label = f"{r * SCALE:>4} " if r % 2 == 0 else "     "
            lines.append(label + " ".join(row))
        lines.append("     x: 0 .. 800 (street every 100 units), y: 0 .. 800 (top to bottom)")
        return "\n".join(lines)

    def render_status(self, funds: int, tick: int, riders, active_orders) -> str:
        """Render the system status snapshot.

        Args:
            funds: Current system funds.
            tick: Current simulated tick.
            riders: All riders.
            active_orders: Orders not yet completed.

        Returns:
            Multi-line status text.
        """
        lines = [
            f"Simulation tick : {tick}",
            f"System funds    : {funds}",
            f"Rider count     : {len(riders)}",
            f"Active orders   : {len(active_orders)}",
        ]
        for rider in riders:
            ids = ", ".join(f"#{o.id}" for o in rider.orders) or "none"
            lines.append(
                f"  Rider #{rider.rider_id:<3} pos=({rider.x},{rider.y}) "
                f"state={rider.state_name:<11} speed={rider.speed} orders=[{ids}]"
            )
        return "\n".join(lines)

    def render_orders(self, orders) -> str:
        """Render a table of all orders.

        Args:
            orders: Iterable of Order objects.

        Returns:
            Multi-line table text.
        """
        if not orders:
            return "No orders have been created yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>13} {'Customer':>13} "
                  f"{'Dist':>6} {'Taken':>6} {'Rider':>6} {'Status':<12}")
        lines = [header, "-" * len(header)]
        for o in orders:
            taken = "-" if o.time_taken is None else str(o.time_taken)
            rider = "-" if o.rider_id is None else f"#{o.rider_id}"
            lines.append(
                f"{o.id:>4} {o.start_time:>6} "
                f"{'(' + str(o.restaurant_x) + ',' + str(o.restaurant_y) + ')':>13} "
                f"{'(' + str(o.customer_x) + ',' + str(o.customer_y) + ')':>13} "
                f"{o.distance:>6} {taken:>6} {rider:>6} {o.status:<12}"
            )
        return "\n".join(lines)

    def render_rider_logs(self, riders) -> str:
        """Render every status change recorded for every rider.

        Args:
            riders: Iterable of Rider objects.

        Returns:
            Multi-line log text.
        """
        if not riders:
            return "No riders in the system."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = "-" if entry.get("order_id") is None else f"#{entry['order_id']}"
                lines.append(
                    f"  tick {entry.get('tick', 0):>4} | {entry['event']:<22} | "
                    f"order {order:<5} | pos ({entry.get('x')},{entry.get('y')})"
                )
        return "\n".join(lines)

    def render_intake(self, order, new_riders, rider, route) -> str:
        """Render the confirmation shown after a successful 'start' command.

        Args:
            order: The newly created order.
            new_riders: Riders recruited during this command.
            rider: The rider assigned to the order.
            route: Route covering rider -> restaurant -> customer.

        Returns:
            Multi-line confirmation text including the map.
        """
        rc = order.restaurant_cell
        cc = order.customer_cell
        lines = [
            f"Order #{order.id} accepted at tick {order.start_time}.",
            f"Restaurant: input ({order.restaurant_x}, {order.restaurant_y}) -> "
            f"grid ({rc.grid_x}, {rc.grid_y}) centre ({rc.center_x}, {rc.center_y})",
            f"Customer  : input ({order.customer_x}, {order.customer_y}) -> "
            f"grid ({cc.grid_x}, {cc.grid_y}) centre ({cc.center_x}, {cc.center_y})",
        ]
        if new_riders:
            ids = ", ".join(f"#{r.rider_id}" for r in new_riders)
            lines.append(f"New rider(s) recruited: {ids}")
        else:
            lines.append("No new rider was recruited.")
        lines.append(f"Assigned rider: #{rider.rider_id} at ({rider.x}, {rider.y}), "
                     f"speed {rider.speed} units/tick")
        lines.append(f"Route: {route.total_distance} units, about "
                     f"{route.estimated_ticks} tick(s), straight line: {route.special_case}")
        lines.append(self.render_map(riders=[rider], orders=[order],
                                     route=route, route_start=(rider.x, rider.y)))
        lines.append(LEGEND)
        return "\n".join(lines)
