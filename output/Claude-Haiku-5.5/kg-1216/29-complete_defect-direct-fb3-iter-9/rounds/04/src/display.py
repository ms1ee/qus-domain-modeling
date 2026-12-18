"""Status displays, order/rider reports, and ASCII map rendering.

Map layout: the 800x800 map is drawn on a 17x17 character canvas.
Each canvas step represents 50 units, so:
    * odd canvas indices  -> cell centres (50 + 100k), drawn as '.'
    * even canvas indices -> street lines (multiples of 100), drawn as '#'
Symbols: 'R' rider, 'S' restaurant, 'C' customer, '*' planned route.
"""

import math
from typing import Iterable, Optional, Sequence

from config import CELL_SIZE, DEFAULT_SPEED, MAP_SIZE
from order_model import STATUS_COMPLETED, manhattan
from path_planner import PathPlanner
from rider import STATE_NAMES

Point = tuple


class DisplayManager:
    """Builds human-readable text for status, orders, rider logs, and maps."""

    CANVAS_STEP = CELL_SIZE // 2                      # 50 units per canvas cell
    CANVAS_SIZE = MAP_SIZE // CELL_SIZE * 2 + 1       # 17

    # ------------------------------------------------------------------
    # Map rendering
    # ------------------------------------------------------------------
    def _to_canvas(self, x: int, y: int) -> tuple:
        """Convert map coordinates to (column, display_row) indices."""
        n = self.CANVAS_SIZE
        col = int(round(x / self.CANVAS_STEP))
        iy = int(round(y / self.CANVAS_STEP))
        col = min(max(col, 0), n - 1)
        iy = min(max(iy, 0), n - 1)
        return col, n - 1 - iy

    def _put(self, canvas, pos: Point, symbol: str) -> None:
        """Place ``symbol`` at map position ``pos`` on the canvas."""
        col, row = self._to_canvas(pos[0], pos[1])
        canvas[row][col] = symbol

    def _draw_leg(self, canvas, a: Point, b: Point) -> None:
        """Draw a route segment from ``a`` to ``b`` using '*'."""
        c1, r1 = self._to_canvas(a[0], a[1])
        c2, r2 = self._to_canvas(b[0], b[1])
        if r1 == r2:
            for c in range(min(c1, c2), max(c1, c2) + 1):
                canvas[r1][c] = "*"
        elif c1 == c2:
            for r in range(min(r1, r2), max(r1, r2) + 1):
                canvas[r][c1] = "*"
        else:  # not axis-aligned: draw horizontal then vertical
            for c in range(min(c1, c2), max(c1, c2) + 1):
                canvas[r1][c] = "*"
            for r in range(min(r1, r2), max(r1, r2) + 1):
                canvas[r][c2] = "*"

    def render_map(
        self,
        riders: Iterable = (),
        orders: Iterable = (),
        route: Optional[Sequence[Point]] = None,
    ) -> str:
        """Render the 8x8 grid map with riders, orders, and an optional route.

        Args:
            riders: Riders to show as 'R'.
            orders: Orders whose restaurant ('S') and customer ('C') are shown.
                Completed orders are hidden.
            route: Optional polyline of points drawn with '*'.

        Returns:
            Multi-line string containing the map and a legend.
        """
        n = self.CANVAS_SIZE
        canvas = [
            ["#" if (r % 2 == 0 or c % 2 == 0) else "." for c in range(n)]
            for r in range(n)
        ]
        if route and len(route) > 1:
            for a, b in zip(route, route[1:]):
                self._draw_leg(canvas, a, b)
        for order in orders:
            if order.status == STATUS_COMPLETED:
                continue
            self._put(canvas, order.res_pos, "S")
            self._put(canvas, order.cus_pos, "C")
        for rider in riders:
            self._put(canvas, (rider.x, rider.y), "R")

        lines = []
        header = "  " + "".join(str((c - 1) // 2) if c % 2 == 1 else " " for c in range(n))
        lines.append(header + "   (x cell)")
        for r, row in enumerate(canvas):
            iy = n - 1 - r
            label = f"{(iy - 1) // 2} " if iy % 2 == 1 else "  "
            lines.append(label + "".join(row))
        lines.append("(y cell, 0 at bottom)")
        lines.append(
            "Legend: R=rider  S=restaurant  C=customer  *=route  "
            "#=street  .=cell centre"
        )
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Text reports
    # ------------------------------------------------------------------
    @staticmethod
    def describe_cell(pos: Point) -> str:
        """Describe a point as its grid cell and centre coordinates."""
        gx = min(pos[0] // CELL_SIZE, MAP_SIZE // CELL_SIZE - 1)
        gy = min(pos[1] // CELL_SIZE, MAP_SIZE // CELL_SIZE - 1)
        return f"cell ({gx},{gy}) centre ({pos[0]},{pos[1]})"

    def render_status(self, system, pending_orders: Sequence = ()) -> str:
        """Render the system snapshot: funds, tick, and every rider.

        Args:
            system: SystemManager instance.
            pending_orders: Orders waiting for a rider.

        Returns:
            Multi-line status text.
        """
        riders = system.riders
        lines = [
            f"System funds   : {system.funds}",
            f"Simulated tick : {system.tick_count}",
            f"Rider count    : {len(riders)}",
            f"Pending orders : {len(pending_orders)}",
        ]
        if not riders:
            lines.append("No riders yet (recruited automatically when funds >= 300).")
        for rider in riders:
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id:<3} pos=({rider.x},{rider.y}) "
                f"state={STATE_NAMES.get(rider.state, 'unknown'):<11} "
                f"speed={rider.speed} orders={order_ids}"
                + (" [special]" if rider.special_case else "")
            )
            for order in rider.orders:
                lines.append(
                    f"      order #{order.id}: {order.status}, "
                    f"restaurant {order.res_pos}, customer {order.cus_pos}"
                )
        if pending_orders:
            ids = ", ".join(f"#{o.id}" for o in pending_orders)
            lines.append(f"Pending order queue: {ids}")
        return "\n".join(lines)

    def render_orders(self, orders: Sequence) -> str:
        """Render a table of every order.

        Args:
            orders: Orders to display.

        Returns:
            Formatted table text.
        """
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Distance':>9} {'Taken':>6} {'Rider':>6} {'Status':<12}"
        )
        lines = [header, "-" * len(header)]
        for o in orders:
            taken = "-" if o.time_taken is None else str(o.time_taken)
            rider = "-" if o.rider_id is None else f"#{o.rider_id}"
            lines.append(
                f"{o.id:>4} {o.created_tick:>6} {str(o.raw_restaurant):>12} "
                f"{str(o.raw_customer):>12} {o.distance:>9} {taken:>6} "
                f"{rider:>6} {o.status:<12}"
            )
        return "\n".join(lines)

    def render_rider_log(self, riders: Sequence) -> str:
        """Render every status-change event recorded for every rider.

        Args:
            riders: Riders whose logs are printed.

        Returns:
            Chronological (per-rider) event listing.
        """
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} ({len(rider.log)} events):")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"  tick {entry['tick']:>5} | {entry['event']:<22} | "
                    f"order {order:>5} | pos ({entry['x']},{entry['y']})"
                )
        return "\n".join(lines) if lines else "No riders yet."

    def render_start_summary(
        self,
        order,
        rider,
        route: Sequence[Point],
        new_riders: Sequence,
    ) -> str:
        """Render the response shown after an order is accepted.

        Args:
            order: The newly accepted Order.
            rider: The rider the order was assigned to.
            route: Route points starting at the rider's position.
            new_riders: Riders recruited while accepting this order.

        Returns:
            Multi-line summary including the route map.
        """
        distance = PathPlanner.path_length(route)
        speed = rider.speed or DEFAULT_SPEED
        est_ticks = math.ceil(distance / speed) if distance else 0
        recruited = (
            "No new rider added."
            if not new_riders
            else "New rider(s) added: " + ", ".join(f"#{r.rider_id}" for r in new_riders)
        )
        lines = [
            f"Order #{order.id} accepted.",
            f"Restaurant: input {order.raw_restaurant} -> {self.describe_cell(order.res_pos)}",
            f"Customer  : input {order.raw_customer} -> {self.describe_cell(order.cus_pos)}",
            recruited,
            f"Assigned rider: #{rider.rider_id} at ({rider.x},{rider.y}), "
            f"state {STATE_NAMES.get(rider.state, 'unknown')}",
            f"Speed: {speed} units/tick | Route length: {distance} units | "
            f"Estimated time: {est_ticks} tick(s) (pickup + delivery)",
            "Route map:",
            self.render_map(riders=[rider], orders=[order], route=route),
        ]
        return "\n".join(lines)
