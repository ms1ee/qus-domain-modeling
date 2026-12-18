"""Text rendering: status panels, tables and the ASCII map."""

from typing import Any, Iterable, List, Sequence, Tuple

from order_model import MAP_SIZE, grid_cell
from rider import STATE_NAMES

Point = Tuple[int, int]

SCALE = 50  # one canvas index per 50 units; streets fall on even indices
CANVAS_SIZE = MAP_SIZE // SCALE + 1  # 17 characters per side
LEGEND = "Legend: R rider  S restaurant  C customer  # street  . empty  * route"


class DisplayManager:
    """Renders system information as plain text."""

    @staticmethod
    def _index(point: Point) -> Tuple[int, int]:
        """Convert a map point to (row, col) canvas indices (row 0 is the top)."""
        x, y = point
        col = min(max(x // SCALE, 0), CANVAS_SIZE - 1)
        row = (CANVAS_SIZE - 1) - min(max(y // SCALE, 0), CANVAS_SIZE - 1)
        return row, col

    @staticmethod
    def _segment(a: Point, b: Point) -> List[Point]:
        """Sample points along an axis-aligned segment for drawing."""
        (ax, ay), (bx, by) = a, b
        dist = abs(bx - ax) + abs(by - ay)
        steps = max(1, dist // 10)
        return [
            (ax + round((bx - ax) * k / steps), ay + round((by - ay) * k / steps))
            for k in range(steps + 1)
        ]

    def render_map(
        self,
        riders: Iterable[Any] = (),
        markers: Iterable[Tuple[Point, str]] = (),
        paths: Iterable[Sequence[Point]] = (),
    ) -> str:
        """Render the 8x8 grid as an ASCII map.

        Streets are drawn as '#', empty space as '.', route polylines as '*',
        restaurants as 'S', customers as 'C' and riders as 'R'.

        Args:
            riders: Rider objects to mark.
            markers: (point, symbol) pairs, e.g. ((x, y), 'S').
            paths: Sequences of points forming connected route polylines.

        Returns:
            Multi-line string containing the map and a legend.
        """
        canvas = [
            ["#" if (r % 2 == 0 or c % 2 == 0) else "." for c in range(CANVAS_SIZE)]
            for r in range(CANVAS_SIZE)
        ]
        for path in paths:
            pts = list(path)
            for a, b in zip(pts, pts[1:]):
                for p in self._segment(a, b):
                    row, col = self._index(p)
                    canvas[row][col] = "*"
            for p in pts:
                row, col = self._index(p)
                canvas[row][col] = "*"
        for point, symbol in markers:
            row, col = self._index(point)
            canvas[row][col] = symbol
        for rider in riders:
            row, col = self._index((rider.x, rider.y))
            canvas[row][col] = "R"

        lines = []
        for r, row in enumerate(canvas):
            label = f"{MAP_SIZE - r * SCALE:>4} " if r % 2 == 0 else "     "
            lines.append(label + " ".join(row))
        lines.append("     x: 0 (left) ... 800 (right), each grid cell is 100 units")
        lines.append(LEGEND)
        return "\n".join(lines)

    @staticmethod
    def format_status(funds: int, time: int, riders: Sequence[Any], issues: Sequence[str] = ()) -> str:
        """Format the system snapshot shown by the ``status`` command."""
        lines = [
            f"Simulated time : t={time}",
            f"System funds   : {funds}",
            f"Rider count    : {len(riders)}",
        ]
        if riders:
            lines.append("")
            lines.append(DisplayManager.format_riders(riders))
        if issues:
            lines.append("")
            lines.append("Consistency issues:")
            lines.extend(f"  - {issue}" for issue in issues)
        return "\n".join(lines)

    @staticmethod
    def format_riders(riders: Sequence[Any]) -> str:
        """Format a table with each rider's location, state and orders."""
        lines = [f"{'ID':<5}{'X':<6}{'Y':<6}{'State':<14}{'Orders':<8}Order IDs"]
        for rider in riders:
            order_ids = ", ".join(str(o.id) for o in rider.orders) or "-"
            lines.append(
                f"{rider.rider_id:<5}{rider.x:<6}{rider.y:<6}"
                f"{STATE_NAMES.get(rider.state, 'unknown'):<14}"
                f"{len(rider.orders):<8}{order_ids}"
            )
        return "\n".join(lines)

    @staticmethod
    def format_orders(orders: Sequence[Any]) -> str:
        """Format a table with all order details."""
        if not orders:
            return "No orders recorded."
        lines = [
            f"{'ID':<5}{'Start':<7}{'Restaurant':<16}{'Customer':<16}"
            f"{'Dist':<7}{'Time':<7}{'Rider':<7}Status"
        ]
        for o in orders:
            time_taken = "-" if o.time_taken is None else str(o.time_taken)
            rider = "-" if o.rider_id is None else str(o.rider_id)
            lines.append(
                f"{o.id:<5}{o.start_time:<7}{str(o.restaurant_pos):<16}"
                f"{str(o.customer_pos):<16}{o.distance:<7}{time_taken:<7}"
                f"{rider:<7}{o.status}"
            )
        return "\n".join(lines)

    @staticmethod
    def format_rider_log(riders: Sequence[Any]) -> str:
        """Format every recorded status change of all riders, ordered by time."""
        entries = []
        for rider in riders:
            entries.extend(rider.log)
        if not entries:
            return "No rider events recorded."
        entries.sort(key=lambda e: (e["time"], e["rider_id"]))
        lines = []
        for e in entries:
            order = "-" if e["order_id"] is None else str(e["order_id"])
            lines.append(
                f"t={e['time']:<6} Rider {e['rider_id']:<4} {e['event']:<22} "
                f"order={order:<5} pos=({e['x']},{e['y']}) "
                f"state={STATE_NAMES.get(e['state'], 'unknown')}"
            )
        return "\n".join(lines)

    @staticmethod
    def format_cell(point: Point) -> str:
        """Describe a grid point as its cell index and center."""
        col, row = grid_cell(point)
        return f"cell (col {col}, row {row}) centre {point}"
