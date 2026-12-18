"""Status displays and ASCII map visualisation.

Map layout: the 800x800 map is drawn on a 17x17 character canvas where one
character equals 50 units. Street grid lines (multiples of 100) are on even
canvas indices and draw as '#'. Cell centers (50, 150, ... 750) are on odd
indices and draw as '.'.

Symbols: 'R' rider, 'S' restaurant, 'C' customer, '.' empty cell centre,
'#' street, '*' route line.
"""

import constants as C
from order_model import ORDER_COMPLETED
from rider import STATE_NAMES


class DisplayManager:
    """Renders the map, status snapshots, orders and rider logs as text."""

    RIDER_SYMBOL = "R"
    RESTAURANT_SYMBOL = "S"
    CUSTOMER_SYMBOL = "C"
    EMPTY_SYMBOL = "."
    STREET_SYMBOL = "#"
    ROUTE_SYMBOL = "*"

    def __init__(self):
        self.half = C.GRID_CELL // 2
        self.size = 2 * C.GRID_COUNT + 1

    def _cell_of(self, point):
        """Return (row, col) canvas indices for a map point (row 0 = top)."""
        x, y = point
        col = min(max(int(x), 0) // self.half, self.size - 1)
        row = min(max(C.MAP_SIZE - int(y), 0) // self.half, self.size - 1)
        return row, col

    def _segment(self, a, b):
        """Return sample points along an (axis-aligned) segment from a to b."""
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = max(abs(dx), abs(dy))
        if length == 0:
            return [tuple(a)]
        points = []
        for i in range(length // self.half + 1):
            t = min(i * self.half, length)
            points.append((a[0] + dx * t // length, a[1] + dy * t // length))
        points.append(tuple(b))
        return points

    def render_map(self, riders=(), orders=(), route=None):
        """Render the ASCII map.

        Args:
            riders: Rider objects to mark with 'R'.
            orders: Order objects; restaurants 'S' and customers 'C' are
                shown for orders that are not completed.
            route: Optional list of (x, y) points (starting at the rider's
                position) drawn as a connected line with '*'.

        Returns:
            Multi-line string.
        """
        n = self.size
        canvas = [
            [self.STREET_SYMBOL if (r % 2 == 0 or c % 2 == 0)
             else self.EMPTY_SYMBOL for c in range(n)]
            for r in range(n)
        ]
        if route and len(route) > 1:
            for a, b in zip(route, route[1:]):
                for point in self._segment(a, b):
                    row, col = self._cell_of(point)
                    canvas[row][col] = self.ROUTE_SYMBOL
        elif route and len(route) == 1:
            row, col = self._cell_of(route[0])
            canvas[row][col] = self.ROUTE_SYMBOL

        for order in orders:
            if order.status == ORDER_COMPLETED:
                continue
            row, col = self._cell_of(order.restaurant)
            canvas[row][col] = self.RESTAURANT_SYMBOL
            row, col = self._cell_of(order.customer)
            canvas[row][col] = self.CUSTOMER_SYMBOL
        for rider in riders:
            row, col = self._cell_of(rider.position())
            canvas[row][col] = self.RIDER_SYMBOL

        lines = []
        for r, row_cells in enumerate(canvas):
            label = ""
            if r % 2 == 0:
                label = f"{C.MAP_SIZE - r * self.half:>4} "
            else:
                label = "     "
            lines.append(label + " ".join(row_cells))
        lines.append("     x: 0 (left) ... 800 (right); y: 800 (top) ... "
                     "0 (bottom)")
        lines.append("     Legend: R=rider S=restaurant C=customer "
                     ".=cell centre #=street *=route")
        return "\n".join(lines)

    @staticmethod
    def format_status(funds, tick, riders, pending_count=0):
        """Return a status report with funds, clock and every rider.

        Args:
            funds: Current system funds.
            tick: Current simulated time.
            riders: List of Rider objects.
            pending_count: Number of orders waiting for a rider.
        """
        lines = [
            f"Simulated tick : {tick}",
            f"System funds   : {funds}",
            f"Riders         : {len(riders)}",
            f"Pending orders : {pending_count}",
        ]
        for rider in riders:
            order_ids = [o.id for o in rider.orders] or "none"
            lines.append(
                f"  Rider {rider.rider_id:>3}: pos=({rider.x}, {rider.y}) "
                f"state={rider.state_name():<10} orders={order_ids}")
        return "\n".join(lines)

    @staticmethod
    def format_orders(orders):
        """Return a table with the details of every order.

        Args:
            orders: List of Order objects.
        """
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4}  {'Status':<12} {'Start':>6}  "
                  f"{'Restaurant':<12} {'Customer':<12} {'Dist':>6} "
                  f"{'Time':>5}  Rider")
        lines = [header]
        for order in orders:
            rider = "-" if order.rider_id is None else str(order.rider_id)
            taken = "-" if order.time_taken is None else str(order.time_taken)
            lines.append(
                f"{order.id:>4}  {order.status:<12} {order.created_tick:>6}  "
                f"{str(order.restaurant):<12} {str(order.customer):<12} "
                f"{order.distance_travelled:>6} {taken:>5}  {rider}")
        return "\n".join(lines)

    @staticmethod
    def format_rider_log(riders):
        """Return every recorded status change for all riders.

        Args:
            riders: List of Rider objects.
        """
        if not riders:
            return "No riders."
        lines = []
        for rider in riders:
            lines.append(f"Rider {rider.rider_id} ({len(rider.log)} events)")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None \
                    else f"#{entry['order_id']}"
                lines.append(
                    f"  tick {entry['tick']:>5}  {entry['event']:<20} "
                    f"order {order:<6} at ({entry['x']}, {entry['y']})  "
                    f"state={STATE_NAMES.get(entry['state'], '?')}")
        return "\n".join(lines)
