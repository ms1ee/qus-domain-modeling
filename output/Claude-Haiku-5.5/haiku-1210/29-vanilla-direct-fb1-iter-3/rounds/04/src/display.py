"""Status text and ASCII map rendering."""

from typing import Iterable, List, Optional, Sequence

from grid import MAP_SIZE, Point, is_street
from order_model import Order
from rider import Rider
from system import SystemManager

CANVAS_UNIT = 50
LEGEND = "R=Rider  S=Restaurant  C=Customer  .=Empty  #=Street  *=Route"


class DisplayManager:
    """Produces text output for the command-line interface."""

    def __init__(self) -> None:
        """Create the display manager with the canvas size for the map."""
        self.size = MAP_SIZE // CANVAS_UNIT + 1

    # ------------------------------------------------------------- map
    def _to_canvas(self, point: Point) -> tuple:
        """Convert a map point to canvas ``(col, row)`` indices."""
        col = min(max(point[0], 0) // CANVAS_UNIT, self.size - 1)
        row = min(max(point[1], 0) // CANVAS_UNIT, self.size - 1)
        return col, row

    def _put(self, canvas: List[List[str]], point: Point, symbol: str) -> None:
        """Place ``symbol`` on the canvas at ``point``."""
        col, row = self._to_canvas(point)
        canvas[row][col] = symbol

    def _draw_segment(self, canvas: List[List[str]], start: Point, end: Point) -> None:
        """Draw a connected route segment with '*' characters."""
        col, row = self._to_canvas(start)
        end_col, end_row = self._to_canvas(end)
        while (col, row) != (end_col, end_row):
            if col != end_col:
                col += 1 if end_col > col else -1
            else:
                row += 1 if end_row > row else -1
            if canvas[row][col] in (".", "#"):
                canvas[row][col] = "*"

    def render_map(
        self,
        riders: Iterable[Rider],
        orders: Iterable[Order],
        route: Optional[Sequence[Point]] = None,
    ) -> str:
        """Render the 8x8 grid as an ASCII map.

        Streets are drawn on grid lines (multiples of 100), cell centres are
        '.', active restaurants 'S', customers 'C', riders 'R', and an optional
        route is drawn as connected '*' segments.

        Args:
            riders: Riders to plot.
            orders: Orders whose restaurant/customer points are plotted
                (completed orders are skipped).
            route: Optional list of route points, starting at a rider position.

        Returns:
            The multi-line map text.
        """
        n = self.size
        canvas = [["." for _ in range(n)] for _ in range(n)]
        for row in range(n):
            for col in range(n):
                if is_street(col * CANVAS_UNIT, row * CANVAS_UNIT):
                    canvas[row][col] = "#"
        if route:
            for prev, nxt in zip(route, route[1:]):
                self._draw_segment(canvas, prev, nxt)
        for order in orders:
            if order.status == "completed":
                continue
            self._put(canvas, order.res_pos, "S")
            self._put(canvas, order.cus_pos, "C")
        for rider in riders:
            self._put(canvas, rider.position, "R")
        lines = [" ".join(row) for row in canvas]
        return "\n".join(lines + [LEGEND])

    # ----------------------------------------------------------- text
    def format_status(self, manager: SystemManager) -> str:
        """Return the status snapshot of funds, riders and pending orders."""
        riders = manager.riders
        lines = [
            f"Time: {manager.current_time}",
            f"System funds: {manager.funds}",
            f"Riders: {len(riders)}",
            f"Pending orders: {len(manager.orders.pending_orders())}",
        ]
        for rider in riders:
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider {rider.rider_id}: pos=({rider.x}, {rider.y}) "
                f"state={rider.state_name} orders={len(rider.orders)} ids={order_ids}"
            )
        return "\n".join(lines)

    def format_orders(self, orders: Iterable[Order]) -> str:
        """Return a table of all orders with their details."""
        rows = list(orders)
        if not rows:
            return "No orders."
        lines = [
            "ID  Start  Restaurant  Customer    Rider  Status       Distance  Time  Efficiency"
        ]
        for o in rows:
            rider = o.rider_id if o.rider_id is not None else "-"
            distance = o.distance if o.distance is not None else "-"
            taken = o.time_taken if o.time_taken is not None else "-"
            eff = o.efficiency if o.efficiency is not None else "-"
            lines.append(
                f"{o.id:<3} {o.start_time:<6} {str(o.res_pos):<11} {str(o.cus_pos):<11} "
                f"{str(rider):<6} {o.status:<12} {str(distance):<9} {str(taken):<5} {eff}"
            )
        return "\n".join(lines)

    def format_rider_log(self, riders: Iterable[Rider]) -> str:
        """Return every recorded status change for all riders."""
        lines: List[str] = []
        for rider in riders:
            for entry in rider.log:
                order = entry["order_id"] if entry["order_id"] is not None else "-"
                lines.append(
                    f"t={entry['time']:<4} rider={entry['rider_id']:<3} "
                    f"event={entry['event']:<20} order={order:<4} "
                    f"pos=({entry['x']}, {entry['y']}) state={entry['state']}"
                )
        return "\n".join(lines) if lines else "No rider events recorded."

    def format_submit_result(self, result: dict, map_text: str) -> str:
        """Return a readable summary of a submitted order with its route map."""
        rider = result["rider_id"] if result["rider_id"] is not None else "none"
        lines = [
            f"Order {result['order_id']} created.",
            f"Restaurant grid point: {result['restaurant']}",
            f"Customer grid point:   {result['customer']}",
            f"New rider added: {'yes' if result['new_rider'] else 'no'}",
            f"Assigned rider: {rider}"
            + ("" if result["assigned"] else " (pending: no rider available)"),
        ]
        if result["assigned"]:
            lines.append(f"Speed: {result['speed']} units/tick")
            lines.append(f"Estimated time: {result['eta_ticks']} ticks")
        lines.append(map_text)
        return "\n".join(lines)
