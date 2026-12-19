"""Text rendering for the command-line interface."""

from order_model import STATUS_COMPLETED
from path_planner import GRID_SIZE, PathPlanner
from rider import STATE_NAMES


class DisplayManager:
    """Builds the ASCII map and textual reports.

    Attributes:
        planner: PathPlanner providing the grid description.
        symbol_map: Mapping of element names to display characters.
    """

    def __init__(self, planner=None):
        """Create a display manager.

        Args:
            planner: Optional PathPlanner; a default one is created otherwise.
        """
        self.planner = planner or PathPlanner()
        self.symbol_map = {
            "rider": "R",
            "restaurant": "S",
            "customer": "C",
            "empty": ".",
            "street": "#",
        }

    def render_map(self, riders, orders=(), route_cells=None):
        """Render the 8x8 ASCII map.

        Priority when several elements share a cell: rider, restaurant,
        customer, street, empty.

        Args:
            riders: Iterable of Rider objects.
            orders: Iterable of Order objects; completed ones are ignored.
            route_cells: Optional set of ``(col, row)`` cells drawn as streets.

        Returns:
            Multi-line string.
        """
        gm = self.planner.grid_map
        grid = [[self.symbol_map["empty"]] * gm.width for _ in range(gm.height)]
        for col, row in (route_cells or ()):
            grid[row][col] = self.symbol_map["street"]
        for order in orders:
            if order.status == STATUS_COMPLETED:
                continue
            col, row = gm.cell_of(order.restaurant_x, order.restaurant_y)
            grid[row][col] = self.symbol_map["restaurant"]
            col, row = gm.cell_of(order.customer_x, order.customer_y)
            grid[row][col] = self.symbol_map["customer"]
        for rider in riders:
            col, row = gm.cell_of(rider.x, rider.y)
            grid[row][col] = self.symbol_map["rider"]
        header = "    " + " ".join(str(c) for c in range(gm.width))
        lines = ["Map (column = x // 100, row = y // 100)", header]
        for row in range(gm.height):
            lines.append(f"{row:>3} " + " ".join(grid[row]))
        lines.append("Legend: R rider  S restaurant  C customer  "
                     "# street  . empty")
        return "\n".join(lines)

    def render_status(self, system):
        """Render funds, tick, and rider summary.

        Args:
            system: SystemManager instance.

        Returns:
            Multi-line string.
        """
        pending = len(system.order_manager.pending)
        lines = [
            f"Funds: {system.funds}",
            f"Tick: {system.tick_count}",
            f"Riders: {len(system.riders)}",
            f"Pending orders: {pending}",
        ]
        if not system.riders:
            lines.append("No riders yet.")
        for rider in system.riders:
            order_ids = [order.id for order in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id}: {STATE_NAMES.get(rider.state, '?')}"
                f" at ({rider.x}, {rider.y}), speed {rider.speed},"
                f" orders {order_ids}")
        return "\n".join(lines)

    def render_orders(self, orders):
        """Render a table of all orders.

        Args:
            orders: Iterable of Order objects.

        Returns:
            Multi-line string.
        """
        orders = list(orders)
        if not orders:
            return "No orders yet."
        lines = [
            "ID   Start  Restaurant    Customer      Distance  Taken  Rider  Status"
        ]
        for o in orders:
            taken = "-" if o.time_taken is None else str(o.time_taken)
            rider = "-" if o.rider_id is None else f"#{o.rider_id}"
            lines.append(
                f"{o.id:<4} {o.start_time:<6} "
                f"({o.restaurant_x:>3},{o.restaurant_y:>3})   "
                f"({o.customer_x:>3},{o.customer_y:>3})   "
                f"{o.distance:<9} {taken:<6} {rider:<6} {o.status}")
        return "\n".join(lines)

    def render_rider_logs(self, riders):
        """Render the status-change history for every rider.

        Args:
            riders: Iterable of Rider objects.

        Returns:
            Multi-line string.
        """
        riders = list(riders)
        if not riders:
            return "No riders yet."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} log:")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"  tick {entry['tick']:>4} | {entry['event']:<20} | "
                    f"order {order:<5} | pos ({entry['x']}, {entry['y']}) | "
                    f"{STATE_NAMES.get(entry['state'], '?')}")
        return "\n".join(lines)

    def render_route(self, rider, points, distance, eta_ticks):
        """Render the route summary for an assigned rider.

        Args:
            rider: Assigned Rider.
            points: Waypoints as returned by PathPlanner.plan_order_route.
            distance: Total route length in coordinate units.
            eta_ticks: Estimated number of ticks to finish the route.

        Returns:
            Multi-line string.
        """
        waypoints = " -> ".join(f"({x},{y})" for x, y, _ in points)
        return "\n".join([
            f"Assigned rider: #{rider.rider_id} at ({rider.x}, {rider.y})",
            f"Speed: {rider.speed} units/tick",
            f"Route distance: {distance} units",
            f"Estimated time: {eta_ticks} ticks",
            f"Route: {waypoints}",
        ])

    @staticmethod
    def grid_size():
        """Return the number of cells per side of the map."""
        return GRID_SIZE
