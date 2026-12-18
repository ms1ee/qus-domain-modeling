"""Display manager: status text, order/rider reports and ASCII map.

The ASCII map uses a 17x17 character canvas. Each character covers 50 units,
so grid lines (multiples of 100) are at even indices (streets, '#') and cell
centers (50 + 100k) at odd indices ('.' by default).

Symbols: 'R' rider, 'S' restaurant, 'C' customer, '.' empty, '#' street,
'*' planned route.
"""

import math

from path_planner import DEFAULT_PLANNER, DEFAULT_GRID
from rider import STATE_NAMES
from order_model import STATUS_COMPLETED

SCALE = 50
MAP_INDEX_MAX = DEFAULT_GRID.map_size // SCALE


class DisplayManager:
    """Produces text reports and map visualizations for the simulator."""

    def __init__(self, system):
        """Create a display manager bound to a system.

        Args:
            system: The SystemManager whose state is displayed.
        """
        self.system = system

    @staticmethod
    def _to_cell(x, y):
        """Convert a map coordinate to ``(row, col)`` canvas indices."""
        col = min(max(int(x), 0) // SCALE, MAP_INDEX_MAX)
        row = min(max(int(y), 0) // SCALE, MAP_INDEX_MAX)
        return row, col

    def render_map(self, riders=None, orders=None, route_start=None, route=None):
        """Render the ASCII map.

        Args:
            riders: Riders to mark with 'R'.
            orders: Active orders to mark with 'S' and 'C'.
            route_start: Start point of a route to draw with '*'.
            route: Waypoints of the route to draw.

        Returns:
            str: Multi-line map with a legend.
        """
        size = MAP_INDEX_MAX + 1
        canvas = [
            ['.' if (r % 2 == 1 and c % 2 == 1) else '#' for c in range(size)]
            for r in range(size)
        ]
        if route_start is not None and route:
            for px, py in DEFAULT_PLANNER.expand_points(route_start, route):
                row, col = self._to_cell(px, py)
                if canvas[row][col] in ('.', '#'):
                    canvas[row][col] = '*'
        for order in orders or []:
            if order.status == STATUS_COMPLETED:
                continue
            row, col = self._to_cell(order.restaurant_x, order.restaurant_y)
            canvas[row][col] = 'S'
            row, col = self._to_cell(order.customer_x, order.customer_y)
            canvas[row][col] = 'C'
        for rider in riders or []:
            row, col = self._to_cell(rider.x, rider.y)
            canvas[row][col] = 'R'
        lines = [' '.join(row) for row in canvas]
        lines.append("Legend: R=rider S=restaurant C=customer "
                     ".=empty #=street *=route")
        lines.append("Grid: 8x8 cells of 100x100 units; cell centers at 50+100k")
        return "\n".join(lines)

    def status_text(self):
        """Return the system status snapshot.

        Returns:
            str: Funds, rider count and per-rider state and orders.
        """
        system = self.system
        lines = [
            f"System funds: {system.funds}",
            f"Simulated time: tick {system.clock.current_tick}",
            f"Riders: {len(system.riders)} (idle: {system.idle_rider_count()})",
            f"Pending orders: {len(system.order_manager.pending_orders)}",
        ]
        for rider in system.riders:
            order_ids = [order.id for order in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id}: position ({rider.x}, {rider.y}), "
                f"state {STATE_NAMES.get(rider.state, 'unknown')}, "
                f"speed {rider.speed}, orders {order_ids if order_ids else 'none'}"
            )
        return "\n".join(lines)

    def orders_text(self):
        """Return details for all orders.

        Returns:
            str: One line per order with time, locations, distance and rider.
        """
        orders = self.system.order_manager.all_orders
        if not orders:
            return "No orders yet."
        lines = []
        for order in orders:
            time_taken = "-" if order.time_taken is None else str(order.time_taken)
            rider = "-" if order.rider_id is None else f"#{order.rider_id}"
            lines.append(
                f"Order #{order.id} | start tick {order.start_time} | "
                f"restaurant {order.restaurant} | customer {order.customer} | "
                f"distance {order.distance:.2f} | time taken {time_taken} | "
                f"rider {rider} | status {order.status}"
            )
        return "\n".join(lines)

    def riders_text(self):
        """Return the status change history of all riders.

        Returns:
            str: Per-rider event log with time, position, state and order.
        """
        riders = self.system.riders
        if not riders:
            return "No riders recruited yet."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} (speed {rider.speed}):")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                state = STATE_NAMES.get(entry["state"], "unknown")
                lines.append(
                    f"  t={entry['time']} | {entry['event']} | order {order} | "
                    f"position ({entry['x']}, {entry['y']}) | state {state}"
                )
        return "\n".join(lines)

    @staticmethod
    def plan_route(rider, order):
        """Plan the pickup-then-delivery route for an order.

        Args:
            rider: The rider that will serve the order.
            order: The order to plan.

        Returns:
            tuple: ``(waypoints, length, ticks)`` where ``ticks`` is the
            estimated number of ticks at the rider's speed.
        """
        pickup = DEFAULT_PLANNER.build_route(rider.position, order.restaurant)
        delivery = DEFAULT_PLANNER.build_route(order.restaurant, order.customer)
        waypoints = pickup + delivery
        length = DEFAULT_PLANNER.route_length(rider.position, waypoints)
        ticks = math.ceil(length / rider.speed) if rider.speed > 0 else 0
        return waypoints, length, ticks
