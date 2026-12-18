"""Display management: ASCII map, status, order and rider log output.

The 800x800 map is drawn at half-cell resolution: each character position
represents 50 units. Street lines (multiples of 100) are '#', cell interiors
are '.', and entities are overlaid as 'S' restaurant, 'C' customer, 'R' rider
and '*' for route trails.
"""

from order_model import grid_cell
from rider import STATE_NAMES


class DisplayManager:
    """Renders simulation state as text.

    Attributes:
        map_width (int): Map width in coordinate units.
        map_height (int): Map height in coordinate units.
        cell_size (int): Grid cell size in units.
        step (int): Units per map character (cell_size // 2).
    """

    def __init__(self, map_width=800, map_height=800, cell_size=100):
        """Create a display manager.

        Args:
            map_width: Map width in units.
            map_height: Map height in units.
            cell_size: Size of one grid cell in units.
        """
        self.map_width = map_width
        self.map_height = map_height
        self.cell_size = cell_size
        self.step = cell_size // 2

    def render_map(self, riders, restaurants=(), customers=(), trail=()):
        """Build the ASCII map.

        Args:
            riders: Iterable of Rider objects.
            restaurants: Iterable of (x, y) restaurant points.
            customers: Iterable of (x, y) customer points.
            trail: Iterable of (x, y) route points drawn as '*'.

        Returns:
            Multi-line string containing the map and a legend.
        """
        cols = self.map_width // self.step + 1
        rows = self.map_height // self.step + 1
        grid = [
            ["#" if (r % 2 == 0 or c % 2 == 0) else "." for c in range(cols)]
            for r in range(rows)
        ]

        def put(x, y, symbol):
            col = min(x // self.step, cols - 1)
            row = min(y // self.step, rows - 1)
            grid[row][col] = symbol

        for x, y in trail:
            put(x, y, "*")
        for x, y in restaurants:
            put(x, y, "S")
        for x, y in customers:
            put(x, y, "C")
        for rider in riders:
            put(rider.x, rider.y, "R")

        lines = []
        for r, row in enumerate(grid):
            lines.append(f"{r * self.step:4d} " + "".join(row))
        lines.append("")
        lines.append(
            "Legend: # street  . cell  R rider  S restaurant  "
            "C customer  * route"
        )
        return "\n".join(lines)

    def format_status(self, system):
        """Return a snapshot of funds, tick, and every rider's state.

        Args:
            system: SystemManager instance.

        Returns:
            Multi-line status string.
        """
        riders = system.riders
        pending = len(system.order_manager.pending)
        lines = [
            f"Simulated tick: {system.current_tick}",
            f"System funds: {system.funds}",
            f"Riders: {len(riders)} | Pending orders: {pending}",
        ]
        for rider in riders:
            order_ids = [order.id for order in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id}: {STATE_NAMES.get(rider.state, 'unknown')}"
                f" at ({rider.x}, {rider.y}) | speed {rider.speed}"
                f" | orders {order_ids if order_ids else 'none'}"
            )
        if not riders:
            lines.append("  No riders on duty.")
        return "\n".join(lines)

    def format_orders(self, order_manager):
        """Return a table of every order.

        Args:
            order_manager: OrderManager instance.

        Returns:
            Multi-line string with one line per order.
        """
        if not order_manager.orders:
            return "No orders yet."
        lines = []
        for order in order_manager.orders:
            time_taken = "-" if order.time_taken is None else f"{order.time_taken} ticks"
            rider = "-" if order.rider_id is None else f"#{order.rider_id}"
            lines.append(
                f"Order #{order.id} | status {order.status} | start tick {order.start_time}"
                f" | restaurant {order.res_pos} | customer {order.cus_pos}"
                f" | distance {order.distance:.0f} | time {time_taken} | rider {rider}"
            )
        return "\n".join(lines)

    def format_rider_logs(self, riders):
        """Return every recorded status change for all riders.

        Args:
            riders: Iterable of Rider objects.

        Returns:
            Multi-line string grouped by rider.
        """
        riders = list(riders)
        if not riders:
            return "No riders on duty."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            if not rider.log:
                lines.append("  no records")
            for entry in rider.log:
                order_text = (
                    f"order #{entry['order_id']}" if entry["order_id"] is not None else "-"
                )
                lines.append(
                    f"  [tick {entry['time']}] {entry['event']} | {order_text}"
                    f" | location ({entry['x']}, {entry['y']})"
                    f" | state {STATE_NAMES.get(entry['state'], 'unknown')}"
                )
        return "\n".join(lines)

    def format_route_result(self, result, riders):
        """Return the report shown after a successful order.

        Args:
            result: Dict returned by SystemManager.handle_order.
            riders: All riders, drawn on the map.

        Returns:
            Multi-line report including the route map.
        """
        order = result["order"]
        rider = result["rider"]
        lines = [
            f"Order #{order.id} delivered (status: {order.status}).",
            f"Restaurant: input {order.raw_res_pos} -> grid cell "
            f"{grid_cell(order.res_pos)} center {order.res_pos}",
            f"Customer: input {order.raw_cus_pos} -> grid cell "
            f"{grid_cell(order.cus_pos)} center {order.cus_pos}",
            f"New rider added: {'yes' if result['new_rider'] else 'no'}",
        ]
        if rider is not None:
            lines.append(
                f"Assigned rider: #{rider.rider_id} | speed {rider.speed} units/tick"
                f" | time taken {order.time_taken} ticks"
                f" | distance {order.distance:.0f} units"
            )
        lines.append("Route map:")
        lines.append(
            self.render_map(
                riders,
                restaurants=[order.res_pos],
                customers=[order.cus_pos],
                trail=result["trail"],
            )
        )
        return "\n".join(lines)
