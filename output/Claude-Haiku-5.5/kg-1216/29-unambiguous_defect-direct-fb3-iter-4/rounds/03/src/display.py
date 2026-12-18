"""Status text formatting and ASCII map rendering.

Map legend
----------
``+`` street intersection, ``-`` horizontal street, ``|`` vertical street,
``.`` empty cell center, ``R`` restaurant, ``C`` customer, ``@`` rider,
``*`` route. The map is drawn at a 50-unit resolution (17x17 characters),
so each character corresponds to half a grid cell.
"""

from typing import Iterable, List, Optional, Sequence, Tuple

import config
import globalvar
from order_model import Order
from rider import STATE_NAMES, Rider

Point = Tuple[int, int]


class DisplayManager:
    """Formats status information and renders the command-line map."""

    INTERSECTION = "+"
    H_STREET = "-"
    V_STREET = "|"
    EMPTY = "."
    RESTAURANT = "R"
    CUSTOMER = "C"
    RIDER = "@"
    ROUTE = "*"

    LEGEND = (
        "Legend: + intersection  -/| street  . empty  R restaurant  "
        "C customer  @ rider  * route"
    )

    # ------------------------------------------------------------------
    # Map rendering
    # ------------------------------------------------------------------
    @staticmethod
    def _resolution() -> int:
        """Return the map sampling step in units (half a cell)."""
        return config.CELL_SIZE // 2

    def _index(self, value: int) -> int:
        """Map a unit coordinate to a character index (rounding to nearest)."""
        step = self._resolution()
        count = config.MAP_SIZE // step + 1
        return min(max((int(value) + step // 2) // step, 0), count - 1)

    def _base_symbol(self, x: int, y: int) -> str:
        """Return the static symbol for a sampled point (street or empty)."""
        cell = config.CELL_SIZE
        on_v = x % cell == 0
        on_h = y % cell == 0
        if on_v and on_h:
            return self.INTERSECTION
        if on_v:
            return self.V_STREET
        if on_h:
            return self.H_STREET
        return self.EMPTY

    def render_map(
        self,
        riders: Optional[Iterable[Rider]] = None,
        orders: Optional[Iterable[Order]] = None,
        route: Optional[Sequence[Point]] = None,
    ) -> str:
        """Render the 8x8 grid as ASCII art.

        Args:
            riders: Riders to draw with the rider symbol.
            orders: Orders whose restaurants and customers are drawn.
            route: Optional connected route drawn with the route symbol.

        Returns:
            Multi-line string containing the map, axis labels and legend.
        """
        step = self._resolution()
        count = config.MAP_SIZE // step + 1
        grid: List[List[str]] = []
        for row in range(count):
            y = config.MAP_SIZE - row * step
            grid.append([self._base_symbol(col * step, y) for col in range(count)])

        def put(x: int, y: int, symbol: str) -> None:
            col = self._index(x)
            row = count - 1 - self._index(y)
            grid[row][col] = symbol

        if route:
            for x, y in route:
                put(x, y, self.ROUTE)
        for order in orders or []:
            if order.status == "completed":
                continue
            put(order.res_pos[0], order.res_pos[1], self.RESTAURANT)
            put(order.cus_pos[0], order.cus_pos[1], self.CUSTOMER)
        for rider in riders or []:
            put(rider.x, rider.y, self.RIDER)

        lines = []
        for row_index, row in enumerate(grid):
            y_value = (count - 1 - row_index) * step
            lines.append(f"{y_value:>4} " + " ".join(row))
        axis = "     " + " ".join(str((col * step) // 100) if (col * step) % 100 == 0 else " "
                                  for col in range(count))
        lines.append(axis)
        lines.append("     (x axis: grid line every 100 units; y axis shown on the left)")
        lines.append(self.LEGEND)
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Text reports
    # ------------------------------------------------------------------
    def format_status(self) -> str:
        """Return a snapshot of funds, tick, and every rider's state."""
        riders: List[Rider] = globalvar.get_value("riders") or []
        lines = [
            f"Simulated tick : {globalvar.get_value('tick')}",
            f"System funds   : {globalvar.get_value('funds')}",
            f"Rider count    : {len(riders)}",
        ]
        for rider in riders:
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider {rider.rider_id:>3} | pos ({rider.x:>3},{rider.y:>3}) | "
                f"{STATE_NAMES.get(rider.state, 'unknown'):<11} | "
                f"speed {rider.speed:>2} | orders {len(rider.orders)} {order_ids}"
            )
        if not riders:
            lines.append("  No riders on duty.")
        return "\n".join(lines)

    def format_orders(self) -> str:
        """Return a table with every order's details."""
        orders: List[Order] = globalvar.get_value("orders") or []
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4} | {'start':>5} | {'restaurant':>12} | {'customer':>12} | "
            f"{'distance':>8} | {'taken':>5} | {'rider':>5} | status"
        )
        lines = [header, "-" * len(header)]
        for order in orders:
            taken = order.time_taken
            rider = "-" if order.rider_id is None else str(order.rider_id)
            lines.append(
                f"{order.id:>4} | {order.start_tick:>5} | "
                f"{str(order.res_pos):>12} | {str(order.cus_pos):>12} | "
                f"{order.distance:>8} | {('-' if taken is None else taken):>5} | "
                f"{rider:>5} | {order.status}"
            )
        return "\n".join(lines)

    def format_rider_log(self) -> str:
        """Return every recorded status change for all riders."""
        riders: List[Rider] = globalvar.get_value("riders") or []
        if not riders:
            return "No riders on duty."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider {rider.rider_id}:")
            for entry in rider.log:
                order_text = "-" if entry["order_id"] is None else str(entry["order_id"])
                lines.append(
                    f"  tick {entry['tick']:>5} | {entry['event']:<20} | "
                    f"order {order_text:>4} | pos ({entry['x']:>3},{entry['y']:>3}) | "
                    f"state {STATE_NAMES.get(entry['state'], 'unknown')}"
                )
        return "\n".join(lines)
