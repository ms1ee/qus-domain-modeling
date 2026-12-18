"""Status text formatting and ASCII map rendering."""

import math
from typing import Dict, Iterator, List, Optional, Sequence

from path_planner import CELL_SIZE, MAP_SIZE, Point, manhattan
from rider import STATE_NAMES

HALF = CELL_SIZE // 2
MAP_CELLS = MAP_SIZE // HALF + 1

SYM_EMPTY = " "
SYM_STREET = "."
SYM_INTERSECTION = "+"
SYM_RESTAURANT = "M"
SYM_CUSTOMER = "C"
SYM_ROUTE = "*"
_DRAWABLE = (SYM_EMPTY, SYM_STREET, SYM_INTERSECTION)


def rider_symbol(rider_id: int) -> str:
    """Return the map letter used for a rider (a for #1, b for #2, ...)."""
    return chr(ord("a") + (rider_id - 1) % 26)


def route_length(points: Sequence[Point]) -> int:
    """Return the total Manhattan length of a polyline of points."""
    return sum(manhattan(points[i], points[i + 1]) for i in range(len(points) - 1))


def _fmt_point(point: Optional[Point]) -> str:
    """Format a point as ``(x,y)``."""
    if point is None:
        return "-"
    return f"({point[0]},{point[1]})"


def _unit_steps(start: Point, end: Point) -> Iterator[Point]:
    """Yield every 50-unit map cell point on the leg from start to end."""
    x, y = start
    tx, ty = end
    while (x, y) != (tx, ty):
        if x != tx:
            x += HALF if tx > x else -HALF
        else:
            y += HALF if ty > y else -HALF
        yield (x, y)


