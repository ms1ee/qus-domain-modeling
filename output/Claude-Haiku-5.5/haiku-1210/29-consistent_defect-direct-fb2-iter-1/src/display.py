"""Status reports and ASCII map rendering."""

from typing import Iterable, List, Optional, Sequence

from order_model import CELL_SIZE, MAP_SIZE, STATUS_COMPLETED, Order, Point
from rider import Rider

STEP = CELL_SIZE // 2


def _segment_points(a: Point, b: Point, step: int = STEP) -> List[Point]:
    """Sample points along an axis-aligned segment from ``a`` to ``b``."""
    dx = b[0] - a[0]
    dy = b[1] - a[1]
    sx = (dx > 0) - (dx < 0)
    sy = (dy > 0) - (dy < 0)
    length = abs(dx) + abs(dy)
    points: List[Point] = []
    for t in range(0, length + 1, step):
        x = a[0] + sx * min(t, abs(dx))
        y = a[1] + sy * max(0, t - abs(dx))
        points.append((x, y))
    if points[-1] != b:
        points.append(b)
    return points


class DisplayManager:
    """Formats the system state and renders the ASCII map.

    The map is drawn on a canvas with one character per 50 units, so every
    100-unit intersection is a canvas point and streets are drawn between
    them (17x17 characters for the 800x800 area).
    """

    STATE_NAMES = {0: "idle", 1: "picking up", 2: "delivering"}

    def __init__(self, map_size: int = MAP_SIZE, step: int = STEP) -> None:
        """Create the display manager.

        Args:
            map_size: Side length of the map in units.
            step: Units represented by one map character.
        """
        self.map_size = map_size
        self.step = step

    def render_map(self, riders: Iterable[Rider] = (),
                   orders: Iterable[Order] = (),
                   route: Optional[Sequence[Point]] = None) -> str:
        """Render the map with riders, restaurants, customers and a route.

        Symbols: ``R`` rider, ``S`` restaurant, ``C`` customer, ``#`` street,
        ``.`` empty, ``*`` planned route.

        Args:
            riders: Riders to mark.
            orders: Orders whose active restaurant/customer points are marked.
            route: Optional node sequence drawn as a connected line.

        Returns:
            Multi-line string of the rendered map.
        """
        n = self.map_size // self.step + 1
        canvas = [["." for _ in range(n)] for _ in range(n)]
        for row in range(n):
            for col in range(n):
                if row % 2 == 0 or col % 2 == 0:
                    canvas[row][col] = "#"
        if route:
            for a, b in zip(route, route[1:]):
                for point in _segment_points(a, b, self.step):
                    self._put(canvas, point, "*")
        for order in orders:
            if order.status == STATUS_COMPLETED:
                continue
            self._put(canvas, order.cus_pos, "C")
            self._put(canvas, order.res_pos, "S")
        for rider in riders:
            self._put(canvas, rider.position, "R")
        lines = ["  y\\x " + " ".join(
            f"{(c * self.step) // 100 % 10}" if c % 2 == 0 else " "
            for c in range(n))]
        for row in range(n):
            label = f"{row * self.step:>4}"
            lines.append(f"{label} " + " ".join(canvas[row]))
        lines.append("Legend: R rider  S restaurant  C customer  "
                     "# street  * route  . empty")
        return "\n".join(lines)

    def _put(self, canvas: List[List[str]], point: Point, symbol: str) -> None:
        """Place ``symbol`` on the canvas at the cell containing ``point``."""
        col = max(0, min(len(canvas[0]) - 1, int(point[0]) // self.step))
        row = max(0, min(len(canvas) - 1, int(point[1]) // self.step))
        canvas[row][col] = symbol

    def status_report(self, funds: int, time: int, riders: Sequence[Rider]) -> str:
        """Return the system snapshot shown by the ``status`` command."""
        lines = [f"System funds: {funds}", f"Simulated time: {time}",
                 f"Riders: {len(riders)}"]
        for rider in riders:
            order_ids = [o.id for o in rider.active_orders()]
            lines.append(
                f"  R{rider.rider_id}: pos=({rider.x},{rider.y}) "
                f"state={rider.state_name} active_orders={len(order_ids)} "
                f"orders={order_ids}")
        return "\n".join(lines)

    def orders_report(self, orders: Sequence[Order]) -> str:
        """Return a table of all orders with timing and efficiency data."""
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Dist':>6} {'Taken':>6} {'Eff':>6} {'Rider':>6} "
                  f"{'Status':<12}")
        lines = [header, "-" * len(header)]
        for o in orders:
            taken = "-" if o.time_taken is None else str(o.time_taken)
            eff = "-" if o.efficiency is None else f"{o.efficiency:.2f}"
            rider = "-" if o.rider_id is None else f"R{o.rider_id}"
            lines.append(
                f"{o.id:>4} {o.start_time:>6} {str(o.res_pos):>12} "
                f"{str(o.cus_pos):>12} {o.distance:>6} {taken:>6} {eff:>6} "
                f"{rider:>6} {o.status:<12}")
        return "\n".join(lines)

    def riders_report(self, riders: Sequence[Rider]) -> str:
        """Return the status-change history of every rider."""
        if not riders:
            return "No riders recruited yet."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"R{rider.rider_id} (speed {rider.speed}):")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"  t={entry['time']:>5} {entry['event']:<22} "
                    f"order={order:<6} at ({entry['x']},{entry['y']})")
        return "\n".join(lines)
