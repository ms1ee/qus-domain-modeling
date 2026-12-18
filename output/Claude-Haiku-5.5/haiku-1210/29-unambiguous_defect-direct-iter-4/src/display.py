"""Status displays and ASCII map visualisation.

Map legend:
    +   street intersection
    -   horizontal street segment
    |   vertical street segment
    (space) block interior (empty space)
    R   restaurant
    C   customer
    @   rider
    *   route
"""

from typing import Iterable, List, Optional, Sequence, Tuple

from path_planner import PathPlanner, Point
from rider import STATE_NAMES, Rider

PROTECTED_SYMBOLS = {"R", "C", "@"}


class DisplayManager:
    """Builds textual status reports and the ASCII map."""

    def __init__(self, planner: Optional[PathPlanner] = None) -> None:
        """Create a display manager.

        Args:
            planner: Planner describing the map geometry; a default one is used if omitted.
        """
        self.planner = planner or PathPlanner()
        self.canvas_size = 2 * self.planner.steps + 1

    def _cell(self, x: int, y: int) -> Tuple[int, int]:
        """Convert a map point to (row, column) on the character canvas.

        The canvas has one character per 50 units, so intersections fall on
        even rows and columns and street segments on odd positions.
        """
        cell = self.planner.cell_size
        col = int(round(x * 2 / cell))
        row = int(round((self.planner.map_size - y) * 2 / cell))
        col = max(0, min(self.canvas_size - 1, col))
        row = max(0, min(self.canvas_size - 1, row))
        return row, col

    def _base_grid(self) -> List[List[str]]:
        """Return a canvas containing intersections and streets only."""
        grid = [[" "] * self.canvas_size for _ in range(self.canvas_size)]
        steps = self.planner.steps
        cell = self.planner.cell_size
        for i in range(steps + 1):
            for j in range(steps + 1):
                row, col = self._cell(i * cell, j * cell)
                grid[row][col] = "+"
                if i < steps:
                    grid[row][col + 1] = "-"
                if j < steps:
                    grid[row + 1][col] = "|"
        return grid

    def _mark_path(self, grid: List[List[str]], points: Sequence[Point], symbol: str) -> None:
        """Draw straight segments between consecutive points onto the canvas."""
        for start, end in zip(points, points[1:]):
            r1, c1 = self._cell(*start)
            r2, c2 = self._cell(*end)
            if r1 == r2:
                for col in range(min(c1, c2), max(c1, c2) + 1):
                    if grid[r1][col] not in PROTECTED_SYMBOLS:
                        grid[r1][col] = symbol
            elif c1 == c2:
                for row in range(min(r1, r2), max(r1, r2) + 1):
                    if grid[row][c1] not in PROTECTED_SYMBOLS:
                        grid[row][c1] = symbol

    def render_map(self, riders: Iterable[Rider] = (), orders: Iterable[object] = (),
                   route: Optional[Sequence[Point]] = None,
                   start: Optional[Point] = None) -> str:
        """Render the ASCII map with riders, active orders, and an optional route.

        Args:
            riders: Riders to display.
            orders: Orders whose restaurant and customer points should be shown.
            route: Optional list of points to highlight.
            start: Optional starting point preceding the route.

        Returns:
            The map as a multi-line string.
        """
        grid = self._base_grid()
        if route:
            points = list(route)
            if start is not None:
                points = [start] + points
            self._mark_path(grid, points, "*")
        for order in orders:
            if getattr(order, "status", "") == "completed":
                continue
            r, c = self._cell(*order.res_pos)
            grid[r][c] = "R"
            r, c = self._cell(*order.cus_pos)
            grid[r][c] = "C"
        for rider in riders:
            r, c = self._cell(rider.x, rider.y)
            grid[r][c] = "@"
        lines = []
        for row_index, row in enumerate(grid):
            y_value = self.planner.map_size - row_index * self.planner.cell_size // 2
            label = f"{y_value:>4}" if row_index % 2 == 0 else "    "
            lines.append(f"{label} " + "".join(row))
        lines.append("     x: 0 .. 800 (1 char = 50 units, each 2 chars = 100 units)")
        lines.append("     + intersection  - | street  R restaurant  C customer  "
                     "@ rider  * route")
        return "\n".join(lines)

    def render_status(self, tick: int, funds: int, riders: Sequence[Rider]) -> str:
        """Render the system snapshot shown by the ``status`` command."""
        lines = [f"Tick: {tick}", f"System funds: {funds}", f"Riders: {len(riders)}"]
        if not riders:
            lines.append("No riders have been recruited yet.")
            return "\n".join(lines)
        header = f"{'ID':>4} {'Position':>12} {'State':<12} {'Speed':>5} {'Orders':>6}  Order IDs"
        lines.append(header)
        lines.append("-" * len(header))
        for rider in riders:
            order_ids = ", ".join(str(order.id) for order in rider.orders) or "-"
            pos = f"({rider.x}, {rider.y})"
            lines.append(
                f"{rider.rider_id:>4} {pos:>12} {STATE_NAMES.get(rider.state, '?'):<12} "
                f"{rider.speed:>5} {len(rider.orders):>6}  {order_ids}"
            )
        return "\n".join(lines)

    def render_orders(self, orders: Sequence[object]) -> str:
        """Render a table of all orders with timing and assignment details."""
        if not orders:
            return "No orders have been placed yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Dist':>6} {'Taken':>7} {'Rider':>6} {'Status':<12}")
        lines = [header, "-" * len(header)]
        for order in orders:
            taken = order.time_taken
            taken_text = str(taken) if taken is not None else "-"
            rider_text = str(order.rider_id) if order.rider_id is not None else "-"
            lines.append(
                f"{order.id:>4} {order.start_tick:>6} {str(order.res_pos):>12} "
                f"{str(order.cus_pos):>12} {order.distance:>6} {taken_text:>7} "
                f"{rider_text:>6} {order.status:<12}"
            )
        return "\n".join(lines)

    def render_rider_logs(self, riders: Sequence[Rider]) -> str:
        """Render every recorded status change for all riders."""
        if not riders:
            return "No riders have been recruited yet."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} (speed {rider.speed}, "
                         f"state {STATE_NAMES.get(rider.state, '?')})")
            if not rider.log:
                lines.append("  (no events)")
                continue
            lines.append(f"  {'tick':>5}  {'event':<22} {'order':>6}  location")
            for entry in rider.log:
                order_text = str(entry["order_id"]) if entry["order_id"] is not None else "-"
                lines.append(
                    f"  {entry['tick']:>5}  {entry['event']:<22} {order_text:>6}  "
                    f"({entry['x']}, {entry['y']})"
                )
        return "\n".join(lines)

    @staticmethod
    def render_help() -> str:
        """Return the command reference shown by the ``help`` command."""
        return "\n".join([
            "Commands:",
            "  start [rx ry cx cy]  Place an order (restaurant then customer, 0-800).",
            "                       Prompts for the four integers when omitted.",
            "  status               Show system funds and every rider's state.",
            "  orders               Show all orders with timing and assignment.",
            "  riders               Show the event log of every rider.",
            "  tick [n]             Advance the simulation by n ticks (default 1).",
            "  map                  Show the ASCII street map.",
            "  history              Show recent commands.",
            "  help                 Show this help.",
            "  quit / exit          Save state and leave the program.",
            "Shortcuts: s=start st=status o=orders r=riders t=tick m=map h=help",
            "           !! repeats the last command, !N repeats history entry N.",
        ])
