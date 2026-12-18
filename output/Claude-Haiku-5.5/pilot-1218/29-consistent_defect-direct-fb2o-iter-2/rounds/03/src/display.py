"""Display helpers: ASCII map, status, order, and rider log views.

The ASCII map is 16x16 characters. Each character represents 50x50 units of
the 800x800 map, so restaurant and customer points (multiples of 100) fall on
even character positions. Legend:
    '#' street, '.' empty, 'S' restaurant, 'C' customer, 'R' rider,
    '*' planned route.
"""

from typing import Any, Iterable, List, Optional, Sequence, Tuple

from rider import STATE_IDLE

MAP_CELLS = 16
UNIT = 50
Point = Tuple[int, int]


def _segment_points(a: Point, b: Point) -> List[Point]:
    """Sample points along an axis-aligned segment every 50 units.

    Args:
        a: Segment start.
        b: Segment end.

    Returns:
        Sampled points including both endpoints. Non axis-aligned segments
        return only their endpoints.
    """
    (ax, ay), (bx, by) = a, b
    if ax == bx:
        step = UNIT if by >= ay else -UNIT
        return [(ax, y) for y in range(ay, by + step, step)]
    if ay == by:
        step = UNIT if bx >= ax else -UNIT
        return [(x, ay) for x in range(ax, bx + step, step)]
    return [a, b]


def _cell_index(value: int) -> int:
    """Convert a map coordinate to a character index, clamped to the map."""
    return min(max(value // UNIT, 0), MAP_CELLS - 1)


class DisplayManager:
    """Renders simulation state as text for the command line."""

    def render_map(self, riders: Iterable[Any] = (),
                   orders: Iterable[Any] = (),
                   route: Optional[Sequence[Point]] = None) -> str:
        """Render the 16x16 ASCII map.

        Args:
            riders: Riders to draw as 'R'.
            orders: Active orders whose restaurant ('S') and customer ('C')
                points are drawn. Completed orders are skipped.
            route: Optional polyline to draw with '*'.

        Returns:
            The map as a multi-line string, with row 0 at the top (y = 0).
        """
        grid = [["." for _ in range(MAP_CELLS)] for _ in range(MAP_CELLS)]
        for row in range(MAP_CELLS):
            for col in range(MAP_CELLS):
                x, y = col * UNIT, row * UNIT
                if x % 100 == 0 or y % 100 == 0:
                    grid[row][col] = "#"

        if route:
            for a, b in zip(route, route[1:]):
                for x, y in _segment_points(a, b):
                    grid[_cell_index(y)][_cell_index(x)] = "*"
            for x, y in route[:1]:
                grid[_cell_index(y)][_cell_index(x)] = "*"

        active = [o for o in orders if o.status != "completed"]
        for order in active:
            rx, ry = order.res_pos
            grid[_cell_index(ry)][_cell_index(rx)] = "S"
        for order in active:
            cx, cy = order.cus_pos
            grid[_cell_index(cy)][_cell_index(cx)] = "C"
        for rider in riders:
            grid[_cell_index(rider.y)][_cell_index(rider.x)] = "R"

        header = "    " + " ".join(f"{c:x}" for c in range(MAP_CELLS))
        lines = [header]
        for row in range(MAP_CELLS):
            lines.append(f"{row * UNIT:>3} " + " ".join(grid[row]))
        lines.append("Legend: R=rider S=restaurant C=customer "
                     "#=street .=empty *=route")
        return "\n".join(lines)

    def render_status(self, funds: int, current_time: int,
                      riders: Sequence[Any]) -> str:
        """Render the system snapshot.

        Args:
            funds: Current system funds.
            current_time: Current simulation tick.
            riders: All riders in the system.

        Returns:
            Multi-line status text.
        """
        idle = sum(1 for r in riders if r.state == STATE_IDLE
                   and r.active_order() is None)
        lines = [
            f"Simulation tick: {current_time}",
            f"System funds: {funds}",
            f"Riders: {len(riders)} (idle: {idle})",
        ]
        for rider in riders:
            active_ids = [o.id for o in rider.orders if o.status != "completed"]
            lines.append(
                f"  Rider #{rider.rider_id}: location ({rider.x}, {rider.y}), "
                f"status {rider.state_name()}, active orders "
                f"{len(active_ids)} {active_ids if active_ids else ''}".rstrip())
        return "\n".join(lines)

    def render_orders(self, orders: Sequence[Any]) -> str:
        """Render a table of all orders.

        Args:
            orders: Orders to display.

        Returns:
            Formatted table text.
        """
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4}  {'Start':>6}  {'Restaurant':<12}  "
                  f"{'Customer':<12}  {'Distance':>8}  {'Taken':>6}  "
                  f"{'Rider':>6}  {'Status':<12}")
        lines = [header, "-" * len(header)]
        for o in orders:
            taken = "-" if o.time_taken is None else str(o.time_taken)
            rider = "-" if o.rider_id is None else f"#{o.rider_id}"
            lines.append(
                f"{o.id:>4}  {o.created_time:>6}  {str(o.res_pos):<12}  "
                f"{str(o.cus_pos):<12}  {o.distance:>8}  {taken:>6}  "
                f"{rider:>6}  {o.status:<12}")
        return "\n".join(lines)

    def render_rider_logs(self, riders: Sequence[Any]) -> str:
        """Render the status-change history of every rider.

        Args:
            riders: Riders whose logs should be displayed.

        Returns:
            Multi-line log text grouped by rider.
        """
        if not riders:
            return "No riders in the system."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} "
                         f"(current status: {rider.state_name()})")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"  t={entry['time']:<5} {entry['event']:<22} "
                    f"order {order:<5} at ({entry['x']}, {entry['y']}) "
                    f"state={entry['state']}")
        return "\n".join(lines)
