"""Status text formatting and ASCII map rendering."""

from typing import Any, Iterable, List, Optional, Sequence, Tuple

from path_planner import LATTICE_STEP, MAP_SIZE, is_intersection, is_street, snap_to_lattice
from rider import STATE_NAMES

Point = Tuple[int, int]


class DisplayManager:
    """Renders the simulation state for the command line.

    Attributes:
        symbol_map: Mapping from element name to display character.
    """

    def __init__(self) -> None:
        """Create the display manager with the default symbol mapping."""
        self.symbol_map = {
            "empty": " ",
            "street": ".",
            "intersection": "+",
            "restaurant": "M",
            "customer": "C",
            "rider": "R",
            "route": "*",
        }

    def render_map(self, riders: Iterable[Any] = (), orders: Iterable[Any] = (),
                   route: Optional[Sequence[Point]] = None) -> str:
        """Render the 8x8 grid as an ASCII map.

        The canvas has one character per 50 units (17x17 points). Streets are
        drawn as lines, restaurants as ``M``, customers as ``C``, riders as
        ``R``, and an optional route as connected ``*`` segments.

        Args:
            riders: Riders to mark on the map.
            orders: Active orders whose restaurant/customer are marked.
            route: Optional list of route points to draw.

        Returns:
            Multi-line string containing the map.
        """
        size = MAP_SIZE // LATTICE_STEP + 1
        canvas: List[List[str]] = []
        for row in range(size):
            line = []
            for col in range(size):
                point = (col * LATTICE_STEP, row * LATTICE_STEP)
                if is_intersection(point):
                    line.append(self.symbol_map["intersection"])
                elif is_street(point):
                    line.append(self.symbol_map["street"])
                else:
                    line.append(self.symbol_map["empty"])
            canvas.append(line)

        def put(point: Sequence[int], symbol: str) -> None:
            """Place a symbol on the canvas at the lattice point nearest ``point``."""
            lattice = snap_to_lattice(point)
            col = lattice[0] // LATTICE_STEP
            row = lattice[1] // LATTICE_STEP
            if 0 <= row < size and 0 <= col < size:
                canvas[row][col] = symbol

        for order in orders:
            if order.status == "completed":
                continue
            put(order.restaurant_pos, self.symbol_map["restaurant"])
            put(order.customer_pos, self.symbol_map["customer"])
        if route:
            for point in route:
                put(point, self.symbol_map["route"])
        for rider in riders:
            put((rider.x, rider.y), self.symbol_map["rider"])

        lines = []
        for row in range(size):
            label = f"{row * LATTICE_STEP:>4} "
            lines.append(label + " ".join(canvas[row]))
        footer = "     x: 0 .. 800 (left to right), y: 0 .. 800 (top to bottom)"
        legend = ("     Legend: R=rider M=restaurant C=customer "
                  "+=intersection .=street *=route (1 char = 50 units)")
        return "\n".join(lines + [footer, legend])

    def format_status(self, funds: int, tick: int, riders: Sequence[Any],
                      max_riders: int) -> str:
        """Format the system snapshot shown by the ``status`` command.

        Args:
            funds: Current system balance.
            tick: Current simulation tick.
            riders: All riders.
            max_riders: Maximum rider capacity.

        Returns:
            Multi-line status text.
        """
        lines = [
            f"Tick: {tick}",
            f"System funds: {funds}",
            f"Riders: {len(riders)}/{max_riders}",
        ]
        for rider in riders:
            order_ids = ", ".join(str(o.id) for o in rider.orders) or "-"
            lines.append(
                f"  Rider {rider.rider_id}: position=({rider.x}, {rider.y}) "
                f"status={STATE_NAMES.get(rider.state, 'unknown')} "
                f"speed={rider.speed} orders={len(rider.orders)} [{order_ids}]"
            )
        if not riders:
            lines.append("  No riders on duty.")
        return "\n".join(lines)

    def format_orders(self, orders: Sequence[Any]) -> str:
        """Format a table of orders.

        Args:
            orders: Orders to display.

        Returns:
            Multi-line table text.
        """
        if not orders:
            return "No orders yet."
        header = (f"{'ID':<5}{'Start':<8}{'Restaurant':<14}{'Customer':<14}"
                  f"{'Distance':<10}{'Time':<7}{'Rider':<7}{'Status':<12}")
        lines = [header, "-" * len(header)]
        for o in orders:
            time_text = "-" if o.time_taken is None else str(o.time_taken)
            rider_text = "-" if o.rider_id is None else str(o.rider_id)
            lines.append(
                f"{o.id:<5}{o.start_time:<8}{str(o.restaurant_pos):<14}"
                f"{str(o.customer_pos):<14}{o.distance:<10}{time_text:<7}"
                f"{rider_text:<7}{o.status:<12}"
            )
        return "\n".join(lines)

    def format_rider_history(self, riders: Sequence[Any]) -> str:
        """Format the status-change history of every rider.

        Args:
            riders: Riders whose logs should be displayed.

        Returns:
            Multi-line history text.
        """
        if not riders:
            return "No riders on duty."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider {rider.rider_id}:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_text = "-" if entry["order_id"] is None else f"order {entry['order_id']}"
                lines.append(
                    f"  tick {entry['tick']:>5} | {entry['event']:<22} | "
                    f"{order_text:<10} | position=({entry['x']}, {entry['y']})"
                )
        return "\n".join(lines)
