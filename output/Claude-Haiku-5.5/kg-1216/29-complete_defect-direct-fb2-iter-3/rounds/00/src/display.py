"""ASCII map rendering and text reports for the dispatch system."""

import math

from path_planner import CELL_SIZE, GRID_SIZE, HALF_CELL, clamp
from rider import STATE_NAMES

CANVAS_SIZE = 2 * GRID_SIZE - 1
NODE_CHAR = "."
STREET_CHAR = "#"
EMPTY_CHAR = " "
ROUTE_CHAR = "*"
RIDER_CHAR = "R"
RESTAURANT_CHAR = "S"
CUSTOMER_CHAR = "C"
LEGEND = ("Legend: R=rider S=restaurant C=customer "
          "#=street .=intersection *=planned route")


class DisplayManager:
    """Builds text output for the map, status, orders, and rider logs."""

    def point_to_canvas(self, point):
        """Map a coordinate to a ``(row, col)`` position on the ASCII canvas.

        Node centres sit at even canvas indices, and streets sit between them.
        """
        step = CELL_SIZE // 2
        col = clamp(round((point[0] - HALF_CELL) / step), 0, CANVAS_SIZE - 1)
        row = clamp(round((point[1] - HALF_CELL) / step), 0, CANVAS_SIZE - 1)
        return row, col

    @staticmethod
    def _base_canvas():
        """Return a blank canvas with intersections and streets."""
        canvas = []
        for row in range(CANVAS_SIZE):
            line = []
            for col in range(CANVAS_SIZE):
                if row % 2 == 0 and col % 2 == 0:
                    line.append(NODE_CHAR)
                elif row % 2 == 0 or col % 2 == 0:
                    line.append(STREET_CHAR)
                else:
                    line.append(EMPTY_CHAR)
            canvas.append(line)
        return canvas

    def _draw_segment(self, canvas, a, b, char):
        """Draw an axis-aligned route segment between two points."""
        r1, c1 = self.point_to_canvas(a)
        r2, c2 = self.point_to_canvas(b)
        for r in range(min(r1, r2), max(r1, r2) + 1):
            for c in range(min(c1, c2), max(c1, c2) + 1):
                canvas[r][c] = char

    def render_map(self, riders=(), orders=(), route=None, start=None):
        """Render the 8x8 ASCII map.

        Args:
            riders: Riders to mark with ``R``.
            orders: Active orders whose restaurants (``S``) and customers
                (``C``) are marked.
            route: Optional planned route points to draw with ``*``.
            start: Optional starting point of ``route``.

        Returns:
            The map as a multi-line string.
        """
        canvas = self._base_canvas()
        if route:
            points = ([start] if start is not None else []) + list(route)
            for a, b in zip(points, points[1:]):
                self._draw_segment(canvas, a, b, ROUTE_CHAR)
        for order in orders:
            if order.status in ("completed", "rejected"):
                continue
            r, c = self.point_to_canvas(order.res_node)
            canvas[r][c] = RESTAURANT_CHAR
            r, c = self.point_to_canvas(order.cus_node)
            canvas[r][c] = CUSTOMER_CHAR
        for rider in riders:
            r, c = self.point_to_canvas(rider.position)
            canvas[r][c] = RIDER_CHAR
        lines = [" ".join(row) for row in canvas]
        lines.append(LEGEND)
        return "\n".join(lines)

    def render_status(self, funds, riders, active_order_count):
        """Render funds, rider count, and per-rider snapshot lines."""
        lines = [
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
            f"Active orders: {active_order_count}",
        ]
        for rider in riders:
            order_ids = [f"#{o.id}" for o in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id}: position=({rider.x}, {rider.y}) "
                f"state={rider.state_name} speed={rider.speed} "
                f"special_case={rider.special_case} "
                f"orders=[{', '.join(order_ids)}]"
            )
        if not riders:
            lines.append("  No riders on duty.")
        return "\n".join(lines)

    def render_orders(self, orders):
        """Render a table of all orders."""
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Dist':>6} {'Time':>6} {'Eff':>6} {'Rider':>6} {'Status':<12}")
        lines = [header, "-" * len(header)]
        for order in orders:
            d = order.to_dict()
            time_txt = "-" if d["time_taken"] is None else str(d["time_taken"])
            eff_txt = "-" if d["efficiency"] is None else str(d["efficiency"])
            rider_txt = "-" if d["rider_id"] is None else f"#{d['rider_id']}"
            lines.append(
                f"{d['id']:>4} {d['start_time']:>6} {str(tuple(d['res_pos'])):>12} "
                f"{str(tuple(d['cus_pos'])):>12} {d['distance']:>6} {time_txt:>6} "
                f"{eff_txt:>6} {rider_txt:>6} {d['status']:<12}"
            )
        return "\n".join(lines)

    def render_rider_logs(self, riders):
        """Render every recorded status change for all riders."""
        if not riders:
            return "No riders on duty."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            for entry in rider.log:
                order_txt = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                state_txt = STATE_NAMES.get(entry["state"], "unknown")
                lines.append(
                    f"  t={entry['time']:<5} {entry['event']:<22} order={order_txt:<6} "
                    f"at ({entry['x']}, {entry['y']}) state={state_txt}"
                )
        return "\n".join(lines)

    def render_route_summary(self, rider, route, start, length):
        """Render distance, speed, and estimated time for a planned route."""
        ticks = math.ceil(length / rider.speed) if length else 0
        return "\n".join([
            f"  Rider #{rider.rider_id} starts at ({start[0]}, {start[1]}) "
            f"speed={rider.speed} units/tick",
            f"  Route length: {length} units, estimated time: {ticks} tick(s), "
            f"{len(route)} waypoint(s)",
        ])
