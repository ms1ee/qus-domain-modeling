"""Status displays and ASCII map rendering."""

from typing import Any, Iterable, List, Optional, Sequence, Tuple

from path_planner import CELL_SIZE, MAP_SIZE, NODES_PER_SIDE
from rider import STATE_NAMES

Point = Tuple[int, int]


class DisplayManager:
    """Renders the simulation state as text for the command line."""

    def __init__(self) -> None:
        """Set up the symbol mapping used by the ASCII map."""
        self.symbol_rider = "R"
        self.symbol_restaurant = "M"
        self.symbol_customer = "C"
        self.symbol_intersection = "+"
        self.symbol_street = "-"
        self.symbol_vertical_street = "|"
        self.symbol_empty = " "
        self.symbol_route_horizontal = "="
        self.symbol_route_vertical = ":"

    @staticmethod
    def _col(x: int) -> int:
        """Map an x coordinate to a canvas column (0..16)."""
        return (int(x) + CELL_SIZE // 4) // (CELL_SIZE // 2)

    @staticmethod
    def _row(y: int) -> int:
        """Map a y coordinate to a canvas row (0..16), top row = y 800."""
        return (MAP_SIZE - int(y) + CELL_SIZE // 4) // (CELL_SIZE // 2)

    def render_map(self, riders: Iterable[Any] = (), orders: Iterable[Any] = (),
                   route_points: Optional[Sequence[Point]] = None) -> str:
        """Render the 8x8 cell street map with riders, orders and a route.

        Args:
            riders: Riders to mark with the rider symbol.
            orders: Orders whose restaurant and customer points are marked.
            route_points: Optional lattice path drawn as a connected line.

        Returns:
            Multi-line string of the map.
        """
        size = (NODES_PER_SIDE - 1) * 2 + 1
        canvas = [[self.symbol_empty] * size for _ in range(size)]
        for i in range(NODES_PER_SIDE):
            for j in range(NODES_PER_SIDE):
                row, col = self._row(j * CELL_SIZE), self._col(i * CELL_SIZE)
                canvas[row][col] = self.symbol_intersection
                if i < NODES_PER_SIDE - 1:
                    canvas[row][col + 1] = self.symbol_street
                if j < NODES_PER_SIDE - 1:
                    canvas[row - 1][col] = self.symbol_vertical_street
        if route_points:
            self._draw_route(canvas, route_points)
        for order in orders:
            if getattr(order, "status", "") == "completed":
                continue
            rx, ry = order.res_pos
            cx, cy = order.cus_pos
            canvas[self._row(ry)][self._col(rx)] = self.symbol_restaurant
            canvas[self._row(cy)][self._col(cx)] = self.symbol_customer
        for rider in riders:
            canvas[self._row(rider.y)][self._col(rider.x)] = self.symbol_rider
        return self._frame(canvas)

    def _draw_route(self, canvas: List[List[str]], points: Sequence[Point]) -> None:
        """Draw connected axis-aligned segments of a route onto the canvas."""
        for a, b in zip(points, points[1:]):
            if a[1] == b[1]:
                row = self._row(a[1])
                c0, c1 = sorted((self._col(a[0]), self._col(b[0])))
                for col in range(c0, c1 + 1):
                    canvas[row][col] = self.symbol_route_horizontal
            elif a[0] == b[0]:
                col = self._col(a[0])
                r0, r1 = sorted((self._row(a[1]), self._row(b[1])))
                for row in range(r0, r1 + 1):
                    canvas[row][col] = self.symbol_route_vertical

    @staticmethod
    def _frame(canvas: List[List[str]]) -> str:
        """Add y-axis labels to the canvas and join it into a string."""
        lines = []
        for idx, row in enumerate(canvas):
            label = f"{MAP_SIZE - idx * (CELL_SIZE // 2):>4} " if idx % 2 == 0 else "     "
            lines.append(label + "".join(row).rstrip())
        lines.append("     x: 0 (left) .. 800 (right), '+' marks every 100 units")
        lines.append("     Legend: R rider, M restaurant, C customer, + intersection, "
                     "- | street, = : route")
        return "\n".join(lines)

    def render_status(self, funds: int, riders: Sequence[Any], tick: int) -> str:
        """Return a snapshot of funds and rider states."""
        lines = [
            f"=== System Status (tick {tick}) ===",
            f"Funds: {funds}",
            f"Riders: {len(riders)}",
        ]
        if riders:
            lines.append(self.render_rider_table(riders))
        else:
            lines.append("No riders on duty.")
        return "\n".join(lines)

    @staticmethod
    def render_rider_table(riders: Sequence[Any]) -> str:
        """Return a table with each rider's location, state and orders."""
        header = (f"{'ID':<5}{'State':<13}{'Position':<14}{'Speed':<7}"
                  f"{'Orders':<8}Order IDs")
        lines = [header]
        for rider in riders:
            state = STATE_NAMES.get(rider.state, "unknown")
            order_ids = ",".join(str(o.id) for o in rider.orders) or "-"
            lines.append(
                f"{rider.rider_id:<5}{state:<13}"
                f"{'(' + str(rider.x) + ',' + str(rider.y) + ')':<14}"
                f"{rider.speed:<7}{len(rider.orders):<8}{order_ids}"
            )
        return "\n".join(lines)

    @staticmethod
    def render_orders(orders: Sequence[Any]) -> str:
        """Return a table with details of every order."""
        if not orders:
            return "No orders yet."
        header = (f"{'ID':<5}{'Start':<7}{'Restaurant':<13}{'Customer':<13}"
                  f"{'Dist':<7}{'Time':<7}{'Rider':<7}Status")
        lines = [header]
        for o in orders:
            time_text = "-" if o.time_taken is None else str(o.time_taken)
            rider_text = "-" if o.rider_id is None else str(o.rider_id)
            lines.append(
                f"{o.id:<5}{o.start_time:<7}"
                f"{str(o.res_pos):<13}{str(o.cus_pos):<13}"
                f"{o.distance:<7}{time_text:<7}{rider_text:<7}{o.status}"
            )
        return "\n".join(lines)

    @staticmethod
    def render_rider_logs(riders: Sequence[Any]) -> str:
        """Return every recorded status change of all riders in time order."""
        entries = []
        for rider in riders:
            entries.extend(rider.log)
        if not entries:
            return "No rider status records."
        entries.sort(key=lambda e: (e["tick"], e["rider_id"]))
        lines = []
        for e in entries:
            order_text = "-" if e["order_id"] is None else str(e["order_id"])
            state = STATE_NAMES.get(e["state"], "unknown")
            lines.append(
                f"[t={e['tick']:>5}] rider {e['rider_id']:>3} "
                f"{e['event']:<22} order={order_text:<5} "
                f"at ({e['x']},{e['y']}) state={state}"
            )
        return "\n".join(lines)
