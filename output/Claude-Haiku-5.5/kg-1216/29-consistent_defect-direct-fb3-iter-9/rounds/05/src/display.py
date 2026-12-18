"""Status displays, order summaries and ASCII map rendering."""

from typing import List, Optional, Sequence, Tuple

import globalvar
from order_model import STATUS_COMPLETED, STATUS_REJECTED
from path_planner import MAP_SIZE, PathPlanner
from rider import STATE_NAMES, Rider

Point = Tuple[int, int]

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Place an order (restaurant then customer, 0-1000). Prompts if omitted.
  status (s)           Show funds and every rider's location, state and orders.
  orders (o)           Show details for all orders.
  riders (r)           Show the status-change log for all riders.
  map (m)              Show the ASCII map with riders and active orders.
  tick [n] (t)         Advance the simulation by n ticks (default 1).
  run                  Advance until all active orders are delivered.
  save [file]          Save state to JSON (default simulation_state.json).
  history (hist)       Show command history. Use !! or !n to repeat commands.
  help (h, ?)          Show this help.
  quit (q) / exit (x)  Exit the program."""

MAP_CELL = 50
MAP_CELLS = MAP_SIZE // MAP_CELL + 1  # 17 characters per side


class DisplayManager:
    """Formats simulation data for the command line."""

    @staticmethod
    def banner() -> str:
        """Return the startup banner text."""
        return ("Food Delivery Order Dispatch Simulator\n"
                "Type 'help' for commands, 'quit' to exit.")

    @staticmethod
    def _index(value: int) -> int:
        """Map a coordinate in units to a map cell index (0..16)."""
        return max(0, min(MAP_CELLS - 1, (int(value) + MAP_CELL // 2) // MAP_CELL))

    @staticmethod
    def _draw_segment(grid: List[List[str]], start: Point, end: Point, symbol: str) -> None:
        """Draw an axis-aligned route segment between two map cell indices.

        Args:
            grid: Character grid indexed as ``grid[cy][cx]``.
            start: Start cell ``(cx, cy)``.
            end: End cell ``(cx, cy)``.
            symbol: Character to draw.
        """
        sx, sy = start
        ex, ey = end
        for cx in range(min(sx, ex), max(sx, ex) + 1):
            grid[sy][cx] = symbol
        for cy in range(min(sy, ey), max(sy, ey) + 1):
            grid[cy][ex] = symbol

    @classmethod
    def render_map(cls, route: Optional[Sequence[Point]] = None) -> str:
        """Render the ASCII map.

        Symbols: '#' street, '.' empty, '*' planned route, 'S' restaurant,
        'C' customer, 'R' rider. Each character represents 50 units.

        Args:
            route: Optional corner points of a route to draw.

        Returns:
            Multi-line string containing the map and legend.
        """
        n = MAP_CELLS
        grid = [["." for _ in range(n)] for _ in range(n)]
        for cy in range(n):
            for cx in range(n):
                if PathPlanner.is_on_street(cx * MAP_CELL, cy * MAP_CELL):
                    grid[cy][cx] = "#"

        if route and len(route) > 1:
            cells = [(cls._index(x), cls._index(y)) for x, y in route]
            for a, b in zip(cells, cells[1:]):
                cls._draw_segment(grid, a, b, "*")

        from order_model import STATUS_PENDING  # local import keeps module graph simple
        for order in globalvar.get_value("orders", []) or []:
            if order.status in (STATUS_COMPLETED, STATUS_REJECTED):
                continue
            rx, ry = order.res_pos
            cx, cy = order.cus_pos
            grid[cls._index(ry)][cls._index(rx)] = "S"
            grid[cls._index(cy)][cls._index(cx)] = "C"
            _ = STATUS_PENDING

        for rider in globalvar.get_value("riders", []) or []:
            grid[cls._index(rider.y)][cls._index(rider.x)] = "R"

        lines = ["Map (1 char = 50 units, origin bottom-left):"]
        for cy in reversed(range(n)):
            lines.append(f"{cy * MAP_CELL:>4} " + " ".join(grid[cy]))
        lines.append("     " + " ".join(str(i % 10) for i in range(n)))
        lines.append("Legend: R=rider S=restaurant C=customer #=street *=route .=empty")
        return "\n".join(lines)

    @staticmethod
    def format_status(funds: int, riders: Sequence[Rider], tick: int) -> str:
        """Format the system status snapshot.

        Args:
            funds: Current fund balance.
            riders: All riders.
            tick: Current simulated tick.

        Returns:
            Multi-line status text.
        """
        lines = [f"Tick: {tick}", f"System funds: {funds}", f"Riders: {len(riders)}"]
        for rider in riders:
            active = [str(o.id) for o in rider.active_orders()]
            lines.append(
                f"  Rider #{rider.rider_id} | position ({rider.x}, {rider.y}) | "
                f"state: {STATE_NAMES.get(rider.state, rider.state)} | "
                f"orders: {len(rider.orders)} total, active: "
                f"{', '.join(active) if active else 'none'} | "
                f"special case: {'yes' if rider.special_case else 'no'}")
        if not riders:
            lines.append("  No riders on duty.")
        return "\n".join(lines)

    @staticmethod
    def format_orders(orders: Sequence) -> str:
        """Format the order table.

        Args:
            orders: All orders.

        Returns:
            Multi-line table text.
        """
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Dist':>6} {'Taken':>6} {'Rider':>6} {'Status':>10}")
        lines = [header, "-" * len(header)]
        for o in orders:
            taken = o.time_taken()
            rider = f"#{o.rider_id}" if o.rider_id is not None else "-"
            lines.append(
                f"{o.id:>4} {o.start_tick:>6} {str(o.res_pos):>12} {str(o.cus_pos):>12} "
                f"{o.distance():>6} {('-' if taken is None else str(taken)):>6} "
                f"{rider:>6} {o.status:>10}")
        return "\n".join(lines)

    @staticmethod
    def format_rider_logs(riders: Sequence[Rider]) -> str:
        """Format every rider's status-change log.

        Args:
            riders: All riders.

        Returns:
            Multi-line log text.
        """
        if not riders:
            return "No riders on duty."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = entry["order_id"] if entry["order_id"] is not None else "-"
                lines.append(
                    f"  t={entry['tick']:>4} | {entry['event']:<22} | order {order:>3} | "
                    f"pos ({entry['x']}, {entry['y']}) | "
                    f"state {STATE_NAMES.get(entry['state'], entry['state'])}")
        return "\n".join(lines)

    @staticmethod
    def format_order_result(order, rider: Rider, recruited: bool, points: Sequence[Point],
                            ticks: int) -> str:
        """Format the response to a successfully accepted order.

        Args:
            order: The accepted order.
            rider: The assigned rider.
            recruited: Whether a new rider was recruited for this order.
            points: Route corner points.
            ticks: Estimated ticks for the route.

        Returns:
            Multi-line summary text.
        """
        length = PathPlanner.path_length(points)
        new_rider = f"yes (Rider #{rider.rider_id})" if recruited else "no"
        return "\n".join([
            f"Order #{order.id} accepted.",
            f"  Restaurant grid point: {order.res_pos}",
            f"  Customer grid point:   {order.cus_pos}",
            f"  New rider added: {new_rider}",
            f"  Assigned rider: #{rider.rider_id} at ({rider.x}, {rider.y}), "
            f"speed {rider.speed} units/tick",
            f"  Route length: {length} units, estimated time: {ticks} ticks "
            f"(from rider's current position, excluding queued orders)",
        ])
