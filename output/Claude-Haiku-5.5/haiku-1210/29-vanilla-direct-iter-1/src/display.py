"""Status display and ASCII map visualisation.

The map shows the 800x800 area as a point grid sampled every 50 units
(17x17 points). Lines at multiples of 100 are streets ('#'); cell centres
(50, 150, ...) hold restaurant 'S' and customer 'C' markers. Riders are
'R'. Route waypoints are drawn as '+' with connecting '*' segments.
"""

from __future__ import annotations

from typing import Any, List, Optional, Sequence

from path_planner import CELL_SIZE, MAP_SIZE, Point
from rider import STATE_NAMES

POINT_STEP = 50
POINTS_PER_AXIS = MAP_SIZE // POINT_STEP + 1  # 17

SYMBOL_RIDER = "R"
SYMBOL_RESTAURANT = "S"
SYMBOL_CUSTOMER = "C"
SYMBOL_EMPTY = "."
SYMBOL_STREET = "#"
SYMBOL_ROUTE = "*"
SYMBOL_WAYPOINT = "+"


class DisplayManager:
    """Builds textual status reports and the ASCII map."""

    def __init__(self, point_step: int = POINT_STEP) -> None:
        """Create the display manager.

        Args:
            point_step: Sampling step of the map in units (default 50).
        """
        self.point_step = point_step
        self.points_per_axis = MAP_SIZE // point_step + 1

    # ------------------------------------------------------------------
    # Map
    # ------------------------------------------------------------------
    def _index(self, value: int) -> int:
        """Convert a coordinate to a map column/row index."""
        index = round(value / self.point_step)
        return max(0, min(self.points_per_axis - 1, index))

    def _to_cell(self, point: Sequence[int]) -> Point:
        """Convert a coordinate pair to canvas indices (col, row)."""
        return (self._index(point[0]), self._index(point[1]))

    def _draw_segment(self, canvas: List[List[str]], a: Point, b: Point) -> None:
        """Draw an axis-aligned route segment between two canvas indices."""
        if a[0] == b[0]:
            low, high = sorted((a[1], b[1]))
            for row in range(low, high + 1):
                if canvas[row][a[0]] in (SYMBOL_EMPTY, SYMBOL_STREET):
                    canvas[row][a[0]] = SYMBOL_ROUTE
        elif a[1] == b[1]:
            low, high = sorted((a[0], b[0]))
            for col in range(low, high + 1):
                if canvas[a[1]][col] in (SYMBOL_EMPTY, SYMBOL_STREET):
                    canvas[a[1]][col] = SYMBOL_ROUTE

    def render_map(
        self,
        riders: Sequence[Any],
        orders: Sequence[Any] = (),
        route: Optional[Sequence[Point]] = None,
    ) -> str:
        """Render the ASCII map with riders, orders and an optional route.

        Args:
            riders: Riders to plot as 'R'.
            orders: Orders whose restaurant ('S') and customer ('C') points
                are shown while they are not completed.
            route: Optional polyline (start point first) drawn on the map.

        Returns:
            Multi-line string containing the map and a legend.
        """
        n = self.points_per_axis
        canvas = [[SYMBOL_EMPTY] * n for _ in range(n)]
        for row in range(n):
            for col in range(n):
                x = col * self.point_step
                y = row * self.point_step
                if x % CELL_SIZE == 0 or y % CELL_SIZE == 0:
                    canvas[row][col] = SYMBOL_STREET

        if route:
            indices = [self._to_cell(p) for p in route]
            for a, b in zip(indices, indices[1:]):
                self._draw_segment(canvas, a, b)
            for col, row in indices:
                canvas[row][col] = SYMBOL_WAYPOINT

        for order in orders:
            if getattr(order, "status", None) == "completed":
                continue
            col, row = self._to_cell(order.res_pos)
            canvas[row][col] = SYMBOL_RESTAURANT
            col, row = self._to_cell(order.cus_pos)
            canvas[row][col] = SYMBOL_CUSTOMER

        for rider in riders:
            col, row = self._to_cell((rider.x, rider.y))
            canvas[row][col] = SYMBOL_RIDER

        lines = []
        for row in range(n - 1, -1, -1):
            y_value = row * self.point_step
            label = f"{y_value:>4} " if y_value % CELL_SIZE == 0 else "     "
            lines.append(label + " ".join(canvas[row]))
        lines.append("")
        lines.append(
            "Legend: R=Rider S=Restaurant C=Customer .=empty #=street *=route +=waypoint"
        )
        lines.append(f"Axes: x and y from 0 to {MAP_SIZE} (step {self.point_step}); top row is y={MAP_SIZE}")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Text reports
    # ------------------------------------------------------------------
    def render_status(self, funds: int, riders: Sequence[Any], tick: int, pending: int) -> str:
        """Render the system snapshot shown by the ``status`` command."""
        lines = [
            "=== System Status ===",
            f"Simulated tick : {tick}",
            f"System funds   : {funds}",
            f"Rider count    : {len(riders)}",
            f"Pending orders : {pending}",
        ]
        if not riders:
            lines.append("No riders on duty.")
        for rider in riders:
            order_ids = ", ".join(f"#{o.id}" for o in rider.orders) or "none"
            lines.append(
                f"Rider #{rider.rider_id:<3} pos=({rider.x}, {rider.y}) "
                f"status={STATE_NAMES.get(rider.state, 'unknown'):<11} "
                f"orders={len(rider.orders)} [{order_ids}]"
            )
        return "\n".join(lines)

    def render_orders(self, orders: Sequence[Any]) -> str:
        """Render the detailed order table shown by the ``orders`` command."""
        if not orders:
            return "No orders have been created yet."
        lines = ["=== Orders ==="]
        for order in orders:
            taken = order.time_taken()
            efficiency = order.efficiency()
            lines.append(
                f"Order #{order.id} | status={order.status} | start tick={order.created_tick} "
                f"| restaurant={order.res_pos} | customer={order.cus_pos} "
                f"| distance={order.distance:.2f} "
                f"| time taken={'-' if taken is None else str(taken) + ' ticks'} "
                f"| efficiency={'-' if efficiency is None else f'{efficiency:.2f}'} "
                f"| rider={'-' if order.rider_id is None else '#' + str(order.rider_id)}"
            )
        return "\n".join(lines)

    def render_rider_logs(self, riders: Sequence[Any]) -> str:
        """Render every recorded status change for all riders."""
        if not riders:
            return "No riders on duty."
        lines = ["=== Rider Event Log ==="]
        for rider in riders:
            lines.append(f"-- Rider #{rider.rider_id} --")
            if not rider.log:
                lines.append("   (no events)")
            for entry in rider.log:
                order_text = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"   tick={entry['tick']:<5} event={entry['event']:<22} "
                    f"order={order_text:<6} pos=({entry['x']}, {entry['y']}) "
                    f"state={STATE_NAMES.get(entry['state'], 'unknown')}"
                )
        return "\n".join(lines)

    def render_start_summary(
        self,
        result: dict,
        riders: Sequence[Any],
        orders: Sequence[Any],
        route_points: Sequence[Point],
        est_ticks: Optional[int],
    ) -> str:
        """Render the response to an order submission.

        Args:
            result: Dictionary from ``OrderManager.submit_order``.
            riders: All riders (for the map).
            orders: All orders (for the map).
            route_points: Polyline for the assigned rider (start first).
            est_ticks: Estimated ticks to complete the route, or None.
        """
        order = result["order"]
        rider = result["rider"]
        lines = [
            f"Order #{order.id} accepted for processing.",
            f"Restaurant grid coordinates: {order.res_pos}",
            f"Customer grid coordinates  : {order.cus_pos}",
            f"New rider added: {'Yes' if result['new_rider'] else 'No'}"
            + (
                f" (Rider #{', #'.join(str(r.rider_id) for r in result['new_riders'])})"
                if result["new_rider"]
                else ""
            ),
        ]
        if rider is None:
            lines.append("No rider available; the order remains pending.")
            return "\n".join(lines)
        lines.append(f"Assigned rider: #{rider.rider_id} (status: {rider.state_name})")
        lines.append(f"Rider speed: {rider.speed} units/tick")
        lines.append(
            "Estimated time: "
            + ("unknown" if est_ticks is None else f"{est_ticks} ticks (route to restaurant and customer)")
        )
        lines.append("Route map:")
        lines.append(self.render_map(riders, orders, route_points))
        return "\n".join(lines)
