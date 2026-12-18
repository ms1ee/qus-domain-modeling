"""Status display and ASCII map visualisation.

The map is drawn on a 17x17 character canvas that samples the 800x800 plane
every 50 units. Even-even positions are street intersections, mixed parity
positions are street segments and odd-odd positions are grid blocks where
restaurants (R), customers (C), riders (digit = id mod 10) and route points
(*) are drawn.
"""

from typing import Any, List, Optional, Sequence, Tuple

import globalvar
from order_model import STATUS_COMPLETED
from rider import STATE_NAMES

Point = Tuple[int, int]

STEP = 50
CANVAS_SIZE = globalvar.MAP_SIZE // STEP + 1


class DisplayManager:
    """Renders the system status, order table and ASCII map."""

    def render_map(self, riders: Optional[Sequence[Any]] = None,
                   orders: Optional[Sequence[Any]] = None,
                   route: Optional[Sequence[Point]] = None) -> str:
        """Render the ASCII map with riders, orders and an optional route.

        Args:
            riders: Riders to draw; defaults to all riders.
            orders: Orders whose restaurants and customers are drawn;
                defaults to all incomplete orders.
            route: Optional list of route points drawn with '*'.

        Returns:
            A multi-line string containing the map and a legend.
        """
        if riders is None:
            riders = globalvar.get_value("riders") or []
        if orders is None:
            orders = [o for o in (globalvar.get_value("orders") or [])
                      if o.status != STATUS_COMPLETED]
        canvas = self._base_canvas()
        for order in orders:
            self._put(canvas, order.res_pos, "R")
            self._put(canvas, order.cus_pos, "C")
        for point in route or []:
            self._put(canvas, point, "*")
        for rider in riders:
            self._put(canvas, rider.position, str(rider.rider_id % 10))
        lines = ["Map (x: 0-800 left to right, y: 0-800 top to bottom)"]
        for iy, row in enumerate(canvas):
            lines.append(f"{iy * STEP:>4} " + " ".join(row))
        lines.append("     x=0 ... 800 (every 50 units shown)")
        lines.append("Legend: + intersection  - / | street  R restaurant  "
                     "C customer  0-9 rider (id mod 10)  * route")
        return "\n".join(lines)

    @staticmethod
    def _base_canvas() -> List[List[str]]:
        """Build the empty street canvas.

        Returns:
            A 2D list of characters with streets drawn.
        """
        canvas = []
        for iy in range(CANVAS_SIZE):
            row = []
            for ix in range(CANVAS_SIZE):
                if ix % 2 == 0 and iy % 2 == 0:
                    row.append("+")
                elif iy % 2 == 0:
                    row.append("-")
                elif ix % 2 == 0:
                    row.append("|")
                else:
                    row.append(" ")
            canvas.append(row)
        return canvas

    @staticmethod
    def _put(canvas: List[List[str]], point: Sequence[int], symbol: str) -> None:
        """Draw a symbol at the canvas cell nearest to a map point.

        Args:
            canvas: The character canvas to modify.
            point: Map coordinate (x, y).
            symbol: Single character to draw.
        """
        x, y = int(point[0]), int(point[1])
        ix = min(max((x + STEP // 2) // STEP, 0), CANVAS_SIZE - 1)
        iy = min(max((y + STEP // 2) // STEP, 0), CANVAS_SIZE - 1)
        canvas[iy][ix] = symbol

    @staticmethod
    def format_rider(rider: Any) -> str:
        """Return a one-line description of a rider.

        Args:
            rider: The Rider to describe.

        Returns:
            A formatted status line.
        """
        return (f"Rider #{rider.rider_id:<3} at ({rider.x:>3}, {rider.y:>3}) | "
                f"speed {rider.speed:>3} | {STATE_NAMES[rider.state]:<11} | "
                f"assigned orders: {len(rider.orders)}")

    def render_status(self) -> str:
        """Render the system snapshot: funds, tick, riders and their orders.

        Returns:
            A multi-line status report.
        """
        riders = globalvar.get_value("riders") or []
        lines = [
            "=== System Status ===",
            f"Simulation tick : {globalvar.current_tick()}",
            f"System funds    : {globalvar.get_value('funds', 0)}",
            f"Rider count     : {len(riders)}",
        ]
        for rider in riders:
            lines.append(self.format_rider(rider))
            if not rider.orders:
                lines.append("      orders: none")
            for order in rider.orders:
                lines.append(
                    f"      - Order #{order.id}: {order.status}  "
                    f"restaurant {order.res_pos} -> customer {order.cus_pos}")
        return "\n".join(lines)

    def render_orders(self, orders: Sequence[Any]) -> str:
        """Render a table of order details.

        Args:
            orders: Orders to display.

        Returns:
            A formatted table string.
        """
        if not orders:
            return "No orders yet."
        headers = ["ID", "Start", "Restaurant", "Customer", "Status",
                   "Rider", "Distance", "Time", "Efficiency"]
        rows = []
        for o in orders:
            ticks = o.ticks_taken()
            completed = o.status == STATUS_COMPLETED
            rows.append([
                str(o.id),
                str(o.start_time),
                str(o.res_pos),
                str(o.cus_pos),
                o.status,
                "-" if o.rider_id is None else f"#{o.rider_id}",
                str(o.distance),
                "-" if ticks is None else str(ticks),
                f"{o.efficiency():.1f}" if completed else "-",
            ])
        return self._format_table(headers, rows)

    @staticmethod
    def _format_table(headers: List[str], rows: List[List[str]]) -> str:
        """Format headers and rows as a left-aligned text table.

        Args:
            headers: Column titles.
            rows: Table rows of strings.

        Returns:
            The formatted table.
        """
        widths = [len(h) for h in headers]
        for row in rows:
            for i, cell in enumerate(row):
                widths[i] = max(widths[i], len(cell))
        fmt = "  ".join(f"{{:<{w}}}" for w in widths)
        lines = [fmt.format(*headers), "  ".join("-" * w for w in widths)]
        lines.extend(fmt.format(*row) for row in rows)
        return "\n".join(lines)

    def render_rider_logs(self, riders: Sequence[Any]) -> str:
        """Render every recorded status change for the given riders.

        Args:
            riders: Riders whose logs are shown.

        Returns:
            A multi-line log report.
        """
        if not riders:
            return "No riders yet."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} ({len(rider.log)} records)")
            if not rider.log:
                lines.append("  no records")
            for entry in rider.log:
                order = entry.get("order_id")
                lines.append(
                    f"  t={entry['tick']:>4}  {entry['event']:<22} "
                    f"order={'-' if order is None else order:<4} "
                    f"pos=({entry['x']},{entry['y']})  "
                    f"state={STATE_NAMES.get(entry['state'], '?')}")
        return "\n".join(lines)
