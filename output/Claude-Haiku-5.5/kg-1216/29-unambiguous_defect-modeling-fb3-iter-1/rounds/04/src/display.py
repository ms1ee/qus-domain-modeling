"""Status display and ASCII map visualisation.

The ASCII map is drawn on a 17x17 canvas where each character represents a
50x50 unit area of the 800x800 map. Streets occupy the even grid lines,
cell centers (restaurant and customer locations) fall on the odd positions.

Symbols:
    ``+`` intersection, ``-`` horizontal street, ``|`` vertical street,
    ``M`` restaurant, ``C`` customer, ``*`` route, digit rider (rider ID % 10).
"""

from grid import CELL_SIZE, MAP_SIZE
from rider import STATE_NAMES

STEP = 50
CANVAS_DIM = MAP_SIZE // STEP + 1

DEFAULT_SYMBOLS = {
    "empty": " ",
    "street_h": "-",
    "street_v": "|",
    "intersection": "+",
    "restaurant": "M",
    "customer": "C",
    "route": "*",
}


class DisplayManager:
    """Renders the system status, order and rider tables and the ASCII map.

    Attributes:
        symbol_map (dict[str, str]): Symbols used for map rendering.
    """

    def __init__(self):
        self.symbol_map = dict(DEFAULT_SYMBOLS)

    def _blank_canvas(self):
        """Create the empty map with streets and intersections drawn."""
        sym = self.symbol_map
        canvas = []
        for row in range(CANVAS_DIM):
            y = MAP_SIZE - row * STEP
            line = []
            for col in range(CANVAS_DIM):
                x = col * STEP
                if x % CELL_SIZE == 0 and y % CELL_SIZE == 0:
                    char = sym["intersection"]
                elif y % CELL_SIZE == 0:
                    char = sym["street_h"]
                elif x % CELL_SIZE == 0:
                    char = sym["street_v"]
                else:
                    char = sym["empty"]
                line.append(char)
            canvas.append(line)
        return canvas

    @staticmethod
    def _put(canvas, point, symbol):
        """Place ``symbol`` at the canvas cell nearest to ``point``."""
        x, y = point
        col = (int(x) + STEP // 2) // STEP
        row = (MAP_SIZE - (int(y) + STEP // 2) // STEP * STEP) // STEP
        col = min(max(col, 0), CANVAS_DIM - 1)
        row = min(max(row, 0), CANVAS_DIM - 1)
        canvas[row][col] = symbol

    def _draw_segment(self, canvas, start, end):
        """Draw an axis-aligned route segment with the route symbol."""
        x, y = start
        bx, by = end
        symbol = self.symbol_map["route"]
        self._put(canvas, (x, y), symbol)
        while (x, y) != (bx, by):
            if x != bx:
                x = bx if abs(bx - x) <= STEP else x + (STEP if bx > x else -STEP)
            elif y != by:
                y = by if abs(by - y) <= STEP else y + (STEP if by > y else -STEP)
            self._put(canvas, (x, y), symbol)

    def render_map(self, riders=None, orders=None, route=None):
        """Render the ASCII map.

        Args:
            riders: Riders to display (by ID digit).
            orders: Orders whose restaurant and customer markers are shown
                (completed and rejected orders are skipped).
            route: Optional list of waypoints drawn as a connected line.

        Returns:
            str: Multi-line map text.
        """
        sym = self.symbol_map
        canvas = self._blank_canvas()
        if route and len(route) > 1:
            for start, end in zip(route, route[1:]):
                self._draw_segment(canvas, start, end)
        for order in orders or []:
            if order.status in ("completed", "rejected"):
                continue
            self._put(canvas, order.res_pos, sym["restaurant"])
            self._put(canvas, order.cus_pos, sym["customer"])
        for rider in riders or []:
            self._put(canvas, rider.position, str(rider.rider_id % 10))
        lines = []
        for row, cells in enumerate(canvas):
            y = MAP_SIZE - row * STEP
            label = f"{y:>4} " if y % CELL_SIZE == 0 else "     "
            lines.append(label + "".join(cells))
        axis = "     " + "".join(
            str((col * STEP) // CELL_SIZE) if (col * STEP) % CELL_SIZE == 0 else " "
            for col in range(CANVAS_DIM)
        )
        lines.append(axis)
        return "\n".join(lines)

    @staticmethod
    def render_legend():
        """Return the map legend text."""
        return ("Legend: + intersection, - / | street, M restaurant, "
                "C customer, * route, 0-9 rider (ID mod 10)")

    @staticmethod
    def render_status(funds, tick, riders, active_orders_count):
        """Render the system snapshot.

        Args:
            funds: Current system funds.
            tick: Current simulated tick.
            riders: List of riders.
            active_orders_count: Number of unfinished orders.

        Returns:
            str: Status text.
        """
        lines = [
            f"Tick: {tick}",
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
            f"Active orders: {active_orders_count}",
        ]
        for rider in riders:
            ids = ", ".join(f"#{o.id}" for o in rider.orders) or "-"
            lines.append(
                f"  Rider #{rider.rider_id:<3} pos=({rider.x:>3},{rider.y:>3}) "
                f"state={STATE_NAMES[rider.state]:<11} speed={rider.speed:<3} "
                f"orders={len(rider.orders)} [{ids}]"
            )
        return "\n".join(lines)

    @staticmethod
    def render_orders(orders):
        """Render the detail table of all orders.

        Args:
            orders: Iterable of Order objects.

        Returns:
            str: Order table text.
        """
        orders = list(orders)
        if not orders:
            return "No orders yet."
        lines = []
        for o in orders:
            taken = o.time_taken if o.time_taken is not None else "-"
            rider = o.rider_id if o.rider_id is not None else "-"
            lines.append(
                f"Order #{o.id}: start_tick={o.start_time} "
                f"restaurant={o.res_pos} customer={o.cus_pos} "
                f"distance={o.distance:.0f} time_taken={taken} "
                f"rider=#{rider} status={o.status}"
            )
        return "\n".join(lines)

    @staticmethod
    def render_rider_logs(riders):
        """Render every recorded status change for all riders.

        Args:
            riders: Iterable of Rider objects.

        Returns:
            str: Event log text.
        """
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            for entry in rider.log:
                order = entry["order_id"] if entry["order_id"] is not None else "-"
                lines.append(
                    f"  [t={entry['time']:>4}] {entry['event']:<22} "
                    f"order=#{order} at ({entry['x']},{entry['y']}) "
                    f"state={STATE_NAMES.get(entry['state'], '?')}"
                )
        return "\n".join(lines) if lines else "No riders yet."
