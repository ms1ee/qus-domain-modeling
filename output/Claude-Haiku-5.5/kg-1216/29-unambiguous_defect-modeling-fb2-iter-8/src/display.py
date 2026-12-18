"""Status display and ASCII map rendering."""

from __future__ import annotations

from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from grid import MAP_SIZE, cell_center, cell_index
from order_model import Order
from path_planner import Route
from rider import Rider

Point = Tuple[int, int]

STEP = 50                      # each canvas character covers 50 units
CANVAS = MAP_SIZE // STEP + 1  # 17 characters per side


class DisplayManager:
    """Renders status text, order tables and the ASCII map."""

    def __init__(self, system: object) -> None:
        """Bind the display to a SystemManager.

        Args:
            system: The SystemManager whose state is displayed.
        """
        self.system = system
        self.map_symbols: Dict[str, str] = {
            "empty": ".",
            "street_h": "-",
            "street_v": "|",
            "intersection": "+",
            "restaurant": "M",
            "customer": "C",
            "rider": "R",
            "route": "*",
        }

    # ------------------------------------------------------------------ #
    # Map
    # ------------------------------------------------------------------ #
    @staticmethod
    def _to_canvas(x: int, y: int) -> Tuple[int, int]:
        """Convert a map point to (row, col) on the character canvas."""
        col = min(max(x // STEP, 0), CANVAS - 1)
        row = CANVAS - 1 - min(max(y // STEP, 0), CANVAS - 1)
        return row, col

    def _base_canvas(self) -> List[List[str]]:
        """Build the empty street canvas (all grid lines are streets)."""
        symbols = self.map_symbols
        canvas: List[List[str]] = []
        for row in range(CANVAS):
            line = []
            for col in range(CANVAS):
                node_col = col % 2 == 0
                node_row = row % 2 == 0
                if node_col and node_row:
                    line.append(symbols["intersection"])
                elif node_col:
                    line.append(symbols["street_v"])
                elif node_row:
                    line.append(symbols["street_h"])
                else:
                    line.append(symbols["empty"])
            canvas.append(line)
        return canvas

    @staticmethod
    def _segment_points(a: Point, b: Point) -> Iterable[Point]:
        """Yield sample points along an axis-aligned segment from a to b."""
        length = abs(b[0] - a[0]) + abs(b[1] - a[1])
        steps = max(1, length // STEP)
        for i in range(steps + 1):
            x = a[0] + (b[0] - a[0]) * i // steps
            y = a[1] + (b[1] - a[1]) * i // steps
            yield x, y

    def _draw_route(self, canvas: List[List[str]], points: Sequence[Point]) -> None:
        """Draw a connected polyline of route waypoints with '*'."""
        symbol = self.map_symbols["route"]
        for a, b in zip(points, points[1:]):
            for x, y in self._segment_points(a, b):
                row, col = self._to_canvas(x, y)
                if canvas[row][col] not in (self.map_symbols["restaurant"],
                                            self.map_symbols["customer"],
                                            self.map_symbols["rider"]):
                    canvas[row][col] = symbol

    def render_map(self, routes: Optional[Sequence[Sequence[Point]]] = None,
                   orders: Optional[Iterable[Order]] = None,
                   riders: Optional[Iterable[Rider]] = None) -> str:
        """Render the 8x8 grid as ASCII art.

        Args:
            routes: Optional list of waypoint lists to draw as '*' lines.
            orders: Orders to mark; defaults to all active orders.
            riders: Riders to mark; defaults to all riders in the system.

        Returns:
            Multi-line string containing the map and a legend.
        """
        canvas = self._base_canvas()
        for route in routes or []:
            self._draw_route(canvas, route)
        if orders is None:
            orders = self.system.order_manager.active_orders()
        for order in orders:
            r, c = self._to_canvas(*order.res_pos)
            canvas[r][c] = self.map_symbols["restaurant"]
            r, c = self._to_canvas(*order.cus_pos)
            canvas[r][c] = self.map_symbols["customer"]
        if riders is None:
            riders = self.system.riders
        for rider in riders:
            r, c = self._to_canvas(rider.x, rider.y)
            canvas[r][c] = self.map_symbols["rider"]

        lines = ["     " + "".join(
            str(col // 2) if col % 2 == 0 else " " for col in range(CANVAS))]
        lines.append("     " + "-" * CANVAS)
        for row in range(CANVAS):
            y_value = MAP_SIZE - row * STEP
            label = f"{y_value:>4}" if row % 2 == 0 else "    "
            lines.append(f"{label} " + "".join(canvas[row]))
        lines.append("")
        lines.append("x header: hundreds of units. Legend: "
                     f"{self.map_symbols['intersection']} intersection  "
                     f"{self.map_symbols['street_h']}/{self.map_symbols['street_v']} street  "
                     f"{self.map_symbols['empty']} cell center  "
                     f"{self.map_symbols['restaurant']} restaurant  "
                     f"{self.map_symbols['customer']} customer  "
                     f"{self.map_symbols['rider']} rider  "
                     f"{self.map_symbols['route']} route")
        return "\n".join(lines)

    # ------------------------------------------------------------------ #
    # Text reports
    # ------------------------------------------------------------------ #
    def format_status(self) -> str:
        """Return the system snapshot: funds, riders and their orders."""
        system = self.system
        riders = system.riders
        lines = [
            f"Simulation tick : {system.current_tick}",
            f"System funds    : {system.funds}",
            f"Riders          : {len(riders)} (max {system.config.max_riders})",
            f"Active orders   : {len(system.order_manager.active_orders())}",
            f"Waiting orders  : {len(system.order_manager.pending)}",
        ]
        if riders:
            lines.append("")
            for rider in riders:
                order_ids = ", ".join(f"#{o.id}" for o in rider.orders) or "none"
                lines.append(
                    f"Rider #{rider.rider_id:<3} pos=({rider.x:>3},{rider.y:>3}) "
                    f"speed={rider.speed:<4} state={rider.state_name:<10} "
                    f"orders={order_ids} special_case={rider.special_case}")
        return "\n".join(lines)

    def format_orders(self) -> str:
        """Return a table of every order with timing and rider data."""
        orders = self.system.order_manager.orders
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Dist':>6} {'Taken':>6} {'Rider':>6} {'Status':<12}")
        lines = [header, "-" * len(header)]
        for order in orders:
            restaurant = f"({order.res_pos[0]},{order.res_pos[1]})"
            customer = f"({order.cus_pos[0]},{order.cus_pos[1]})"
            taken = str(order.time_taken) if order.time_taken is not None else "-"
            rider = f"#{order.rider_id}" if order.rider_id is not None else "-"
            lines.append(
                f"{order.id:>4} {order.start_time:>6} {restaurant:>12} "
                f"{customer:>12} {order.distance:>6} {taken:>6} {rider:>6} "
                f"{order.status:<12}")
        return "\n".join(lines)

    def format_rider_log(self) -> str:
        """Return every recorded status change of all riders, by time."""
        entries = []
        for rider in self.system.riders:
            entries.extend(rider.log)
        if not entries:
            return "No status changes recorded."
        entries.sort(key=lambda e: (e["tick"], e["rider_id"]))
        lines = []
        for e in entries:
            order_text = f"order #{e['order_id']}" if e["order_id"] is not None else "-"
            lines.append(
                f"[tick {e['tick']:>5}] Rider #{e['rider_id']:<3} "
                f"{e['event']:<20} {order_text:<12} "
                f"state {e['from_state']}->{e['to_state']} "
                f"at ({e['x']},{e['y']})")
        return "\n".join(lines)

    def format_dispatch_result(self, result: "DispatchResult") -> str:  # noqa: F821
        """Return the text shown after the 'start' command.

        Includes grid coordinates, recruitment status, the assigned rider and
        the route map with speed and estimated time.
        """
        order = result.order
        rx, ry = order.res_pos
        cx, cy = order.cus_pos
        lines: List[str] = []
        if result.queued:
            lines.append(f"Order #{order.id} queued: no rider has spare capacity yet.")
        else:
            lines.append(f"Order #{order.id} accepted by Rider #{result.rider.rider_id}.")
        lines.append(f"Restaurant: point ({rx}, {ry}) cell {cell_index(rx, ry)} "
                     f"center {cell_center(rx, ry)}")
        lines.append(f"Customer  : point ({cx}, {cy}) cell {cell_index(cx, cy)} "
                     f"center {cell_center(cx, cy)}")
        lines.append(f"New rider recruited: {'yes' if result.new_rider else 'no'}")
        lines.append(f"System funds: {self.system.funds}")
        if result.rider is not None:
            rider = result.rider
            lines.append(f"Rider #{rider.rider_id}: position ({rider.x}, {rider.y}), "
                         f"state {rider.state_name}, active orders {rider.load}")
        if result.route is not None and result.rider is not None:
            route = result.route
            lines.append(f"Speed: {result.rider.speed} units/tick | "
                         f"Route length: {route.length} units | "
                         f"Estimated time: {route.estimated_ticks} ticks")
            lines.append("Route map:")
            lines.append(self.render_map(routes=[route.waypoints]))
        return "\n".join(lines)
