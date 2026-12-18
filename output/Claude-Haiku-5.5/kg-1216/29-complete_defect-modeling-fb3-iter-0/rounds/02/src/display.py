"""Status display and ASCII map rendering.

Map symbols: 'R' rider, 'S' restaurant, 'C' customer, '.' empty cell,
'#' street, '*' planned route.
"""

import math
from typing import Iterable, List, Optional, Sequence, Tuple

from config import get_config
from order_model import STATUS_COMPLETED
from path_planner import PathPlanner
from rider import STATE_NAMES

Point = Tuple[int, int]


class DisplayManager:
    """Renders the simulation state as text for the command line."""

    SYMBOL_RIDER = "R"
    SYMBOL_RESTAURANT = "S"
    SYMBOL_CUSTOMER = "C"
    SYMBOL_EMPTY = "."
    SYMBOL_STREET = "#"
    SYMBOL_ROUTE = "*"

    def __init__(self) -> None:
        """Read grid dimensions from configuration."""
        self.grid_size = int(get_config("grid_size"))
        self.cell_size = int(get_config("cell_size"))

    def cell_index(self, x: int, y: int) -> Tuple[int, int]:
        """Return the ``(col, row)`` grid cell containing ``(x, y)``."""
        col = min(max(int(x) // self.cell_size, 0), self.grid_size - 1)
        row = min(max(int(y) // self.cell_size, 0), self.grid_size - 1)
        return col, row

    def render_map(self, riders: Optional[Iterable] = None,
                   orders: Optional[Iterable] = None,
                   route: Optional[Sequence[Point]] = None) -> str:
        """Render the 8x8 grid as ASCII.

        Each cell occupies an even canvas position; streets and route
        segments occupy the odd positions between cells.

        Args:
            riders: Riders to mark with 'R'.
            orders: Active orders whose restaurant/customer are marked.
            route: Optional list of waypoints drawn as '*' segments.

        Returns:
            Multi-line string containing the map and a legend.
        """
        n = self.grid_size
        size = 2 * n - 1
        canvas = [[" "] * size for _ in range(size)]
        for row in range(n):
            for col in range(n):
                canvas[2 * row][2 * col] = self.SYMBOL_EMPTY
                if col < n - 1:
                    canvas[2 * row][2 * col + 1] = self.SYMBOL_STREET
                if row < n - 1:
                    canvas[2 * row + 1][2 * col] = self.SYMBOL_STREET

        if route:
            cells = [self.cell_index(*p) for p in route]
            prev = None
            for cell in cells:
                if prev is not None and prev != cell:
                    (c1, r1), (c2, r2) = prev, cell
                    if abs(c1 - c2) + abs(r1 - r2) == 1:
                        canvas[r1 + r2][c1 + c2] = self.SYMBOL_ROUTE
                prev = cell

        for order in orders or []:
            if order.status == STATUS_COMPLETED:
                continue
            col, row = self.cell_index(*order.cus_pos)
            canvas[2 * row][2 * col] = self.SYMBOL_CUSTOMER
            col, row = self.cell_index(*order.res_pos)
            canvas[2 * row][2 * col] = self.SYMBOL_RESTAURANT

        for rider in riders or []:
            col, row = self.cell_index(rider.x, rider.y)
            canvas[2 * row][2 * col] = self.SYMBOL_RIDER

        header = "  " + " ".join(str(i // 2) if i % 2 == 0 else " "
                                 for i in range(size))
        lines = [header]
        for idx, canvas_row in enumerate(canvas):
            label = str(idx // 2) if idx % 2 == 0 else " "
            lines.append(f"{label} " + " ".join(canvas_row))
        lines.append("Legend: R=Rider S=Restaurant C=Customer "
                     ".=Empty #=Street *=Route")
        return "\n".join(lines)

    def render_route(self, rider, order) -> str:
        """Render the rider's planned route for an order with timing info.

        Args:
            rider: The assigned rider.
            order: The order being served.

        Returns:
            Map text followed by speed and estimated tick information.
        """
        planner = PathPlanner()
        points = planner.plan_route(rider.position, order.res_pos, order.cus_pos)
        distance = planner.route_length(rider.position, points)
        est_ticks = math.ceil(distance / rider.speed) if rider.speed else 0
        map_text = self.render_map(riders=[rider], orders=[order],
                                   route=[rider.position] + points)
        info = (f"Route for rider {rider.rider_id}: distance={distance} units, "
                f"speed={rider.speed} units/tick, estimated={est_ticks} tick(s)")
        return f"{map_text}\n{info}"

    def format_status(self, funds: int, tick: int, riders: Sequence,
                      pending_count: int) -> str:
        """Format a snapshot of system funds, tick, and riders."""
        lines = [f"Current tick: {tick}",
                 f"System funds: {funds}",
                 f"Riders: {len(riders)}",
                 f"Pending orders: {pending_count}"]
        for rider in riders:
            order_ids = [o.id for o in rider.orders] or "none"
            lines.append(f"  Rider {rider.rider_id}: {rider.state_name} "
                         f"at ({rider.x}, {rider.y}) orders={order_ids}")
        return "\n".join(lines)

    def format_orders(self, orders: Sequence) -> str:
        """Format a table of all orders."""
        if not orders:
            return "No orders yet."
        lines = []
        for o in orders:
            taken = o.time_taken if o.time_taken is not None else "-"
            rider = o.rider_id if o.rider_id is not None else "-"
            lines.append(
                f"#{o.id} start={o.start_time} restaurant={o.res_pos} "
                f"customer={o.cus_pos} distance={o.distance} "
                f"time_taken={taken} status={o.status} rider={rider}")
        return "\n".join(lines)

    def format_riders(self, riders: Sequence) -> str:
        """Format detailed information for every rider."""
        if not riders:
            return "No riders yet."
        lines = []
        for r in riders:
            order_ids = [o.id for o in r.orders] or "none"
            lines.append(f"Rider {r.rider_id}: position=({r.x}, {r.y}) "
                         f"speed={r.speed} state={STATE_NAMES.get(r.state)} "
                         f"special_case={r.special_case} orders={order_ids}")
        return "\n".join(lines)

    def format_rider_log(self, riders: Sequence) -> str:
        """Format every recorded status change for all riders."""
        lines = []
        for r in riders:
            for entry in r.log:
                order = entry["order_id"] if entry["order_id"] is not None else "-"
                lines.append(f"tick={entry['tick']} rider={r.rider_id} "
                             f"event={entry['event']} order={order} "
                             f"position=({entry['x']}, {entry['y']})")
        return "\n".join(lines) if lines else "No status changes recorded."
