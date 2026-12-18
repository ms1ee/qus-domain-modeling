"""Status display and ASCII map rendering.

The map is drawn on a 17x17 character canvas. Each character covers 50
units, so intersections (multiples of 100) fall on even canvas positions.
Even row and even column positions are intersections (``+``), even row and
odd column positions are horizontal streets (``-``), odd row and even column
positions are vertical streets (``|``), and odd-odd positions are the empty
space inside a block.
"""

from typing import Iterable, List, Optional, Sequence

from order_model import STATUS_COMPLETED
from path_planner import CELL_SIZE, GRID_CELLS, MAP_SIZE
from rider import STATE_NAMES

SYMBOL_EMPTY = " "
SYMBOL_INTERSECTION = "+"
SYMBOL_H_STREET = "-"
SYMBOL_V_STREET = "|"
SYMBOL_RESTAURANT = "R"
SYMBOL_CUSTOMER = "C"
SYMBOL_RIDER = "@"
SYMBOL_ROUTE = "*"

UNIT = 50
CANVAS_SIZE = 2 * GRID_CELLS + 1
LABEL_WIDTH = 5


def _cell_of(x: int, y: int) -> tuple:
    """Map a map coordinate to a canvas ``(row, col)`` position.

    Args:
        x: x coordinate (0-800).
        y: y coordinate (0-800), with y increasing upward.

    Returns:
        Tuple ``(row, col)`` clamped to the canvas.
    """
    row = (MAP_SIZE - int(y)) // UNIT
    col = int(x) // UNIT
    row = max(0, min(CANVAS_SIZE - 1, row))
    col = max(0, min(CANVAS_SIZE - 1, col))
    return row, col


def _segment_cells(a: Sequence[int], b: Sequence[int]) -> List[tuple]:
    """Return every canvas cell covered by an axis-aligned segment.

    Args:
        a: Start point.
        b: End point.

    Returns:
        List of ``(row, col)`` positions from a to b inclusive.
    """
    r1, c1 = _cell_of(a[0], a[1])
    r2, c2 = _cell_of(b[0], b[1])
    cells = []
    if r1 == r2:
        for col in range(min(c1, c2), max(c1, c2) + 1):
            cells.append((r1, col))
    else:
        for row in range(min(r1, r2), max(r1, r2) + 1):
            cells.append((row, c1))
    return cells


