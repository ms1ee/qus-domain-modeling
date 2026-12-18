"""Status text and ASCII map rendering.

Map layout: the 800x800 area is shown as an 8x8 grid of cells. Street grid
lines are drawn with ``#`` and cell interiors with ``.``. Each display
character represents 50 units, so street lines fall on even indices and cell
centres on odd indices. Symbols: ``R`` rider, ``S`` restaurant, ``C``
customer, ``*`` planned route.
"""

import math
from typing import Iterable, List, Optional, Sequence, Tuple

from order_model import Order
from rider import Rider, STATE_NAMES

EMPTY = "."
STREET = "#"
RIDER = "R"
RESTAURANT = "S"
CUSTOMER = "C"
ROUTE = "*"

Point = Tuple[int, int]


class DisplayManager:
    """Builds textual status reports and the ASCII map."""

    def __init__(self, map_size: int = 800, cell_size: int = 100) -> None:
        """Create a display for a map of the given size."""
        self.map_size = map_size
        self.cell_size = cell_size
        self.cells = map_size // cell_size
        self.unit = cell_size // 2
        self.size = self.cells * 2 + 1

    def to_canvas(self, point: Point) -> Tuple[int, int]:
        """Convert a map coordinate into a ``(row, col)`` canvas index."""
        x, y = point
        col = min(max(int(x), 0) // self.unit, self.size - 1)
        row = min(max(int(y), 0) // self.unit, self.size - 1)
        return row, col

    def _blank_canvas(self) -> List[List[str]]:
        """Return a canvas with streets and empty cells drawn."""
        canvas = []
        for row in range(self.size):
            line = []
            for col in range(self.size):
                line.append(STREET if row % 2 == 0 or col % 2 == 0 else EMPTY)
            canvas.append(line)
        return canvas

    def _draw_route(self, canvas: List[List[str]], points: Sequence[Point]) -> None:
        """Draw connected line segments through ``points``."""
        for a, b in zip(points, points[1:]):
            r0, c0 = self.to_canvas(a)
            r1, c1 = self.to_canvas(b)
            steps = max(abs(r1 - r0), abs(c1 - c0))
            if steps == 0:
                continue
            for k in range(steps + 1):
                r = r0 + round((r1 - r0) * k / steps)
                c = c0 + round((c1 - c0) * k / steps)
                if canvas[r][c] in (EMPTY, STREET):
                    canvas[r][c] = ROUTE

    def render_map(
        self,
        riders: Iterable[Rider] = (),
        orders: Iterable[Order] = (),
        route: Optional[Sequence[Point]] = None,
    ) -> str:
        """Render the map with riders, order locations and an optional route.

        Args:
            riders: Riders to show.
            orders: Orders whose restaurant and customer should be shown.
            route: Optional ordered points (first is the starting position).

        Returns:
            Multi-line string containing the map and a legend.
        """
        canvas = self._blank_canvas()
        if route:
            self._draw_route(canvas, route)
        for order in orders:
            if order.status == "completed":
                continue
            r, c = self.to_canvas(order.res_center)
            canvas[r][c] = RESTAURANT
            r, c = self.to_canvas(order.cus_center)
            canvas[r][c] = CUSTOMER
        for rider in riders:
            r, c = self.to_canvas((rider.x, rider.y))
            canvas[r][c] = RIDER
        lines = ["".join(row) for row in canvas]
        legend = (
            "Legend: R=rider  S=restaurant  C=customer  "
            "#=street  .=empty  *=route"
        )
        return "\n".join(lines + [legend])

    @staticmethod
    def format_status(tick: int, funds: int, riders: Sequence[Rider], pending: int) -> str:
        """Return a status snapshot of funds, riders and pending orders."""
        lines = [
            f"Tick: {tick} | Funds: {funds} | Riders: {len(riders)} | "
            f"Pending orders: {pending}"
        ]
        if not riders:
            lines.append("No riders on duty.")
        for rider in riders:
            orders = ", ".join(f"#{o.id}" for o in rider.orders) or "none"
            lines.append(
                f"  Rider #{rider.rider_id} | {STATE_NAMES.get(rider.state, '?'):<11}"
                f" | pos ({rider.x},{rider.y}) | speed {rider.speed} | orders: {orders}"
            )
        return "\n".join(lines)

    @staticmethod
    def format_orders(orders: Sequence[Order]) -> str:
        """Return a table with the details of every order."""
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':<5}{'Start':<7}{'Restaurant':<14}{'Customer':<14}"
            f"{'Distance':<10}{'Taken':<7}{'Rider':<7}{'Status':<12}"
        )
        lines = [header, "-" * len(header)]
        for o in orders:
            taken = "-" if o.time_taken is None else str(o.time_taken)
            rider = "-" if o.rider_id is None else f"#{o.rider_id}"
            lines.append(
                f"{o.id:<5}{o.start_time:<7}{str(o.res_pos):<14}"
                f"{str(o.cus_pos):<14}{o.distance:<10}{taken:<7}"
                f"{rider:<7}{o.status:<12}"
            )
        return "\n".join(lines)

    @staticmethod
    def format_rider_logs(riders: Sequence[Rider]) -> str:
        """Return the status-change history of every rider."""
        if not riders:
            return "No riders have been recruited."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} ({len(rider.log)} events):")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"  tick {entry['tick']:>5} | {entry['event']:<20} | "
                    f"order {order:<6} | pos ({entry['x']},{entry['y']}) | "
                    f"state {STATE_NAMES.get(entry['state'], '?')}"
                )
        return "\n".join(lines)

    @staticmethod
    def format_assignment(
        order: Order,
        rider: Optional[Rider],
        new_rider: Optional[Rider],
        route_map: str,
        eta: int,
    ) -> str:
        """Return the response shown after the ``start`` command."""
        lines = [
            f"Restaurant: input {order.res_pos} -> grid centre {order.res_center}",
            f"Customer:   input {order.cus_pos} -> grid centre {order.cus_center}",
        ]
        if new_rider is not None:
            lines.append(f"New rider added: yes (Rider #{new_rider.rider_id})")
        else:
            lines.append("New rider added: no")
        if rider is not None:
            lines.append(
                f"Order #{order.id} assigned to Rider #{rider.rider_id} "
                f"(speed {rider.speed} units/tick, estimated {eta} ticks)"
            )
        else:
            lines.append(f"Order #{order.id} queued: no rider available yet")
        lines.append("Route map:")
        lines.append(route_map)
        return "\n".join(lines)

    @staticmethod
    def estimate_ticks(distance: int, speed: int) -> int:
        """Return the number of ticks needed to cover ``distance``."""
        return int(math.ceil(distance / speed)) if speed > 0 else 0
