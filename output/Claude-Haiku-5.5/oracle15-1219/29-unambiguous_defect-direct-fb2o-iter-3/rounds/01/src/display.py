"""Status displays and ASCII map visualisation."""

from __future__ import annotations

import math
from typing import Any, Iterable, List, Optional, Sequence, Tuple

from config import CELL_SIZE, MAP_SIZE, RENDER_STEP
from order_model import Order
from rider import IDLE, STATE_NAMES, Rider

Point = Tuple[int, int]

_RIDER_SYMBOLS = "123456789abcdefghijklmnopqrstuvwxyz"
_LEGEND = (
    "Legend: + intersection  - / | street  R restaurant  C customer  "
    "* route  1-9,a-z rider"
)


class DisplayManager:
    """Builds text output for status, order, rider and map views."""

    def __init__(self) -> None:
        """Prepare the ASCII canvas dimensions (50 units per character)."""
        self.cells = MAP_SIZE // RENDER_STEP + 1  # 17 characters per side

    # ------------------------------------------------------------------ #
    # Map
    # ------------------------------------------------------------------ #
    @staticmethod
    def rider_symbol(rider_id: int) -> str:
        """Return the single-character map symbol for a rider."""
        return _RIDER_SYMBOLS[(rider_id - 1) % len(_RIDER_SYMBOLS)]

    def _cell(self, x: int, y: int) -> Tuple[int, int]:
        """Convert map units to (row, col) canvas indices; y grows upward."""
        col = int(round(x / RENDER_STEP))
        row = int(round((MAP_SIZE - y) / RENDER_STEP))
        col = max(0, min(self.cells - 1, col))
        row = max(0, min(self.cells - 1, row))
        return row, col

    def _blank_canvas(self) -> List[List[str]]:
        """Build the empty street canvas."""
        canvas: List[List[str]] = []
        for row in range(self.cells):
            line: List[str] = []
            for col in range(self.cells):
                if col % 2 == 0 and row % 2 == 0:
                    line.append("+")
                elif col % 2 == 0:
                    line.append("|")
                elif row % 2 == 0:
                    line.append("-")
                else:
                    line.append(" ")
            canvas.append(line)
        return canvas

    def render_map(
        self,
        riders: Iterable[Rider] = (),
        orders: Iterable[Order] = (),
        route: Optional[Sequence[Point]] = None,
    ) -> str:
        """Render the 8x8 grid map with riders, orders and an optional route.

        Args:
            riders: Riders to draw.
            orders: Orders whose restaurant and customer points are drawn
                (completed orders are omitted).
            route: Optional list of points drawn as a connected '*' line.

        Returns:
            Multi-line string with the map, axis labels and legend.
        """
        canvas = self._blank_canvas()

        if route:
            for x, y in route:
                row, col = self._cell(x, y)
                canvas[row][col] = "*"

        for order in orders:
            if order.status == Order.COMPLETED:
                continue
            row, col = self._cell(*order.res_pos)
            canvas[row][col] = "R"
            row, col = self._cell(*order.cus_pos)
            canvas[row][col] = "C"

        for rider in riders:
            row, col = self._cell(rider.x, rider.y)
            canvas[row][col] = self.rider_symbol(rider.rider_id)

        lines = ["     " + "".join(str(col // 2) if col % 2 == 0 else " "
                                   for col in range(self.cells))
                 + "   (x / 100)"]
        for row in range(self.cells):
            label = str(MAP_SIZE - row * RENDER_STEP).rjust(4) if row % 2 == 0 else "    "
            lines.append(f"{label} " + "".join(canvas[row]))
        lines.append("(y in units, top = 800)")
        lines.append(_LEGEND)
        return "\n".join(lines)

    # ------------------------------------------------------------------ #
    # Text views
    # ------------------------------------------------------------------ #
    def render_status(self, system: Any) -> str:
        """Render the system snapshot: funds, tick and every rider.

        Args:
            system: A SystemManager instance.

        Returns:
            Multi-line status text.
        """
        riders = system.riders
        lines = [
            f"Tick: {system.tick_count}",
            f"System funds: {system.funds}",
            f"Riders: {len(riders)}",
        ]
        if not riders:
            lines.append("  (no riders recruited yet)")
        for rider in riders:
            order_ids = ", ".join(str(o.id) for o in rider.orders) or "-"
            lines.append(
                f"  Rider {rider.rider_id:>2} | pos ({rider.x},{rider.y}) | "
                f"{STATE_NAMES[rider.state]:<10} | speed {rider.speed} | "
                f"orders: {len(rider.orders)} [{order_ids}]"
            )
        return "\n".join(lines)

    def render_orders(self, orders: Iterable[Order]) -> str:
        """Render a table of all orders.

        Args:
            orders: Orders to list.

        Returns:
            Formatted table text.
        """
        orders = list(orders)
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Dist':>5} {'Taken':>6} {'Eff':>6} {'Rider':>6} {'Status':<12}"
        )
        if not orders:
            return "No orders yet."
        lines = [header, "-" * len(header)]
        for order in orders:
            taken = "-" if order.duration is None else str(order.duration)
            eff = "-" if order.efficiency is None else f"{order.efficiency:.2f}"
            rider = "-" if order.rider_id is None else str(order.rider_id)
            lines.append(
                f"{order.id:>4} {order.created_at:>6} "
                f"{str(order.res_pos):>12} {str(order.cus_pos):>12} "
                f"{order.distance:>5} {taken:>6} {eff:>6} {rider:>6} {order.status:<12}"
            )
        return "\n".join(lines)

    def render_rider_logs(self, riders: Iterable[Rider]) -> str:
        """Render every recorded status change for all riders.

        Args:
            riders: Riders whose logs should be shown.

        Returns:
            Multi-line log text.
        """
        blocks: List[str] = []
        for rider in riders:
            blocks.append(f"Rider {rider.rider_id} (speed {rider.speed}, "
                          f"distance {rider.total_distance}):")
            if not rider.log:
                blocks.append("  (no events)")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                blocks.append(
                    f"  t={entry['time']:<5} {entry['event']:<20} order {order:<6} "
                    f"pos ({entry['x']},{entry['y']}) state {entry['state']}"
                )
        return "\n".join(blocks) if blocks else "No riders yet."

    def render_dispatch_summary(
        self,
        order: Order,
        rider: Rider,
        new_rider: Optional[Rider],
        route: Sequence[Point],
        eta: int,
    ) -> str:
        """Render the result of a successful ``start`` command.

        Args:
            order: The newly dispatched order.
            rider: The rider the order was assigned to.
            new_rider: The rider recruited for this order, if any.
            route: Planned route points through the rider's orders.
            eta: Estimated number of ticks to finish the route.

        Returns:
            Multi-line summary text.
        """
        recruited = f"yes - Rider {new_rider.rider_id}" if new_rider else "no"
        return "\n".join(
            [
                f"Order #{order.id} accepted.",
                f"  Restaurant grid point : {order.res_pos}",
                f"  Customer grid point   : {order.cus_pos}",
                f"  New rider recruited   : {recruited}",
                f"  Assigned rider        : Rider {rider.rider_id} "
                f"(speed {rider.speed} units/tick, {STATE_NAMES[rider.state]})",
                f"  Rider queue length    : {len(rider.orders)} order(s)",
                f"  Route length          : {len(route)} units",
                f"  Estimated time        : {eta} tick(s)",
            ]
        )

    @staticmethod
    def estimate_ticks(distance: int, speed: int) -> int:
        """Return ticks needed to travel ``distance`` units at ``speed``."""
        if speed <= 0:
            return 0
        return int(math.ceil(distance / speed))

    @staticmethod
    def help_text() -> str:
        """Return the command reference shown by the ``help`` command."""
        return "\n".join(
            [
                "Commands:",
                "  start [rx ry cx cy]  Create an order (restaurant then customer, 0-800)",
                "  status  (st)         Show funds, tick and every rider",
                "  orders  (o)          Show all orders with time, distance and rider",
                "  riders  (r)          Show every recorded rider status change",
                "  map     (m)          Show the ASCII map",
                "  tick [n]  (t)        Advance the simulation by n ticks (default 1)",
                "  history (hist)       Show command history",
                "  save [path]          Save state to JSON (default data/state.json)",
                "  help    (h)          Show this help",
                "  quit / exit (q)      Exit the program",
                "Shortcuts: !! repeats the last command, !n repeats history item n.",
            ]
        )

    @staticmethod
    def cell_size() -> int:
        """Return the grid cell size in map units."""
        return CELL_SIZE
