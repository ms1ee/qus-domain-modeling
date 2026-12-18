"""Display manager: status reports and ASCII map rendering."""

from order_model import STATUS_COMPLETED


class DisplayManager:
    """Produce text reports and an ASCII street map.

    The map is drawn with one character per 50 map units. Intersections
    (multiples of 100) sit on even rows and columns and are drawn as '.'.
    Street segments are drawn as '#'. Routes are drawn as '*'. Restaurants
    are 'S', customers 'C' and riders 'R'.

    Attributes:
        map_size (int): Map size in units (800).
        cell_size (int): Grid cell size in units (100).
    """

    def __init__(self, map_size=800, cell_size=100):
        """Create a display manager.

        Args:
            map_size (int): Map size in units.
            cell_size (int): Grid cell size in units.
        """
        self.map_size = map_size
        self.cell_size = cell_size
        self.half = cell_size // 2
        self.char_size = map_size // self.half + 1

    def _to_char(self, x, y):
        """Convert map coordinates to ``(row, col)`` character indices."""
        col = min(max(int(x) // self.half, 0), self.char_size - 1)
        row = min(max(int(y) // self.half, 0), self.char_size - 1)
        return row, col

    def _line_cells(self, a, b):
        """Yield character cells covered by an axis-aligned segment a->b."""
        r1, c1 = self._to_char(*a)
        r2, c2 = self._to_char(*b)
        if r1 == r2:
            for c in range(min(c1, c2), max(c1, c2) + 1):
                yield r1, c
        elif c1 == c2:
            for r in range(min(r1, r2), max(r1, r2) + 1):
                yield r, c1
        else:
            yield r1, c1
            yield r2, c2

    def render_map(self, system, route=None):
        """Render the map with riders, orders and an optional route.

        Args:
            system (SystemManager): Source of riders and orders.
            route (list[tuple] | None): Points of a route to highlight.

        Returns:
            str: Multi-line ASCII map with legend.
        """
        size = self.char_size
        canvas = []
        for r in range(size):
            row = []
            for c in range(size):
                if r % 2 == 0 and c % 2 == 0:
                    row.append(".")
                elif r % 2 == 0 or c % 2 == 0:
                    row.append("#")
                else:
                    row.append(" ")
            canvas.append(row)

        if route and len(route) > 1:
            for a, b in zip(route, route[1:]):
                for r, c in self._line_cells(a, b):
                    canvas[r][c] = "*"

        for order in system.order_manager.orders:
            if order.status == STATUS_COMPLETED:
                continue
            r, c = self._to_char(order.restaurant_x, order.restaurant_y)
            canvas[r][c] = "S"
            r, c = self._to_char(order.customer_x, order.customer_y)
            canvas[r][c] = "C"

        for rider in system.riders:
            r, c = self._to_char(rider.x, rider.y)
            canvas[r][c] = "R"

        lines = ["".join(row) for row in canvas]
        legend = (
            "Legend: R=rider S=restaurant C=customer .=intersection "
            "#=street *=route"
        )
        scale = "Scale: 1 char = 50 units; row 0 is y=0 (top), col 0 is x=0."
        return "\n".join(lines + [legend, scale])

    def render_route(self, system, rider, order):
        """Describe the route of ``rider`` for ``order`` with map and timing.

        Args:
            system (SystemManager): The system (for the map).
            rider (Rider): The assigned rider.
            order (Order): The newly assigned order.

        Returns:
            str: Route summary followed by the highlighted map.
        """
        route = rider.planned_route(order)
        ticks = rider.estimate_ticks(order)
        header = [
            f"Route for rider {rider.rider_id}:",
            f"  speed: {rider.speed} units/tick",
            f"  active orders: {rider.assigned_count()}",
            f"  estimated time: {ticks} tick(s)",
            f"  waypoints: {' -> '.join(f'({x},{y})' for x, y in route)}",
            f"  special case: {'yes' if rider.special_case else 'no'}",
        ]
        return "\n".join(header) + "\n" + self.render_map(system, route)

    def show_status(self, system):
        """Return a snapshot of funds, riders and their orders.

        Args:
            system (SystemManager): The system to report on.

        Returns:
            str: Formatted status text.
        """
        lines = [
            f"=== Status at tick {system.current_tick} ===",
            f"System funds: {system.funds}",
            f"Riders: {len(system.riders)}",
            f"Pending orders: {len(system.order_manager.pending_orders())}",
        ]
        for rider in system.riders:
            lines.append(
                f"- Rider {rider.rider_id}: position=({rider.x},{rider.y}) "
                f"status={rider.state_name} active_orders={rider.assigned_count()} "
                f"total_orders={len(rider.orders)}"
            )
            for order in rider.orders:
                lines.append(f"    order #{order.id}: {order.status}")
        return "\n".join(lines)

    def show_orders(self, orders):
        """Return a table of all orders with timing and assignment details.

        Args:
            orders (list[Order]): Orders to display.

        Returns:
            str: Formatted text.
        """
        if not orders:
            return "No orders yet."
        lines = []
        for o in orders:
            rider = o.rider_id if o.rider_id is not None else "-"
            lines.append(
                f"Order #{o.id}: start_tick={o.start_time} "
                f"restaurant=({o.restaurant_x},{o.restaurant_y}) "
                f"customer=({o.customer_x},{o.customer_y}) "
                f"distance={o.distance:.1f} time_taken={o.time_taken} "
                f"efficiency={o.efficiency} rider={rider} status={o.status}"
            )
        return "\n".join(lines)

    def show_rider_history(self, riders):
        """Return every logged status change for all riders.

        Args:
            riders (list[Rider]): Riders whose logs should be shown.

        Returns:
            str: Formatted history, ordered by rider then time.
        """
        if not riders:
            return "No riders yet."
        lines = []
        for rider in riders:
            lines.append(f"Rider {rider.rider_id} history:")
            for entry in rider.log:
                order = entry["order_id"] if entry["order_id"] is not None else "-"
                lines.append(
                    f"  tick={entry['tick']} event={entry['event']} "
                    f"order={order} pos=({entry['x']},{entry['y']}) "
                    f"state={entry['state']}"
                )
        return "\n".join(lines)
