"""Status displays and ASCII map rendering.

Map symbols: 'R' rider, 'S' restaurant, 'C' customer, '.' empty cell,
'#' street, '*' planned route.
"""

from typing import List, Optional, Sequence, Tuple

import config
from rider import STATE_NAMES

Point = Tuple[int, int]


class DisplayManager:
    """Formats system state and renders the 8x8 cell map."""

    SYMBOLS = {
        "rider": "R",
        "restaurant": "S",
        "customer": "C",
        "empty": ".",
        "street": "#",
        "route": "*",
    }

    def __init__(self, system) -> None:
        """Bind the display to a :class:`system.SystemManager`."""
        self.system = system

    def format_status(self) -> str:
        """Return funds, rider count and each rider's state and orders."""
        riders = self.system.riders
        lines = [
            "=== System Status ===",
            f"Simulated tick : {self.system.current_tick}",
            f"System funds   : {self.system.funds}",
            f"Rider count    : {len(riders)}",
        ]
        for rider in riders:
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id:<3} pos=({rider.x}, {rider.y}) "
                f"speed={rider.speed} state={STATE_NAMES[rider.state]} "
                f"orders={order_ids}"
            )
        return "\n".join(lines)

    def format_orders(self) -> str:
        """Return a table of all orders."""
        orders = self.system.order_manager.order_list
        if not orders:
            return "No orders yet."
        lines = ["=== Orders ==="]
        for o in orders:
            taken = "-" if o.time_taken is None else str(o.time_taken)
            rider = "-" if o.rider_id is None else f"#{o.rider_id}"
            lines.append(
                f"Order #{o.id} | start tick {o.start_time} | "
                f"restaurant ({o.restaurant_x}, {o.restaurant_y}) | "
                f"customer ({o.customer_x}, {o.customer_y}) | "
                f"distance {o.distance} | time taken {taken} | "
                f"rider {rider} | status {o.status}"
            )
        return "\n".join(lines)

    def format_rider_log(self) -> str:
        """Return every recorded status change for all riders."""
        lines = ["=== Rider Status Log ==="]
        any_entries = False
        for rider in self.system.riders:
            for entry in rider.log:
                any_entries = True
                order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"t={entry['time']:<5} rider #{entry['rider_id']:<3} "
                    f"{entry['event']:<22} order {order:<5} "
                    f"at ({entry['x']}, {entry['y']}) state={entry['state']}"
                )
        if not any_entries:
            lines.append("No rider events yet.")
        return "\n".join(lines)

    @staticmethod
    def _index(value: int, size: int) -> int:
        """Map a coordinate to a canvas index (one index per 50 units)."""
        return min(max(value // 50, 0), size - 1)

    def render_map(
        self,
        route: Optional[Sequence[Point]] = None,
        start: Optional[Point] = None,
    ) -> str:
        """Render the grid as ASCII art.

        The canvas has ``2 * 8 + 1 = 17`` columns and rows: even indices are
        streets, odd indices are cell interiors, so each 100x100 cell shows
        its centre as a single character. ``y = 0`` is the bottom row.

        Args:
            route: Optional waypoints drawn as a connected line.
            start: Starting point of the route (drawn from here).

        Returns:
            The multi-line map string with a legend.
        """
        size = config.GRID_SIZE * 2 + 1
        canvas = [
            [
                self.SYMBOLS["street"] if (r % 2 == 0 or c % 2 == 0)
                else self.SYMBOLS["empty"]
                for c in range(size)
            ]
            for r in range(size)
        ]

        def put(x: int, y: int, symbol: str) -> None:
            col = self._index(x, size)
            row = size - 1 - self._index(y, size)
            canvas[row][col] = symbol

        if route:
            points: List[Point] = []
            if start is not None:
                points.append(tuple(start))
            points.extend(tuple(p) for p in route)
            for a, b in zip(points, points[1:]):
                if a[0] == b[0]:
                    lo, hi = sorted((self._index(a[1], size), self._index(b[1], size)))
                    col = self._index(a[0], size)
                    for idx in range(lo, hi + 1):
                        canvas[size - 1 - idx][col] = self.SYMBOLS["route"]
                elif a[1] == b[1]:
                    lo, hi = sorted((self._index(a[0], size), self._index(b[0], size)))
                    row = size - 1 - self._index(a[1], size)
                    for idx in range(lo, hi + 1):
                        canvas[row][idx] = self.SYMBOLS["route"]
                else:
                    put(a[0], a[1], self.SYMBOLS["route"])
                    put(b[0], b[1], self.SYMBOLS["route"])

        for order in self.system.order_manager.order_list:
            if order.status == "completed":
                continue
            put(order.res_center[0], order.res_center[1], self.SYMBOLS["restaurant"])
            put(order.cus_center[0], order.cus_center[1], self.SYMBOLS["customer"])

        for rider in self.system.riders:
            put(rider.x, rider.y, self.SYMBOLS["rider"])

        rows = ["".join(row) for row in canvas]
        legend = (
            "Legend: R rider, S restaurant, C customer, "
            "# street, * route, . cell interior (origin (0,0) bottom-left)"
        )
        return "\n".join(rows + [legend])
