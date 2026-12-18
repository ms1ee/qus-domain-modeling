"""Display helpers: ASCII map rendering and text reports."""

from typing import Dict, Iterable, List, Sequence, Tuple

from path_planner import GRID_SIZE, grid_index

Point = Tuple[int, int]
Cell = Tuple[int, int]


def _cell_of(point: Sequence[int]) -> Cell:
    """Return the (column, row) grid cell index of a coordinate point."""
    return (grid_index(point[0]), grid_index(point[1]))


def _path_cells(a: Cell, b: Cell) -> List[Cell]:
    """Return the cells visited walking from ``a`` to ``b`` (x first, then y)."""
    x, y = a
    tx, ty = b
    cells = [(x, y)]
    while x != tx:
        x += 1 if tx > x else -1
        cells.append((x, y))
    while y != ty:
        y += 1 if ty > y else -1
        cells.append((x, y))
    return cells


class DisplayManager:
    """Renders the 8x8 ASCII map and status reports.

    The canvas has a node for every grid cell and a character between
    adjacent nodes for each street segment.

    Symbols:
        R rider, S restaurant, C customer, '.' empty cell,
        '#' street, '*' planned route.
    """

    MAP_SYMBOLS = {
        "rider": "R",
        "restaurant": "S",
        "customer": "C",
        "empty": ".",
        "street": "#",
        "route": "*",
    }
    LEGEND = "R=rider S=restaurant C=customer .=cell #=street *=route"

    def __init__(self) -> None:
        """Create the display manager with default symbols."""
        self.map_symbols: Dict[str, str] = dict(self.MAP_SYMBOLS)
        self._size = 2 * GRID_SIZE - 1

    # ------------------------------------------------------------------ #
    # Canvas helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def _row(cy: int) -> int:
        """Canvas row of grid row ``cy`` (row 0 is the top, highest y)."""
        return 2 * (GRID_SIZE - 1 - cy)

    @staticmethod
    def _col(cx: int) -> int:
        """Canvas column of grid column ``cx``."""
        return 2 * cx

    def _base_canvas(self) -> List[List[str]]:
        """Create the empty street lattice canvas."""
        size = self._size
        canvas = [[" "] * size for _ in range(size)]
        for cy in range(GRID_SIZE):
            for cx in range(GRID_SIZE):
                canvas[self._row(cy)][self._col(cx)] = self.map_symbols["empty"]
        for cy in range(GRID_SIZE):
            for cx in range(GRID_SIZE - 1):
                canvas[self._row(cy)][self._col(cx) + 1] = self.map_symbols["street"]
        for cy in range(GRID_SIZE - 1):
            for cx in range(GRID_SIZE):
                canvas[self._row(cy) - 1][self._col(cx)] = self.map_symbols["street"]
        return canvas

    def _draw_route(self, canvas: List[List[str]], points: Iterable[Sequence[int]]) -> None:
        """Draw connected route segments on the canvas using route symbols."""
        cells = [_cell_of(p) for p in points]
        if not cells:
            return
        seq: List[Cell] = [cells[0]]
        for a, b in zip(cells, cells[1:]):
            seq.extend(_path_cells(a, b)[1:])
        symbol = self.map_symbols["route"]
        for s, t in zip(seq, seq[1:]):
            if s[1] == t[1]:
                canvas[self._row(s[1])][self._col(min(s[0], t[0])) + 1] = symbol
            else:
                canvas[self._row(min(s[1], t[1])) - 1][self._col(s[0])] = symbol
        for cx, cy in seq:
            canvas[self._row(cy)][self._col(cx)] = symbol

    def _place_markers(self, canvas: List[List[str]], markers: Dict[Cell, str]) -> None:
        """Place symbols on grid nodes."""
        for (cx, cy), symbol in markers.items():
            canvas[self._row(cy)][self._col(cx)] = symbol

    def _render_canvas(self, canvas: List[List[str]], title: str) -> str:
        """Convert the canvas to a printable string with axis labels."""
        size = self._size
        lines = [title]
        header = "    " + "".join(
            str(c // 2) if c % 2 == 0 else " " for c in range(size)
        )
        lines.append(header)
        for r in range(size):
            label = str(GRID_SIZE - 1 - r // 2) if r % 2 == 0 else " "
            lines.append(f"{label:>3} " + "".join(canvas[r]))
        lines.append("    x = column index, y = row index (top is highest y)")
        lines.append("    " + self.LEGEND)
        return "\n".join(lines)

    # ------------------------------------------------------------------ #
    # Public renderers
    # ------------------------------------------------------------------ #
    def render_map(self, riders, orders, tick=None) -> str:
        """Render the current city map with riders and active orders.

        Args:
            riders: Iterable of Rider objects.
            orders: Iterable of Order objects; completed orders are hidden.
            tick: Optional current tick for the title.

        Returns:
            The map as a multi-line string.
        """
        markers: Dict[Cell, str] = {}
        for order in orders:
            if order.status == "completed":
                continue
            markers[_cell_of(order.res_center)] = self.map_symbols["restaurant"]
            markers[_cell_of(order.cus_center)] = self.map_symbols["customer"]
        for rider in riders:
            markers[_cell_of(rider.position)] = self.map_symbols["rider"]
        canvas = self._base_canvas()
        self._place_markers(canvas, markers)
        title = "Dispatch map" if tick is None else f"Dispatch map at tick {tick}"
        return self._render_canvas(canvas, title)

    def render_route_map(self, points: Sequence[Sequence[int]], labels: Dict[Point, str]) -> str:
        """Render a route as a connected line graph.

        Args:
            points: Ordered route points starting at the rider position.
            labels: Mapping from a point to the symbol shown at its cell.

        Returns:
            The route map as a multi-line string.
        """
        canvas = self._base_canvas()
        self._draw_route(canvas, points)
        markers = {_cell_of(p): sym for p, sym in labels.items()}
        self._place_markers(canvas, markers)
        return self._render_canvas(canvas, "Route map")

    def render_start_result(self, result: dict) -> str:
        """Format the result returned by ``SystemManager.start_order``."""
        lines = []
        restaurant = result["restaurant"]
        customer = result["customer"]
        lines.append(f"Order #{result['order_id']} created.")
        lines.append(f"Restaurant grid point: ({restaurant[0]}, {restaurant[1]})")
        lines.append(f"Customer grid point:   ({customer[0]}, {customer[1]})")
        lines.append(f"New rider added: {'yes' if result['new_rider'] else 'no'}")
        if result["rider_id"] is None:
            lines.append(
                "No rider available: the order is pending and will be "
                "assigned on a later tick."
            )
            return "\n".join(lines)
        route = result["route"]
        lines.append(
            f"Assigned rider: #{result['rider_id']} (speed {result['speed']} units/tick)"
        )
        lines.append(
            f"Estimated time: {result['estimated_ticks']} tick(s), "
            f"route distance {route.total_distance} units (approximate)"
        )
        points = result["points"]
        labels: Dict[Point, str] = {points[0]: "R"}
        labels[tuple(restaurant)] = "S"
        labels[tuple(customer)] = "C"
        lines.append(self.render_route_map(points, labels))
        return "\n".join(lines)

    def render_status(self, manager) -> str:
        """Render the system status snapshot."""
        riders = manager.riders
        lines = [
            f"Simulation tick: {manager.current_tick}",
            f"System funds: {manager.funds}",
            f"Riders: {len(riders)}",
            f"Pending orders: {len(manager.order_manager.pending)}",
        ]
        for rider in riders:
            order_text = ", ".join(f"#{o.id}({o.status})" for o in rider.orders) or "none"
            lines.append(
                f"  Rider #{rider.rider_id}: {rider.state_name:<11} "
                f"pos=({rider.x},{rider.y}) speed={rider.speed} orders={order_text}"
            )
        issues = manager.check_consistency()
        if issues:
            lines.append("Consistency issues:")
            lines.extend(f"  - {issue}" for issue in issues)
        else:
            lines.append("Consistency: OK")
        return "\n".join(lines)

    def render_orders(self, orders) -> str:
        """Render a table of all orders."""
        orders = list(orders)
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Dist':>6} {'Taken':>6} {'Rider':>6} {'Status':<11}"
        )
        lines = [header, "-" * len(header)]
        for o in orders:
            rider_text = f"#{o.assigned_rider_id}" if o.assigned_rider_id is not None else "-"
            taken = str(o.time_taken) if o.time_taken is not None else "-"
            lines.append(
                f"{o.id:>4} {o.start_time:>6} "
                f"{('(' + str(o.restaurant_x) + ',' + str(o.restaurant_y) + ')'):>12} "
                f"{('(' + str(o.customer_x) + ',' + str(o.customer_y) + ')'):>12} "
                f"{o.distance:>6} {taken:>6} {rider_text:>6} {o.status:<11}"
            )
        return "\n".join(lines)

    def render_rider_log(self, riders) -> str:
        """Render every recorded rider status change in time order."""
        entries = [entry for rider in riders for entry in rider.log]
        if not entries:
            return "No rider activity recorded."
        entries.sort(key=lambda e: (e["tick"], e["rider_id"]))
        lines = []
        for e in entries:
            order_text = f"order #{e['order_id']}" if e["order_id"] is not None else "-"
            lines.append(
                f"tick {e['tick']:>4} | Rider #{e['rider_id']:<3} | "
                f"{e['event']:<22} | {order_text:<12} | "
                f"pos ({e['x']},{e['y']}) | state {e['state']}"
            )
        return "\n".join(lines)
