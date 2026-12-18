"""Status displays and ASCII map rendering."""

from typing import Iterable, List, Sequence, Tuple

from order_model import COMPLETED
from rider import STATE_NAMES

CANVAS_SIZE = 17
UNITS_PER_CELL = 50
Point = Tuple[int, int]


class DisplayManager:
    """Formats status reports and renders the ASCII map.

    Map layout: the 800x800 area is drawn on a 17x17 character canvas, one
    character per 50 units. Cell centres (e.g. 50, 150) fall on odd positions,
    streets (multiples of 100) on even positions. Symbols: R rider,
    S restaurant, C customer, '.' empty cell, '#' street, '*' route.
    """

    # ----- map -------------------------------------------------------------
    @staticmethod
    def _index(value: int) -> int:
        """Convert a coordinate to a canvas index."""
        return min(CANVAS_SIZE - 1, max(0, int(round(value / UNITS_PER_CELL))))

    @classmethod
    def to_cell(cls, x: int, y: int) -> Tuple[int, int]:
        """Convert ``(x, y)`` to ``(row, col)``; row 0 is the top (y = 800)."""
        return (CANVAS_SIZE - 1 - cls._index(y), cls._index(x))

    def render_map(
        self,
        riders: Iterable = (),
        markers: Sequence[Tuple[int, int, str]] = (),
        routes: Sequence[Sequence[Point]] = (),
    ) -> str:
        """Render the ASCII map.

        Args:
            riders: Riders whose positions are shown as 'R'.
            markers: ``(x, y, symbol)`` entries, e.g. 'S' and 'C'.
            routes: Sequences of points connected as line segments ('*').

        Returns:
            Multi-line string containing the map and a legend.
        """
        size = CANVAS_SIZE
        grid = [
            ["#" if (r % 2 == 0 or c % 2 == 0) else "." for c in range(size)]
            for r in range(size)
        ]
        for route in routes:
            for a, b in zip(route, route[1:]):
                self._draw_segment(grid, a, b)
        for x, y, symbol in markers:
            row, col = self.to_cell(x, y)
            grid[row][col] = symbol
        for rider in riders:
            row, col = self.to_cell(rider.x, rider.y)
            grid[row][col] = "R"
        lines = [" ".join(row) for row in grid]
        lines.append("Legend: R=Rider S=Restaurant C=Customer .=empty #=street *=route")
        return "\n".join(lines)

    def _draw_segment(self, grid: List[List[str]], a: Point, b: Point) -> None:
        """Draw an L-shaped route segment from ``a`` to ``b`` on the canvas."""
        r1, c1 = self.to_cell(a[0], a[1])
        r2, c2 = self.to_cell(b[0], b[1])
        for c in range(min(c1, c2), max(c1, c2) + 1):
            grid[r1][c] = "*"
        for r in range(min(r1, r2), max(r1, r2) + 1):
            grid[r][c2] = "*"

    # ----- text reports ----------------------------------------------------
    def format_status(self, funds: int, riders: Sequence, pending: int, issues: Sequence[str]) -> str:
        """Format the snapshot shown by the ``status`` command."""
        lines = [
            "=== System Status ===",
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
            f"Pending orders: {pending}",
        ]
        for rider in riders:
            order_ids = ", ".join(f"#{o.id}" for o in rider.orders) or "none"
            lines.append(
                f"  Rider #{rider.rider_id}: position ({rider.x}, {rider.y}), "
                f"status {rider.state_name}, speed {rider.speed}, "
                f"orders {len(rider.orders)} [{order_ids}]"
            )
        if issues:
            lines.append("Consistency issues:")
            lines.extend(f"  - {issue}" for issue in issues)
        else:
            lines.append("Consistency check: OK")
        return "\n".join(lines)

    def format_rider_log(self, riders: Sequence) -> str:
        """Format every status change recorded for every rider."""
        lines = ["=== Rider Event Log ==="]
        if not riders:
            lines.append("No riders.")
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} (speed {rider.speed}):")
            for entry in rider.log:
                order = f"order #{entry['order_id']}" if entry["order_id"] is not None else "-"
                state = STATE_NAMES.get(entry["state"], "unknown")
                lines.append(
                    f"  t={entry['time']:>5} | {entry['event']:<22} | {order:<11} | "
                    f"pos ({entry['x']}, {entry['y']}) | {state}"
                )
        return "\n".join(lines)

    def format_orders(self, orders: Sequence) -> str:
        """Format a table of all orders."""
        header = (
            f"{'ID':>4} {'Status':<11} {'Start':>6} {'Restaurant':<12} "
            f"{'Customer':<12} {'Rider':>5} {'Distance':>8} {'Time':>5} {'Effic.':>7}"
        )
        lines = ["=== Orders ===", header, "-" * len(header)]
        if not orders:
            lines.append("No orders.")
        for o in orders:
            rider = f"#{o.rider_id}" if o.rider_id is not None else "-"
            time_taken = o.time_taken if o.status == COMPLETED else "-"
            efficiency = o.efficiency if o.status == COMPLETED else "-"
            lines.append(
                f"{o.id:>4} {o.status:<11} {o.start_tick:>6} "
                f"{str(o.res_pos):<12} {str(o.cus_pos):<12} {rider:>5} "
                f"{o.distance:>8} {str(time_taken):>5} {str(efficiency):>7}"
            )
        return "\n".join(lines)

    def format_assignment(self, order, rider, eta: int, recruited: bool, funds: int) -> str:
        """Format the summary printed after an order is assigned."""
        lines = [
            f"Order #{order.id} assigned to rider #{rider.rider_id}.",
            f"  Restaurant grid point: {order.res_pos} (input {order.raw_res_pos})",
            f"  Customer grid point:   {order.cus_pos} (input {order.raw_cus_pos})",
            f"  New rider added: {'yes' if recruited else 'no'} (system funds {funds})",
            f"  Rider speed: {rider.speed} units/tick",
            f"  Estimated delivery time: {eta} ticks",
            f"  Rider queue length: {len(rider.orders)}",
        ]
        return "\n".join(lines)
