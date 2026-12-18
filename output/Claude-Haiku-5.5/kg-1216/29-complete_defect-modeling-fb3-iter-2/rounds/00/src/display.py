"""Status display and ASCII map visualization."""

from typing import Iterable, List, Optional, Sequence, Tuple

from path_planner import GRID_DIMENSION, GridMap
from rider import STATE_NAMES

Point = Tuple[int, int]


class DisplayManager:
    """Renders status reports, order tables, rider logs and the map.

    Attributes:
        map_symbols: Symbol mapping used on the ASCII map.
    """

    def __init__(self) -> None:
        self.map_symbols = {
            "rider": "R",
            "restaurant": "S",
            "customer": "C",
            "empty": ".",
            "street": "#",
        }

    def render_map(self, riders: Optional[Iterable] = None,
                   orders: Optional[Iterable] = None,
                   route_waypoints: Optional[Sequence[Point]] = None) -> str:
        """Render the 8x8 grid as an ASCII map.

        Each grid cell is drawn as a node ('.'), with street segments ('#')
        connecting nodes along a planned route. Restaurants are 'S', customers
        are 'C' and riders are 'R'. Row labels are cell y indices (top = 0),
        column labels are cell x indices.

        Args:
            riders: Riders to draw.
            orders: Orders whose restaurant and customer are drawn.
            route_waypoints: Waypoints of a route to draw as street segments.

        Returns:
            The multi-line map string.
        """
        dim = GRID_DIMENSION
        width = 2 * dim - 1
        canvas = [[" "] * width for _ in range(width)]
        for row in range(dim):
            for col in range(dim):
                canvas[2 * row][2 * col] = self.map_symbols["empty"]

        if route_waypoints:
            for start, end in zip(route_waypoints, route_waypoints[1:]):
                self._draw_street(canvas, start, end)

        for order in orders or []:
            self._place(canvas, order.restaurant_x, order.restaurant_y,
                        self.map_symbols["restaurant"])
            self._place(canvas, order.customer_x, order.customer_y,
                        self.map_symbols["customer"])

        for rider in riders or []:
            self._place(canvas, rider.x, rider.y, self.map_symbols["rider"])

        header = [" "] * width
        for col in range(dim):
            header[2 * col] = str(col)
        lines = ["    " + "".join(header).rstrip()]
        for row_index, row in enumerate(canvas):
            label = f"{row_index // 2:>2} " if row_index % 2 == 0 else "   "
            lines.append(label + " " + "".join(row).rstrip())
        lines.append("Legend: R rider, S restaurant, C customer, "
                     ". intersection, # street")
        return "\n".join(lines)

    def _place(self, canvas: List[List[str]], x: int, y: int, symbol: str) -> None:
        """Place a symbol on the node of the cell containing (x, y)."""
        col = GridMap.cell_index(x)
        row = GridMap.cell_index(y)
        canvas[2 * row][2 * col] = symbol

    def _draw_street(self, canvas: List[List[str]], start: Point,
                     end: Point) -> None:
        """Draw a street segment between two waypoints on the canvas."""
        ca, ra = GridMap.cell_index(start[0]), GridMap.cell_index(start[1])
        cb, rb = GridMap.cell_index(end[0]), GridMap.cell_index(end[1])
        if ra == rb:
            for col in range(min(ca, cb), max(ca, cb)):
                canvas[2 * ra][2 * col + 1] = self.map_symbols["street"]
        elif ca == cb:
            for row in range(min(ra, rb), max(ra, rb)):
                canvas[2 * row + 1][2 * ca] = self.map_symbols["street"]

    def render_status(self, system) -> str:
        """Render a snapshot of funds, tick and every rider's status.

        Args:
            system: The SystemManager.

        Returns:
            Multi-line status text.
        """
        lines = [
            f"Tick: {system.current_tick}",
            f"Funds: {system.funds}",
            f"Riders: {len(system.rider_list)}",
        ]
        for rider in system.rider_list:
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id}: {STATE_NAMES.get(rider.state, rider.state)}"
                f" at ({rider.x},{rider.y}) speed={rider.speed}"
                f" orders={order_ids}"
            )
        return "\n".join(lines)

    def render_orders(self, orders: Iterable) -> str:
        """Render a table of all orders with timing and distance data."""
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Distance':>9} {'Time':>6} {'Rider':>6} {'Status':>11}")
        lines = [header]
        for o in orders:
            rider = o.rider_id if o.rider_id is not None else "-"
            lines.append(
                f"{o.id:>4} {o.start_time:>6} "
                f"{'(' + str(o.restaurant_x) + ',' + str(o.restaurant_y) + ')':>12} "
                f"{'(' + str(o.customer_x) + ',' + str(o.customer_y) + ')':>12} "
                f"{o.distance:>9.1f} {o.time_taken:>6} {str(rider):>6} {o.status:>11}"
            )
        if len(lines) == 1:
            lines.append("No orders yet.")
        return "\n".join(lines)

    def render_rider_logs(self, riders: Iterable) -> str:
        """Render the status-change history of every rider."""
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} log:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = entry["order_id"] if entry["order_id"] is not None else "-"
                lines.append(
                    f"  tick {entry['tick']:>5} | {entry['event']:<20} | "
                    f"order {order!s:>4} | pos ({entry['x']},{entry['y']}) | "
                    f"state {STATE_NAMES.get(entry['state'], entry['state'])}"
                )
        return "\n".join(lines) if lines else "No riders yet."
