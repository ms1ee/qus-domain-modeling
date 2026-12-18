"""Status display and ASCII map visualisation."""

from typing import Iterable, List, Optional, Sequence

import globalvar
from order_model import CELL_SIZE, GRID_CELLS, to_grid_index
from rider import STATE_NAMES
from system import SystemManager

MAP_LEGEND = "Legend: R rider  S restaurant  C customer  # street/route  . empty"


class DisplayManager:
    """Renders system status, orders, rider logs and the 8x8 map as text."""

    def __init__(self, system: SystemManager) -> None:
        """Create a display bound to a system manager.

        Args:
            system: The system whose state is displayed.
        """
        self.system = system

    @staticmethod
    def _cell(point: Sequence[int]) -> tuple:
        """Return the ``(column, row)`` grid cell for a map point."""
        return to_grid_index(point[0]), to_grid_index(point[1])

    def render_map(self, routes: Optional[Iterable[Sequence[Sequence[int]]]] = None) -> str:
        """Render the 8x8 ASCII map.

        Route cells are drawn as '#', then restaurants ('S') and customers ('C')
        of active orders, and finally riders ('R') on top. The top row is the
        highest y value (north is up).

        Args:
            routes: Optional lists of map points to draw as connected routes.

        Returns:
            Multi-line string containing the map and legend.
        """
        size = GRID_CELLS
        canvas = [["." for _ in range(size)] for _ in range(size)]
        for route in routes or []:
            for point in route:
                col, row = self._cell(point)
                canvas[row][col] = "#"
        for order in self.system.order_manager.active_orders():
            col, row = self._cell(order.restaurant_pos)
            canvas[row][col] = "S"
            col, row = self._cell(order.customer_pos)
            canvas[row][col] = "C"
        for rider in self.system.riders:
            col, row = self._cell(rider.position)
            canvas[row][col] = "R"

        lines = ["    " + " ".join(str(c) for c in range(size))]
        for row in range(size - 1, -1, -1):
            lines.append(f"{row:>3} " + " ".join(canvas[row]))
        lines.append(MAP_LEGEND)
        return "\n".join(lines)

    def render_status(self) -> str:
        """Render funds, rider count and a per-rider snapshot."""
        sm = self.system
        lines = [
            f"System time: {sm.current_time} tick(s)",
            f"System funds: {sm.funds}",
            f"Riders: {len(sm.riders)}",
            f"Active orders: {len(sm.order_manager.active_orders())}",
        ]
        for rider in sm.riders:
            col, row = self._cell(rider.position)
            order_ids = [o.id for o in rider.orders] or "none"
            lines.append(
                f"  Rider #{rider.rider_id}: pos=({rider.x},{rider.y}) "
                f"cell=({col},{row}) speed={rider.speed} "
                f"state={STATE_NAMES.get(rider.state, 'unknown')} orders={order_ids}"
            )
        return "\n".join(lines)

    def render_orders(self) -> str:
        """Render details of all orders in the history."""
        orders = self.system.order_manager.all_orders()
        if not orders:
            return "No orders yet."
        lines = [
            "ID  Start  Restaurant   Customer     Distance  Taken  Rider  Status",
        ]
        for o in orders:
            rider = f"#{o.rider_id}" if o.rider_id is not None else "-"
            taken = o.time_taken if o.time_taken is not None else "-"
            lines.append(
                f"{o.id:<3} {o.start_time:<6} "
                f"{str(o.restaurant_input):<12} {str(o.customer_input):<12} "
                f"{o.distance:<9.1f} {str(taken):<6} {rider:<6} {o.status}"
            )
        return "\n".join(lines)

    def render_riders(self) -> str:
        """Render every status change recorded for every rider."""
        riders = self.system.riders
        if not riders:
            return "No riders yet."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} ({rider.state_name}):")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = entry["order_id"] if entry["order_id"] is not None else "-"
                lines.append(
                    f"  t={entry['time']:<5} {entry['event']:<22} "
                    f"order={order!s:<5} pos=({entry['x']},{entry['y']}) "
                    f"state={STATE_NAMES.get(entry['state'], 'unknown')}"
                )
        return "\n".join(lines)

    def render_route_summary(self, rider_id: int, speed: int, ticks: int, trail_cells: int) -> str:
        """Return a one-line summary for a route."""
        return (
            f"Rider #{rider_id}: speed {speed} units/tick, "
            f"{ticks} tick(s), {trail_cells} grid cell(s) visited"
        )


__all__ = ["DisplayManager", "CELL_SIZE", "globalvar"]
