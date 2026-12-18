"""Text rendering: status reports, order and rider logs, and the ASCII map."""

from globalvar import get_value
from path_planner import MAP_SIZE, is_street
from rider import STATE_NAMES

MAP_STEP = 50
MAP_CELLS = MAP_SIZE // MAP_STEP + 1  # 17 characters per axis


def _cell(value):
    """Map a coordinate to a map column/row index (rounded to nearest step)."""
    index = (int(value) + MAP_STEP // 2) // MAP_STEP
    return min(max(index, 0), MAP_CELLS - 1)


class DisplayManager:
    """Builds all textual output for the command-line interface."""

    def render_map(self, orders=None, riders=None, route=None):
        """Render the ASCII map of streets, riders, and orders.

        Symbols: 'R' rider, 'S' restaurant, 'C' customer, '*' planned route,
        '#' street, '.' empty space.

        Args:
            orders: Orders to show; defaults to all non-completed orders.
            riders: Riders to show; defaults to the global rider list.
            route: Optional list of points to draw as '*'.

        Returns:
            Multi-line string containing the map, axis labels and legend.
        """
        if riders is None:
            riders = get_value("riders", []) or []
        if orders is None:
            orders = [o for o in (get_value("orders", []) or []) if o.status != "completed"]

        grid = [
            ["#" if is_street(col * MAP_STEP, row * MAP_STEP) else "." for col in range(MAP_CELLS)]
            for row in range(MAP_CELLS)
        ]

        if route:
            for x, y in route:
                grid[_cell(y)][_cell(x)] = "*"
        for order in orders:
            rx, ry = order.restaurant
            cx, cy = order.customer
            grid[_cell(ry)][_cell(rx)] = "S"
            grid[_cell(cy)][_cell(cx)] = "C"
        for rider in riders:
            grid[_cell(rider.y)][_cell(rider.x)] = "R"

        lines = []
        header = "     " + "".join(
            (str(col * MAP_STEP // 100) if (col * MAP_STEP) % 100 == 0 else " ") + " "
            for col in range(MAP_CELLS)
        )
        lines.append("Map (axis labels in hundreds of units)")
        lines.append(header.rstrip())
        for row in range(MAP_CELLS):
            label = f"{row * MAP_STEP:>4}" if (row * MAP_STEP) % 100 == 0 else "    "
            lines.append(label + " " + "".join(symbol + " " for symbol in grid[row]).rstrip())
        lines.append("Legend: R rider  S restaurant  C customer  * route  # street  . empty")
        return "\n".join(lines)

    def format_status(self, funds, riders, pending_count=0):
        """Return a snapshot of funds, riders and their orders.

        Args:
            funds: Current system funds.
            riders: List of Rider objects.
            pending_count: Number of orders waiting for a rider.

        Returns:
            Multi-line status string.
        """
        lines = [
            "=== System Status ===",
            f"System funds   : {funds}",
            f"Rider count    : {len(riders)}",
            f"Pending orders : {pending_count}",
        ]
        if not riders:
            lines.append("No riders on duty.")
        for rider in riders:
            active = rider.active_orders()
            order_ids = ", ".join(f"#{o.id}" for o in active) or "-"
            lines.append(
                f"Rider {rider.rider_id:>3} | pos ({rider.x:>3},{rider.y:>3}) | "
                f"{STATE_NAMES.get(rider.state, 'unknown'):<11} | "
                f"active orders: {len(active)} [{order_ids}] | total: {len(rider.orders)}"
            )
        return "\n".join(lines)

    def format_orders(self, orders):
        """Return a table with the details of all orders.

        Args:
            orders: Iterable of Order objects.

        Returns:
            Multi-line table string.
        """
        orders = list(orders)
        if not orders:
            return "No orders recorded."
        lines = [
            "ID   Start  Restaurant   Customer     Dist  Time  Eff(u/t)  Rider  Status",
        ]
        for order in orders:
            time_taken = "-" if order.time_taken is None else str(order.time_taken)
            efficiency = "-" if order.efficiency is None else f"{order.efficiency:.2f}"
            rider = "-" if order.rider_id is None else f"R{order.rider_id}"
            lines.append(
                f"#{order.id:<3} {order.start_time:>5}  "
                f"{str(order.restaurant):<11}  {str(order.customer):<11}  "
                f"{order.distance:>4}  {time_taken:>4}  {efficiency:>8}  "
                f"{rider:<5}  {order.status}"
            )
        return "\n".join(lines)

    def format_rider_logs(self, riders):
        """Return the status-change history of every rider.

        Args:
            riders: Iterable of Rider objects.

        Returns:
            Multi-line string.
        """
        riders = list(riders)
        if not riders:
            return "No riders on duty."
        lines = []
        for rider in riders:
            lines.append(f"Rider {rider.rider_id} history:")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"  t={entry['time']:>5}  {entry['event']:<22} order={order:<6} "
                    f"pos=({entry['x']},{entry['y']})"
                )
        return "\n".join(lines)

    def format_events(self, events):
        """Return human readable lines for ``(rider_id, entry)`` tuples.

        Args:
            events: Iterable of ``(rider_id, log_entry)`` tuples.

        Returns:
            Multi-line string, or an empty string when there are no events.
        """
        lines = []
        for rider_id, entry in events:
            order = "" if entry["order_id"] is None else f" order #{entry['order_id']}"
            lines.append(
                f"  t={entry['time']} rider {rider_id}: {entry['event']}{order} "
                f"at ({entry['x']},{entry['y']})"
            )
        return "\n".join(lines)

    def format_route(self, rider, route, speed, eta):
        """Return a summary of an assigned rider's planned route.

        Args:
            rider: Assigned Rider.
            route: List of route points.
            speed: Rider speed in units per tick.
            eta: Estimated ticks to finish the route.

        Returns:
            Multi-line summary string.
        """
        return "\n".join(
            [
                f"Assigned rider: R{rider.rider_id} at ({rider.x},{rider.y})",
                f"Speed: {speed} units/tick",
                f"Route length: {len(route)} units",
                f"Estimated time: {eta} ticks",
            ]
        )
