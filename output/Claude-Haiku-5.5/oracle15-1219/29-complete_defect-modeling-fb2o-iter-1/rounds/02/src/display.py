"""Status displays and ASCII map rendering."""

import math

from order_model import ORDER_COMPLETED
from path_planner import GRID_SIZE, PathPlanner, cell_index
from rider import STATE_NAMES


def _toward(current, target, step):
    """Move one coordinate towards a target by at most ``step``."""
    if current == target:
        return current
    if abs(target - current) <= step:
        return target
    return current + step if target > current else current - step


class DisplayManager:
    """Renders the map, status snapshots, order tables, and rider logs.

    Attributes:
        map_symbols: Mapping of map element names to ASCII symbols.
        planner: PathPlanner used for route helpers.
    """

    def __init__(self, planner=None):
        """Create the display manager.

        Args:
            planner: Optional PathPlanner instance.
        """
        self.planner = planner or PathPlanner()
        self.map_symbols = {
            "rider": "R",
            "restaurant": "S",
            "customer": "C",
            "empty": ".",
            "street": "#",
        }

    def sample_route(self, start, waypoints, step=10):
        """Expand axis-aligned waypoints into sampled points.

        Args:
            start: Tuple ``(x, y)`` where the route begins.
            waypoints: Ordered waypoints of the route.
            step: Sampling distance in map units.

        Returns:
            List of sampled ``(x, y)`` points.
        """
        points = []
        cx, cy = start
        for wx, wy in waypoints:
            while (cx, cy) != (wx, wy):
                if cx != wx:
                    cx = _toward(cx, wx, step)
                else:
                    cy = _toward(cy, wy, step)
                points.append((cx, cy))
        return points

    def render_map(self, riders, orders, route=None):
        """Render the 8x8 ASCII map.

        Priority when several symbols share a cell: R > S > C > # > '.'.

        Args:
            riders: Iterable of Rider objects.
            orders: Iterable of active Order objects.
            route: Optional list of sampled ``(x, y)`` route points.

        Returns:
            Multi-line string containing the map.
        """
        size = GRID_SIZE
        grid = [[self.map_symbols["empty"]] * size for _ in range(size)]

        def place(x, y, symbol):
            col = min(max(cell_index(x), 0), size - 1)
            row = min(max(cell_index(y), 0), size - 1)
            grid[row][col] = symbol

        for x, y in route or []:
            col = min(max(cell_index(x), 0), size - 1)
            row = min(max(cell_index(y), 0), size - 1)
            if grid[row][col] == self.map_symbols["empty"]:
                grid[row][col] = self.map_symbols["street"]
        for order in orders:
            if order.status == ORDER_COMPLETED:
                continue
            place(order.restaurant_x, order.restaurant_y,
                  self.map_symbols["restaurant"])
            place(order.customer_x, order.customer_y,
                  self.map_symbols["customer"])
        for rider in riders:
            place(rider.x, rider.y, self.map_symbols["rider"])

        lines = ["    " + " ".join(str(c) for c in range(size))]
        for row in range(size):
            lines.append(f"{row:>2}  " + " ".join(grid[row]))
        lines.append("(columns: grid x, rows: grid y)")
        lines.append("Legend: R=Rider S=Restaurant C=Customer "
                     "#=Street .=Empty")
        return "\n".join(lines)

    def render_status(self, time_now, funds, riders):
        """Render the system snapshot.

        Args:
            time_now: Current tick.
            funds: System funds.
            riders: Iterable of Rider objects.

        Returns:
            Multi-line status text.
        """
        riders = list(riders)
        lines = [
            f"Simulated time: {time_now} | System funds: {funds} | "
            f"Riders: {len(riders)}",
        ]
        for rider in riders:
            active = [o.id for o in rider.orders
                      if o.status != ORDER_COMPLETED]
            lines.append(
                f"  Rider #{rider.rider_id} | position ({rider.x},{rider.y})"
                f" | state: {STATE_NAMES[rider.state]}"
                f" | special_case: {rider.special_case}"
                f" | active orders: {active if active else 'none'}"
            )
        if not riders:
            lines.append("  No riders on duty.")
        return "\n".join(lines)

    def render_orders(self, orders):
        """Render a table of all orders.

        Args:
            orders: Iterable of Order objects.

        Returns:
            Multi-line table text.
        """
        orders = list(orders)
        if not orders:
            return "No orders yet."
        lines = []
        for order in orders:
            time_taken = (order.time_taken if order.time_taken is not None
                          else "-")
            rider = order.rider_id if order.rider_id is not None else "-"
            lines.append(
                f"Order #{order.id} | status: {order.status} | "
                f"start tick: {order.start_time} | "
                f"restaurant: ({order.restaurant_x},{order.restaurant_y}) | "
                f"customer: ({order.customer_x},{order.customer_y}) | "
                f"distance: {order.distance:.1f} | "
                f"time taken: {time_taken} | rider: {rider}"
            )
        return "\n".join(lines)

    def render_rider_log(self, riders):
        """Render the state change records for all riders.

        Args:
            riders: Iterable of Rider objects.

        Returns:
            Multi-line text of log entries.
        """
        riders = list(riders)
        if not riders:
            return "No riders on duty."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} "
                         f"(speed {rider.speed} units/tick):")
            if not rider.log:
                lines.append("  no records")
            for entry in rider.log:
                order_text = (f"order #{entry['order_id']}"
                              if entry["order_id"] is not None else "-")
                lines.append(
                    f"  t={entry['time']:>4} | {entry['event']:<22} | "
                    f"{order_text} | pos ({entry['x']},{entry['y']}) | "
                    f"state: {STATE_NAMES[entry['state']]}"
                )
        return "\n".join(lines)


__all__ = ["DisplayManager", "math"]
