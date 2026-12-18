"""Display helpers: status text, order / rider reports and ASCII maps.

Map layout: the 800x800 area is drawn on a 17x17 character canvas where one
character represents 50 units. Odd indices are cell centers (shown as '.'
unless occupied), even indices are street lines ('#'). Routes are drawn
with '*' and entities override them in the order route < S/C < R.
"""

from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from grid_map import MAP_SIZE
from rider import STATE_LABELS, Rider

Point = Tuple[int, int]
CANVAS_STEP = 50


def _interpolate(a: Point, b: Point) -> List[Point]:
    """Return points every 50 units along an axis-aligned segment.

    Args:
        a: Segment start.
        b: Segment end.

    Returns:
        Sampled points including both endpoints.
    """
    (ax, ay), (bx, by) = a, b
    distance = max(abs(bx - ax), abs(by - ay))
    steps = max(1, distance // CANVAS_STEP)
    points = []
    for i in range(steps + 1):
        t = i / steps
        points.append((round(ax + (bx - ax) * t), round(ay + (by - ay) * t)))
    return points


class DisplayManager:
    """Formats system state for the command line."""

    def __init__(self) -> None:
        """Create the display manager with the symbol mapping."""
        self.map_symbols: Dict[str, str] = {
            "rider": "R",
            "restaurant": "S",
            "customer": "C",
            "empty": ".",
            "street": "#",
            "route": "*",
        }

    def _put(self, canvas: List[List[str]], x: int, y: int, symbol: str) -> None:
        """Place a symbol on the canvas at the cell containing ``(x, y)``.

        Args:
            canvas: Character grid (rows are y, columns are x).
            x: x coordinate in units.
            y: y coordinate in units.
            symbol: Character to place.
        """
        limit = MAP_SIZE // CANVAS_STEP
        col = min(max(int(x), 0) // CANVAS_STEP, limit)
        row = min(max(int(y), 0) // CANVAS_STEP, limit)
        canvas[row][col] = symbol

    def render_map(self, riders: Iterable[Rider], orders: Iterable,
                   route_points: Optional[Sequence[Point]] = None) -> str:
        """Render the ASCII map.

        Args:
            riders: Riders to show with 'R'.
            orders: Orders whose restaurant ('S') and customer ('C') are shown.
            route_points: Optional ordered route points drawn as connected
                line segments with '*'.

        Returns:
            Multi-line string containing the map and a legend.
        """
        size = MAP_SIZE // CANVAS_STEP + 1
        canvas = [
            [self.map_symbols["street"] if (r % 2 == 0 or c % 2 == 0)
             else self.map_symbols["empty"] for c in range(size)]
            for r in range(size)
        ]
        if route_points:
            for a, b in zip(route_points, route_points[1:]):
                for px, py in _interpolate(a, b):
                    self._put(canvas, px, py, self.map_symbols["route"])
        for order in orders:
            if order.status == "completed":
                continue
            self._put(canvas, order.restaurant_x, order.restaurant_y,
                      self.map_symbols["restaurant"])
            self._put(canvas, order.customer_x, order.customer_y,
                      self.map_symbols["customer"])
        for rider in riders:
            self._put(canvas, rider.x, rider.y, self.map_symbols["rider"])

        lines = ["x/y scale: 1 char = 50 units (0..800)"]
        for index, row in enumerate(canvas):
            lines.append(f"{index * CANVAS_STEP:>3} " + " ".join(row))
        lines.append("Legend: R=Rider S=Restaurant C=Customer "
                     ".=empty #=street *=route")
        return "\n".join(lines)

    def render_status(self, funds: int, tick: int, riders: Sequence[Rider],
                      pending_count: int) -> str:
        """Render the system status snapshot.

        Args:
            funds: Current system funds.
            tick: Current simulated time.
            riders: All riders.
            pending_count: Number of orders waiting for a rider.

        Returns:
            Multi-line status text.
        """
        lines = [
            f"Tick: {tick}",
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
            f"Pending orders: {pending_count}",
        ]
        for rider in riders:
            order_ids = [str(o.id) for o in rider.orders] or ["-"]
            lines.append(
                f"  Rider #{rider.rider_id}: pos=({rider.x},{rider.y}) "
                f"state={STATE_LABELS.get(rider.state, 'unknown')} "
                f"orders={len(rider.orders)} [{', '.join(order_ids)}]"
            )
        return "\n".join(lines)

    def render_orders(self, orders: Sequence) -> str:
        """Render all orders with timing and assignment data.

        Args:
            orders: Order objects.

        Returns:
            Multi-line text, or a notice when there are no orders.
        """
        if not orders:
            return "No orders yet."
        lines = []
        for o in orders:
            rider_text = f"#{o.rider_id}" if o.rider_id is not None else "-"
            taken = o.time_taken if o.time_taken is not None else "-"
            lines.append(
                f"Order #{o.id}: start=t{o.start_time} "
                f"restaurant=({o.restaurant_x},{o.restaurant_y}) "
                f"customer=({o.customer_x},{o.customer_y}) "
                f"distance={o.distance:.2f} time_taken={taken} "
                f"rider={rider_text} status={o.status}"
            )
        return "\n".join(lines)

    def render_rider_log(self, riders: Sequence[Rider]) -> str:
        """Render the status-change history of every rider.

        Args:
            riders: All riders.

        Returns:
            Multi-line text of log entries.
        """
        if not riders:
            return "No riders recruited yet."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} ({len(rider.log)} events)")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_text = (str(entry["order_id"])
                              if entry["order_id"] is not None else "-")
                lines.append(
                    f"  t={entry['time']:<5} {entry['event']:<22} "
                    f"order={order_text:<5} pos=({entry['x']},{entry['y']}) "
                    f"state={STATE_LABELS.get(entry['state'], 'unknown')}"
                )
        return "\n".join(lines)
