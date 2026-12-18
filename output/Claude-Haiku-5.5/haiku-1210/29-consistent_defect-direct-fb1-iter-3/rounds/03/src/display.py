"""Status displays and ASCII map rendering.

The ASCII map is a 17x17 character canvas. Each character step is 50 map
units, so intersections (multiples of 100) fall on even indices. Symbols:

* ``R`` rider, ``S`` restaurant, ``C`` customer
* ``#`` street, ``.`` empty cell interior
* ``*`` planned route
"""

import math

import globalvar
from path_planner import path_length
from rider import STATE_NAMES

STEP = 50
MAP_SIZE = 800
CANVAS_SIZE = MAP_SIZE // STEP + 1
LEGEND = "Legend: R Rider  S Restaurant  C Customer  # Street  . Empty  * Route"


def _segment_points(first, second) -> list:
    """Return every canvas-resolution point from ``first`` to ``second``.

    Args:
        first: Start point, aligned with ``second`` on one axis.
        second: End point.

    Returns:
        Points including both endpoints.
    """
    dx = (second[0] > first[0]) - (second[0] < first[0])
    dy = (second[1] > first[1]) - (second[1] < first[1])
    points = []
    x, y = first
    while True:
        points.append((x, y))
        if (x, y) == tuple(second):
            break
        if (x, y) != tuple(second) and dx == 0 and dy == 0:
            break
        x += dx * STEP
        y += dy * STEP
    return points


class DisplayManager:
    """Render status text, order and rider logs, and the ASCII map."""

    def __init__(self, system_manager):
        """Create a display bound to a system manager.

        Args:
            system_manager: :class:`system.SystemManager` to visualise.
        """
        self.system = system_manager

    def status_text(self) -> str:
        """Return a snapshot of funds, time and every rider's status.

        Returns:
            Multi-line status string.
        """
        riders = self.system.riders
        pending = globalvar.get_value("pending_orders")
        lines = [
            f"Simulated time: {self.system.time}",
            f"System funds: {self.system.funds}",
            f"Riders: {len(riders)} (idle: {len(self.system.idle_riders())})",
            f"Pending orders: {len(pending)}",
        ]
        for rider in riders:
            active = rider.active_orders()
            ids = ", ".join(str(order.id) for order in active) or "-"
            completed = len(rider.orders) - len(active)
            lines.append(
                f"  Rider {rider.rider_id}: location ({rider.x}, {rider.y}), "
                f"status {STATE_NAMES[rider.state]}, "
                f"assigned orders {len(active)} [{ids}], "
                f"completed {completed}"
            )
        return "\n".join(lines)

    def orders_text(self) -> str:
        """Return a table of every order with timing and assignment data.

        Returns:
            Multi-line table string.
        """
        orders = globalvar.get_value("orders")
        if not orders:
            return "No orders yet."
        lines = [
            "ID | Start | Restaurant | Customer | Distance | Time | Rider | Status"
        ]
        for order in orders:
            taken = "-" if order.time_taken is None else str(order.time_taken)
            rider = "-" if order.rider_id is None else str(order.rider_id)
            lines.append(
                f"{order.id} | {order.start_time} | {order.res_pos} | "
                f"{order.cus_pos} | {order.distance} | {taken} | {rider} | "
                f"{order.status}"
            )
        return "\n".join(lines)

    def riders_text(self) -> str:
        """Return the status-change history of every rider.

        Returns:
            Multi-line string with one line per recorded event.
        """
        riders = self.system.riders
        if not riders:
            return "No riders have been recruited."
        lines = []
        for rider in riders:
            lines.append(f"Rider {rider.rider_id} (speed {rider.speed}):")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else entry["order_id"]
                lines.append(
                    f"  t={entry['time']:>4} {entry['event']:<22} "
                    f"order={order} at ({entry['x']}, {entry['y']}) "
                    f"state={STATE_NAMES[entry['state']]}"
                )
        return "\n".join(lines)

    def render_map(self, route=None, orders=None) -> str:
        """Render the ASCII map with riders, orders and an optional route.

        Args:
            route: Optional list of route points to draw with ``*``.
            orders: Orders whose restaurant and customer should be marked.
                Defaults to all undelivered orders.

        Returns:
            Multi-line map string including a legend.
        """
        canvas = self._base_canvas()
        if route:
            for first, second in zip(route, route[1:]):
                for point in _segment_points(first, second):
                    self._put(canvas, point, "*")
        if orders is None:
            orders = [
                order
                for rider in self.system.riders
                for order in rider.active_orders()
            ]
        for order in orders:
            self._put(canvas, order.res_pos, "S")
            self._put(canvas, order.cus_pos, "C")
        for rider in self.system.riders:
            self._put(canvas, rider.position, "R")
        rows = [" ".join(row) for row in canvas]
        return "\n".join(rows) + "\n" + LEGEND

    def render_route(self, rider, order) -> str:
        """Render the projected route for an assigned rider and order.

        Includes the rider's speed, the route length and the estimated number
        of ticks needed to complete it.

        Args:
            rider: Rider assigned to the order.
            order: Order being routed.

        Returns:
            Multi-line text with a summary and the route map.
        """
        route = rider.projected_route(order)
        length = path_length(route)
        ticks = math.ceil(length / rider.speed) if rider.speed > 0 else 0
        summary = (
            f"Rider {rider.rider_id} speed: {rider.speed} units/tick, "
            f"route length: {length} units, estimated time: {ticks} ticks"
        )
        return summary + "\n" + self.render_map(route=route, orders=[order])

    @staticmethod
    def _base_canvas() -> list:
        """Return the empty canvas with streets and cell interiors drawn.

        Returns:
            Two-dimensional list of single-character strings.
        """
        canvas = []
        for row in range(CANVAS_SIZE):
            line = []
            for col in range(CANVAS_SIZE):
                x = col * STEP
                y = (CANVAS_SIZE - 1 - row) * STEP
                if x % 100 == 0 or y % 100 == 0:
                    line.append("#")
                else:
                    line.append(".")
            canvas.append(line)
        return canvas

    @staticmethod
    def _put(canvas, point, symbol) -> None:
        """Place ``symbol`` on the canvas at the map coordinate ``point``.

        Args:
            canvas: Canvas returned by :meth:`_base_canvas`.
            point: ``(x, y)`` map coordinate.
            symbol: Single character to draw.
        """
        x, y = point
        col = min(max(x, 0), MAP_SIZE) // STEP
        row = CANVAS_SIZE - 1 - min(max(y, 0), MAP_SIZE) // STEP
        canvas[row][col] = symbol
