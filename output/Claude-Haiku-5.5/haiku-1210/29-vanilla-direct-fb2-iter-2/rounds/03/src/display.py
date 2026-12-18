"""Display helpers: status text, order and rider tables, and ASCII map."""

from __future__ import annotations

from typing import Iterable, List, Optional, Sequence, Tuple

from order_model import ORDER_COMPLETED
from path_planner import Point
from rider import STATE_NAMES

MAP_CELLS = 8
HALF_CELL = 50
CANVAS_SIZE = MAP_CELLS * 2 + 1  # 17 characters: streets on even indices


class DisplayManager:
    """Formats system state for the command line."""

    @staticmethod
    def _canvas_pos(x: int, y: int) -> Tuple[int, int]:
        """Map a unit coordinate to (column, row) on the ASCII canvas.

        One canvas character spans 50 units. Row 0 is the top of the map
        (y = 800), so the origin appears at the bottom-left.

        Args:
            x: X coordinate in units.
            y: Y coordinate in units.

        Returns:
            (column, row) indices.
        """
        col = min(max(int(x) // HALF_CELL, 0), CANVAS_SIZE - 1)
        y_index = min(max(int(y) // HALF_CELL, 0), CANVAS_SIZE - 1)
        return col, CANVAS_SIZE - 1 - y_index

    def render_status(self, funds: int, tick: int, riders: Sequence[object],
                      pending: int = 0) -> str:
        """Render the system status snapshot.

        Args:
            funds: Current system funds.
            tick: Current simulated time.
            riders: Rider objects.
            pending: Number of orders awaiting a rider.

        Returns:
            Multi-line status text.
        """
        lines = [
            f"System funds : {funds}",
            f"Simulated tick: {tick}",
            f"Pending orders: {pending}",
            f"Rider count  : {len(riders)}",
        ]
        for rider in riders:
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider {rider.rider_id:>3} | pos ({rider.x:>3},{rider.y:>3}) | "
                f"{STATE_NAMES.get(rider.state, 'Unknown'):<11} | "
                f"orders {len(order_ids)} {order_ids}"
            )
        if not riders:
            lines.append("  No riders on duty.")
        return "\n".join(lines)

    def render_orders(self, orders: Iterable[object]) -> str:
        """Render a table of all orders.

        Args:
            orders: Order objects.

        Returns:
            Multi-line table text.
        """
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>14} {'Customer':>14} "
                  f"{'Dist':>8} {'Time':>6} {'Rider':>6} {'Status':<12}")
        lines = [header, "-" * len(header)]
        for o in orders:
            time_text = str(o.time_taken) if o.time_taken is not None else "-"
            rider_text = str(o.rider_id) if o.rider_id is not None else "-"
            lines.append(
                f"{o.id:>4} {o.start_tick:>6} {str(o.res_pos):>14} {str(o.cus_pos):>14} "
                f"{o.distance:>8.2f} {time_text:>6} {rider_text:>6} {o.status:<12}"
            )
        if len(lines) == 2:
            lines.append("No orders yet.")
        return "\n".join(lines)

    def render_rider_history(self, riders: Iterable[object]) -> str:
        """Render every recorded rider event in chronological order.

        Args:
            riders: Rider objects with a ``log`` attribute.

        Returns:
            Multi-line event list.
        """
        entries = []
        for rider in riders:
            entries.extend(rider.log)
        entries.sort(key=lambda e: (e["tick"], e["rider_id"]))
        lines = []
        for e in entries:
            order_text = f"order {e['order_id']}" if e["order_id"] is not None else "-"
            lines.append(
                f"t={e['tick']:>4} | rider {e['rider_id']:>3} | {e['event']:<22} | "
                f"{order_text:<10} | pos ({e['x']},{e['y']}) | "
                f"{STATE_NAMES.get(e['state'], 'Unknown')}"
            )
        return "\n".join(lines) if lines else "No rider events recorded."

    def render_map(self, riders: Sequence[object], orders: Iterable[object] = (),
                   route: Optional[List[Point]] = None) -> str:
        """Render the 8x8 ASCII map.

        Symbols: '#' street, '.' empty cell center, 'S' restaurant, 'C'
        customer, 'R' rider, '*' planned route. Each canvas character is 50
        units, so grid-line points (multiples of 100) fall on street columns
        and rows, and cell centers fall on the '.' positions.

        Args:
            riders: Riders to mark on the map.
            orders: Orders whose restaurant and customer markers are shown
                (completed orders are skipped).
            route: Optional list of route points to draw.

        Returns:
            Multi-line map text including legend.
        """
        canvas = [
            ["#" if (c % 2 == 0 or r % 2 == 0) else "." for c in range(CANVAS_SIZE)]
            for r in range(CANVAS_SIZE)
        ]

        if route and len(route) >= 2:
            for (ax, ay), (bx, by) in zip(route, route[1:]):
                c1, r1 = self._canvas_pos(ax, ay)
                c2, r2 = self._canvas_pos(bx, by)
                steps = max(abs(c2 - c1), abs(r2 - r1))
                if steps == 0:
                    positions = [(c1, r1)]
                else:
                    positions = [
                        (round(c1 + (c2 - c1) * i / steps), round(r1 + (r2 - r1) * i / steps))
                        for i in range(steps + 1)
                    ]
                for c, r in positions:
                    if canvas[r][c] not in ("S", "C", "R"):
                        canvas[r][c] = "*"

        for order in orders:
            if order.status == ORDER_COMPLETED:
                continue
            c, r = self._canvas_pos(*order.res_pos)
            canvas[r][c] = "S"
            c, r = self._canvas_pos(*order.cus_pos)
            canvas[r][c] = "C"

        for rider in riders:
            c, r = self._canvas_pos(rider.x, rider.y)
            canvas[r][c] = "R"

        lines = [
            "Map (origin bottom-left; 1 char = 50 units; x and y in 0-800)",
            "Legend: # street  . cell center  S restaurant  C customer  R rider  * route",
        ]
        for r in range(CANVAS_SIZE):
            y_value = (CANVAS_SIZE - 1 - r) * HALF_CELL
            label = f"{y_value:>4}" if y_value % 100 == 0 else "    "
            lines.append(f"{label} " + " ".join(canvas[r]))
        lines.append("     " + "x: 0 .. 800 (column = 50 units)")
        return "\n".join(lines)

    def render_route_summary(self, route: List[Point], speed: int) -> str:
        """Describe a planned route.

        Args:
            route: Route points including the start.
            speed: Rider speed in units per tick.

        Returns:
            Summary line with distance and estimated ticks.
        """
        total = 0
        for (ax, ay), (bx, by) in zip(route, route[1:]):
            total += abs(bx - ax) + abs(by - ay)
        ticks = -(-total // speed) if speed > 0 else 0
        return f"Route distance: {total} units; estimated time: {ticks} ticks at speed {speed}"
