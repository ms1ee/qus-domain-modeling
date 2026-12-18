"""Status display and ASCII map rendering."""

from grid_map import GridMap
from order_model import STATUS_COMPLETED
from rider import STATE_NAMES


class DisplayManager:
    """Builds textual views of the system state.

    Attributes:
        system: The ``SystemManager`` being displayed.
        grid: Grid geometry used for rendering.
        map_symbols: Mapping of map element names to their characters.
    """

    def __init__(self, system) -> None:
        """Create a display manager for the given system.

        Args:
            system: The ``SystemManager`` to display.
        """
        self.system = system
        self.grid = GridMap()
        self.map_symbols = {
            "rider": "R",
            "restaurant": "S",
            "customer": "C",
            "empty": ".",
            "street": "#",
        }

    def render_map(self, route=None) -> str:
        """Render the 8x8 ASCII map.

        Symbols: R rider, S restaurant, C customer, # street/route,
        . empty. Layers are drawn in order (route, locations, riders) so
        riders are always visible.

        Args:
            route: Optional list of ``(x, y)`` points to draw as a route.

        Returns:
            Multi-line string containing the map and a legend.
        """
        n = self.grid.grid_dimension
        canvas = [[self.map_symbols["empty"]] * n for _ in range(n)]

        def put(x: int, y: int, symbol: str) -> None:
            col, row = self.grid.cell_of(x, y)
            canvas[n - 1 - row][col] = symbol

        for x, y in route or []:
            put(x, y, self.map_symbols["street"])
        for order in self.system.order_manager.orders:
            if order.status == STATUS_COMPLETED:
                continue
            put(order.restaurant[0], order.restaurant[1], self.map_symbols["restaurant"])
            put(order.customer[0], order.customer[1], self.map_symbols["customer"])
        for rider in self.system.riders:
            put(rider.x, rider.y, self.map_symbols["rider"])

        lines = ["    " + " ".join(str(c) for c in range(n))]
        for index, row in enumerate(canvas):
            y_index = n - 1 - index
            lines.append(f"{y_index:>3} " + " ".join(row))
        lines.append("Legend: R=Rider S=Restaurant C=Customer #=Street/route .=Empty")
        lines.append("Columns: x cell index (0-7); rows: y cell index (0-7, top = 7)")
        return "\n".join(lines)

    def render_status(self) -> str:
        """Render funds, time, and each rider's location, status and orders.

        Returns:
            Multi-line status report.
        """
        riders = self.system.riders
        pending = len(self.system.order_manager.pending_orders())
        lines = [
            f"Simulated time: {self.system.simulated_time} ticks",
            f"System funds: {self.system.funds}",
            f"Riders: {len(riders)}",
            f"Pending orders: {pending}",
        ]
        for rider in riders:
            order_ids = [order.id for order in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id}: location ({rider.x}, {rider.y}), "
                f"status {rider.state_name}, speed {rider.speed}, "
                f"orders {len(rider.orders)} {order_ids}"
            )
        return "\n".join(lines)

    def render_orders(self) -> str:
        """Render a table with details of every order.

        Returns:
            Multi-line table text.
        """
        orders = self.system.order_manager.orders
        if not orders:
            return "No orders yet."
        lines = [
            "ID   Start  Restaurant   Customer     Distance  Ticks  Rider  Status"
        ]
        for o in orders:
            rider = "-" if o.rider_id is None else f"#{o.rider_id}"
            lines.append(
                f"{o.id:<4} {o.start_time:<6} {str(o.restaurant):<12} "
                f"{str(o.customer):<12} {o.distance:<9.1f} {o.time_taken:<6} "
                f"{rider:<6} {o.status}"
            )
        return "\n".join(lines)

    def render_riders(self) -> str:
        """Render the status change history of every rider.

        Returns:
            Multi-line log text.
        """
        riders = self.system.riders
        if not riders:
            return "No riders yet."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} history:")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else f"order {entry['order_id']}"
                lines.append(
                    f"  t={entry['time']:<5} {entry['event']:<22} {order:<10} "
                    f"location ({entry['x']}, {entry['y']}) "
                    f"state {STATE_NAMES.get(entry['state'], 'unknown')}"
                )
        return "\n".join(lines)

    def render_route(self, route, rider, order) -> str:
        """Render the route map of an assigned rider with speed and time.

        Args:
            route: List of ``(x, y)`` positions the rider visited.
            rider: The assigned ``Rider``.
            order: The served ``Order``.

        Returns:
            Multi-line text containing the route map and summary.
        """
        ticks = max(0, len(route) - 1)
        summary = [
            f"Route for rider #{rider.rider_id}: speed {rider.speed} units/tick, "
            f"time {ticks} ticks, distance {order.distance:.0f} units",
        ]
        return "\n".join([self.render_map(route=route)] + summary)
