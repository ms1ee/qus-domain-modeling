"""Display manager: ASCII map, status, order table, route, and event views.

Map rendering uses a 17x17 character canvas. Each character represents 50
map units, so grid streets (multiples of 100) fall on even indices and cell
centers (100*i + 50) fall on odd indices. Streets are drawn as '#', cell
interiors as '.', riders as 'R', restaurants as 'S', customers as 'C', and
planned routes as '*'.
"""

from __future__ import annotations

from typing import Iterable, List, Optional, Sequence, Tuple

from config import CELL_SIZE, GRID_SIZE
from order_model import STATUS_COMPLETED, Order
from path_planner import Route
from rider import STATE_NAMES, Rider

SYMBOL_RIDER = "R"
SYMBOL_RESTAURANT = "S"
SYMBOL_CUSTOMER = "C"
SYMBOL_EMPTY = "."
SYMBOL_STREET = "#"
SYMBOL_ROUTE = "*"

Point = Tuple[int, int]


class DisplayManager:
    """Builds textual views of the simulation for the command line."""

    def __init__(self) -> None:
        """Set up symbols and canvas geometry."""
        self.symbol_rider = SYMBOL_RIDER
        self.symbol_restaurant = SYMBOL_RESTAURANT
        self.symbol_customer = SYMBOL_CUSTOMER
        self.symbol_empty = SYMBOL_EMPTY
        self.symbol_street = SYMBOL_STREET
        self.canvas_size = 2 * GRID_SIZE + 1
        self.step = CELL_SIZE // 2

    def to_index(self, value: int) -> int:
        """Convert a map coordinate to a canvas index."""
        idx = (value + self.step // 2) // self.step
        return min(max(idx, 0), self.canvas_size - 1)

    def _blank_canvas(self) -> List[List[str]]:
        """Return a canvas with streets drawn and cell interiors empty."""
        n = self.canvas_size
        return [
            [SYMBOL_STREET if (ix % 2 == 0 or iy % 2 == 0) else SYMBOL_EMPTY
             for ix in range(n)]
            for iy in range(n)
        ]

    def _put(self, canvas: List[List[str]], point: Point, symbol: str) -> None:
        """Place a symbol at the canvas position of a map point."""
        canvas[self.to_index(point[1])][self.to_index(point[0])] = symbol

    def _draw_polyline(self, canvas: List[List[str]], points: Sequence[Point]) -> None:
        """Draw connected axis-aligned segments as route symbols."""
        for (ax, ay), (bx, by) in zip(points, points[1:]):
            ia_x, ia_y = self.to_index(ax), self.to_index(ay)
            ib_x, ib_y = self.to_index(bx), self.to_index(by)
            if ia_x == ib_x:
                for iy in range(min(ia_y, ib_y), max(ia_y, ib_y) + 1):
                    canvas[iy][ia_x] = SYMBOL_ROUTE
            elif ia_y == ib_y:
                for ix in range(min(ia_x, ib_x), max(ia_x, ib_x) + 1):
                    canvas[ia_y][ix] = SYMBOL_ROUTE
            else:
                canvas[ia_y][ia_x] = SYMBOL_ROUTE
                canvas[ib_y][ib_x] = SYMBOL_ROUTE

    def render_map(self, riders: Iterable[Rider], orders: Iterable[Order] = (),
                   route_points: Optional[Sequence[Point]] = None) -> str:
        """Render the ASCII map showing riders, active orders, and an optional route.

        Args:
            riders: Riders to plot.
            orders: Orders whose restaurant/customer locations are plotted
                (completed orders are skipped).
            route_points: Optional polyline (start point followed by waypoints).

        Returns:
            Multi-line string containing the map and legend.
        """
        canvas = self._blank_canvas()
        if route_points:
            self._draw_polyline(canvas, route_points)
        for order in orders:
            if order.status == STATUS_COMPLETED:
                continue
            self._put(canvas, order.restaurant, self.symbol_restaurant)
            self._put(canvas, order.customer, self.symbol_customer)
        for rider in riders:
            self._put(canvas, rider.position, self.symbol_rider)
        lines = []
        for iy in reversed(range(self.canvas_size)):
            label = f"{iy * self.step:>4} "
            lines.append(label + " ".join(canvas[iy]))
        lines.append("     x: 0 .. 800 (one column = 50 units; y increases upward)")
        lines.append("     Legend: R=rider S=restaurant C=customer .=cell #=street *=route")
        return "\n".join(lines)

    def render_status(self, system) -> str:
        """Render funds, tick, rider count, and per-rider details.

        Args:
            system: The SystemManager instance.
        """
        riders = system.riders
        lines = [
            f"Simulation tick : {system.current_tick}",
            f"System funds    : {system.funds}",
            f"Riders          : {len(riders)}",
            f"Pending orders  : {len(system.order_manager.pending)}",
        ]
        for rider in riders:
            order_ids = ", ".join(str(o.id) for o in rider.orders) or "-"
            lines.append(
                f"  Rider #{rider.rider_id:<3} state={STATE_NAMES[rider.state]:<11} "
                f"pos=({rider.x},{rider.y}) speed={rider.speed} orders=[{order_ids}]"
            )
        return "\n".join(lines)

    def render_orders(self, orders: Sequence[Order]) -> str:
        """Render a table of all orders.

        Args:
            orders: Orders to display.
        """
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Distance':>9} {'Time':>6} {'Rider':>6} {'Status':<10}")
        lines = [header, "-" * len(header)]
        for order in orders:
            time_taken = "-" if order.time_taken is None else str(order.time_taken)
            rider = "-" if order.rider_id is None else str(order.rider_id)
            lines.append(
                f"{order.id:>4} {order.start_time:>6} "
                f"{str((order.restaurant_x, order.restaurant_y)):>12} "
                f"{str((order.customer_x, order.customer_y)):>12} "
                f"{order.distance:>9.1f} {time_taken:>6} {rider:>6} {order.status:<10}"
            )
        return "\n".join(lines)

    def render_rider_log(self, riders: Sequence[Rider]) -> str:
        """Render every recorded status change for all riders, oldest first."""
        entries = []
        for rider in riders:
            for entry in rider.log:
                entries.append((entry["tick"], rider.rider_id, entry))
        if not entries:
            return "No rider events yet."
        entries.sort(key=lambda item: (item[0], item[1]))
        lines = []
        for tick, rider_id, entry in entries:
            order_text = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
            lines.append(
                f"[tick {tick:>4}] Rider #{rider_id:<3} {entry['event']:<20} "
                f"order={order_text:<5} at ({entry['x']},{entry['y']})"
            )
        return "\n".join(lines)

    def render_route(self, rider: Rider, route: Route, start: Point,
                     riders: Sequence[Rider], orders: Sequence[Order]) -> str:
        """Render the route summary and map for an assigned rider.

        Args:
            rider: The assigned rider.
            route: Planned route from the rider through restaurant and customer.
            start: Rider's starting position for the route.
            riders: All riders (for the map).
            orders: Orders (for the map).
        """
        header = [
            f"Route for rider #{rider.rider_id}: speed={rider.speed} units/tick",
            f"Total distance: {route.total_distance:.0f} units, "
            f"estimated time: {route.estimated_ticks} tick(s), "
            f"waypoints: {len(route.waypoints)}",
        ]
        polyline = [start] + list(route.waypoints)
        return "\n".join(header) + "\n" + self.render_map(riders, orders, polyline)

    @staticmethod
    def render_help() -> str:
        """Return the command reference text."""
        return (
            "Commands:\n"
            "  start [rx ry cx cy]  Place an order (restaurant then customer, 0-800).\n"
            "  status (st)          Show funds, tick, riders and their states.\n"
            "  orders (o)           Show all orders.\n"
            "  riders (r)           Show every rider status change event.\n"
            "  map (m)              Show the ASCII map.\n"
            "  tick [n] (t)         Advance the simulation n ticks (default 1).\n"
            "  history (hist)       Show command history.\n"
            "  !!                   Repeat the last command.\n"
            "  help (h, ?)          Show this help.\n"
            "  quit / exit (q, x)   Exit the program."
        )
