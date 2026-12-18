"""Status display and ASCII map rendering."""

from typing import Iterable, List, Optional, Sequence, Tuple

from rider import STATE_NAMES, Rider

Point = Tuple[int, int]

MAP_STEP = 50
MAP_CELLS = 17  # 0..800 in steps of 50 gives 17 character positions per axis


class DisplayManager:
    """Formats status text, order lists, rider logs and the ASCII map."""

    def format_rider_line(self, rider: Rider) -> str:
        """Return a one-line summary for a rider."""
        return (
            f"Rider #{rider.rider_id:<3} pos=({rider.x},{rider.y})  "
            f"state={STATE_NAMES.get(rider.state, 'unknown'):<10} "
            f"active orders={len(rider.active_orders())}  "
            f"total orders={len(rider.orders)}"
        )

    def format_status(self, funds: int, riders: Sequence[Rider]) -> str:
        """Return the system snapshot shown by the ``status`` command."""
        lines = [f"System funds: {funds}", f"Riders: {len(riders)}"]
        if not riders:
            lines.append("  (no riders recruited yet)")
        for rider in riders:
            lines.append("  " + self.format_rider_line(rider))
            for order in rider.active_orders():
                lines.append(
                    f"      order #{order.id}: {order.status}, "
                    f"restaurant {order.res_pos} -> customer {order.cus_pos}"
                )
        return "\n".join(lines)

    def format_orders(self, orders: Sequence) -> str:
        """Return a table-like listing of all orders."""
        if not orders:
            return "No orders yet."
        lines = []
        for order in orders:
            taken = order.time_taken if order.time_taken is not None else "-"
            rider = f"#{order.rider_id}" if order.rider_id is not None else "unassigned"
            lines.append(
                f"Order #{order.id} | start tick {order.start_time} | "
                f"restaurant {order.res_pos} | customer {order.cus_pos} | "
                f"distance {order.distance} | time taken {taken} | "
                f"rider {rider} | status {order.status}"
            )
        return "\n".join(lines)

    def format_rider_log(self, riders: Sequence[Rider]) -> str:
        """Return every recorded status change for all riders."""
        entries = []
        for rider in riders:
            for entry in rider.log:
                oid = entry["order_id"] if entry["order_id"] is not None else "-"
                entries.append(
                    (
                        entry["time"],
                        rider.rider_id,
                        f"[tick {entry['time']:>4}] Rider #{rider.rider_id:<3} "
                        f"{entry['event']:<22} order={oid:<4} "
                        f"pos=({entry['x']},{entry['y']}) "
                        f"state={STATE_NAMES.get(entry['state'], 'unknown')}",
                    )
                )
        if not entries:
            return "No rider events recorded."
        entries.sort(key=lambda item: (item[0], item[1]))
        return "\n".join(text for _, _, text in entries)

    @staticmethod
    def _to_cell(point: Point) -> Tuple[int, int]:
        """Convert map coordinates to ``(column, row)`` character indices."""
        col = min(MAP_CELLS - 1, max(0, int(round(point[0] / MAP_STEP))))
        row = min(MAP_CELLS - 1, max(0, int(round(point[1] / MAP_STEP))))
        return col, row

    def _cells_on_segment(self, start: Point, end: Point) -> List[Tuple[int, int]]:
        """Return the character cells covered by an axis-aligned segment."""
        ca = self._to_cell(start)
        cb = self._to_cell(end)
        if ca[0] == cb[0]:
            step = 1 if cb[1] >= ca[1] else -1
            return [(ca[0], r) for r in range(ca[1], cb[1] + step, step)]
        if ca[1] == cb[1]:
            step = 1 if cb[0] >= ca[0] else -1
            return [(c, ca[1]) for c in range(ca[0], cb[0] + step, step)]
        return [ca, cb]

    def render_map(
        self,
        riders: Sequence[Rider],
        orders: Sequence,
        route: Optional[Iterable[Point]] = None,
    ) -> str:
        """Render the ASCII map.

        Symbols: ``R`` rider, ``S`` restaurant, ``C`` customer, ``#`` street,
        ``.`` empty space, ``*`` planned route line.

        Args:
            riders: Riders to mark.
            orders: Active orders whose restaurant/customer points are marked.
            route: Optional route waypoints drawn as connected segments.

        Returns:
            Multi-line string containing the map and a legend.
        """
        grid = [["." for _ in range(MAP_CELLS)] for _ in range(MAP_CELLS)]
        for row in range(MAP_CELLS):
            for col in range(MAP_CELLS):
                x, y = col * MAP_STEP, row * MAP_STEP
                if x % 100 == 0 or y % 100 == 0:
                    grid[row][col] = "#"

        if route:
            points = list(route)
            for start, end in zip(points, points[1:]):
                for col, row in self._cells_on_segment(start, end):
                    grid[row][col] = "*"

        for order in orders:
            col, row = self._to_cell(order.res_pos)
            grid[row][col] = "S"
            col, row = self._to_cell(order.cus_pos)
            grid[row][col] = "C"

        for rider in riders:
            col, row = self._to_cell(rider.position)
            grid[row][col] = "R"

        lines = []
        for row in range(MAP_CELLS):
            y = row * MAP_STEP
            label = f"{y:>4} " if y % 100 == 0 else "     "
            lines.append(label + "".join(grid[row]))
        lines.append("")
        lines.append(
            "Legend: R=rider S=restaurant C=customer #=street .=empty *=route "
            "(1 char = 50 units)"
        )
        return "\n".join(lines)
