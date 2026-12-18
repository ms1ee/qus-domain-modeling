"""Status display and ASCII map visualisation.

Map conventions:
    * The 800x800 map is drawn on a 17x17 character canvas, one character
      per 50 units. Grid lines (streets) fall on even rows/columns and are
      drawn as '#'; cell interiors are '.'.
    * 'R' = rider, 'S' = restaurant, 'C' = customer, '*' = planned route.
    * Row 0 is the top of the map (y = 0).
"""

from typing import Iterable, List, Sequence, Tuple

GRID_STEP = 50
CANVAS_SIZE = 800 // GRID_STEP + 1  # 17
STATE_LABELS = {0: "idle", 1: "picking up", 2: "delivering"}

Point = Tuple[int, int]


def _to_cell(value: int) -> int:
    """Convert a map coordinate to a canvas index."""
    return min(max(int(value) // GRID_STEP, 0), CANVAS_SIZE - 1)


class DisplayManager:
    """Renders the simulation status, order list, rider log and map.

    Attributes:
        symbolMap: Mapping from map feature to the character drawn for it.
    """

    def __init__(self) -> None:
        self.symbolMap = {"R": "R", "S": "S", "C": "C", ".": ".", "#": "#", "*": "*"}

    @staticmethod
    def _blank_canvas() -> List[List[str]]:
        """Create an empty canvas containing only the street grid."""
        canvas = []
        for row in range(CANVAS_SIZE):
            line = []
            for col in range(CANVAS_SIZE):
                line.append(self_symbol("#") if (row % 2 == 0 or col % 2 == 0) else self_symbol("."))
            canvas.append(line)
        return canvas

    def _draw(self, canvas: List[List[str]], x: int, y: int, symbol: str) -> None:
        """Place ``symbol`` on the canvas at map position (x, y)."""
        canvas[_to_cell(y)][_to_cell(x)] = self.symbolMap.get(symbol, symbol)

    def render_map(self, riders: Iterable = (), orders: Iterable = (),
                   routes: Iterable[Sequence[Point]] = ()) -> str:
        """Render the ASCII map.

        Args:
            riders: Rider objects to plot with 'R'.
            orders: Order objects whose restaurant ('S') and customer ('C')
                locations are plotted if the order is not completed.
            routes: Polylines (sequences of (x, y) points) drawn with '*'.

        Returns:
            The map as a multi-line string including a legend.
        """
        canvas = self._blank_canvas()
        for route in routes:
            points = list(route)
            for (x0, y0), (x1, y1) in zip(points, points[1:]):
                steps = max(abs(x1 - x0), abs(y1 - y0)) // GRID_STEP
                if steps == 0:
                    self._draw(canvas, x0, y0, "*")
                    continue
                for i in range(steps + 1):
                    t = i / steps
                    px = round(x0 + (x1 - x0) * t)
                    py = round(y0 + (y1 - y0) * t)
                    self._draw(canvas, px, py, "*")
        for order in orders:
            if getattr(order, "status", "") == "completed":
                continue
            self._draw(canvas, order.restaurant_x, order.restaurant_y, "S")
            self._draw(canvas, order.customer_x, order.customer_y, "C")
        for rider in riders:
            self._draw(canvas, rider.x, rider.y, "R")

        lines = ["".join(row) for row in canvas]
        lines.append("")
        lines.append("Legend: R=Rider S=Restaurant C=Customer #=Street .=Empty *=Route")
        lines.append("Each character = 50 units; street grid = 100-unit cells (8x8).")
        return "\n".join(lines)

    def render_status(self, funds: int, tick: int, riders: Sequence, issues: Sequence[str] = ()) -> str:
        """Render a snapshot of funds, riders and their orders."""
        lines = [
            f"System funds : {funds}",
            f"Current tick : {tick}",
            f"Rider count  : {len(riders)}",
        ]
        for rider in riders:
            order_text = ", ".join(str(o.id) for o in rider.orders) or "none"
            lines.append(
                f"  Rider #{rider.rider_id}: {STATE_LABELS.get(rider.state, rider.state)} "
                f"at ({rider.x},{rider.y}) speed={rider.speed} orders=[{order_text}]"
            )
        if issues:
            lines.append("Consistency issues:")
            lines.extend(f"  - {issue}" for issue in issues)
        return "\n".join(lines)

    def render_orders(self, orders: Sequence) -> str:
        """Render a table of all orders."""
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Status':<11} {'Start':>6} {'Restaurant':>12} "
                  f"{'Customer':>12} {'Distance':>9} {'Ticks':>6} {'Rider':>6}")
        lines = [header, "-" * len(header)]
        for o in orders:
            rest = f"({o.restaurant_x},{o.restaurant_y})"
            cust = f"({o.customer_x},{o.customer_y})"
            taken = "-" if o.time_taken is None else str(o.time_taken)
            rider = "-" if o.rider_id is None else str(o.rider_id)
            lines.append(f"{o.id:>4} {o.status:<11} {o.start_time:>6} {rest:>12} "
                         f"{cust:>12} {o.distance:>9.1f} {taken:>6} {rider:>6}")
        return "\n".join(lines)

    def render_riders(self, riders: Sequence) -> str:
        """Render every status-change event for every rider."""
        if not riders:
            return "No riders yet."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} (speed {rider.speed}):")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"  tick {entry['tick']:>5} | {entry['event']:<20} | order {order:>5} | "
                    f"pos ({entry['x']},{entry['y']}) | {STATE_LABELS.get(entry['state'], entry['state'])}"
                )
        return "\n".join(lines)


def self_symbol(symbol: str) -> str:
    """Return the canonical symbol for a map feature (identity helper)."""
    return symbol
