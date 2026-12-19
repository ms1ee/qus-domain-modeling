"""Status display and ASCII map visualisation."""

from typing import Iterable, List, Optional, Sequence, Tuple

from rider import STATE_NAMES

STEP = 50
MAX_MAP_COORD = 800
POINTS = MAX_MAP_COORD // STEP + 1  # 17 points per axis (16x16 cells)

SYM_EMPTY = "."
SYM_STREET = "#"
SYM_ROUTE = "*"
SYM_RESTAURANT = "S"
SYM_CUSTOMER = "C"
SYM_RIDER = "R"


def _to_cell(point: Sequence[int]) -> Tuple[int, int]:
    """Map a map coordinate to ``(row, col)`` on the ASCII grid."""
    col = min(max(int(point[0]) // STEP, 0), POINTS - 1)
    row = min(max(int(point[1]) // STEP, 0), POINTS - 1)
    return row, col


class DisplayManager:
    """Renders status reports and the ASCII map.

    Attributes:
        system: The SystemManager being displayed.
        map_size: Map size in units.
    """

    def __init__(self, system) -> None:
        """Create a display bound to ``system``.

        Args:
            system: SystemManager instance.
        """
        self.system = system
        self.map_size = MAX_MAP_COORD

    # ------------------------------------------------------------------
    # Map
    # ------------------------------------------------------------------
    def render_map(self, route: Optional[Sequence[Sequence[int]]] = None) -> str:
        """Render the ASCII map.

        Symbols: ``R`` rider, ``S`` restaurant, ``C`` customer, ``.`` empty,
        ``#`` street, ``*`` planned route segments.

        Args:
            route: Optional list of route points ``[start, wp1, ...]`` drawn as
                connected line segments.

        Returns:
            Multi-line string containing the map and a legend.
        """
        grid = [[SYM_EMPTY] * POINTS for _ in range(POINTS)]
        for row in range(POINTS):
            for col in range(POINTS):
                x, y = col * STEP, row * STEP
                if x % 100 == 0 or y % 100 == 0:
                    grid[row][col] = SYM_STREET

        if route:
            for a, b in zip(route, route[1:]):
                for point in _sample_segment(a, b):
                    row, col = _to_cell(point)
                    if grid[row][col] in (SYM_EMPTY, SYM_STREET):
                        grid[row][col] = SYM_ROUTE

        for order in self.system.order_manager.active_orders():
            row, col = _to_cell(order.res_pos)
            grid[row][col] = SYM_RESTAURANT
            row, col = _to_cell(order.cus_pos)
            grid[row][col] = SYM_CUSTOMER

        for rider in self.system.riders:
            row, col = _to_cell((rider.x, rider.y))
            grid[row][col] = SYM_RIDER

        lines = []
        for row in range(POINTS):
            y = row * STEP
            label = f"{y:>4} " if y % 100 == 0 else "     "
            lines.append(label + " ".join(grid[row]))
        lines.append("")
        lines.append("Legend: R=Rider S=Restaurant C=Customer .=empty #=street *=route")
        lines.append(f"Map: 0-{MAX_MAP_COORD} units, 50-unit resolution (y increases downward)")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Reports
    # ------------------------------------------------------------------
    def format_status(self) -> str:
        """Return the system snapshot: funds, tick and every rider's state."""
        system = self.system
        lines = [
            f"System funds : {system.funds}",
            f"Current tick : {system.current_tick}",
            f"Riders       : {len(system.riders)}",
        ]
        for rider in system.riders:
            order_ids = ", ".join(f"#{o.id}({o.status})" for o in rider.orders) or "none"
            lines.append(
                f"  R{rider.rider_id:<3} at ({rider.x:>3}, {rider.y:>3}) | "
                f"state: {rider.state_name():<11} | "
                f"active orders: {len(rider.active_orders())} | orders: {order_ids}"
            )
        return "\n".join(lines)

    def format_orders(self) -> str:
        """Return a table with details of every order."""
        orders = self.system.order_manager.orders
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Distance':>9} {'Taken':>6} {'Rider':>6} {'Status':>11}")
        lines = [header, "-" * len(header)]
        for o in orders:
            rider = f"R{o.assigned_rider_id}" if o.assigned_rider_id is not None else "-"
            lines.append(
                f"{o.id:>4} {o.start_time:>6} {str(o.res_pos):>12} {str(o.cus_pos):>12} "
                f"{o.distance:>9.1f} {o.time_taken:>6} {rider:>6} {o.status:>11}"
            )
        return "\n".join(lines)

    def format_rider_logs(self) -> str:
        """Return every recorded status change for all riders."""
        riders = self.system.riders
        if not riders:
            return "No riders yet."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"R{rider.rider_id} (speed {rider.speed}):")
            for entry in rider.log:
                order = f"order #{entry['order_id']}" if entry["order_id"] is not None else "-"
                state = STATE_NAMES.get(entry["state"], "unknown")
                lines.append(
                    f"  tick {entry['tick']:>5} | {entry['event']:<20} | {order:<12} | "
                    f"at ({entry['x']:>3}, {entry['y']:>3}) | state: {state}"
                )
        return "\n".join(lines)


def _sample_segment(a: Sequence[int], b: Sequence[int]) -> Iterable[Tuple[int, int]]:
    """Yield points sampled every 10 units along an axis-aligned segment."""
    x1, y1 = int(a[0]), int(a[1])
    x2, y2 = int(b[0]), int(b[1])
    length = abs(x2 - x1) + abs(y2 - y1)
    steps = max(1, length // 10)
    for k in range(steps + 1):
        yield (round(x1 + (x2 - x1) * k / steps), round(y1 + (y2 - y1) * k / steps))
