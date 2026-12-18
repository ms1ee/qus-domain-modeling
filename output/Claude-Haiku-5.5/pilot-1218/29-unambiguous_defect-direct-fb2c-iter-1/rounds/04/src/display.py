"""Text rendering: ASCII street map, status, order table and rider logs."""

from typing import Any, Dict, List, Optional, Sequence, Tuple

from config import COORD_STEP, GRID_CELLS, MAP_SIZE
from order_model import STATUS_COMPLETED, Order
from rider import STATE_NAMES, Rider

Point = Tuple[int, int]


class DisplayManager:
    """Builds the textual output shown by the command-line interface.

    Map symbols:
        '+' intersection, '-' horizontal street, '|' vertical street,
        ' ' city block, '.' not used, 'R' restaurant, 'C' customer,
        '*' route, digit = rider id modulo 10.
    """

    EMPTY = " "
    INTERSECTION = "+"
    HORIZONTAL = "-"
    VERTICAL = "|"
    ROUTE = "*"
    RESTAURANT = "R"
    CUSTOMER = "C"

    def __init__(self) -> None:
        self.size = 2 * GRID_CELLS + 1  # 17 characters per side

    @staticmethod
    def _to_canvas(point: Point) -> Tuple[int, int]:
        """Convert map coordinates to (row, col) on the character canvas.

        Args:
            point: Map point (x, y) with y increasing upwards.

        Returns:
            Tuple (row, col) with the canvas origin at the top-left.
        """
        x, y = point
        col = round(2 * x / COORD_STEP)
        row = round(2 * (MAP_SIZE - y) / COORD_STEP)
        return row, col

    def render_map(self, riders: Optional[Sequence[Rider]] = None,
                   route: Optional[Sequence[Point]] = None,
                   orders: Optional[Sequence[Order]] = None) -> str:
        """Render the 8x8 street map.

        Args:
            riders: Riders to mark on the map.
            route: Ordered route points to draw as a connected line graph.
            orders: Orders whose restaurants and customers should be marked
                (completed orders are skipped).

        Returns:
            Multi-line string containing the map, axes and legend.
        """
        n = self.size
        canvas = [[self.EMPTY] * n for _ in range(n)]
        for row in range(n):
            for col in range(n):
                on_h_line = row % 2 == 0
                on_v_line = col % 2 == 0
                if on_h_line and on_v_line:
                    canvas[row][col] = self.INTERSECTION
                elif on_h_line:
                    canvas[row][col] = self.HORIZONTAL
                elif on_v_line:
                    canvas[row][col] = self.VERTICAL

        if route:
            for a, b in zip(route, route[1:]):
                r1, c1 = self._to_canvas(a)
                r2, c2 = self._to_canvas(b)
                for r in range(min(r1, r2), max(r1, r2) + 1):
                    for c in range(min(c1, c2), max(c1, c2) + 1):
                        canvas[r][c] = self.ROUTE

        for order in orders or []:
            if order.status == STATUS_COMPLETED:
                continue
            r, c = self._to_canvas(order.res_pos)
            canvas[r][c] = self.RESTAURANT
            r, c = self._to_canvas(order.cus_pos)
            canvas[r][c] = self.CUSTOMER

        for rider in riders or []:
            r, c = self._to_canvas(rider.position)
            canvas[r][c] = str(rider.rider_id % 10)

        lines = []
        for row in range(n):
            label = f"{MAP_SIZE - row * 50:>4} " if row % 2 == 0 else " " * 5
            lines.append(label + "".join(canvas[row]))
        axis = " " * 5 + "".join(str(c // 2) if c % 2 == 0 else " " for c in range(n))
        lines.append(axis)
        lines.append("Axes: y (units) on left, x grid index (x/100) on bottom.")
        lines.append("Legend: + intersection  - | street  R restaurant  C customer  "
                     "* route  digit rider id")
        return "\n".join(lines)

    def render_status(self, funds: int, riders: Sequence[Rider]) -> str:
        """Render the system snapshot.

        Args:
            funds: Current system funds.
            riders: All riders.

        Returns:
            Multi-line status text.
        """
        lines = [f"System funds: {funds}", f"Riders: {len(riders)}"]
        if not riders:
            lines.append("  (no riders recruited yet)")
        for rider in riders:
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id}: position=({rider.x}, {rider.y}) "
                f"state={rider.state_name} speed={rider.speed} "
                f"orders={len(rider.orders)} {order_ids}")
        return "\n".join(lines)

    def render_orders(self, orders: Sequence[Order]) -> str:
        """Render the order table.

        Args:
            orders: Orders to show.

        Returns:
            Multi-line table text.
        """
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Status':<12} {'Start':>6} {'Restaurant':<12} "
                  f"{'Customer':<12} {'Dist':>6} {'Time':>6} {'Rider':>6}")
        lines = [header, "-" * len(header)]
        for o in orders:
            duration = "-" if o.duration is None else str(o.duration)
            rider = "-" if o.rider_id is None else str(o.rider_id)
            lines.append(
                f"{o.id:>4} {o.status:<12} {o.start_tick:>6} "
                f"{str(o.res_pos):<12} {str(o.cus_pos):<12} "
                f"{o.distance:>6} {duration:>6} {rider:>6}")
        return "\n".join(lines)

    def render_rider_logs(self, riders: Sequence[Rider]) -> str:
        """Render every status-change record of every rider.

        Args:
            riders: Riders whose logs to show.

        Returns:
            Multi-line text, grouped by rider.
        """
        if not riders:
            return "No riders recruited yet."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            for entry in rider.log:
                state = STATE_NAMES.get(entry["state"], "unknown")
                order = "-" if entry["order_id"] is None else str(entry["order_id"])
                lines.append(
                    f"  tick={entry['tick']:<5} event={entry['event']:<22} "
                    f"order={order:<5} pos=({entry['x']}, {entry['y']}) "
                    f"state={state}")
        return "\n".join(lines)

    def render_assignment(self, order: Order, rider: Rider, eta: int,
                          new_rider: bool) -> str:
        """Render the result summary of the ``start`` command.

        Args:
            order: The newly created order.
            rider: The assigned rider.
            eta: Estimated ticks until delivery.
            new_rider: Whether a rider was recruited for this order.

        Returns:
            Multi-line summary text.
        """
        rx, ry = order.res_pos
        cx, cy = order.cus_pos
        return "\n".join([
            f"Order #{order.id} created.",
            f"  Restaurant grid point: ({rx // COORD_STEP}, {ry // COORD_STEP}) "
            f"at coordinates ({rx}, {ry})",
            f"  Customer grid point:   ({cx // COORD_STEP}, {cy // COORD_STEP}) "
            f"at coordinates ({cx}, {cy})",
            f"  New rider added: {'yes' if new_rider else 'no'}",
            f"  Assigned rider: #{rider.rider_id} (speed {rider.speed} units/tick, "
            f"state {rider.state_name})",
            f"  Route distance: {order.distance} units, estimated time: {eta} ticks",
        ])
