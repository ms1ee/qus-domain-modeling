"""Status display and ASCII map rendering for the command line."""

from __future__ import annotations

from typing import Any, Iterable, List, Sequence

from order_model import STATUS_COMPLETED
from path_planner import GRID_SIZE, Cell, point_to_cell
from rider import STATE_NAMES


class DisplayManager:
    """Builds the text shown to the user for status, orders and maps."""

    SYMBOL_RIDER = "R"
    SYMBOL_RESTAURANT = "S"
    SYMBOL_CUSTOMER = "C"
    SYMBOL_STREET = "#"
    SYMBOL_EMPTY = "."

    def render_map(self, riders: Iterable[Any] = (),
                   orders: Iterable[Any] = (),
                   route_cells: Sequence[Cell] = ()) -> str:
        """Render the 8x8 ASCII map.

        Symbols: R rider, S restaurant, C customer, # street on a route,
        '.' empty.  Row ``y7`` is printed at the top.

        Args:
            riders: Riders to mark on the map.
            orders: Orders whose restaurant and customer cells are marked.
            route_cells: Grid cells to draw as streets.

        Returns:
            Multi-line string.
        """
        grid: List[List[str]] = [[self.SYMBOL_EMPTY] * GRID_SIZE
                                 for _ in range(GRID_SIZE)]
        for gx, gy in route_cells:
            grid[gy][gx] = self.SYMBOL_STREET
        for order in orders:
            if order.status == STATUS_COMPLETED:
                continue
            rx, ry = point_to_cell(order.res_pos)
            grid[ry][rx] = self.SYMBOL_RESTAURANT
            cx, cy = point_to_cell(order.cus_pos)
            grid[cy][cx] = self.SYMBOL_CUSTOMER
        for rider in riders:
            gx, gy = point_to_cell(rider.position)
            grid[gy][gx] = self.SYMBOL_RIDER
        lines = ["   " + " ".join(str(gx) for gx in range(GRID_SIZE))]
        for gy in reversed(range(GRID_SIZE)):
            lines.append(f"y{gy} " + " ".join(grid[gy]))
        lines.append("Legend: R rider, S restaurant, C customer, "
                     "# street, . empty")
        return "\n".join(lines)

    def render_status(self, funds: int, sim_time: int, riders: Sequence[Any],
                      pending_count: int, issues: Sequence[str] = ()) -> str:
        """Render the system snapshot.

        Args:
            funds: Current fund balance.
            sim_time: Current simulated time.
            riders: All riders.
            pending_count: Number of orders waiting for a rider.
            issues: Consistency issues found by the system.

        Returns:
            Multi-line string.
        """
        lines = [
            f"Funds: {funds}",
            f"Simulated time: {sim_time} tick(s)",
            f"Riders: {len(riders)}",
            f"Pending orders: {pending_count}",
        ]
        for rider in riders:
            order_ids = [order.id for order in rider.orders] or "none"
            cell = point_to_cell(rider.position)
            lines.append(
                f"  R{rider.rider_id}: state={rider.state_name} "
                f"pos=({rider.x},{rider.y}) cell={cell} "
                f"speed={rider.speed} orders={order_ids}"
                f"{' [special]' if rider.special_case else ''}")
        if issues:
            lines.append("Consistency issues:")
            lines.extend(f"  - {issue}" for issue in issues)
        else:
            lines.append("Consistency: OK")
        return "\n".join(lines)

    def render_orders(self, orders: Sequence[Any]) -> str:
        """Render a table of all orders.

        Args:
            orders: Orders to display.

        Returns:
            Multi-line string.
        """
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} "
                  f"{'Customer':>12} {'Dist':>6} {'Taken':>6} "
                  f"{'Rider':>6} {'Status':>12}")
        lines = [header, "-" * len(header)]
        for order in orders:
            taken = order.time_taken
            rider = f"R{order.rider_id}" if order.rider_id is not None else "-"
            lines.append(
                f"{order.id:>4} {order.start_time:>6} "
                f"{str(point_to_cell(order.res_pos)):>12} "
                f"{str(point_to_cell(order.cus_pos)):>12} "
                f"{order.distance:>6} "
                f"{(str(taken) if taken is not None else '-'):>6} "
                f"{rider:>6} {order.status:>12}")
        return "\n".join(lines)

    def render_rider_logs(self, riders: Sequence[Any]) -> str:
        """Render every status change recorded for every rider.

        Args:
            riders: Riders whose logs should be shown.

        Returns:
            Multi-line string.
        """
        if not riders:
            return "No riders registered."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider R{rider.rider_id} "
                         f"(state={rider.state_name}, "
                         f"{len(rider.log)} record(s))")
            for entry in rider.log:
                order = entry["order_id"] if entry["order_id"] is not None else "-"
                state = STATE_NAMES.get(entry["state"], "unknown")
                lines.append(
                    f"  t={entry['time']:>4} {entry['event']:<22} "
                    f"order={order!s:<4} pos=({entry['x']},{entry['y']}) "
                    f"state={state}")
        return "\n".join(lines)
