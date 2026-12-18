"""Status, order and map rendering for the command-line interface."""

from typing import Any, Iterable, List, Optional, Sequence

from path_planner import DISPLAY_STEP, MAP_SIZE, PathPlanner, Point
from rider import STATE_NAMES

MAP_CELLS = MAP_SIZE // DISPLAY_STEP + 1


def _to_cell(point: Point) -> Point:
    """Convert a map coordinate to a display column/row index.

    Args:
        point: Map coordinate as (x, y).

    Returns:
        Tuple (column, row) clamped to the display range.
    """
    col = min(MAP_CELLS - 1, max(0, (point[0] + DISPLAY_STEP // 2) // DISPLAY_STEP))
    row = min(MAP_CELLS - 1, max(0, (point[1] + DISPLAY_STEP // 2) // DISPLAY_STEP))
    return col, row


class DisplayManager:
    """Builds textual views of the simulation state."""

    def render_status(self, funds: int, time_now: int, riders: Sequence[Any]) -> str:
        """Render a snapshot of funds, time and every rider.

        Args:
            funds: Current system funds.
            time_now: Current simulated tick.
            riders: Rider objects.

        Returns:
            Multi-line status text.
        """
        lines = [
            f"Time: tick {time_now}",
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
        ]
        for rider in riders:
            active = rider.active_orders()
            order_desc = ", ".join(f"#{o.id}({o.status})" for o in active) or "none"
            lines.append(
                f"  Rider #{rider.rider_id}: position=({rider.x}, {rider.y}) "
                f"state={STATE_NAMES.get(rider.state, 'unknown')} "
                f"active_orders={len(active)} orders=[{order_desc}]"
            )
        return "\n".join(lines)

    def render_orders(self, orders: Iterable[Any]) -> str:
        """Render a table of all orders.

        Args:
            orders: Order objects.

        Returns:
            Multi-line table text.
        """
        rows = ["ID  Start  Restaurant   Customer     Distance  Time  Rider  Status"]
        count = 0
        for o in orders:
            count += 1
            rider = f"#{o.rider_id}" if o.rider_id is not None else "-"
            taken = str(o.time_taken) if o.time_taken is not None else "-"
            rows.append(
                f"{o.id:<3} {o.start_time:<6} {str(o.res_pos):<12} "
                f"{str(o.cus_pos):<12} {o.distance:<9} {taken:<5} "
                f"{rider:<6} {o.status}"
            )
        if count == 0:
            rows.append("No orders yet.")
        return "\n".join(rows)

    def render_rider_log(self, riders: Sequence[Any]) -> str:
        """Render the status-change history of every rider.

        Args:
            riders: Rider objects.

        Returns:
            Multi-line log text.
        """
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            for entry in rider.log:
                order = f"order #{entry['order_id']}" if entry["order_id"] else "-"
                state = STATE_NAMES.get(entry["state"], "unknown")
                lines.append(
                    f"  t={entry['time']:<5} {entry['event']:<22} {order:<12} "
                    f"at ({entry['x']}, {entry['y']}) state={state}"
                )
        return "\n".join(lines) if lines else "No rider activity yet."

    def render_map(self, orders: Iterable[Any] = (), riders: Iterable[Any] = (),
                   route: Optional[Sequence[Point]] = None) -> str:
        """Render the ASCII map.

        Symbols: '#' street, '.' empty space, 'S' restaurant, 'C' customer,
        'R' rider, '*' planned route.

        Args:
            orders: Orders whose restaurant and customer should be shown.
            riders: Riders to show.
            route: Optional polyline corner points to draw as a route.

        Returns:
            Multi-line map text.
        """
        grid = [["." for _ in range(MAP_CELLS)] for _ in range(MAP_CELLS)]
        for row in range(MAP_CELLS):
            for col in range(MAP_CELLS):
                x, y = col * DISPLAY_STEP, row * DISPLAY_STEP
                if x % 100 == 0 or y % 100 == 0:
                    grid[row][col] = "#"

        if route:
            for point in PathPlanner.densify(list(route)):
                col, row = _to_cell(point)
                grid[row][col] = "*"

        for order in orders:
            if order.status == "completed":
                continue
            col, row = _to_cell(order.res_pos)
            grid[row][col] = "S"
            col, row = _to_cell(order.cus_pos)
            grid[row][col] = "C"

        for rider in riders:
            col, row = _to_cell(rider.position)
            grid[row][col] = "R"

        lines = ["y\\x " + "".join(str((c * DISPLAY_STEP) // 100 % 10) for c in range(MAP_CELLS))]
        for row in range(MAP_CELLS):
            label = f"{row * DISPLAY_STEP:>3} " if row * DISPLAY_STEP % 100 == 0 else "    "
            lines.append(label + "".join(grid[row]))
        lines.append("Legend: R=Rider S=Restaurant C=Customer #=Street .=Empty *=Route")
        return "\n".join(lines)
