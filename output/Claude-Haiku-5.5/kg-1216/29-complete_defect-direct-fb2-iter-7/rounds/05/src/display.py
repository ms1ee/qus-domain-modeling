"""Status displays and ASCII map visualization for the dispatch simulator.

Symbols: 'R' rider, 'S' restaurant, 'C' customer, '.' empty cell/node,
'#' street. All methods return strings so the caller decides where to print.
"""

from typing import Any, Dict, List, Sequence, Tuple

from path_planner import PathPlanner

Point = Tuple[int, int]


class DisplayManager:
    """Formats status tables, logs, route reports and maps as text."""

    SYM_RIDER = "R"
    SYM_RESTAURANT = "S"
    SYM_CUSTOMER = "C"
    SYM_EMPTY = "."
    SYM_STREET = "#"
    LEGEND = "Legend: R=rider  S=restaurant  C=customer  .=empty  #=street"

    def __init__(self) -> None:
        """Create the display manager for the standard 8x8 grid."""
        self.grid_size = PathPlanner.GRID_SIZE

    @staticmethod
    def _cell(point: Point) -> Tuple[int, int]:
        """Return the ``(col, row)`` cell index for a coordinate."""
        return PathPlanner.grid_index(point[0]), PathPlanner.grid_index(point[1])

    @staticmethod
    def _active(orders: Sequence[Any]) -> List[Any]:
        """Return orders that are not yet completed."""
        return [order for order in orders if order.status != "completed"]

    @staticmethod
    def _node(col: int, row: int) -> Point:
        """Return the center coordinate of a cell index pair."""
        return (col * PathPlanner.CELL_SIZE + PathPlanner.CENTER_OFFSET,
                row * PathPlanner.CELL_SIZE + PathPlanner.CENTER_OFFSET)

    # ----- 8x8 cell map ------------------------------------------------
    def render_grid(self, riders: Sequence[Any], orders: Sequence[Any]) -> str:
        """Render the 8x8 cell map with riders and active order locations.

        Args:
            riders: Riders to plot.
            orders: Orders whose restaurant and customer cells are plotted.

        Returns:
            Multi-line string of the map.
        """
        size = self.grid_size
        grid = [[self.SYM_EMPTY] * size for _ in range(size)]
        for order in self._active(orders):
            col, row = self._cell(order.res_pos)
            grid[row][col] = self.SYM_RESTAURANT
            col, row = self._cell(order.cus_pos)
            grid[row][col] = self.SYM_CUSTOMER
        for rider in riders:
            col, row = self._cell(rider.position)
            grid[row][col] = self.SYM_RIDER
        lines = ["Map (8x8 cells, each 100x100 units; x = column, y = row)"]
        lines.append("      " + " ".join(str(col) for col in range(size)))
        for row in reversed(range(size)):
            lines.append(f"y={row}  " + " ".join(grid[row]))
        lines.append(self.LEGEND)
        return "\n".join(lines)

    # ----- 15x15 line graph map ----------------------------------------
    def render_canvas(self, segments: Sequence[Tuple[Point, Point]],
                      markers: Sequence[Tuple[str, Point]]) -> str:
        """Draw segments and markers on a 15x15 canvas.

        Each cell center is a '.' node at even canvas coordinates. Segments
        join adjacent nodes through a '#' at the midpoint.

        Args:
            segments: Pairs of adjacent node centers to draw as streets.
            markers: ``(symbol, point)`` pairs drawn over nodes.

        Returns:
            Multi-line canvas string.
        """
        size = self.grid_size
        canvas_size = 2 * size - 1
        canvas = [[" "] * canvas_size for _ in range(canvas_size)]

        def to_canvas(point: Point) -> Tuple[int, int]:
            col, row = self._cell(point)
            return 2 * (size - 1 - row), 2 * col

        for row in range(size):
            for col in range(size):
                r, c = to_canvas(self._node(col, row))
                canvas[r][c] = self.SYM_EMPTY
        for start, end in segments:
            r1, c1 = to_canvas(start)
            r2, c2 = to_canvas(end)
            if (r1, c1) == (r2, c2):
                continue
            canvas[(r1 + r2) // 2][(c1 + c2) // 2] = self.SYM_STREET
        for symbol, point in markers:
            r, c = to_canvas(point)
            canvas[r][c] = symbol
        return "\n".join("".join(line) for line in canvas)

    def render_street_map(self, riders: Sequence[Any], orders: Sequence[Any]) -> str:
        """Render the full street network with riders and active orders."""
        size = self.grid_size
        segments: List[Tuple[Point, Point]] = []
        for row in range(size):
            for col in range(size):
                if col + 1 < size:
                    segments.append((self._node(col, row), self._node(col + 1, row)))
                if row + 1 < size:
                    segments.append((self._node(col, row), self._node(col, row + 1)))
        markers: List[Tuple[str, Point]] = []
        for order in self._active(orders):
            markers.append((self.SYM_RESTAURANT, order.res_node))
            markers.append((self.SYM_CUSTOMER, order.cus_node))
        for rider in riders:
            col, row = self._cell(rider.position)
            markers.append((self.SYM_RIDER, self._node(col, row)))
        return self.render_canvas(segments, markers)

    def render_route(self, route: Sequence[Point], markers: Sequence[Tuple[str, Point]]) -> str:
        """Render a route as a connected line-segment graph."""
        segments = list(zip(route, route[1:]))
        return self.render_canvas(segments, markers)

    # ----- text reports ------------------------------------------------
    def format_status(self, tick: int, funds: int, riders: Sequence[Any],
                      orders: Sequence[Any]) -> str:
        """Return the system snapshot: funds, riders, states and order lists."""
        active = self._active(orders)
        lines = [
            f"=== System Status (tick {tick}) ===",
            f"System funds: {funds}",
            f"Riders: {len(riders)}    Active orders: {len(active)}",
        ]
        for rider in riders:
            col, row = self._cell(rider.position)
            order_ids = ", ".join(str(order.id) for order in rider.orders) or "-"
            lines.append(
                f"  Rider #{rider.rider_id}: state={rider.state_name} ({rider.state}) "
                f"pos=({rider.x},{rider.y}) cell=({col},{row}) speed={rider.speed} "
                f"orders=[{order_ids}] special_case={rider.special_case}"
            )
        if not riders:
            lines.append("  No riders on duty.")
        return "\n".join(lines)

    def format_orders(self, orders: Sequence[Any]) -> str:
        """Return a table of all orders with timing and efficiency data."""
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Dist':>6} {'Taken':>6} {'Rider':>6} {'Status':<11}")
        lines = [header, "-" * len(header)]
        for order in orders:
            taken = "-" if order.time_taken is None else str(order.time_taken)
            start = "-" if order.start_time is None else str(order.start_time)
            rider = "-" if order.rider_id is None else str(order.rider_id)
            restaurant = f"({order.res_pos[0]},{order.res_pos[1]})"
            customer = f"({order.cus_pos[0]},{order.cus_pos[1]})"
            lines.append(
                f"{order.id:>4} {start:>6} {restaurant:>12} {customer:>12} "
                f"{order.distance:>6} {taken:>6} {rider:>6} {order.status:<11}"
            )
        return "\n".join(lines)

    def format_rider_logs(self, riders: Sequence[Any]) -> str:
        """Return every recorded status change for every rider."""
        if not riders:
            return "No riders on duty."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} (current state: {rider.state_name})")
            if not rider.log:
                lines.append("  (no records)")
            for entry in rider.log:
                order_id = "-" if entry["order_id"] is None else entry["order_id"]
                lines.append(
                    f"  t={entry['time']:>5}  {entry['event']:<22} order={order_id:<4} "
                    f"pos=({entry['x']},{entry['y']}) "
                    f"state={Rider_state_name(entry['state'])}"
                )
        return "\n".join(lines)

    def format_order_result(self, result: Dict[str, Any]) -> str:
        """Return the report shown after an order is accepted."""
        order = result["order"]
        rider = result["rider"]
        route = result["route"]
        res_cell = self._cell(order.res_pos)
        cus_cell = self._cell(order.cus_pos)
        markers: List[Tuple[str, Point]] = [
            (self.SYM_RIDER, route[0]),
            (self.SYM_RESTAURANT, order.res_node),
            (self.SYM_CUSTOMER, order.cus_node),
        ]
        lines = [
            f"Order #{order.id} accepted.",
            f"Restaurant: input ({order.res_pos[0]},{order.res_pos[1]}) -> "
            f"grid cell {res_cell}, center {order.res_node}",
            f"Customer:   input ({order.cus_pos[0]},{order.cus_pos[1]}) -> "
            f"grid cell {cus_cell}, center {order.cus_node}",
            f"New rider added: {'yes' if result['new_rider'] else 'no'}",
            f"Assigned rider: #{rider.rider_id} (speed {rider.speed} units/tick)",
            f"Route length: {result['distance']} units; "
            f"estimated time: {result['eta']} ticks",
            "Route map (rider -> restaurant -> customer):",
            self.render_route(route, markers),
            self.LEGEND,
        ]
        return "\n".join(lines)


def Rider_state_name(state: int) -> str:
    """Return the readable name for a rider state integer."""
    names = {0: "idle", 1: "picking up", 2: "delivering"}
    return names.get(state, "unknown")
