"""Status displays and ASCII map visualisation."""

import config
from rider import STATE_NAMES

STATUS_LABELS = {
    "pending": "Pending",
    "assigned": "Assigned",
    "picking_up": "Picking up",
    "delivering": "Delivering",
    "completed": "Completed",
}


def rider_symbol(rider_id):
    """Return the single-letter map symbol for a rider.

    Args:
        rider_id: Rider identifier (1-based).

    Returns:
        A letter from A to Z.
    """
    return chr(ord("A") + (int(rider_id) - 1) % 26)


class DisplayManager:
    """Formats the system state and renders the command-line map.

    Attributes:
        system: The SystemManager whose state is displayed.
        symbol_map: Mapping from element names to map symbols.
        grid_size: Number of character cells per map side.
    """

    def __init__(self, system=None):
        """Create a display manager bound to a system.

        Args:
            system: SystemManager instance providing the data to display.
        """
        self.system = system
        self.grid_size = config.MAP_SIZE // config.MAP_STEP + 1
        self.symbol_map = {
            "rider": "A-Z",
            "restaurant": "R",
            "customer": "C",
            "intersection": "+",
            "street_horizontal": "-",
            "street_vertical": "|",
            "empty": ".",
            "route": "*",
        }

    def _cell(self, x, y):
        """Convert a map coordinate to a (row, col) character index.

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            Tuple ``(row, col)``; row 0 is the top of the map (y = 800).
        """
        size = self.grid_size
        col = min(size - 1, max(0, int(x) // config.MAP_STEP))
        row = min(size - 1,
                  max(0, (config.MAP_SIZE - int(y)) // config.MAP_STEP))
        return row, col

    def _draw_route(self, canvas, points):
        """Overlay a route on the map canvas.

        Args:
            canvas: 2D list of characters.
            points: Sequence of route points.
        """
        for start, end in zip(points, points[1:]):
            dx = end[0] - start[0]
            dy = end[1] - start[1]
            steps = max(1, (abs(dx) + abs(dy)) // config.MAP_STEP)
            for k in range(steps + 1):
                px = start[0] + dx * k // steps
                py = start[1] + dy * k // steps
                row, col = self._cell(px, py)
                canvas[row][col] = self.symbol_map["route"]
        if points:
            row, col = self._cell(*points[-1])
            canvas[row][col] = self.symbol_map["route"]

    def render_map(self, route=None):
        """Render the ASCII map with riders, orders, and an optional route.

        Args:
            route: Optional list of route points to highlight.

        Returns:
            Multi-line string containing the map and a legend.
        """
        size = self.grid_size
        canvas = []
        for row in range(size):
            line = []
            for col in range(size):
                if col % 2 == 0 and row % 2 == 0:
                    line.append(self.symbol_map["intersection"])
                elif col % 2 == 1 and row % 2 == 0:
                    line.append(self.symbol_map["street_horizontal"])
                elif col % 2 == 0 and row % 2 == 1:
                    line.append(self.symbol_map["street_vertical"])
                else:
                    line.append(self.symbol_map["empty"])
            canvas.append(line)

        if route:
            self._draw_route(canvas, route)

        if self.system is not None:
            for order in self.system.order_manager.active_orders():
                row, col = self._cell(*order.restaurant)
                canvas[row][col] = self.symbol_map["restaurant"]
                row, col = self._cell(*order.customer)
                canvas[row][col] = self.symbol_map["customer"]
            for rider in self.system.riders:
                row, col = self._cell(rider.x, rider.y)
                canvas[row][col] = rider_symbol(rider.rider_id)

        lines = []
        for row in range(size):
            label = ""
            if row % 2 == 0:
                label = f"{config.MAP_SIZE - row * config.MAP_STEP:>4} "
            else:
                label = "     "
            lines.append(label + "".join(canvas[row]))
        lines.append("")
        lines.append("Axes: x 0-800 left to right, y 0-800 bottom to top; "
                     "grid nodes every 100 units.")
        lines.append("Legend: A-Z rider | R restaurant | C customer | "
                     "+ intersection | - | | street | . empty block | "
                     "* route")
        return "\n".join(lines)

    def format_status(self):
        """Return a snapshot of funds, riders, and their orders.

        Returns:
            Multi-line status string.
        """
        system = self.system
        lines = [
            f"=== System Status (tick {system.current_tick}) ===",
            f"Funds: {system.funds}",
            f"Riders: {len(system.riders)}/{system.max_riders}",
            "",
        ]
        if not system.riders:
            lines.append("No riders on duty.")
        else:
            lines.append(f"{'ID':<5}{'Position':<14}{'Status':<14}"
                         f"{'Orders':<8}Order list")
            for rider in system.riders:
                pos = f"({rider.x}, {rider.y})"
                ids = ", ".join(str(o.id) for o in rider.orders) or "-"
                lines.append(f"{rider.rider_id:<5}{pos:<14}"
                             f"{rider.state_name:<14}"
                             f"{len(rider.orders):<8}{ids}")
        return "\n".join(lines)

    def format_orders(self):
        """Return a table of all orders with timing and assignment details.

        Returns:
            Multi-line string.
        """
        orders = self.system.order_manager.orders
        if not orders:
            return "No orders yet."
        lines = [
            f"{'ID':<5}{'Start':<7}{'Restaurant':<13}{'Customer':<13}"
            f"{'Dist':<7}{'Taken':<7}{'Rider':<7}Status",
        ]
        for order in orders:
            rider = order.rider_id if order.rider_id is not None else "-"
            taken = order.time_taken if order.time_taken is not None else "-"
            lines.append(
                f"{order.id:<5}{order.start_time:<7}"
                f"{str(order.restaurant):<13}{str(order.customer):<13}"
                f"{order.distance:<7}{str(taken):<7}{str(rider):<7}"
                f"{STATUS_LABELS.get(order.status, order.status)}")
        return "\n".join(lines)

    def format_riders(self):
        """Return the full status-change log for every rider.

        Returns:
            Multi-line string.
        """
        riders = self.system.riders
        if not riders:
            return "No riders on duty."
        lines = []
        for rider in riders:
            lines.append(
                f"Rider {rider.rider_id} [{rider.state_name}] at "
                f"({rider.x}, {rider.y}), speed {rider.speed}")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_text = (f"order {entry['order_id']}"
                              if entry["order_id"] is not None else "-")
                lines.append(
                    f"  t={entry['time']:<5}{entry['event']:<22}"
                    f"{order_text:<12}pos=({entry['x']}, {entry['y']}) "
                    f"state={STATE_NAMES.get(entry['state'], '?')}")
        return "\n".join(lines)

    def format_tick_events(self, events):
        """Describe the events produced during one tick.

        Args:
            events: List of event dictionaries.

        Returns:
            Multi-line string, or an empty string if there are no events.
        """
        lines = []
        for event in events:
            text = (f"  [t={event['time']}] rider {event['rider_id']}: "
                    f"{event['event']}")
            if event["order_id"] is not None:
                text += f" (order {event['order_id']})"
            if "fee" in event:
                text += f" +{event['fee']} funds"
            lines.append(text)
        return "\n".join(lines)

    def format_dispatch(self, result):
        """Describe the outcome of a ``start`` command with its route map.

        Args:
            result: Dictionary returned by SystemManager.dispatch_order.

        Returns:
            Multi-line string.
        """
        rx, ry = result["restaurant"]
        cx, cy = result["customer"]
        lines = [
            "Order accepted.",
            f"  Order ID:    {result['order_id']}",
            f"  Restaurant:  ({rx}, {ry})  grid node "
            f"({rx // config.CELL_SIZE}, {ry // config.CELL_SIZE})",
            f"  Customer:    ({cx}, {cy})  grid node "
            f"({cx // config.CELL_SIZE}, {cy // config.CELL_SIZE})",
            f"  Rider:       {result['rider_id']}"
            f"{' (newly recruited)' if result['new_rider'] else ''}",
            f"  Speed:       {result['speed']} units/tick",
            f"  Route:       {result['route_length']} units, "
            f"about {result['estimated_ticks']} ticks",
            "",
            "Route map (rider start -> restaurant -> customer):",
            self.render_map(route=result["route"]),
        ]
        return "\n".join(lines)
