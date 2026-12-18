"""Display helpers: ASCII maps, route graphs and status tables."""

import math
from typing import Any, Dict, Iterable, List, Sequence

from order_model import STATUS_COMPLETED
from path_planner import PathPlanner
from rider import STATE_NAMES


class DisplayManager:
    """Builds text output for the command-line interface.

    Attributes:
        grid_dim: Cells per map side (8).
        planner: PathPlanner used for cell index conversion.
    """

    def __init__(self, grid_dim: int = 8, cell_size: int = 100) -> None:
        """Create a display manager for an 8x8 grid by default."""
        self.grid_dim = grid_dim
        self.planner = PathPlanner(grid_dim=grid_dim, cell_size=cell_size)

    def cell_of(self, point: Sequence[int]):
        """Return the ``(i, j)`` grid cell containing ``point``."""
        return self.planner.to_index((point[0], point[1]))

    def render_map(self, riders: Iterable[Any], orders: Iterable[Any]) -> str:
        """Render the 8x8 ASCII map.

        Symbols: 'R' rider, 'S' restaurant, 'C' customer, '#' street cell
        used by a rider route, '.' empty cell. Riders take precedence over
        other symbols.
        """
        dim = self.grid_dim
        grid = [["." for _ in range(dim)] for _ in range(dim)]
        riders = list(riders)
        for rider in riders:
            for node in rider.route:
                i, j = self.cell_of(node)
                grid[j][i] = "#"
        for order in orders:
            if order.status == STATUS_COMPLETED:
                continue
            i, j = self.cell_of(order.res_pos)
            grid[j][i] = "S"
            i, j = self.cell_of(order.cus_pos)
            grid[j][i] = "C"
        for rider in riders:
            i, j = self.cell_of((rider.x, rider.y))
            grid[j][i] = "R"

        lines = ["Map (x increases to the right, y increases upwards):"]
        lines.append("     " + " ".join(str(i) for i in range(dim)))
        for j in reversed(range(dim)):
            lines.append(f"y={j}  " + " ".join(grid[j]))
        lines.append("Legend: R rider  S restaurant  C customer  # street  . empty")
        return "\n".join(lines)

    def _canvas_pos(self, point: Sequence[int]):
        """Map a lane node to its (row, col) position on the detailed canvas."""
        i, j = self.cell_of(point)
        return 2 * (self.grid_dim - 1 - j), 2 * i

    def render_route(self, order: Any, speed: int) -> str:
        """Render the route of ``order`` as a connected line graph.

        Lane nodes are drawn as '.', route segments and nodes as '#', with
        'R' marking the rider start, 'S' the restaurant and 'C' the customer.
        """
        dim = self.grid_dim
        size = 2 * dim - 1
        canvas = [[" " for _ in range(size)] for _ in range(size)]
        for j in range(dim):
            for i in range(dim):
                canvas[2 * (dim - 1 - j)][2 * i] = "."

        points = [self._canvas_pos(p) for p in order.route_nodes]
        for (r1, c1), (r2, c2) in zip(points, points[1:]):
            canvas[(r1 + r2) // 2][(c1 + c2) // 2] = "#"
            canvas[r1][c1] = "#"
            canvas[r2][c2] = "#"
        if points:
            canvas[points[0][0]][points[0][1]] = "R"
        r, c = self._canvas_pos(order.res_pos)
        canvas[r][c] = "S"
        r, c = self._canvas_pos(order.cus_pos)
        canvas[r][c] = "C"

        if order.time_taken is not None:
            timing = f"time {order.time_taken} ticks"
        else:
            estimate = math.ceil(order.distance / speed) if speed else 0
            timing = f"estimated {estimate} ticks"
        header = (f"Route for order #{order.id} | rider #{order.rider_id} | "
                  f"speed {speed} units/tick | {timing} | distance {order.distance}")
        lines = [header, "   " + " ".join(str(i) for i in range(dim))]
        for row_index, row in enumerate(canvas):
            if row_index % 2 == 0:
                label = f"{dim - 1 - row_index // 2:>2} "
            else:
                label = "   "
            lines.append(label + " ".join(row))
        return "\n".join(lines)

    def render_status(self, snapshot: Dict[str, Any]) -> str:
        """Render the system snapshot produced by SystemManager.snapshot()."""
        lines = [
            f"Tick: {snapshot['tick']}",
            f"System funds: {snapshot['funds']} (recruit threshold {snapshot['recruit_threshold']})",
            f"Riders: {snapshot['rider_count']}",
            f"Active orders: {snapshot['active_orders'] or 'none'}",
            f"Pending orders: {snapshot['pending_orders'] or 'none'}",
        ]
        for rider in snapshot["riders"]:
            lines.append(
                f"  Rider #{rider['rider_id']:<3} pos ({rider['x']}, {rider['y']})  "
                f"state: {rider['state_name']:<11} orders: {rider['orders'] or '-'}"
            )
        return "\n".join(lines)

    def render_orders(self, orders: Iterable[Any]) -> str:
        """Render a table with details for every order."""
        orders = list(orders)
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Distance':>9} {'Time':>6} {'Rider':>6} {'Status':<10}")
        lines = [header, "-" * len(header)]
        for order in orders:
            time_text = "-" if order.time_taken is None else str(order.time_taken)
            rider_text = "-" if order.rider_id is None else f"#{order.rider_id}"
            lines.append(
                f"{order.id:>4} {order.created_tick:>6} "
                f"{str(order.res_pos):>12} {str(order.cus_pos):>12} "
                f"{order.distance:>9} {time_text:>6} {rider_text:>6} {order.status:<10}"
            )
        return "\n".join(lines)

    def render_riders(self, riders: Iterable[Any]) -> str:
        """Render every status change recorded for every rider."""
        riders = list(riders)
        if not riders:
            return "No riders recruited yet."
        lines: List[str] = []
        for rider in riders:
            order_ids = [o.id for o in rider.orders] or "-"
            lines.append(
                f"Rider #{rider.rider_id} | pos ({rider.x}, {rider.y}) | "
                f"state: {rider.state_name} | speed {rider.speed} | "
                f"orders: {order_ids} | special case: {rider.special_case}"
            )
            if not rider.log:
                lines.append("   (no events)")
            for entry in rider.log:
                order_text = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"   t={entry['time']:<6} {entry['event']:<22} order {order_text:<6} "
                    f"pos ({entry['x']}, {entry['y']}) state {entry['state_name']}"
                )
        return "\n".join(lines)
