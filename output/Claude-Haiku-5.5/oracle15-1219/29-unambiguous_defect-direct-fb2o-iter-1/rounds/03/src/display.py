"""Status reports and ASCII map rendering for the dispatch simulator.

Map symbols:
    +  street intersection     -  horizontal street segment
    |  vertical street segment M  restaurant
    C  customer               @  rider
    *  planned route          (space) empty space between streets
"""

import math
from typing import List, Optional, Sequence, Tuple

import globalvar
from order_model import Order
from path_planner import GRID_CELLS, MAP_SIZE, PathPlanner
from rider import STATE_NAMES, Rider

SYM_EMPTY = " "
SYM_INTERSECTION = "+"
SYM_H_STREET = "-"
SYM_V_STREET = "|"
SYM_RESTAURANT = "M"
SYM_CUSTOMER = "C"
SYM_RIDER = "@"
SYM_ROUTE = "*"

LEGEND = (
    "Legend: + intersection  - | street  M restaurant  "
    "C customer  @ rider  * route"
)

CELL_PIXELS = 50  # Each map character covers 50 units (two per street cell).


class DisplayManager:
    """Builds textual reports and the ASCII map of the system."""

    # ------------------------------------------------------------------
    # Map rendering
    # ------------------------------------------------------------------
    @staticmethod
    def _cell(point: Sequence[int]) -> Tuple[int, int]:
        """Convert a map coordinate to a (row, column) character index."""
        limit = MAP_SIZE // CELL_PIXELS
        x, y = int(point[0]), int(point[1])
        row = min(limit, max(0, y // CELL_PIXELS))
        col = min(limit, max(0, x // CELL_PIXELS))
        return row, col

    def _draw_line(self, canvas: List[List[str]], a: Sequence[int], b: Sequence[int], symbol: str) -> None:
        """Draw an axis-aligned line between two map points on the canvas."""
        r0, c0 = self._cell(a)
        r1, c1 = self._cell(b)
        for col in range(min(c0, c1), max(c0, c1) + 1):
            canvas[r0][col] = symbol
        for row in range(min(r0, r1), max(r0, r1) + 1):
            canvas[row][c1] = symbol

    def _place(self, canvas: List[List[str]], point: Sequence[int], symbol: str) -> None:
        """Place a single symbol at a map coordinate."""
        row, col = self._cell(point)
        canvas[row][col] = symbol

    def render_map(
        self,
        route_points: Optional[Sequence[Tuple[int, int]]] = None,
        show_orders: bool = True,
    ) -> str:
        """Render the 8x8 street grid as ASCII art.

        Args:
            route_points: Optional polyline ``[start, wp1, wp2, ...]`` drawn
                with the route symbol.
            show_orders: Whether to mark active restaurants and customers.

        Returns:
            Multi-line string containing the map and a legend.
        """
        size = GRID_CELLS * 2 + 1
        canvas = [[SYM_EMPTY] * size for _ in range(size)]
        for j in range(GRID_CELLS + 1):
            for i in range(GRID_CELLS + 1):
                canvas[2 * j][2 * i] = SYM_INTERSECTION
            for i in range(GRID_CELLS):
                canvas[2 * j][2 * i + 1] = SYM_H_STREET
        for j in range(GRID_CELLS):
            for i in range(GRID_CELLS + 1):
                canvas[2 * j + 1][2 * i] = SYM_V_STREET

        if route_points:
            for a, b in zip(route_points, route_points[1:]):
                self._draw_line(canvas, a, b, SYM_ROUTE)

        if show_orders:
            for order in globalvar.get_value("orders", []) or []:
                if order.status in ("assigned", "picking_up", "delivering"):
                    self._place(canvas, order.res_pos, SYM_RESTAURANT)
                    self._place(canvas, order.cus_pos, SYM_CUSTOMER)

        for rider in globalvar.get_value("riders", []) or []:
            self._place(canvas, rider.pos(), SYM_RIDER)

        header_chars = [SYM_EMPTY] * size
        for i in range(GRID_CELLS + 1):
            header_chars[2 * i] = str(i)
        lines = ["Map (rows = y/100, columns = x/100)"]
        lines.append("   " + "".join(header_chars))
        for row in range(size):
            label = str(row // 2) if row % 2 == 0 else " "
            lines.append(f"{label:>2} " + "".join(canvas[row]))
        lines.append(LEGEND)
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Text reports
    # ------------------------------------------------------------------
    def status_report(self) -> str:
        """Return the system snapshot: funds, tick and every rider's state."""
        riders = globalvar.get_value("riders", []) or []
        orders = globalvar.get_value("orders", []) or []
        config = globalvar.get_value("config", {}) or {}
        active = sum(1 for o in orders if o.status in ("assigned", "picking_up", "delivering"))
        lines = [
            "=== System Status ===",
            f"Tick: {globalvar.get_value('tick', 0)}",
            f"Funds: {globalvar.get_value('funds', 0)}",
            f"Riders: {len(riders)} / {config.get('max_riders', '?')}",
            f"Active orders: {active}",
        ]
        if not riders:
            lines.append("No riders recruited yet.")
        for rider in riders:
            ids = [str(o.id) for o in rider.orders if o.status != "completed"]
            order_text = f"[{', '.join(ids)}]" if ids else "[]"
            lines.append(
                f"Rider #{rider.rider_id:<3} at ({rider.x:>3},{rider.y:>3})  "
                f"state: {STATE_NAMES.get(rider.state, '?'):<11} "
                f"orders: {len(ids)} {order_text}"
            )
        return "\n".join(lines)

    def orders_report(self) -> str:
        """Return a table of all orders with timing and distance data."""
        orders: List[Order] = globalvar.get_value("orders", []) or []
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':<12} {'Customer':<12} "
            f"{'Dist':>5} {'Travel':>6} {'Time':>5} {'Rider':>6} {'Status':<11}"
        )
        lines = ["=== Orders ===", header, "-" * len(header)]
        for order in orders:
            taken = order.time_taken()
            time_text = str(taken) if taken is not None else "-"
            rider_text = f"#{order.rider_id}" if order.rider_id is not None else "-"
            lines.append(
                f"{order.id:>4} {order.created_tick:>6} {str(order.res_pos):<12} "
                f"{str(order.cus_pos):<12} {order.planned_distance:>5} "
                f"{order.distance_travelled:>6} {time_text:>5} {rider_text:>6} "
                f"{order.status:<11}"
            )
        lines.append("Dist = planned restaurant-to-customer distance; Time = ticks from creation.")
        return "\n".join(lines)

    def riders_report(self) -> str:
        """Return the chronological status-change log of every rider."""
        riders: List[Rider] = globalvar.get_value("riders", []) or []
        if not riders:
            return "No riders recruited yet."
        lines = ["=== Rider Event Log ==="]
        for rider in riders:
            lines.append(
                f"Rider #{rider.rider_id} (position ({rider.x},{rider.y}), "
                f"state: {STATE_NAMES.get(rider.state, '?')})"
            )
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_text = f"order #{entry['order_id']}" if entry["order_id"] is not None else "-"
                lines.append(
                    f"  tick {entry['tick']:>5} | {entry['event']:<22} | {order_text:<12} | "
                    f"pos ({entry['x']},{entry['y']}) | state "
                    f"{STATE_NAMES.get(entry['state'], '?')}"
                )
        return "\n".join(lines)

    def route_report(self, order: Order, rider: Rider, waypoints: Sequence[Tuple[int, int]]) -> str:
        """Return the route summary for a newly accepted order.

        Args:
            order: The order just assigned.
            rider: The rider receiving the order.
            waypoints: Planned waypoints from the rider through the restaurant
                and on to the customer.

        Returns:
            Multi-line summary including speed and estimated time.
        """
        total = PathPlanner.path_length(rider.pos(), waypoints)
        speed = rider.speed
        ticks = math.ceil(total / speed) if speed else 0
        ahead = max(0, rider.active_order_count() - 1)
        return "\n".join(
            [
                f"Order #{order.id} assigned to Rider #{rider.rider_id}",
                f"  Restaurant (grid): {order.res_pos}   Customer (grid): {order.cus_pos}",
                f"  Rider start: {rider.pos()}   Speed: {speed} units/tick",
                f"  Route length: {total} units   Estimated time: {ticks} tick(s)",
                f"  Orders queued ahead of this one: {ahead}",
            ]
        )
