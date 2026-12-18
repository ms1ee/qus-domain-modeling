"""Text rendering: ASCII map, status, order table and rider logs.

The 800x800 city is drawn on a 16x16 character map. Each character covers 50
units, so streets (multiples of 100) fall on even character indices.

Symbols:
    R  rider          S  restaurant       C  customer
    #  street         .  empty space      *  route line
"""

import math

from config import STATE_NAMES, STATE_IDLE
from order_model import COMPLETED

SYMBOL_RIDER = "R"
SYMBOL_RESTAURANT = "S"
SYMBOL_CUSTOMER = "C"
SYMBOL_STREET = "#"
SYMBOL_EMPTY = "."
SYMBOL_ROUTE = "*"


class DisplayManager:
    """Formats simulator state for the command line.

    Attributes:
        map_size: Number of characters per side of the ASCII map (16).
    """

    UNITS_PER_CHAR = 50

    def __init__(self, map_size=16):
        """Create a display manager.

        Args:
            map_size: Number of characters per side of the ASCII map.
        """
        self.map_size = map_size

    def to_index(self, value):
        """Convert a coordinate to a map character index.

        Args:
            value: Coordinate in map units.

        Returns:
            int: Index clamped to the map size.
        """
        index = int(value) // self.UNITS_PER_CHAR
        return max(0, min(index, self.map_size - 1))

    def to_cell(self, x, y):
        """Convert a map point to a (row, column) character position."""
        return self.to_index(y), self.to_index(x)

    def _blank_grid(self):
        """Return a grid with streets and empty spaces."""
        size = self.map_size
        return [
            [SYMBOL_STREET if (r % 2 == 0 or c % 2 == 0) else SYMBOL_EMPTY
             for c in range(size)]
            for r in range(size)
        ]

    def _segment_cells(self, start, end):
        """Yield the (row, column) characters covered by a straight segment.

        Args:
            start: (x, y) start point.
            end: (x, y) end point.

        Yields:
            tuple[int, int]: Character positions along the segment.
        """
        r1, c1 = self.to_cell(*start)
        r2, c2 = self.to_cell(*end)
        if r1 == r2:
            for col in range(min(c1, c2), max(c1, c2) + 1):
                yield r1, col
        elif c1 == c2:
            for row in range(min(r1, r2), max(r1, r2) + 1):
                yield row, c1

    def render_map(self, riders, orders=(), route=None):
        """Render the ASCII map with riders, orders and an optional route.

        Args:
            riders: Iterable of Rider objects.
            orders: Iterable of Order objects; completed ones are hidden.
            route: Optional Route whose segments are drawn with '*'.

        Returns:
            str: Multi-line map text.
        """
        grid = self._blank_grid()
        if route is not None:
            for start, end in route.segments():
                for row, col in self._segment_cells(start, end):
                    if grid[row][col] in (SYMBOL_STREET, SYMBOL_EMPTY):
                        grid[row][col] = SYMBOL_ROUTE
        for order in orders:
            if order.status == COMPLETED:
                continue
            row, col = self.to_cell(order.restaurant_x, order.restaurant_y)
            grid[row][col] = SYMBOL_RESTAURANT
            row, col = self.to_cell(order.customer_x, order.customer_y)
            grid[row][col] = SYMBOL_CUSTOMER
        for rider in riders:
            row, col = self.to_cell(rider.x, rider.y)
            grid[row][col] = SYMBOL_RIDER
        lines = [f"{r * self.UNITS_PER_CHAR:>4} " + " ".join(row)
                 for r, row in enumerate(grid)]
        lines.append("     legend: R=rider S=restaurant C=customer "
                     "#=street .=empty *=route")
        lines.append(f"     1 character = {self.UNITS_PER_CHAR} units; "
                     "row labels are y coordinates")
        return "\n".join(lines)

    def render_start_summary(self, order, rider, new_rider, route, funds):
        """Render the result of an accepted order.

        Args:
            order: The dispatched Order.
            rider: The assigned Rider.
            new_rider: True if a rider was recruited for this order.
            route: Route from the rider's position through restaurant and
                customer.
            funds: Current system funds.

        Returns:
            str: Summary text including the route map.
        """
        total = route.length()
        eta = math.ceil(total / rider.speed) if rider.speed > 0 else None
        lines = [
            f"Order #{order.id} accepted.",
            f"Restaurant grid position: ({order.restaurant_x}, "
            f"{order.restaurant_y})",
            f"Customer grid position: ({order.customer_x}, "
            f"{order.customer_y})",
            f"New rider added: {'yes' if new_rider else 'no'}",
            f"Assigned rider: #{rider.rider_id} (speed {rider.speed} "
            f"units/tick, {STATE_NAMES.get(rider.state, 'unknown')})",
            f"Route length: {total} units; estimated time: {eta} tick(s)",
            f"System funds: {funds}",
            "Route map:",
            self.render_map([rider], [order], route),
        ]
        return "\n".join(lines)

    def render_status(self, system):
        """Render the current system snapshot.

        Args:
            system: SystemManager instance.

        Returns:
            str: Status text.
        """
        riders = system.riders
        lines = [
            f"Simulated time: {system.current_time} tick(s)",
            f"System funds: {system.funds}",
            f"Rider count: {len(riders)}",
        ]
        if not riders:
            lines.append("No riders on duty.")
        for rider in riders:
            active = rider.active_orders()
            order_ids = [o.id for o in active] or "none"
            lines.append(
                f"  Rider #{rider.rider_id}: location ({rider.x}, {rider.y}), "
                f"status {STATE_NAMES.get(rider.state, 'unknown')}, "
                f"active orders {len(active)} {order_ids}, "
                f"total assigned {len(rider.orders)}"
            )
        return "\n".join(lines)

    def render_orders(self, orders):
        """Render a table of all orders.

        Args:
            orders: Iterable of Order objects.

        Returns:
            str: Table text.
        """
        orders = list(orders)
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} "
                  f"{'Customer':>12} {'Distance':>9} {'Taken':>6} "
                  f"{'Rider':>6} {'Status':<12}")
        lines = [header, "-" * len(header)]
        for o in orders:
            rest = f"({o.restaurant_x},{o.restaurant_y})"
            cust = f"({o.customer_x},{o.customer_y})"
            rider = "-" if o.rider_id is None else f"#{o.rider_id}"
            taken = "-" if o.time_taken is None else str(o.time_taken)
            lines.append(
                f"{o.id:>4} {o.start_time:>6} {rest:>12} {cust:>12} "
                f"{o.distance:>9.1f} {taken:>6} {rider:>6} {o.status:<12}"
            )
        return "\n".join(lines)

    def render_riders_log(self, riders):
        """Render the status-change history of every rider.

        Args:
            riders: Iterable of Rider objects.

        Returns:
            str: Log text grouped by rider.
        """
        riders = list(riders)
        if not riders:
            return "No riders on duty."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} "
                         f"(current state: "
                         f"{STATE_NAMES.get(rider.state, 'unknown')})")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else \
                    f"#{entry['order_id']}"
                lines.append(
                    f"  t={entry['time']:<5} {entry['event']:<20} "
                    f"order {order:<6} at ({entry['x']}, {entry['y']}) "
                    f"state {entry['state']}"
                )
        return "\n".join(lines)
