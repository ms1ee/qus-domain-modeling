"""Display manager: ASCII map rendering and text reports."""

from typing import Iterable, List, Optional, Sequence, Tuple

from grid import CELL_SIZE, GRID_DIM, MAP_SIZE
from order_model import STATUS_COMPLETED, STATUS_REJECTED

STATE_NAMES = {0: "idle", 1: "picking up", 2: "delivering"}

STEP = 50
CANVAS = MAP_SIZE // STEP + 1


class DisplayManager:
    """Renders the map and formats status, order and log reports.

    Attributes:
        symbol_map: Mapping from element names to the characters used on the map.
    """

    def __init__(self) -> None:
        """Create the display manager with the default symbol set."""
        self.symbol_map = {
            "empty": " ",
            "street_h": "-",
            "street_v": "|",
            "intersection": "+",
            "restaurant": "R",
            "customer": "C",
            "route": "*",
            "rider": "1",
        }

    @staticmethod
    def _col(x: int) -> int:
        """Map an x coordinate to a canvas column index."""
        return min(CANVAS - 1, max(0, int(x / STEP + 0.5)))

    @staticmethod
    def _row(y: int) -> int:
        """Map a y coordinate to a canvas row index (y=800 is the top row)."""
        return (CANVAS - 1) - min(CANVAS - 1, max(0, int(y / STEP + 0.5)))

    @staticmethod
    def _rider_symbol(rider_id: int) -> str:
        """Return the map symbol for a rider: digits 1-9, then letters A-Z."""
        if rider_id < 10:
            return str(rider_id)
        if rider_id < 36:
            return chr(ord("A") + rider_id - 10)
        return "#"

    def render_map(
        self,
        riders: Iterable,
        orders: Iterable,
        route_points: Optional[Sequence[Tuple[int, int]]] = None,
    ) -> str:
        """Render the 8x8 grid map as ASCII text.

        Streets are drawn as lines between the 9x9 intersections. Restaurants
        are marked R, customers C, route points *, and riders by their ID.

        Args:
            riders: Riders to draw.
            orders: Orders whose restaurant and customer should be drawn.
                Completed and rejected orders are skipped.
            route_points: Optional route to highlight with '*'.

        Returns:
            The multi-line map string.
        """
        canvas = [[" "] * CANVAS for _ in range(CANVAS)]
        for k in range(GRID_DIM + 1):
            row = self._row(k * CELL_SIZE)
            for c in range(CANVAS):
                canvas[row][c] = "+" if c % 2 == 0 else "-"
            col = self._col(k * CELL_SIZE)
            for r in range(CANVAS):
                canvas[r][col] = "+" if r % 2 == 0 else "|"

        for x, y in route_points or []:
            row, col = self._row(y), self._col(x)
            if canvas[row][col] not in ("R", "C"):
                canvas[row][col] = "*"

        for order in orders:
            if order.status in (STATUS_COMPLETED, STATUS_REJECTED):
                continue
            rx, ry = order.restaurant
            cx, cy = order.customer
            canvas[self._row(ry)][self._col(rx)] = "R"
            canvas[self._row(cy)][self._col(cx)] = "C"

        for rider in riders:
            canvas[self._row(rider.y)][self._col(rider.x)] = self._rider_symbol(rider.rider_id)

        header = [" "] * 42
        for k in range(GRID_DIM + 1):
            label = str(k * CELL_SIZE)
            start = 5 + 4 * k
            for i, ch in enumerate(label):
                header[start + i] = ch
        lines = ["".join(header).rstrip()]
        for r in range(CANVAS):
            y = (CANVAS - 1 - r) * STEP
            label = f"{y:>4} " if y % CELL_SIZE == 0 else " " * 5
            lines.append(label + " ".join(canvas[r]))
        lines.append(
            "Legend: + intersection  - | street  R restaurant  C customer  "
            "* route  1-9/A-Z rider"
        )
        return "\n".join(lines)

    def format_status(self, funds: int, tick: int, riders: List) -> str:
        """Format a snapshot of funds, tick and every rider.

        Args:
            funds: Current system funds.
            tick: Current simulation tick.
            riders: All riders.

        Returns:
            Multi-line status text.
        """
        lines = [
            f"Tick: {tick}",
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
        ]
        for rider in riders:
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider {rider.rider_id:>2} at ({rider.x:>3},{rider.y:>3}) "
                f"state={STATE_NAMES.get(rider.state, rider.state):<11} "
                f"speed={rider.speed} orders={len(rider.orders)} {order_ids}"
            )
        return "\n".join(lines)

    def format_orders(self, orders: List) -> str:
        """Format a table of orders.

        Args:
            orders: Orders to display.

        Returns:
            Multi-line table text.
        """
        if not orders:
            return "No orders yet."
        lines = [
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Distance':>9} {'Taken':>6} {'Rider':>6} {'Status':<12}"
        ]
        for o in orders:
            rider = "-" if o.rider_id is None else str(o.rider_id)
            lines.append(
                f"{o.id:>4} {o.start_time:>6} {str(o.restaurant):>12} "
                f"{str(o.customer):>12} {o.distance:>9.1f} {o.time_taken:>6} "
                f"{rider:>6} {o.status:<12}"
            )
        return "\n".join(lines)

    def format_rider_log(self, riders: List) -> str:
        """Format the status change history of every rider.

        Args:
            riders: Riders whose logs should be displayed.

        Returns:
            Multi-line log text.
        """
        if not riders:
            return "No riders have been recruited."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider {rider.rider_id}:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else str(entry["order_id"])
                state = STATE_NAMES.get(entry["state"], entry["state"])
                lines.append(
                    f"  tick={entry['tick']:>5} event={entry['event']:<20} "
                    f"order={order:>4} pos=({entry['x']},{entry['y']}) state={state}"
                )
        return "\n".join(lines)