class DisplayManager:
    """Renders the ASCII map and formats status tables."""

    # ------------------------------------------------------------------
    # Map rendering
    # ------------------------------------------------------------------
    @staticmethod
    def _base_grid() -> List[List[str]]:
        """Create the empty map with intersections and streets drawn."""
        grid = [[SYM_EMPTY] * MAP_CELLS for _ in range(MAP_CELLS)]
        for row in range(MAP_CELLS):
            y = row * HALF
            for col in range(MAP_CELLS):
                x = col * HALF
                on_x = x % CELL_SIZE == 0
                on_y = y % CELL_SIZE == 0
                if on_x and on_y:
                    grid[row][col] = SYM_INTERSECTION
                elif on_x or on_y:
                    grid[row][col] = SYM_STREET
        return grid

    @staticmethod
    def _mark(grid: List[List[str]], point: Point, symbol: str) -> None:
        """Place ``symbol`` at the map cell for ``point``."""
        col = point[0] // HALF
        row = point[1] // HALF
        if 0 <= row < MAP_CELLS and 0 <= col < MAP_CELLS:
            grid[row][col] = symbol

    def _draw_route(self, grid: List[List[str]], points: Sequence[Point]) -> None:
        """Draw a route polyline using ``*`` over empty or street cells."""
        if len(points) < 2:
            return
        current = points[0]
        for nxt in points[1:]:
            for cell in _unit_steps(current, nxt):
                col = cell[0] // HALF
                row = cell[1] // HALF
                if 0 <= row < MAP_CELLS and 0 <= col < MAP_CELLS:
                    if grid[row][col] in _DRAWABLE:
                        grid[row][col] = SYM_ROUTE
            current = nxt

    def render_map(self, riders=None, orders=None, routes: Optional[Dict[int, List[Point]]] = None) -> str:
        """Render the 8x8 grid as ASCII.

        Args:
            riders: Riders whose positions should be shown.
            orders: Orders whose restaurant (M) and customer (C) points are shown.
            routes: Mapping of rider ID to a polyline (first point is the start).

        Returns:
            The multi-line map string including axis labels and a legend.
        """
        grid = self._base_grid()
        for order in orders or []:
            if order.status in ("completed", "cancelled"):
                continue
            self._mark(grid, order.res_point, SYM_RESTAURANT)
            self._mark(grid, order.cus_point, SYM_CUSTOMER)
        for points in (routes or {}).values():
            self._draw_route(grid, points)
        for rider in riders or []:
            self._mark(grid, rider.position, rider_symbol(rider.rider_id))

        lines: List[str] = []
        header = "      " + "".join(
            str((col * HALF) // CELL_SIZE) if (col * HALF) % CELL_SIZE == 0 else " "
            for col in range(MAP_CELLS)
        )
        lines.append("x-axis (hundreds) -> " + header.strip())
        for row in range(MAP_CELLS - 1, -1, -1):
            y = row * HALF
            label = f"{y:>4} " if y % CELL_SIZE == 0 else "     "
            lines.append(label + "".join(grid[row]))
        lines.append("Legend: + intersection  . street  M restaurant  "
                     "C customer  * route  a-z riders (a = #1)")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Text reports
    # ------------------------------------------------------------------
    def format_status(self, funds: int, tick: int, riders: Sequence) -> str:
        """Return a snapshot of funds, tick and every rider."""
        lines = [
            f"System funds : {funds}",
            f"Simulated tick: {tick}",
            f"Riders       : {len(riders)}",
        ]
        if not riders:
            lines.append("No riders on duty.")
            return "\n".join(lines)
        lines.append("ID   Location      State         Orders  Speed  Special  Order IDs")
        for rider in riders:
            location = _fmt_point(rider.position)
            order_ids = ",".join(str(o.id) for o in rider.orders) or "-"
            special = "yes" if rider.special_case else "no"
            lines.append(
                f"{rider.rider_id:<4} {location:<13} {rider.state_name:<13} "
                f"{len(rider.orders):<7} {rider.speed:<6} {special:<8} {order_ids}"
            )
        return "\n".join(lines)

    def format_orders(self, orders: Sequence) -> str:
        """Return a table with details of every order."""
        if not orders:
            return "No orders yet."
        lines = [
            "ID    Start  Restaurant    Customer      Distance  Time  Rider  Status       Efficiency"
        ]
        for o in orders:
            time_taken = "-" if o.time_taken is None else str(o.time_taken)
            rider = "-" if o.rider_id is None else f"#{o.rider_id}"
            efficiency = "-" if o.efficiency is None else f"{o.efficiency}"
            lines.append(
                f"{o.id:<5} {o.start_time:<6} {_fmt_point(o.res_point):<13} "
                f"{_fmt_point(o.cus_point):<13} {o.distance:<9} {time_taken:<5} "
                f"{rider:<6} {o.status:<12} {efficiency}"
            )
        return "\n".join(lines)

    def format_rider_logs(self, riders: Sequence) -> str:
        """Return every recorded status change for every rider."""
        if not riders:
            return "No riders."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} (current: {rider.state_name})")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_text = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                state = STATE_NAMES.get(entry["state"], "unknown")
                lines.append(
                    f"  t={entry['time']:<5} {entry['event']:<22} order={order_text:<6} "
                    f"pos=({entry['x']},{entry['y']}) state={state}"
                )
        return "\n".join(lines)

    def format_dispatch_summary(self, order, rider, new_added: bool, route: Sequence[Point]) -> str:
        """Return the response shown after an order is accepted."""
        length = route_length(route)
        speed = max(rider.speed, 1)
        eta = math.ceil(length / speed) if length else 0
        lines = [
            f"Order #{order.id} accepted.",
            f"Restaurant grid point : {_fmt_point(order.res_point)}",
            f"Customer grid point   : {_fmt_point(order.cus_point)}",
            f"Assigned rider        : #{rider.rider_id} "
            f"(state: {rider.state_name}, active orders: {len(rider.orders)})",
            f"New rider recruited   : {'yes' if new_added else 'no'}",
            f"Rider speed           : {rider.speed} units/tick",
            f"Route length          : {length} units, estimated time {eta} tick(s)",
        ]
        return "\n".join(lines)
