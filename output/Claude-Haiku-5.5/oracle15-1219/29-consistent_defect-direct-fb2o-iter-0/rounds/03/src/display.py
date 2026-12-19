"""Status display and ASCII map visualisation.

The map is rendered as a 17x17 character canvas (the 16x16 grid of 100-unit
cells plus its boundary points, sampled every 50 units). Street lines are '#',
empty space is '.', restaurants are 'S', customers 'C', riders 'R' and route
segments '*'. Priority when markers overlap: R > S > C > '*' > '#'/'.'.
"""

from typing import Iterable, List, Optional, Sequence, Tuple

from path_planner import GRID_SIZE, MAP_SIZE, cell_center
from rider import STATE_NAMES, Rider

STREET_CHAR = "#"
EMPTY_CHAR = "."
RIDER_CHAR = "R"
RESTAURANT_CHAR = "S"
CUSTOMER_CHAR = "C"
ROUTE_CHAR = "*"

SAMPLE_STEP = GRID_SIZE // 2  # 50 units per canvas cell
CANVAS_POINTS = MAP_SIZE // SAMPLE_STEP + 1  # 17


def _to_canvas(point: Sequence[int]) -> Tuple[int, int]:
    """Convert a map point to ``(row, col)`` on the canvas."""
    col = min(max(round(point[0] / SAMPLE_STEP), 0), CANVAS_POINTS - 1)
    row = min(max(round(point[1] / SAMPLE_STEP), 0), CANVAS_POINTS - 1)
    return row, col


def _segment_cells(a: Sequence[int], b: Sequence[int]) -> List[Tuple[int, int]]:
    """Return canvas cells covered by an axis-aligned segment from a to b."""
    r1, c1 = _to_canvas(a)
    r2, c2 = _to_canvas(b)
    if r1 == r2:
        step = 1 if c2 >= c1 else -1
        return [(r1, c) for c in range(c1, c2 + step, step)]
    if c1 == c2:
        step = 1 if r2 >= r1 else -1
        return [(r, c1) for r in range(r1, r2 + step, step)]
    return [(r1, c1), (r2, c2)]


class DisplayManager:
    """Builds textual status reports and the ASCII map."""

    def render_map(
        self,
        riders: Iterable[Rider] = (),
        orders: Iterable = (),
        route: Optional[Sequence[Tuple[int, int]]] = None,
    ) -> str:
        """Render the ASCII map with streets, riders, orders and an optional route.

        Args:
            riders: Riders to mark with 'R'.
            orders: Orders whose restaurant ('S') and customer ('C') are marked.
            route: Optional waypoint list drawn as connected '*' segments.

        Returns:
            Multi-line string of the map and legend.
        """
        canvas = [
            [STREET_CHAR if (r % 2 == 0 or c % 2 == 0) else EMPTY_CHAR
             for c in range(CANVAS_POINTS)]
            for r in range(CANVAS_POINTS)
        ]
        if route:
            for a, b in zip(route, route[1:]):
                for row, col in _segment_cells(a, b):
                    canvas[row][col] = ROUTE_CHAR
            if len(route) == 1:
                row, col = _to_canvas(route[0])
                canvas[row][col] = ROUTE_CHAR

        for order in orders:
            if getattr(order, "status", "") == "completed":
                continue
            row, col = _to_canvas(order.res_pos)
            canvas[row][col] = RESTAURANT_CHAR
            row, col = _to_canvas(order.cus_pos)
            canvas[row][col] = CUSTOMER_CHAR

        for rider in riders:
            row, col = _to_canvas(rider.position)
            canvas[row][col] = RIDER_CHAR

        lines = [" ".join(row) for row in canvas]
        legend = (f"Legend: {RIDER_CHAR}=Rider {RESTAURANT_CHAR}=Restaurant "
                  f"{CUSTOMER_CHAR}=Customer {EMPTY_CHAR}=Empty {STREET_CHAR}=Street "
                  f"{ROUTE_CHAR}=Route")
        return "\n".join(lines + [legend])

    def render_status(self, funds: int, riders: Sequence[Rider]) -> str:
        """Render funds, rider count and the state of each rider."""
        lines = [f"System funds: {funds}", f"Riders: {len(riders)}"]
        for rider in riders:
            active = [str(o.id) for o in rider.orders if o.status != "completed"]
            lines.append(
                f"  Rider {rider.rider_id}: position=({rider.x}, {rider.y}) "
                f"status={STATE_NAMES[rider.state]} speed={rider.speed} "
                f"orders={len(active)} active=[{', '.join(active)}]"
            )
        return "\n".join(lines)

    def render_orders(self, orders: Sequence) -> str:
        """Render a table of all orders with timing and assignment details."""
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Dist':>5} {'Taken':>6} {'Rider':>6} {'Status':>10}")
        lines = [header, "-" * len(header)]
        for o in orders:
            taken = "-" if o.time_taken is None else str(o.time_taken)
            rider = "-" if o.rider_id is None else str(o.rider_id)
            lines.append(
                f"{o.id:>4} {o.start_tick:>6} {str(o.res_pos):>12} {str(o.cus_pos):>12} "
                f"{o.distance:>5} {taken:>6} {rider:>6} {o.status:>10}"
            )
        return "\n".join(lines)

    def render_rider_log(self, riders: Sequence[Rider]) -> str:
        """Render every recorded status change for all riders."""
        if not riders:
            return "No riders."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider {rider.rider_id}:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else str(entry["order_id"])
                lines.append(
                    f"  tick={entry['tick']:<5} event={entry['event']:<22} "
                    f"order={order:<5} location=({entry['x']}, {entry['y']}) "
                    f"state={STATE_NAMES[entry['state']]}"
                )
        return "\n".join(lines)

    def render_order_result(
        self,
        order,
        rider: Rider,
        new_rider: bool,
        route: Sequence[Tuple[int, int]],
        speed: int,
        eta: int,
    ) -> str:
        """Render the result of the ``start`` command."""
        rcx, rcy = cell_center(order.res_pos[0]), cell_center(order.res_pos[1])
        ccx, ccy = cell_center(order.cus_pos[0]), cell_center(order.cus_pos[1])
        lines = [
            f"Order {order.id} created at tick {order.start_tick}.",
            f"Restaurant grid: origin={order.res_pos} center=({rcx}, {rcy})",
            f"Customer grid:   origin={order.cus_pos} center=({ccx}, {ccy})",
            f"New rider added: {'yes' if new_rider else 'no'}",
            f"Assigned rider: {rider.rider_id} (speed {speed} units/tick)",
            f"Estimated time: {eta} ticks (excluding queued orders)",
            "Route map:",
            self.render_map(riders=[rider], orders=[order], route=route),
        ]
        return "\n".join(lines)
