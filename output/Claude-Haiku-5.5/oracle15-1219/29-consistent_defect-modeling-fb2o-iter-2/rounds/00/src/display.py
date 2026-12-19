"""Status display and ASCII map visualisation."""

from typing import Iterable, List, Optional, Sequence, Tuple

import config
from rider import STATE_NAMES, Rider

Point = Tuple[int, int]

# Map cell width in units (each ASCII character covers half a grid cell).
_STEP = config.CELL_SIZE // 2


class DisplayManager:
    """Renders status summaries, order tables, logs and the ASCII map.

    Attributes:
        map_display_size: Width and height of the ASCII map in characters.
    """

    def __init__(self) -> None:
        """Create a display manager using the configured map size."""
        self.map_display_size = config.MAP_DISPLAY_SIZE

    def status_text(self, system) -> str:
        """Return a snapshot of funds, riders and their current orders."""
        pending = system.order_manager.pending_count()
        lines = [
            "=== System Status ===",
            f"System funds : {system.funds}",
            f"Simulated tick: {system.tick_count}",
            f"Riders       : {len(system.riders)}",
            f"Pending orders: {pending}",
        ]
        for rider in system.riders:
            order_ids = ", ".join(
                f"#{order.id}({order.status})" for order in rider.orders
            ) or "none"
            lines.append(
                f"  Rider {rider.rider_id}: position=({rider.x}, {rider.y}) "
                f"status={STATE_NAMES.get(rider.state, 'unknown')} "
                f"active_orders={rider.active_order_count()} "
                f"orders=[{order_ids}]"
            )
        issues = system.check_consistency()
        for issue in issues:
            lines.append(f"WARNING: {issue}")
        return "\n".join(lines)

    def orders_text(self, orders: Iterable) -> str:
        """Return a table of all orders with timing and assignment details."""
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Distance':>9} {'Taken':>6} {'Rider':>6} {'Status':>10}"
        )
        lines = ["=== Orders ===", header]
        count = 0
        for order in orders:
            count += 1
            rider = "-" if order.rider_id is None else str(order.rider_id)
            taken = "-" if order.time_taken is None else str(order.time_taken)
            lines.append(
                f"{order.id:>4} {order.start_time:>6} "
                f"{str(order.restaurant):>12} {str(order.customer):>12} "
                f"{order.distance:>9} {taken:>6} {rider:>6} {order.status:>10}"
            )
        if count == 0:
            lines.append("No orders yet.")
        return "\n".join(lines)

    def rider_log_text(self, riders: Sequence[Rider]) -> str:
        """Return every recorded status change for all riders."""
        lines = ["=== Rider Status Records ==="]
        any_records = False
        for rider in riders:
            for entry in rider.log:
                any_records = True
                order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"t={entry['time']:<5} rider={rider.rider_id:<3} "
                    f"event={entry['event']:<22} order={order:<6} "
                    f"pos=({entry['x']}, {entry['y']}) "
                    f"state={STATE_NAMES.get(entry['state'], 'unknown')}"
                )
        if not any_records:
            lines.append("No rider records yet.")
        return "\n".join(lines)

    def map_text(
        self,
        riders: Sequence[Rider],
        orders: Sequence = (),
        route: Optional[List[Point]] = None,
    ) -> str:
        """Render the ASCII map.

        Symbols: 'R' rider, 'S' restaurant, 'C' customer, '*' route,
        '#' street, '.' empty space. Priority: R > S > C > * > # > '.'.

        Args:
            riders: Riders to draw.
            orders: Orders whose restaurant and customer should be marked.
            route: Optional list of points forming a route polyline.

        Returns:
            Multi-line string containing the map and a legend.
        """
        n = self.map_display_size
        canvas = [["." for _ in range(n)] for _ in range(n)]
        for row in range(n):
            for col in range(n):
                x = col * _STEP
                y = (n - 1 - row) * _STEP
                if x % config.CELL_SIZE == 0 or y % config.CELL_SIZE == 0:
                    canvas[row][col] = "#"

        def to_cell(x: int, y: int) -> Tuple[int, int]:
            col = min(max(int(x) // _STEP, 0), n - 1)
            yi = min(max(int(y) // _STEP, 0), n - 1)
            return col, n - 1 - yi

        def put(x: int, y: int, symbol: str) -> None:
            col, row = to_cell(x, y)
            canvas[row][col] = symbol

        if route:
            for (ax, ay), (bx, by) in zip(route, route[1:]):
                ca, ra = to_cell(ax, ay)
                cb, rb = to_cell(bx, by)
                steps = max(abs(ca - cb), abs(ra - rb))
                for i in range(steps + 1):
                    col = round(ca + (cb - ca) * i / steps) if steps else ca
                    row = round(ra + (rb - ra) * i / steps) if steps else ra
                    canvas[row][col] = "*"
            if len(route) == 1:
                put(route[0][0], route[0][1], "*")

        for order in orders:
            put(order.restaurant[0], order.restaurant[1], "S")
            put(order.customer[0], order.customer[1], "C")
        for rider in riders:
            put(rider.x, rider.y, "R")

        lines = ["=== Map (each character = 50 units, y increases upward) ==="]
        for row in range(n):
            label = (n - 1 - row) * _STEP
            lines.append(f"{label:>4} " + "".join(canvas[row]))
        lines.append("     " + "".join(
            str((col * _STEP) // 100 % 10) if (col * _STEP) % 100 == 0 else " "
            for col in range(n)
        ))
        lines.append("Legend: R=Rider S=Restaurant C=Customer #=Street *=Route .=Empty")
        return "\n".join(lines)
