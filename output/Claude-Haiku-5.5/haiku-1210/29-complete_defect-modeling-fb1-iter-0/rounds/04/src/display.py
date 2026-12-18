"""Status displays and ASCII map rendering."""

from path_planner import CELL_SIZE, GRID_DIMENSION, grid_cell

MAP_SYMBOLS = {
    "rider": "R",
    "restaurant": "S",
    "customer": "C",
    "empty": ".",
    "street": "#",
    "route": "*",
}

INACTIVE_STATUSES = ("completed", "rejected")

UNIT = CELL_SIZE // 2
CANVAS_SIZE = GRID_DIMENSION * 2 + 1


class DisplayManager:
    """Renders the status screens, order tables, and the ASCII map.

    The map is a 17x17 character canvas. Even rows and columns are streets
    ('#'). Odd-odd positions are cell centres ('.'), with 'S', 'C', and 'R'
    overlaying them. Each canvas position covers 50 units.

    Attributes:
        map_symbols: Mapping from element names to display characters.
    """

    def __init__(self):
        """Create the display manager with the default symbol map."""
        self.map_symbols = dict(MAP_SYMBOLS)

    @staticmethod
    def _index(value):
        """Convert a coordinate to a canvas index."""
        return min(max(int(value) // UNIT, 0), CANVAS_SIZE - 1)

    def _put(self, canvas, pos, symbol):
        """Place ``symbol`` on the canvas at position ``pos``."""
        canvas[self._index(pos[1])][self._index(pos[0])] = symbol

    def _draw_leg(self, canvas, p, q):
        """Mark the route on the canvas between points ``p`` and ``q``."""
        mark = self.map_symbols["route"]
        r1, c1 = self._index(p[1]), self._index(p[0])
        r2, c2 = self._index(q[1]), self._index(q[0])
        if r1 == r2:
            for c in range(min(c1, c2), max(c1, c2) + 1):
                canvas[r1][c] = mark
        elif c1 == c2:
            for r in range(min(r1, r2), max(r1, r2) + 1):
                canvas[r][c1] = mark
        else:
            canvas[r1][c1] = mark
            canvas[r2][c2] = mark

    def render_map(self, riders=(), orders=(), route=None):
        """Render the ASCII map.

        Args:
            riders: Riders to draw as 'R'.
            orders: Orders whose restaurant ('S') and customer ('C') points
                are drawn. Completed and rejected orders are skipped.
            route: Optional tuple ``(start, waypoints)``. The route is drawn
                as a connected line of '*' characters.

        Returns:
            Multi-line string containing the map and a legend.
        """
        streets = self.map_symbols["street"]
        empty = self.map_symbols["empty"]
        canvas = [[streets if (r % 2 == 0 or c % 2 == 0) else empty
                   for c in range(CANVAS_SIZE)]
                  for r in range(CANVAS_SIZE)]

        if route is not None:
            start, waypoints = route
            points = [tuple(start)] + [tuple(p) for p in waypoints]
            for p, q in zip(points, points[1:]):
                self._draw_leg(canvas, p, q)

        for order in orders:
            if order.status in INACTIVE_STATUSES:
                continue
            self._put(canvas, order.restaurant_pos, self.map_symbols["restaurant"])
            self._put(canvas, order.customer_pos, self.map_symbols["customer"])

        for rider in riders:
            self._put(canvas, rider.position, self.map_symbols["rider"])

        rows = ["".join(row) for row in canvas]
        legend = ("Legend: R=Rider S=Restaurant C=Customer "
                  ".=Empty #=Street *=Route")
        return "\n".join(rows + [legend])

    def render_status(self, system):
        """Render the system snapshot shown by the ``status`` command.

        Args:
            system: The SystemManager to describe.

        Returns:
            Multi-line status string.
        """
        riders = system.riders
        orders = system.order_manager.order_list
        lines = [
            "Funds: %d" % system.funds,
            "Simulated tick: %d" % system.current_tick,
            "Riders: %d" % len(riders),
        ]
        for rider in riders:
            lines.append(
                "  Rider #%-3d pos=(%d, %d) state=%s speed=%d special=%s "
                "orders=%s" % (
                    rider.rider_id, rider.x, rider.y, rider.state_name,
                    rider.speed, rider.special_case,
                    [o.id for o in rider.orders]))
        active = [o for o in orders if o.status not in INACTIVE_STATUSES]
        lines.append("Active orders: %d" % len(active))
        for order in active:
            lines.append("  Order #%-3d rider=%s status=%s" % (
                order.id, order.rider_id, order.status))
        return "\n".join(lines)

    def render_orders(self, orders):
        """Render a table of all orders.

        Args:
            orders: Iterable of Order objects.

        Returns:
            Multi-line table string.
        """
        orders = list(orders)
        if not orders:
            return "No orders yet."
        lines = [
            "ID   Start  Restaurant      Customer        Distance  Time  "
            "Rider  Status"
        ]
        for o in orders:
            time_taken = "-" if o.time_taken is None else str(o.time_taken)
            rider = "-" if o.rider_id is None else "#%d" % o.rider_id
            lines.append(
                "%-4d %-6d (%d,%d)%-8s (%d,%d)%-8s %-9d %-5s %-6s %s" % (
                    o.id, o.start_time, o.restaurant_x, o.restaurant_y, "",
                    o.customer_x, o.customer_y, "", o.distance, time_taken,
                    rider, o.status))
        return "\n".join(lines)

    def render_rider_log(self, riders):
        """Render every recorded status change of all riders, in time order.

        Args:
            riders: Iterable of Rider objects.

        Returns:
            Multi-line string with one line per event.
        """
        entries = []
        for rider in riders:
            entries.extend(rider.log)
        if not entries:
            return "No rider events recorded."
        entries.sort(key=lambda e: (e["time"], e["rider_id"]))
        lines = []
        for e in entries:
            order_text = "-" if e["order_id"] is None else str(e["order_id"])
            lines.append(
                "t=%-5d rider #%-3d %-20s pos=(%d, %d) order=%s" % (
                    e["time"], e["rider_id"], e["event"], e["x"], e["y"],
                    order_text))
        return "\n".join(lines)

    def render_assignment(self, order, rider, new_riders, waypoints, est_ticks):
        """Render the result of a successful ``start`` command.

        Args:
            order: The newly created Order.
            rider: The rider assigned to the order.
            new_riders: Riders recruited during this order (may be empty).
            waypoints: Planned route from the rider to restaurant and customer.
            est_ticks: Estimated number of ticks to complete the route.

        Returns:
            Multi-line string with the order summary and the route map.
        """
        rc = grid_cell(order.restaurant_x, order.restaurant_y)
        cc = grid_cell(order.customer_x, order.customer_y)
        lines = [
            "Order #%d accepted at tick %d." % (order.id, order.start_time),
            "Restaurant grid point: (%d, %d) cell (col %d, row %d)" % (
                order.restaurant_x, order.restaurant_y, rc[0], rc[1]),
            "Customer grid point: (%d, %d) cell (col %d, row %d)" % (
                order.customer_x, order.customer_y, cc[0], cc[1]),
        ]
        if new_riders:
            lines.append("New rider added: yes (%s)" % ", ".join(
                "#%d" % r.rider_id for r in new_riders))
        else:
            lines.append("New rider added: no")
        lines.append(
            "Assigned rider: #%d | speed %d units/tick | estimated time %d "
            "ticks (from current position)" % (
                rider.rider_id, rider.speed, est_ticks))
        lines.append("Route map:")
        lines.append(self.render_map(
            [rider], [order], route=(rider.position, waypoints)))
        return "\n".join(lines)
