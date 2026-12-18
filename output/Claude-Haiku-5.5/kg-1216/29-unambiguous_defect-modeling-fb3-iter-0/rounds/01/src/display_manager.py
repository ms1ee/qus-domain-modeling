"""Status display and ASCII map rendering."""

from grid import CELL_SIZE, MAP_SIZE, STEP, is_road
from order_model import STATUS_REJECTED  # noqa: F401  (documented status reference)

DEFAULT_SYMBOLS = {
    "empty": " ",
    "street_h": "-",
    "street_v": "|",
    "intersection": "+",
    "restaurant": "R",
    "customer": "C",
    "rider": "O",
    "route": "*",
}

LEGEND = (
    "Legend: + intersection, -/| street, R restaurant, C customer, "
    "O rider, * planned route"
)


class DisplayManager:
    """Renders the simulation state as text.

    Attributes:
        symbol_map: Mapping from element name to display character.
    """

    def __init__(self, symbol_map=None):
        """Create a display manager.

        Args:
            symbol_map: Optional overrides for :data:`DEFAULT_SYMBOLS`.
        """
        self.symbol_map = dict(DEFAULT_SYMBOLS)
        if symbol_map:
            self.symbol_map.update(symbol_map)

    def render_map(self, riders=(), orders=(), route=None):
        """Render the 8x8 grid map with riders, orders and an optional route.

        Each character represents a point on the 50-unit lattice, so the
        17x17 canvas shows streets, cell-centre locations and riders.

        Args:
            riders: Riders to plot.
            orders: Orders whose restaurant and customer points are plotted
                (only active orders are shown).
            route: Optional list of ``(x, y)`` waypoints drawn as a connected
                line.

        Returns:
            Multi-line string containing the map.
        """
        size = MAP_SIZE // STEP + 1
        sym = self.symbol_map
        canvas = [[sym["empty"]] * size for _ in range(size)]

        for row in range(size):
            y = MAP_SIZE - row * STEP
            for col in range(size):
                x = col * STEP
                if not is_road(x, y):
                    continue
                if x % CELL_SIZE == 0 and y % CELL_SIZE == 0:
                    canvas[row][col] = sym["intersection"]
                elif y % CELL_SIZE == 0:
                    canvas[row][col] = sym["street_h"]
                else:
                    canvas[row][col] = sym["street_v"]

        def put(point, char):
            col = int(round(point[0] / STEP))
            row = int(round((MAP_SIZE - point[1]) / STEP))
            if 0 <= row < size and 0 <= col < size:
                canvas[row][col] = char

        for point in route or []:
            put(point, sym["route"])
        for order in orders:
            if order.status in ("completed", STATUS_REJECTED):
                continue
            put(order.res_pos, sym["restaurant"])
            put(order.cus_pos, sym["customer"])
        for current_rider in riders:
            put(current_rider.position, sym["rider"])

        lines = ["    " + "".join(str(col) if col * STEP % CELL_SIZE == 0 else " "
                                   for col in range(size))]
        for row in range(size):
            y = MAP_SIZE - row * STEP
            label = f"{y // CELL_SIZE:>2}" if y % CELL_SIZE == 0 else "  "
            lines.append(f"{label}  " + "".join(canvas[row]))
        lines.append("")
        lines.append(LEGEND)
        return "\n".join(lines)
