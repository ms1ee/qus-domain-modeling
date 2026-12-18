"""Status text formatting and ASCII map rendering."""

from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from globalvar import get_config

Point = Tuple[int, int]

MAP_SYMBOLS = {
    "rider": "R",
    "restaurant": "S",
    "customer": "C",
    "empty": ".",
    "street": "#",
    "route_h": "~",
    "route_v": ":",
    "route_node": "o",
}

MAP_LEGEND = (
    "Legend: R rider  S restaurant  C customer  # street  . empty  "
    "~ : route segment  o route node"
)


class DisplayManager:
    """Renders status summaries and the ASCII map.

    Attributes:
        map_symbols: Mapping of semantic names to map characters.
        map_size: Side length of the map in units.
        cell_size: Grid cell size in units.
        step: Lattice spacing used for map nodes.
    """

    def __init__(self) -> None:
        """Create a display manager using the current configuration."""
        self.map_symbols = dict(MAP_SYMBOLS)
        self.map_size = int(get_config("map_size", 800))
        self.cell_size = int(get_config("cell_size", 100))
        self.step = int(get_config("lattice_step", 50))

    def _put(self, grid: List[List[str]], point: Point, symbol: str) -> None:
        """Place ``symbol`` at a lattice point if it lies on the grid."""
        x, y = point
        if x % self.step or y % self.step:
            return
        i, j = x // self.step, y // self.step
        if 0 <= j < len(grid) and 0 <= i < len(grid[0]):
            grid[j][i] = symbol

    def _draw_segment(self, grid: List[List[str]], a: Point, b: Point) -> None:
        """Draw an axis-aligned route segment between two points."""
        symbol = None
        if a[1] == b[1]:
            symbol = self.map_symbols["route_h"]
            for x in range(min(a[0], b[0]), max(a[0], b[0]) + 1, self.step):
                self._put(grid, (x, a[1]), symbol)
        elif a[0] == b[0]:
            symbol = self.map_symbols["route_v"]
            for y in range(min(a[1], b[1]), max(a[1], b[1]) + 1, self.step):
                self._put(grid, (a[0], y), symbol)

    def render_map(
        self,
        riders: Iterable[Any],
        orders: Iterable[Any],
        route: Optional[Sequence[Point]] = None,
    ) -> str:
        """Render the ASCII map.

        Args:
            riders: Rider objects with ``x`` and ``y`` attributes.
            orders: Order objects with restaurant/customer coordinates and status.
            route: Optional ordered waypoints drawn as connected segments.

        Returns:
            Multi-line string containing the map.
        """
        n = self.map_size // self.step + 1
        grid = [[self.map_symbols["empty"]] * n for _ in range(n)]
        for j in range(n):
            for i in range(n):
                x, y = i * self.step, j * self.step
                if x % self.cell_size == 0 or y % self.cell_size == 0:
                    grid[j][i] = self.map_symbols["street"]
        if route:
            for a, b in zip(route, route[1:]):
                self._draw_segment(grid, a, b)
            for point in route:
                self._put(grid, point, self.map_symbols["route_node"])
        for order in orders:
            if order.status == "completed":
                continue
            self._put(grid, (order.restaurant_x, order.restaurant_y), self.map_symbols["restaurant"])
            self._put(grid, (order.customer_x, order.customer_y), self.map_symbols["customer"])
        for rider in riders:
            self._put(grid, (rider.x, rider.y), self.map_symbols["rider"])

        lines = [
            f"Map {self.map_size}x{self.map_size} (cell {self.cell_size}, "
            f"{self.map_size // self.cell_size}x{self.map_size // self.cell_size} grid)",
            MAP_LEGEND,
        ]
        header = "      " + " ".join(
            str((i * self.step) // self.cell_size) if (i * self.step) % self.cell_size == 0 else " "
            for i in range(n)
        )
        lines.append(header)
        for j in reversed(range(n)):
            label = f"{j * self.step:>4} |"
            lines.append(label + " ".join(grid[j]))
        return "\n".join(lines)

    def format_status(self, snapshot: Dict[str, Any]) -> str:
        """Format the system status snapshot.

        Args:
            snapshot: Dictionary produced by ``SystemManager.status_snapshot``.

        Returns:
            Human-readable status text.
        """
        lines = [
            "=== System Status ===",
            f"Tick: {snapshot['tick']}",
            f"Funds: {snapshot['funds']}",
            f"Riders: {snapshot['rider_count']}",
            f"Active orders: {snapshot['active_orders']}",
        ]
        for rider in snapshot["riders"]:
            orders = ", ".join(
                f"#{o['order_id']}({o['status']})" for o in rider["orders"]
            ) or "none"
            lines.append(
                f"  Rider #{rider['rider_id']}: {rider['state_name']:<11} "
                f"pos=({rider['x']},{rider['y']}) speed={rider['speed']} "
                f"special={rider['special_case']} orders=[{orders}]"
            )
        return "\n".join(lines)

    def format_orders(self, orders: Sequence[Dict[str, Any]]) -> str:
        """Format the order table.

        Args:
            orders: Dictionaries produced by ``Order.to_dict``.

        Returns:
            Human-readable order listing.
        """
        if not orders:
            return "No orders recorded."
        lines = ["=== Orders ==="]
        for o in orders:
            lines.append(
                f"Order #{o['order_id']}: status={o['status']} start_tick={o['start_time']} "
                f"restaurant={tuple(o['restaurant'])} customer={tuple(o['customer'])} "
                f"distance={o['distance']} time_taken={o['time_taken']} "
                f"rider={o['rider_id'] if o['rider_id'] is not None else '-'}"
            )
        return "\n".join(lines)

    def format_rider_logs(self, riders: Sequence[Any]) -> str:
        """Format the status change log of every rider.

        Args:
            riders: Rider objects exposing ``rider_id`` and ``log``.

        Returns:
            Human-readable log text.
        """
        if not riders:
            return "No riders recruited."
        lines = ["=== Rider Status Records ==="]
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            if not rider.log:
                lines.append("  (no records)")
            for entry in rider.log:
                order = f"order #{entry['order_id']}" if entry["order_id"] is not None else "-"
                lines.append(
                    f"  t={entry['time']:<5} {entry['event']:<20} {order:<12} "
                    f"pos=({entry['x']},{entry['y']}) state={entry['state']}"
                )
        return "\n".join(lines)
