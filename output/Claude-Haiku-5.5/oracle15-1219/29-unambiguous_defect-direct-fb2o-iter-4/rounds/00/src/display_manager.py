"""Status displays and ASCII map visualization."""

from typing import Any, Iterable, List, Optional, Sequence, Tuple

from order_model import ACTIVE_STATUSES
from path_planner import CELL_SIZE, GRID_SIZE, MAP_SIZE
from rider import STATE_NAMES

Point = Tuple[int, int]

UNIT = 50  # each map character represents 50 units; intersections every 2 chars


class DisplayManager:
    """Formats the system state for the command line."""

    LEGEND = (
        "Legend: + intersection  - / | street  (blank) block  "
        "R restaurant  C customer  B rider  * route"
    )

    def render_map(self, riders: Iterable[Any], orders: Iterable[Any],
                   route: Optional[Sequence[Point]] = None) -> str:
        """Render the 8x8 grid map as ASCII text.

        Args:
            riders: Riders whose locations are shown as 'B'.
            orders: Orders whose active restaurants/customers are shown.
            route: Optional list of points drawn as '*'.

        Returns:
            Multi-line string containing the map and legend.
        """
        size = MAP_SIZE // UNIT + 1  # 17 characters per axis
        canvas: List[List[str]] = []
        for row in range(size):
            line = []
            for col in range(size):
                if row % 2 == 0 and col % 2 == 0:
                    line.append("+")
                elif row % 2 == 0:
                    line.append("-")
                elif col % 2 == 0:
                    line.append("|")
                else:
                    line.append(" ")
            canvas.append(line)

        def put(point: Point, symbol: str) -> None:
            x, y = point
            col, row = x // UNIT, y // UNIT
            if 0 <= row < size and 0 <= col < size:
                canvas[row][col] = symbol

        for point in route or []:
            put(point, "*")
        for order in orders:
            if order.status in ACTIVE_STATUSES:
                put(order.cus_pos, "C")
                put(order.res_pos, "R")
        for rider in riders:
            put(rider.location, "B")

        header = [" "] * size
        for i in range(GRID_SIZE + 1):
            header[2 * i] = str(i)
        lines = ["    " + "".join(header)]
        for row in range(size):
            label = f"{row // 2:>2}  " if row % 2 == 0 else "    "
            lines.append(label + "".join(canvas[row]))
        lines.append("Axes: grid index (1 index = 100 units)")
        lines.append(self.LEGEND)
        return "\n".join(lines)

    def format_event(self, entry: dict) -> str:
        """Format one rider log entry as a readable line."""
        order_id = entry.get("order_id")
        suffix = f" order #{order_id}" if order_id is not None else ""
        state = STATE_NAMES.get(entry.get("state"), "unknown")
        return (f"[tick {entry['tick']}] Rider {entry['rider_id']} "
                f"{entry['event']}{suffix} at ({entry['x']},{entry['y']}) "
                f"state={state}")

    def status_report(self, funds: int, riders: Sequence[Any], tick: int) -> str:
        """Return the system snapshot: funds, riders, states and orders."""
        lines = [
            f"Simulation tick: {tick}",
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
        ]
        if not riders:
            lines.append("  (no riders recruited yet)")
        for rider in riders:
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider {rider.rider_id}: location=({rider.x},{rider.y}) "
                f"state={rider.state_name} speed={rider.speed} "
                f"orders={len(rider.orders)} {order_ids}"
            )
            for order in rider.orders:
                lines.append(f"      order #{order.id}: {order.status}")
        return "\n".join(lines)

    def orders_report(self, orders: Sequence[Any]) -> str:
        """Return details for every order."""
        if not orders:
            return "No orders yet."
        lines = []
        for o in orders:
            rider = f"rider {o.rider_id}" if o.rider_id is not None else "unassigned"
            time_taken = o.time_taken if o.time_taken is not None else "-"
            efficiency = o.efficiency if o.efficiency is not None else "-"
            lines.append(
                f"Order #{o.id}: start_tick={o.start_tick} "
                f"restaurant={o.res_pos} customer={o.cus_pos} "
                f"distance={o.distance} time_taken={time_taken} "
                f"efficiency={efficiency} {rider} status={o.status}"
            )
        return "\n".join(lines)

    def riders_report(self, riders: Sequence[Any]) -> str:
        """Return every recorded status change of all riders."""
        if not riders:
            return "No riders recruited yet."
        events = [e for r in riders for e in r.log]
        if not events:
            return "No rider events recorded."
        events.sort(key=lambda e: (e["tick"], e["rider_id"]))
        return "\n".join(self.format_event(e) for e in events)

    def route_report(self, rider: Any, route: Sequence[Point], order_id: int) -> str:
        """Describe the assigned rider's route, speed and estimated time."""
        speed = rider.speed
        eta = -(-len(route) // speed) if route else 0
        return (f"Assigned rider {rider.rider_id} (speed {speed} units/tick, "
                f"position ({rider.x},{rider.y}), state {rider.state_name}) "
                f"to order #{order_id}: route {len(route)} units, "
                f"estimated {eta} ticks (approximate, includes queued orders)")

    @staticmethod
    def grid_label(point: Point) -> str:
        """Return a point as a grid-index label such as (1,3)."""
        return f"({point[0] // CELL_SIZE},{point[1] // CELL_SIZE})"
