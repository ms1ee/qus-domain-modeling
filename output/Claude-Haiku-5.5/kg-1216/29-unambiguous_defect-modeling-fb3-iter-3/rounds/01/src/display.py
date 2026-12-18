"""Status displays and ASCII map visualisation.

The 800x800 map is drawn on a 17x17 character canvas: each street intersection
occupies an even row/column and the cells between them show street segments.
Row 0 is the top of the map (y = 800); column 0 is the left edge (x = 0).
"""

from typing import Any, Iterable, List, Optional, Sequence, Tuple

from grid import GridMap, MAP_SIZE, NODE_STEP

CANVAS_STEP = 50


class DisplayManager:
    """Renders status reports and the command-line map.

    Attributes:
        grid: Map used for layout.
        map_symbol_rider: Symbol for riders.
        map_symbol_restaurant: Symbol for restaurants.
        map_symbol_customer: Symbol for customers.
        map_symbol_street_h: Horizontal street segment symbol.
        map_symbol_street_v: Vertical street segment symbol.
        map_symbol_intersection: Street intersection symbol.
        map_symbol_empty: Empty space symbol.
        map_symbol_route: Symbol for a highlighted route.
    """

    def __init__(self, grid_map: Optional[GridMap] = None) -> None:
        """Create the display with default symbols."""
        self.grid = grid_map or GridMap()
        self.map_symbol_rider = "R"
        self.map_symbol_restaurant = "M"
        self.map_symbol_customer = "C"
        self.map_symbol_street_h = "-"
        self.map_symbol_street_v = "|"
        self.map_symbol_intersection = "+"
        self.map_symbol_empty = " "
        self.map_symbol_route = "*"

    @staticmethod
    def _to_canvas(x: int, y: int) -> Tuple[int, int]:
        """Convert map coordinates to a (row, column) canvas index."""
        col = int(x) // CANVAS_STEP
        row = (MAP_SIZE - int(y)) // CANVAS_STEP
        return row, col

    def _draw_segment(self, canvas: List[List[str]], a: Tuple[int, int], b: Tuple[int, int]) -> None:
        """Draw an axis-aligned route segment from ``a`` to ``b`` on the canvas."""
        ax, ay = a
        bx, by = b
        sx = 1 if bx >= ax else -1
        sy = 1 if by >= ay else -1
        span_x = abs(bx - ax)
        span_y = abs(by - ay)
        steps = (span_x + span_y) // CANVAS_STEP
        for i in range(steps + 1):
            px = ax + sx * min(i * CANVAS_STEP, span_x)
            py = ay + sy * min(i * CANVAS_STEP, span_y)
            row, col = self._to_canvas(px, py)
            canvas[row][col] = self.map_symbol_route

    def render_map(
        self,
        riders: Optional[Iterable[Any]] = None,
        orders: Optional[Iterable[Any]] = None,
        route: Optional[Sequence[Tuple[int, int]]] = None,
    ) -> str:
        """Render the ASCII map with riders, order sites and an optional route.

        Args:
            riders: Riders to draw.
            orders: Orders whose restaurant/customer sites should be drawn.
            route: Ordered points of a route to highlight (start point first).

        Returns:
            Multi-line string containing the map and a legend.
        """
        size = 2 * self.grid.width + 1
        canvas = [[self.map_symbol_empty] * size for _ in range(size)]

        for x, y in self.grid.all_intersections():
            row, col = self._to_canvas(x, y)
            canvas[row][col] = self.map_symbol_intersection
            if x + NODE_STEP <= MAP_SIZE:
                canvas[row][col + 1] = self.map_symbol_street_h
            if y - NODE_STEP >= 0:
                canvas[row + 1][col] = self.map_symbol_street_v

        if route:
            points = [tuple(p) for p in route]
            for prev, nxt in zip(points, points[1:]):
                self._draw_segment(canvas, prev, nxt)

        for order in orders or []:
            rx, ry = order.res_pos
            cx, cy = order.cus_pos
            row, col = self._to_canvas(rx, ry)
            canvas[row][col] = self.map_symbol_restaurant
            row, col = self._to_canvas(cx, cy)
            canvas[row][col] = self.map_symbol_customer

        for rider in riders or []:
            row, col = self._to_canvas(rider.x, rider.y)
            canvas[row][col] = self.map_symbol_rider

        lines = ["".join(row) for row in canvas]
        lines.append("")
        lines.append(
            f"Legend: {self.map_symbol_rider}=rider  {self.map_symbol_restaurant}=restaurant  "
            f"{self.map_symbol_customer}=customer  {self.map_symbol_intersection}=intersection  "
            f"-,|=street  {self.map_symbol_route}=route"
        )
        lines.append("Map: x 0-800 left to right, y 0-800 bottom to top.")
        return "\n".join(lines)

    def render_status(self, manager: Any, riders: Sequence[Any]) -> str:
        """Render the system snapshot: funds, tick, and every rider's state.

        Args:
            manager: The SystemManager.
            riders: All riders.

        Returns:
            Multi-line status text.
        """
        lines = [
            f"System funds: {manager.funds}",
            f"Simulated tick: {manager.current_tick}",
            f"Riders: {len(riders)}",
        ]
        if not riders:
            lines.append("  (no riders yet)")
        for rider in riders:
            order_ids = ", ".join(str(o.id) for o in rider.orders) or "-"
            lines.append(
                f"  Rider #{rider.rider_id}: position=({rider.x}, {rider.y}) "
                f"status={rider.state_name()} speed={rider.speed} "
                f"orders={len(rider.orders)} [{order_ids}]"
                f"{' special-case' if rider.special_case else ''}"
            )
        return "\n".join(lines)

    def render_orders(self, orders: Sequence[Any]) -> str:
        """Render a table of every order with timing and assignment details.

        Args:
            orders: Orders to display.

        Returns:
            Multi-line table text.
        """
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4} | {'Start':>6} | {'Restaurant':<12} | {'Customer':<12} | "
            f"{'Distance':>8} | {'Time':>6} | {'Rider':>5} | Status"
        )
        lines = [header, "-" * len(header)]
        for o in orders:
            rest = f"({o.res_pos[0]},{o.res_pos[1]})"
            cust = f"({o.cus_pos[0]},{o.cus_pos[1]})"
            time_taken = "-" if o.time_taken is None else str(o.time_taken)
            rider = "-" if o.rider_id is None else str(o.rider_id)
            lines.append(
                f"{o.id:>4} | {o.start_time:>6} | {rest:<12} | {cust:<12} | "
                f"{o.distance:>8} | {time_taken:>6} | {rider:>5} | {o.status}"
            )
        return "\n".join(lines)

    def render_riders_log(self, riders: Sequence[Any]) -> str:
        """Render every recorded status change for all riders, in time order.

        Args:
            riders: Riders whose logs should be merged.

        Returns:
            Multi-line log text.
        """
        entries: List[dict] = []
        for rider in riders:
            entries.extend(rider.log)
        if not entries:
            return "No rider status records yet."
        entries.sort(key=lambda e: (e["time"], e["rider_id"]))
        lines = []
        for e in entries:
            order = "-" if e["order_id"] is None else str(e["order_id"])
            lines.append(
                f"t={e['time']:>5} rider #{e['rider_id']:<3} {e['event']:<22} "
                f"order={order:<5} at ({e['x']}, {e['y']})"
            )
        return "\n".join(lines)

    def render_route_summary(self, rider: Any, distance: int, ticks: int) -> str:
        """Render the speed and estimated travel time for a rider's route.

        Args:
            rider: The assigned rider.
            distance: Route length in units.
            ticks: Estimated ticks to complete the route.

        Returns:
            One-line summary.
        """
        return (
            f"Rider #{rider.rider_id} speed: {rider.speed} units/tick, "
            f"route distance: {distance} units, estimated time: {ticks} tick(s)."
        )
