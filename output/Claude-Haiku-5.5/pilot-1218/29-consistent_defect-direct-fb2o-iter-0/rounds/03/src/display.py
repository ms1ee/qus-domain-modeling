"""Text rendering for status, orders, rider logs and the ASCII map."""

import math
from typing import Any, Dict, List, Optional, Sequence

from constants import (
    CELL_SIZE,
    DISPLAY_CELL,
    MAP_CHARS,
    ORDER_COMPLETED,
    RECRUIT_COST,
    STATE_NAMES,
)
from path_planner import PathPlanner, Point


class DisplayManager:
    """Builds the textual output shown to the user."""

    # ------------------------------------------------------------------
    # Map
    # ------------------------------------------------------------------
    @staticmethod
    def _cell_of(point: Sequence[int]) -> tuple:
        """Return the (row, col) character cell containing ``point``."""
        col = min(max(int(point[0]) // DISPLAY_CELL, 0), MAP_CHARS - 1)
        row = min(max(int(point[1]) // DISPLAY_CELL, 0), MAP_CHARS - 1)
        return row, col

    @staticmethod
    def _put(grid: List[List[str]], point: Sequence[int], symbol: str) -> None:
        """Place ``symbol`` in the grid cell covering ``point``."""
        row, col = DisplayManager._cell_of(point)
        grid[row][col] = symbol

    @classmethod
    def _draw_route(cls, grid: List[List[str]], route: Sequence[Point]) -> None:
        """Draw a connected line of '*' characters along the route."""
        for a, b in zip(route, route[1:]):
            dist = PathPlanner.manhattan(a, b)
            steps = max(1, dist // 10)
            for i in range(steps + 1):
                x = a[0] + ((b[0] - a[0]) * i) // steps
                y = a[1] + ((b[1] - a[1]) * i) // steps
                row, col = cls._cell_of((x, y))
                if grid[row][col] in "#.":
                    grid[row][col] = "*"

    def render_map(
        self,
        riders: Sequence[Any],
        orders: Sequence[Any] = (),
        route: Optional[Sequence[Point]] = None,
    ) -> str:
        """Render the 16x16 ASCII map.

        Symbols: R rider, S restaurant, C customer, # street, . empty,
        * route line.

        Args:
            riders: Riders to mark on the map.
            orders: Orders whose restaurant/customer points should be shown
                (completed orders are hidden).
            route: Optional list of waypoints drawn as a connected line.

        Returns:
            The map as a multi-line string.
        """
        grid = [
            [
                "#" if (c * DISPLAY_CELL) % CELL_SIZE == 0 or (r * DISPLAY_CELL) % CELL_SIZE == 0 else "."
                for c in range(MAP_CHARS)
            ]
            for r in range(MAP_CHARS)
        ]
        if route:
            self._draw_route(grid, route)
        for order in orders:
            if order.status != ORDER_COMPLETED:
                self._put(grid, order.res_pos, "S")
                self._put(grid, order.cus_pos, "C")
        for rider in riders:
            self._put(grid, rider.position, "R")
        lines = [f"{r * DISPLAY_CELL:>4} |" + " ".join(row) for r, row in enumerate(grid)]
        lines.append("     x: 0 .. 750 (one char = 50 units)")
        lines.append("Legend: R rider  S restaurant  C customer  # street  . empty  * route")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Status and tables
    # ------------------------------------------------------------------
    def format_status(self, system: Any) -> str:
        """Return a snapshot of funds, riders and consistency information."""
        lines = [f"=== System status (tick {system.tick_count}) ==="]
        lines.append(f"System funds: {system.funds}")
        lines.append(f"Riders: {len(system.riders)} (idle: {system.idle_rider_count()})")
        lines.append(f"Pending orders: {system.pending_order_count()}")
        for rider in system.riders:
            active = [o.id for o in rider.active_orders()]
            lines.append(
                f"  Rider #{rider.rider_id}: position ({rider.x}, {rider.y}) | "
                f"status: {STATE_NAMES[rider.state]} | active orders: {len(active)} {active} | "
                f"total orders: {len(rider.orders)}"
            )
        issues = system.check_consistency()
        if issues:
            lines.append("Consistency warnings:")
            lines.extend(f"  - {msg}" for msg in issues)
        else:
            lines.append("Consistency: OK")
        return "\n".join(lines)

    def format_orders(self, orders: Sequence[Any]) -> str:
        """Return a table of all orders with timing and efficiency data."""
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4} {'start':>6} {'restaurant':>12} {'customer':>12} "
            f"{'distance':>8} {'time taken':>10} {'eff(u/t)':>9} {'rider':>6} {'status':>11}"
        )
        lines = [header, "-" * len(header)]
        for o in orders:
            taken = o.time_taken()
            efficiency = f"{o.distance / taken:.1f}" if taken else "-"
            rider = f"#{o.rider_id}" if o.rider_id is not None else "-"
            lines.append(
                f"{o.id:>4} {o.created_tick:>6} {str(o.res_pos):>12} {str(o.cus_pos):>12} "
                f"{o.distance:>8} {str(taken) if taken is not None else '-':>10} "
                f"{efficiency:>9} {rider:>6} {o.status:>11}"
            )
        return "\n".join(lines)

    def format_rider_logs(self, riders: Sequence[Any]) -> str:
        """Return every recorded status change for all riders."""
        if not riders:
            return "No riders recruited yet."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} history ({len(rider.log)} events):")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = entry["order_id"] if entry["order_id"] is not None else "-"
                lines.append(
                    f"  t={entry['tick']:<5} {entry['event']:<20} order={order!s:<5} "
                    f"at ({entry['x']}, {entry['y']}) state={STATE_NAMES[entry['state']]}"
                )
        return "\n".join(lines)

    def format_start_result(self, result: Dict[str, Any]) -> str:
        """Return the response for a newly submitted order.

        Includes the grid coordinates, whether a rider was recruited, the
        assigned rider, speed/time estimate and a route map.
        """
        order = result["order"]
        rider = result["rider"]
        lines = [
            f"Order #{order.id} created.",
            f"Restaurant grid point: {order.res_pos}",
            f"Customer grid point: {order.cus_pos}",
        ]
        if result["new_rider_added"]:
            ids = ", ".join(f"#{r.rider_id}" for r in result["new_riders"])
            lines.append(f"New rider added: yes ({ids}, cost {RECRUIT_COST} each)")
        else:
            lines.append("New rider added: no")
        if rider is None:
            lines.append("Assigned rider: none available, the order stays pending.")
            return "\n".join(lines)
        distance = PathPlanner.euclidean(rider.position, order.res_pos)
        stops = [order.res_pos, order.cus_pos]
        waypoints = PathPlanner.full_route(rider.position, stops)
        length = PathPlanner.route_length(rider.position, waypoints)
        eta = math.ceil(length / rider.speed) if length else 0
        route = [rider.position] + waypoints
        lines.extend(
            [
                f"Assigned rider: #{rider.rider_id} (distance to restaurant: {distance:.1f})",
                f"Speed: {rider.speed} units/tick",
                f"Route length: {length} units, estimated time: {eta} ticks",
                "Route map (S restaurant, C customer, R rider, * route):",
                self.render_map([rider], [order], route),
            ]
        )
        return "\n".join(lines)
