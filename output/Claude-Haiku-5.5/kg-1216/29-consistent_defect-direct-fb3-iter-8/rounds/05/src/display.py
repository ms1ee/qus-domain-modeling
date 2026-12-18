"""Display helpers: ASCII map, status snapshots, order tables, and rider logs."""

from typing import Iterable, List, Optional, Sequence, Tuple

from config import CELL_SIZE, GRID_CELLS, STATE_NAMES
from order_model import STATUS_COMPLETED, Order
from path_planner import Point
from rider import Rider


class DisplayManager:
    """Formats simulator state for the command line.

    The ASCII map has ``2 * GRID_CELLS + 1`` characters per side (17 x 17).
    Intersections (multiples of 100 units) sit on even indices, streets are
    drawn as ``#`` and empty blocks as ``.``.

    Symbols:
        R rider, S restaurant, C customer, # street, . empty, * route.
    """

    def __init__(self, cell_size: int = CELL_SIZE, grid_cells: int = GRID_CELLS) -> None:
        """Create a display manager for a grid with the given geometry."""
        self.cell_size = cell_size
        self.grid_cells = grid_cells

    def _map_index(self, point: Point) -> Tuple[int, int]:
        """Convert a map point to ``(row, col)`` character indices."""
        max_index = self.grid_cells * 2
        col = min(max(point[0] * 2 // self.cell_size, 0), max_index)
        row = min(max(point[1] * 2 // self.cell_size, 0), max_index)
        return row, col

    def render_map(
        self,
        riders: Optional[Iterable[Rider]] = None,
        orders: Optional[Iterable[Order]] = None,
        route: Optional[Sequence[Point]] = None,
    ) -> str:
        """Render the ASCII map with riders, orders, and an optional route.

        Args:
            riders: Riders to draw as ``R``.
            orders: Orders whose restaurants (``S``) and customers (``C``) are drawn.
            route: Positions visited by a rider, drawn as ``*`` line segments.

        Returns:
            The map as a multi-line string.
        """
        size = self.grid_cells * 2 + 1
        canvas = [
            ["#" if (r % 2 == 0 or c % 2 == 0) else "." for c in range(size)]
            for r in range(size)
        ]
        if route:
            for point in route:
                row, col = self._map_index(point)
                if canvas[row][col] not in "SCR":
                    canvas[row][col] = "*"
        for order in orders or []:
            if order.status == STATUS_COMPLETED:
                continue
            row, col = self._map_index(order.res_pos)
            canvas[row][col] = "S"
            row, col = self._map_index(order.cus_pos)
            canvas[row][col] = "C"
        for rider in riders or []:
            row, col = self._map_index((rider.x, rider.y))
            canvas[row][col] = "R"

        lines = ["".join(row) for row in canvas]
        lines.append("Legend: R rider  S restaurant  C customer  # street  . empty  * route")
        lines.append(f"Grid: {self.grid_cells}x{self.grid_cells} cells of {self.cell_size} units")
        return "\n".join(lines)

    def render_status(self, funds: int, riders: Sequence[Rider], tick: int) -> str:
        """Return a snapshot of funds, riders, and their active orders."""
        lines = [
            f"Tick: {tick}",
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
        ]
        for rider in riders:
            active_ids = [str(o.id) for o in rider.active_orders()]
            order_text = ", ".join(active_ids) if active_ids else "-"
            lines.append(
                f"  R{rider.rider_id}: at ({rider.x},{rider.y}) "
                f"status={STATE_NAMES.get(rider.state, 'unknown')} "
                f"active_orders={rider.active_order_count()} [{order_text}]"
            )
        return "\n".join(lines)

    def render_orders(self, orders: Sequence[Order]) -> str:
        """Return a table with details for every order."""
        if not orders:
            return "No orders yet."
        lines = ["ID  start  restaurant   customer     dist  time  rider  status"]
        for order in orders:
            taken = order.time_taken()
            time_text = str(taken) if taken is not None else "-"
            rider_text = f"R{order.rider_id}" if order.rider_id is not None else "-"
            lines.append(
                f"{order.id:<3} {order.start_tick:<6} "
                f"({order.res_pos[0]},{order.res_pos[1]})".ljust(30)
                + f"({order.cus_pos[0]},{order.cus_pos[1]})".ljust(13)
                + f"{order.distance:<5} {time_text:<5} {rider_text:<6} {order.status}"
            )
        return "\n".join(lines)

    def render_rider_logs(self, riders: Sequence[Rider]) -> str:
        """Return every recorded status-change event for all riders.

        Uses the detailed ``events`` history, which includes tick and location.
        """
        lines: List[str] = []
        for rider in riders:
            lines.append(f"R{rider.rider_id} (speed {rider.speed}/tick):")
            events = getattr(rider, "events", [])
            if not events:
                lines.append("  no events")
            for entry in events:
                order_text = f"order #{entry['order_id']}" if entry["order_id"] is not None else "-"
                lines.append(
                    f"  tick {entry['tick']:<5} {entry['event']:<20} "
                    f"{order_text:<12} at ({entry['x']},{entry['y']})"
                )
        return "\n".join(lines) if lines else "No riders."
