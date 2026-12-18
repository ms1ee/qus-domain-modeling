"""Status display and ASCII map visualisation."""

from typing import Dict, Iterable, List, Sequence, Tuple

from order_model import Order
from path_planner import Grid
from rider import STATE_NAMES

CellKey = Tuple[int, int]


class DisplayManager:
    """Renders the map, rider status, order table, and event logs as text.

    Attributes:
        map_symbols: Symbol used for each map element.
        grid: The grid used to translate coordinates into cells.
    """

    def __init__(self, grid_size: int = 8, cell_size: int = 100) -> None:
        """Create a display for a square grid.

        Args:
            grid_size: Number of cells per axis.
            cell_size: Cell size in map units.
        """
        self.grid = Grid(grid_size, grid_size, cell_size)
        self.map_symbols: Dict[str, str] = {
            "rider": "R",
            "restaurant": "S",
            "customer": "C",
            "empty": ".",
            "street": "#",
        }

    def _cell_of(self, x: int, y: int) -> CellKey:
        """Return ``(grid_x, grid_y)`` for a map coordinate."""
        cell = self.grid.cell_at(x, y)
        return cell.grid_x, cell.grid_y

    def _canvas_pos(self, cell: CellKey) -> Tuple[int, int]:
        """Return ``(row, column)`` for a cell in the 8x8 map.

        Row 0 is the top line and corresponds to the highest y value.
        """
        return self.grid.height - 1 - cell[1], cell[0]

    def render_map(self, riders: Iterable, orders: Iterable = ()) -> str:
        """Render the 8x8 map with riders and open order locations.

        Symbols: ``R`` rider, ``S`` restaurant, ``C`` customer, ``#`` street,
        ``.`` empty.

        Args:
            riders: Riders to display.
            orders: Orders whose restaurants and customers should be shown.
                Completed orders are skipped.

        Returns:
            Multi-line string.
        """
        height, width = self.grid.height, self.grid.width
        canvas = [
            [
                self.map_symbols["street"] if cell.is_street
                else self.map_symbols["empty"]
                for cell in self.grid.cells()
                if cell.grid_y == height - 1 - row
            ]
            for row in range(height)
        ]
        for order in orders:
            if order.status == Order.COMPLETED:
                continue
            row, col = self._canvas_pos(self._cell_of(*order.customer_pos))
            canvas[row][col] = self.map_symbols["customer"]
        for order in orders:
            if order.status == Order.COMPLETED:
                continue
            row, col = self._canvas_pos(self._cell_of(*order.restaurant_pos))
            canvas[row][col] = self.map_symbols["restaurant"]
        for rider in riders:
            row, col = self._canvas_pos(self._cell_of(rider.x, rider.y))
            canvas[row][col] = self.map_symbols["rider"]

        lines = ["     " + " ".join(str(gx) for gx in range(width))]
        for row in range(height):
            gy = height - 1 - row
            lines.append(f"y={gy * self.grid.cell_size:>3} "
                         + " ".join(canvas[row]))
        lines.append("Legend: R=rider S=restaurant C=customer "
                     "#=street .=empty")
        return "\n".join(lines)

    def render_route(self, points: Sequence[Tuple[int, int]],
                     labels: Dict[CellKey, str]) -> str:
        """Render a route as a connected line graph on the ASCII map.

        Each grid cell is a node at an even position on a finer canvas; the
        segments between consecutive nodes are drawn with ``-`` or ``|``.

        Args:
            points: Ordered map coordinates the route visits.
            labels: Optional mapping from cell to a symbol such as ``R``.

        Returns:
            Multi-line string.
        """
        height, width = self.grid.height, self.grid.width
        rows, cols = 2 * height - 1, 2 * width - 1
        canvas = [[" "] * cols for _ in range(rows)]

        def node_pos(cell: CellKey) -> Tuple[int, int]:
            return 2 * (height - 1 - cell[1]), 2 * cell[0]

        for gy in range(height):
            for gx in range(width):
                r, c = node_pos((gx, gy))
                canvas[r][c] = "."

        cells = [self._cell_of(x, y) for x, y in points]
        for a, b in zip(cells, cells[1:]):
            (r1, c1), (r2, c2) = node_pos(a), node_pos(b)
            mid_r, mid_c = (r1 + r2) // 2, (c1 + c2) // 2
            canvas[mid_r][mid_c] = "-" if r1 == r2 else "|"
        for cell in cells:
            r, c = node_pos(cell)
            canvas[r][c] = "o"
        for cell, symbol in labels.items():
            r, c = node_pos(cell)
            canvas[r][c] = symbol

        lines = ["".join(row).rstrip() for row in canvas]
        lines.append("Legend: R=rider S=restaurant C=customer "
                     "o=waypoint -,|=route segment")
        return "\n".join(lines)

    def render_status(self, funds: int, tick: int, riders: Sequence,
                      open_orders: Sequence) -> str:
        """Render a snapshot of funds, riders, and in-progress orders."""
        lines = [
            f"Tick: {tick} | Funds: {funds} | Riders: {len(riders)} | "
            f"Open orders: {len(open_orders)}"
        ]
        if not riders:
            lines.append("No riders available.")
        for rider in riders:
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id:<3} "
                f"[{STATE_NAMES.get(rider.state, 'unknown'):<10}] "
                f"pos=({rider.x},{rider.y}) speed={rider.speed} "
                f"orders={order_ids if order_ids else '-'}"
            )
        return "\n".join(lines)

    def render_orders(self, orders: Sequence[Order]) -> str:
        """Render a table with details for every order."""
        if not orders:
            return "No orders recorded."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} "
                  f"{'Customer':>12} {'Distance':>9} {'Time':>6} "
                  f"{'Rider':>6} {'Status':<11}")
        rows = [header, "-" * len(header)]
        for order in orders:
            rider = f"#{order.rider_id}" if order.rider_id is not None else "-"
            time_txt = (str(order.time_taken)
                        if order.status == Order.COMPLETED else "-")
            rows.append(
                f"{order.id:>4} {order.start_time:>6} "
                f"{str(order.restaurant_pos):>12} "
                f"{str(order.customer_pos):>12} "
                f"{order.distance:>9.1f} {time_txt:>6} {rider:>6} "
                f"{order.status:<11}"
            )
        return "\n".join(rows)

    def render_riders(self, riders: Sequence) -> str:
        """Render the chronological status-change log of all riders."""
        entries = []
        for rider in riders:
            entries.extend(rider.log)
        if not entries:
            return "No rider events recorded."
        entries.sort(key=lambda e: (e["tick"], e["rider_id"]))
        lines = []
        for entry in entries:
            order_txt = (f"order #{entry['order_id']}"
                         if entry["order_id"] is not None else "-")
            lines.append(
                f"tick {entry['tick']:>5} | rider #{entry['rider_id']:<3} | "
                f"{entry['event']:<22} | {order_txt:<11} | "
                f"pos ({entry['x']},{entry['y']}) | "
                f"{STATE_NAMES.get(entry['state'], 'unknown')}"
            )
        return "\n".join(lines)