class DisplayManager:
    """Renders status pages, tables and the ASCII map as strings.

    All methods return text so that the caller decides how to print it.
    """

    def render_map(self, riders: Iterable = (), orders: Iterable = (),
                   route: Optional[Sequence] = None) -> str:
        """Draw the street map with riders, orders and an optional route.

        Args:
            riders: Riders to mark on the map.
            orders: Orders whose restaurant and customer markers are shown
                (completed orders are skipped).
            route: Optional ordered list of intersections to highlight.

        Returns:
            Multi-line string containing the map and a legend.
        """
        canvas = [[self._base_symbol(row, col)
                   for col in range(CANVAS_SIZE)]
                  for row in range(CANVAS_SIZE)]

        if route:
            for point in route:
                row, col = _cell_of(point[0], point[1])
                canvas[row][col] = SYMBOL_ROUTE
            for a, b in zip(route, route[1:]):
                for row, col in _segment_cells(a, b):
                    canvas[row][col] = SYMBOL_ROUTE

        for order in orders:
            if order.status == STATUS_COMPLETED:
                continue
            row, col = _cell_of(order.res_pos[0], order.res_pos[1])
            canvas[row][col] = SYMBOL_RESTAURANT
            row, col = _cell_of(order.cus_pos[0], order.cus_pos[1])
            canvas[row][col] = SYMBOL_CUSTOMER

        for rider in riders:
            row, col = _cell_of(rider.x, rider.y)
            canvas[row][col] = SYMBOL_RIDER

        return self._frame(canvas)

    def render_status(self, system) -> str:
        """Render the system snapshot shown by the ``status`` command.

        Args:
            system: SystemManager instance.

        Returns:
            Multi-line status report.
        """
        lines = [
            f"Simulated tick: {system.current_tick}",
            f"System funds: {system.funds}",
            f"Riders: {len(system.riders)} (max {system.max_riders}, "
            f"recruitment cost {system.recruitment_cost})",
        ]
        for rider in system.riders:
            order_ids = [order.id for order in rider.orders]
            lines.append(
                f"  Rider {rider.rider_id:>3}: position=({rider.x},{rider.y})"
                f" state={rider.state_name()} speed={rider.speed}"
                f" active orders={order_ids if order_ids else 'none'}"
                f" completed={len(rider.completed_orders)}"
            )
        issues = system.check_consistency()
        if issues:
            lines.append("Consistency check: " + "; ".join(issues))
        else:
            lines.append("Consistency check: OK")
        return "\n".join(lines)

    def render_orders(self, orders: Iterable) -> str:
        """Render a table with details for every order.

        Args:
            orders: Iterable of Order objects.

        Returns:
            Formatted table as a string.
        """
        orders = list(orders)
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} "
                  f"{'Customer':>12} {'Distance':>8} {'Time':>6} "
                  f"{'Rider':>6} {'Status':<11}")
        lines = [header, "-" * len(header)]
        for order in orders:
            rider = "-" if order.rider_id is None else str(order.rider_id)
            taken = "-" if order.time_taken is None else str(order.time_taken)
            lines.append(
                f"{order.id:>4} {order.start_time:>6} "
                f"{str(order.res_pos):>12} {str(order.cus_pos):>12} "
                f"{order.distance:>8} {taken:>6} {rider:>6} "
                f"{order.status:<11}"
            )
        return "\n".join(lines)

    def render_rider_logs(self, riders: Iterable) -> str:
        """Render the status change history of every rider.

        Args:
            riders: Iterable of Rider objects.

        Returns:
            Multi-line log report.
        """
        riders = list(riders)
        if not riders:
            return "No riders yet."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider {rider.rider_id}:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else entry["order_id"]
                state = STATE_NAMES.get(entry["state"], "unknown")
                lines.append(
                    f"  tick {entry['tick']:>5} | {entry['event']:<21} | "
                    f"order {order:>4} | pos ({entry['x']},{entry['y']}) | "
                    f"state {state}"
                )
        return "\n".join(lines)

    def render_assignment(self, order, rider, new_rider: bool,
                          route: Sequence, estimated_ticks: int,
                          funds: int) -> str:
        """Render the result of a successful ``start`` command.

        Args:
            order: The newly assigned order.
            rider: The rider that received the order.
            new_rider: True if a rider was recruited for this order.
            route: Full route: rider to restaurant to customer.
            estimated_ticks: Estimated ticks to finish the route.
            funds: Funds remaining after the command.

        Returns:
            Multi-line description with the route map.
        """
        res_cell = self._grid_cell(order.res_pos)
        cus_cell = self._grid_cell(order.cus_pos)
        header = [
            f"Order {order.id} accepted at tick {order.start_time}.",
            f"  Restaurant: position {order.res_pos}, grid cell {res_cell}",
            f"  Customer:   position {order.cus_pos}, grid cell {cus_cell}",
            f"  Rider {rider.rider_id} assigned"
            + (" (newly recruited)" if new_rider else "")
            + f", speed {rider.speed} units/tick",
            f"  Route length: {order.distance} units, "
            f"estimated time: {estimated_ticks} tick(s)",
            f"  System funds: {funds}",
            "",
        ]
        return "\n".join(header) + self.render_map(
            riders=[rider], orders=[order], route=route)

    @staticmethod
    def _grid_cell(point: Sequence[int]) -> tuple:
        """Return the 8x8 grid cell index containing a point.

        Args:
            point: ``(x, y)`` coordinate.

        Returns:
            ``(column, row)`` cell index, clamped to 0..7.
        """
        col = min(GRID_CELLS - 1, int(point[0]) // CELL_SIZE)
        row = min(GRID_CELLS - 1, int(point[1]) // CELL_SIZE)
        return col, row

    @staticmethod
    def _base_symbol(row: int, col: int) -> str:
        """Return the symbol of an empty canvas cell.

        Args:
            row: Canvas row index.
            col: Canvas column index.

        Returns:
            Intersection, street, or empty-space symbol.
        """
        if row % 2 == 0 and col % 2 == 0:
            return SYMBOL_INTERSECTION
        if row % 2 == 0:
            return SYMBOL_H_STREET
        if col % 2 == 0:
            return SYMBOL_V_STREET
        return SYMBOL_EMPTY

    @staticmethod
    def _frame(canvas: List[List[str]]) -> str:
        """Add axis labels and a legend around the canvas.

        Args:
            canvas: 2D list of single-character symbols.

        Returns:
            Complete map text.
        """
        width = LABEL_WIDTH + 2 * CANVAS_SIZE + 4
        header = [" "] * width
        for k in range(GRID_CELLS + 1):
            label = str(k * CELL_SIZE)
            start = LABEL_WIDTH + 4 * k
            for offset, char in enumerate(label):
                if start + offset < width:
                    header[start + offset] = char

        lines = ["".join(header).rstrip()]
        for row_index, row in enumerate(canvas):
            y_value = MAP_SIZE - row_index * UNIT
            label = (f"{y_value:>4} " if row_index % 2 == 0
                     else " " * LABEL_WIDTH)
            body = "".join(char + " " for char in row).rstrip()
            lines.append(label + body)

        lines.append("")
        lines.append(
            "Legend: + intersection  - / | street  R restaurant  "
            "C customer  @ rider  * route  (1 char = 50 units)"
        )
        return "\n".join(lines)
