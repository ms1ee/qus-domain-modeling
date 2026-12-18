"""Status display and ASCII map visualisation."""

import config
from path_planner import PathPlanner


class DisplayManager:
    """Formats system status, order tables, rider logs and the ASCII map.

    Map legend:
        '+'  street crossing      '-' horizontal street
        '|'  vertical street      '.' empty block space
        'M'  restaurant           'C' customer
        '*'  planned route        '0'-'9' riders (last digit of rider id)
    """

    SYMBOL_CROSSING = "+"
    SYMBOL_H_STREET = "-"
    SYMBOL_V_STREET = "|"
    SYMBOL_EMPTY = "."
    SYMBOL_RESTAURANT = "M"
    SYMBOL_CUSTOMER = "C"
    SYMBOL_ROUTE = "*"

    def __init__(self):
        """Create a display with a map resolution of DISPLAY_UNIT units."""
        self.unit = config.DISPLAY_UNIT
        self.size = config.MAP_SIZE // self.unit + 1

    def _index(self, value):
        """Convert a map coordinate to a canvas index."""
        index = round(value / self.unit)
        return max(0, min(self.size - 1, index))

    def render_map(self, riders=(), orders=(), route=None):
        """Render the 8x8 street grid with riders, orders and an optional route.

        Args:
            riders: Iterable of Rider objects to display.
            orders: Iterable of Order objects; restaurants and customers of
                active orders are shown.
            route: Optional list of (x, y) points drawn as '*'.

        Returns:
            Multi-line string containing the map and the legend.
        """
        n = self.size
        canvas = []
        for r in range(n):
            row = []
            for c in range(n):
                if r % 2 == 0 and c % 2 == 0:
                    row.append(self.SYMBOL_CROSSING)
                elif r % 2 == 0:
                    row.append(self.SYMBOL_H_STREET)
                elif c % 2 == 0:
                    row.append(self.SYMBOL_V_STREET)
                else:
                    row.append(self.SYMBOL_EMPTY)
            canvas.append(row)

        if route:
            for x, y in route:
                canvas[self._index(y)][self._index(x)] = self.SYMBOL_ROUTE

        for order in orders:
            if order.status == "completed":
                continue
            rx, ry = order.res_pos
            cx, cy = order.cus_pos
            canvas[self._index(ry)][self._index(rx)] = self.SYMBOL_RESTAURANT
            canvas[self._index(cy)][self._index(cx)] = self.SYMBOL_CUSTOMER

        for rider in riders:
            canvas[self._index(rider.y)][self._index(rider.x)] = \
                str(rider.rider_id % 10)

        lines = []
        for r in reversed(range(n)):
            label = f"{r * self.unit:>4} "
            lines.append(label + " ".join(canvas[r]))
        x_axis = "     " + " ".join(
            str((c * self.unit) // 100 % 10) if c % 2 == 0 else " "
            for c in range(n))
        lines.append(x_axis)
        lines.append("  x: 0..800 (1 char = 50 units; streets every 100 units)")
        lines.append("  Legend: + crossing  - | streets  . block  M restaurant  "
                     "C customer  * route  0-9 riders")
        return "\n".join(lines)

    def render_status(self, funds, time, riders):
        """Render a snapshot of system funds and every rider.

        Args:
            funds: Current system fund balance.
            time: Current simulated tick.
            riders: List of Rider objects.

        Returns:
            Multi-line status string.
        """
        lines = [
            f"Time: tick {time}",
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
        ]
        if not riders:
            lines.append("  (no riders recruited yet)")
        for rider in riders:
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id}: position=({rider.x}, {rider.y}) "
                f"status={rider.state_name} speed={rider.speed} "
                f"orders={len(rider.orders)} {order_ids}")
        return "\n".join(lines)

    def render_orders(self, orders):
        """Render a table of all orders.

        Args:
            orders: Iterable of Order objects.

        Returns:
            Multi-line table string.
        """
        orders = list(orders)
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} "
                  f"{'Customer':>12} {'Dist':>5} {'Taken':>6} "
                  f"{'Rider':>6} {'Status':<12}")
        lines = [header, "-" * len(header)]
        for o in orders:
            taken = o.time_taken if o.time_taken is not None else "-"
            rider = o.rider_id if o.rider_id is not None else "-"
            lines.append(
                f"{o.id:>4} {o.created_at:>6} "
                f"{str(o.res_pos):>12} {str(o.cus_pos):>12} "
                f"{o.distance:>5} {str(taken):>6} "
                f"{str(rider):>6} {o.status:<12}")
        return "\n".join(lines)

    def render_rider_log(self, riders):
        """Render every recorded status change of every rider.

        Args:
            riders: Iterable of Rider objects.

        Returns:
            Multi-line log string sorted by tick.
        """
        entries = []
        for rider in riders:
            entries.extend(rider.log)
        if not entries:
            return "No rider events recorded."
        entries.sort(key=lambda e: (e["time"], e["rider_id"]))
        lines = []
        for e in entries:
            order = e["order_id"] if e["order_id"] is not None else "-"
            state = {0: "idle", 1: "picking up", 2: "delivering"}.get(
                e["state"], "?")
            lines.append(
                f"t={e['time']:>4} Rider#{e['rider_id']:<3} "
                f"{e['event']:<22} order={order:<4} "
                f"at ({e['x']}, {e['y']}) state={state}")
        return "\n".join(lines)

    def render_route_summary(self, rider, route, speed):
        """Describe the planned route with speed and estimated time.

        Args:
            rider: The assigned Rider.
            route: List of (x, y) route points.
            speed: Rider speed in units per tick.

        Returns:
            Summary string.
        """
        distance = max(0, len(route) - 1)
        ticks = -(-distance // speed) if speed > 0 else 0
        return (f"Route for Rider #{rider.rider_id}: distance={distance} units, "
                f"speed={speed} units/tick, estimated time={ticks} ticks")

    @staticmethod
    def planned_route(start, restaurant, customer):
        """Return the full route start -> restaurant -> customer.

        Args:
            start: Rider's (x, y) position.
            restaurant: Restaurant (x, y).
            customer: Customer (x, y).

        Returns:
            List of (x, y) points.
        """
        first = PathPlanner.plan_route(start, restaurant)
        second = PathPlanner.plan_route(restaurant, customer)
        return first + second[1:]
