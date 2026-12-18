"""Status text formatting and ASCII map rendering."""

from order_model import Order
from rider import STATE_NAMES

MAP_SIZE = 800
STEP = 50
CELLS = MAP_SIZE // STEP
SIZE = CELLS + 1
STREET_LINE = 100


def _index(value):
    """Map a coordinate in 0-800 to a character index (50 units per char)."""
    return max(0, min(CELLS, int(value / STEP + 0.5)))


def _row_of(y):
    """Return the map row for a y coordinate (y=800 at the top)."""
    return _index(MAP_SIZE - y)


class DisplayManager:
    """Builds status summaries, order/rider listings and the ASCII map."""

    SYMBOL_RIDER = "R"
    SYMBOL_RESTAURANT = "S"
    SYMBOL_CUSTOMER = "C"
    SYMBOL_EMPTY = "."
    SYMBOL_STREET = "#"
    SYMBOL_ROUTE = "*"

    def render_map(self, riders=(), orders=(), route=None):
        """Render the 800x800 map as a 17x17 ASCII grid.

        Streets (grid lines at multiples of 100) are shown as '#', cell centers
        as '.'. Route points are drawn as '*'. Active order restaurants 'S' and
        customers 'C' and riders 'R' are overlaid, in that priority.

        Args:
            riders: Iterable of Rider objects.
            orders: Iterable of Order objects to mark (completed ones are skipped).
            route: Optional list of (x, y) points to draw.

        Returns:
            Multi-line string containing the map and legend.
        """
        grid = []
        for row in range(SIZE):
            y = MAP_SIZE - row * STEP
            line = []
            for col in range(SIZE):
                x = col * STEP
                on_street = x % STREET_LINE == 0 or y % STREET_LINE == 0
                line.append(self.SYMBOL_STREET if on_street else self.SYMBOL_EMPTY)
            grid.append(line)

        if route:
            for x, y in route:
                grid[_row_of(y)][_index(x)] = self.SYMBOL_ROUTE

        for order in orders:
            if order.status == Order.COMPLETED:
                continue
            rx, ry = order.res_pos
            cx, cy = order.cus_pos
            grid[_row_of(ry)][_index(rx)] = self.SYMBOL_RESTAURANT
            grid[_row_of(cy)][_index(cx)] = self.SYMBOL_CUSTOMER

        for rider in riders:
            grid[_row_of(rider.y)][_index(rider.x)] = self.SYMBOL_RIDER

        lines = []
        for row in range(SIZE):
            y = MAP_SIZE - row * STEP
            lines.append(f"{y:>4} " + " ".join(grid[row]))
        lines.append("     " + " ".join(str((col * STEP) // 100) if col % 2 == 0 else " "
                                       for col in range(SIZE)).rstrip())
        lines.append("Legend: R rider, S restaurant, C customer, # street, "
                     ". empty, * route (x=0 left, y=800 top, 50 units/char)")
        return "\n".join(lines)

    def format_status(self, funds, riders):
        """Return a snapshot of funds and every rider's status.

        Args:
            funds: Current system funds.
            riders: Iterable of Rider objects.

        Returns:
            Multi-line status string.
        """
        riders = list(riders)
        lines = [f"System funds: {funds}", f"Riders: {len(riders)}"]
        if not riders:
            lines.append("  (no riders)")
        for rider in riders:
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id}: position=({rider.x}, {rider.y}) "
                f"status={STATE_NAMES.get(rider.state, 'unknown')} "
                f"orders={len(rider.orders)} {order_ids}"
            )
        return "\n".join(lines)

    def format_orders(self, orders):
        """Return a table-like listing of every order.

        Args:
            orders: Iterable of Order objects.

        Returns:
            Multi-line string.
        """
        orders = list(orders)
        if not orders:
            return "No orders yet."
        lines = []
        for order in orders:
            duration = order.duration()
            taken = "in progress" if duration is None else f"{duration} tick(s)"
            rider = f"#{order.rider_id}" if order.rider_id is not None else "unassigned"
            lines.append(
                f"Order #{order.id} [{order.status}] start=tick {order.start_time} "
                f"restaurant={order.res_pos} customer={order.cus_pos} "
                f"distance={order.distance} time={taken} rider={rider}"
            )
        return "\n".join(lines)

    def format_rider_logs(self, riders):
        """Return every recorded status change for all riders.

        Args:
            riders: Iterable of Rider objects.

        Returns:
            Multi-line string grouped by rider.
        """
        riders = list(riders)
        if not riders:
            return "No riders."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = entry["order_id"] if entry["order_id"] is not None else "-"
                lines.append(
                    f"  t={entry['time']} {entry['event']} order={order} "
                    f"at ({entry['x']}, {entry['y']}) state={entry['state']}"
                )
        return "\n".join(lines)
