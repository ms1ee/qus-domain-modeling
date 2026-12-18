"""Status displays and ASCII map visualisation."""

from typing import Iterable, List, Optional, Tuple

import globalvar
from path_planner import CELL_SIZE, MAP_SIZE
from rider import STATE_NAMES

Point = Tuple[int, int]

CHAR_UNIT = 50
GRID_CHARS = 2 * (MAP_SIZE // CELL_SIZE) + 1


class DisplayManager:
    """Renders the system state as text for the command line.

    The ASCII map uses one character per 50 units, so intersections (grid
    lines every 100 units) fall on even character positions and blocks fall
    on odd-odd positions. Symbols: 'R' rider, 'S' restaurant, 'C' customer,
    '#' street, '.' empty block interior, '*' planned route.
    """

    def _cell(self, point: Point) -> Tuple[int, int]:
        """Return the (row, column) character position for a map point."""
        col = min(point[0] // CHAR_UNIT, GRID_CHARS - 1)
        row = min(point[1] // CHAR_UNIT, GRID_CHARS - 1)
        return row, col

    def render_map(self, route: Optional[Iterable[Point]] = None) -> str:
        """Render the ASCII map with riders, orders and an optional route.

        Args:
            route: Optional ordered list of street nodes to highlight.

        Returns:
            Multi-line string containing the map and a legend.
        """
        size = GRID_CHARS
        grid = [
            ["#" if (r % 2 == 0 or c % 2 == 0) else "." for c in range(size)]
            for r in range(size)
        ]

        route_list = list(route or [])
        for a, b in zip(route_list, route_list[1:]):
            mid = ((a[0] + b[0]) // 2, (a[1] + b[1]) // 2)
            for point in (a, mid):
                row, col = self._cell(point)
                grid[row][col] = "*"
        if route_list:
            row, col = self._cell(route_list[-1])
            grid[row][col] = "*"

        for order in globalvar.get_value("orders", []) or []:
            if order.status == "completed":
                continue
            row, col = self._cell(order.res_pos)
            grid[row][col] = "S"
            row, col = self._cell(order.cus_pos)
            grid[row][col] = "C"

        for rider in globalvar.get_value("riders", []) or []:
            row, col = self._cell(rider.position)
            grid[row][col] = "R"

        header = "    " + "".join(str(c // 2) if c % 2 == 0 else " " for c in range(size))
        lines = [
            "Map: each character = 50 units; digits mark 100-unit grid lines (x across, y down)",
            header,
        ]
        for r in range(size):
            label = f"{r // 2:>3} " if r % 2 == 0 else "    "
            lines.append(label + "".join(grid[r]))
        lines.append("Legend: R rider, S restaurant, C customer, # street, . block, * route")
        return "\n".join(lines)

    def render_status(self) -> str:
        """Render the system snapshot: funds, riders and their orders."""
        riders = globalvar.get_value("riders", []) or []
        funds = globalvar.get_value("funds", 0)
        tick = globalvar.get_value("tick", 0)
        idle = sum(1 for r in riders if r.state == 0)
        lines = [
            f"=== System Status (tick {tick}) ===",
            f"System funds: {funds}",
            f"Riders: {len(riders)} (idle: {idle})",
        ]
        for rider in riders:
            active = rider.active_orders()
            active_ids = ", ".join(f"#{order.id}" for order in active) or "none"
            all_ids = ", ".join(f"#{order.id}" for order in rider.orders) or "none"
            lines.append(
                f"  Rider #{rider.rider_id}: location ({rider.x}, {rider.y}) | "
                f"status: {STATE_NAMES.get(rider.state, 'unknown')} | "
                f"active orders: {len(active)} [{active_ids}] | "
                f"history: [{all_ids}] | special case: {'yes' if rider.special_case else 'no'}"
            )
        if not riders:
            lines.append("  No riders on duty.")
        return "\n".join(lines)

    def render_orders(self) -> str:
        """Render a table of all orders with timing and assignment data."""
        orders = globalvar.get_value("orders", []) or []
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Distance':>8} {'Taken':>6} {'Status':>10} {'Rider':>6}"
        )
        lines = ["=== Orders ===", header, "-" * len(header)]
        for order in orders:
            taken = order.time_taken
            taken_text = str(taken) if taken is not None else "-"
            rider_text = f"#{order.rider_id}" if order.rider_id is not None else "-"
            restaurant = f"({order.res_pos[0]},{order.res_pos[1]})"
            customer = f"({order.cus_pos[0]},{order.cus_pos[1]})"
            lines.append(
                f"{order.id:>4} {order.start_tick:>6} {restaurant:>12} {customer:>12} "
                f"{order.distance:>8} {taken_text:>6} {order.status:>10} {rider_text:>6}"
            )
        return "\n".join(lines)

    def render_rider_log(self) -> str:
        """Render the status-change history of every rider."""
        riders = globalvar.get_value("riders", []) or []
        if not riders:
            return "No riders on duty."
        lines = ["=== Rider Status Log ==="]
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} (speed {rider.speed} units/tick):")
            for entry in rider.log:
                order_text = f"order #{entry['order_id']}" if entry["order_id"] is not None else "-"
                lines.append(
                    f"  [tick {entry['time']:>4}] {entry['event']:<22} {order_text:<12} "
                    f"location ({entry['x']},{entry['y']}) status {STATE_NAMES.get(entry['state'], 'unknown')}"
                )
        return "\n".join(lines)
