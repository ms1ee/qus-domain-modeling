"""Status text and ASCII map rendering for the command-line interface.

Map layout: each character represents 50 units. Street intersections (points
where both coordinates are multiples of 100) are shown as '+', street segments
as '-' or '|', and cell centres (restaurants and customers) as '.', 'R' and 'C'.
Riders are drawn as letters A, B, C... based on their rider ID.
"""

from typing import Iterable, List, Sequence, Tuple

import config
from rider import STATE_NAMES

Point = Tuple[int, int]


class DisplayManager:
    """Renders the status screens and the ASCII map."""

    INTERSECTION = "+"
    H_STREET = "-"
    V_STREET = "|"
    BLOCK = "."
    RESTAURANT = "R"
    CUSTOMER = "C"
    ROUTE = "*"

    def __init__(self) -> None:
        """Prepare map dimensions."""
        self.half = config.GRID_CELL // 2
        self.size = 2 * config.GRID_DIM + 1

    def _index(self, value: int) -> int:
        """Convert a map coordinate into a canvas index."""
        return min(max(int(value) // self.half, 0), self.size - 1)

    def _base_canvas(self) -> List[List[str]]:
        """Build the empty street grid."""
        canvas: List[List[str]] = []
        for row in range(self.size):
            line: List[str] = []
            for col in range(self.size):
                if row % 2 == 0 and col % 2 == 0:
                    line.append(self.INTERSECTION)
                elif row % 2 == 0:
                    line.append(self.H_STREET)
                elif col % 2 == 0:
                    line.append(self.V_STREET)
                else:
                    line.append(self.BLOCK)
            canvas.append(line)
        return canvas

    def _draw_segment(self, canvas: List[List[str]], start: Point, end: Point,
                      symbol: str) -> None:
        """Draw an axis-aligned route segment onto the canvas."""
        r1, c1 = self._index(start[1]), self._index(start[0])
        r2, c2 = self._index(end[1]), self._index(end[0])
        if c1 == c2:
            for row in range(min(r1, r2), max(r1, r2) + 1):
                canvas[row][c1] = symbol
        elif r1 == r2:
            for col in range(min(c1, c2), max(c1, c2) + 1):
                canvas[r1][col] = symbol
        else:
            canvas[r1][c1] = symbol
            canvas[r2][c2] = symbol

    @staticmethod
    def rider_symbol(rider_id: int) -> str:
        """Return the map letter used for a rider."""
        return chr(ord("A") + (int(rider_id) - 1) % 26)

    def render_map(self, riders: Iterable, orders: Iterable,
                   route: Sequence[Point] = None) -> str:
        """Render the ASCII map with riders, active orders and an optional route.

        Args:
            riders: Riders to display.
            orders: Orders; completed orders are not shown.
            route: Optional polyline of points drawn with '*'.

        Returns:
            Multi-line string containing the map and a legend.
        """
        canvas = self._base_canvas()
        if route and len(route) > 1:
            for start, end in zip(route, route[1:]):
                self._draw_segment(canvas, start, end, self.ROUTE)

        for order in orders:
            if order.status == "completed":
                continue
            r, c = self._index(order.res_pos[1]), self._index(order.res_pos[0])
            canvas[r][c] = self.RESTAURANT
            r, c = self._index(order.cus_pos[1]), self._index(order.cus_pos[0])
            canvas[r][c] = self.CUSTOMER

        for rider in riders:
            r, c = self._index(rider.y), self._index(rider.x)
            canvas[r][c] = self.rider_symbol(rider.rider_id)

        lines = ["Map (x: left->right, y: top->bottom, 1 char = 50 units)"]
        for row_index, row in enumerate(canvas):
            label = f"{row_index * self.half:>4} "
            lines.append(label + " ".join(row))
        lines.append("")
        lines.append("Legend: + intersection  - | street  . block centre  "
                     "R restaurant  C customer  * route  A-Z rider")
        return "\n".join(lines)

    def status_text(self, funds: int, tick: int, riders: Sequence,
                    issues: Sequence[str] = ()) -> str:
        """Return the snapshot shown by the ``status`` command."""
        lines = [f"Tick: {tick} | System funds: {funds} | Riders: {len(riders)}"]
        if not riders:
            lines.append("  No riders recruited yet.")
        for rider in riders:
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id:<3} pos=({rider.x},{rider.y}) "
                f"state={STATE_NAMES.get(rider.state, rider.state)} "
                f"speed={rider.speed} orders={len(rider.orders)} {order_ids}"
            )
        if issues:
            lines.append("  Consistency issues:")
            lines.extend(f"    - {issue}" for issue in issues)
        return "\n".join(lines)

    def orders_text(self, orders: Sequence) -> str:
        """Return the table shown by the ``orders`` command."""
        if not orders:
            return "No orders yet."
        lines = []
        for o in orders:
            rider_text = o.rider_id if o.rider_id is not None else "-"
            time_text = o.time_taken if o.time_taken is not None else "-"
            eff_text = o.efficiency if o.efficiency is not None else "-"
            lines.append(
                f"Order #{o.id:<4} start_tick={o.start_time:<5} "
                f"restaurant={o.res_pos} customer={o.cus_pos} "
                f"distance={o.distance} status={o.status} rider={rider_text} "
                f"time_taken={time_text} efficiency={eff_text}"
            )
        return "\n".join(lines)

    def riders_text(self, riders: Sequence) -> str:
        """Return the status-change history for every rider."""
        if not riders:
            return "No riders recruited yet."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} (speed {rider.speed}):")
            for entry in rider.log:
                order_text = entry["order_id"] if entry["order_id"] is not None else "-"
                lines.append(
                    f"  t={entry['tick']:>4} {entry['event']:<22} "
                    f"order={order_text:<5} pos=({entry['x']},{entry['y']}) "
                    f"state={STATE_NAMES.get(entry['state'], entry['state'])}"
                )
        return "\n".join(lines)
