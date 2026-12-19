"""Text-based status displays and ASCII map rendering."""

from typing import Iterable, List, Optional, Sequence, Tuple

from path_planner import CELL_SIZE, LATTICE_STEP, MAP_SIZE
from rider import STATE_NAMES

SYMBOL_RIDER = "R"
SYMBOL_RESTAURANT = "S"
SYMBOL_CUSTOMER = "C"
SYMBOL_EMPTY = "."
SYMBOL_STREET = "#"
SYMBOL_ROUTE = "*"


def cell_label(point: Sequence[int]) -> str:
    """Return the grid cell label ``(col,row)`` for a coordinate."""
    return f"({point[0] // CELL_SIZE},{point[1] // CELL_SIZE})"


class DisplayManager:
    """Formats system status, order and rider information and draws the map."""

    def __init__(self, map_size: int = MAP_SIZE, step: int = LATTICE_STEP) -> None:
        """Create a display manager for a square map of ``map_size`` units."""
        self.map_size = map_size
        self.step = step

    # ------------------------------------------------------------------ #
    # Map
    # ------------------------------------------------------------------ #
    def legend(self) -> str:
        """Return the map legend."""
        return (
            "Legend: R rider  S restaurant  C customer  "
            "# street  . cell interior  * route"
        )

    def render_map(
        self,
        riders: Iterable = (),
        orders: Iterable = (),
        routes: Iterable[Sequence[Tuple[int, int]]] = (),
    ) -> str:
        """Render the ASCII map.

        The canvas is built on the 50-unit lattice: streets are the lattice
        lines at multiples of 100 (drawn '#'), cell centres are '.', and
        riders, restaurants, customers and routes are overlaid.

        Args:
            riders: Riders to draw as 'R'.
            orders: Orders whose restaurant ('S') and customer ('C') are drawn.
            routes: Lists of lattice points drawn as connected '*' segments.

        Returns:
            Multi-line string.
        """
        n = self.map_size // self.step + 1
        canvas = [
            [
                SYMBOL_STREET
                if (c * self.step) % CELL_SIZE == 0 or (r * self.step) % CELL_SIZE == 0
                else SYMBOL_EMPTY
                for c in range(n)
            ]
            for r in range(n)
        ]
        for route in routes:
            for point in route:
                self._place(canvas, point, SYMBOL_ROUTE, only_over=(SYMBOL_STREET, SYMBOL_EMPTY))
        for order in orders:
            self._place(canvas, order.res_pos, SYMBOL_RESTAURANT, only_over=None, keep=(SYMBOL_RIDER,))
            self._place(canvas, order.cus_pos, SYMBOL_CUSTOMER, only_over=None, keep=(SYMBOL_RIDER,))
        for rider in riders:
            self._place(canvas, rider.position, SYMBOL_RIDER, only_over=None)

        lines = []
        for r, row in enumerate(canvas):
            lines.append(f"{r * self.step:>4} | " + " ".join(row))
        lines.append("     " + "-" * (2 * n - 1))
        lines.append("x: 0 (left) .. 800 (right); y: 0 (top) .. 800 (bottom)")
        lines.append(self.legend())
        return "\n".join(lines)

    def _place(
        self,
        canvas: List[List[str]],
        point: Sequence[int],
        symbol: str,
        only_over: Optional[Tuple[str, ...]] = None,
        keep: Tuple[str, ...] = (),
    ) -> None:
        """Place ``symbol`` at a lattice point of ``canvas``.

        Args:
            only_over: If given, only overwrite these existing symbols.
            keep: Existing symbols that must not be overwritten.
        """
        col = point[0] // self.step
        row = point[1] // self.step
        if not (0 <= row < len(canvas) and 0 <= col < len(canvas[0])):
            return
        current = canvas[row][col]
        if current in keep:
            return
        if only_over is not None and current not in only_over:
            return
        canvas[row][col] = symbol

    # ------------------------------------------------------------------ #
    # Text reports
    # ------------------------------------------------------------------ #
    def format_status(self, funds: int, riders: Sequence, problems: Sequence[str] = ()) -> str:
        """Return the system status snapshot text."""
        lines = [
            "=== System status ===",
            f"Funds: {funds}",
            f"Riders: {len(riders)}",
        ]
        for rider in riders:
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id}: position ({rider.x},{rider.y}) "
                f"state={rider.state_name} speed={rider.speed} "
                f"orders={order_ids if order_ids else 'none'}"
            )
        if problems:
            lines.append("Consistency issues:")
            lines.extend(f"  - {p}" for p in problems)
        else:
            lines.append("Consistency check: OK")
        return "\n".join(lines)

    def format_orders(self, orders: Sequence) -> str:
        """Return a table of all orders."""
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4}  {'Status':<12} {'Start':>6} {'Restaurant':<22} "
            f"{'Customer':<22} {'Dist':>6} {'Time':>6} {'Rider':>6}"
        )
        lines = ["=== Orders ===", header, "-" * len(header)]
        for o in orders:
            restaurant = f"{o.raw_restaurant} cell{cell_label(o.res_pos)}"
            customer = f"{o.raw_customer} cell{cell_label(o.cus_pos)}"
            time_taken = "-" if o.time_taken is None else str(o.time_taken)
            rider = "-" if o.rider_id is None else f"#{o.rider_id}"
            lines.append(
                f"{o.id:>4}  {o.status:<12} {o.start_time:>6} {restaurant:<22} "
                f"{customer:<22} {o.distance:>6} {time_taken:>6} {rider:>6}"
            )
        return "\n".join(lines)

    def format_rider_log(self, riders: Sequence) -> str:
        """Return the status-change log for every rider."""
        if not riders:
            return "No riders recruited yet."
        lines = ["=== Rider status log ==="]
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} (speed {rider.speed}):")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"  tick {entry['tick']:>5} | {entry['event']:<20} | "
                    f"order {order:<5} | at ({entry['x']},{entry['y']})"
                )
        return "\n".join(lines)

    def format_route_summary(self, order, rider) -> str:
        """Return a summary of the route taken for ``order``."""
        time_taken = "-" if order.time_taken is None else order.time_taken
        return (
            f"Route for order #{order.id}: rider #{rider.rider_id}, "
            f"speed {rider.speed} units/tick, time {time_taken} ticks, "
            f"distance {order.distance} units, "
            f"efficiency {order.efficiency} units/tick, "
            f"status {order.status}"
        )

    def state_name(self, state: int) -> str:
        """Return the human readable name for a rider state."""
        return STATE_NAMES.get(state, "unknown")
