"""Status displays, order/rider reports and the ASCII map."""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from rider import Rider

Point = Tuple[int, int]


class DisplayManager:
    """Render text reports and the ASCII map.

    The map is an 8x8 cell grid drawn on a 17x17 character canvas: each
    character represents 50 units, so street lines (multiples of 100) and
    cell centers are both visible.
    """

    CANVAS = 17
    UNIT = 50
    MAP_SIZE = 800

    def _cell(self, x: int, y: int) -> Tuple[int, int]:
        """Convert a map point to ``(row, col)`` on the canvas (north up)."""
        col = min(max(x // self.UNIT, 0), self.CANVAS - 1)
        row = min(max((self.MAP_SIZE - y) // self.UNIT, 0), self.CANVAS - 1)
        return row, col

    def render_map(self, riders: Optional[Iterable[Rider]] = None,
                   restaurant: Optional[Point] = None,
                   customer: Optional[Point] = None,
                   route: Optional[Sequence[Point]] = None) -> str:
        """Render the ASCII map.

        Symbols: ``R`` rider, ``S`` restaurant, ``C`` customer, ``#`` street,
        ``.`` empty, ``*`` route line segments.

        Returns:
            The map as a multi-line string.
        """
        n = self.CANVAS
        canvas = [["." for _ in range(n)] for _ in range(n)]
        for r in range(n):
            for c in range(n):
                if r % 2 == 0 or c % 2 == 0:
                    canvas[r][c] = "#"

        if route:
            points = list(route)
            if len(points) == 1:
                row, col = self._cell(*points[0])
                canvas[row][col] = "*"
            for (x0, y0), (x1, y1) in zip(points, points[1:]):
                steps = max(abs(x1 - x0), abs(y1 - y0))
                for k in range(steps + 1):
                    t = k / steps if steps else 0.0
                    x = int(round(x0 + (x1 - x0) * t))
                    y = int(round(y0 + (y1 - y0) * t))
                    row, col = self._cell(x, y)
                    canvas[row][col] = "*"

        if restaurant is not None:
            row, col = self._cell(*restaurant)
            canvas[row][col] = "S"
        if customer is not None:
            row, col = self._cell(*customer)
            canvas[row][col] = "C"
        for rider in riders or []:
            row, col = self._cell(rider.x, rider.y)
            canvas[row][col] = "R"

        lines = ["".join(row) for row in canvas]
        legend = ("Legend: R=rider S=restaurant C=customer "
                  "#=street .=empty *=route (top=y800, left=x0)")
        return "\n".join(lines) + "\n" + legend

    def format_status(self, snapshot: Dict[str, Any]) -> str:
        """Format a status snapshot from :meth:`SystemManager.status_snapshot`."""
        lines = [
            f"System funds : {snapshot['funds']}",
            f"Simulated tick: {snapshot['tick']}",
            f"Riders       : {snapshot['rider_count']}",
        ]
        for info in snapshot["riders"]:
            orders = ", ".join(str(o) for o in info["order_ids"]) or "none"
            lines.append(
                f"  Rider {info['rider_id']:>2} | pos=({info['x']},{info['y']}) "
                f"| status={info['state_name']} | orders={len(info['order_ids'])} "
                f"[{orders}]"
            )
        return "\n".join(lines)

    def format_orders(self, orders: Sequence[Any]) -> str:
        """Format a table of all orders."""
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Distance':>9} {'Time':>6} {'Rider':>6} {'Status':>12}")
        lines = [header, "-" * len(header)]
        for o in orders:
            rider = o.rider_id if o.rider_id is not None else "-"
            time_taken = o.time_taken if o.time_taken is not None else "-"
            start = o.start_tick if o.start_tick is not None else "-"
            lines.append(
                f"{o.id:>4} {str(start):>6} {str(o.res_pos):>12} {str(o.cus_pos):>12} "
                f"{o.distance:>9.2f} {str(time_taken):>6} {str(rider):>6} {o.status:>12}"
            )
        return "\n".join(lines)

    def format_rider_logs(self, riders: Sequence[Rider]) -> str:
        """Format every recorded status change for all riders."""
        if not riders:
            return "No riders recruited yet."
        names = {0: "idle", 1: "picking_up", 2: "delivering"}
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider {rider.rider_id}:")
            for entry in rider.log:
                order = entry["order_id"] if entry["order_id"] is not None else "-"
                lines.append(
                    f"  [tick {entry['tick']:>5}] {entry['event']:<22} "
                    f"order={order!s:<4} pos=({entry['x']},{entry['y']}) "
                    f"state={names.get(entry['state'], '?')}"
                )
        return "\n".join(lines)

    def format_map_report(self, riders: Sequence[Rider], orders: Sequence[Any]) -> str:
        """Format the map along with active order statuses."""
        parts = [self.render_map(riders=riders), ""]
        active = [o for o in orders if o.status != "completed"]
        if not active:
            parts.append("No active orders.")
        else:
            for o in active:
                parts.append(f"Order {o.id}: {o.status} (rider {o.rider_id})")
        return "\n".join(parts)

    def format_result(self, result: Dict[str, Any]) -> str:
        """Format the outcome of a ``start`` command, including the route map."""
        route = result["route"]
        rider_note = "yes" if result["new_rider"] else "no"
        lines = [
            f"Order {result['order_id']} completed.",
            f"Restaurant grid center : {result['restaurant']}",
            f"Customer grid center   : {result['customer']}",
            f"New rider added        : {rider_note}",
            f"Assigned rider         : {result['rider_id']}",
            f"Rider speed            : {result['speed']} units/tick",
            f"Time taken             : {result['time']} ticks",
            f"Distance               : {result['distance']}",
            "",
            self.render_map(restaurant=result["restaurant"],
                            customer=result["customer"], route=route),
        ]
        return "\n".join(lines)
