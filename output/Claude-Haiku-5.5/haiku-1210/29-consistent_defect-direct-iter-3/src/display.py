"""Status display and ASCII map visualization."""

from typing import Any, Iterable, List, Optional, Sequence

import globalvar
from path_planner import MAP_SIZE, CELL_SIZE
from rider import Rider

DRAW_STEP = 50  # map resolution: 800 / 50 = 16 cells -> 17 points per axis


class DisplayManager:
    """Builds human-readable text for status, orders, logs and maps."""

    def render_status(self, system: Any) -> str:
        """Render the system snapshot: funds, riders, and their orders."""
        riders = system.riders
        lines = [
            f"Simulated tick: {system.tick_count}",
            f"System funds: {system.funds}",
            f"Riders: {len(riders)}",
        ]
        for rider in riders:
            active = [str(o.id) for o in rider.active_orders()]
            lines.append(
                f"  Rider {rider.rider_id}: location ({rider.x}, {rider.y}), "
                f"status {Rider.STATE_NAMES.get(rider.state, 'unknown')}, "
                f"orders {len(active)} [{', '.join(active) or '-'}]"
            )
        issues = system.check_consistency()
        if issues:
            lines.append("Consistency issues:")
            lines.extend(f"  ! {issue}" for issue in issues)
        else:
            lines.append("Consistency check: OK")
        return "\n".join(lines)

    def render_orders(self, orders: Iterable[Any]) -> str:
        """Render a table of all orders with timing and assignment data."""
        orders = list(orders)
        if not orders:
            return "No orders yet."
        lines = [
            "ID   Start  Restaurant   Customer     Dist  Taken  Rider  Status",
        ]
        for o in orders:
            rider = "-" if o.rider_id is None else str(o.rider_id)
            taken = "-" if o.time_taken is None else str(o.time_taken)
            lines.append(
                f"{o.id:<4} {o.start_time:<6} "
                f"{str(o.res_pos):<12} {str(o.cus_pos):<12} "
                f"{o.distance:<5} {taken:<6} {rider:<6} {o.status}"
            )
        return "\n".join(lines)

    def render_rider_log(self, riders: Iterable[Any]) -> str:
        """Render every recorded status change for all riders."""
        lines: List[str] = []
        for rider in riders:
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else str(entry["order_id"])
                lines.append(
                    f"[t={entry['time']}] Rider {entry['rider_id']} "
                    f"{entry['event']} order={order} "
                    f"at ({entry['x']}, {entry['y']}) "
                    f"state={Rider.STATE_NAMES.get(entry['state'], 'unknown')}"
                )
        return "\n".join(lines) if lines else "No rider events recorded."

    def render_map(self, riders: Sequence[Any] = (), orders: Sequence[Any] = (),
                   route: Optional[Sequence[Sequence[int]]] = None) -> str:
        """Render the ASCII map.

        Symbols:
            '#' street, '.' empty, 'S' restaurant, 'C' customer,
            'R' rider, '*' planned route.

        Args:
            riders: Riders to mark on the map.
            orders: Orders whose restaurant/customer points are marked.
            route: Optional expanded route points to draw.
        """
        n = MAP_SIZE // DRAW_STEP + 1
        grid = [["." for _ in range(n)] for _ in range(n)]

        def cell(point: Sequence[int]) -> tuple:
            x, y = int(point[0]), int(point[1])
            return (n - 1 - y // DRAW_STEP, x // DRAW_STEP)

        for row in range(n):
            y = (n - 1 - row) * DRAW_STEP
            for col in range(n):
                x = col * DRAW_STEP
                if x % CELL_SIZE == 0 or y % CELL_SIZE == 0:
                    grid[row][col] = "#"

        for point in route or []:
            r, c = cell(point)
            grid[r][c] = "*"
        for order in orders:
            if order.status == "completed":
                continue
            r, c = cell(order.res_pos)
            grid[r][c] = "S"
            r, c = cell(order.cus_pos)
            grid[r][c] = "C"
        for rider in riders:
            r, c = cell((rider.x, rider.y))
            grid[r][c] = "R"

        lines = ["Map (y increases upward; x from left to right, 0-800):"]
        for row in range(n):
            y = (n - 1 - row) * DRAW_STEP
            lines.append(f"{y:>4} " + " ".join(grid[row]))
        lines.append("     " + " ".join(str(x // DRAW_STEP % 10) for x in range(0, MAP_SIZE + 1, DRAW_STEP)))
        lines.append("Legend: # street  . empty  S restaurant  C customer  R rider  * route")
        return "\n".join(lines)
