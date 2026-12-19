"""Status display and ASCII map rendering.

The ASCII map covers the full 800x800 area sampled every 50 units, giving a
17x17 character canvas that shows all eight grid cells per axis. Symbols:
    '#' street (grid line), '.' empty space,
    'S' restaurant, 'C' customer, 'R' rider, '*' route.
"""

from typing import List, Optional, Sequence, Tuple

import globalvar
from order_model import STATUS_COMPLETED
from path_planner import MAP_SIZE
from rider import STATE_NAMES

STEP = 50
CANVAS_SIZE = MAP_SIZE // STEP + 1  # 17

Point = Tuple[int, int]


class DisplayManager:
    """Renders status text and the command-line map."""

    def __init__(self, step: int = STEP) -> None:
        """Create a display manager.

        Args:
            step: Units per map character (default 50).
        """
        self.step = step
        self.size = MAP_SIZE // step + 1

    def _to_cell(self, point: Point) -> Tuple[int, int]:
        """Convert a map point to canvas ``(row, col)`` with north at the top."""
        x, y = point
        col = min(max(int(x), 0) // self.step, self.size - 1)
        row_from_bottom = min(max(int(y), 0) // self.step, self.size - 1)
        return self.size - 1 - row_from_bottom, col

    def render_map(self, route: Optional[Sequence[Point]] = None) -> str:
        """Render the ASCII map with streets, orders, riders and an optional route.

        Args:
            route: Optional waypoints drawn with ``*``.

        Returns:
            Multi-line string containing the map and a legend.
        """
        canvas: List[List[str]] = []
        for row in range(self.size):
            y = (self.size - 1 - row) * self.step
            line = []
            for col in range(self.size):
                x = col * self.step
                line.append("#" if (x % 100 == 0 or y % 100 == 0) else ".")
            canvas.append(line)

        if route:
            for point in route:
                row, col = self._to_cell(point)
                if canvas[row][col] not in ("S", "C", "R"):
                    canvas[row][col] = "*"

        orders = globalvar.get_value("orders", []) or []
        for order in orders:
            if order.status == STATUS_COMPLETED:
                continue
            row, col = self._to_cell(order.res_pos)
            canvas[row][col] = "S"
            row, col = self._to_cell(order.cus_pos)
            canvas[row][col] = "C"

        for rider in globalvar.get_value("riders", []) or []:
            row, col = self._to_cell(rider.position)
            canvas[row][col] = "R"

        lines = []
        for row in range(self.size):
            y = (self.size - 1 - row) * self.step
            lines.append(f"{y:>4} " + " ".join(canvas[row]))
        x_labels = "     " + " ".join(
            f"{(col * self.step) // 100 if (col * self.step) % 200 == 0 else ' '}"
            for col in range(self.size)
        )
        lines.append(x_labels)
        lines.append(
            "Legend: # street  . empty  S restaurant  C customer  "
            "R rider  * route  (1 char = 50 units; x labels in hundreds)"
        )
        return "\n".join(lines)

    def status_text(self) -> str:
        """Return a snapshot of funds, tick and every rider's state."""
        riders = globalvar.get_value("riders", []) or []
        idle = sum(1 for rider in riders if rider.is_idle())
        orders = globalvar.get_value("orders", []) or []
        pending = sum(1 for order in orders if order.status == "created")
        lines = [
            f"System funds : {globalvar.get_value('funds', 0)}",
            f"Tick         : {globalvar.get_value('tick', 0)}",
            f"Riders       : {len(riders)} (idle: {idle})",
            f"Pending      : {pending} order(s)",
        ]
        for rider in riders:
            active = [order.id for order in rider.active_orders()]
            history = [order.id for order in rider.completed_orders()]
            lines.append(
                f"  Rider #{rider.rider_id}: at ({rider.x}, {rider.y}) | "
                f"{STATE_NAMES.get(rider.state, rider.state)} | "
                f"active orders: {len(active)} {active} | delivered: {history}"
            )
        return "\n".join(lines)

    def orders_text(self) -> str:
        """Return a table of all orders with timing and distance details."""
        orders = globalvar.get_value("orders", []) or []
        if not orders:
            return "No orders yet."
        lines = [
            "ID  start  restaurant   customer     distance  time  rider  status       efficiency"
        ]
        for order in orders:
            taken = order.time_taken
            rider = f"#{order.rider_id}" if order.rider_id is not None else "-"
            efficiency = order.efficiency
            lines.append(
                f"{order.id:<3} {order.start_tick:<6} {str(order.res_pos):<12} "
                f"{str(order.cus_pos):<12} {order.distance:<9} "
                f"{(str(taken) if taken is not None else '-'):<5} {rider:<6} "
                f"{order.status:<12} "
                f"{efficiency if efficiency is not None else '-'}"
            )
        return "\n".join(lines)

    def riders_text(self) -> str:
        """Return the chronological status-change records for every rider."""
        riders = globalvar.get_value("riders", []) or []
        if not riders:
            return "No riders yet."
        lines: List[str] = []
        for rider in riders:
            lines.append(
                f"Rider #{rider.rider_id} (speed {rider.speed}, "
                f"state {STATE_NAMES.get(rider.state, rider.state)}):"
            )
            if not rider.event_details:
                lines.append("  (no events)")
            for entry in rider.event_details:
                order_text = (
                    f"order #{entry['order_id']}" if entry["order_id"] is not None else "-"
                )
                lines.append(
                    f"  [tick {entry['tick']:>4}] {entry['event']:<20} {order_text:<12} "
                    f"at ({entry['x']}, {entry['y']}) "
                    f"state={STATE_NAMES.get(entry['state'], entry['state'])}"
                )
        return "\n".join(lines)
