"""Status displays and ASCII map rendering."""

from typing import Iterable, List, Optional, Sequence, Tuple

import globalvar
from order_model import STATUS_COMPLETED
from path_planner import MAP_SIZE, ROAD_STEP, is_road
from rider import STATE_NAMES

Point = Tuple[int, int]


class DisplayManager:
    """Produce text reports and the ASCII map.

    The map has one character per 50-unit lattice point (17x17 for the
    800x800 area). Symbols:
        ``+`` intersection, ``|`` vertical street, ``-`` horizontal street,
        ``.`` cell centre (empty), ``R`` restaurant, ``C`` customer,
        ``0-9`` rider (last digit of its ID), ``*`` planned route.
    """

    LEGEND = ("Legend: + intersection  | vertical street  - horizontal street  "
              ". empty cell  R restaurant  C customer  0-9 rider  * route")

    @staticmethod
    def _base_symbol(x: int, y: int) -> str:
        """Return the base map symbol for a lattice point."""
        on_v = x % 100 == 0
        on_h = y % 100 == 0
        if on_v and on_h:
            return "+"
        if on_v:
            return "|"
        if on_h:
            return "-"
        return "."

    @staticmethod
    def _active_orders() -> list:
        """Return orders that have not been completed."""
        orders = globalvar.get_value("orders", []) or []
        return [o for o in orders if o.status != STATUS_COMPLETED]

    def render_map(self, highlight_route: Optional[Iterable[Point]] = None) -> str:
        """Render the ASCII map.

        Args:
            highlight_route: Optional waypoints drawn as ``*`` on the streets.

        Returns:
            Multi-line string containing the map and legend.
        """
        cells = MAP_SIZE // ROAD_STEP + 1
        canvas = [[self._base_symbol(xi * ROAD_STEP, yi * ROAD_STEP)
                   for xi in range(cells)] for yi in range(cells)]

        def put(point: Sequence[int], symbol: str) -> None:
            x, y = point
            if 0 <= x <= MAP_SIZE and 0 <= y <= MAP_SIZE:
                canvas[y // ROAD_STEP][x // ROAD_STEP] = symbol

        for point in highlight_route or []:
            if is_road(point):
                put(point, "*")
        for order in self._active_orders():
            put(order.res_pos, "R")
            put(order.cus_pos, "C")
        for rider in globalvar.get_value("riders", []) or []:
            put((rider.x, rider.y), str(rider.rider_id % 10))

        lines = []
        for yi in range(cells - 1, -1, -1):
            y = yi * ROAD_STEP
            label = f"{y:>3} " if y % 100 == 0 else "    "
            lines.append(label + " ".join(canvas[yi]))
        footer = "    " + " ".join(
            str((xi * ROAD_STEP) // 100) if (xi * ROAD_STEP) % 100 == 0 else " "
            for xi in range(cells))
        lines.append(footer)
        lines.append("    (x in hundreds; y labelled on the left)")
        lines.append(self.LEGEND)
        return "\n".join(lines)

    def status_report(self) -> str:
        """Return the system snapshot: funds, riders and their states."""
        riders = globalvar.get_value("riders", []) or []
        funds = int(globalvar.get_value("funds", 0))
        lines = [
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
            f"Active orders: {len(self._active_orders())}",
            f"Simulated tick: {int(globalvar.get_value('tick', 0))}",
            "",
        ]
        if not riders:
            lines.append("No riders recruited yet.")
            return "\n".join(lines)
        lines.append(f"{'ID':<5}{'Position':<14}{'State':<13}{'Speed':<7}Orders")
        for rider in riders:
            ids = ", ".join(str(o.id) for o in rider.orders) or "-"
            lines.append(
                f"{rider.rider_id:<5}{str((rider.x, rider.y)):<14}"
                f"{STATE_NAMES.get(rider.state, 'unknown'):<13}"
                f"{rider.speed:<7}{len(rider.orders)} ({ids})")
        return "\n".join(lines)

    def orders_report(self) -> str:
        """Return a table of all orders with timing and assignment details."""
        orders = globalvar.get_value("orders", []) or []
        if not orders:
            return "No orders yet."
        lines = [f"{'ID':<5}{'Start':<7}{'Restaurant':<13}{'Customer':<13}"
                 f"{'Dist':<6}{'Time':<7}{'Rider':<7}Status"]
        for order in orders:
            taken = str(order.time_taken) if order.time_taken is not None else "-"
            rider = str(order.rider_id) if order.rider_id is not None else "-"
            lines.append(
                f"{order.id:<5}{order.start_time:<7}{str(order.res_pos):<13}"
                f"{str(order.cus_pos):<13}{order.distance:<6}{taken:<7}"
                f"{rider:<7}{order.status}")
        return "\n".join(lines)

    def riders_report(self) -> str:
        """Return the status-change history of every rider."""
        riders = globalvar.get_value("riders", []) or []
        if not riders:
            return "No riders recruited yet."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} (speed {rider.speed}):")
            for entry in rider.history:
                order = entry["order_id"] if entry["order_id"] is not None else "-"
                lines.append(
                    f"  tick {entry['tick']:<5} {entry['event']:<22}"
                    f"order={order:<5} pos=({entry['x']},{entry['y']}) "
                    f"state={STATE_NAMES.get(entry['state'], 'unknown')}")
        return "\n".join(lines)
