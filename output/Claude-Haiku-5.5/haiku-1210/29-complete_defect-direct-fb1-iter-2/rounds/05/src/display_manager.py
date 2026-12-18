"""Status display and ASCII map rendering.

The map uses a 17x17 character canvas: one character per 50-unit lattice
point. Street points are drawn as '#', cell centers as '.', restaurants as
'S', customers as 'C', riders as 'R' and planned route points as '*'.
"""

from typing import Iterable, List, Optional, Sequence, Tuple

try:
    from .order_model import COMPLETED
    from .path_planner import (CELL_SIZE, LATTICE_STEP, MAP_SIZE,
                               is_street_point)
    from .rider import STATE_NAMES
except ImportError:  # loaded as a top-level module
    from order_model import COMPLETED  # type: ignore
    from path_planner import (CELL_SIZE, LATTICE_STEP,  # type: ignore
                              MAP_SIZE, is_street_point)
    from rider import STATE_NAMES  # type: ignore

Point = Tuple[int, int]


class DisplayManager:
    """Formats status, order tables, rider logs and maps as text."""

    # ------------------------------------------------------------------
    # Map
    # ------------------------------------------------------------------
    def render_map(self, riders: Optional[Iterable] = None,
                   orders: Optional[Iterable] = None,
                   route: Optional[Sequence[Point]] = None) -> str:
        """Render the 8x8 grid as an ASCII map.

        Args:
            riders: Riders to draw as 'R'.
            orders: Orders whose restaurant ('S') and customer ('C')
                locations are drawn while not completed.
            route: Optional waypoints drawn as '*'.

        Returns:
            Multi-line string containing the map and a legend.
        """
        size = MAP_SIZE // LATTICE_STEP + 1
        canvas = [[self._base_symbol(xi, yi) for xi in range(size)]
                  for yi in range(size)]

        def index(point: Point) -> Tuple[int, int]:
            xi = min(max(int(point[0]) // LATTICE_STEP, 0), size - 1)
            yi = min(max(int(point[1]) // LATTICE_STEP, 0), size - 1)
            return xi, yi

        for point in route or []:
            xi, yi = index(point)
            if canvas[yi][xi] in ("#", "."):
                canvas[yi][xi] = "*"
        for order in orders or []:
            if order.status == COMPLETED:
                continue
            xi, yi = index(order.res_pos)
            canvas[yi][xi] = "S"
            xi, yi = index(order.cus_pos)
            canvas[yi][xi] = "C"
        for rider in riders or []:
            xi, yi = index(rider.position)
            canvas[yi][xi] = "R"

        half = CELL_SIZE // 2
        header_cells = []
        for xi in range(size):
            x = xi * LATTICE_STEP
            if x % CELL_SIZE == half:
                header_cells.append(str(x // CELL_SIZE))
            else:
                header_cells.append(" ")
        lines = ["      " + " ".join(header_cells)]
        for yi in reversed(range(size)):
            label = f"{yi * LATTICE_STEP:>4} "
            lines.append(label + " " + " ".join(canvas[yi]))
        lines.append("Legend: R=rider S=restaurant C=customer #=street "
                     ".=cell center *=route")
        lines.append("Column labels are cell indexes (x // 100); row labels "
                     "are y coordinates.")
        return "\n".join(lines)

    @staticmethod
    def _base_symbol(xi: int, yi: int) -> str:
        """Return the base symbol for a lattice index.

        Args:
            xi: Horizontal lattice index.
            yi: Vertical lattice index.
        """
        point = (xi * LATTICE_STEP, yi * LATTICE_STEP)
        return "#" if is_street_point(point) else "."

    # ------------------------------------------------------------------
    # Text reports
    # ------------------------------------------------------------------
    def render_status(self, funds: int, tick: int, riders: Sequence,
                      issues: Sequence[str]) -> str:
        """Render the system status snapshot.

        Args:
            funds: Current fund balance.
            tick: Current simulated time.
            riders: All active riders.
            issues: Consistency issue descriptions (empty when OK).

        Returns:
            Formatted status text.
        """
        lines = [
            "=== System Status ===",
            f"Tick: {tick}",
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
        ]
        for rider in riders:
            order_ids = ", ".join(f"#{o.id}" for o in rider.orders) or "none"
            lines.append(
                f"  Rider #{rider.rider_id}: position ({rider.x},{rider.y})"
                f" | state: {STATE_NAMES.get(rider.state, 'unknown')}"
                f" | speed: {rider.speed}"
                f" | special case: {'yes' if rider.special_case else 'no'}"
                f" | orders: {order_ids}")
        if issues:
            lines.append("Consistency issues:")
            lines.extend(f"  - {issue}" for issue in issues)
        else:
            lines.append("Consistency: OK")
        return "\n".join(lines)

    def render_orders(self, orders: Sequence) -> str:
        """Render the order table.

        Args:
            orders: All orders in creation order.

        Returns:
            Formatted table text.
        """
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} "
                  f"{'Customer':>12} {'Dist':>5} {'Time':>5} "
                  f"{'Eff':>6} {'Rider':>6} {'Status':<11}")
        lines = [header, "-" * len(header)]
        for order in orders:
            duration = order.duration if order.duration is not None else "-"
            efficiency = (f"{order.efficiency:.2f}"
                          if order.efficiency is not None else "-")
            rider = order.rider_id if order.rider_id is not None else "-"
            restaurant = f"({order.res_pos[0]},{order.res_pos[1]})"
            customer = f"({order.cus_pos[0]},{order.cus_pos[1]})"
            lines.append(
                f"{order.id:>4} {order.start_tick:>6} {restaurant:>12} "
                f"{customer:>12} {order.distance:>5} {duration!s:>5} "
                f"{efficiency:>6} {rider!s:>6} {order.status:<11}")
        return "\n".join(lines)

    def render_rider_logs(self, riders: Sequence) -> str:
        """Render the status-change history of every rider.

        Args:
            riders: All active riders.

        Returns:
            Formatted log text.
        """
        if not riders:
            return "No riders have been hired yet."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} "
                         f"(speed {rider.speed} units/tick):")
            if not rider.log:
                lines.append("  no events")
            for entry in rider.log:
                order = (f"order #{entry['order_id']}"
                         if entry["order_id"] is not None else "-")
                lines.append(
                    f"  tick {entry['tick']:>5} | {entry['event']:<22}"
                    f" | {order:<11} | pos ({entry['x']},{entry['y']})"
                    f" | state {STATE_NAMES.get(entry['state'], '?')}")
        return "\n".join(lines)

    def render_start(self, result: dict, riders: Sequence,
                     orders: Sequence) -> str:
        """Render the response to a ``start`` command.

        Args:
            result: Dictionary returned by SystemManager.start_order.
            riders: Riders to draw on the map.
            orders: Orders to draw on the map.

        Returns:
            Formatted response text with the route map.
        """
        order = result["order"]
        rider = result["rider"]
        lines = [f"Order #{order.id} created at tick {order.start_tick}.",
                 self._point_line("Restaurant", order.res_input,
                                  order.res_pos),
                 self._point_line("Customer", order.cus_input, order.cus_pos)]
        added = result["new_riders"]
        lines.append("New rider added: " +
                     (f"yes ({added})" if added else "no"))
        if rider is None:
            lines.append("Assigned rider: none available; order is pending.")
            lines.append(self.render_map(riders, orders))
        else:
            queued = " (queued behind existing orders)" \
                if result["queued"] else ""
            lines.append(f"Assigned rider: #{rider.rider_id}{queued}")
            lines.append(
                f"Speed: {rider.speed} units/tick | route length: "
                f"{result['route_length']} units | estimated time: "
                f"{result['eta_ticks']} ticks")
            lines.append("Route map:")
            lines.append(self.render_map(riders, orders, result["route"]))
        return "\n".join(lines)

    @staticmethod
    def _point_line(label: str, raw: Sequence[int], center: Point) -> str:
        """Describe an input point and its grid cell.

        Args:
            label: Display label (Restaurant or Customer).
            raw: Raw input coordinates.
            center: Cell-center point used for routing.
        """
        col = center[0] // CELL_SIZE
        row = center[1] // CELL_SIZE
        return (f"{label}: input ({raw[0]},{raw[1]}) -> grid cell "
                f"(col {col}, row {row}) center ({center[0]},{center[1]})")
