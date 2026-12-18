"""Status display and ASCII map visualisation.

The ASCII map uses a 17x17 character canvas. Grid lines (streets) are at even
canvas indices, cell centres at odd-odd indices. Each canvas position is
50 units apart, so grid line index ``i`` corresponds to canvas index ``2*i``.

Symbols:
    +  street intersection     -  horizontal street   |  vertical street
    .  cell centre (empty)     R  restaurant          C  customer
    *  route line              0-9 rider (id modulo 10)
"""

from globalvar import CELL_SIZE, MAP_SIZE, STATE_NAMES, get_value
from path_planner import PathPlanner, manhattan

LEGEND = ("Legend: + intersection  - / | street  . cell centre  "
          "R restaurant  C customer  * route  0-9 rider  "
          "(axis numbers are grid-line indexes 0-8)")


class DisplayManager:
    """Renders status tables, order tables, rider logs and the ASCII map."""

    SCALE = CELL_SIZE // 2
    SIZE = MAP_SIZE // (CELL_SIZE // 2) + 1

    def render_map(self, riders=None, orders=None, routes=None):
        """Render the ASCII map with riders, orders and optional routes.

        Args:
            riders (list[Rider] | None): Riders to plot.
            orders (list[Order] | None): Orders whose R/C markers are shown.
                Completed orders are skipped.
            routes (list[list[tuple[int, int]]] | None): Polylines to draw.

        Returns:
            str: The multi-line map text.
        """
        canvas = self._base_canvas()
        for route in routes or []:
            self._draw_polyline(canvas, route, "*")
        for order in orders or []:
            if order.status == "completed":
                continue
            self._mark(canvas, order.res_pos, "R")
            self._mark(canvas, order.cus_pos, "C")
        for rider in riders or []:
            self._mark(canvas, rider.position, str(rider.rider_id % 10))
        return self._frame(canvas) + "\n" + LEGEND

    def render_route(self, rider, order):
        """Render the route of a rider through restaurant and customer.

        Args:
            rider (Rider): The assigned rider.
            order (Order): The order being served.

        Returns:
            str: ASCII map showing the connected route.
        """
        start = rider.position
        to_restaurant = PathPlanner.plan(start, order.res_pos)
        to_customer = PathPlanner.plan(order.res_pos, order.cus_pos)
        polyline = [start] + to_restaurant + to_customer
        return self.render_map([rider], [order], [polyline])

    def render_status(self, system):
        """Render the system snapshot: funds, riders and their states.

        Args:
            system (SystemManager): The system manager.

        Returns:
            str: Status text.
        """
        lines = [
            "=== System Status ===",
            f"Tick: {get_value('tick', 0)}",
            f"Funds: {system.funds}",
            f"Riders: {len(system.riders)}",
        ]
        for rider in system.riders:
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id} | pos=({rider.x}, {rider.y}) | "
                f"state={STATE_NAMES[rider.state]} | speed={rider.speed} | "
                f"orders={len(rider.orders)} {order_ids} | "
                f"special_case={rider.special_case}"
            )
        lines.append(f"Pending orders: {len(get_value('pending_orders', []))}")
        return "\n".join(lines)

    def render_orders(self, orders):
        """Render a table of all orders.

        Args:
            orders (list[Order]): Orders to display.

        Returns:
            str: Table text.
        """
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Dist':>6} {'Taken':>6} {'Rider':>6} {'Status':>12}")
        lines = [header, "-" * len(header)]
        for order in orders:
            taken = "-" if order.time_taken is None else str(order.time_taken)
            rider = "-" if order.rider_id is None else f"#{order.rider_id}"
            lines.append(
                f"{order.id:>4} {order.start_tick:>6} "
                f"{str(order.res_pos):>12} {str(order.cus_pos):>12} "
                f"{order.distance:>6} {taken:>6} {rider:>6} {order.status:>12}"
            )
        return "\n".join(lines)

    def render_rider_events(self, riders):
        """Render the status-change log of every rider.

        Args:
            riders (list[Rider]): Riders whose logs are displayed.

        Returns:
            str: Event log text.
        """
        if not riders:
            return "No riders yet."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_text = ("-" if entry["order_id"] is None
                              else f"#{entry['order_id']}")
                lines.append(
                    f"  tick {entry['tick']:>5} | {entry['event']:<20} | "
                    f"order {order_text:>5} | at ({entry['x']}, {entry['y']}) | "
                    f"state={STATE_NAMES[entry['state']]}"
                )
        return "\n".join(lines)

    def _base_canvas(self):
        """Create the background canvas with streets and cell centres."""
        canvas = []
        for row in range(self.SIZE):
            line = []
            for col in range(self.SIZE):
                if row % 2 == 0 and col % 2 == 0:
                    line.append("+")
                elif row % 2 == 0:
                    line.append("-")
                elif col % 2 == 0:
                    line.append("|")
                else:
                    line.append(".")
            canvas.append(line)
        return canvas

    def _canvas_index(self, point):
        """Convert a map point to a (row, col) canvas index."""
        x, y = point
        col = min(max(int(x) // self.SCALE, 0), self.SIZE - 1)
        row = min(max(int(y) // self.SCALE, 0), self.SIZE - 1)
        return row, col

    def _mark(self, canvas, point, symbol):
        """Place a symbol on the canvas at a map point."""
        row, col = self._canvas_index(point)
        canvas[row][col] = symbol

    def _draw_polyline(self, canvas, points, symbol):
        """Draw axis-aligned segments connecting consecutive points."""
        for start, end in zip(points, points[1:]):
            length = manhattan(start, end)
            dx = (end[0] > start[0]) - (end[0] < start[0])
            dy = (end[1] > start[1]) - (end[1] < start[1])
            for travelled in range(0, length + 1, 10):
                step = min(travelled, length)
                self._mark(canvas, (start[0] + dx * step, start[1] + dy * step),
                           symbol)
        if points:
            self._mark(canvas, points[-1], symbol)

    def _frame(self, canvas):
        """Add axis labels to the canvas and join it into text."""
        header = "    " + "".join(
            str(col // 2) if col % 2 == 0 else " " for col in range(self.SIZE))
        lines = [header.rstrip()]
        for row, cells in enumerate(canvas):
            label = f"{row // 2:>3} " if row % 2 == 0 else "    "
            lines.append(label + "".join(cells))
        return "\n".join(lines)
