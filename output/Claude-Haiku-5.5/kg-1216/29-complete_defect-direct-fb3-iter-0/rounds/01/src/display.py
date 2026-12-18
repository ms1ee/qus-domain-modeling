"""Status display and ASCII map visualisation.

The map is drawn on a canvas with one character per 50 units, so street
lines (every 100 units) fall on even rows and columns and cell centres
(50, 150, ...) fall on odd rows and columns.

Symbols: R = rider, S = restaurant, C = customer, '.' = empty cell,
'#' = street, '*' = route line drawn between recorded positions.
"""

from __future__ import annotations

from typing import Any, Iterable, Optional

from order_model import CELL_SIZE, MAP_SIZE, STATUS_COMPLETED

SCALE = CELL_SIZE // 2                 # units represented by one canvas cell
CANVAS_SIZE = MAP_SIZE // SCALE + 1    # 17 x 17 characters
Point = tuple[int, int]

LEGEND = "Legend: R=Rider S=Restaurant C=Customer .=empty #=street *=route"


class DisplayManager:
    """Builds text output for the command-line interface."""

    # ----- map ---------------------------------------------------------
    def render_map(
        self,
        riders: Iterable[Any] = (),
        orders: Iterable[Any] = (),
        trace: Optional[list[Point]] = None,
    ) -> str:
        """Render the ASCII map.

        Args:
            riders: Riders whose current positions are shown as 'R'.
            orders: Orders whose restaurant ('S') and customer ('C') are shown
                unless completed.
            trace: Optional ordered positions drawn as a connected route.

        Returns:
            Multi-line string containing the map and a legend.
        """
        grid = self._base_grid()
        if trace:
            self._draw_route(grid, trace)
        for order in orders:
            if order.status == STATUS_COMPLETED:
                continue
            self._put(grid, order.restaurant_pos, "S")
            self._put(grid, order.customer_pos, "C")
        for rider in riders:
            self._put(grid, (rider.x, rider.y), "R")
        lines = self._format(grid)
        lines.append(LEGEND)
        return "\n".join(lines)

    @staticmethod
    def _base_grid() -> list[list[str]]:
        """Return an empty canvas with streets on the grid lines."""
        return [
            ["#" if row % 2 == 0 or col % 2 == 0 else "." for col in range(CANVAS_SIZE)]
            for row in range(CANVAS_SIZE)
        ]

    @staticmethod
    def _cell(point: Point) -> tuple[int, int]:
        """Convert a map coordinate to (row, col) on the canvas."""
        x, y = point
        col = min(max(int(x) // SCALE, 0), CANVAS_SIZE - 1)
        row = min(max(int(y) // SCALE, 0), CANVAS_SIZE - 1)
        return row, col

    def _put(self, grid: list[list[str]], point: Point, symbol: str) -> None:
        """Place a symbol at a map coordinate."""
        row, col = self._cell(point)
        grid[row][col] = symbol

    def _draw_route(self, grid: list[list[str]], trace: list[Point]) -> None:
        """Draw Manhattan line segments between consecutive trace points."""
        cells = [self._cell(p) for p in trace]
        for (r1, c1), (r2, c2) in zip(cells, cells[1:]):
            for col in range(min(c1, c2), max(c1, c2) + 1):
                self._route_char(grid, r1, col)
            for row in range(min(r1, r2), max(r1, r2) + 1):
                self._route_char(grid, row, c2)
        for row, col in cells:
            self._route_char(grid, row, col)

    @staticmethod
    def _route_char(grid: list[list[str]], row: int, col: int) -> None:
        """Mark a route cell unless it holds a rider/restaurant/customer."""
        if grid[row][col] in ("#", "."):
            grid[row][col] = "*"

    @staticmethod
    def _format(grid: list[list[str]]) -> list[str]:
        """Convert the canvas to labelled text lines."""
        lines = []
        for row_index, row in enumerate(grid):
            label = f"{row_index * SCALE:>4} " if row_index % 2 == 0 else "     "
            lines.append(label + " ".join(row))
        lines.append("     y/x units: 0-800, streets every 100 units")
        return lines

    # ----- text reports ------------------------------------------------
    @staticmethod
    def render_status(
        tick: int,
        funds: int,
        riders: list[Any],
        active_orders: list[Any],
        problems: list[str],
    ) -> str:
        """Render the status snapshot.

        Args:
            tick: Current simulated tick.
            funds: System fund balance.
            riders: All riders.
            active_orders: Orders not yet completed.
            problems: Consistency problems (empty if healthy).
        """
        lines = [
            f"=== System status (tick {tick}) ===",
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
        ]
        for rider in riders:
            order_text = ", ".join(f"#{o.id}({o.status})" for o in rider.orders) or "none"
            lines.append(
                f"  Rider #{rider.rider_id:<3} {rider.state_name:<11} "
                f"pos=({rider.x},{rider.y}) speed={rider.speed} "
                f"special={'yes' if rider.special_case else 'no'} orders: {order_text}"
            )
        lines.append(f"Active orders: {len(active_orders)}")
        if problems:
            lines.append("Consistency warnings:")
            lines.extend(f"  - {problem}" for problem in problems)
        else:
            lines.append("Consistency check: OK")
        return "\n".join(lines)

    @staticmethod
    def render_orders(orders: list[Any]) -> str:
        """Render a table of all orders.

        Args:
            orders: Orders to display.
        """
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':<5}{'Start':<7}{'Restaurant':<13}{'Customer':<13}"
            f"{'Status':<12}{'Rider':<7}{'Distance':<10}{'Time':<6}"
        )
        lines = [header, "-" * len(header)]
        for o in orders:
            rider = f"#{o.rider_id}" if o.rider_id is not None else "-"
            time_text = str(o.time_taken) if o.time_taken is not None else "-"
            lines.append(
                f"{o.id:<5}{o.start_tick:<7}"
                f"{str(o.restaurant_pos):<13}{str(o.customer_pos):<13}"
                f"{o.status:<12}{rider:<7}{o.distance:<10}{time_text:<6}"
            )
        return "\n".join(lines)

    @staticmethod
    def render_rider_log(riders: list[Any]) -> str:
        """Render every recorded status change of every rider.

        Args:
            riders: Riders whose logs are displayed.
        """
        entries = []
        for rider in riders:
            for entry in rider.log:
                entries.append((entry["tick"], rider.rider_id, entry))
        if not entries:
            return "No rider events recorded."
        entries.sort(key=lambda item: (item[0], item[1]))
        lines = []
        for tick, rider_id, entry in entries:
            order_text = f"order #{entry['order_id']}" if entry["order_id"] is not None else "-"
            lines.append(
                f"t={tick:<6} rider #{rider_id:<3} {entry['event']:<22} "
                f"{order_text:<12} pos=({entry['x']},{entry['y']}) "
                f"state={entry['state_name']}"
            )
        return "\n".join(lines)

    def render_route_report(
        self,
        order: Any,
        rider: Any,
        trace: list[Point],
        new_rider: bool,
        ticks: int,
    ) -> str:
        """Render the result of the start command, including the route map.

        Args:
            order: The order that was submitted.
            rider: The rider assigned to the order.
            trace: Recorded positions of the rider for this order.
            new_rider: Whether a rider was recruited while serving the order.
            ticks: Number of ticks simulated by the command.
        """
        rx, ry = order.res_pos
        cx, cy = order.cus_pos
        gx, gy = order.restaurant_pos
        hx, hy = order.customer_pos
        time_text = order.time_taken if order.time_taken is not None else "in progress"
        lines = [
            f"Order #{order.id} processed",
            f"Restaurant: input ({rx},{ry}) -> grid centre ({gx},{gy})",
            f"Customer:   input ({cx},{cy}) -> grid centre ({hx},{hy})",
            f"New rider added: {'yes' if new_rider else 'no'}",
            f"Assigned rider: #{rider.rider_id} (speed {rider.speed} units/tick)",
            f"Status: {order.status}  ticks elapsed: {ticks}  "
            f"distance: {order.distance}  time taken: {time_text}",
            "Route map:",
            self.render_map(riders=[rider], orders=[order], trace=trace),
        ]
        return "\n".join(lines)
