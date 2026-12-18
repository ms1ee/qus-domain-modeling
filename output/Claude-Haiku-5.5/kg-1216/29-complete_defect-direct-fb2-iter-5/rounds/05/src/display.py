"""Text rendering: ASCII map, status, order table and rider logs."""

import config


class DisplayManager:
    """Formats simulator information for the command line.

    The ASCII map has 2*GRID_SIZE+1 characters per side. Even indices are
    street lines ('#'), odd indices are grid cells ('.' unless occupied).
    The origin is the top-left corner and y grows downwards.

    Symbols: 'R' rider, 'S' restaurant, 'C' customer, '.' empty cell,
    '#' street, '*' planned route.
    """

    RIDER = "R"
    RESTAURANT = "S"
    CUSTOMER = "C"
    EMPTY = "."
    STREET = "#"
    ROUTE = "*"

    def __init__(self):
        """Create the display manager."""
        self.size = 2 * config.GRID_SIZE + 1

    @staticmethod
    def to_index(value):
        """Convert a map coordinate into a map character index.

        Cell centres map to odd indices, street lines to even indices.

        Args:
            value: Map coordinate (0-800).

        Returns:
            Integer index in 0..2*GRID_SIZE.
        """
        index = value * 2 // config.CELL_SIZE
        return min(max(index, 0), 2 * config.GRID_SIZE)

    def _draw_segment(self, canvas, c0, r0, c1, r1):
        """Mark an axis-aligned route segment on the canvas."""
        col, row = c0, r0
        self._mark_route(canvas, col, row)
        while (col, row) != (c1, r1):
            if col < c1:
                col += 1
            elif col > c1:
                col -= 1
            elif row < r1:
                row += 1
            elif row > r1:
                row -= 1
            self._mark_route(canvas, col, row)

    def _mark_route(self, canvas, col, row):
        if canvas[row][col] in (self.STREET, self.EMPTY):
            canvas[row][col] = self.ROUTE

    def render_map(self, riders=(), orders=(), route=None):
        """Render the ASCII map.

        Args:
            riders: Iterable of riders to show as 'R'.
            orders: Iterable of orders; non-completed restaurants ('S') and
                customers ('C') are shown.
            route: Optional list of (x, y) points forming a polyline.

        Returns:
            Multi-line string containing the map and a legend.
        """
        n = self.size
        canvas = [
            [self.STREET if (r % 2 == 0 or c % 2 == 0) else self.EMPTY for c in range(n)]
            for r in range(n)
        ]
        if route and len(route) > 1:
            points = [(self.to_index(x), self.to_index(y)) for x, y in route]
            for (c0, r0), (c1, r1) in zip(points, points[1:]):
                self._draw_segment(canvas, c0, r0, c1, r1)
        for order in orders:
            if getattr(order, "status", "") == "completed":
                continue
            rx, ry = order.res_pos
            cx, cy = order.cus_pos
            canvas[self.to_index(ry)][self.to_index(rx)] = self.RESTAURANT
            canvas[self.to_index(cy)][self.to_index(cx)] = self.CUSTOMER
        for rider in riders:
            canvas[self.to_index(rider.y)][self.to_index(rider.x)] = self.RIDER
        lines = [" ".join(row) for row in canvas]
        lines.append("Legend: R=rider S=restaurant C=customer .=empty #=street *=route")
        lines.append("Origin top-left; cell (col,row) centre = (col*100+50, row*100+50)")
        return "\n".join(lines)

    def format_status(self, funds, tick, riders, pending_count):
        """Format the system snapshot.

        Args:
            funds: Current fund balance.
            tick: Current simulated tick.
            riders: List of riders.
            pending_count: Number of orders waiting for a rider.

        Returns:
            Multi-line string.
        """
        lines = [
            f"Simulated tick : {tick}",
            f"System funds   : {funds}",
            f"Rider count    : {len(riders)}",
            f"Pending orders : {pending_count}",
        ]
        for rider in riders:
            label = rider.STATE_NAMES.get(rider.state, "unknown")
            order_ids = [order.id for order in rider.orders]
            lines.append(
                f"  R{rider.rider_id}: {label:<10} pos=({rider.x},{rider.y}) "
                f"speed={rider.speed} orders={order_ids}"
            )
        return "\n".join(lines)

    def format_orders(self, orders):
        """Format a table of orders.

        Args:
            orders: Iterable of Order objects.

        Returns:
            Multi-line string.
        """
        orders = list(orders)
        if not orders:
            return "No orders recorded."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Dist':>5} {'Time':>5} {'Rider':>6} {'Status':>11}")
        lines = [header, "-" * len(header)]
        for order in orders:
            rider = f"R{order.rider_id}" if order.rider_id is not None else "-"
            time_taken = order.time_taken if order.time_taken is not None else "-"
            lines.append(
                f"{order.id:>4} {order.start_time:>6} "
                f"{str(order.res_pos):>12} {str(order.cus_pos):>12} "
                f"{order.distance:>5} {str(time_taken):>5} {rider:>6} {order.status:>11}"
            )
        return "\n".join(lines)

    def format_rider_logs(self, riders):
        """Format the status-change history of every rider.

        Args:
            riders: Iterable of Rider objects.

        Returns:
            Multi-line string.
        """
        riders = list(riders)
        if not riders:
            return "No riders available."
        lines = []
        for rider in riders:
            lines.append(f"R{rider.rider_id} ({len(rider.log)} events):")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_text = entry["order_id"] if entry["order_id"] is not None else "-"
                lines.append(
                    f"  [t={entry['time']:>4}] {entry['event']:<22} "
                    f"order={order_text} at ({entry['x']},{entry['y']})"
                )
        return "\n".join(lines)

    def format_assignment(self, rider, order, route_points, eta, queued_ahead):
        """Format the result of assigning an order.

        Args:
            rider: Assigned Rider.
            order: Created Order.
            route_points: Route waypoints from the rider's current position.
            eta: Estimated number of ticks to completion.
            queued_ahead: Number of orders the rider already had before this one.

        Returns:
            Multi-line string including the route map.
        """
        rx, ry = order.raw_restaurant
        cx, cy = order.raw_customer
        lines = [
            f"Order #{order.id} assigned to rider R{rider.rider_id}",
            f"  Restaurant: input ({rx},{ry}) -> grid cell "
            f"({order.res_pos[0] // config.CELL_SIZE},{order.res_pos[1] // config.CELL_SIZE}) "
            f"centre {order.res_pos}",
            f"  Customer  : input ({cx},{cy}) -> grid cell "
            f"({order.cus_pos[0] // config.CELL_SIZE},{order.cus_pos[1] // config.CELL_SIZE}) "
            f"centre {order.cus_pos}",
            f"  Rider speed: {rider.speed} units/tick",
            f"  Estimated time: about {eta} ticks",
        ]
        if queued_ahead:
            lines.append(f"  Note: rider already had {queued_ahead} order(s) queued")
        lines.append("Route map (rider -> restaurant -> customer):")
        lines.append(self.render_map(riders=[rider], orders=[order],
                                     route=[rider.position] + list(route_points)))
        return "\n".join(lines)
