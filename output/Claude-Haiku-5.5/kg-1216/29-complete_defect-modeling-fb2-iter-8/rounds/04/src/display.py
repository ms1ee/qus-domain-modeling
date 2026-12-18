"""Display and visualisation for the simulator.

The ASCII map is an 8x8 grid drawn on a 15x15 character canvas. Intersections
are drawn as '.' and streets as '#'. Riders are 'R', restaurants 'S', and
customers 'C'. Routes are drawn as '*'.
"""

import logging

from path_planner import CELL_CENTER_OFFSET, CELL_SIZE, GRID_SIZE, MAP_SIZE

logger = logging.getLogger(__name__)

SYMBOL_RIDER = "R"
SYMBOL_RESTAURANT = "S"
SYMBOL_CUSTOMER = "C"
SYMBOL_EMPTY = "."
SYMBOL_STREET = "#"
SYMBOL_ROUTE = "*"
SYMBOL_BLOCK = " "


class DisplayManager:
    """Renders the map, status, order table, and rider logs as text."""

    def __init__(self, grid_size=GRID_SIZE, map_size=MAP_SIZE):
        """Create the display manager.

        Args:
            grid_size (int): Number of cells per side.
            map_size (int): Map size in units.
        """
        self.grid_size = grid_size
        self.map_size = map_size
        self._canvas_size = 2 * grid_size - 1

    def _to_canvas(self, value):
        """Convert a map coordinate to a canvas index.

        Cell centres (50, 150, ...) map to even indices (0, 2, ...). Points
        between centres map to odd indices, which are street segments.

        Args:
            value (int): Map coordinate.

        Returns:
            int: Canvas index, clamped to the canvas.
        """
        index = int(round((value - CELL_CENTER_OFFSET) / (CELL_SIZE / 2)))
        return min(max(index, 0), self._canvas_size - 1)

    def _draw_segment(self, canvas, start, end):
        """Draw a route segment with '*' on the canvas.

        Args:
            canvas (list[list[str]]): Canvas to modify.
            start (tuple[int, int]): Segment start in map units.
            end (tuple[int, int]): Segment end in map units.

        Returns:
            None
        """
        x0, y0 = self._to_canvas(start[0]), self._to_canvas(start[1])
        x1, y1 = self._to_canvas(end[0]), self._to_canvas(end[1])
        steps = max(abs(x1 - x0), abs(y1 - y0))
        for i in range(steps + 1):
            cx = x0 if steps == 0 else x0 + round((x1 - x0) * i / steps)
            cy = y0 if steps == 0 else y0 + round((y1 - y0) * i / steps)
            if canvas[cy][cx] in (SYMBOL_STREET, SYMBOL_EMPTY, SYMBOL_BLOCK):
                canvas[cy][cx] = SYMBOL_ROUTE

    def render_map(self, riders=(), orders=(), routes=None):
        """Render the ASCII map.

        Args:
            riders (iterable[Rider]): Riders to draw as 'R'.
            orders (iterable[Order]): Active orders to draw as 'S' and 'C'.
            routes (list[list[tuple[int, int]]] | None): Point lists to draw
                as connected '*' line segments.

        Returns:
            str: The multi-line map text.
        """
        size = self._canvas_size
        canvas = []
        for row in range(size):
            line = []
            for col in range(size):
                if row % 2 == 0 and col % 2 == 0:
                    line.append(SYMBOL_EMPTY)
                elif row % 2 == 0 or col % 2 == 0:
                    line.append(SYMBOL_STREET)
                else:
                    line.append(SYMBOL_BLOCK)
            canvas.append(line)

        for route in routes or []:
            for start, end in zip(route, route[1:]):
                self._draw_segment(canvas, start, end)

        for order in orders:
            self._place(canvas, order.restaurant_x, order.restaurant_y, SYMBOL_RESTAURANT)
            self._place(canvas, order.customer_x, order.customer_y, SYMBOL_CUSTOMER)

        for rider in riders:
            self._place(canvas, rider.x, rider.y, SYMBOL_RIDER)

        lines = ["   " + " ".join(str(c // 2) if c % 2 == 0 else " " for c in range(size))]
        for row in range(size):
            label = str(row // 2) if row % 2 == 0 else " "
            lines.append(f"{label:>2} " + " ".join(canvas[row]))
        lines.append("Legend: R=rider S=restaurant C=customer .=intersection "
                     "#=street *=route (labels are grid cell indices)")
        return "\n".join(lines)

    def _place(self, canvas, x, y, symbol):
        """Place a symbol on the canvas at a map position.

        Args:
            canvas (list[list[str]]): Canvas to modify.
            x (int): Map x coordinate.
            y (int): Map y coordinate.
            symbol (str): Character to draw.

        Returns:
            None
        """
        canvas[self._to_canvas(y)][self._to_canvas(x)] = symbol

    @staticmethod
    def format_status(funds, tick, riders, active_orders):
        """Format the system snapshot for the 'status' command.

        Args:
            funds (int): Current system funds.
            tick (int): Current simulated tick.
            riders (list[Rider]): All riders.
            active_orders (list[Order]): Orders not yet completed.

        Returns:
            str: The formatted status text.
        """
        lines = [
            f"=== System status (tick {tick}) ===",
            f"System funds : {funds}",
            f"Riders       : {len(riders)}",
            f"Active orders: {len(active_orders)}",
        ]
        if not riders:
            lines.append("  (no riders recruited yet)")
        for rider in riders:
            order_ids = [order.id for order in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id}: position=({rider.x}, {rider.y}) "
                f"speed={rider.speed} state={rider.state_name} "
                f"orders={order_ids} special_case={rider.special_case}")
        return "\n".join(lines)

    @staticmethod
    def format_orders(orders):
        """Format the order table for the 'orders' command.

        Args:
            orders (list[Order]): All orders.

        Returns:
            str: The formatted table.
        """
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Distance':>9} {'Time':>6} {'Rider':>6} {'Status':>12}")
        lines = [header, "-" * len(header)]
        for order in orders:
            taken = "-" if order.time_taken is None else str(order.time_taken)
            rider = "-" if order.rider_id is None else str(order.rider_id)
            restaurant = f"({order.restaurant_x},{order.restaurant_y})"
            customer = f"({order.customer_x},{order.customer_y})"
            lines.append(
                f"{order.id:>4} {order.start_time:>6} {restaurant:>12} {customer:>12} "
                f"{order.distance:>9.1f} {taken:>6} {rider:>6} {order.status:>12}")
        return "\n".join(lines)

    @staticmethod
    def format_rider_logs(riders):
        """Format every recorded status change for all riders.

        Args:
            riders (list[Rider]): All riders.

        Returns:
            str: The formatted log text.
        """
        if not riders:
            return "No riders recruited yet."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} (current state: {rider.state_name})")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else str(entry["order_id"])
                lines.append(
                    f"  [t={entry['time']:>4}] {entry['event']:<20} "
                    f"pos=({entry['x']},{entry['y']}) order={order} "
                    f"state={entry['state']}")
        return "\n".join(lines)

    @staticmethod
    def format_event(entry):
        """Format one rider log entry as a short notification line.

        Args:
            entry (dict): A rider log entry.

        Returns:
            str: The notification text.
        """
        order = "" if entry["order_id"] is None else f" order #{entry['order_id']}"
        return (f"[t={entry['time']}] Rider #{entry['rider_id']} {entry['event']}"
                f"{order} at ({entry['x']},{entry['y']})")
