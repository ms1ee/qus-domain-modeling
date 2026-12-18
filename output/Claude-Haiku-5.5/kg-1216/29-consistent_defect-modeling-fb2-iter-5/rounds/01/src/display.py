"""Status display and ASCII map rendering."""

from typing import List, Optional, Sequence, Tuple

import globalvar
from order import OrderManager
from path_planner import PathPlanner
from rider import Rider, STATE_IDLE, STATE_PICKING_UP, STATE_DELIVERING
from system import SystemManager

STATE_LABELS = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

UNIT = 50                      # map units per character
MAP_CHARS = 800 // UNIT + 1    # 17 characters per side (0..800)

Point = Tuple[int, int]


def _segment_samples(x1: int, y1: int, x2: int, y2: int) -> List[Point]:
    """Return sample points every UNIT along an axis-aligned segment."""
    sx = (x2 > x1) - (x2 < x1)
    sy = (y2 > y1) - (y2 < y1)
    steps = max(abs(x2 - x1), abs(y2 - y1)) // UNIT
    return [(x1 + sx * UNIT * i, y1 + sy * UNIT * i) for i in range(steps + 1)]


class DisplayManager:
    """Renders status reports, order tables, rider logs and the ASCII map.

    Attributes:
        map_display_size: Number of characters per side of the map.
    """

    def __init__(
        self,
        system_manager: SystemManager,
        order_manager: OrderManager,
        planner: Optional[PathPlanner] = None,
    ) -> None:
        """Create the display manager.

        Args:
            system_manager: Source of funds and riders.
            order_manager: Source of orders.
            planner: Optional path planner (a default one is created if None).
        """
        self.system = system_manager
        self.orders = order_manager
        self.planner = planner or PathPlanner()
        self.map_display_size = MAP_CHARS

    def render_status(self) -> str:
        """Return a snapshot of funds, riders and their orders."""
        riders = self.system.riders
        idle = sum(1 for r in riders if r.state == STATE_IDLE)
        issues = self.system.check_consistency()
        lines = [
            "=== System Status ===",
            f"Simulation time : {globalvar.get_value('time', 0)}",
            f"System funds    : {self.system.funds}",
            f"Riders          : {len(riders)} (idle {idle})",
            f"Pending orders  : {len(self.orders.pending_orders())}",
            f"Consistency     : {'OK' if not issues else '; '.join(issues)}",
        ]
        if riders:
            lines.append("Rider details:")
        for rider in riders:
            order_ids = ", ".join(f"#{o.id}" for o in rider.orders) or "none"
            lines.append(
                f"  Rider {rider.rider_id}: location ({rider.x}, {rider.y}) | "
                f"status {STATE_LABELS.get(rider.state, 'unknown')} | "
                f"assigned orders {len(rider.orders)} (active {rider.active_load()}) | "
                f"order list [{order_ids}]"
            )
        return "\n".join(lines)

    def render_orders(self) -> str:
        """Return a table with details for all orders."""
        header = (
            f"{'ID':>4} | {'Start':>6} | {'Restaurant':^12} | {'Customer':^12} | "
            f"{'Distance':>8} | {'Taken':>6} | {'Rider':>5} | Status"
        )
        lines = ["=== Orders ===", header, "-" * len(header)]
        if not self.orders.order_list:
            lines.append("(no orders)")
        for order in self.orders.order_list:
            taken = "-" if order.time_taken is None else str(order.time_taken)
            rider = "-" if order.rider_id is None else f"R{order.rider_id}"
            lines.append(
                f"{order.id:>4} | {order.start_time:>6} | "
                f"{str((order.restaurant_x, order.restaurant_y)):^12} | "
                f"{str((order.customer_x, order.customer_y)):^12} | "
                f"{order.distance:>8.1f} | {taken:>6} | {rider:>5} | {order.status}"
            )
        return "\n".join(lines)

    def render_riders(self) -> str:
        """Return the status-change history of every rider."""
        lines = ["=== Rider Event History ==="]
        if not self.system.riders:
            lines.append("(no riders)")
        for rider in self.system.riders:
            lines.append(f"Rider {rider.rider_id} ({len(rider.log)} events):")
            for entry in rider.log:
                order_text = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"  [t={entry['time']:>4}] {entry['event']:<22} order={order_text:<5} "
                    f"location=({entry['x']}, {entry['y']}) "
                    f"state={STATE_LABELS.get(entry['state'], 'unknown')}"
                )
        return "\n".join(lines)

    def render_map(self, route_points: Optional[Sequence[Point]] = None) -> str:
        """Return an ASCII map of streets, orders, riders and an optional route.

        Legend: '#' street, '.' empty block, 'S' restaurant, 'C' customer,
        'R' rider, '*' planned route. Each character spans 50 units.

        Args:
            route_points: Optional polyline of route corner points to draw.
        """
        size = MAP_CHARS
        canvas = [
            ["#" if (r % 2 == 0 or c % 2 == 0) else "." for c in range(size)]
            for r in range(size)
        ]
        if route_points and len(route_points) > 1:
            for (x1, y1), (x2, y2) in zip(route_points, route_points[1:]):
                for px, py in _segment_samples(x1, y1, x2, y2):
                    canvas[py // UNIT][px // UNIT] = "*"
        for order in self.orders.order_list:
            if order.status == "completed":
                continue
            canvas[order.restaurant_y // UNIT][order.restaurant_x // UNIT] = "S"
            canvas[order.customer_y // UNIT][order.customer_x // UNIT] = "C"
        for rider in self.system.riders:
            canvas[rider.y // UNIT][rider.x // UNIT] = "R"

        lines = ["Map 800x800 (1 char = 50 units; # street, . block, S restaurant, "
                 "C customer, R rider, * route)"]
        for r, row in enumerate(canvas):
            lines.append(f"{r * UNIT:>4} | " + " ".join(row))
        return "\n".join(lines)
