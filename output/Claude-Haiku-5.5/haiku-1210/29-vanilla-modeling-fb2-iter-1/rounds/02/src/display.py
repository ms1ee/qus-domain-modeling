"""Display manager: status reports, order/rider tables and ASCII map."""

import math
from typing import Dict, Iterable, Iterator, List, Optional, Sequence, Tuple

from grid_map import DEFAULT_GRID, GridMap
from path_planner import route_length

Point = Tuple[int, int]


class DisplayManager:
    """Formats simulator state for the command line.

    The ASCII map has one character per 50x50 units, so grid lines (streets)
    appear at even indices and cell centres at odd indices. Symbols:
    'R' rider, 'S' restaurant, 'C' customer, '.' empty, '#' street,
    '*' planned route.

    Attributes:
        grid: The GridMap being displayed.
        map_symbols: Mapping of element names to map characters.
        step: Units per map character.
        size: Number of map characters per axis.
    """

    def __init__(self, grid: Optional[GridMap] = None) -> None:
        """Create a display manager for the given grid."""
        self.grid = grid if grid is not None else DEFAULT_GRID
        self.map_symbols: Dict[str, str] = {
            "rider": "R",
            "restaurant": "S",
            "customer": "C",
            "empty": ".",
            "street": "#",
            "route": "*",
        }
        self.step = self.grid.cell_size // 2
        self.size = self.grid.width // self.step + 1

    def _index(self, value: int) -> int:
        """Map a coordinate to its character index on the ASCII map."""
        return min(self.size - 1, (value + self.step // 2) // self.step)

    def _segment_cells(self, start: Point, end: Point) -> Iterator[Tuple[int, int]]:
        """Yield (col, row) map cells covered by an axis-aligned segment."""
        c1, r1 = self._index(start[0]), self._index(start[1])
        c2, r2 = self._index(end[0]), self._index(end[1])
        if c1 == c2:
            for row in range(min(r1, r2), max(r1, r2) + 1):
                yield c1, row
        elif r1 == r2:
            for col in range(min(c1, c2), max(c1, c2) + 1):
                yield col, r1
        else:
            yield c1, r1
            yield c2, r2

    def render_map(self, riders: Iterable = (), orders: Iterable = (),
                   route: Optional[Sequence[Point]] = None) -> str:
        """Render the grid as ASCII art.

        Args:
            riders: Riders to mark with 'R'.
            orders: Active orders whose restaurant/customer are marked.
            route: Optional polyline drawn with '*'.

        Returns:
            Multi-line string containing the map and a legend.
        """
        symbols = self.map_symbols
        canvas: List[List[str]] = []
        for row in range(self.size):
            line = []
            for col in range(self.size):
                x, y = col * self.step, row * self.step
                line.append(symbols["street"] if self.grid.is_street(x, y)
                            else symbols["empty"])
            canvas.append(line)

        if route:
            for start, end in zip(route, route[1:]):
                for col, row in self._segment_cells(start, end):
                    if canvas[row][col] in (symbols["empty"], symbols["street"]):
                        canvas[row][col] = symbols["route"]

        for order in orders:
            if order.status == "completed":
                continue
            rc, rr = self._index(order.restaurant_x), self._index(order.restaurant_y)
            cc, cr = self._index(order.customer_x), self._index(order.customer_y)
            canvas[rr][rc] = symbols["restaurant"]
            canvas[cr][cc] = symbols["customer"]

        for rider in riders:
            canvas[self._index(rider.y)][self._index(rider.x)] = symbols["rider"]

        lines = []
        header_labels = []
        for col in range(self.size):
            value = col * self.step
            header_labels.append(str(value // 100) if value % 100 == 0 else " ")
        lines.append("     " + " ".join(header_labels))
        for row in range(self.size):
            value = row * self.step
            label = f"{value:>4}" if value % 100 == 0 else "    "
            lines.append(f"{label} " + " ".join(canvas[row]))
        lines.append("Legend: R rider, S restaurant, C customer, "
                     "# street, . empty, * route")
        return "\n".join(lines)

    def format_route_summary(self, speed: int, route: Sequence[Point]) -> str:
        """Describe a route including speed and estimated travel time."""
        length = route_length(route)
        ticks = math.ceil(length / speed) if speed > 0 else 0
        path = " -> ".join(f"({x},{y})" for x, y in route)
        return (f"Speed: {speed} units/tick | Route length: {length} units | "
                f"Estimated time: {ticks} tick(s)\nRoute: {path}")

    def format_status(self, system, pending_count: int = 0) -> str:
        """Return a snapshot of funds, riders and their orders."""
        idle = len(system.idle_riders())
        lines = [
            "=== System Status ===",
            f"Tick: {system.current_tick}",
            f"Funds: {system.funds}",
            f"Riders: {len(system.riders)} (idle: {idle})",
            f"Pending orders: {pending_count}",
        ]
        for rider in system.riders:
            lines.append(
                f"  Rider #{rider.rider_id}: position=({rider.x}, {rider.y}) "
                f"status={rider.status_name} orders={len(rider.orders)}")
            for order in rider.orders:
                lines.append(
                    f"      Order #{order.id}: {order.status} "
                    f"restaurant=({order.restaurant_x}, {order.restaurant_y}) "
                    f"customer=({order.customer_x}, {order.customer_y})")
        issues = system.check_consistency()
        if issues:
            lines.append("Consistency warnings:")
            lines.extend(f"  - {issue}" for issue in issues)
        return "\n".join(lines)

    def format_orders(self, orders: Sequence) -> str:
        """Return a table with details for every order."""
        if not orders:
            return "No orders yet."
        lines = ["=== Orders ==="]
        for order in orders:
            time_taken = order.time_taken
            time_text = str(time_taken) if time_taken is not None else "-"
            rider_text = f"#{order.rider_id}" if order.rider_id is not None else "-"
            efficiency = ""
            if time_taken:
                efficiency = f" efficiency={order.distance / time_taken:.2f}/tick"
            lines.append(
                f"Order #{order.id}: start_tick={order.start_time} "
                f"restaurant=({order.restaurant_x}, {order.restaurant_y}) "
                f"customer=({order.customer_x}, {order.customer_y}) "
                f"distance={order.distance} time_taken={time_text} "
                f"rider={rider_text} status={order.status}{efficiency}")
        return "\n".join(lines)

    def format_rider_logs(self, riders: Sequence) -> str:
        """Return every recorded status change for all riders."""
        lines = ["=== Rider Events ==="]
        entries = []
        for rider in riders:
            entries.extend(rider.log)
        if not entries:
            return "No rider events recorded."
        entries.sort(key=lambda e: (e["tick"], e["rider_id"]))
        for entry in entries:
            order_text = (f"order #{entry['order_id']}"
                          if entry["order_id"] is not None else "-")
            lines.append(
                f"tick {entry['tick']:>4} | rider #{entry['rider_id']} | "
                f"{entry['event']:<20} | {order_text} | "
                f"position=({entry['x']}, {entry['y']}) | state={entry['state']}")
        return "\n".join(lines)
