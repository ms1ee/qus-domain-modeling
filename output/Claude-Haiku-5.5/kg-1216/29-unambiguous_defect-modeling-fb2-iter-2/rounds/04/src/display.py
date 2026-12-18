"""Status, order, rider log and ASCII map rendering."""

import grid
from rider import STATE_NAMES


class DisplayManager:
    """Builds text output for the command-line interface.

    The ASCII map uses a 17x17 character canvas: each character represents
    50 units, so intersections (multiples of 100) fall on even rows and
    columns and street segments sit between them.

    Attributes:
        map_symbols: Mapping of semantic names to map characters.
    """

    STEP = 50
    HALF = STEP // 2

    def __init__(self):
        """Create the display manager with the default symbol set."""
        self.map_symbols = {
            "empty": " ",
            "street_h": "-",
            "street_v": "|",
            "intersection": "+",
            "restaurant": "R",
            "customer": "C",
            "route": "*",
            "rider": "0-9",
        }

    def render_map(self, riders, orders, route=None):
        """Render the 8x8 grid map with riders, orders and an optional route.

        Args:
            riders: Iterable of Rider objects to plot.
            orders: Iterable of active Order objects (restaurant and customer).
            route: Optional list of (x, y) waypoints drawn as a line graph.

        Returns:
            The map as a multi-line string.
        """
        size = self._size()
        canvas = self._base_canvas(size)
        if route:
            for a, b in zip(route, route[1:]):
                self._draw_segment(canvas, a, b, self.map_symbols["route"])
        for order in orders:
            self._put(canvas, order.restaurant_pos, self.map_symbols["restaurant"])
            self._put(canvas, order.customer_pos, self.map_symbols["customer"])
        for rider in riders:
            self._put(canvas, rider.position, str(rider.rider_id % 10))

        lines = []
        for row in range(size):
            label = f"{grid.MAP_SIZE - row * self.STEP:>4} " if row % 2 == 0 else "     "
            lines.append(label + "".join(canvas[row]))
        legend = (
            "Legend: + intersection, - |  streets, R restaurant, C customer, "
            "* route, 0-9 rider (id mod 10), blank = block"
        )
        lines.append(legend)
        return "\n".join(lines)

    def render_status(self, system, riders):
        """Render the system snapshot: funds, time and every rider's state.

        Args:
            system: The SystemManager instance.
            riders: Iterable of Rider objects.

        Returns:
            Multi-line status text.
        """
        riders = list(riders)
        lines = [
            f"Simulated time: {system.simulated_time} tick(s)",
            f"System funds: {system.funds}",
            f"Riders: {len(riders)}",
        ]
        if not riders:
            lines.append("No riders on duty yet.")
        for rider in riders:
            order_ids = [order.id for order in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id}: position=({rider.x}, {rider.y}) "
                f"state={rider.state_name} speed={rider.speed} "
                f"orders={len(rider.orders)} {order_ids}"
            )
        return "\n".join(lines)

    @staticmethod
    def render_orders(orders):
        """Render a table of all orders.

        Args:
            orders: Iterable of Order objects.

        Returns:
            Multi-line table text.
        """
        orders = list(orders)
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Dist':>6} {'Taken':>6} {'Rider':>6} {'Status':>10}"
        )
        if not orders:
            return "No orders yet.\n" + header
        lines = [header]
        for order in orders:
            restaurant = f"({order.restaurant_x},{order.restaurant_y})"
            customer = f"({order.customer_x},{order.customer_y})"
            taken = "-" if order.time_taken is None else str(order.time_taken)
            rider = "-" if order.rider_id is None else f"#{order.rider_id}"
            lines.append(
                f"{order.id:>4} {order.start_time:>6} {restaurant:>12} "
                f"{customer:>12} {order.distance:>6} {taken:>6} "
                f"{rider:>6} {order.status:>10}"
            )
        return "\n".join(lines)

    @staticmethod
    def render_rider_logs(riders):
        """Render every recorded status change of every rider.

        Args:
            riders: Iterable of Rider objects.

        Returns:
            Multi-line log text ordered by rider and time.
        """
        lines = []
        for rider in riders:
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else str(entry["order_id"])
                state = STATE_NAMES.get(entry["state"], "unknown")
                lines.append(
                    f"[t={entry['time']:>5}] Rider #{entry['rider_id']:<3} "
                    f"{entry['event']:<22} order={order:<5} "
                    f"pos=({entry['x']},{entry['y']}) state={state}"
                )
        if not lines:
            return "No rider events recorded yet."
        return "\n".join(lines)

    @staticmethod
    def _size():
        """Return the number of canvas characters per side."""
        return grid.MAP_SIZE // DisplayManager.STEP + 1

    def _base_canvas(self, size):
        """Create the blank canvas with intersections and streets drawn."""
        symbols = self.map_symbols
        canvas = []
        for row in range(size):
            line = []
            for col in range(size):
                if row % 2 == 0 and col % 2 == 0:
                    line.append(symbols["intersection"])
                elif row % 2 == 0:
                    line.append(symbols["street_h"])
                elif col % 2 == 0:
                    line.append(symbols["street_v"])
                else:
                    line.append(symbols["empty"])
            canvas.append(line)
        return canvas

    def _cell(self, x, y):
        """Map a map coordinate to a (row, col) canvas index."""
        size = self._size()
        col = min(max((x + self.HALF) // self.STEP, 0), size - 1)
        row = min(max((grid.MAP_SIZE - y + self.HALF) // self.STEP, 0), size - 1)
        return row, col

    def _put(self, canvas, point, symbol):
        """Place a symbol at the canvas cell for ``point``."""
        row, col = self._cell(point[0], point[1])
        canvas[row][col] = symbol

    def _draw_segment(self, canvas, a, b, symbol):
        """Draw an axis-aligned line segment between two waypoints."""
        (ax, ay), (bx, by) = a, b
        if ax == bx:
            points = [(ax, v) for v in self._sample(min(ay, by), max(ay, by))]
        else:
            points = [(v, ay) for v in self._sample(min(ax, bx), max(ax, bx))]
        for point in points:
            self._put(canvas, point, symbol)

    def _sample(self, low, high):
        """Return sample coordinates from low to high inclusive."""
        values = list(range(low, high + 1, self.HALF))
        if not values or values[-1] != high:
            values.append(high)
        return values
