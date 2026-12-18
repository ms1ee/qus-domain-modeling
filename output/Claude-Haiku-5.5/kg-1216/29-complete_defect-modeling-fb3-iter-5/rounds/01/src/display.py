"""Display manager: status text, order tables, rider logs and ASCII maps."""

import math
from typing import Any, Dict, Iterable, List, Optional, Sequence

from order_model import Order
from path_planner import (
    MAP_SIZE,
    NODE_STEP,
    PathPlanner,
    access_point,
    is_street,
    path_length,
    snap_to_street,
)

DEFAULT_SYMBOLS: Dict[str, str] = {
    "rider": "R",
    "restaurant": "S",
    "customer": "C",
    "empty": ".",
    "street": "#",
    "route": "*",
}


def _index(value: int) -> int:
    """Map a coordinate to its node index on the display canvas."""
    return (int(value) + NODE_STEP // 2) // NODE_STEP


class DisplayManager:
    """Renders simulation state as text.

    Attributes:
        map_symbols: Mapping of element names to map characters.
    """

    def __init__(self, map_symbols: Optional[Dict[str, str]] = None) -> None:
        """Create the display manager.

        Args:
            map_symbols: Optional overrides for the default map symbols.
        """
        self.map_symbols: Dict[str, str] = dict(DEFAULT_SYMBOLS)
        if map_symbols:
            self.map_symbols.update(map_symbols)

    def render_map(self, riders: Iterable = (), orders: Iterable[Order] = (),
                   route: Optional[Sequence[Sequence[int]]] = None) -> str:
        """Render the ASCII map of streets, cells, riders and orders.

        The canvas has one character per 50-unit node. Street nodes show '#',
        cell centers show '.', restaurants 'S', customers 'C', riders 'R' and
        the optional route '*'.

        Args:
            riders: Riders to draw.
            orders: Orders whose restaurant and customer should be drawn.
            route: Optional list of waypoints to draw as a connected line.

        Returns:
            Multi-line string containing the map and a legend.
        """
        size = MAP_SIZE // NODE_STEP + 1
        symbols = self.map_symbols
        canvas = [[symbols["empty"]] * size for _ in range(size)]
        for j in range(size):
            for i in range(size):
                if is_street(i * NODE_STEP, j * NODE_STEP):
                    canvas[j][i] = symbols["street"]

        def put(x: int, y: int, symbol: str) -> None:
            i, j = _index(x), _index(y)
            if 0 <= i < size and 0 <= j < size:
                canvas[j][i] = symbol

        for point in route or []:
            put(point[0], point[1], symbols["route"])
        for order in orders:
            if order.status == Order.STATUS_COMPLETED:
                continue
            put(order.restaurant_x, order.restaurant_y, symbols["restaurant"])
            put(order.customer_x, order.customer_y, symbols["customer"])
        for rider in riders:
            put(rider.x, rider.y, symbols["rider"])

        lines = []
        for j in reversed(range(size)):
            label = f"{j * NODE_STEP:>4} " if j % 2 == 0 else "     "
            lines.append(label + " ".join(canvas[j]))
        lines.append("     x: 0 (left) -> 800 (right), y: 0 (bottom) -> 800 (top)")
        lines.append(
            f"     Legend: {symbols['rider']}=rider {symbols['restaurant']}=restaurant "
            f"{symbols['customer']}=customer {symbols['street']}=street "
            f"{symbols['empty']}=cell center {symbols['route']}=route"
        )
        return "\n".join(lines)

    def render_status(self, system: Any) -> str:
        """Render the system snapshot: funds, riders and their orders.

        Args:
            system: SystemManager instance.

        Returns:
            Multi-line status text.
        """
        riders = system.riders
        lines = [
            f"System funds : {system.funds}",
            f"Current tick : {system.current_tick}",
            f"Riders       : {len(riders)}",
            f"Pending      : {len(system.order_manager.pending)} order(s)",
        ]
        for rider in riders:
            special = "yes" if rider.special_case else "no"
            lines.append(
                f"  Rider #{rider.rider_id}: state={rider.state_name} pos=({rider.x},{rider.y}) "
                f"speed={rider.speed} special_case={special}"
            )
            if not rider.orders:
                lines.append("      orders: none")
            for order in rider.orders:
                lines.append(
                    f"      order #{order.id} [{order.status}] "
                    f"restaurant={order.restaurant_pos} customer={order.customer_pos}"
                )
        return "\n".join(lines)

    def render_orders(self, orders: Iterable[Order]) -> str:
        """Render a table with the details of every order.

        Args:
            orders: Orders to display.

        Returns:
            Multi-line table text.
        """
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Distance':>9} {'Time':>6} {'Rider':>6} {'Status':<10}")
        lines = [header, "-" * len(header)]
        count = 0
        for order in orders:
            count += 1
            time_text = "-" if order.time_taken is None else str(order.time_taken)
            rider_text = "-" if order.rider_id is None else str(order.rider_id)
            lines.append(
                f"{order.id:>4} {order.start_time:>6} {str(order.restaurant_pos):>12} "
                f"{str(order.customer_pos):>12} {order.distance:>9.1f} {time_text:>6} "
                f"{rider_text:>6} {order.status:<10}"
            )
        if count == 0:
            lines.append("No orders yet.")
        return "\n".join(lines)

    def render_rider_logs(self, riders: Iterable) -> str:
        """Render the status change log of every rider.

        Args:
            riders: Riders whose logs should be shown.

        Returns:
            Multi-line log text.
        """
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} (speed {rider.speed}):")
            if not rider.log:
                lines.append("  no records")
            for entry in rider.log:
                order_text = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"  tick {entry['tick']:>6} | {entry['event']:<20} | order {order_text:<6} "
                    f"| pos ({entry['x']},{entry['y']})"
                )
        return "\n".join(lines) if lines else "No riders."

    def render_route(self, rider: Any, order: Order, planner: PathPlanner) -> str:
        """Render the route of a rider serving an order, with speed and time.

        The route runs from the rider's position to the restaurant access
        point and then to the customer access point.

        Args:
            rider: Rider that will serve the order.
            order: Order being served.
            planner: PathPlanner used to compute the legs.

        Returns:
            Map plus textual summary of distance, speed and estimated time.
        """
        start = rider.position
        pickup = access_point(order.restaurant_x, order.restaurant_y)
        dropoff = access_point(order.customer_x, order.customer_y)
        leg_one = planner.plan(start, pickup)
        leg_two = planner.plan(pickup, dropoff)
        points = [snap_to_street(*start)] + leg_one + leg_two
        total = path_length(start, leg_one) + path_length(pickup, leg_two)
        ticks = math.ceil(total / rider.speed)
        turns = planner.turning_points(points)
        turn_text = " -> ".join(f"({x},{y})" for x, y in turns)
        summary = (
            f"Route for rider #{rider.rider_id}: speed {rider.speed} units/tick, "
            f"distance {total} units, estimated time {ticks} tick(s)\n"
            f"Turning points: {turn_text}"
        )
        return self.render_map(riders=[rider], orders=[order], route=points) + "\n" + summary
