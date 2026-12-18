"""Status display and ASCII map rendering."""

from typing import Iterable, List, Optional, Sequence, Tuple

from order_model import ORDER_COMPLETED
from path_planner import PathPlanner
from rider import STATE_NAMES

Point = Tuple[int, int]

MAP_CHARS = 16
UNITS_PER_CHAR = 50
MAP_LEGEND = "R rider, S restaurant, C customer, # street, * route, . empty"


class DisplayManager:
    """Builds human-readable text for status, orders, logs and maps."""

    # ------------------------------------------------------------------
    # Map
    # ------------------------------------------------------------------
    @staticmethod
    def _to_cell(value: int) -> int:
        """Convert a map coordinate to a character index (0..15)."""
        return min(max(int(value), 0) // UNITS_PER_CHAR, MAP_CHARS - 1)

    @staticmethod
    def _sample_segment(a: Point, b: Point) -> List[Point]:
        """Return sample points (every 50 units) along an axis-aligned segment."""
        if a[0] == b[0]:
            lo, hi = sorted((a[1], b[1]))
            return [(a[0], y) for y in range(lo, hi + 1, UNITS_PER_CHAR)]
        if a[1] == b[1]:
            lo, hi = sorted((a[0], b[0]))
            return [(x, a[1]) for x in range(lo, hi + 1, UNITS_PER_CHAR)]
        return [a, b]

    def render_map(self, riders: Iterable = (), orders: Iterable = (),
                   route_points: Optional[Sequence[Point]] = None) -> str:
        """Render the 16x16 ASCII map.

        Args:
            riders: Riders to mark with 'R'.
            orders: Active orders whose restaurant ('S') and customer ('C')
                locations are marked.
            route_points: Optional key points of a route drawn with '*'.

        Returns:
            Multi-line string containing the map.
        """
        canvas = [["." for _ in range(MAP_CHARS)] for _ in range(MAP_CHARS)]
        for row in range(MAP_CHARS):
            y = row * UNITS_PER_CHAR
            for col in range(MAP_CHARS):
                x = col * UNITS_PER_CHAR
                if x % 100 == 0 or y % 100 == 0:
                    canvas[row][col] = "#"

        if route_points:
            for a, b in zip(route_points, route_points[1:]):
                for px, py in self._sample_segment(tuple(a), tuple(b)):
                    row, col = self._to_cell(py), self._to_cell(px)
                    if canvas[row][col] in ".#":
                        canvas[row][col] = "*"

        for order in orders:
            if order.status == ORDER_COMPLETED:
                continue
            rx, ry = order.res_pos
            cx, cy = order.cus_pos
            canvas[self._to_cell(ry)][self._to_cell(rx)] = "S"
            canvas[self._to_cell(cy)][self._to_cell(cx)] = "C"

        for rider in riders:
            canvas[self._to_cell(rider.y)][self._to_cell(rider.x)] = "R"

        lines = [" ".join(row) for row in canvas]
        return "\n".join(lines)

    def format_route(self, rider, order) -> str:
        """Describe and draw the route a rider will follow for an order.

        Args:
            rider: The assigned rider.
            order: The order being routed.

        Returns:
            Route summary including speed, distance, estimated time and map.
        """
        start = (rider.x, rider.y)
        points = PathPlanner.plan_route(start, [order.res_pos, order.cus_pos])
        length = PathPlanner.route_length(points)
        ticks = PathPlanner.estimate_ticks(length, rider.speed)
        lines = [
            f"Route for rider #{rider.rider_id} (order #{order.id}):",
            f"  Speed: {rider.speed} units/tick",
            f"  Route length: {length} units",
            f"  Estimated time: {ticks} ticks",
            self.render_map(riders=[rider], orders=[order], route_points=points),
            f"  Legend: {MAP_LEGEND}",
        ]
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Text reports
    # ------------------------------------------------------------------
    def format_order_result(self, order, rider, new_rider_added: bool) -> str:
        """Format the response shown after a new order is entered."""
        lines = [
            f"Order #{order.id} created at tick {order.start_time}.",
            f"  Restaurant grid point: {order.res_pos}",
            f"  Customer grid point:   {order.cus_pos}",
            f"  Distance: {order.distance} units",
            f"  New rider added: {'yes' if new_rider_added else 'no'}",
        ]
        if rider is not None:
            lines.append(f"  Assigned rider: #{rider.rider_id}")
        else:
            lines.append("  Assigned rider: none (order is pending)")
        return "\n".join(lines)

    def format_status(self, funds: int, riders: Sequence, pending_count: int) -> str:
        """Format the system status snapshot."""
        lines = [
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
            f"Pending orders: {pending_count}",
        ]
        if not riders:
            lines.append("  No riders on duty.")
        for rider in riders:
            active = rider.active_orders()
            order_text = ", ".join(f"#{o.id}({o.status})" for o in active) or "none"
            lines.append(
                f"  Rider #{rider.rider_id} at ({rider.x},{rider.y}) | "
                f"state: {STATE_NAMES.get(rider.state, rider.state)} | "
                f"active orders: {len(active)} [{order_text}]"
            )
        return "\n".join(lines)

    def format_orders(self, orders: Sequence) -> str:
        """Format a table of every order."""
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} | {'Start':>6} | {'Restaurant':>12} | "
                  f"{'Customer':>12} | {'Dist':>5} | {'Taken':>6} | "
                  f"{'Rider':>6} | Status")
        lines = [header, "-" * len(header)]
        for o in orders:
            taken = o.time_taken if o.time_taken is not None else "-"
            rider = f"#{o.rider_id}" if o.rider_id is not None else "-"
            lines.append(
                f"{o.id:>4} | {o.start_time:>6} | {str(o.res_pos):>12} | "
                f"{str(o.cus_pos):>12} | {o.distance:>5} | {str(taken):>6} | "
                f"{rider:>6} | {o.status}"
            )
        return "\n".join(lines)

    def format_rider_logs(self, riders: Sequence) -> str:
        """Format every recorded status change for every rider."""
        if not riders:
            return "No riders on duty."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_text = entry["order_id"] if entry["order_id"] is not None else "-"
                lines.append(
                    f"  t={entry['time']:>5} | {entry['event']:<22} | "
                    f"order={order_text} | pos=({entry['x']},{entry['y']}) | "
                    f"state={STATE_NAMES.get(entry['state'], entry['state'])}"
                )
        return "\n".join(lines)
