"""Status display and ASCII map visualisation.

Map legend:
    R = rider, S = restaurant, C = customer,
    # = street, . = empty space, * = planned route.
The 800x800 map is drawn on a 17x17 character grid (one character every
50 units), so streets appear at every 100-unit grid line.
"""

import math
from typing import Iterable, List, Optional, Sequence, Tuple

from order_model import STATUS_COMPLETED, Order
from path_planner import MAP_SIZE, is_street_point
from rider import STATE_NAMES, Rider

SYMBOL_RIDER = "R"
SYMBOL_RESTAURANT = "S"
SYMBOL_CUSTOMER = "C"
SYMBOL_EMPTY = "."
SYMBOL_STREET = "#"
SYMBOL_ROUTE = "*"

POINT_STEP = 50


def _segment_points(a: Sequence[int], b: Sequence[int]) -> List[Tuple[int, int]]:
    """Return sampled points (every 50 units) along an axis-aligned segment."""
    points: List[Tuple[int, int]] = []
    if a[0] == b[0]:
        step = POINT_STEP if b[1] >= a[1] else -POINT_STEP
        for y in range(int(a[1]), int(b[1]) + (1 if step > 0 else -1), step):
            points.append((int(a[0]), y))
    else:
        step = POINT_STEP if b[0] >= a[0] else -POINT_STEP
        for x in range(int(a[0]), int(b[0]) + (1 if step > 0 else -1), step):
            points.append((x, int(a[1])))
    return points


class DisplayManager:
    """Renders status reports, order tables, rider logs and the ASCII map.

    Attributes:
        map_size: Side length of the map in units.
    """

    def __init__(self, map_size: int = MAP_SIZE) -> None:
        self.map_size = map_size
        self.dim = map_size // POINT_STEP + 1

    def render_map(self, riders: Iterable[Rider] = (),
                   orders: Iterable[Order] = (),
                   route: Optional[Sequence[Tuple[int, int]]] = None) -> str:
        """Render the ASCII map with riders, orders and an optional route.

        Args:
            riders: Riders to mark with 'R'.
            orders: Orders whose restaurant ('S') and customer ('C') are shown
                if the order is not completed.
            route: Optional polyline of points drawn with '*'.

        Returns:
            The map as a multi-line string.
        """
        canvas = [[SYMBOL_EMPTY] * self.dim for _ in range(self.dim)]
        for row in range(self.dim):
            for col in range(self.dim):
                if is_street_point(col * POINT_STEP, row * POINT_STEP):
                    canvas[row][col] = SYMBOL_STREET

        if route:
            for a, b in zip(route, route[1:]):
                for x, y in _segment_points(a, b):
                    self._put(canvas, x, y, SYMBOL_ROUTE)
            if len(route) == 1:
                self._put(canvas, route[0][0], route[0][1], SYMBOL_ROUTE)

        for order in orders:
            if order.status == STATUS_COMPLETED:
                continue
            self._put(canvas, order.restaurant_x, order.restaurant_y,
                      SYMBOL_RESTAURANT)
            self._put(canvas, order.customer_x, order.customer_y,
                      SYMBOL_CUSTOMER)

        for rider in riders:
            self._put(canvas, rider.x, rider.y, SYMBOL_RIDER)

        lines = ["     " + "".join(
            str((col * POINT_STEP) // 100 % 10) if col * POINT_STEP % 100 == 0
            else " " for col in range(self.dim))]
        for row in range(self.dim):
            label = f"{row * POINT_STEP:>4} "
            lines.append(label + "".join(canvas[row]))
        lines.append("Legend: R=rider S=restaurant C=customer "
                     "#=street .=empty *=route (x: 0-800 right, y: 0-800 down)")
        return "\n".join(lines)

    def _put(self, canvas: List[List[str]], x: int, y: int, symbol: str) -> None:
        """Place a symbol on the canvas at map coordinates (x, y)."""
        if x % POINT_STEP or y % POINT_STEP:
            return
        row, col = y // POINT_STEP, x // POINT_STEP
        if 0 <= row < self.dim and 0 <= col < self.dim:
            canvas[row][col] = symbol

    def render_route_summary(self, order: Order, rider: Rider,
                             route_points: Sequence[Tuple[int, int]],
                             distance: int, eta_ticks: int) -> str:
        """Render the route information shown after an order is accepted."""
        lines = [
            f"Restaurant grid location: {order.restaurant_pos}",
            f"Customer grid location:   {order.customer_pos}",
            f"Rider #{rider.rider_id} speed: {rider.speed} units/tick",
            f"Route distance: {distance} units, estimated time: "
            f"{eta_ticks} tick(s) (excludes any queued orders)",
            self.render_map(riders=[rider], orders=[order],
                            route=route_points),
        ]
        return "\n".join(lines)

    def render_status(self, system) -> str:
        """Render funds, rider count and each rider's state and orders."""
        riders = system.riders
        lines = [
            f"Simulated time: {system.simulated_time} tick(s)",
            f"System funds: {system.funds}",
            f"Riders: {len(riders)}",
        ]
        for rider in riders:
            order_text = ", ".join(
                f"#{o.id}({o.status})" for o in rider.orders) or "none"
            lines.append(
                f"  Rider #{rider.rider_id}: position=({rider.x}, {rider.y}) "
                f"state={rider.state_name} active={rider.load()} "
                f"orders=[{order_text}]")
        pending = len(system.order_manager.pending_orders)
        lines.append(f"Pending orders (no rider yet): {pending}")
        return "\n".join(lines)

    def render_orders(self, orders: Iterable[Order]) -> str:
        """Render a table of all orders with timing and rider details."""
        orders = list(orders)
        if not orders:
            return "No orders yet."
        lines = ["ID   Start  Restaurant   Customer     Distance  Time    Rider"]
        for o in orders:
            taken = o.elapsed if o.elapsed is not None else "in progress"
            rider = o.rider_id if o.rider_id is not None else "-"
            lines.append(
                f"{o.id:<4} {o.start_time:<6} {str(o.restaurant_pos):<12} "
                f"{str(o.customer_pos):<12} {o.distance:<9.1f} "
                f"{str(taken):<7} {rider}")
        return "\n".join(lines)

    def render_rider_logs(self, riders: Iterable[Rider]) -> str:
        """Render the chronological status-change log for every rider."""
        blocks = []
        for rider in riders:
            blocks.append(f"Rider #{rider.rider_id} "
                          f"(current state: {rider.state_name}):")
            if not rider.log:
                blocks.append("  no records")
            for entry in rider.log:
                order_text = (f"order #{entry['order_id']}"
                              if entry["order_id"] is not None else "-")
                blocks.append(
                    f"  t={entry['time']:<5} {entry['event']:<20} "
                    f"{order_text:<12} pos=({entry['x']}, {entry['y']}) "
                    f"state={STATE_NAMES.get(entry['state'], 'unknown')}")
        return "\n".join(blocks) if blocks else "No riders yet."
