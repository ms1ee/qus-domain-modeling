"""Text and ASCII map rendering for the dispatch simulator."""

import math
from typing import Iterable, List, Optional, Sequence, Tuple

from grid import GridMap
from rider import STATE_NAMES, Rider

Point = Tuple[int, int]

SYMBOLS = {
    "empty": " ",
    "intersection": "+",
    "h_street": "-",
    "v_street": "|",
    "restaurant": "R",
    "customer": "C",
    "rider": "O",
    "route": "*",
}


class DisplayManager:
    """Renders the status, order tables, event logs and the ASCII map.

    The ASCII canvas uses a resolution of 50 units per character. Street
    intersections sit on even rows/columns, street segments on odd positions
    between them, so an 8x8 cell grid becomes a 17x17 character canvas.
    """

    def __init__(self, grid: Optional[GridMap] = None) -> None:
        """Create a display manager.

        Args:
            grid: Map geometry; a default :class:`GridMap` is used if omitted.
        """
        self.grid = grid if grid is not None else GridMap()
        self.symbol_map = dict(SYMBOLS)
        self._half = self.grid.cell_size // 2
        self._size = 2 * self.grid.rows + 1

    def _to_cell(self, x: int, y: int) -> Tuple[int, int]:
        """Convert map coordinates to canvas ``(row, column)``."""
        col = min(max(int(x) // self._half, 0), self._size - 1)
        row = min(max((self.grid.map_size - int(y)) // self._half, 0), self._size - 1)
        return row, col

    def _route_cells(self, points: Sequence[Point]) -> List[Tuple[int, int]]:
        """Return the canvas cells crossed by a chain of axis-aligned points."""
        cells: List[Tuple[int, int]] = []
        if not points:
            return cells
        if len(points) == 1:
            return [self._to_cell(*points[0])]
        for (x0, y0), (x1, y1) in zip(points, points[1:]):
            dist = abs(x1 - x0) + abs(y1 - y0)
            if dist == 0:
                continue
            sx = (x1 > x0) - (x1 < x0)
            sy = (y1 > y0) - (y1 < y0)
            for step in range(0, dist + 1, self._half):
                x = x0 + sx * min(step, abs(x1 - x0))
                y = y0 + sy * min(step, abs(y1 - y0))
                cells.append(self._to_cell(x, y))
            cells.append(self._to_cell(x1, y1))
        return cells

    def render_map(
        self,
        riders: Iterable[Rider] = (),
        orders: Iterable = (),
        route: Optional[Sequence[Point]] = None,
    ) -> str:
        """Render the city as ASCII art.

        Args:
            riders: Riders to draw.
            orders: Orders whose restaurant (R) and customer (C) to draw.
            route: Optional waypoint chain drawn with ``*``.

        Returns:
            Multi-line string containing the map and a legend.
        """
        size = self._size
        canvas = [[SYMBOLS["empty"]] * size for _ in range(size)]
        cs = self.grid.cell_size
        half = self._half
        nodes = range(0, self.grid.map_size + 1, cs)

        for y in nodes:
            for x in nodes:
                if x < self.grid.map_size:
                    r, c = self._to_cell(x + half, y)
                    canvas[r][c] = SYMBOLS["h_street"]
                if y < self.grid.map_size:
                    r, c = self._to_cell(x, y + half)
                    canvas[r][c] = SYMBOLS["v_street"]
        for y in nodes:
            for x in nodes:
                r, c = self._to_cell(x, y)
                canvas[r][c] = SYMBOLS["intersection"]

        if route:
            protected = {SYMBOLS["restaurant"], SYMBOLS["customer"], SYMBOLS["rider"]}
            for r, c in self._route_cells(list(route)):
                if canvas[r][c] not in protected:
                    canvas[r][c] = SYMBOLS["route"]

        for order in orders:
            r, c = self._to_cell(*order.res_pos)
            canvas[r][c] = SYMBOLS["restaurant"]
            r, c = self._to_cell(*order.cus_pos)
            canvas[r][c] = SYMBOLS["customer"]

        for rider in riders:
            r, c = self._to_cell(rider.x, rider.y)
            canvas[r][c] = SYMBOLS["rider"]

        border = "+" + "-" * size + "+"
        lines = [border]
        for row in canvas:
            lines.append("|" + "".join(row) + "|")
        lines.append(border)
        lines.append(
            "Legend: + intersection  - | street  R restaurant  C customer  "
            "O rider  * route  (map 0-800, 100 units per block)"
        )
        return "\n".join(lines)

    def format_assignment(self, order, rider: Rider, added: bool) -> str:
        """Describe a newly accepted order and its assigned rider.

        Args:
            order: The newly created order.
            rider: The rider it was assigned to.
            added: Whether a new rider was recruited for it.

        Returns:
            Multi-line description including speed and estimated time.
        """
        eta = math.ceil(order.distance / rider.speed) if rider.speed > 0 else 0
        if added:
            added_text = f"yes (rider #{rider.rider_id})"
        else:
            added_text = "no"
        lines = [
            f"Order #{order.id} accepted.",
            f"  Restaurant: input {order.raw_res_pos} -> grid {order.res_pos}",
            f"  Customer:   input {order.raw_cus_pos} -> grid {order.cus_pos}",
            f"  New rider added: {added_text}",
            (
                f"  Assigned rider: #{rider.rider_id} | speed {rider.speed} units/tick | "
                f"route distance {order.distance:.0f} units | "
                f"estimated time {eta} tick(s)"
            ),
            "  Route map (* planned route, O rider, R restaurant, C customer):",
        ]
        return "\n".join(lines)

    def format_status(self, funds: int, tick: int, riders: Sequence[Rider]) -> str:
        """Return a snapshot of funds, clock and every rider.

        Args:
            funds: Current fund balance.
            tick: Current simulated tick.
            riders: All riders.

        Returns:
            Multi-line status text.
        """
        lines = [
            f"Simulated tick: {tick}",
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
        ]
        if not riders:
            lines.append("  (no riders yet)")
        for rider in riders:
            ids = ", ".join(f"#{o.id}" for o in rider.orders) or "-"
            flag = " [special]" if rider.special_case else ""
            lines.append(
                f"  Rider #{rider.rider_id:<3} at ({rider.x:>3},{rider.y:>3}) | "
                f"{STATE_NAMES.get(rider.state, 'unknown'):<11} | "
                f"speed {rider.speed} | orders {len(rider.orders)} ({ids}){flag}"
            )
        return "\n".join(lines)

    def format_orders(self, orders: Sequence) -> str:
        """Return a table with details of every order.

        Args:
            orders: All orders.

        Returns:
            Formatted table text.
        """
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':<5}{'Start':<7}{'Restaurant':<13}{'Customer':<13}"
            f"{'Distance':<10}{'Taken':<7}{'Rider':<7}Status"
        )
        lines = [header, "-" * len(header)]
        for o in orders:
            restaurant = f"({o.res_pos[0]},{o.res_pos[1]})"
            customer = f"({o.cus_pos[0]},{o.cus_pos[1]})"
            distance = f"{o.distance:.0f}"
            taken = str(o.time_taken) if o.time_taken is not None else "-"
            rider = f"#{o.rider_id}" if o.rider_id is not None else "-"
            lines.append(
                f"{'#' + str(o.id):<5}{o.start_time:<7}{restaurant:<13}{customer:<13}"
                f"{distance:<10}{taken:<7}{rider:<7}{o.status}"
            )
        return "\n".join(lines)

    def format_rider_logs(self, riders: Sequence[Rider]) -> str:
        """Return every recorded status change for all riders.

        Args:
            riders: All riders.

        Returns:
            Multi-line log text grouped by rider.
        """
        if not riders:
            return "No riders yet."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} (speed {rider.speed}):")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_text = (
                    f"order #{entry['order_id']}" if entry["order_id"] is not None else "-"
                )
                state_text = STATE_NAMES.get(entry["state"], "unknown")
                lines.append(
                    f"  t={entry['tick']:<5} {entry['event']:<22} {order_text:<12} "
                    f"state={state_text:<11} pos=({entry['x']},{entry['y']})"
                )
        return "\n".join(lines)
