"""Display module: ASCII map rendering and text reports."""

from config import SETTINGS
from rider import STATE_NAMES

ENTITY_CHARS = ("R", "S", "C")
PLAIN_CHARS = ("#", ".", "-", "|", "*")


class DisplayManager:
    """Renders the ASCII map and formatted status reports.

    The map uses a canvas with one unit per half cell (50 coordinate units).
    Street lines fall on even canvas indices and cell centers on odd ones.

    Symbols: R rider, S restaurant, C customer, '.' cell center (empty),
    '#' street, '*' route vertex, '-' and '|' route line segments.
    """

    def __init__(self):
        """Initialize canvas geometry from the configured grid."""
        self.cell_size = SETTINGS["cell_size"]
        self.grid_dim = SETTINGS["grid_dim"]
        self.step = self.cell_size // 2
        self.canvas_dim = self.grid_dim * 2 + 1

    def to_canvas(self, pos):
        """Convert a coordinate position to canvas (col, row).

        Args:
            pos: (x, y) coordinate position.

        Returns:
            tuple[int, int]: (column, row) indices on the canvas.
        """
        col = min(pos[0] // self.step, self.canvas_dim - 1)
        row = min(pos[1] // self.step, self.canvas_dim - 1)
        return col, row

    def _base_grid(self):
        """Create the empty street grid.

        Returns:
            list[list[str]]: Canvas rows of characters.
        """
        n = self.canvas_dim
        return [
            ["#" if (row % 2 == 0 or col % 2 == 0) else "." for col in range(n)]
            for row in range(n)
        ]

    @staticmethod
    def _mark(grid, col, row, char):
        """Write a route character unless an entity symbol occupies the cell.

        Args:
            grid: Canvas grid.
            col: Column index.
            row: Row index.
            char: Character to write.

        Returns:
            None
        """
        if grid[row][col] not in ENTITY_CHARS:
            grid[row][col] = char

    def _draw_segment(self, grid, start, end):
        """Draw an L-shaped connection between two canvas points.

        Args:
            grid: Canvas grid.
            start: (col, row) start point.
            end: (col, row) end point.

        Returns:
            None
        """
        sc, sr = start
        ec, er = end
        if sc != ec:
            step = 1 if ec > sc else -1
            for col in range(sc, ec + step, step):
                self._mark(grid, col, sr, "-")
        if sr != er:
            step = 1 if er > sr else -1
            for row in range(sr, er + step, step):
                self._mark(grid, ec, row, "|")

    def _draw_route(self, grid, positions):
        """Draw a connected route line through a sequence of positions.

        Args:
            grid: Canvas grid.
            positions: Sequence of (x, y) positions in travel order.

        Returns:
            None
        """
        points = [self.to_canvas(p) for p in positions]
        prev = None
        for point in points:
            if prev is not None and point != prev:
                self._draw_segment(grid, prev, point)
            prev = point
        for col, row in points:
            if grid[row][col] not in ENTITY_CHARS:
                grid[row][col] = "*"

    def render_map(self, riders=(), orders=(), routes=(), include_all=False):
        """Render the ASCII map with riders, orders and optional routes.

        Args:
            riders: Riders to display as 'R'.
            orders: Orders whose restaurant ('S') and customer ('C') are shown.
            routes: Optional list of position sequences to draw as lines.
            include_all: If True, show orders even when completed/cancelled.

        Returns:
            str: Multi-line map text including a legend.
        """
        grid = self._base_grid()
        for route in routes:
            if route:
                self._draw_route(grid, route)

        for order in orders:
            if not include_all and order.status in ("completed", "cancelled"):
                continue
            col, row = self.to_canvas(order.restaurant_pos)
            grid[row][col] = "S"
            col, row = self.to_canvas(order.customer_pos)
            grid[row][col] = "C"

        for rider in riders:
            col, row = self.to_canvas((rider.x, rider.y))
            grid[row][col] = "R"

        lines = ["".join(row) for row in grid]
        legend = (
            "Legend: R rider  S restaurant  C customer  # street  "
            ". cell center  * route  - | route line  (x: left->right, y: top->bottom)"
        )
        return "\n".join(lines) + "\n" + legend

    def status_report(self, funds, time_value, riders):
        """Build the status snapshot text.

        Args:
            funds: Current system funds.
            time_value: Current simulated tick.
            riders: List of Rider objects.

        Returns:
            str: Formatted status report.
        """
        lines = [
            f"System funds: {funds}",
            f"Simulated time: {time_value} tick(s)",
            f"Riders: {len(riders)}",
        ]
        for rider in riders:
            order_ids = [order.id for order in rider.orders]
            lines.append(
                f"  Rider {rider.rider_id}: position ({rider.x}, {rider.y}), "
                f"state {STATE_NAMES.get(rider.state, 'unknown')}, "
                f"speed {rider.speed}, orders {order_ids if order_ids else 'none'}"
                f"{', special case' if rider.special_case else ''}"
            )
        return "\n".join(lines)

    def orders_report(self, orders):
        """Build a table of all orders.

        Args:
            orders: Iterable of Order objects.

        Returns:
            str: Formatted order table.
        """
        orders = list(orders)
        if not orders:
            return "No orders recorded."
        lines = [
            "ID   Start  Restaurant    Customer      Distance  Taken  Rider  Status"
        ]
        for order in orders:
            rest = f"({order.input_restaurant[0]},{order.input_restaurant[1]})"
            cust = f"({order.input_customer[0]},{order.input_customer[1]})"
            duration = order.duration()
            taken = "-" if duration is None else str(duration)
            rider = "-" if order.rider_id is None else str(order.rider_id)
            lines.append(
                f"{order.id:<4} {order.start_time:<6} {rest:<13} {cust:<13} "
                f"{order.distance:<9} {taken:<6} {rider:<6} {order.status}"
            )
        return "\n".join(lines)

    def riders_report(self, riders):
        """Build the status-change log for all riders.

        Args:
            riders: Iterable of Rider objects.

        Returns:
            str: Formatted event log.
        """
        riders = list(riders)
        if not riders:
            return "No riders in the system."
        lines = []
        for rider in riders:
            lines.append(f"Rider {rider.rider_id}:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_text = "-" if entry["order_id"] is None else str(entry["order_id"])
                lines.append(
                    f"  [t={entry['time']}] {entry['event']:<20} order={order_text:<4} "
                    f"at ({entry['x']},{entry['y']}) "
                    f"state={STATE_NAMES.get(entry['state'], 'unknown')}"
                )
        return "\n".join(lines)
