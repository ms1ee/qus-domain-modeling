"""Status display and ASCII map visualisation.

The ASCII map is a 16x16 character grid; each character covers 50x50 units.
Symbols: 'R' rider, 'S' restaurant, 'C' customer, '.' empty, '#' street,
'*' planned route for the assigned rider.
"""

import math
from typing import Any, Iterable, List, Optional, Sequence, Tuple

import globalvar
from grid_map import CELL_SIZE, MAP_SIZE, GridMap
from order_model import ORDER_COMPLETED
from path_planner import PathPlanner

Point = Tuple[int, int]

DISPLAY_GRID_SIZE = 16
SYMBOL_RIDER = "R"
SYMBOL_RESTAURANT = "S"
SYMBOL_CUSTOMER = "C"
SYMBOL_EMPTY = "."
SYMBOL_STREET = "#"
SYMBOL_ROUTE = "*"


class DisplayManager:
    """Produces text reports and map renderings of the simulation."""

    def __init__(self, system: Any, display_grid_size: int = DISPLAY_GRID_SIZE) -> None:
        """Create a display manager.

        Args:
            system: SystemManager providing funds and tick information.
            display_grid_size: Side length of the ASCII map in characters.
        """
        self.system = system
        self.display_grid_size = display_grid_size
        self.grid_map = GridMap()
        self.planner = PathPlanner(self.grid_map)
        self.step = MAP_SIZE // display_grid_size

    @staticmethod
    def _riders() -> list:
        """Return the current rider list."""
        return globalvar.get_value("riders") or []

    @staticmethod
    def _orders() -> list:
        """Return all orders."""
        return globalvar.get_value("orders") or []

    def status_text(self) -> str:
        """Return a snapshot of funds and every rider's state and orders."""
        riders = self._riders()
        lines = [
            f"System funds: {self.system.funds}",
            f"Current tick: {self.system.current_tick}",
            f"Riders: {len(riders)}",
        ]
        if not riders:
            lines.append("  (no riders on duty)")
        for rider in riders:
            lines.append(
                f"  Rider #{rider.rider_id}: location=({rider.x}, {rider.y}) "
                f"status={rider.state_name()} assigned_orders={len(rider.orders)} "
                f"active_orders={rider.order_count()}")
            for order in rider.orders:
                lines.append(f"      order #{order.id}: {order.status}")
        pending = [o for o in self._orders() if o.status == "pending"]
        lines.append(f"Pending (unassigned) orders: {len(pending)}")
        issues = self.system.check_consistency()
        if issues:
            lines.append("Consistency issues:")
            lines.extend(f"  - {issue}" for issue in issues)
        return "\n".join(lines)

    def orders_text(self) -> str:
        """Return a table of all orders."""
        orders = self._orders()
        if not orders:
            return "No orders yet."
        header = ("ID | Start tick | Restaurant | Customer | Distance | "
                  "Time taken | Rider | Status")
        lines = [header, "-" * len(header)]
        for o in orders:
            taken = o.time_taken if o.time_taken is not None else "-"
            rider = o.rider_id if o.rider_id is not None else "-"
            lines.append(
                f"{o.id} | {o.start_time} | ({o.restaurant_x}, {o.restaurant_y}) | "
                f"({o.customer_x}, {o.customer_y}) | {o.distance:.0f} | "
                f"{taken} | {rider} | {o.status}")
        return "\n".join(lines)

    def riders_log_text(self) -> str:
        """Return the status-change history of all riders."""
        riders = self._riders()
        entries = []
        for rider in riders:
            entries.extend(rider.log)
        if not entries:
            return "No rider events recorded."
        entries.sort(key=lambda e: (e["tick"], e["rider_id"]))
        lines = []
        for e in entries:
            order = f"order #{e['order_id']}" if e["order_id"] is not None else "-"
            lines.append(
                f"[tick {e['tick']:>4}] Rider #{e['rider_id']} {e['event']:<22} "
                f"{order:<12} at ({e['x']}, {e['y']}) state={e['state']}")
        return "\n".join(lines)

    def _sample_segment(self, a: Point, b: Point) -> List[Point]:
        """Return points sampled along a straight segment every map step.

        Args:
            a: Segment start.
            b: Segment end.
        """
        steps = max(1, max(abs(b[0] - a[0]), abs(b[1] - a[1])) // self.step)
        return [
            (round(a[0] + (b[0] - a[0]) * i / steps),
             round(a[1] + (b[1] - a[1]) * i / steps))
            for i in range(steps + 1)
        ]

    def render_map(self, route_points: Optional[Sequence[Point]] = None,
                   show_orders: bool = True) -> str:
        """Render the ASCII map with riders, orders and an optional route.

        Args:
            route_points: Polyline of the route to draw with '*'.
            show_orders: Whether to draw restaurants and customers.

        Returns:
            Multi-line string with the map and a legend.
        """
        size = self.display_grid_size
        grid = [[SYMBOL_EMPTY] * size for _ in range(size)]
        for row in range(size):
            for col in range(size):
                x, y = col * self.step, row * self.step
                if self.grid_map.is_road(x, y):
                    grid[row][col] = SYMBOL_STREET

        def put(x: int, y: int, symbol: str) -> None:
            col = min(size - 1, max(0, round(x / self.step)))
            row = min(size - 1, max(0, round(y / self.step)))
            grid[row][col] = symbol

        if route_points:
            for a, b in zip(route_points, route_points[1:]):
                for px, py in self._sample_segment(a, b):
                    put(px, py, SYMBOL_ROUTE)

        if show_orders:
            for o in self._orders():
                if o.status == ORDER_COMPLETED:
                    continue
                put(o.restaurant_x, o.restaurant_y, SYMBOL_RESTAURANT)
                put(o.customer_x, o.customer_y, SYMBOL_CUSTOMER)

        for rider in self._riders():
            put(rider.x, rider.y, SYMBOL_RIDER)

        header = "    " + " ".join(f"{c:x}" for c in range(size))
        lines = [header]
        for row in range(size):
            lines.append(f"{row:>2}  " + " ".join(grid[row]))
        lines.append("Legend: R=rider S=restaurant C=customer .=empty "
                     "#=street *=route")
        return "\n".join(lines)

    def route_text(self, rider: Any, order: Any) -> str:
        """Describe and draw the route a rider will take for an order.

        Args:
            rider: The assigned Rider.
            order: The Order being delivered.

        Returns:
            Text with speed, estimated time and the route map.
        """
        waypoints = [(order.restaurant_x, order.restaurant_y),
                     (order.customer_x, order.customer_y)]
        points = self.planner.plan_route((rider.x, rider.y), waypoints)
        length = self.planner.route_length(points)
        est_ticks = math.ceil(length / rider.speed) if rider.speed > 0 else 0
        lines = [
            f"Route for rider #{rider.rider_id}: speed={rider.speed} units/tick, "
            f"length={length} units, estimated time={est_ticks} ticks",
            "Path: " + " -> ".join(f"({x}, {y})" for x, y in points),
            self.render_map(points),
        ]
        return "\n".join(lines)
