"""Status text and ASCII map rendering."""

from typing import Any, Iterable, List, Optional, Sequence, Tuple

from rider import STATE_NAMES


class DisplayManager:
    """Renders the map, rider status, orders and rider logs as text.

    The map uses a 50-unit resolution, so the 800x800 area is drawn as a
    17x17 character grid (every 100-unit street line is visible).
    """

    def __init__(self, map_size: int = 800, cell_size: int = 100,
                 step: int = 50) -> None:
        """Create a display manager.

        Args:
            map_size: Map size in units (800).
            cell_size: Grid cell size in units (100).
            step: Units represented by one map character (50).
        """
        self.map_size = map_size
        self.cell_size = cell_size
        self.step = step
        self.symbol_rider = "R"
        self.symbol_restaurant = "S"
        self.symbol_customer = "C"
        self.symbol_empty = "."
        self.symbol_street = "#"
        self.symbol_route = "*"

    def _cell_index(self, x: int, y: int) -> Tuple[int, int]:
        """Return the (row, col) map index for a coordinate, clamped to the map."""
        n = self.map_size // self.step
        row = min(max(int(round(y / self.step)), 0), n)
        col = min(max(int(round(x / self.step)), 0), n)
        return row, col

    def render_map(self, riders: Iterable[Any] = (), orders: Iterable[Any] = (),
                   route: Optional[Any] = None) -> str:
        """Render the ASCII map.

        Symbols: 'R' rider, 'S' restaurant, 'C' customer, '#' street,
        '.' empty space, '*' planned route.

        Args:
            riders: Riders to draw.
            orders: Orders whose restaurant/customer points should be drawn
                (completed orders are skipped).
            route: Optional Route whose waypoints are drawn as a line.

        Returns:
            The map as a multi-line string.
        """
        n = self.map_size // self.step + 1
        grid: List[List[str]] = [[self.symbol_empty] * n for _ in range(n)]
        for row in range(n):
            for col in range(n):
                if (col * self.step) % self.cell_size == 0 or \
                        (row * self.step) % self.cell_size == 0:
                    grid[row][col] = self.symbol_street

        if route is not None:
            for x, y in route.waypoints:
                row, col = self._cell_index(x, y)
                grid[row][col] = self.symbol_route

        for rider in riders:
            row, col = self._cell_index(rider.x, rider.y)
            grid[row][col] = self.symbol_rider

        for order in orders:
            if order.status == "completed":
                continue
            row, col = self._cell_index(*order.res_pos)
            grid[row][col] = self.symbol_restaurant
            row, col = self._cell_index(*order.cus_pos)
            grid[row][col] = self.symbol_customer

        lines = []
        for row in range(n):
            label = f"{row * self.step:4d} |"
            lines.append(label + " " + " ".join(grid[row]))
        header = "       " + " ".join(
            f"{(c * self.step) % 1000 // 100}" if (c * self.step) % 100 == 0 else " "
            for c in range(n))
        legend = ("Legend: R rider, S restaurant, C customer, # street, "
                  ". empty, * route (1 char = 50 units)")
        return "\n".join([header] + lines + [legend])

    def render_status(self, funds: int, riders: Sequence[Any], tick: int) -> str:
        """Render the system snapshot (funds, riders, states, orders)."""
        lines = [f"Tick: {tick}", f"System funds: {funds}", f"Riders: {len(riders)}"]
        if not riders:
            lines.append("  No riders.")
        for rider in riders:
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id}: {rider.state_name}, "
                f"location ({rider.x}, {rider.y}), "
                f"active orders: {rider.active_order_count()}, "
                f"order list: {order_ids if order_ids else '-'}")
        return "\n".join(lines)

    def render_orders(self, orders: Sequence[Any]) -> str:
        """Render details for all orders."""
        if not orders:
            return "No orders yet."
        lines = []
        for o in orders:
            taken = "-" if o.time_taken is None else str(o.time_taken)
            rider = "-" if o.rider_id is None else str(o.rider_id)
            lines.append(
                f"Order #{o.id} | start tick {o.start_time} | restaurant {o.res_pos} "
                f"| customer {o.cus_pos} | distance {o.distance:.0f} "
                f"| time taken {taken} | rider {rider} | status {o.status}")
        return "\n".join(lines)

    def render_rider_logs(self, riders: Sequence[Any]) -> str:
        """Render every recorded status change for all riders."""
        if not riders:
            return "No riders."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            if not rider.log:
                lines.append("  (no records)")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else str(entry["order_id"])
                state = STATE_NAMES.get(entry["state"], "unknown")
                lines.append(
                    f"  tick {entry['tick']:>5} | {entry['event']:<20} | order {order:>4} "
                    f"| location ({entry['x']}, {entry['y']}) | state {state}")
        return "\n".join(lines)
