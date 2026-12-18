"""Status text formatting and ASCII map rendering."""

from typing import Any, Iterable, List, Optional, Sequence, Tuple

import globalvar
from order_model import CELL_SIZE, MAP_SIZE, STATUS_COMPLETED
from rider import STATE_NAMES

GRID_CELLS = MAP_SIZE // CELL_SIZE
SYMBOL_EMPTY = "."
SYMBOL_STREET = "#"
SYMBOL_RESTAURANT = "S"
SYMBOL_CUSTOMER = "C"
SYMBOL_RIDER = "R"


class DisplayManager:
    """Renders the status snapshot, order table, rider logs and the ASCII map."""

    @staticmethod
    def cell_of(value: int) -> int:
        """Return the grid-cell index (0-7) of a coordinate."""
        return min(max(value, 0), MAP_SIZE - 1) // CELL_SIZE

    def _set(self, grid: List[List[str]], x: int, y: int, symbol: str) -> None:
        """Set the symbol of the cell containing point ``(x, y)``."""
        grid[self.cell_of(y)][self.cell_of(x)] = symbol

    def _draw_route(self, grid: List[List[str]],
                    route: Sequence[Tuple[int, int]]) -> None:
        """Draw a connected line of street symbols through the route cells."""
        cells = [(self.cell_of(x), self.cell_of(y)) for x, y in route]
        for (c1, r1), (c2, r2) in zip(cells, cells[1:]):
            col, row = c1, r1
            grid[row][col] = SYMBOL_STREET
            while col != c2:
                col += 1 if c2 > col else -1
                grid[row][col] = SYMBOL_STREET
            while row != r2:
                row += 1 if r2 > row else -1
                grid[row][col] = SYMBOL_STREET
        if cells:
            c, r = cells[0]
            grid[r][c] = SYMBOL_STREET

    def render_map(self, riders: Optional[Iterable[Any]] = None,
                   orders: Optional[Iterable[Any]] = None,
                   route: Optional[Sequence[Tuple[int, int]]] = None) -> str:
        """Render the 8x8 ASCII map.

        Symbols: R rider, S restaurant, C customer, # street/route, . empty.
        Priority when several symbols share a cell: R > S > C > # > '.'.

        Args:
            riders: Riders to show (defaults to the global rider list).
            orders: Orders whose uncompleted restaurants/customers are shown.
            route: Optional sequence of positions drawn as connected segments.

        Returns:
            Multi-line string containing the map and a legend.
        """
        if riders is None:
            riders = globalvar.get_value("riders") or []
        if orders is None:
            orders = globalvar.get_value("orders") or []
        grid = [[SYMBOL_EMPTY] * GRID_CELLS for _ in range(GRID_CELLS)]

        if route:
            self._draw_route(grid, route)
        for order in orders:
            if order.status == STATUS_COMPLETED:
                continue
            self._set(grid, order.res_pos[0], order.res_pos[1], SYMBOL_RESTAURANT)
            self._set(grid, order.cus_pos[0], order.cus_pos[1], SYMBOL_CUSTOMER)
        for rider in riders:
            self._set(grid, rider.x, rider.y, SYMBOL_RIDER)

        lines = ["Map (x cell across, y cell down; top row = y 700-799):"]
        lines.append(" " * 5 + " ".join(str(c) for c in range(GRID_CELLS))
                     + "   <- x cell")
        for row in reversed(range(GRID_CELLS)):
            lines.append(f"{row:>3}  " + " ".join(grid[row]))
        lines.append("Legend: R=rider  S=restaurant  C=customer  "
                     "#=street/route  .=empty")
        return "\n".join(lines)

    def render_route(self, route: Sequence[Tuple[int, int]], rider: Any,
                     ticks: int) -> str:
        """Render the route summary and map for one rider's trip.

        Args:
            route: Positions sampled once per tick.
            rider: The rider that performed the trip.
            ticks: Number of ticks the trip took.

        Returns:
            Multi-line string with speed, time and the route map.
        """
        header = (f"Route of R{rider.rider_id}: speed {rider.speed} units/tick, "
                  f"time {ticks} ticks, samples {len(route)}")
        return header + "\n" + self.render_map(
            riders=[rider], orders=[], route=route)

    def format_status(self, funds: int, tick: int, riders: Sequence[Any],
                      pending: int) -> str:
        """Format the system status snapshot.

        Args:
            funds: Current system funds.
            tick: Current simulated time.
            riders: All riders.
            pending: Number of pending orders.

        Returns:
            Multi-line status text.
        """
        lines = [
            f"Tick: {tick}",
            f"System funds: {funds}",
            f"Pending orders: {pending}",
            f"Riders: {len(riders)}",
        ]
        for rider in riders:
            order_ids = [order.id for order in rider.orders]
            lines.append(
                f"  R{rider.rider_id}: location=({rider.x}, {rider.y}) "
                f"status={STATE_NAMES[rider.state]} "
                f"assigned={len(rider.orders)} orders={order_ids}")
        return "\n".join(lines)

    def format_orders(self, orders: Sequence[Any]) -> str:
        """Format a table with details for all orders.

        Args:
            orders: All orders.

        Returns:
            Formatted table text.
        """
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'start':>6} {'restaurant':>12} {'customer':>12} "
                  f"{'distance':>9} {'time':>6} {'rider':>6} {'status'}")
        lines = [header, "-" * len(header)]
        for order in orders:
            rider = f"R{order.rider_id}" if order.rider_id is not None else "-"
            taken = order.time_taken
            taken_text = str(taken) if taken is not None else "-"
            restaurant = f"({order.res_pos[0]},{order.res_pos[1]})"
            customer = f"({order.cus_pos[0]},{order.cus_pos[1]})"
            lines.append(
                f"{order.id:>4} {order.start_time:>6} {restaurant:>12} "
                f"{customer:>12} {order.distance:>9} {taken_text:>6} "
                f"{rider:>6} {order.status}")
        return "\n".join(lines)

    def format_rider_log(self, riders: Sequence[Any]) -> str:
        """Format every recorded status change of all riders.

        Args:
            riders: All riders.

        Returns:
            Multi-line log text.
        """
        if not riders:
            return "No riders yet."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"R{rider.rider_id} status changes:")
            for entry in rider.log:
                order = entry["order_id"] if entry["order_id"] is not None else "-"
                lines.append(
                    f"  t={entry['time']:<5} {entry['event']:<22} "
                    f"order={order:<5} location=({entry['x']}, {entry['y']})")
        return "\n".join(lines)
