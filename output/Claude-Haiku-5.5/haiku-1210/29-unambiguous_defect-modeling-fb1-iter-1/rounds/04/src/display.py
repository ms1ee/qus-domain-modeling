"""Status display and ASCII map rendering."""

import math

import config
from rider import STATE_NAMES


class DisplayManager:
    """Builds text output for the command-line interface.

    Symbols are stored as attributes so that they can be changed without
    touching rendering code.
    """

    def __init__(self):
        self.symbol_rider = config.SYMBOL_RIDER
        self.symbol_restaurant = config.SYMBOL_RESTAURANT
        self.symbol_customer = config.SYMBOL_CUSTOMER
        self.symbol_street = config.SYMBOL_STREET_H
        self.symbol_empty = config.SYMBOL_EMPTY

    def _road_symbol(self, x, y):
        """Return the base map symbol for a lattice point."""
        cell = config.CELL_SIZE
        if x % cell == 0 and y % cell == 0:
            return config.SYMBOL_INTERSECTION
        if y % cell == 0:
            return config.SYMBOL_STREET_H
        if x % cell == 0:
            return config.SYMBOL_STREET_V
        return self.symbol_empty

    def render_map(self, riders, orders, route=None):
        """Render the 8x8 cell map as ASCII art.

        Args:
            riders: Riders to draw as the rider symbol.
            orders: Orders whose restaurants and customers are drawn.
            route: Optional list of ``(x, y)`` points drawn as a route.

        Returns:
            str: Multi-line map with axis labels and a legend.
        """
        step = config.POINT_STEP
        size = config.MAP_SIZE // step + 1
        canvas = [[self._road_symbol(c * step, r * step) for c in range(size)]
                  for r in range(size)]
        for x, y in route or []:
            canvas[y // step][x // step] = config.SYMBOL_ROUTE
        for order in orders:
            if order.status == "completed":
                continue
            rx, ry = order.res_pos
            cx, cy = order.cus_pos
            canvas[ry // step][rx // step] = self.symbol_restaurant
            canvas[cy // step][cx // step] = self.symbol_customer
        for rider in riders:
            canvas[rider.y // step][rider.x // step] = self.symbol_rider

        lines = []
        x_labels = " ".join(str(c * step // config.CELL_SIZE) if c % 2 == 0 else " "
                            for c in range(size))
        lines.append("    " + x_labels)
        for r in reversed(range(size)):
            label = f"{r * step:>3} " if r % 2 == 0 else "    "
            lines.append(label + " ".join(canvas[r]))
        lines.append("")
        lines.append(
            f"Legend: {self.symbol_rider}=rider {self.symbol_restaurant}=restaurant "
            f"{self.symbol_customer}=customer {config.SYMBOL_ROUTE}=route "
            f"{config.SYMBOL_INTERSECTION}=intersection "
            f"{config.SYMBOL_STREET_H}/{config.SYMBOL_STREET_V}=street "
            f"(axes in hundreds; grid 8x8, cell {config.CELL_SIZE})")
        return "\n".join(lines)

    def render_status(self, tick, funds, riders):
        """Render the system snapshot shown by the ``status`` command.

        Args:
            tick: Current simulation tick.
            funds: Current fund balance.
            riders: List of riders.

        Returns:
            str: Formatted status text.
        """
        lines = [
            f"=== System status (tick {tick}) ===",
            f"Funds: {funds}",
            f"Riders: {len(riders)}",
        ]
        if not riders:
            lines.append("  (no riders recruited yet)")
        for rider in riders:
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id}: position ({rider.x}, {rider.y}), "
                f"state {STATE_NAMES.get(rider.state, 'unknown')}, "
                f"speed {rider.speed}, orders {len(rider.orders)} {order_ids}")
        return "\n".join(lines)

    def render_orders(self, orders):
        """Render the table of all orders.

        Args:
            orders: Iterable of :class:`order_model.Order`.

        Returns:
            str: Formatted table.
        """
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Distance':>9} {'Time':>6} {'Rider':>6} {'Status':<12}")
        lines = ["=== Orders ===", header, "-" * len(header)]
        orders = list(orders)
        if not orders:
            lines.append("  (no orders yet)")
        for order in orders:
            rider = f"#{order.rider_id}" if order.rider_id is not None else "-"
            time_taken = str(order.time_taken) if order.status == "completed" else "-"
            lines.append(
                f"{order.id:>4} {order.start_time:>6} "
                f"{str(order.res_pos):>12} {str(order.cus_pos):>12} "
                f"{order.distance:>9.0f} {time_taken:>6} {rider:>6} {order.status:<12}")
        return "\n".join(lines)

    def render_rider_logs(self, riders):
        """Render all status-change records for all riders, sorted by tick.

        Args:
            riders: List of riders.

        Returns:
            str: Formatted log text.
        """
        entries = []
        for rider in riders:
            entries.extend(rider.log)
        entries.sort(key=lambda e: (e["tick"], e["rider_id"]))
        lines = ["=== Rider status change log ==="]
        if not entries:
            lines.append("  (no status changes recorded)")
        for entry in entries:
            lines.append(self.render_event(entry))
        return "\n".join(lines)

    def render_event(self, entry):
        """Format one status-change entry as a single line.

        Args:
            entry: Dictionary produced by :meth:`rider.Rider._record`.

        Returns:
            str: Formatted line.
        """
        order_id = entry.get("order_id")
        order_text = f"#{order_id}" if order_id is not None else "-"
        return (f"tick {entry['tick']:>4} | rider #{entry['rider_id']:<3} | "
                f"{entry['event']:<20} | order {order_text:<5} | "
                f"pos ({entry['x']}, {entry['y']})")

    def render_route_plan(self, rider, order, waypoints, distance):
        """Render the planned route for a newly started order.

        Args:
            rider: The assigned rider.
            order: The new order.
            waypoints: Planned waypoints ``(x, y, tag)``.
            distance: Total route length in units.

        Returns:
            str: Route summary followed by the map.
        """
        speed = rider.speed
        eta = math.ceil(distance / speed) if speed > 0 and distance > 0 else 0
        points = [(x, y) for x, y, _ in waypoints]
        lines = [
            f"Route plan for order #{order.id} (rider #{rider.rider_id}, "
            f"speed {speed} units/tick)",
            f"Distance: {distance:.0f} units, estimated time: {eta} tick(s)",
            self.render_map([rider], [order], route=[rider.position] + points),
        ]
        return "\n".join(lines)
