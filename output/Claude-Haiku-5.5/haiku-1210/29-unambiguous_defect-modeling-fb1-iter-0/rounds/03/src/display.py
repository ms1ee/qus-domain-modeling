"""Status displays and ASCII map rendering."""

from rider import IDLE, PICKING_UP, DELIVERING

UNIT = 50
GRID_LENGTH = 800
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

SYM_INTERSECTION = "+"
SYM_H_STREET = "-"
SYM_V_STREET = "|"
SYM_EMPTY = " "
SYM_RESTAURANT = "R"
SYM_CUSTOMER = "C"
SYM_ROUTE = "*"


class DisplayManager:
    """Renders the map and textual status reports.

    The ASCII map uses one character per 50 coordinate units, so that street
    intersections (multiples of 100) fall on even columns and rows. The map
    therefore shows the 8x8 cell grid with 9x9 intersections.

    Attributes:
        grid_size (int): Map side length in coordinate units.
        cells (int): Number of 100-unit cells per side.
    """

    def __init__(self, grid_size=GRID_LENGTH):
        """Create a display for a map of the given size.

        Args:
            grid_size: Map side length in coordinate units.
        """
        self.grid_size = grid_size
        self.cells = grid_size // UNIT

    def _cell_of(self, x: int, y: int) -> tuple:
        """Return the ``(row, col)`` character position of a coordinate (y is up)."""
        col = min(max(x // UNIT, 0), self.cells)
        row = self.cells - min(max(y // UNIT, 0), self.cells)
        return row, col

    def _base_canvas(self) -> list:
        """Build the street layout as a 2D list of characters."""
        size = self.cells + 1
        canvas = []
        for row in range(size):
            y_idx = self.cells - row
            line = []
            for col in range(size):
                if col % 2 == 0 and y_idx % 2 == 0:
                    line.append(SYM_INTERSECTION)
                elif y_idx % 2 == 0:
                    line.append(SYM_H_STREET)
                elif col % 2 == 0:
                    line.append(SYM_V_STREET)
                else:
                    line.append(SYM_EMPTY)
            canvas.append(line)
        return canvas

    def _mark_route(self, canvas, route) -> None:
        """Draw a polyline of points onto the canvas with route symbols."""
        if not route:
            return
        for (x0, y0), (x1, y1) in zip(route, route[1:]):
            dist = abs(x1 - x0) + abs(y1 - y0)
            samples = max(1, dist // 25)
            for i in range(samples + 1):
                x = x0 + ((x1 - x0) * i) // samples
                y = y0 + ((y1 - y0) * i) // samples
                row, col = self._cell_of(x, y)
                if canvas[row][col] in (SYM_INTERSECTION, SYM_H_STREET, SYM_V_STREET, SYM_EMPTY):
                    canvas[row][col] = SYM_ROUTE

    def render_map(self, riders=None, orders=None, route=None) -> str:
        """Render the ASCII map with riders, active orders and an optional route.

        Symbols: ``+`` intersection, ``-``/``|`` street, ``R`` restaurant,
        ``C`` customer, digit rider ID (last digit), ``*`` route,
        space empty block interior.

        Args:
            riders: Riders to draw.
            orders: Orders whose restaurant/customer points should be drawn
                (completed orders are skipped).
            route: Optional polyline of ``(x, y)`` points to highlight.

        Returns:
            Multi-line string.
        """
        canvas = self._base_canvas()
        self._mark_route(canvas, route)
        for order in orders or []:
            if order.status == "completed":
                continue
            r, c = self._cell_of(*order.res_pos)
            canvas[r][c] = SYM_RESTAURANT
            r, c = self._cell_of(*order.cus_pos)
            canvas[r][c] = SYM_CUSTOMER
        for rider in riders or []:
            r, c = self._cell_of(rider.x, rider.y)
            canvas[r][c] = str(rider.rider_id % 10)

        size = self.cells + 1
        lines = ["Map (1 block = 100 units, y increases upward)"]
        for row in range(size):
            y_idx = self.cells - row
            label = f"{y_idx * UNIT:>4} " if y_idx % 2 == 0 else "     "
            lines.append(label + "".join(canvas[row]))
        footer = "     " + "".join(str(c // 2) if c % 2 == 0 else " " for c in range(size))
        lines.append(footer + "  (x / 100)")
        lines.append("Legend: + intersection  -| street  R restaurant  C customer  "
                     "0-9 rider  * route")
        return "\n".join(lines)

    def render_status(self, system) -> str:
        """Return a snapshot of funds, time and every rider.

        Args:
            system: The ``SystemManager`` instance.
        """
        lines = [
            f"Simulated time : {system.simulated_time}",
            f"System funds   : {system.funds}",
            f"Riders         : {len(system.riders)}",
        ]
        for rider in system.riders:
            ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider {rider.rider_id:>2}: pos=({rider.x},{rider.y}) "
                f"state={STATE_NAMES.get(rider.state, 'unknown')} "
                f"speed={rider.speed} orders={len(ids)} {ids}"
            )
        if not system.riders:
            lines.append("  No riders recruited yet.")
        return "\n".join(lines)

    def render_orders(self, orders) -> str:
        """Return a table with the details of every order.

        Args:
            orders: Iterable of ``Order`` objects.
        """
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Distance':>9} {'Taken':>6} {'Rider':>6} {'Status':<11}")
        lines = [header, "-" * len(header)]
        count = 0
        for order in orders:
            count += 1
            res = f"({order.res_pos[0]},{order.res_pos[1]})"
            cus = f"({order.cus_pos[0]},{order.cus_pos[1]})"
            taken = str(order.time_taken) if order.status == "completed" else "-"
            rider = str(order.rider_id) if order.rider_id is not None else "-"
            lines.append(f"{order.id:>4} {order.start_time:>6} {res:>12} {cus:>12} "
                         f"{order.distance:>9.1f} {taken:>6} {rider:>6} {order.status:<11}")
        if count == 0:
            lines.append("No orders yet.")
        return "\n".join(lines)

    def render_rider_log(self, riders) -> str:
        """Return every recorded status change of all riders, ordered by time.

        Args:
            riders: Iterable of ``Rider`` objects.
        """
        entries = []
        for rider in riders:
            entries.extend(rider.log)
        entries.sort(key=lambda e: (e["time"], e["rider_id"]))
        if not entries:
            return "No rider events recorded."
        lines = []
        for e in entries:
            order = "-" if e["order_id"] is None else str(e["order_id"])
            lines.append(
                f"t={e['time']:>5} rider={e['rider_id']:>3} {e['event']:<20} "
                f"order={order:>4} pos=({e['x']},{e['y']}) "
                f"state={STATE_NAMES.get(e['state'], 'unknown')}"
            )
        return "\n".join(lines)
