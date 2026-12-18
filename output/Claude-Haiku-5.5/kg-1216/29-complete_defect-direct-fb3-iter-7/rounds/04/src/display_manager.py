"""Status display and ASCII map visualisation."""

from __future__ import annotations

from typing import Any

import globalvar
from path_planner import GRID_CELLS, CELL_SIZE, Point, PathPlanner
from rider import STATE_NAMES

ACTIVE_EXCLUDED = ("completed", "rejected")


class DisplayManager:
    """Formats status, order, rider and map information as text."""

    def render_map(self, route: list[Point] | None = None) -> str:
        """Render the 8x8 ASCII map.

        Symbols: 'R' rider, 'S' restaurant, 'C' customer, '#' street/route,
        '.' empty. Priority when several apply: R > S > C > '#' > '.'.

        Args:
            route: Optional polyline to highlight with '#'.

        Returns:
            Multi-line string containing the map and a legend.
        """
        grid = [["." for _ in range(GRID_CELLS)] for _ in range(GRID_CELLS)]
        if route:
            for col, row in PathPlanner.cells_on_route(route):
                if 0 <= col < GRID_CELLS and 0 <= row < GRID_CELLS:
                    grid[row][col] = "#"

        def place(point: Point, symbol: str) -> None:
            col, row = PathPlanner.cell_of(point)
            grid[row][col] = symbol

        orders = [o for o in globalvar.get_value("orders", []) if o.status not in ACTIVE_EXCLUDED]
        for order in orders:
            place(order.cus_pos, "C")
            place(order.res_pos, "S")
        riders = globalvar.get_value("riders", []) or []
        for rider in riders:
            place(rider.position, "R")

        lines = ["   " + " ".join(str(c) for c in range(GRID_CELLS)) + "   <- column (x // 100)"]
        for row in range(GRID_CELLS - 1, -1, -1):
            lines.append(f"{row:>2} " + " ".join(grid[row]))
        lines.append("   ^ row (y // 100)")
        lines.append("Legend: R=rider  S=restaurant  C=customer  #=street/route  .=empty")
        return "\n".join(lines)

    def format_status(self, issues: list[str] | None = None) -> str:
        """Return a snapshot of funds, riders and their orders.

        Args:
            issues: Consistency problems to report (optional).
        """
        riders = globalvar.get_value("riders", []) or []
        lines = [
            f"Tick: {globalvar.get_value('tick', 0)}",
            f"System funds: {globalvar.get_value('funds', 0)}",
            f"Riders: {len(riders)}",
        ]
        for rider in riders:
            order_ids = ", ".join(str(o.id) for o in rider.orders) or "none"
            lines.append(
                f"  Rider #{rider.rider_id:<3} | state: {rider.state_name:<10} | "
                f"pos: ({rider.x},{rider.y}) | speed: {rider.speed} | "
                f"orders: {order_ids}"
                + (" | waiting" if rider.special_case else "")
            )
        if issues:
            lines.append("Consistency issues:")
            lines.extend(f"  ! {issue}" for issue in issues)
        else:
            lines.append("Consistency check: OK")
        return "\n".join(lines)

    def format_orders(self, orders: list[Any]) -> str:
        """Return a table with details for every order.

        Columns: ID, start tick, restaurant, customer, distance, time taken,
        rider and status.
        """
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} | {'Start':>6} | {'Restaurant':<12} | {'Customer':<12} | "
                  f"{'Distance':>8} | {'Time':>12} | {'Rider':>5} | Status")
        lines = [header, "-" * len(header)]
        for order in orders:
            time_text = str(order.time_taken) if order.time_taken is not None else "in progress"
            rider_text = str(order.rider_id) if order.rider_id is not None else "-"
            lines.append(
                f"{order.id:>4} | {order.created_tick:>6} | "
                f"{str(order.res_raw):<12} | {str(order.cus_raw):<12} | "
                f"{order.distance:>8} | {time_text:>12} | {rider_text:>5} | {order.status}"
            )
        return "\n".join(lines)

    def format_rider_logs(self, riders: list[Any]) -> str:
        """Return every recorded status change for all riders."""
        if not riders:
            return "No riders yet."
        blocks: list[str] = []
        for rider in riders:
            blocks.append(f"Rider #{rider.rider_id} (current state: {rider.state_name})")
            if not rider.log:
                blocks.append("  (no events)")
            for entry in rider.log:
                order_text = str(entry["order_id"]) if entry["order_id"] is not None else "-"
                blocks.append(
                    f"  tick {entry['tick']:>5} | {entry['event']:<22} | order {order_text:>4} | "
                    f"pos ({entry['x']},{entry['y']}) | state {STATE_NAMES.get(entry['state'], '?')}"
                )
        return "\n".join(blocks)

    def format_route_summary(self, rider: Any, order: Any, route: list[Point],
                             length: int, ticks: int) -> str:
        """Describe the assigned rider's planned route.

        Args:
            rider: Assigned rider.
            order: The new order.
            route: Waypoint polyline from rider through restaurant to customer.
            length: Total route length in units.
            ticks: Estimated travel time in ticks.
        """
        cell_res = PathPlanner.cell_of(order.res_pos)
        cell_cus = PathPlanner.cell_of(order.cus_pos)
        waypoints = " -> ".join(f"({x},{y})" for x, y in route)
        return "\n".join([
            f"Order #{order.id} assigned to Rider #{rider.rider_id}",
            f"Restaurant: {order.res_raw} (grid cell {cell_res})  |  "
            f"Customer: {order.cus_raw} (grid cell {cell_cus})",
            f"Rider speed: {rider.speed} units/tick  |  Route length: {length} units  |  "
            f"Estimated time: {ticks} tick(s)",
            f"Route: {waypoints}",
        ])

    def format_help(self) -> str:
        """Return the command menu text."""
        return "\n".join([
            "Commands:",
            "  start (s)   - enter restaurant and customer coordinates (0-800) and dispatch",
            "  status (st) - funds, riders, their states and orders",
            "  orders (o)  - details for all orders",
            "  riders (r)  - status-change log for all riders",
            "  map (m)     - current ASCII map",
            "  tick (t) [n]- advance the simulation by n ticks (default 1)",
            "  history     - list entered commands (use !! or !n to re-run)",
            "  help (h)    - show this menu",
            f"  quit (q) / exit (x) - save state and exit",
            "Coordinates: four integers, restaurant x y then customer x y, each 0-800.",
        ])


__all__ = ["DisplayManager", "CELL_SIZE"]
