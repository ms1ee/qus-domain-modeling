"""Status display and ASCII map visualization.

The 8x8 grid is drawn on a 17x17 character canvas: even canvas rows and
columns are streets ('#'), odd/odd positions are cells ('.'). A coordinate
maps to canvas index ``coordinate // 50``, so cell centers fall on odd
indices. Route polylines are drawn with '*'.
"""

import math
from typing import Iterable, List, Optional, Sequence, Tuple

from path_planner import GRID_SIZE, PathPlanner, Point

CANVAS_SIZE = 2 * GRID_SIZE + 1
HALF_CELL = 50
Canvas = List[List[str]]

STATE_LABELS = {0: "idle", 1: "picking up", 2: "delivering"}


class DisplayManager:
    """Renders system status, orders, rider logs, and the ASCII map."""

    # ------------------------------------------------------------------
    # Map helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _to_canvas(point: Point) -> Tuple[int, int]:
        """Convert a map coordinate into (row, col) canvas indices."""
        col = max(0, min(CANVAS_SIZE - 1, point[0] // HALF_CELL))
        row = max(0, min(CANVAS_SIZE - 1, point[1] // HALF_CELL))
        return row, col

    @staticmethod
    def _blank_canvas() -> Canvas:
        """Create the base canvas with streets and empty cells."""
        return [
            ["#" if (r % 2 == 0 or c % 2 == 0) else "."
             for c in range(CANVAS_SIZE)]
            for r in range(CANVAS_SIZE)
        ]

    def _draw_polyline(self, canvas: Canvas, points: Sequence[Point],
                       symbol: str) -> None:
        """Draw connected axis-aligned segments between points."""
        for a, b in zip(points, points[1:]):
            if a == b:
                continue
            r1, c1 = self._to_canvas(a)
            r2, c2 = self._to_canvas(b)
            if r1 == r2:
                for c in range(min(c1, c2), max(c1, c2) + 1):
                    canvas[r1][c] = symbol
            elif c1 == c2:
                for r in range(min(r1, r2), max(r1, r2) + 1):
                    canvas[r][c1] = symbol
            else:
                # Not axis aligned: draw horizontal then vertical.
                for c in range(min(c1, c2), max(c1, c2) + 1):
                    canvas[r1][c] = symbol
                for r in range(min(r1, r2), max(r1, r2) + 1):
                    canvas[r][c2] = symbol

    @staticmethod
    def _frame(canvas: Canvas) -> str:
        """Add cell index labels and a legend around the canvas."""
        header = "   " + "".join(
            str(c // 2) if c % 2 == 1 else " " for c in range(CANVAS_SIZE))
        lines = [header]
        for r, row in enumerate(canvas):
            label = str(r // 2) if r % 2 == 1 else " "
            lines.append(f"{label:>2} " + "".join(row))
        lines.append("Legend: R=rider S=restaurant C=customer "
                     "#=street .=empty *=route")
        return "\n".join(lines)

    def render_map(self, riders: Iterable, orders: Iterable,
                   route_points: Optional[List[Point]] = None) -> str:
        """Render the ASCII map with riders, orders, and an optional route.

        Args:
            riders: Riders to display.
            orders: Orders whose restaurant (S) and customer (C) are shown;
                completed orders are hidden.
            route_points: Optional polyline to draw with '*'.

        Returns:
            Multi-line string of the map.
        """
        canvas = self._blank_canvas()
        if route_points:
            self._draw_polyline(canvas, route_points, "*")
        for order in orders:
            if order.status == "completed":
                continue
            r, c = self._to_canvas(order.res_pos)
            canvas[r][c] = "S"
            r, c = self._to_canvas(order.cus_pos)
            canvas[r][c] = "C"
        for rider in riders:
            r, c = self._to_canvas(rider.position)
            canvas[r][c] = "R"
        return self._frame(canvas)

    # ------------------------------------------------------------------
    # Reports
    # ------------------------------------------------------------------
    def render_assignment(self, rider, order, riders: Iterable) -> str:
        """Describe a new assignment with its route map.

        Args:
            rider: The assigned rider.
            order: The newly created order.
            riders: All riders, for the map.

        Returns:
            Multi-line summary including speed, route length, and time.
        """
        points = PathPlanner.route_through(
            rider.position, [order.res_pos, order.cus_pos])
        length = sum(PathPlanner.manhattan(a, b)
                     for a, b in zip(points, points[1:]))
        speed = max(1, rider.speed)
        ticks = math.ceil(length / speed) if length else 0
        lines = [
            f"Order #{order.id} assigned to rider R{rider.rider_id}",
            f"  Rider speed: {rider.speed} units/tick",
            f"  Route length: {length} units (about {ticks} tick(s))",
            f"  Route: rider {rider.position} -> restaurant "
            f"{order.res_pos} -> customer {order.cus_pos}",
            self.render_map(riders, [order], points),
        ]
        return "\n".join(lines)

    def render_status(self, snapshot: dict) -> str:
        """Render the system snapshot as text.

        Args:
            snapshot: Output of SystemManager.snapshot().

        Returns:
            Multi-line status report.
        """
        lines = [
            f"=== System status (tick {snapshot['tick']}) ===",
            f"Funds: {snapshot['funds']}",
            f"Riders: {snapshot['rider_count']}",
            f"Pending orders: {snapshot['pending_orders']}",
            f"Active orders: {snapshot['active_orders']}",
            f"Completed orders: {snapshot['completed_orders']}",
        ]
        for rider in snapshot["riders"]:
            orders = ", ".join(f"#{oid}" for oid in rider["order_ids"]) or "-"
            lines.append(
                f"  R{rider['rider_id']:<3} {rider['state_name']:<11} "
                f"pos=({rider['x']},{rider['y']}) speed={rider['speed']} "
                f"orders={orders}")
        return "\n".join(lines)

    def render_orders(self, orders: Iterable) -> str:
        """Render a table of all orders.

        Args:
            orders: Order objects.

        Returns:
            Multi-line table string.
        """
        header = (f"{'ID':<5}{'Status':<12}{'Start':<7}{'Restaurant':<14}"
                  f"{'Customer':<14}{'Dist':<7}{'Time':<7}{'Rider':<6}")
        lines = [header, "-" * len(header)]
        count = 0
        for order in orders:
            count += 1
            time_taken = "-" if order.time_taken is None else order.time_taken
            rider = "-" if order.rider_id is None else f"R{order.rider_id}"
            lines.append(
                f"{order.id:<5}{order.status:<12}{order.start_tick:<7}"
                f"{str(order.raw_res_pos):<14}{str(order.raw_cus_pos):<14}"
                f"{order.distance:<7}{str(time_taken):<7}{rider:<6}")
        if count == 0:
            lines.append("No orders yet.")
        return "\n".join(lines)

    def render_rider_logs(self, riders: Iterable) -> str:
        """Render every recorded status change for all riders.

        Args:
            riders: Rider objects.

        Returns:
            Multi-line log report.
        """
        lines: List[str] = []
        for rider in riders:
            lines.append(f"R{rider.rider_id} (state: {rider.state_name}, "
                         f"pos: ({rider.x},{rider.y}))")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None \
                    else f"#{entry['order_id']}"
                lines.append(
                    f"  [t={entry['time']}] {entry['event']:<22} "
                    f"order={order:<5} pos=({entry['x']},{entry['y']}) "
                    f"state={STATE_LABELS.get(entry['state'], '?')}")
        if not lines:
            return "No riders yet."
        return "\n".join(lines)
