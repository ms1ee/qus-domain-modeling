"""Text rendering for the status panel, order table, rider log and ASCII map."""

from typing import Any, Iterable, List, Optional, Sequence, Tuple

from order_model import ORDER_COMPLETED

MAP_SIZE = 800
MAP_SCALE = 50  # each map character represents 50 units


class DisplayManager:
    """Formats simulator state for the command-line interface.

    The ASCII map uses a 17x17 character canvas (one character per 50 units)
    so that the 9x9 street intersections land on even positions. Symbols:
        '#' street, '.' empty block, 'R' rider, 'S' restaurant,
        'C' customer, '*' route trail.
    """

    CANVAS = MAP_SIZE // MAP_SCALE + 1

    def _cell(self, point: Tuple[int, int]) -> Tuple[int, int]:
        """Convert a map point to (row, column) canvas indices.

        Args:
            point: (x, y) coordinates in units.
        """
        x, y = point
        col = (int(x) + MAP_SCALE // 2) // MAP_SCALE
        row = (int(y) + MAP_SCALE // 2) // MAP_SCALE
        col = min(self.CANVAS - 1, max(0, col))
        row = min(self.CANVAS - 1, max(0, row))
        return row, col

    def render_map(
        self,
        riders: Optional[Iterable[Any]] = None,
        orders: Optional[Iterable[Any]] = None,
        trail: Optional[Sequence[Tuple[int, int]]] = None,
    ) -> str:
        """Render the ASCII map with riders, orders and an optional route.

        Args:
            riders: Riders to mark with 'R'.
            orders: Orders whose restaurant ('S') and customer ('C') should be
                shown. Completed orders are skipped.
            trail: Sequence of points drawn as a connected route with '*'.

        Returns:
            Multi-line string containing the map and legend.
        """
        n = self.CANVAS
        canvas = [
            [
                "#" if (c * MAP_SCALE) % 100 == 0 or (r * MAP_SCALE) % 100 == 0 else "."
                for c in range(n)
            ]
            for r in range(n)
        ]

        previous = None
        for point in trail or []:
            row, col = self._cell(point)
            canvas[row][col] = "*"
            if previous is not None:
                self._connect(canvas, previous, (row, col))
            previous = (row, col)

        for order in orders or []:
            if order.status == ORDER_COMPLETED:
                continue
            row, col = self._cell(order.res_pos)
            canvas[row][col] = "S"
            row, col = self._cell(order.cus_pos)
            canvas[row][col] = "C"

        for rider in riders or []:
            row, col = self._cell(rider.position)
            canvas[row][col] = "R"

        lines = ["     " + "".join(str((c * MAP_SCALE // 100) % 10) if c % 2 == 0 else " "
                                   for c in range(n))]
        for r in range(n):
            label = f"{r * MAP_SCALE:>4} "
            lines.append(label + "".join(canvas[r]))
        lines.append("Legend: R rider  S restaurant  C customer  # street  "
                     "* route  . empty   (x across, y down, 1 char = 50 units)")
        return "\n".join(lines)

    @staticmethod
    def _connect(canvas: List[List[str]], a: Tuple[int, int], b: Tuple[int, int]) -> None:
        """Draw a straight route segment between two canvas cells.

        Only empty or street cells are overwritten, so markers stay visible.

        Args:
            canvas: Mutable character grid.
            a: Start (row, col).
            b: End (row, col).
        """
        r1, c1 = a
        r2, c2 = b
        if r1 != r2 and c1 != c2:
            return
        if r1 == r2:
            step = 1 if c2 > c1 else -1
            for c in range(c1 + step, c2, step):
                if canvas[r1][c] in "#.":
                    canvas[r1][c] = "*"
        else:
            step = 1 if r2 > r1 else -1
            for r in range(r1 + step, r2, step):
                if canvas[r][c1] in "#.":
                    canvas[r][c1] = "*"

    @staticmethod
    def format_status(funds: int, riders: Sequence[Any]) -> str:
        """Format the system status snapshot.

        Args:
            funds: Current system funds.
            riders: All riders in the fleet.
        """
        lines = [f"System funds: {funds}", f"Riders: {len(riders)}"]
        if not riders:
            lines.append("  (no riders on duty)")
        for rider in riders:
            order_ids = [o.id for o in rider.orders]
            active_ids = [o.id for o in rider.active_orders]
            lines.append(
                f"  Rider {rider.rider_id}: position=({rider.x},{rider.y}) "
                f"status={rider.state_name} speed={rider.speed} "
                f"active_orders={len(active_ids)} {active_ids} "
                f"history={order_ids}"
            )
        return "\n".join(lines)

    @staticmethod
    def format_orders(orders: Sequence[Any]) -> str:
        """Format the order table.

        Args:
            orders: All orders created in this session.
        """
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Distance':>8} {'Taken':>6} {'Eff':>6} {'Rider':>6} {'Status':>10}"
        )
        lines = [header, "-" * len(header)]
        for o in orders:
            taken = o.time_taken if o.time_taken is not None else "-"
            eff = f"{o.efficiency:.2f}" if o.efficiency is not None else "-"
            rider = o.rider_id if o.rider_id is not None else "-"
            lines.append(
                f"{o.id:>4} {o.created_tick:>6} {str(o.res_pos):>12} {str(o.cus_pos):>12} "
                f"{o.distance:>8} {str(taken):>6} {eff:>6} {str(rider):>6} {o.status:>10}"
            )
        return "\n".join(lines)

    @staticmethod
    def format_rider_log(riders: Sequence[Any]) -> str:
        """Format every recorded status change of every rider.

        Args:
            riders: All riders in the fleet.
        """
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider {rider.rider_id}:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = f"order {entry['order_id']}" if entry["order_id"] is not None else "-"
                lines.append(
                    f"  t={entry['time']:>5}  {entry['event']:<22} {order:<10} "
                    f"at ({entry['x']},{entry['y']})"
                )
        return "\n".join(lines) if lines else "No riders yet."

    @staticmethod
    def format_order_summary(order: Any, rider: Any, speed: int, ticks: int) -> str:
        """Format the summary printed after a delivery finishes.

        Args:
            order: The completed (or unfinished) order.
            rider: The assigned rider.
            speed: Rider speed in units per tick.
            ticks: Number of simulated ticks spent.
        """
        status = "completed" if order.status == ORDER_COMPLETED else order.status
        taken = order.time_taken if order.time_taken is not None else "-"
        eff = f"{order.efficiency:.2f} units/tick" if order.efficiency is not None else "-"
        return "\n".join(
            [
                f"Order {order.id} status: {status}",
                f"  Rider: {rider.rider_id}  speed: {speed} units/tick",
                f"  Distance: {order.distance} units  Time taken: {taken} ticks "
                f"(simulated {ticks})",
                f"  Efficiency: {eff}",
            ]
        )
