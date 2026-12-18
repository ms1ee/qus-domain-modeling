"""Status display and ASCII map visualisation.

Map legend:
    R  rider          S  restaurant          C  customer
    #  street         .  block interior      *  route

The map is drawn on a 17x17 lattice where each character represents a point
every 50 units. Streets are the lattice lines at multiples of 100 and the
centre of each of the 64 blocks (odd/odd lattice points) is shown as '.'.
Axes: x increases to the right, y increases downward.
"""

from __future__ import annotations

from typing import Iterable, Sequence

from order_model import Order
from rider import Rider, STATE_NAMES

LATTICE_SIZE = 17
LATTICE_STEP = 50
LEGEND = "Legend: R=rider S=restaurant C=customer #=street .=block *=route"


class DisplayManager:
    """Renders statuses, rider logs, order tables and ASCII maps."""

    @staticmethod
    def state_name(state: int) -> str:
        """Return the readable name for a rider state enum value."""
        return STATE_NAMES.get(state, "unknown")

    def render_status(
        self,
        funds: int,
        riders: Sequence[Rider],
        pending_orders: Sequence[Order],
        tick: int,
    ) -> str:
        """Build the snapshot shown by the ``status`` command.

        Args:
            funds: Current system funds.
            riders: All riders in the roster.
            pending_orders: Orders waiting for a rider.
            tick: Current simulated tick.

        Returns:
            Multi-line status text.
        """
        lines = [
            f"Simulation tick : {tick}",
            f"System funds    : {funds}",
            f"Rider count     : {len(riders)}",
            f"Pending orders  : {len(pending_orders)}",
        ]
        if not riders:
            lines.append("No riders recruited yet (recruitment needs funds >= 300).")
        for rider in riders:
            order_ids = [order.id for order in rider.orders] or "none"
            lines.append(
                f"  Rider #{rider.rider_id:<4} state={self.state_name(rider.state):<11}"
                f"({rider.state}) pos=({rider.x}, {rider.y}) speed={rider.speed} "
                f"orders={order_ids}"
            )
        if pending_orders:
            ids = ", ".join(str(order.id) for order in pending_orders)
            lines.append(f"  Pending order IDs: {ids}")
        return "\n".join(lines)

    def render_riders(self, riders: Sequence[Rider]) -> str:
        """Print every recorded status change for all riders.

        Args:
            riders: Riders whose logs should be shown.

        Returns:
            Multi-line text, one line per log entry.
        """
        lines: list[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} ({len(rider.log)} events):")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_text = entry["order_id"] if entry["order_id"] is not None else "-"
                lines.append(
                    f"  tick {entry.get('tick', 0):>6} | {entry['event']:<22} | "
                    f"order {order_text:<5} | pos ({entry.get('x')}, {entry.get('y')}) | "
                    f"state {self.state_name(entry.get('state', 0))}"
                )
        return "\n".join(lines) if lines else "No riders recruited yet."

    def render_orders(self, orders: Sequence[Order]) -> str:
        """Build a table of every order.

        Args:
            orders: Orders to display.

        Returns:
            Multi-line table text.
        """
        if not orders:
            return "No orders have been placed yet."
        header = (
            f"{'ID':<5}{'Start':<8}{'Restaurant':<18}{'Customer':<18}"
            f"{'Dist':<7}{'Time':<7}{'Rider':<7}{'Status':<12}"
        )
        lines = [header, "-" * len(header)]
        for order in orders:
            time_text = str(order.time_taken) if order.time_taken is not None else "-"
            rider_text = f"#{order.rider_id}" if order.rider_id is not None else "-"
            lines.append(
                f"{order.id:<5}{order.start_tick:<8}"
                f"{str(order.res_pos):<18}{str(order.cus_pos):<18}"
                f"{order.distance:<7}{time_text:<7}{rider_text:<7}{order.status:<12}"
            )
        return "\n".join(lines)

    def render_map(
        self,
        riders: Iterable[Rider] = (),
        orders: Iterable[Order] = (),
        route_points: Sequence[tuple[int, int]] | None = None,
    ) -> str:
        """Render the 8x8 grid map with riders, restaurants and customers.

        Args:
            riders: Riders to mark with 'R'.
            orders: Orders whose restaurant ('S') and customer ('C') are shown.
            route_points: Optional route polyline drawn with '*'.

        Returns:
            Multi-line ASCII map.
        """
        grid = self._base_grid()
        if route_points:
            self._draw_route(grid, route_points)
        for order in orders:
            if order.status == Order.COMPLETED:
                continue
            self._put(grid, order.res_pos, "S")
            self._put(grid, order.cus_pos, "C")
        for rider in riders:
            self._put(grid, rider.position(), "R")
        return self._format(grid, "Map (x: left->right 0..800, y: top->bottom 0..800)")

    def render_route_map(self, rider: Rider, order: Order) -> str:
        """Render the route taken by ``rider`` while serving ``order``.

        Args:
            rider: Rider that served the order.
            order: The order being displayed.

        Returns:
            Multi-line ASCII map with the route, speed and timing header.
        """
        grid = self._base_grid()
        self._draw_route(grid, rider.trail)
        self._put(grid, order.res_pos, "S")
        self._put(grid, order.cus_pos, "C")
        self._put(grid, rider.position(), "R")
        header = (
            f"Route map for order #{order.id} | rider #{rider.rider_id} | "
            f"speed {rider.speed} units/tick | time {order.time_taken} ticks"
        )
        return self._format(grid, header)

    # ------------------------------------------------------------------
    # Grid helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _base_grid() -> list[list[str]]:
        """Create the lattice with streets and block interiors."""
        grid: list[list[str]] = []
        for j in range(LATTICE_SIZE):
            row = []
            for i in range(LATTICE_SIZE):
                row.append("#" if (i % 2 == 0 or j % 2 == 0) else ".")
            grid.append(row)
        return grid

    @staticmethod
    def _cell(point: tuple[int, int]) -> tuple[int, int]:
        """Map a map coordinate to lattice column/row indices."""
        x, y = point
        col = min(max((int(x) + LATTICE_STEP // 2) // LATTICE_STEP, 0), LATTICE_SIZE - 1)
        row = min(max((int(y) + LATTICE_STEP // 2) // LATTICE_STEP, 0), LATTICE_SIZE - 1)
        return col, row

    def _put(self, grid: list[list[str]], point: tuple[int, int], symbol: str) -> None:
        """Place a symbol at the lattice cell nearest to ``point``."""
        col, row = self._cell(point)
        grid[row][col] = symbol

    def _draw_route(self, grid: list[list[str]], points: Sequence[tuple[int, int]]) -> None:
        """Draw a connected route using '*' on streets and blocks.

        Consecutive points are joined by an L-shaped path (horizontal then
        vertical). Symbols already on the grid are preserved.
        """
        if not points:
            return
        if len(points) == 1:
            self._mark_route(grid, *self._cell(points[0]))
            return
        for a, b in zip(points, points[1:]):
            c1, r1 = self._cell(a)
            c2, r2 = self._cell(b)
            for col in range(min(c1, c2), max(c1, c2) + 1):
                self._mark_route(grid, col, r1)
            for row in range(min(r1, r2), max(r1, r2) + 1):
                self._mark_route(grid, c2, row)

    @staticmethod
    def _mark_route(grid: list[list[str]], col: int, row: int) -> None:
        """Mark a lattice cell as route unless it holds a symbol."""
        if grid[row][col] in ("#", "."):
            grid[row][col] = "*"

    @staticmethod
    def _format(grid: list[list[str]], title: str) -> str:
        """Convert the lattice into printable text with axis labels."""
        lines = [title]
        for j, row in enumerate(grid):
            lines.append(f"{j * LATTICE_STEP:>4} " + " ".join(row))
        lines.append("     " + " ".join(str((i * LATTICE_STEP) // 100) if i % 2 == 0 else " " for i in range(LATTICE_SIZE)))
        lines.append(LEGEND)
        return "\n".join(lines)
