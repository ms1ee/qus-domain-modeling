"""Status displays and ASCII map visualisation."""

from typing import Iterable, List, Optional, Tuple

import globalvar
from path_planner import MAP_SIZE
from rider import STATE_NAMES

Point = Tuple[int, int]

STEP = 50
CANVAS_SIZE = MAP_SIZE // STEP + 1
CELL = 100


class DisplayManager:
    """Renders the system status, order and rider tables, and the map."""

    LEGEND = (
        "Legend: + intersection  - / | street  . cell center  "
        "R restaurant  C customer  * route  0-9 rider id (last digit)"
    )

    @staticmethod
    def _base_symbol(x: int, y: int) -> str:
        """Return the base map symbol for a canvas point.

        Args:
            x: Map X coordinate of the canvas point.
            y: Map Y coordinate of the canvas point.
        """
        on_vertical = x % CELL == 0
        on_horizontal = y % CELL == 0
        if on_vertical and on_horizontal:
            return "+"
        if on_vertical:
            return "|"
        if on_horizontal:
            return "-"
        if x % CELL == 50 and y % CELL == 50:
            return "."
        return " "

    @staticmethod
    def _put(canvas: List[List[str]], x: int, y: int, symbol: str) -> None:
        """Write a symbol at the canvas cell corresponding to a map point.

        Args:
            canvas: Mutable 2D canvas.
            x: Map X coordinate.
            y: Map Y coordinate.
            symbol: Character to write.
        """
        col = x // STEP
        row = (MAP_SIZE - y) // STEP
        if 0 <= row < CANVAS_SIZE and 0 <= col < CANVAS_SIZE:
            canvas[row][col] = symbol

    def render_map(self, routes: Optional[Iterable[Iterable[Point]]] = None) -> str:
        """Render the ASCII map with riders, active orders, and routes.

        Args:
            routes: Optional iterables of road points to draw as ``*``.

        Returns:
            Multi-line string containing the map.
        """
        canvas = [
            [self._base_symbol(col * STEP, MAP_SIZE - row * STEP) for col in range(CANVAS_SIZE)]
            for row in range(CANVAS_SIZE)
        ]
        for route in routes or []:
            for x, y in route:
                self._put(canvas, x, y, "*")
        for order in globalvar.get_value("orders") or []:
            if order.status == "completed":
                continue
            self._put(canvas, order.res_pos[0], order.res_pos[1], "R")
            self._put(canvas, order.cus_pos[0], order.cus_pos[1], "C")
        for rider in globalvar.get_value("riders") or []:
            self._put(canvas, rider.x, rider.y, str(rider.rider_id % 10))

        border = "#" * (CANVAS_SIZE + 2)
        lines = [border]
        lines.extend("#" + "".join(row) + "#" for row in canvas)
        lines.append(border)
        return "\n".join(lines)

    def status_text(self) -> str:
        """Return the system snapshot: funds, time, riders, and their orders."""
        riders = globalvar.get_value("riders") or []
        lines = [
            f"Simulated time: {globalvar.get_value('time') or 0}",
            f"System funds: {globalvar.get_value('funds')}",
            f"Riders: {len(riders)}",
        ]
        for rider in riders:
            lines.append(
                f"  Rider #{rider.rider_id}: position=({rider.x},{rider.y}) "
                f"state={STATE_NAMES.get(rider.state, rider.state)} "
                f"speed={rider.speed} orders={len(rider.orders)} "
                f"special_case={rider.special_case}"
            )
            for order in rider.orders:
                lines.append(
                    f"      order #{order.id} status={order.status} "
                    f"restaurant={order.res_pos} customer={order.cus_pos}"
                )
        return "\n".join(lines)

    def orders_text(self) -> str:
        """Return a table with the details of every order."""
        orders = globalvar.get_value("orders") or []
        if not orders:
            return "No orders yet."
        lines = []
        for order in orders:
            taken = order.time_taken
            rider = order.rider_id if order.rider_id is not None else "-"
            lines.append(
                f"Order #{order.id}: start={order.start_time} "
                f"restaurant={order.res_pos} customer={order.cus_pos} "
                f"distance={order.distance} "
                f"time_taken={taken if taken is not None else '-'} "
                f"rider={rider} status={order.status}"
            )
        return "\n".join(lines)

    def riders_text(self) -> str:
        """Return the chronological status-change history of all riders."""
        entries = []
        for rider in globalvar.get_value("riders") or []:
            entries.extend(rider.log)
        if not entries:
            return "No rider events yet."
        entries.sort(key=lambda e: (e["time"], e["rider_id"]))
        lines = []
        for entry in entries:
            order_id = entry["order_id"] if entry["order_id"] is not None else "-"
            lines.append(
                f"t={entry['time']:>4} rider=#{entry['rider_id']:<3} "
                f"{entry['event']:<22} order={order_id} "
                f"pos=({entry['x']},{entry['y']}) "
                f"state={STATE_NAMES.get(entry['state'], entry['state'])}"
            )
        return "\n".join(lines)
