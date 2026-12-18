"""Presentation helpers: status tables, order tables, rider logs and map.

ASCII map: the 800x800 plane is drawn with one character per 50 units, so
the canvas is 17x17 characters. Grid lines (streets) are '#', blocks are '.',
restaurants 'S', customers 'C', riders 'R' and route segments '*'.
"""

from typing import Any, List, Optional, Sequence, Tuple

from path_planner import route_length
from rider import STATE_NAMES

Point = Tuple[int, int]
Cell = Tuple[int, int]

RESOLUTION = 50


class DisplayManager:
    """Builds text output for the command-line interface."""

    def __init__(self, map_size: int = 800) -> None:
        """Create a display manager.

        Args:
            map_size: Edge length of the map in units.
        """
        self.map_size = map_size
        self.dim = map_size // RESOLUTION + 1

    # ------------------------------------------------------------------
    # Map
    # ------------------------------------------------------------------
    def _to_cell(self, point: Point) -> Cell:
        """Convert a map coordinate to a canvas index (clamped)."""
        x, y = point
        ix = min(max(int(round(x / RESOLUTION)), 0), self.dim - 1)
        iy = min(max(int(round(y / RESOLUTION)), 0), self.dim - 1)
        return ix, iy

    @staticmethod
    def _index_span(a: Cell, b: Cell) -> List[Cell]:
        """Return all canvas cells on the axis-aligned segment a -> b."""
        (ax, ay), (bx, by) = a, b
        if ax == bx:
            step = 1 if by >= ay else -1
            return [(ax, iy) for iy in range(ay, by + step, step)]
        if ay == by:
            step = 1 if bx >= ax else -1
            return [(ix, ay) for ix in range(ax, bx + step, step)]
        return [b]

    def _route_cells(self, start: Point, points: Sequence[Point]) -> List[Cell]:
        """Return canvas cells covered by a route starting at ``start``."""
        cells: List[Cell] = []
        current = self._to_cell(start)
        for point in points:
            nxt = self._to_cell(point)
            cells.extend(self._index_span(current, nxt))
            current = nxt
        return cells

    def render_map(self, riders: Sequence[Any] = (),
                   orders: Sequence[Any] = (),
                   route_start: Optional[Point] = None,
                   route_points: Optional[Sequence[Point]] = None) -> str:
        """Render the ASCII map.

        Args:
            riders: Riders to mark with 'R'.
            orders: Orders; active (non-completed) ones mark 'S' and 'C'.
            route_start: Starting point of the route to draw.
            route_points: Corner points of the route to draw with '*'.

        Returns:
            Multi-line string containing the map and a legend.
        """
        canvas = [
            ['#' if (ix % 2 == 0 or iy % 2 == 0) else '.'
             for ix in range(self.dim)]
            for iy in range(self.dim)
        ]
        if route_start is not None and route_points:
            for ix, iy in self._route_cells(route_start, route_points):
                if canvas[iy][ix] in "#.":
                    canvas[iy][ix] = '*'
        for order in orders:
            if order.status == "completed":
                continue
            rx, ry = self._to_cell(order.res_pos)
            cx, cy = self._to_cell(order.cus_pos)
            canvas[ry][rx] = 'S'
            canvas[cy][cx] = 'C'
        for rider in riders:
            ix, iy = self._to_cell(rider.position)
            canvas[iy][ix] = 'R'

        lines = ["Map (800x800 units, 1 char = 50 units; top-left is (0,0))"]
        for iy, row in enumerate(canvas):
            label = f"{iy * RESOLUTION:>4} "
            lines.append(label + ' '.join(row))
        lines.append("Legend: R rider  S restaurant  C customer  "
                     "# street  . empty  * route")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Text tables
    # ------------------------------------------------------------------
    def render_status(self, funds: int, tick: int, riders: Sequence[Any]) -> str:
        """Render the system snapshot: funds, riders and their orders."""
        idle = sum(1 for r in riders if r.state == 0)
        lines = [
            f"System funds : {funds}",
            f"Current tick : {tick}",
            f"Rider count  : {len(riders)} (idle: {idle})",
        ]
        if not riders:
            lines.append("No riders on duty.")
        for rider in riders:
            active = rider.active_orders()
            active_ids = [o.id for o in active]
            completed = len(rider.orders) - len(active)
            lines.append(
                f"  R{rider.rider_id}: position=({rider.x},{rider.y}) "
                f"status={rider.state_name} active_orders={len(active)} "
                f"order_ids={active_ids} completed={completed}")
        return "\n".join(lines)

    def render_orders(self, orders: Sequence[Any]) -> str:
        """Render a table of every order with its metrics."""
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'start':>6} {'restaurant':>12} {'customer':>12} "
                  f"{'distance':>8} {'time':>6} {'rider':>6} {'status':<12}")
        lines = [header, "-" * len(header)]
        for o in orders:
            rider = f"R{o.rider_id}" if o.rider_id is not None else "-"
            taken = o.time_taken if o.time_taken is not None else "-"
            lines.append(
                f"{o.id:>4} {o.start_tick:>6} {str(o.res_pos):>12} "
                f"{str(o.cus_pos):>12} {o.distance:>8} {str(taken):>6} "
                f"{rider:>6} {o.status:<12}")
        return "\n".join(lines)

    def render_rider_log(self, riders: Sequence[Any]) -> str:
        """Render the status-change history of every rider."""
        if not riders:
            return "No riders on duty."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"R{rider.rider_id} log:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = entry["order_id"] if entry["order_id"] is not None else "-"
                state = STATE_NAMES.get(entry["state"], "unknown")
                lines.append(
                    f"  t={entry['tick']:>5} {entry['event']:<22} "
                    f"order={str(order):>4} at ({entry['x']},{entry['y']}) "
                    f"state={state}")
        return "\n".join(lines)

    def render_route_summary(self, rider: Any, points: Sequence[Point]) -> str:
        """Describe a route: length, speed and estimated number of ticks."""
        if not points:
            return "Route: rider is already at the destination."
        length = route_length(rider.position, points)
        speed = max(int(rider.speed), 1)
        ticks = -(-length // speed)
        return (f"Route length: {length} units | speed: {rider.speed} units/tick "
                f"| estimated time: {ticks} tick(s)")
