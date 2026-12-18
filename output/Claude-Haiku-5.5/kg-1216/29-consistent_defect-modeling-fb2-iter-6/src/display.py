"""Status display and ASCII map rendering."""

from __future__ import annotations

import logging
from typing import Iterable

from order_model import COMPLETED, GRID_CELL_SIZE, MAP_SIZE, Order
from rider import STATE_NAMES, Rider
from system import SystemManager

logger = logging.getLogger(__name__)

SCALE = 50                              # one character = 50 units
GRID_POINTS = MAP_SIZE // SCALE + 1     # 17 x 17 points (16 x 16 cells)


def _to_cell(x: int, y: int) -> tuple[int, int]:
    """Convert a map coordinate to (column, row) character indices."""
    col = min(max(int(round(x / SCALE)), 0), GRID_POINTS - 1)
    row = min(max(int(round(y / SCALE)), 0), GRID_POINTS - 1)
    return col, row


def _segment_cells(c1: int, r1: int, c2: int, r2: int) -> list[tuple[int, int]]:
    """Return the cells of an L-shaped line from (c1, r1) to (c2, r2)."""
    cells: list[tuple[int, int]] = []
    step = 1 if c2 >= c1 else -1
    for c in range(c1, c2 + step, step):
        cells.append((c, r1))
    step = 1 if r2 >= r1 else -1
    for r in range(r1, r2 + step, step):
        cells.append((c2, r))
    return cells


class DisplayManager:
    """Renders the system state as text for the command line.

    Attributes:
        system: The SystemManager whose state is displayed.
    """

    def __init__(self, system: SystemManager) -> None:
        self.system = system

    def render_map(self, route_points: Iterable[tuple[int, int]] | None = None) -> str:
        """Render the ASCII map.

        Symbols: 'R' rider, 'S' restaurant, 'C' customer, '.' empty,
        '#' street, '*' planned route. Origin (0, 0) is the top-left corner.

        Args:
            route_points: Optional polyline to draw as connected segments.

        Returns:
            Multi-line string containing the map and a legend.
        """
        size = GRID_POINTS
        grid = [
            ["#" if (c * SCALE) % GRID_CELL_SIZE == 0 or (r * SCALE) % GRID_CELL_SIZE == 0 else "."
             for c in range(size)]
            for r in range(size)
        ]

        if route_points:
            cells = [_to_cell(x, y) for x, y in route_points]
            for (c1, r1), (c2, r2) in zip(cells, cells[1:]):
                for c, r in _segment_cells(c1, r1, c2, r2):
                    grid[r][c] = "*"

        for order in self.system.orders:
            if order.status == COMPLETED:
                continue
            c, r = _to_cell(*order.res_pos)
            grid[r][c] = "S"
            c, r = _to_cell(*order.cus_pos)
            grid[r][c] = "C"

        for rider in self.system.riders:
            c, r = _to_cell(rider.x, rider.y)
            grid[r][c] = "R"

        lines = [" ".join(row) for row in grid]
        lines.append("Legend: R=Rider S=Restaurant C=Customer #=Street .=Empty "
                     "*=Route (1 char = 50 units)")
        return "\n".join(lines)

    def render_status(self) -> str:
        """Return the system snapshot: time, funds, riders and their orders."""
        system = self.system
        lines = [
            f"Simulated time: tick {system.simulated_time}",
            f"System funds: {system.funds}",
            f"Riders: {len(system.riders)}",
        ]
        for rider in system.riders:
            active = rider.active_orders()
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id}: location ({rider.x}, {rider.y}) | "
                f"status: {rider.state_name} | active orders: {len(active)} | "
                f"orders: {order_ids if order_ids else '[]'}"
            )
        return "\n".join(lines)

    def render_orders(self, orders: Iterable[Order] | None = None) -> str:
        """Return a table with details for every order.

        Args:
            orders: Orders to show (defaults to all system orders).
        """
        orders = list(self.system.orders if orders is None else orders)
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Distance':>9} {'Taken':>6} {'Rider':>6} {'Status':>11}")
        lines = [header, "-" * len(header)]
        if not orders:
            lines.append("No orders yet.")
        for o in orders:
            start = "-" if o.start_time is None else str(o.start_time)
            taken = "-" if o.time_taken is None else str(o.time_taken)
            rider = "-" if o.rider_id is None else f"#{o.rider_id}"
            lines.append(
                f"{o.id:>4} {start:>6} {str(o.res_pos):>12} {str(o.cus_pos):>12} "
                f"{o.distance:>9.1f} {taken:>6} {rider:>6} {o.status:>11}"
            )
        return "\n".join(lines)

    def render_rider_log(self, riders: Iterable[Rider] | None = None) -> str:
        """Return every recorded status change for the riders.

        Args:
            riders: Riders to show (defaults to all system riders).
        """
        riders = list(self.system.riders if riders is None else riders)
        lines: list[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                state = STATE_NAMES.get(entry["state"], "unknown")
                lines.append(
                    f"  t={entry['time']:<5} event={entry['event']:<20} "
                    f"order={order:<5} state={state:<11} location={tuple(entry['location'])}"
                )
        return "\n".join(lines) if lines else "No riders yet."
