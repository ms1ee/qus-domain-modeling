"""Status reports and ASCII map rendering."""

from typing import Iterable, List, Optional, Sequence, Tuple, TYPE_CHECKING

from config import CELL_SIZE, GRID_COLUMNS, GRID_ROWS
from path_planner import Route

if TYPE_CHECKING:
    from order_model import Order
    from rider import Rider


class DisplayManager:
    """Renders the system status, order tables, rider logs and the ASCII map.

    The map is a character canvas of ``2 * 8 + 1 = 17`` rows and columns.
    Each character represents 50 map units, so the 9 street intersections
    (0, 100, ..., 800) fall on even indices and the 8x8 cell centres fall on
    odd/odd indices.  Symbols:
        'R' rider, 'S' restaurant, 'C' customer, '#' street,
        '.' empty space, '*' planned route.
    """

    SYMBOL_RIDER = "R"
    SYMBOL_RESTAURANT = "S"
    SYMBOL_CUSTOMER = "C"
    SYMBOL_EMPTY = "."
    SYMBOL_STREET = "#"
    SYMBOL_ROUTE = "*"

    def __init__(self) -> None:
        """Create a display manager with the default 8x8 grid dimensions."""
        self.map_rows = 2 * GRID_ROWS + 1
        self.map_columns = 2 * GRID_COLUMNS + 1
        self.units_per_char = CELL_SIZE // 2

    # ------------------------------------------------------------- map helpers
    def to_map_position(self, x: int, y: int) -> Tuple[int, int]:
        """Convert map units ``(x, y)`` to canvas ``(row, col)``."""
        col = min(max(int(x) // self.units_per_char, 0), self.map_columns - 1)
        row = min(max(int(y) // self.units_per_char, 0), self.map_rows - 1)
        return row, col

    def _base_symbol(self, row: int, col: int) -> str:
        """Return the background symbol for a canvas cell."""
        if row % 2 == 0 or col % 2 == 0:
            return self.SYMBOL_STREET
        return self.SYMBOL_EMPTY

    def _place(self, canvas: List[List[str]], point: Sequence[int], symbol: str) -> None:
        """Write ``symbol`` at the canvas position of ``point``."""
        row, col = self.to_map_position(point[0], point[1])
        canvas[row][col] = symbol

    def _draw_route(self, canvas: List[List[str]], route: Route) -> None:
        """Draw a route as a connected line of '*' over the street map."""
        points = route.points
        for start, end in zip(points, points[1:]):
            dx = (end[0] > start[0]) - (end[0] < start[0])
            dy = (end[1] > start[1]) - (end[1] < start[1])
            distance = abs(end[0] - start[0]) + abs(end[1] - start[1])
            for t in range(0, distance + 1, self.units_per_char):
                x = start[0] + dx * t
                y = start[1] + dy * t
                row, col = self.to_map_position(x, y)
                if canvas[row][col] in (self.SYMBOL_STREET, self.SYMBOL_EMPTY):
                    canvas[row][col] = self.SYMBOL_ROUTE
            end_row, end_col = self.to_map_position(end[0], end[1])
            if canvas[end_row][end_col] in (self.SYMBOL_STREET, self.SYMBOL_EMPTY):
                canvas[end_row][end_col] = self.SYMBOL_ROUTE

    def render_map(self, riders: Iterable["Rider"], active_orders: Iterable["Order"],
                   route: Optional[Route] = None) -> str:
        """Render the ASCII map with riders, orders and an optional route.

        Args:
            riders: Riders to show as 'R'.
            active_orders: Orders whose restaurant ('S') and customer ('C')
                locations are shown.
            route: Optional route drawn with '*'.

        Returns:
            Multi-line string containing the map and a legend.
        """
        rows, cols = self.map_rows, self.map_columns
        canvas = [[self._base_symbol(r, c) for c in range(cols)] for r in range(rows)]
        if route is not None:
            self._draw_route(canvas, route)
        for order in active_orders:
            self._place(canvas, order.restaurant, self.SYMBOL_RESTAURANT)
            self._place(canvas, order.customer, self.SYMBOL_CUSTOMER)
        for rider in riders:
            self._place(canvas, rider.position, self.SYMBOL_RIDER)

        border = "+" + "-" * cols + "+"
        lines = [border]
        lines.extend("|" + "".join(row) + "|" for row in canvas)
        lines.append(border)
        lines.append("Legend: R rider | S restaurant | C customer | # street | "
                     ". empty | * route")
        return "\n".join(lines)

    # ----------------------------------------------------------- text reports
    def render_status(self, funds: int, riders: Sequence["Rider"],
                      pending_count: int) -> str:
        """Render the system snapshot (funds, riders and their orders)."""
        lines = [
            "=== System Status ===",
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
            f"Pending orders: {pending_count}",
        ]
        if not riders:
            lines.append("No riders on duty.")
        for rider in riders:
            active = rider.active_orders()
            order_desc = ", ".join(f"#{o.id}({o.status})" for o in active) or "none"
            lines.append(
                f"  Rider #{rider.rider_id}: position ({rider.x}, {rider.y}) | "
                f"status: {rider.state_name} | active orders: {len(active)} | "
                f"total assigned: {len(rider.orders)} | orders: {order_desc}"
            )
        return "\n".join(lines)

    def render_orders(self, orders: Sequence["Order"]) -> str:
        """Render a table with details for every order."""
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Distance':>9} {'Time':>6} {'Rider':>6} {'Status':>12}")
        lines = ["=== Orders ===", header, "-" * len(header)]
        for order in orders:
            rider = f"#{order.rider_id}" if order.rider_id is not None else "-"
            time_taken = str(order.time_taken) if order.time_taken is not None else "-"
            lines.append(
                f"{order.id:>4} {order.start_time:>6} "
                f"{str((order.restaurant_x, order.restaurant_y)):>12} "
                f"{str((order.customer_x, order.customer_y)):>12} "
                f"{order.distance:>9.0f} {time_taken:>6} {rider:>6} {order.status:>12}"
            )
        return "\n".join(lines)

    def render_rider_log(self, riders: Sequence["Rider"]) -> str:
        """Render the status-change history of every rider."""
        if not riders:
            return "No riders on duty."
        lines = ["=== Rider Activity Log ==="]
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} (current: {rider.state_name})")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_ref = f"#{entry['order_id']}" if entry["order_id"] is not None else "-"
                lines.append(
                    f"  t={entry['time']:>5} | {entry['event']:<20} | "
                    f"order {order_ref:<6} | pos ({entry['x']}, {entry['y']})"
                )
        return "\n".join(lines)

    def render_route_summary(self, route: Route, rider: "Rider") -> str:
        """Render the speed, distance and time of the assigned route."""
        return (
            f"Assigned rider #{rider.rider_id} at ({rider.x}, {rider.y}) | "
            f"speed {rider.speed} units/tick | route length "
            f"{route.total_distance:.0f} units | estimated time "
            f"{route.estimated_time} ticks"
        )
