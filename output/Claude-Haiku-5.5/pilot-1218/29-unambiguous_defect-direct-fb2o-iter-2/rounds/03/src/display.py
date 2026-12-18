"""Status displays, order/rider reports and the ASCII map renderer."""

from typing import List, Optional, Sequence, Tuple

try:
    from . import globalvar
    from .config import (
        CELL_SIZE,
        CELL_HALF,
        GRID_SIZE,
        LATTICE_STEP,
        STATE_NAMES,
        MAX_RIDERS,
        RIDER_RECRUIT_COST,
    )
    from .path_planner import is_cell_center
    from .system import SystemManager
except ImportError:  # pragma: no cover - executed when run as top-level module
    import globalvar
    from config import (
        CELL_SIZE,
        CELL_HALF,
        GRID_SIZE,
        LATTICE_STEP,
        STATE_NAMES,
        MAX_RIDERS,
        RIDER_RECRUIT_COST,
    )
    from path_planner import is_cell_center
    from system import SystemManager

Point = Tuple[int, int]

EMPTY_SYMBOL = "."
INTERSECTION_SYMBOL = "+"
H_STREET_SYMBOL = "-"
V_STREET_SYMBOL = "|"
RESTAURANT_SYMBOL = "R"
CUSTOMER_SYMBOL = "C"
ROUTE_SYMBOL = "*"


class DisplayManager:
    """Produces textual reports and the ASCII map for the command line.

    The 8x8 cell grid is drawn on a 17x17 character canvas where each character
    represents a 50-unit step, so streets and cell centres are both visible.
    """

    def __init__(self) -> None:
        """Create a display manager bound to the global state."""
        self.system = SystemManager()

    @staticmethod
    def _base_canvas() -> List[List[str]]:
        """Return the canvas with streets and empty cell centres drawn."""
        size = 2 * GRID_SIZE + 1
        canvas: List[List[str]] = []
        for j in range(size):
            row: List[str] = []
            for i in range(size):
                x = i * LATTICE_STEP
                y = j * LATTICE_STEP
                if is_cell_center((x, y)):
                    row.append(EMPTY_SYMBOL)
                elif x % CELL_SIZE == 0 and y % CELL_SIZE == 0:
                    row.append(INTERSECTION_SYMBOL)
                elif y % CELL_SIZE == 0:
                    row.append(H_STREET_SYMBOL)
                else:
                    row.append(V_STREET_SYMBOL)
            canvas.append(row)
        return canvas

    @staticmethod
    def _put(canvas: List[List[str]], point: Sequence[int], symbol: str) -> None:
        """Place ``symbol`` on the canvas at the canvas cell for ``point``."""
        i = int(point[0]) // LATTICE_STEP
        j = int(point[1]) // LATTICE_STEP
        if 0 <= i < len(canvas[0]) and 0 <= j < len(canvas):
            canvas[j][i] = symbol

    def render_map(self, route: Optional[Sequence[Point]] = None) -> str:
        """Render the ASCII map with riders, active orders and an optional route.

        Args:
            route: Optional waypoints to highlight with route symbols.

        Returns:
            Multi-line string containing the map and a legend.
        """
        canvas = self._base_canvas()
        for point in route or []:
            self._put(canvas, point, ROUTE_SYMBOL)
        for order in globalvar.get_value("orders") or []:
            if order.status == "completed":
                continue
            self._put(canvas, order.res_pos, RESTAURANT_SYMBOL)
            self._put(canvas, order.cus_pos, CUSTOMER_SYMBOL)
        for rider in self.system.get_riders():
            self._put(canvas, rider.position, str(rider.rider_id % 10))

        lines = ["     Map (1 char = 50 units; top row y=0, left column x=0)"]
        for j, row in enumerate(canvas):
            lines.append(f"{j * LATTICE_STEP:>4} " + " ".join(row))
        lines.append(
            "Legend: + intersection, - / | street, . cell centre, R restaurant, "
            "C customer, 0-9 rider id (mod 10), * route"
        )
        return "\n".join(lines)

    def status_text(self) -> str:
        """Return the system snapshot: funds, riders and their orders."""
        riders = self.system.get_riders()
        active = [o for o in globalvar.get_value("orders") or [] if o.status != "completed"]
        lines = [
            f"Tick: {self.system.get_tick()}",
            f"System funds: {self.system.get_funds()} "
            f"(recruit cost {RIDER_RECRUIT_COST}, cap {MAX_RIDERS})",
            f"Riders: {len(riders)}   Active orders: {len(active)}",
        ]
        if not riders:
            lines.append("No riders recruited yet.")
        for rider in riders:
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id:<3} state={STATE_NAMES.get(rider.state, '?'):<10} "
                f"pos=({rider.x},{rider.y}) speed={rider.speed} "
                f"orders={len(rider.orders)} {order_ids}"
            )
        return "\n".join(lines)

    def orders_text(self) -> str:
        """Return a table of all orders with timing and distance details."""
        orders = globalvar.get_value("orders") or []
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4} {'start':>6} {'restaurant':>12} {'customer':>12} "
            f"{'distance':>9} {'taken':>6} {'rider':>6} {'status':<12} {'eff':>6}"
        )
        lines = [header, "-" * len(header)]
        for order in orders:
            taken = order.time_taken()
            rider = f"#{order.rider_id}" if order.rider_id is not None else "-"
            lines.append(
                f"{order.id:>4} {order.start_time:>6} "
                f"{str(order.res_pos):>12} {str(order.cus_pos):>12} "
                f"{order.distance:>9} {('-' if taken is None else str(taken)):>6} "
                f"{rider:>6} {order.status:<12} {order.efficiency():>6}"
            )
        return "\n".join(lines)

    def riders_text(self) -> str:
        """Return the chronological status-change log for every rider."""
        riders = self.system.get_riders()
        if not riders:
            return "No riders recruited yet."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} (speed {rider.speed}):")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_text = f"order #{entry['order_id']}" if entry["order_id"] is not None else "-"
                lines.append(
                    f"  [t={entry['time']:>4}] {entry['event']:<22} {order_text:<12} "
                    f"at ({entry['x']},{entry['y']}) state={entry['state']}"
                )
        return "\n".join(lines)
