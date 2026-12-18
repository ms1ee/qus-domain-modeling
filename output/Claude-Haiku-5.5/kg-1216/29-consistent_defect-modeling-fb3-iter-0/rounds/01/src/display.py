"""Status displays and the ASCII map renderer."""

from typing import List, Optional, Sequence, Tuple

from order_model import STATUS_COMPLETED
from rider import STATE_NAMES
from system import SystemManager

Point = Tuple[int, int]

CANVAS_CELLS = 8
CANVAS_SIZE = CANVAS_CELLS * 2 + 1  # 17 characters: intersections at even indices
CANVAS_STEP = 50

SYMBOL_RIDER = "R"
SYMBOL_RESTAURANT = "S"
SYMBOL_CUSTOMER = "C"
SYMBOL_EMPTY = "."
SYMBOL_STREET = "#"
SYMBOL_ROUTE = "*"


class DisplayManager:
    """Renders system status, order tables, rider history and the map."""

    def __init__(self, system: SystemManager) -> None:
        """Bind the display to a system manager.

        Args:
            system: Manager providing riders, orders and funds.
        """
        self.system = system

    # ------------------------------------------------------------------
    # Map
    # ------------------------------------------------------------------
    @staticmethod
    def _index(value: int) -> int:
        """Map a world coordinate to a canvas index."""
        return max(0, min(CANVAS_SIZE - 1, int(value) // CANVAS_STEP))

    def _put(self, canvas: List[List[str]], point: Point, symbol: str) -> None:
        """Place ``symbol`` on the canvas at the cell for ``point``."""
        col = self._index(point[0])
        row = self._index(point[1])
        canvas[row][col] = symbol

    def _draw_route(self, canvas: List[List[str]], points: Sequence[Point]) -> None:
        """Draw connected right-angle route segments as ``*`` characters."""
        for a, b in zip(points, points[1:]):
            if a[1] == b[1]:
                row = self._index(a[1])
                lo, hi = sorted((self._index(a[0]), self._index(b[0])))
                for col in range(lo, hi + 1):
                    if canvas[row][col] in (SYMBOL_STREET, SYMBOL_EMPTY):
                        canvas[row][col] = SYMBOL_ROUTE
            elif a[0] == b[0]:
                col = self._index(a[0])
                lo, hi = sorted((self._index(a[1]), self._index(b[1])))
                for row in range(lo, hi + 1):
                    if canvas[row][col] in (SYMBOL_STREET, SYMBOL_EMPTY):
                        canvas[row][col] = SYMBOL_ROUTE

    def render_map(self, route_points: Optional[Sequence[Point]] = None) -> str:
        """Render the ASCII map with riders, active orders and an optional route.

        Symbols: ``R`` rider, ``S`` restaurant, ``C`` customer, ``.`` empty
        cell interior, ``#`` street, ``*`` planned route.

        Args:
            route_points: Optional list of route corner points to draw.

        Returns:
            Multi-line string containing the map and legend.
        """
        size = CANVAS_SIZE
        canvas = [
            [
                SYMBOL_STREET if (r % 2 == 0 or c % 2 == 0) else SYMBOL_EMPTY
                for c in range(size)
            ]
            for r in range(size)
        ]
        if route_points:
            self._draw_route(canvas, route_points)
        for order in self.system.orders.all_orders:
            if order.status == STATUS_COMPLETED:
                continue
            self._put(canvas, order.res_pos, SYMBOL_RESTAURANT)
            self._put(canvas, order.cus_pos, SYMBOL_CUSTOMER)
        for rider in self.system.riders:
            self._put(canvas, rider.position, SYMBOL_RIDER)

        lines = ["     " + "".join(str(i % 10) for i in range(size))]
        for r, row in enumerate(canvas):
            label = f"{r * CANVAS_STEP:>4} " if r % 2 == 0 else "     "
            lines.append(label + "".join(row))
        lines.append("")
        lines.append(
            "Legend: R=rider S=restaurant C=customer .=empty #=street *=route"
        )
        lines.append("Intersections are every 100 units; each character step is 50 units.")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Text reports
    # ------------------------------------------------------------------
    def render_status(self) -> str:
        """Return funds, rider count and per-rider details."""
        riders = self.system.riders
        lines = [
            f"System funds: {self.system.funds}",
            f"Tick: {self.system.current_tick}",
            f"Riders: {len(riders)}",
        ]
        for rider in riders:
            active = rider.active_orders()
            order_ids = ", ".join(str(o.id) for o in active) or "none"
            lines.append(
                f"  Rider #{rider.rider_id}: location=({rider.x}, {rider.y}) "
                f"status={STATE_NAMES.get(rider.state, 'unknown')} "
                f"active orders={len(active)} [{order_ids}] "
                f"total assigned={len(rider.orders)}"
            )
        return "\n".join(lines)

    def render_orders(self) -> str:
        """Return a table of every order with timing and assignment details."""
        orders = self.system.orders.all_orders
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Dist':>6} {'Taken':>6} {'Eff':>6} {'Rider':>6} {'Status':>10}"
        )
        lines = [header, "-" * len(header)]
        for order in orders:
            rest = f"({order.res_pos[0]},{order.res_pos[1]})"
            cust = f"({order.cus_pos[0]},{order.cus_pos[1]})"
            start = "-" if order.start_time is None else str(order.start_time)
            taken = "-" if order.time_taken is None else str(order.time_taken)
            eff = "-" if order.efficiency is None else f"{order.efficiency:.2f}"
            rider = "-" if order.rider_id is None else f"#{order.rider_id}"
            lines.append(
                f"{order.id:>4} {start:>6} {rest:>12} {cust:>12} "
                f"{order.distance:>6} {taken:>6} {eff:>6} {rider:>6} {order.status:>10}"
            )
        return "\n".join(lines)

    def render_rider_history(self) -> str:
        """Return every recorded status change for all riders."""
        riders = self.system.riders
        if not riders:
            return "No riders yet."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            if not rider.log:
                lines.append("  (no records)")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"  tick={entry['tick']:>4} event={entry['event']:<20} "
                    f"order={order:>5} at=({entry['x']},{entry['y']}) "
                    f"state={STATE_NAMES.get(entry['state'], 'unknown')}"
                )
        return "\n".join(lines)
