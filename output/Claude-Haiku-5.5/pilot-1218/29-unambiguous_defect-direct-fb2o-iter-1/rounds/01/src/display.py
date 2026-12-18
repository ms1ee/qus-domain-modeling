"""Status display and ASCII map rendering.

The ASCII map uses one character per 50 map units. Intersections sit at even
character positions, so an 800x800 map becomes a 17x17 character grid::

    +-+-+
    | | |
    +-+-+

Symbols: ``+`` intersection, ``-``/``|`` street, ``M`` restaurant,
``C`` customer, ``R`` rider, ``*`` planned route.
"""

from typing import Iterable, List, Optional, Sequence, Tuple

from path_planner import MAP_SIZE

CELL_UNITS = 50
MAP_CHARS = MAP_SIZE // CELL_UNITS + 1  # 17

SYMBOL_EMPTY = " "
SYMBOL_INTERSECTION = "+"
SYMBOL_H_STREET = "-"
SYMBOL_V_STREET = "|"
SYMBOL_RIDER = "R"
SYMBOL_RESTAURANT = "M"
SYMBOL_CUSTOMER = "C"
SYMBOL_ROUTE = "*"

Point = Tuple[int, int]


class DisplayManager:
    """Formats the system status, orders, rider logs and the ASCII map."""

    @staticmethod
    def to_cell(x: int, y: int) -> Tuple[int, int]:
        """Convert a map point to ``(row, col)`` character indices.

        Args:
            x: Map x coordinate.
            y: Map y coordinate (north is up, so row 0 is y=800).

        Returns:
            Tuple ``(row, col)`` inside the character grid.
        """
        col = min(MAP_CHARS - 1, max(0, x // CELL_UNITS))
        row = min(MAP_CHARS - 1, max(0, (MAP_SIZE - y) // CELL_UNITS))
        return row, col

    def render_map(self, riders: Iterable, orders: Iterable,
                   route: Optional[Sequence[Point]] = None) -> str:
        """Render the street map with riders, orders and an optional route.

        Args:
            riders: Riders to draw.
            orders: Orders whose restaurant and customer points are drawn
                (completed orders are skipped).
            route: Optional polyline of points drawn with ``*``.

        Returns:
            The multi-line map string including axis labels and a legend.
        """
        grid = [[SYMBOL_EMPTY] * MAP_CHARS for _ in range(MAP_CHARS)]
        for row in range(0, MAP_CHARS, 2):
            for col in range(0, MAP_CHARS, 2):
                grid[row][col] = SYMBOL_INTERSECTION
                if col + 1 < MAP_CHARS:
                    grid[row][col + 1] = SYMBOL_H_STREET
                if row + 1 < MAP_CHARS:
                    grid[row + 1][col] = SYMBOL_V_STREET

        if route:
            for i in range(len(route) - 1):
                r1, c1 = self.to_cell(*route[i])
                r2, c2 = self.to_cell(*route[i + 1])
                for row in range(min(r1, r2), max(r1, r2) + 1):
                    for col in range(min(c1, c2), max(c1, c2) + 1):
                        if grid[row][col] not in (SYMBOL_RESTAURANT,
                                                  SYMBOL_CUSTOMER):
                            grid[row][col] = SYMBOL_ROUTE
            if route:
                r, c = self.to_cell(*route[0])
                grid[r][c] = SYMBOL_ROUTE

        for order in orders:
            if getattr(order, "status", "") == "completed":
                continue
            r, c = self.to_cell(*order.res_pos)
            grid[r][c] = SYMBOL_RESTAURANT
            r, c = self.to_cell(*order.cus_pos)
            grid[r][c] = SYMBOL_CUSTOMER

        for rider in riders:
            r, c = self.to_cell(rider.x, rider.y)
            grid[r][c] = SYMBOL_RIDER

        header_cells = "".join(str(c // 2) if c % 2 == 0 else " "
                               for c in range(MAP_CHARS))
        lines: List[str] = ["     " + header_cells + "   (columns: x/100)"]
        for row in range(MAP_CHARS):
            y = MAP_SIZE - row * CELL_UNITS
            label = f"{y:>4} " if row % 2 == 0 else "     "
            lines.append(label + "".join(grid[row]))
        lines.append("")
        lines.append("Legend: + intersection  -/| street  M restaurant  "
                     "C customer  R rider  * route")
        return "\n".join(lines)

    def format_status(self, funds: int, tick: int, riders: Sequence) -> str:
        """Format the system snapshot shown by the ``status`` command.

        Args:
            funds: Current fund balance.
            tick: Current simulated tick.
            riders: All riders.

        Returns:
            Multi-line status text.
        """
        lines = [f"Tick: {tick}", f"Funds: {funds}",
                 f"Riders: {len(riders)}"]
        for rider in riders:
            order_ids = [order.id for order in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id:<3} pos=({rider.x:>3},{rider.y:>3}) "
                f"state={rider.state_name:<11} speed={rider.speed:<4} "
                f"orders={len(rider.orders)} {order_ids}")
        if not riders:
            lines.append("  (no riders)")
        return "\n".join(lines)

    def format_orders(self, orders: Sequence) -> str:
        """Format the details of all orders.

        Args:
            orders: Orders to list.

        Returns:
            Multi-line table text.
        """
        if not orders:
            return "No orders yet."
        lines = ["ID   Status      Start  Restaurant   Customer     "
                 "Dist  Taken  Rider"]
        for o in orders:
            taken = "-" if o.time_taken is None else str(o.time_taken)
            rider = "-" if o.rider_id is None else f"#{o.rider_id}"
            lines.append(
                f"{o.id:<4} {o.status:<11} {o.start_time:<6} "
                f"{str(o.res_pos):<12} {str(o.cus_pos):<12} "
                f"{o.distance:<5} {taken:<6} {rider}")
        return "\n".join(lines)

    def format_rider_logs(self, riders: Sequence) -> str:
        """Format every status-change entry of every rider.

        Args:
            riders: Riders whose logs are printed.

        Returns:
            Multi-line log text.
        """
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else entry["order_id"]
                lines.append(
                    f"  tick={entry['tick']:<5} {entry['event']:<22} "
                    f"order={order!s:<5} at=({entry['x']},{entry['y']})")
        if not lines:
            return "No riders."
        return "\n".join(lines)
