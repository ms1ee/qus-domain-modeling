"""Status displays and ASCII map rendering."""

import math

from config import CONFIG  # noqa: F401  (ensures configuration is loaded)
from order_model import STATUS_COMPLETED
from path_planner import PathPlanner
from rider import STATE_NAMES


class DisplayManager:
    """Formats status reports and the 8x8 ASCII map.

    Attributes:
        map_symbols: Mapping from entity name to its display character.
    """

    def __init__(self):
        """Set up symbols and grid geometry."""
        self.map_symbols = {
            "rider": "R",
            "restaurant": "S",
            "customer": "C",
            "empty": ".",
            "street": "#",
            "route": "*",
            "blank": " ",
        }
        self.planner = PathPlanner()
        self.grid_size = self.planner.grid_size
        self.cell_size = self.planner.cell_size

    def cell_label(self, x, y):
        """Return the grid cell index of a point as ``(col,row)`` text.

        Returns ``"unplaced"`` when the point has not been set yet.
        """
        if x is None or y is None:
            return "unplaced"
        return f"({self.planner.cell_index(x)},{self.planner.cell_index(y)})"

    def to_canvas(self, x, y):
        """Convert a map coordinate to a (row, col) character position.

        Intersections (cell centres) sit at even canvas positions and streets
        occupy the odd positions between them.
        """
        half = self.cell_size // 2
        step = half
        limit = 2 * (self.grid_size - 1)
        col = math.floor((x - half) / step + 0.5)
        row = math.floor((y - half) / step + 0.5)
        col = min(max(col, 0), limit)
        row = min(max(row, 0), limit)
        return row, col

    def render_map(self, riders=(), orders=(), route=None):
        """Render the ASCII map.

        Args:
            riders: Riders to draw as 'R'. Unplaced riders are not drawn.
            orders: Orders whose restaurant ('S') and customer ('C') are drawn
                when the order is not completed.
            route: Optional list of (x, y) positions to draw as '*'.

        Returns:
            Multi-line string.
        """
        sym = self.map_symbols
        size = 2 * self.grid_size - 1
        canvas = [[sym["blank"]] * size for _ in range(size)]
        for row in range(size):
            for col in range(size):
                if row % 2 == 0 and col % 2 == 0:
                    canvas[row][col] = sym["empty"]
                elif row % 2 == 0 or col % 2 == 0:
                    canvas[row][col] = sym["street"]

        def mark_route(row, col):
            if canvas[row][col] in (sym["street"], sym["blank"],
                                    sym["empty"]):
                canvas[row][col] = sym["route"]

        if route:
            points = [self.to_canvas(x, y) for x, y in route
                      if x is not None and y is not None]
            for index, (row1, col1) in enumerate(points):
                mark_route(row1, col1)
                if index + 1 < len(points):
                    row2, col2 = points[index + 1]
                    steps = max(abs(row2 - row1), abs(col2 - col1))
                    for i in range(1, steps + 1):
                        r = row1 + round((row2 - row1) * i / steps)
                        c = col1 + round((col2 - col1) * i / steps)
                        mark_route(r, c)

        for order in orders:
            if order.status == STATUS_COMPLETED:
                continue
            row, col = self.to_canvas(*order.res_pos)
            canvas[row][col] = sym["restaurant"]
            row, col = self.to_canvas(*order.cus_pos)
            canvas[row][col] = sym["customer"]

        for rider in riders:
            if not rider.is_placed:
                continue
            row, col = self.to_canvas(rider.x, rider.y)
            canvas[row][col] = sym["rider"]

        lines = ["  " + "".join(
            str(c // 2) if c % 2 == 0 else " " for c in range(size))]
        for row in range(size):
            label = str(row // 2) if row % 2 == 0 else " "
            lines.append(label + " " + "".join(canvas[row]))
        lines.append(
            "Legend: R rider  S restaurant  C customer  "
            "# street  * route  . intersection"
        )
        lines.append("Labels are grid cell indexes (column, row).")
        return "\n".join(lines)

    def render_status(self, manager):
        """Return the system snapshot: funds, riders and their orders."""
        riders = manager.get_riders()
        pending = len(manager.order_manager.pending)
        lines = [
            f"Tick: {manager.current_tick}",
            f"Funds: {manager.funds}",
            f"Riders: {len(riders)}",
            f"Pending orders: {pending}",
        ]
        if not riders:
            lines.append("  No riders on duty.")
        for rider in riders:
            order_text = ", ".join(f"#{o.id}" for o in rider.orders) or "none"
            speed = "unset" if rider.speed is None else rider.speed
            lines.append(
                f"  Rider #{rider.rider_id}: {STATE_NAMES[rider.state]} "
                f"at cell {self.cell_label(rider.x, rider.y)} "
                f"pos=({rider.x},{rider.y}) speed={speed} "
                f"orders=[{order_text}]"
            )
        return "\n".join(lines)

    def render_orders(self, orders):
        """Return a table of all orders with timing and assignment data."""
        if not orders:
            return "No orders yet."
        lines = [
            "ID   Start  Restaurant  Customer    Dist  Time  Rider  Status"
        ]
        for order in orders:
            time_taken = "-" if order.time_taken is None else order.time_taken
            rider = "-" if order.rider_id is None else f"#{order.rider_id}"
            lines.append(
                f"{order.id:<4} {order.start_time:<6} "
                f"{self.cell_label(*order.res_pos):<11} "
                f"{self.cell_label(*order.cus_pos):<11} "
                f"{order.distance:<5} {str(time_taken):<5} "
                f"{rider:<6} {order.status}"
            )
        return "\n".join(lines)

    def render_rider_log(self, riders):
        """Return every recorded status change for all riders."""
        if not riders:
            return "No riders on duty."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_text = ("-" if entry["order_id"] is None
                              else f"#{entry['order_id']}")
                lines.append(
                    f"  [tick {entry['tick']}] {entry['event']} "
                    f"order={order_text} pos=({entry['x']},{entry['y']}) "
                    f"state={STATE_NAMES[entry['state']]}"
                )
        return "\n".join(lines)
