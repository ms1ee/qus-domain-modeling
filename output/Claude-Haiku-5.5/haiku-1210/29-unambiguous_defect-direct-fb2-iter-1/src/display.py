"""Status display and ASCII map visualization.

The map canvas has 17x17 characters. Canvas index ``col = x // 50`` and
``row = y // 50`` map a coordinate to a character, so street intersections
sit on even indices, streets are drawn as ``-`` and ``|``, and cell centers
(restaurant/customer locations) sit on odd-odd indices.
"""

from typing import Iterable, List, Sequence, Tuple

from path_planner import DISPLAY_STEP, MAP_MAX, Point
from rider import STATE_NAMES

CANVAS_SIZE = MAP_MAX // DISPLAY_STEP + 1


class DisplayManager:
    """Builds text output for the command-line interface."""

    INTERSECTION = "+"
    H_STREET = "-"
    V_STREET = "|"
    BLOCK = "."
    ROUTE = "*"
    RIDER = "@"
    RESTAURANT = "R"
    CUSTOMER = "C"

    _BASE_CHARS = {INTERSECTION, H_STREET, V_STREET, BLOCK}

    @staticmethod
    def _to_canvas(point: Point) -> Tuple[int, int]:
        """Convert a grid point to ``(row, col)`` canvas indices.

        Args:
            point: Grid point.

        Returns:
            Tuple ``(row, col)``.
        """
        return point[1] // DISPLAY_STEP, point[0] // DISPLAY_STEP

    def _blank_canvas(self) -> List[List[str]]:
        """Create the base street map.

        Returns:
            2D list of characters.
        """
        canvas: List[List[str]] = []
        for row in range(CANVAS_SIZE):
            line = []
            for col in range(CANVAS_SIZE):
                if row % 2 == 0 and col % 2 == 0:
                    line.append(self.INTERSECTION)
                elif row % 2 == 0:
                    line.append(self.H_STREET)
                elif col % 2 == 0:
                    line.append(self.V_STREET)
                else:
                    line.append(self.BLOCK)
            canvas.append(line)
        return canvas

    def render_map(self, riders: Iterable = (), orders: Iterable = (),
                   routes: Iterable[Sequence[Point]] = ()) -> str:
        """Render the 8x8 grid with riders, active orders and routes.

        Args:
            riders: Riders to draw.
            orders: Orders whose restaurant and customer should be drawn.
            routes: Sequences of route points to draw as ``*``.

        Returns:
            Multi-line string containing the map and a legend.
        """
        canvas = self._blank_canvas()
        for route in routes:
            for point in route:
                row, col = self._to_canvas(point)
                if canvas[row][col] in self._BASE_CHARS:
                    canvas[row][col] = self.ROUTE
        for order in orders:
            if order.status in ("completed", "rejected"):
                continue
            row, col = self._to_canvas(order.res_pos)
            canvas[row][col] = self.RESTAURANT
            row, col = self._to_canvas(order.cus_pos)
            canvas[row][col] = self.CUSTOMER
        for rider in riders:
            row, col = self._to_canvas(rider.position)
            canvas[row][col] = self.RIDER
        lines = ["".join(line) for line in canvas]
        legend = (
            "Legend: R restaurant  C customer  @ rider  * route  "
            "+ intersection  -/| street  . block"
        )
        return "\n".join(lines) + "\n" + legend

    def format_status(self, funds: int, tick: int, riders: Sequence) -> str:
        """Format the system status snapshot.

        Args:
            funds: Current fund balance.
            tick: Current simulated tick.
            riders: All riders.

        Returns:
            Multi-line status text.
        """
        lines = [
            f"Tick: {tick}",
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
        ]
        if not riders:
            lines.append("  (no riders yet)")
            return "\n".join(lines)
        lines.append(f"{'ID':>4} {'Position':>10} {'State':<12} "
                     f"{'Speed':>5} {'Orders':>6}  Order IDs")
        for rider in riders:
            pos = f"({rider.x},{rider.y})"
            ids = ", ".join(str(o.id) for o in rider.orders) or "-"
            lines.append(f"{rider.rider_id:>4} {pos:>10} "
                         f"{STATE_NAMES.get(rider.state, 'unknown'):<12} "
                         f"{rider.speed:>5} {len(rider.orders):>6}  {ids}")
        return "\n".join(lines)

    def format_orders(self, orders: Sequence) -> str:
        """Format the order table.

        Args:
            orders: Orders to display.

        Returns:
            Multi-line table text.
        """
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Dist':>5} {'Taken':>6} {'Rider':>6} {'Status':<12}")
        lines = [header]
        for o in orders:
            taken = "-" if o.time_taken is None else str(o.time_taken)
            rider = "-" if o.rider_id is None else str(o.rider_id)
            lines.append(
                f"{o.id:>4} {o.start_time:>6} "
                f"{str(tuple(o.res_pos)):>12} {str(tuple(o.cus_pos)):>12} "
                f"{o.distance:>5} {taken:>6} {rider:>6} {o.status:<12}")
        return "\n".join(lines)

    def format_rider_logs(self, riders: Sequence) -> str:
        """Format the status-change history of every rider.

        Args:
            riders: Riders whose logs are displayed.

        Returns:
            Multi-line log text.
        """
        if not riders:
            return "No riders yet."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider {rider.rider_id} "
                         f"(now {STATE_NAMES.get(rider.state, 'unknown')}, "
                         f"orders {len(rider.orders)}):")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else str(entry["order_id"])
                state = STATE_NAMES.get(entry["state"], "unknown")
                lines.append(
                    f"  t={entry['time']:>5}  {entry['event']:<22} "
                    f"order={order:<4} pos=({entry['x']},{entry['y']}) "
                    f"state={state}")
        return "\n".join(lines)
