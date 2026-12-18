"""Status displays and ASCII map visualisation."""

import globalvar
from config import MAP_DRAW_STEP, MAP_SIZE
from order_model import ORDER_COMPLETED
from rider import STATE_NAMES

LEGEND = (
    "Legend: + intersection, - | street, . cell centre, R restaurant, "
    "C customer, 1-9/0 rider id (id mod 10), * route"
)


class DisplayManager:
    """Renders the map, status snapshots, order tables and rider logs.

    The ASCII map uses one character per 50 units, so the 8x8 grid of 100-unit
    cells becomes a 17x17 canvas: even rows/columns are streets, odd
    row/column intersections are cell centres.
    """

    SYMBOL_EMPTY = "."
    SYMBOL_INTERSECTION = "+"
    SYMBOL_H_STREET = "-"
    SYMBOL_V_STREET = "|"
    SYMBOL_RESTAURANT = "R"
    SYMBOL_CUSTOMER = "C"
    SYMBOL_ROUTE = "*"
    BASE_SYMBOLS = frozenset({".", "+", "-", "|"})

    def __init__(self):
        """Compute the canvas size."""
        self.size = MAP_SIZE // MAP_DRAW_STEP + 1

    def _to_index(self, point):
        """Convert a map point to canvas ``(row, column)``."""
        col = min(max(int(point[0]) // MAP_DRAW_STEP, 0), self.size - 1)
        row = min(max(int(point[1]) // MAP_DRAW_STEP, 0), self.size - 1)
        return row, col

    def _base_canvas(self):
        """Return the empty street canvas."""
        canvas = []
        for row in range(self.size):
            line = []
            for col in range(self.size):
                if row % 2 == 0 and col % 2 == 0:
                    line.append(self.SYMBOL_INTERSECTION)
                elif row % 2 == 0:
                    line.append(self.SYMBOL_H_STREET)
                elif col % 2 == 0:
                    line.append(self.SYMBOL_V_STREET)
                else:
                    line.append(self.SYMBOL_EMPTY)
            canvas.append(line)
        return canvas

    @staticmethod
    def _sample_route(route):
        """Sample a waypoint route every 50 units for drawing."""
        if not route:
            return []
        points = [tuple(route[0])]
        for a, b in zip(route, route[1:]):
            a = tuple(a)
            b = tuple(b)
            dist = abs(b[0] - a[0]) + abs(b[1] - a[1])
            steps = max(1, dist // MAP_DRAW_STEP)
            for i in range(1, steps + 1):
                t = i / steps
                points.append(
                    (
                        round(a[0] + (b[0] - a[0]) * t),
                        round(a[1] + (b[1] - a[1]) * t),
                    )
                )
        return points

    def render_map(self, riders=None, orders=None, route=None):
        """Render the ASCII map with riders, orders and an optional route.

        Args:
            riders: Riders to draw. Defaults to all riders in globalvar.
            orders: Orders whose restaurant/customer points are drawn.
                Defaults to all active orders.
            route: Optional waypoint list drawn as ``*`` symbols.

        Returns:
            Multi-line string.
        """
        if riders is None:
            riders = globalvar.get_value("riders", []) or []
        if orders is None:
            orders = [
                o
                for o in (globalvar.get_value("orders", []) or [])
                if o.status != ORDER_COMPLETED
            ]
        canvas = self._base_canvas()

        if route:
            for point in self._sample_route(route):
                row, col = self._to_index(point)
                if canvas[row][col] in self.BASE_SYMBOLS:
                    canvas[row][col] = self.SYMBOL_ROUTE

        for order in orders:
            row, col = self._to_index(order.res_pos)
            canvas[row][col] = self.SYMBOL_RESTAURANT
            row, col = self._to_index(order.cus_pos)
            canvas[row][col] = self.SYMBOL_CUSTOMER

        for rider in riders:
            row, col = self._to_index(rider.position())
            canvas[row][col] = str(rider.rider_id % 10)

        lines = []
        for row in range(self.size):
            label = f"{row * MAP_DRAW_STEP:>4} "
            lines.append(label + " ".join(canvas[row]))
        lines.append("     x: 0..800 left to right; y: 0..800 top to bottom")
        lines.append(LEGEND)
        return "\n".join(lines)

    @staticmethod
    def status_text(system, riders):
        """Return a snapshot of funds, riders and their orders."""
        lines = [
            f"Simulated time: t={system.time}",
            f"System funds: {system.funds}",
            f"Riders: {len(riders)}/{system.max_riders}",
        ]
        if not riders:
            lines.append("No riders recruited yet.")
        for rider in riders:
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id}: position=({rider.x}, {rider.y}) "
                f"state={STATE_NAMES.get(rider.state, rider.state)} "
                f"speed={rider.speed} orders={order_ids} "
                f"special_case={rider.special_case}"
            )
        return "\n".join(lines)

    @staticmethod
    def orders_text(orders):
        """Return a table with details of every order."""
        if not orders:
            return "No orders yet."
        lines = [
            "ID | Start | Restaurant | Customer | Distance | Time taken | "
            "Rider | Status | Efficiency"
        ]
        for order in orders:
            taken = order.time_taken()
            taken_text = str(taken) if taken is not None else "-"
            rider_text = order.rider_id if order.rider_id is not None else "-"
            eff = order.efficiency()
            eff_text = f"{eff:.2f}" if eff is not None else "-"
            lines.append(
                f"#{order.id} | t={order.start_time} | {order.res_pos} | "
                f"{order.cus_pos} | {order.distance} | {taken_text} | "
                f"{rider_text} | {order.status} | {eff_text}"
            )
        return "\n".join(lines)

    @staticmethod
    def riders_text(riders):
        """Return the full status-change log of every rider."""
        if not riders:
            return "No riders recruited yet."
        lines = []
        for rider in riders:
            lines.append(
                f"Rider #{rider.rider_id} (speed {rider.speed}, "
                f"{len(rider.log)} log entries)"
            )
            for entry in rider.log:
                order_part = (
                    f" order=#{entry['order_id']}"
                    if entry["order_id"] is not None
                    else ""
                )
                lines.append(
                    f"  t={entry['time']:>4} {entry['event']:<20}{order_part} "
                    f"pos=({entry['x']}, {entry['y']}) "
                    f"state={STATE_NAMES.get(entry['state'], entry['state'])}"
                )
        return "\n".join(lines)

    def format_order_result(self, result, riders=None):
        """Return the human readable report for a newly accepted order.

        Args:
            result: Dictionary returned by ``OrderManager.submit``.
            riders: Riders to show on the map.

        Returns:
            Multi-line report including the route map.
        """
        state_name = STATE_NAMES.get(result["state"], result["state"])
        lines = [
            f"Order #{result['order_id']} accepted.",
            f"Restaurant grid position: {result['restaurant']}",
            f"Customer grid position:   {result['customer']}",
            "New rider recruited: " + ("yes" if result["new_rider"] else "no"),
            f"Assigned rider: #{result['rider_id']} "
            f"(speed {result['speed']} units/tick, state {state_name})",
            f"Route length: {result['route_length']} units, "
            f"estimated time: {result['eta_ticks']} tick(s)",
            "Route map (rider -> restaurant -> customer):",
            self.render_map(riders=riders, route=result["route"]),
        ]
        return "\n".join(lines)
