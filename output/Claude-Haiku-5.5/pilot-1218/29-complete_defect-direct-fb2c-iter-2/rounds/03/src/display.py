"""Text rendering for status, orders, rider logs and the ASCII map."""

from typing import Any, List, Optional, Sequence

import system
from order_model import Order
from rider import STATE_NAMES

Point = Sequence[int]

LEGEND = "Legend: R=Rider S=Restaurant C=Customer .=Empty #=Street *=Route"


class DisplayManager:
    """Produce human-readable text for the CLI."""

    @staticmethod
    def _index(value: int) -> int:
        """Map a coordinate (0-800) to a canvas index (0-16)."""
        return min(max((int(value) + 25) // 50, 0), 2 * system.GRID_SIZE)

    def render_map(self, route: Optional[Sequence[Point]] = None) -> str:
        """Render the 8x8 city as an ASCII map.

        The canvas has one character per 50 units. Cell centres (odd indexes)
        hold '.', 'S', 'C' or 'R'; every other position is street '#'.
        An optional route is drawn with '*' along the streets.

        Args:
            route: Optional list of lattice points to highlight.

        Returns:
            Multi-line string with the map and a legend.
        """
        size = 2 * system.GRID_SIZE + 1
        canvas = [["#"] * size for _ in range(size)]
        for cy in range(system.GRID_SIZE):
            for cx in range(system.GRID_SIZE):
                canvas[2 * cy + 1][2 * cx + 1] = "."

        def put(point: Point, symbol: str) -> None:
            canvas[self._index(point[1])][self._index(point[0])] = symbol

        for order in system.SystemManager.get_orders():
            if order.is_active:
                put(order.res_pos, "S")
                put(order.cus_pos, "C")

        if route:
            for point in route:
                row, col = self._index(point[1]), self._index(point[0])
                if canvas[row][col] == "#":
                    canvas[row][col] = "*"

        for rider in system.SystemManager.get_riders():
            put((rider.x, rider.y), "R")

        rows = ["".join(row) for row in canvas]
        return "\n".join(rows) + "\n" + LEGEND

    def status_text(self) -> str:
        """Return the system snapshot: funds, riders and their orders."""
        riders = system.SystemManager.get_riders()
        orders = system.SystemManager.get_orders()
        active = [o for o in orders if o.is_active]
        lines = [
            "=== System Status ===",
            f"Tick: {system.SystemManager.current_tick()}",
            f"System funds: {system.SystemManager.get_funds()}",
            f"Riders: {len(riders)}",
            f"Active orders: {len(active)}",
        ]
        for rider in riders:
            lines.append(
                f"Rider #{rider.rider_id}: position ({rider.x}, {rider.y}), "
                f"speed {rider.speed}, state {STATE_NAMES[rider.state]}, "
                f"special_case={rider.special_case}")
            if not rider.orders:
                lines.append("  Orders: none")
            for order in rider.orders:
                lines.append(
                    f"  - Order #{order.id} [{order.status}] restaurant "
                    f"{order.raw_res} customer {order.raw_cus}")
        pending = system.SystemManager.get_pending()
        if pending:
            ids = ", ".join(f"#{o.id}" for o in pending)
            lines.append(f"Pending orders (no rider): {ids}")
        return "\n".join(lines)

    def orders_text(self, orders: List[Order]) -> str:
        """Return a table with the details of every order."""
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>14} {'Customer':>14} "
                  f"{'Dist':>6} {'Time':>6} {'Rider':>6} {'Status':<10}")
        lines = [header, "-" * len(header)]
        for order in orders:
            rider = f"#{order.rider_id}" if order.rider_id is not None else "-"
            time_taken = str(order.time_taken) if order.time_taken is not None else "-"
            lines.append(
                f"{order.id:>4} {order.created_tick:>6} "
                f"{str(tuple(order.raw_res)):>14} "
                f"{str(tuple(order.raw_cus)):>14} "
                f"{order.distance:>6} {time_taken:>6} {rider:>6} "
                f"{order.status:<10}")
        return "\n".join(lines)

    def riders_text(self, riders: List[Any]) -> str:
        """Return the status-change log of every rider."""
        if not riders:
            return "No riders."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} log "
                         f"(delivered: {rider.delivered_count}):")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = entry["order_id"] if entry["order_id"] is not None else "-"
                lines.append(
                    f"  tick {entry['tick']:>4} | {entry['event']:<20} | "
                    f"order {order} | pos ({entry['x']}, {entry['y']}) | "
                    f"{STATE_NAMES[entry['state']]}")
        return "\n".join(lines)
