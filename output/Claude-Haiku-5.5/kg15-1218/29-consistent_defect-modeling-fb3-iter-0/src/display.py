"""Status display and ASCII map visualisation."""

from typing import Iterable, List, Optional

from order_model import Order
from path_planner import CELL_SIZE, MAP_SIZE, Route
from rider import STATE_NAMES, Rider

STEP = 50  # Units represented by one character on the map.


class DisplayManager:
    """Renders status reports, order tables, rider histories, and the map.

    The ASCII map samples the 800x800 area every 50 units, producing a
    17x17 character board: 16x16 cells plus their boundary lines.

    Attributes:
        map_rows: Number of rows in the ASCII map.
        map_cols: Number of columns in the ASCII map.
    """

    def __init__(self) -> None:
        """Create a display manager with the default map dimensions."""
        self.map_rows = MAP_SIZE // STEP + 1
        self.map_cols = MAP_SIZE // STEP + 1

    @staticmethod
    def _to_cell(value: int) -> int:
        """Convert a coordinate in units to a map index."""
        return int(round(value / STEP))

    def render_map(
        self,
        riders: Iterable[Rider],
        orders: Iterable[Order] = (),
        route: Optional[Route] = None,
    ) -> str:
        """Render the ASCII map with riders, restaurants, customers, and routes.

        Symbols: ``R`` rider, ``S`` restaurant, ``C`` customer, ``#`` street,
        ``.`` empty space, ``*`` planned route.

        Args:
            riders: Riders to plot.
            orders: Orders whose restaurant and customer locations are plotted.
            route: Optional route to draw as a connected line.

        Returns:
            The map as a multi-line string.
        """
        grid = [["." for _ in range(self.map_cols)] for _ in range(self.map_rows)]

        for row in range(self.map_rows):
            for col in range(self.map_cols):
                px, py = col * STEP, row * STEP
                if px % CELL_SIZE == 0 or py % CELL_SIZE == 0:
                    grid[row][col] = "#"

        if route is not None:
            for start, end in zip(route.waypoints, route.waypoints[1:]):
                self._draw_segment(grid, start, end, "*")

        for order in orders:
            self._mark(grid, order.res_pos, "S")
            self._mark(grid, order.cus_pos, "C")

        for rider in riders:
            self._mark(grid, (rider.x, rider.y), "R")

        lines = ["   " + "".join(str(c % 10) for c in range(self.map_cols))]
        for row_index, row in enumerate(grid):
            lines.append(f"{row_index * STEP:>4}" + "".join(row))
        lines.append("Legend: R=Rider S=Restaurant C=Customer #=Street .=Empty *=Route")
        return "\n".join(lines)

    def _mark(self, grid: List[List[str]], point, symbol: str) -> None:
        """Place a symbol on the grid at a coordinate."""
        col = self._to_cell(point[0])
        row = self._to_cell(point[1])
        if 0 <= row < self.map_rows and 0 <= col < self.map_cols:
            grid[row][col] = symbol

    def _draw_segment(self, grid: List[List[str]], start, end, symbol: str) -> None:
        """Draw an axis-aligned route segment onto the grid."""
        (ax, ay), (bx, by) = start, end
        if ax == bx:
            low, high = sorted((ay, by))
            for value in range(self._ceil_step(low), self._floor_step(high) + 1):
                self._mark(grid, (ax, value * STEP), symbol)
        elif ay == by:
            low, high = sorted((ax, bx))
            for value in range(self._ceil_step(low), self._floor_step(high) + 1):
                self._mark(grid, (value * STEP, ay), symbol)

    @staticmethod
    def _ceil_step(value: int) -> int:
        return -(-value // STEP)

    @staticmethod
    def _floor_step(value: int) -> int:
        return value // STEP

    def render_status(self, funds: int, simulated_time: int, riders: List[Rider]) -> str:
        """Render a snapshot of funds, riders, states, and order lists.

        Args:
            funds: Current system fund balance.
            simulated_time: Current simulated tick.
            riders: All riders in the system.

        Returns:
            A formatted status report.
        """
        lines = [
            "=== System Status ===",
            f"Simulated time : {simulated_time}",
            f"Funds          : {funds}",
            f"Rider count    : {len(riders)}",
        ]
        for rider in riders:
            state = STATE_NAMES.get(rider.state, "unknown")
            order_ids = [str(o.id) for o in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id}: location=({rider.x},{rider.y}) "
                f"status={state} active_orders={rider.active_order_count()} "
                f"orders=[{', '.join(order_ids) if order_ids else '-'}]"
            )
        if not riders:
            lines.append("  (no riders)")
        return "\n".join(lines)

    def render_orders(self, orders: Iterable[Order]) -> str:
        """Render a table with details of every order.

        Args:
            orders: Orders to display.

        Returns:
            A formatted table.
        """
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Dist':>6} {'Ticks':>6} {'Rider':>6} {'Status':>10} {'Eff':>7}"
        )
        lines = ["=== Orders ===", header]
        count = 0
        for order in orders:
            count += 1
            rider = f"#{order.rider_id}" if order.rider_id is not None else "-"
            lines.append(
                f"{order.id:>4} {order.start_time:>6} "
                f"{str(order.res_pos):>12} {str(order.cus_pos):>12} "
                f"{order.distance:>6.0f} {order.time_taken:>6} {rider:>6} "
                f"{order.status:>10} {order.efficiency:>7.2f}"
            )
        if count == 0:
            lines.append("  (no orders)")
        return "\n".join(lines)

    def render_rider_history(self, riders: Iterable[Rider]) -> str:
        """Render every recorded status change for all riders.

        Args:
            riders: Riders whose logs should be displayed.

        Returns:
            A formatted event history.
        """
        lines = ["=== Rider Event History ==="]
        any_events = False
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            for entry in rider.log:
                any_events = True
                order_text = (
                    f"order #{entry['order_id']}" if entry["order_id"] is not None else "-"
                )
                state = STATE_NAMES.get(entry["state"], "unknown")
                lines.append(
                    f"  t={entry['time']:>4}  {entry['event']:<22} {order_text:<12} "
                    f"at ({entry['x']},{entry['y']}) state={state}"
                )
        if not any_events:
            lines.append("  (no events)")
        return "\n".join(lines)

    def render_route_summary(self, route: Route, speed: int) -> str:
        """Render the waypoint list and time estimate for a route.

        Args:
            route: The planned route.
            speed: Rider speed in units per tick.

        Returns:
            A formatted summary.
        """
        points = " -> ".join(f"({x},{y})" for x, y in route.waypoints)
        return (
            f"Route: {points}\n"
            f"Speed: {speed} units/tick, estimated time: {route.estimated_ticks} ticks"
        )
