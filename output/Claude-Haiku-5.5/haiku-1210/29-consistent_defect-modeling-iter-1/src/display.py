"""Status reports and ASCII map visualisation."""

from order_model import STATUS_COMPLETED
from rider import STATE_LABELS

MAP_UNIT = 50


class DisplayManager:
    """Renders system state as text for the command line."""

    def __init__(self, system, map_display_size=16):
        """Create a display bound to a system.

        Args:
            system: The :class:`SystemManager` to display.
            map_display_size: Side of the ASCII map in 50-unit steps (16).
        """
        self.system = system
        self.map_display_size = map_display_size

    def _put(self, canvas, x, y, symbol):
        """Place ``symbol`` on the canvas at the cell containing (x, y)."""
        size = len(canvas)
        col = min(max(int(x) // MAP_UNIT, 0), size - 1)
        row = min(max(int(y) // MAP_UNIT, 0), size - 1)
        canvas[row][col] = symbol

    def _draw_route(self, canvas, route):
        """Draw connected route segments as ``*`` characters."""
        for index in range(len(route) - 1):
            x1, y1 = route[index]
            x2, y2 = route[index + 1]
            dx, dy = x2 - x1, y2 - y1
            steps = max(abs(dx), abs(dy))
            if steps == 0:
                self._put(canvas, x1, y1, "*")
                continue
            for k in range(0, steps + 1, 10):
                self._put(canvas, x1 + dx * k // steps,
                          y1 + dy * k // steps, "*")
            self._put(canvas, x2, y2, "*")
        if route:
            self._put(canvas, route[-1][0], route[-1][1], "*")

    def render_map(self, route=None):
        """Render the 17x17 character map of streets, orders and riders.

        Symbols: ``R`` rider, ``S`` restaurant, ``C`` customer, ``#`` street,
        ``.`` empty block, ``*`` route line.

        Args:
            route: Optional list of ``(x, y)`` points to draw.

        Returns:
            Multi-line string containing the map and legend.
        """
        size = self.map_display_size + 1
        canvas = [["#" if (row % 2 == 0 or col % 2 == 0) else "."
                   for col in range(size)] for row in range(size)]
        if route:
            self._draw_route(canvas, route)
        for order in self.system.order_manager.orders:
            if order.status == STATUS_COMPLETED:
                continue
            self._put(canvas, order.restaurant_x, order.restaurant_y, "S")
            self._put(canvas, order.customer_x, order.customer_y, "C")
        for rider in self.system.riders:
            self._put(canvas, rider.x, rider.y, "R")
        lines = ["".join(row) for row in canvas]
        lines.append("Legend: R=rider S=restaurant C=customer "
                     "#=street .=empty *=route")
        return "\n".join(lines)

    def status_report(self):
        """Return the system snapshot: funds, riders and their orders."""
        system = self.system
        lines = [
            f"=== System Status (t={system.current_time}) ===",
            f"Funds: {system.funds}",
            f"Riders: {len(system.riders)}",
            f"Pending orders: {system.order_manager.pending_count()}",
        ]
        for rider in system.riders:
            active = rider.active_orders()
            lines.append(
                f"  Rider #{rider.rider_id}: location=({rider.x}, {rider.y}) "
                f"status={STATE_LABELS.get(rider.state, 'unknown')} "
                f"orders={len(rider.orders)} (active {len(active)})")
            for order in rider.orders:
                lines.append(
                    f"      Order #{order.id} [{order.status}] "
                    f"restaurant=({order.restaurant_x}, {order.restaurant_y}) "
                    f"customer=({order.customer_x}, {order.customer_y})")
        return "\n".join(lines)

    def orders_report(self):
        """Return a table of all orders with timing and distance data."""
        orders = self.system.order_manager.orders
        if not orders:
            return "No orders yet."
        lines = ["=== Orders ==="]
        for order in orders:
            taken = "-" if order.time_taken is None else str(order.time_taken)
            rider = "-" if order.rider_id is None else f"#{order.rider_id}"
            lines.append(
                f"Order #{order.id}: start=t{order.start_time} "
                f"restaurant=({order.restaurant_x}, {order.restaurant_y}) "
                f"customer=({order.customer_x}, {order.customer_y}) "
                f"distance={order.distance:.0f} time_taken={taken} "
                f"rider={rider} status={order.status}")
        return "\n".join(lines)

    def rider_log_report(self):
        """Return every recorded status change for all riders."""
        riders = self.system.riders
        if not riders:
            return "No riders yet."
        lines = ["=== Rider Event Log ==="]
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                label = STATE_LABELS.get(entry["state"], "unknown")
                lines.append(
                    f"  t={entry['time']:>4} event={entry['event']:<22} "
                    f"order={order:<5} location=({entry['x']}, {entry['y']}) "
                    f"state={label}")
        return "\n".join(lines)
