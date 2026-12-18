"""Display helpers: ASCII map rendering and text reports."""

import math
from typing import Iterable, List, Optional, Sequence, Tuple

from path_planner import GRID_SIZE, PathPlanner
from rider import STATE_NAMES

CANVAS_SIZE = 2 * GRID_SIZE - 1  # 8 intersections plus 7 gaps per axis


class DisplayManager:
    """Formats the system state for the command line.

    Map symbols: 'R' rider, 'S' restaurant, 'C' customer, '.' intersection
    (empty), '#' street, '*' planned route.
    """

    @staticmethod
    def _canvas_pos(point: Sequence[int]) -> Tuple[int, int]:
        """Convert a map coordinate to a (row, column) canvas position."""
        return (2 * PathPlanner.grid_index(point[1]),
                2 * PathPlanner.grid_index(point[0]))

    @staticmethod
    def _mark_segment(canvas: List[List[str]], start: Tuple[int, int],
                      end: Tuple[int, int]) -> None:
        """Draw a straight canvas segment with route markers."""
        (r1, c1), (r2, c2) = start, end
        if r1 == r2:
            for col in range(min(c1, c2), max(c1, c2) + 1):
                canvas[r1][col] = "*"
        elif c1 == c2:
            for row in range(min(r1, r2), max(r1, r2) + 1):
                canvas[row][c1] = "*"

    def render_map(self, riders: Iterable, orders: Iterable,
                   route: Optional[Sequence[Sequence[int]]] = None) -> str:
        """Render the 8x8 grid as an ASCII map.

        Args:
            riders: Riders to draw as 'R'.
            orders: Active orders; restaurants drawn as 'S', customers as 'C'.
            route: Optional polyline drawn as '*' connected segments.

        Returns:
            The map as a multi-line string.
        """
        canvas = [["." if r % 2 == 0 and c % 2 == 0 else "#"
                   for c in range(CANVAS_SIZE)] for r in range(CANVAS_SIZE)]
        if route:
            points = [self._canvas_pos(p) for p in route]
            for start, end in zip(points, points[1:]):
                self._mark_segment(canvas, start, end)
            if points:
                r, c = points[0]
                canvas[r][c] = "*"
        for order in orders:
            if order.status == "completed":
                continue
            r, c = self._canvas_pos(order.res_pos)
            canvas[r][c] = "S"
            r, c = self._canvas_pos(order.cus_pos)
            canvas[r][c] = "C"
        for rider in riders:
            r, c = self._canvas_pos((rider.x, rider.y))
            canvas[r][c] = "R"

        header = "    " + " ".join(
            str(c // 2) if c % 2 == 0 else " " for c in range(CANVAS_SIZE))
        lines = ["Map (rows = y grid index, columns = x grid index)", header]
        for r in range(CANVAS_SIZE):
            label = str(r // 2) if r % 2 == 0 else " "
            lines.append("%s   %s" % (label, " ".join(canvas[r])))
        lines.append("Legend: R=Rider S=Restaurant C=Customer .=intersection "
                     "#=street *=route")
        return "\n".join(lines)

    def status_text(self, funds: int, riders: Sequence, pending_count: int,
                    tick: int) -> str:
        """Return the system snapshot shown by the 'status' command."""
        lines = [
            "Tick: %d" % tick,
            "System funds: %d" % funds,
            "Riders: %d" % len(riders),
            "Pending orders: %d" % pending_count,
        ]
        for rider in riders:
            order_ids = [str(o.id) for o in rider.orders] or ["none"]
            lines.append(
                "  Rider %d | grid (%d,%d) centre (%d,%d) | %s | orders: %s"
                % (rider.rider_id, PathPlanner.grid_index(rider.x),
                   PathPlanner.grid_index(rider.y), rider.x, rider.y,
                   STATE_NAMES.get(rider.state, "unknown"),
                   ", ".join(order_ids)))
        return "\n".join(lines)

    def orders_text(self, orders: Sequence) -> str:
        """Return a table of all orders with delivery metrics."""
        if not orders:
            return "No orders yet."
        lines = ["ID  Start  Restaurant      Customer        Dist  Taken  "
                 "Efficiency  Rider  Status"]
        for o in orders:
            taken = o.time_taken()
            lines.append("%-3d %-6d %-15s %-15s %-5d %-6s %-11s %-6s %s" % (
                o.id, o.created_at,
                "(%d,%d)" % o.res_pos, "(%d,%d)" % o.cus_pos,
                o.distance,
                "-" if taken is None else str(taken),
                "-" if o.efficiency is None else str(o.efficiency),
                "-" if o.rider_id is None else str(o.rider_id),
                o.status))
        return "\n".join(lines)

    def riders_text(self, riders: Sequence) -> str:
        """Return every logged status change for all riders."""
        if not riders:
            return "No riders recruited yet."
        lines = []
        for rider in riders:
            lines.append("Rider %d (speed %d):" % (rider.rider_id, rider.speed))
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else str(entry["order_id"])
                lines.append("  [t=%d] %-20s order=%s at (%d,%d) state=%s" % (
                    entry["time"], entry["event"], order,
                    entry["x"], entry["y"],
                    STATE_NAMES.get(entry["state"], "unknown")))
        return "\n".join(lines)

    def route_summary(self, rider, route: Sequence[Sequence[int]]) -> str:
        """Describe the planned route, its speed and estimated time."""
        length = PathPlanner.route_length(route)
        speed = max(1, rider.speed)
        ticks = int(math.ceil(length / speed)) if length else 0
        return ("Rider %d route: %d units, speed %d units/tick, "
                "estimated %d ticks" % (rider.rider_id, length, speed, ticks))

    def history_text(self, history: Sequence[str]) -> str:
        """Return the numbered command history."""
        if not history:
            return "Command history is empty."
        return "\n".join("%3d  %s" % (i, cmd)
                         for i, cmd in enumerate(history, start=1))
