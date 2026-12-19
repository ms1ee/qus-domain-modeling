"""Status display and ASCII map rendering."""

from typing import Any, Iterable, List, Optional, Sequence, Set, Tuple

from grid_map import Map, Point
from rider import STATE_NAMES

LEGEND = ("Legend: R restaurant | C customer | 0-9 rider id (mod 10) | # several riders | "
          "* planned route | + intersection | - / | street | . empty")


class DisplayManager:
    """Renders status tables, order tables, rider logs and the ASCII map.

    Attributes:
        map: The grid map used for rendering.
    """

    def __init__(self, grid_map: Optional[Map] = None) -> None:
        self.map = grid_map or Map()

    def _snap(self, value: float) -> int:
        """Snap a coordinate to the nearest road-network node value."""
        step = self.map.step
        snapped = int(round(value / step)) * step
        return min(max(snapped, 0), self.map.width)

    def _cell_symbol(self, node: Point, rider_nodes: dict, restaurants: Set[Point],
                     customers: Set[Point], route_nodes: Set[Point]) -> str:
        """Return the character representing a single map node."""
        x, y = node
        if node in rider_nodes:
            group = rider_nodes[node]
            return "#" if len(group) > 1 else str(group[0].rider_id % 10)
        if node in restaurants:
            return "R"
        if node in customers:
            return "C"
        if node in route_nodes:
            return "*"
        if self.map.is_road(x, y):
            if x % self.map.cell_size == 0 and y % self.map.cell_size == 0:
                return "+"
            if y % self.map.cell_size == 0:
                return "-"
            return "|"
        return "."

    def render_map(self, riders: Iterable[Any], orders: Iterable[Any],
                   route: Optional[Sequence[Point]] = None) -> str:
        """Render the 800x800 map as a 17x17 ASCII grid (50-unit resolution).

        Args:
            riders: Riders to draw.
            orders: Orders whose restaurants and customers are drawn when active.
            route: Optional list of nodes to highlight as the planned route.

        Returns:
            The multi-line map string including a legend.
        """
        step = self.map.step
        xs = range(0, self.map.width + 1, step)
        ys = range(0, self.map.height + 1, step)

        rider_nodes: dict = {}
        for rider in riders:
            node = (self._snap(rider.x), self._snap(rider.y))
            rider_nodes.setdefault(node, []).append(rider)

        restaurants: Set[Point] = set()
        customers: Set[Point] = set()
        for order in orders:
            if order.status == "completed":
                continue
            restaurants.add(tuple(order.restaurant_pos))
            customers.add(tuple(order.customer_pos))

        route_nodes = {tuple(p) for p in (route or [])}

        header = "   " + " ".join(str(x // 100) if x % 100 == 0 else " " for x in xs)
        lines: List[str] = [header]
        for y in ys:
            cells = [self._cell_symbol((x, y), rider_nodes, restaurants, customers, route_nodes)
                     for x in xs]
            label = str(y // 100) if y % 100 == 0 else " "
            lines.append(f"{label:>2} " + " ".join(cells))
        lines.append(LEGEND)
        return "\n".join(lines)

    def render_status(self, funds: int, tick: int, riders: Sequence[Any]) -> str:
        """Render the system snapshot: funds, tick and every rider's state."""
        lines = [f"System funds: {funds}",
                 f"Simulation tick: {tick}",
                 f"Riders: {len(riders)}"]
        for rider in riders:
            order_ids = ", ".join(f"#{o.id}" for o in rider.orders) or "none"
            lines.append(
                f"  Rider {rider.rider_id:>2} | pos ({rider.x:>3},{rider.y:>3}) | "
                f"{STATE_NAMES.get(rider.state, '?'):<11} | orders: {len(rider.orders)} "
                f"[{order_ids}] | completed: {rider.completed_orders}"
            )
        return "\n".join(lines)

    def render_orders(self, orders: Sequence[Any]) -> str:
        """Render a table of all orders with timing and assignment data."""
        if not orders:
            return "No orders yet."
        lines = ["ID    Start  Restaurant    Customer      Dist  Taken  Rider  Status"]
        for o in orders:
            rx, ry = o.restaurant_pos
            cx, cy = o.customer_pos
            rider = f"R{o.rider_id}" if o.rider_id is not None else "-"
            taken = str(o.time_taken) if o.time_taken is not None else "-"
            lines.append(
                f"{o.id:<5} {o.start_time:<6} ({rx:>3},{ry:>3})   ({cx:>3},{cy:>3})  "
                f"{o.distance:>5}  {taken:>5}  {rider:<6} {o.status}"
            )
        return "\n".join(lines)

    def render_rider_log(self, riders: Sequence[Any]) -> str:
        """Render every recorded status change for every rider."""
        if not riders:
            return "No riders yet."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider {rider.rider_id} ({STATE_NAMES.get(rider.state, '?')}) "
                         f"- {len(rider.log)} events")
            for entry in rider.log:
                order = f"order #{entry['order_id']}" if entry["order_id"] is not None else "-"
                lines.append(
                    f"  t={entry['time']:>4} | {entry['event']:<22} | {order:<12} | "
                    f"pos ({entry['x']},{entry['y']}) | "
                    f"{STATE_NAMES.get(entry['state'], '?')}"
                )
        return "\n".join(lines)
