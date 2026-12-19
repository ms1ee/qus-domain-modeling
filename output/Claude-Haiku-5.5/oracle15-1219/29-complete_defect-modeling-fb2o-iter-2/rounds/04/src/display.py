"""Status displays and ASCII map visualisation."""

from path_planner import GridMap
from rider import STATE_NAMES

MARK_RIDER = "R"
MARK_RESTAURANT = "S"
MARK_CUSTOMER = "C"
MARK_EMPTY = "."
MARK_STREET = "#"
MARK_ROUTE = "*"


class DisplayManager:
    """Renders system status, order tables and the ASCII map.

    The ASCII canvas uses one character per 50x50 units.  Grid lines (streets)
    are shown as ``#``, cell interiors as ``.``.  Cell centres therefore sit on
    odd row/column indices and streets on even ones.
    """

    def __init__(self, grid=None):
        """Create a display bound to a grid description."""
        self.grid = grid or GridMap()
        self.unit = self.grid.cell_size // 2
        self.size = 2 * self.grid.grid_dimension + 1

    def _to_canvas(self, point):
        """Convert a coordinate point to a ``(row, col)`` canvas index."""
        col = min(max(int(point[0]) // self.unit, 0), self.size - 1)
        row = min(max(int(point[1]) // self.unit, 0), self.size - 1)
        return row, col

    @staticmethod
    def _mark_route(canvas, row, col):
        """Draw a route character unless a landmark already occupies the cell."""
        if canvas[row][col] in (MARK_STREET, MARK_EMPTY):
            canvas[row][col] = MARK_ROUTE

    def _draw_segment(self, canvas, start, end):
        """Draw an axis-aligned route segment between two points."""
        r1, c1 = self._to_canvas(start)
        r2, c2 = self._to_canvas(end)
        if r1 == r2:
            for col in range(min(c1, c2), max(c1, c2) + 1):
                self._mark_route(canvas, r1, col)
        elif c1 == c2:
            for row in range(min(r1, r2), max(r1, r2) + 1):
                self._mark_route(canvas, row, c1)
        else:
            # Fallback for non-axis segments: horizontal then vertical.
            for col in range(min(c1, c2), max(c1, c2) + 1):
                self._mark_route(canvas, r1, col)
            for row in range(min(r1, r2), max(r1, r2) + 1):
                self._mark_route(canvas, row, c2)

    def render_map(self, riders=(), orders=(), route=None):
        """Render the ASCII map.

        Args:
            riders (iterable[Rider]): Riders to mark with ``R``.
            orders (iterable[Order]): Active orders; restaurants are ``S``,
                customers ``C``.
            route (list[tuple[int, int]] | None): Connected route points drawn
                with ``*``.

        Returns:
            str: Multi-line map with a legend.
        """
        size = self.size
        canvas = [[MARK_STREET if (r % 2 == 0 or c % 2 == 0) else MARK_EMPTY
                   for c in range(size)] for r in range(size)]

        if route:
            for start, end in zip(route, route[1:]):
                self._draw_segment(canvas, start, end)

        for order in orders:
            if order.status == "completed":
                continue
            row, col = self._to_canvas(order.res_pos)
            canvas[row][col] = MARK_RESTAURANT
            row, col = self._to_canvas(order.cus_pos)
            canvas[row][col] = MARK_CUSTOMER

        for rider in riders:
            row, col = self._to_canvas(rider.position)
            canvas[row][col] = MARK_RIDER

        lines = ["".join(row) for row in canvas]
        lines.append("Legend: R=rider S=restaurant C=customer "
                     "#=street .=cell *=route")
        return "\n".join(lines)

    def status_text(self, system):
        """Return the system snapshot shown by the ``status`` command."""
        active = system.active_orders()
        lines = [
            f"System funds   : {system.funds}",
            f"Simulated time : {system.simulated_time}",
            f"Rider count    : {len(system.riders)}",
            f"Active orders  : {len(active)}",
        ]
        for rider in system.riders:
            lines.append("  " + rider.describe())
        return "\n".join(lines)

    def orders_text(self, orders):
        """Return a table of all orders."""
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4}  {'Start':>6}  {'Restaurant':<12}  {'Customer':<12}  "
                  f"{'Dist':>5}  {'Taken':>5}  {'Rider':>5}  Status")
        lines = [header, "-" * len(header)]
        for order in orders:
            restaurant = f"({order.restaurant_x},{order.restaurant_y})"
            customer = f"({order.customer_x},{order.customer_y})"
            taken = "-" if order.time_taken is None else str(order.time_taken)
            rider = "-" if order.rider_id is None else f"R{order.rider_id}"
            lines.append(
                f"{order.id:>4}  {order.start_time:>6}  {restaurant:<12}  "
                f"{customer:<12}  {order.distance:>5}  {taken:>5}  "
                f"{rider:>5}  {order.status}")
        return "\n".join(lines)

    def riders_text(self, riders):
        """Return the status-change history of every rider."""
        if not riders:
            return "No riders yet."
        lines = []
        for rider in riders:
            lines.append(f"Rider {rider.rider_id} ({len(rider.log)} events)")
            if not rider.log:
                lines.append("  no events")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else entry["order_id"]
                state = STATE_NAMES.get(entry["state"], entry["state"])
                lines.append(
                    f"  t={entry['time']:>5}  {entry['event']:<20} "
                    f"order={order!s:<5} pos=({entry['x']},{entry['y']})  "
                    f"state={state}")
        return "\n".join(lines)

    def assignment_text(self, order, rider, est_ticks):
        """Return the summary printed after an order is accepted."""
        return "\n".join([
            f"Order #{order.id} accepted at t={order.start_time}",
            f"  Restaurant : input ({order.restaurant_x},{order.restaurant_y}) "
            f"-> grid centre {order.res_pos}",
            f"  Customer   : input ({order.customer_x},{order.customer_y}) "
            f"-> grid centre {order.cus_pos}",
            f"  Rider      : R{rider.rider_id} at {rider.position}, "
            f"speed {rider.speed} units/tick",
            f"  Distance   : {order.distance} units",
            f"  Est. time  : {est_ticks} tick(s)",
        ])
