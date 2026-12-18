"""Status text and ASCII map rendering for the dispatch simulator.

Map legend:
    R  rider          S  restaurant (active order)
    C  customer       #  street
    *  planned route  .  empty space

The map is drawn at 50-unit resolution, so the 800x800 area becomes a
17x17 character grid in which each street intersection is a character.
"""

from typing import Iterable, List, Optional, Sequence, Tuple

from order_model import Order
from rider import STATE_NAMES, Rider
from system import SystemManager

Point = Tuple[int, int]

MAP_SIZE = 800
STEP = 50
CELLS = MAP_SIZE // STEP + 1

STREET = "#"
EMPTY = "."
ROUTE = "*"
RESTAURANT = "S"
CUSTOMER = "C"
RIDER_SYMBOL = "R"


class DisplayManager:
    """Renders status summaries, order tables, logs and the ASCII map."""

    @staticmethod
    def _cell(point: Point) -> Tuple[int, int]:
        """Convert a coordinate to ``(row, col)`` map indices (clamped)."""
        x, y = point
        col = min(max(int(x) // STEP, 0), CELLS - 1)
        row = min(max(int(y) // STEP, 0), CELLS - 1)
        return row, col

    @staticmethod
    def _segment_points(start: Point, end: Point) -> List[Point]:
        """Return sample points along an axis-aligned segment."""
        (x1, y1), (x2, y2) = start, end
        if x1 == x2:
            low, high = sorted((y1, y2))
            ys = list(range(low, high + 1, STEP))
            if ys[-1] != high:
                ys.append(high)
            return [(x1, y) for y in ys]
        if y1 == y2:
            low, high = sorted((x1, x2))
            xs = list(range(low, high + 1, STEP))
            if xs[-1] != high:
                xs.append(high)
            return [(x, y1) for x in xs]
        return [start, end]

    def render_map(self, riders: Iterable[Rider] = (),
                   orders: Iterable[Order] = (),
                   route: Optional[Sequence[Point]] = None) -> str:
        """Render the ASCII map with riders, active orders and an optional route.

        Args:
            riders: Riders to display as 'R'.
            orders: Orders whose restaurant ('S') and customer ('C') are shown
                (completed orders are skipped).
            route: Optional polyline of points (start first) drawn with '*'.

        Returns:
            Multi-line string representation of the map.
        """
        grid = [[EMPTY] * CELLS for _ in range(CELLS)]
        for row in range(CELLS):
            for col in range(CELLS):
                x, y = col * STEP, row * STEP
                if x % 100 == 0 or y % 100 == 0:
                    grid[row][col] = STREET

        if route and len(route) > 1:
            for start, end in zip(route, route[1:]):
                for point in self._segment_points(start, end):
                    row, col = self._cell(point)
                    if grid[row][col] in (STREET, EMPTY):
                        grid[row][col] = ROUTE

        for order in orders:
            if order.status == "completed":
                continue
            row, col = self._cell(order.res_pos)
            grid[row][col] = RESTAURANT
            row, col = self._cell(order.cus_pos)
            grid[row][col] = CUSTOMER

        for rider in riders:
            row, col = self._cell(rider.position)
            grid[row][col] = RIDER_SYMBOL

        header_cells = []
        for col in range(CELLS):
            coord = col * STEP
            header_cells.append(str(coord // 100) if coord % 100 == 0 else " ")
        lines = ["x/100:  " + " ".join(header_cells)]
        for row in range(CELLS):
            label = f"{row * STEP:>4} |"
            lines.append(label + " " + " ".join(grid[row]))
        lines.append("Legend: R=rider S=restaurant C=customer #=street "
                     "*=route .=empty (1 char = 50 units)")
        return "\n".join(lines)

    def render_status(self, system: SystemManager) -> str:
        """Render a snapshot of funds, riders, states and order lists.

        Args:
            system: The system manager.

        Returns:
            Multi-line status text.
        """
        riders = system.riders
        lines = [
            f"Simulation tick: {system.tick}",
            f"System funds: {system.funds}",
            f"Riders: {len(riders)}",
        ]
        if not riders:
            lines.append("  (no riders on duty)")
        for rider in riders:
            order_ids = [order.id for order in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id}: {STATE_NAMES[rider.state]} | "
                f"location ({rider.x}, {rider.y}) | "
                f"active orders: {len(rider.active_orders())} | "
                f"order list: {order_ids}")
        return "\n".join(lines)

    def render_orders(self, orders: Sequence[Order]) -> str:
        """Render a table of order details.

        Args:
            orders: Orders to display.

        Returns:
            Multi-line text, one line per order.
        """
        if not orders:
            return "No orders yet."
        lines = []
        for order in orders:
            time_text = "-" if order.time_taken is None else f"{order.time_taken} ticks"
            rider_text = "-" if order.rider_id is None else f"#{order.rider_id}"
            lines.append(
                f"Order #{order.id} | start tick {order.start_tick} | "
                f"restaurant {order.res_pos} | customer {order.cus_pos} | "
                f"distance {order.distance} | time {time_text} | "
                f"rider {rider_text} | status {order.status}")
        return "\n".join(lines)

    def render_rider_log(self, riders: Sequence[Rider]) -> str:
        """Render every recorded status change for all riders.

        Args:
            riders: Riders whose logs are displayed.

        Returns:
            Multi-line text, chronologically ordered per rider.
        """
        lines: List[str] = []
        for rider in riders:
            for entry in rider.log:
                order_text = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"tick {entry['tick']:>4} | Rider #{rider.rider_id} | "
                    f"{entry['event']:<22} | order {order_text} | "
                    f"({entry['x']}, {entry['y']}) | "
                    f"{STATE_NAMES.get(entry['state'], 'Unknown')}")
        return "\n".join(lines) if lines else "No rider events recorded."

    def render_route_summary(self, rider: Rider, route: Sequence[Point]) -> str:
        """Describe speed, route length and estimated time for a rider.

        Args:
            rider: The assigned rider.
            route: Route points (excluding the rider's start position).

        Returns:
            One-line summary text.
        """
        from path_planner import PathPlanner
        length = PathPlanner.path_length(rider.position, route)
        eta = -(-length // rider.speed) if length else 0
        return (f"Speed: {rider.speed} units/tick | Route length: {length} units | "
                f"Estimated time: {eta} tick(s)")
