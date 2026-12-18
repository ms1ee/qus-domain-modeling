"""Status text and ASCII map rendering."""

from __future__ import annotations

from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from path_planner import CELL_SIZE, LATTICE_STEP, MAP_SIZE, is_street_point
from rider import STATE_NAMES

DEFAULT_SYMBOLS = {
    "R": "R",
    "S": "S",
    "C": "C",
    "empty": ".",
    "street": "#",
    "route": "*",
}


class DisplayManager:
    """Produces human-readable text for the command-line interface.

    Attributes:
        map_symbols: Mapping of semantic names to map characters.
    """

    def __init__(self, map_symbols: Optional[Dict[str, str]] = None) -> None:
        self.map_symbols = dict(DEFAULT_SYMBOLS)
        if map_symbols:
            self.map_symbols.update(map_symbols)
        self._size = MAP_SIZE // LATTICE_STEP + 1

    def render_status(self, system) -> str:
        """Return a snapshot of funds, riders and their orders."""
        riders = system.riders
        lines = [
            f"=== System Status (tick {system.current_tick}) ===",
            f"System funds: {system.funds}",
            f"Riders: {len(riders)}",
            f"Pending orders: {len(system.order_manager.pending_orders)}",
        ]
        for rider in riders:
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id}: position=({rider.x}, {rider.y}) "
                f"status={STATE_NAMES.get(rider.state, 'unknown')} "
                f"orders={len(rider.orders)} {order_ids}"
            )
        return "\n".join(lines)

    def render_orders(self, orders: Iterable) -> str:
        """Return a table of order details."""
        header = (f"{'ID':>4} | {'Start':>5} | {'Restaurant':>12} | {'Customer':>12} | "
                  f"{'Distance':>8} | {'Time':>5} | {'Rider':>5} | Status")
        lines = ["=== Orders ===", header, "-" * len(header)]
        count = 0
        for order in orders:
            count += 1
            time_txt = "-" if order.time_taken is None else str(order.time_taken)
            rider_txt = "-" if order.rider_id is None else str(order.rider_id)
            lines.append(
                f"{order.id:>4} | {order.start_time:>5} | {str(order.restaurant):>12} | "
                f"{str(order.customer):>12} | {order.distance:>8.1f} | {time_txt:>5} | "
                f"{rider_txt:>5} | {order.status}"
            )
        if count == 0:
            lines.append("(no orders yet)")
        return "\n".join(lines)

    def render_rider_log(self, riders: Iterable) -> str:
        """Return the status-change history of every rider."""
        lines = ["=== Rider Status Log ==="]
        any_entry = False
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} (speed {rider.speed}):")
            for entry in rider.log:
                any_entry = True
                order_txt = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"  tick {entry['tick']:>4} | {entry['event']:<20} | order {order_txt:>4} | "
                    f"pos ({entry['x']}, {entry['y']}) | state {STATE_NAMES.get(entry['state'], '?')}"
                )
        if not any_entry:
            lines.append("(no events recorded)")
        return "\n".join(lines)

    def render_map(self, riders: Sequence, orders: Sequence = (),
                   route: Optional[Sequence[Tuple[int, int]]] = None) -> str:
        """Render the ASCII map.

        The canvas has one character per 50-unit lattice point (17x17). Street
        points (x or y multiple of 100) show '#'; cell centers show '.'.
        Priority of overlays: R (rider) > S (restaurant) > C (customer) > route '*'.

        Args:
            riders: Riders whose positions are marked with 'R'.
            orders: Orders whose restaurant/customer centers are marked.
            route: Optional polyline drawn with '*'.
        """
        n = self._size
        grid: List[List[str]] = []
        for row in range(n):
            y = (n - 1 - row) * LATTICE_STEP
            line = []
            for col in range(n):
                x = col * LATTICE_STEP
                if is_street_point(x, y):
                    line.append(self.map_symbols["street"])
                else:
                    line.append(self.map_symbols["empty"])
            grid.append(line)

        if route:
            for x, y in route:
                row, col = self._to_cell(x, y)
                if grid[row][col] in (self.map_symbols["street"], self.map_symbols["empty"]):
                    grid[row][col] = self.map_symbols["route"]

        for order in orders:
            row, col = self._to_cell(*order.restaurant)
            grid[row][col] = self.map_symbols["S"]
            row, col = self._to_cell(*order.customer)
            grid[row][col] = self.map_symbols["C"]

        for rider in riders:
            row, col = self._to_cell(rider.x, rider.y)
            grid[row][col] = self.map_symbols["R"]

        lines = ["=== Map (800x800, 8x8 blocks) ==="]
        for row in range(n):
            y = (n - 1 - row) * LATTICE_STEP
            label = f"{y:>4} " if y % CELL_SIZE == 0 else "     "
            lines.append(label + " ".join(grid[row]))
        lines.append("Legend: R=Rider S=Restaurant C=Customer .=empty #=street *=route")
        lines.append("Axis: x increases to the right (0..800), y increases upward; labels mark streets")
        return "\n".join(lines)

    def _to_cell(self, x: float, y: float) -> Tuple[int, int]:
        """Map a map coordinate to (row, col) on the ASCII canvas."""
        n = self._size
        col = min(max(int(round(x / LATTICE_STEP)), 0), n - 1)
        row = min(max(n - 1 - int(round(y / LATTICE_STEP)), 0), n - 1)
        return row, col
