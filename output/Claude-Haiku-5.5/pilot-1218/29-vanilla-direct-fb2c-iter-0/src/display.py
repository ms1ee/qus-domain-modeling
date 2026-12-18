"""Status text and ASCII map rendering for the dispatch simulator."""

from typing import Iterable, List, Optional, Sequence, Tuple

from order_model import Order
from rider import STATE_NAMES

CELL_UNIT = 50
CANVAS_SIZE = 17  # coordinates 0..800 sampled every 50 units

SYMBOL_RIDER = "R"
SYMBOL_RESTAURANT = "S"
SYMBOL_CUSTOMER = "C"
SYMBOL_EMPTY = "."
SYMBOL_STREET = "#"
SYMBOL_ROUTE = "*"

LEGEND = (
    "Legend: R=rider  S=restaurant  C=customer  "
    "*=planned route  #=street  .=empty cell"
)


class DisplayManager:
    """Render the map, status snapshots and order/rider tables."""

    @staticmethod
    def _index(value: int) -> int:
        """Map a coordinate (0-800) to a canvas index (0-16)."""
        idx = int(round(value / CELL_UNIT))
        return max(0, min(CANVAS_SIZE - 1, idx))

    def render_map(self, riders: Iterable, orders: Iterable[Order],
                   route: Optional[Sequence[Tuple[int, int]]] = None) -> str:
        """Render the 8x8 grid as ASCII art.

        Street grid lines (multiples of 100) are drawn with ``#``.
        Restaurant and customer points are drawn with ``S`` and ``C``,
        riders with ``R``, and an optional planned route with ``*``.
        Symbol priority: R > S > C > * > # > '.'.

        Args:
            riders: Riders to plot.
            orders: Orders whose restaurant and customer points are plotted
                (completed orders are skipped).
            route: Optional list of ``(x, y)`` points to highlight.

        Returns:
            Multi-line string containing the map and legend.
        """
        n = CANVAS_SIZE
        canvas = [
            [SYMBOL_EMPTY if (c % 2 == 1 and r % 2 == 1) else SYMBOL_STREET
             for c in range(n)]
            for r in range(n)
        ]

        def put(x: int, y: int, symbol: str) -> None:
            canvas[self._index(y)][self._index(x)] = symbol

        for x, y in route or []:
            put(x, y, SYMBOL_ROUTE)
        for order in orders:
            if order.is_completed:
                continue
            put(order.res_pos[0], order.res_pos[1], SYMBOL_RESTAURANT)
            put(order.cus_pos[0], order.cus_pos[1], SYMBOL_CUSTOMER)
        for rider in riders:
            put(rider.x, rider.y, SYMBOL_RIDER)

        lines = []
        for r in range(n - 1, -1, -1):
            row = " ".join(canvas[r])
            lines.append(f"{r * CELL_UNIT:>4} | {row}")

        lines.append("       " + "-" * (2 * n - 1))
        header = [" "] * (2 * n - 1)
        for c in range(n):
            value = c * CELL_UNIT
            if value % 200 == 0:
                label = str(value)
                for i, ch in enumerate(label):
                    if c * 2 + i < len(header):
                        header[c * 2 + i] = ch
        lines.append("       " + "".join(header))
        lines.append(LEGEND)
        return "\n".join(lines)

    def format_status(self, funds: int, riders: Sequence,
                      issues: Optional[List[str]] = None) -> str:
        """Build the snapshot shown by the ``status`` command.

        Args:
            funds: Current system funds.
            riders: All riders.
            issues: Consistency problems, if any.

        Returns:
            Formatted multi-line status text.
        """
        lines = [f"System funds: {funds}", f"Riders: {len(riders)}"]
        if not riders:
            lines.append("  (no riders recruited yet)")
        for rider in riders:
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider {rider.rider_id}: position ({rider.x}, {rider.y}) | "
                f"status {STATE_NAMES.get(rider.state, 'unknown')} | "
                f"orders {len(rider.orders)} {order_ids}")
        if issues:
            lines.append("Consistency issues:")
            lines.extend(f"  - {issue}" for issue in issues)
        else:
            lines.append("Consistency: OK")
        return "\n".join(lines)

    def format_orders(self, orders: Sequence[Order]) -> str:
        """Build the table shown by the ``orders`` command.

        Args:
            orders: Orders to display.

        Returns:
            Formatted table text.
        """
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Distance':>9} {'Time':>12} {'Rider':>6} {'Status':>11}")
        lines = [header, "-" * len(header)]
        for o in orders:
            res = f"({o.res_pos[0]},{o.res_pos[1]})"
            cus = f"({o.cus_pos[0]},{o.cus_pos[1]})"
            if o.is_completed:
                taken = f"{o.time_taken} ticks"
            else:
                taken = "in progress"
            rider = "-" if o.rider_id is None else str(o.rider_id)
            lines.append(
                f"{o.id:>4} {o.start_time:>6} {res:>12} {cus:>12} "
                f"{o.distance:>9.2f} {taken:>12} {rider:>6} {o.status:>11}")
        return "\n".join(lines)

    def format_rider_logs(self, riders: Sequence) -> str:
        """Build the record shown by the ``riders`` command.

        Args:
            riders: Riders whose status change logs are displayed.

        Returns:
            Formatted multi-line log text.
        """
        if not riders:
            return "No riders recruited yet."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider {rider.rider_id}:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else str(entry["order_id"])
                state = STATE_NAMES.get(entry["state"], "unknown")
                lines.append(
                    f"  [t={entry['time']:>4}] {entry['event']:<22} "
                    f"order {order:>4} | pos ({entry['x']},{entry['y']}) | "
                    f"state {state}")
        return "\n".join(lines)
