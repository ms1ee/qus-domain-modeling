"""Status text and ASCII map rendering for the dispatch simulator.

The ASCII map shows the 800x800 area at 50-unit resolution, i.e. a 17x17
character canvas where street intersections fall on even indices.
"""

from rider import STATE_NAMES

CANVAS_SIZE = 17
STEP = 50
LEGEND = ("Legend: R=rider S=restaurant C=customer "
          "#=street .=empty *=route")


class DisplayManager:
    """Formats status views and renders the command-line map.

    Attributes:
        system: The ``SystemManager`` whose state is displayed.
    """

    def __init__(self, system):
        """Create a display bound to a system manager.

        Args:
            system: The ``SystemManager`` to display.
        """
        self.system = system

    def format_status(self):
        """Return the snapshot of funds, riders and their orders."""
        system = self.system
        lines = [
            f"Tick: {system.tick}",
            f"System funds: {system.funds}",
            f"Riders: {len(system.riders)}",
        ]
        for rider in system.riders:
            order_ids = [str(o.id) for o in rider.orders] or ["-"]
            lines.append(
                f"  Rider #{rider.rider_id}: position=({rider.x}, {rider.y}) "
                f"status={STATE_NAMES[rider.state]} "
                f"active_orders={len(rider.pending_orders())} "
                f"orders=[{', '.join(order_ids)}]")
        if not system.riders:
            lines.append("  No riders on duty.")
        return "\n".join(lines)

    def format_orders(self):
        """Return a table with every order's details."""
        orders = self.system.orders
        header = (f"{'ID':>4} {'start':>6} {'restaurant':>12} "
                  f"{'customer':>12} {'dist':>7} {'taken':>6} "
                  f"{'rider':>6} {'status':>10}")
        if not orders:
            return "No orders yet."
        lines = [header]
        for order in orders:
            taken = "-" if order.time_taken is None else str(order.time_taken)
            rider = "-" if order.rider_id is None else str(order.rider_id)
            lines.append(
                f"{order.id:>4} {order.start_time:>6} "
                f"{str(order.res_pos):>12} {str(order.cus_pos):>12} "
                f"{order.distance:>7.1f} {taken:>6} {rider:>6} "
                f"{order.status:>10}")
        return "\n".join(lines)

    def format_rider_log(self):
        """Return every recorded status change of every rider."""
        lines = []
        for rider in self.system.riders:
            for entry in rider.log:
                order = "-" if entry["order_id"] is None \
                    else str(entry["order_id"])
                lines.append(
                    f"t={entry['tick']:>4} rider#{rider.rider_id:<3} "
                    f"{entry['event']:<22} order={order:<4} "
                    f"pos=({entry['x']}, {entry['y']}) "
                    f"state={STATE_NAMES[entry['state']]}")
        return "\n".join(lines) if lines else "No rider events recorded."

    @staticmethod
    def _plot(canvas, x, y, char, overwrite_street=True):
        """Place a character on the canvas at map coordinates ``(x, y)``."""
        col = max(0, min(CANVAS_SIZE - 1, round(x / STEP)))
        row = max(0, min(CANVAS_SIZE - 1, round(y / STEP)))
        current = canvas[row][col]
        if overwrite_street or current in ("#", "."):
            canvas[row][col] = char

    def _draw_route(self, canvas, route):
        """Draw route segments with '*' characters on the canvas."""
        points = route.waypoints
        for start, end in zip(points, points[1:]):
            if start.x == end.x:
                step = STEP if end.y >= start.y else -STEP
                for y in range(start.y, end.y + step, step):
                    self._plot(canvas, start.x, y, "*", overwrite_street=True)
            elif start.y == end.y:
                step = STEP if end.x >= start.x else -STEP
                for x in range(start.x, end.x + step, step):
                    self._plot(canvas, x, start.y, "*", overwrite_street=True)

    def render_map(self, route=None, rider=None):
        """Render the ASCII map with riders, orders and an optional route.

        Args:
            route: Optional ``Route`` to draw as connected segments.
            rider: Optional ``Rider`` whose position is highlighted; all
                riders are always shown.

        Returns:
            The map as a multi-line string.
        """
        canvas = []
        for row in range(CANVAS_SIZE):
            canvas.append([
                "#" if (row % 2 == 0 or col % 2 == 0) else "."
                for col in range(CANVAS_SIZE)
            ])
        if route is not None:
            self._draw_route(canvas, route)
        for order in self.system.orders:
            if not order.is_pending():
                continue
            self._plot(canvas, order.res_pos[0], order.res_pos[1], "S")
            self._plot(canvas, order.cus_pos[0], order.cus_pos[1], "C")
        for item in self.system.riders:
            self._plot(canvas, item.x, item.y, "R")
        rows = ["".join(row) for row in canvas]
        return "\n".join(rows + [LEGEND])

    def render_route(self, route, rider, restaurant, customer):
        """Render the route map for an assigned rider.

        Args:
            route: The planned ``Route`` from rider to restaurant to customer.
            rider: The assigned ``Rider``.
            restaurant: ``(x, y)`` restaurant location.
            customer: ``(x, y)`` customer location.

        Returns:
            The route map as a multi-line string.
        """
        canvas = []
        for row in range(CANVAS_SIZE):
            canvas.append([
                "#" if (row % 2 == 0 or col % 2 == 0) else "."
                for col in range(CANVAS_SIZE)
            ])
        self._draw_route(canvas, route)
        self._plot(canvas, restaurant[0], restaurant[1], "S")
        self._plot(canvas, customer[0], customer[1], "C")
        self._plot(canvas, rider.x, rider.y, "R")
        rows = ["".join(row) for row in canvas]
        return "\n".join(rows + [LEGEND])
