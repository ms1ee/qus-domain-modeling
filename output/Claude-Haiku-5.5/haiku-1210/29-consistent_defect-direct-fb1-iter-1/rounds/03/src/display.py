"""Status display and ASCII map rendering for the dispatch simulator."""

from typing import Any, Iterable, Iterator, List, Optional, Sequence, Tuple

from order_model import CELL_SIZE, MAP_SIZE
from path_planner import Point
from rider import STATE_NAMES

SYMBOL_EMPTY = "."
SYMBOL_STREET = "#"
SYMBOL_RIDER = "R"
SYMBOL_RESTAURANT = "S"
SYMBOL_CUSTOMER = "C"
SYMBOL_ROUTE = "*"
LEGEND = ("Legend: R rider  S restaurant  C customer  "
          "# street  * route  . empty  (1 char = 50 units)")


class DisplayManager:
    """Renders status text and the ASCII map."""

    def __init__(self, step: int = 50) -> None:
        """Create a display manager.

        Args:
            step: Map units represented by one character (50 gives 17x17).
        """
        if step <= 0 or MAP_SIZE % step:
            raise ValueError("step must evenly divide the map size")
        self.step = step
        self.size = MAP_SIZE // step + 1

    def _cell(self, x: float, y: float) -> Tuple[int, int]:
        """Convert map coordinates to (row, column) on the canvas."""
        col = min(self.size - 1, max(0, round(x / self.step)))
        row = min(self.size - 1, max(0, self.size - 1 - round(y / self.step)))
        return row, col

    @staticmethod
    def _segment_points(a: Point, b: Point) -> Iterator[Point]:
        """Yield points sampled along an axis-aligned segment a -> b."""
        dist = abs(b[0] - a[0]) + abs(b[1] - a[1])
        n = max(1, dist // 10)
        for i in range(n + 1):
            t = i / n
            yield (round(a[0] + (b[0] - a[0]) * t),
                   round(a[1] + (b[1] - a[1]) * t))

    def render_map(self, riders: Iterable[Any] = (), orders: Iterable[Any] = (),
                   route: Optional[Sequence[Point]] = None) -> str:
        """Render the ASCII map with streets, route, orders and riders.

        Args:
            riders: Riders to show as 'R'.
            orders: Orders whose restaurants ('S') and customers ('C') are shown.
            route: Optional polyline drawn as connected '*' segments.

        Returns:
            Multi-line string containing the map and a legend.
        """
        n = self.size
        canvas: List[List[str]] = []
        for r in range(n):
            y = (n - 1 - r) * self.step
            row = []
            for c in range(n):
                x = c * self.step
                row.append(SYMBOL_STREET if (x % CELL_SIZE == 0 or y % CELL_SIZE == 0)
                           else SYMBOL_EMPTY)
            canvas.append(row)
        if route:
            for a, b in zip(route, route[1:]):
                for px, py in self._segment_points(a, b):
                    row_i, col_i = self._cell(px, py)
                    canvas[row_i][col_i] = SYMBOL_ROUTE
        for order in orders:
            row_i, col_i = self._cell(*order.res_pos)
            canvas[row_i][col_i] = SYMBOL_RESTAURANT
            row_i, col_i = self._cell(*order.cus_pos)
            canvas[row_i][col_i] = SYMBOL_CUSTOMER
        for rider in riders:
            row_i, col_i = self._cell(rider.x, rider.y)
            canvas[row_i][col_i] = SYMBOL_RIDER

        lines = [f"Map ({MAP_SIZE}x{MAP_SIZE} units, y increases upward)"]
        for r in range(n):
            y = (n - 1 - r) * self.step
            label = f"{y:>4} " if y % CELL_SIZE == 0 else "     "
            lines.append(label + "".join(canvas[r]))
        lines.append("     x: 0 .. 800 (left to right)")
        lines.append(LEGEND)
        return "\n".join(lines)

    @staticmethod
    def format_status(funds: int, time: int, riders: Sequence[Any],
                      issues: Sequence[str]) -> str:
        """Format the system status snapshot.

        Args:
            funds: Current system funds.
            time: Current simulated tick.
            riders: All riders.
            issues: Consistency problems (empty if none).

        Returns:
            Multi-line status text.
        """
        lines = [f"System funds: {funds}",
                 f"Simulated time: {time} ticks",
                 f"Riders: {len(riders)}"]
        for rider in riders:
            active = rider.active_orders
            active_ids = ", ".join(f"#{o.id}" for o in active) or "-"
            completed = len(rider.orders) - len(active)
            lines.append(
                f"  Rider #{rider.rider_id}: position ({rider.x}, {rider.y}), "
                f"state: {STATE_NAMES.get(rider.state, 'unknown')}, "
                f"assigned orders: {len(active)} [{active_ids}], "
                f"completed: {completed}")
        if issues:
            lines.append("Consistency check: " + "; ".join(issues))
        else:
            lines.append("Consistency check: OK")
        return "\n".join(lines)

    @staticmethod
    def format_orders(orders: Sequence[Any]) -> str:
        """Format a table of orders with timing and rider information.

        Args:
            orders: All orders.

        Returns:
            Multi-line table text.
        """
        if not orders:
            return "No orders yet."
        header = (f"{'ID':<5}{'Start':<7}{'Restaurant':<14}{'Customer':<14}"
                  f"{'Dist':<6}{'Time':<6}{'Rider':<7}{'Status':<12}")
        lines = [header]
        for o in orders:
            time_txt = "-" if o.time_taken is None else str(o.time_taken)
            rider_txt = "-" if o.rider_id is None else f"#{o.rider_id}"
            lines.append(
                f"{o.id:<5}{o.start_tick:<7}{str(o.res_pos):<14}"
                f"{str(o.cus_pos):<14}{o.distance:<6}{time_txt:<6}"
                f"{rider_txt:<7}{o.status:<12}")
        return "\n".join(lines)

    @staticmethod
    def format_rider_log(riders: Sequence[Any]) -> str:
        """Format every recorded status change of every rider.

        Args:
            riders: All riders.

        Returns:
            Multi-line log text.
        """
        if not riders:
            return "No riders."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} ({len(rider.log)} events)")
            for entry in rider.log:
                order_txt = "-" if entry["order_id"] is None else f"order #{entry['order_id']}"
                lines.append(
                    f"  t={entry['time']:<5} {entry['event']:<20} {order_txt:<12} "
                    f"at ({entry['x']}, {entry['y']}) "
                    f"state={STATE_NAMES.get(entry['state'], 'unknown')}")
        return "\n".join(lines)
