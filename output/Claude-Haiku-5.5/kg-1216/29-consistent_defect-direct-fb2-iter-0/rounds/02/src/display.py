"""Status displays, order/rider reports and the ASCII map renderer."""

from typing import List, Optional, Sequence, Tuple

from order_model import Order
from rider import Rider

Point = Tuple[int, int]

CELL = 50          # map units per character
MAP_CELLS = 17     # 0..800 in steps of 50 -> 17 characters per axis


class DisplayManager:
    """Produces text output for the command-line interface."""

    def render_status(self, funds: int, riders: Sequence[Rider],
                      problems: Optional[List[str]] = None) -> str:
        """Render the system snapshot.

        Args:
            funds: Current system fund balance.
            riders: All riders.
            problems: Consistency problems, if any.

        Returns:
            Multi-line status text.
        """
        lines = [f"System funds: {funds}", f"Riders: {len(riders)}"]
        for rider in riders:
            active = rider.active_orders()
            ids = [o.id for o in active]
            lines.append(
                f"  Rider #{rider.rider_id} | pos=({rider.x}, {rider.y}) | "
                f"state={rider.state_name()} | active orders={len(active)} | "
                f"order ids={ids}"
            )
        if problems:
            lines.append("Consistency problems:")
            lines.extend(f"  - {p}" for p in problems)
        else:
            lines.append("Consistency check: OK")
        return "\n".join(lines)

    def render_orders(self, orders: Sequence[Order]) -> str:
        """Render a table of all orders.

        Args:
            orders: Orders to display.

        Returns:
            Multi-line table text.
        """
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Dist':>6} {'Taken':>6} {'Rider':>6} {'Status':>12}")
        lines = [header, "-" * len(header)]
        for o in orders:
            taken = "-" if o.time_taken is None else str(o.time_taken)
            rider = "-" if o.rider_id is None else f"#{o.rider_id}"
            lines.append(
                f"{o.id:>4} {o.created_tick:>6} {str(o.res_pos):>12} "
                f"{str(o.cus_pos):>12} {o.distance:>6} {taken:>6} "
                f"{rider:>6} {o.status:>12}"
            )
        return "\n".join(lines)

    def render_rider_logs(self, riders: Sequence[Rider]) -> str:
        """Render the status-change history of every rider.

        Args:
            riders: Riders whose logs should be shown.

        Returns:
            Multi-line log text.
        """
        if not riders:
            return "No riders yet."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"  [tick {entry['tick']:>4}] {entry['event']:<20} "
                    f"order={order:<5} pos=({entry['x']}, {entry['y']}) "
                    f"state={entry['state']}"
                )
        return "\n".join(lines)

    @staticmethod
    def _cell(point: Point) -> Tuple[int, int]:
        """Convert a map coordinate to ``(row, col)`` on the character canvas."""
        col = int(round(point[0] / CELL))
        row = int(round(point[1] / CELL))
        col = max(0, min(MAP_CELLS - 1, col))
        row = max(0, min(MAP_CELLS - 1, row))
        return row, col

    def render_map(self, riders: Sequence[Rider], orders: Sequence[Order],
                   route: Optional[Sequence[Point]] = None) -> str:
        """Render the ASCII map.

        Symbols: 'R' rider, 'S' restaurant, 'C' customer, '#' street,
        '.' empty block, '*' planned route.

        Args:
            riders: Riders to plot.
            orders: Active orders whose restaurant/customer should be plotted.
            route: Optional polyline drawn with '*'.

        Returns:
            Multi-line map text including a legend.
        """
        canvas = [["." for _ in range(MAP_CELLS)] for _ in range(MAP_CELLS)]
        for row in range(MAP_CELLS):
            for col in range(MAP_CELLS):
                if row % 2 == 0 or col % 2 == 0:
                    canvas[row][col] = "#"

        if route:
            for a, b in zip(route, route[1:]):
                steps = max(abs(b[0] - a[0]), abs(b[1] - a[1])) // CELL
                if steps == 0:
                    r, c = self._cell(a)
                    canvas[r][c] = "*"
                    continue
                for i in range(steps + 1):
                    px = a[0] + (b[0] - a[0]) * i / steps
                    py = a[1] + (b[1] - a[1]) * i / steps
                    r, c = self._cell((px, py))
                    canvas[r][c] = "*"

        for order in orders:
            r, c = self._cell(order.res_pos)
            canvas[r][c] = "S"
            r, c = self._cell(order.cus_pos)
            canvas[r][c] = "C"

        for rider in riders:
            r, c = self._cell((rider.x, rider.y))
            canvas[r][c] = "R"

        lines = ["".join(row) for row in canvas]
        lines.append("Legend: R=Rider S=Restaurant C=Customer #=Street .=Empty *=Route")
        return "\n".join(lines)
