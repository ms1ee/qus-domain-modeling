"""Status display, order/rider reports and ASCII map rendering."""

from typing import Iterable, List, Optional, Sequence, Tuple

import config
from order_model import STATUS_COMPLETED
from path_planner import PathPlanner
from rider import STATE_NAMES

Point = Tuple[int, int]


class DisplayManager:
    """Renders text reports and the ASCII map.

    The map is drawn on a lattice with one character per 50 units, so an
    800x800 map becomes a 17x17 character grid. Streets ('#') sit on the
    lattice lines through every multiple of 100.
    """

    LEGEND = "R=Rider  S=Restaurant  C=Customer  #=Street  .=Empty  *=Route"
    SAMPLE_STEP = 10

    def __init__(self) -> None:
        """Set up the lattice dimensions."""
        self.step = config.DISPLAY_STEP
        self.size = config.MAP_SIZE // self.step + 1

    def _cell(self, x: float, y: float) -> Point:
        """Map a coordinate to a lattice (column, row) index."""
        i = min(max(round(x / self.step), 0), self.size - 1)
        j = min(max(round(y / self.step), 0), self.size - 1)
        return i, j

    def _sample(self, a: Point, b: Point) -> List[Point]:
        """Sample points along a segment for route overlay."""
        dx = b[0] - a[0]
        dy = b[1] - a[1]
        steps = max(abs(dx), abs(dy)) // self.SAMPLE_STEP
        if steps == 0:
            return [a]
        return [(round(a[0] + dx * k / steps), round(a[1] + dy * k / steps))
                for k in range(steps + 1)]

    def render_map(self, riders: Iterable = (), orders: Iterable = (),
                   route: Optional[Sequence[Point]] = None) -> str:
        """Render the ASCII map.

        Args:
            riders: Riders to mark with 'R'.
            orders: Orders whose restaurant ('S') and customer ('C') points
                are shown, unless completed.
            route: Optional polyline drawn with '*'.

        Returns:
            Multi-line string representing the map.
        """
        size = self.size
        grid = [["."] * size for _ in range(size)]
        for j in range(size):
            for i in range(size):
                if PathPlanner.on_street(i * self.step, j * self.step):
                    grid[j][i] = "#"

        if route:
            for a, b in zip(route, route[1:]):
                for px, py in self._sample(a, b):
                    i, j = self._cell(px, py)
                    grid[j][i] = "*"

        for order in orders:
            if order.status == STATUS_COMPLETED:
                continue
            i, j = self._cell(*order.res_pos)
            grid[j][i] = "S"
            i, j = self._cell(*order.cus_pos)
            grid[j][i] = "C"

        for rider in riders:
            i, j = self._cell(rider.x, rider.y)
            grid[j][i] = "R"

        header_cells = []
        for i in range(size):
            value = i * self.step
            header_cells.append(str(value // 100) if value % 100 == 0 else " ")
        lines = ["      " + " ".join(header_cells)]
        for j in range(size):
            label = f"{j * self.step:>4} "
            lines.append(label + " " + " ".join(grid[j]))
        lines.append(self.LEGEND)
        return "\n".join(lines)

    @staticmethod
    def render_status(funds: int, tick: int, riders: Sequence) -> str:
        """Render the system status snapshot.

        Args:
            funds: Current system funds.
            tick: Current simulated tick.
            riders: All riders.

        Returns:
            Multi-line status text.
        """
        lines = [
            f"Tick: {tick}",
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
        ]
        if not riders:
            lines.append("  (no riders)")
        for rider in riders:
            active = [o.id for o in rider.active_orders()]
            lines.append(
                f"  Rider #{rider.rider_id}: position=({rider.x}, {rider.y}) "
                f"state={STATE_NAMES[rider.state]} "
                f"orders={len(rider.orders)} "
                f"active={active if active else '-'}"
            )
        return "\n".join(lines)

    @staticmethod
    def render_orders(orders: Sequence) -> str:
        """Render a table of all orders.

        Args:
            orders: Order objects.

        Returns:
            Multi-line table text.
        """
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} "
                  f"{'Customer':>12} {'Dist':>5} {'Taken':>6} "
                  f"{'Rider':>6} {'Status':<11}")
        lines = [header, "-" * len(header)]
        for o in orders:
            taken = o.time_taken if o.time_taken is not None else "-"
            rider = o.rider_id if o.rider_id is not None else "-"
            lines.append(
                f"{o.id:>4} {o.created_tick:>6} "
                f"{str(o.res_pos):>12} {str(o.cus_pos):>12} "
                f"{o.distance:>5} {str(taken):>6} "
                f"{str(rider):>6} {o.status:<11}"
            )
        return "\n".join(lines)

    @staticmethod
    def render_rider_log(riders: Sequence) -> str:
        """Render every recorded status change for all riders.

        Args:
            riders: All riders.

        Returns:
            Multi-line log text.
        """
        if not riders:
            return "No riders."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_text = entry["order_id"] \
                    if entry["order_id"] is not None else "-"
                lines.append(
                    f"  [t={entry['time']:>4}] {entry['event']:<22} "
                    f"order={order_text} at ({entry['x']}, {entry['y']}) "
                    f"state={STATE_NAMES[entry['state']]}"
                )
        return "\n".join(lines)
