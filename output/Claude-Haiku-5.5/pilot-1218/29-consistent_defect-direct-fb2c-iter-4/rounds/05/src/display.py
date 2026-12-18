"""Status displays, tables and ASCII map rendering."""

from typing import Any, Iterable, List, Optional, Sequence, Tuple

from rider import STATE_NAMES

Point = Tuple[int, int]

CELL_UNITS = 50      # map units represented by one character
MAP_CELLS = 16       # 16x16 character map
EMPTY = "."
STREET = "#"
RESTAURANT = "S"
CUSTOMER = "C"
RIDER = "R"
ROUTE = "*"


class DisplayManager:
    """Formats the simulation state for the command line."""

    @staticmethod
    def to_cell(value: int) -> int:
        """Map a coordinate (0-800) to a map character index (0-15)."""
        return min(max(int(value), 0) // CELL_UNITS, MAP_CELLS - 1)

    def render_map(self, riders: Optional[Iterable[Any]] = None,
                   orders: Optional[Iterable[Any]] = None,
                   route: Optional[Sequence[Point]] = None) -> str:
        """Render the 16x16 ASCII map.

        Symbols: 'R' rider, 'S' restaurant, 'C' customer, '.' empty,
        '#' street, '*' planned route. Only active (non-completed) orders
        are shown.

        Args:
            riders: Riders to draw.
            orders: Orders whose restaurant and customer should be drawn.
            route: Optional polyline of corner points to draw.

        Returns:
            Multi-line string containing the map.
        """
        grid = [[STREET if (c % 2 == 0 or r % 2 == 0) else EMPTY
                 for c in range(MAP_CELLS)] for r in range(MAP_CELLS)]
        if route:
            self._draw_route(grid, route)
        for order in orders or []:
            if order.status == "completed":
                continue
            self._put(grid, order.res_pos, RESTAURANT)
            self._put(grid, order.cus_pos, CUSTOMER)
        for rider in riders or []:
            self._put(grid, rider.position, RIDER)

        lines = ["     x: 0..800 (1 char = 50 units, streets every 100 units)"]
        for r, row in enumerate(grid):
            lines.append(f"{r * CELL_UNITS:>4} " + "".join(row))
        lines.append("Legend: R=rider S=restaurant C=customer "
                     "#=street .=empty *=route")
        return "\n".join(lines)

    def _put(self, grid: List[List[str]], pos: Point, symbol: str) -> None:
        """Place a symbol on the grid at the cell containing ``pos``."""
        col = self.to_cell(pos[0])
        row = self.to_cell(pos[1])
        grid[row][col] = symbol

    def _draw_route(self, grid: List[List[str]], route: Sequence[Point]) -> None:
        """Draw connected axis-aligned segments of a route onto the grid."""
        for (x1, y1), (x2, y2) in zip(route, route[1:]):
            steps = max(abs(x2 - x1), abs(y2 - y1))
            if steps == 0:
                continue
            for i in range(0, steps + 1, 10):
                x = round(x1 + (x2 - x1) * i / steps)
                y = round(y1 + (y2 - y1) * i / steps)
                self._put(grid, (x, y), ROUTE)

    def format_status(self, funds: int, riders: Sequence[Any], tick: int,
                      pending: int) -> str:
        """Return the snapshot shown by the ``status`` command."""
        lines = [
            f"Tick: {tick}",
            f"System funds: {funds}",
            f"Pending orders: {pending}",
            f"Riders: {len(riders)}",
        ]
        if not riders:
            lines.append("  (no riders)")
        for rider in riders:
            active = rider.active_orders()
            order_text = ", ".join(f"#{o.id}({o.status})" for o in active) or "none"
            lines.append(
                f"  R{rider.rider_id}: pos=({rider.x},{rider.y}) "
                f"state={STATE_NAMES.get(rider.state, '?')} "
                f"active_orders={len(active)} [{order_text}]")
        return "\n".join(lines)

    def format_orders(self, orders: Sequence[Any]) -> str:
        """Return a table of all orders with timing and assignment details."""
        if not orders:
            return "(no orders)"
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>11} {'Customer':>11} "
                  f"{'Dist':>5} {'Time':>5} {'Rider':>6} {'Status':<11} {'Eff':>6}")
        lines = [header, "-" * len(header)]
        for o in orders:
            taken = "-" if o.time_taken is None else str(o.time_taken)
            eff = "-" if o.efficiency is None else f"{o.efficiency:.2f}"
            rider = "-" if o.rider_id is None else f"R{o.rider_id}"
            lines.append(
                f"{o.id:>4} {o.created_tick:>6} {str(o.res_pos):>11} "
                f"{str(o.cus_pos):>11} {o.distance:>5} {taken:>5} "
                f"{rider:>6} {o.status:<11} {eff:>6}")
        return "\n".join(lines)

    def format_rider_logs(self, riders: Sequence[Any]) -> str:
        """Return every recorded status change for all riders."""
        if not riders:
            return "(no riders)"
        lines: List[str] = []
        for rider in riders:
            lines.append(f"R{rider.rider_id} ({len(rider.log)} events):")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_id = entry.get("order_id")
                order_text = f"#{order_id}" if order_id is not None else "-"
                state = STATE_NAMES.get(entry.get("state"), "?")
                lines.append(
                    f"  t={entry.get('tick')} {entry.get('event')} "
                    f"order={order_text} pos=({entry.get('x')},{entry.get('y')}) "
                    f"state={state}")
        return "\n".join(lines)
