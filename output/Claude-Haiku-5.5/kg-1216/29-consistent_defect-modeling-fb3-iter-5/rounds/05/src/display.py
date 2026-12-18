"""Status display and ASCII map rendering.

The ASCII map is a 16x16 character grid. Each character covers 50x50 map
units. Symbols:
    'R' rider, 'S' restaurant, 'C' customer, '#' street, '.' empty,
    '*' planned route.
"""

from typing import Iterable, List, Optional, Sequence, Tuple

from pathplanner import PathPlanner
from rider import STATE_NAMES

Point = Tuple[int, int]

UNIT = 50


def _sample_segment(a: Point, b: Point) -> List[Point]:
    """Return sample points along the axis-aligned segment from a to b."""
    (x1, y1), (x2, y2) = a, b
    length = abs(x2 - x1) + abs(y2 - y1)
    steps = max(1, length // 25)
    return [
        (round(x1 + (x2 - x1) * i / steps), round(y1 + (y2 - y1) * i / steps))
        for i in range(steps + 1)
    ]


class DisplayManager:
    """Renders the system status, order and rider logs, and the ASCII map."""

    def __init__(self, map_rows: int = 16, map_cols: int = 16) -> None:
        """Create a display manager.

        Args:
            map_rows: Number of rows in the ASCII map.
            map_cols: Number of columns in the ASCII map.
        """
        self.map_rows = map_rows
        self.map_cols = map_cols
        self._planner = PathPlanner()

    def to_cell(self, x: int, y: int) -> Tuple[int, int]:
        """Convert a map coordinate to ``(row, col)`` on the ASCII map."""
        col = min(max(x // UNIT, 0), self.map_cols - 1)
        row = min(max(y // UNIT, 0), self.map_rows - 1)
        return row, col

    def render_map(
        self,
        riders: Optional[Iterable] = None,
        orders: Optional[Iterable] = None,
        route: Optional[Sequence[Point]] = None,
    ) -> str:
        """Render the ASCII map.

        Args:
            riders: Riders to draw as 'R'.
            orders: Orders whose restaurant ('S') and customer ('C') are drawn.
                Completed orders are skipped.
            route: Optional list of route points drawn as '*'.

        Returns:
            The map as a multi-line string.
        """
        grid: List[List[str]] = []
        for row in range(self.map_rows):
            line = []
            for col in range(self.map_cols):
                x, y = col * UNIT, row * UNIT
                line.append("#" if self._planner.is_street_point(x, y) else ".")
            grid.append(line)

        if route:
            for a, b in zip(route, route[1:]):
                for px, py in _sample_segment(a, b):
                    r, c = self.to_cell(px, py)
                    grid[r][c] = "*"

        for order in orders or []:
            if order.is_completed():
                continue
            r, c = self.to_cell(*order.res_pos)
            grid[r][c] = "S"
            r, c = self.to_cell(*order.cus_pos)
            grid[r][c] = "C"

        for rider in riders or []:
            r, c = self.to_cell(rider.x, rider.y)
            grid[r][c] = "R"

        lines = ["     map (1 char = 50 units; top-left = (0,0))"]
        for row in range(self.map_rows):
            label = f"{row * UNIT:>4} "
            lines.append(label + "".join(grid[row]))
        lines.append("Legend: R=rider S=restaurant C=customer #=street .=empty *=route")
        return "\n".join(lines)

    def render_status(self, system) -> str:
        """Render funds, rider count and each rider's location, state and orders.

        Args:
            system: The SystemManager instance.
        """
        riders = system.riders
        lines = [
            f"=== System status (tick {system.current_tick}) ===",
            f"System funds: {system.funds}",
            f"Riders: {len(riders)} (idle: {system.idle_rider_count()})",
            f"Pending orders: {system.order_manager.pending_order_count}",
        ]
        for rider in riders:
            active = rider.active_orders()
            order_text = ", ".join(f"#{o.id}({o.status})" for o in active) or "none"
            lines.append(
                f"  Rider #{rider.rider_id:<3} pos=({rider.x},{rider.y}) "
                f"state={rider.state_name():<11} "
                f"active={len(active)} total={len(rider.orders)} [{order_text}]"
            )
        return "\n".join(lines)

    def render_orders(self, system) -> str:
        """Render every order with time, locations, distance and rider.

        Args:
            system: The SystemManager instance.
        """
        history = system.order_manager.order_history
        if not history:
            return "No orders yet."
        lines = [
            "=== Orders ===",
            "id | start tick | restaurant | customer | distance | time taken | rider | status",
        ]
        for order in history:
            time_taken = "-" if order.time_taken is None else str(order.time_taken)
            rider_text = "-" if order.rider_id is None else f"#{order.rider_id}"
            lines.append(
                f"{order.id} | {order.start_time} | {order.res_pos} | {order.cus_pos} | "
                f"{order.distance} | {time_taken} | {rider_text} | {order.status}"
            )
        return "\n".join(lines)

    def render_rider_log(self, system) -> str:
        """Render every recorded status change for every rider.

        Args:
            system: The SystemManager instance.
        """
        lines = ["=== Rider status changes ==="]
        any_entries = False
        for rider in system.riders:
            for entry in rider.log:
                any_entries = True
                order_text = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"tick {entry['tick']:>4} | rider #{rider.rider_id} | "
                    f"{entry['event']:<20} | order {order_text} | "
                    f"pos=({entry['x']},{entry['y']})"
                )
        if not any_entries:
            lines.append("No rider activity yet.")
        return "\n".join(lines)
