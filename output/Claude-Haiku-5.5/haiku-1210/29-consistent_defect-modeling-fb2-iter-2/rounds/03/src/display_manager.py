"""Status displays and ASCII map visualisation."""

from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from constants import (DISPLAY_STEP, MAP_SIZE, ORDER_COMPLETED, STATE_NAMES)

Point = Tuple[int, int]

MAP_DIM = MAP_SIZE // DISPLAY_STEP + 1  # 17 characters per axis


class DisplayManager:
    """Renders status text and the command-line map.

    The map uses one character per 50 units, so every 100-unit street
    intersection falls on an even row and column.

    Attributes:
        map_symbols: Mapping of element names to map characters.
    """

    def __init__(self) -> None:
        self.map_symbols: Dict[str, str] = {
            "rider": "R",
            "restaurant": "S",
            "customer": "C",
            "empty": ".",
            "street": "#",
            "route": "*",
        }

    # ------------------------------------------------------------------
    # Map rendering
    # ------------------------------------------------------------------
    @staticmethod
    def _to_index(value: int) -> int:
        """Convert a map coordinate to a grid index (clamped)."""
        return min(MAP_DIM - 1, max(0, int(round(value / DISPLAY_STEP))))

    def _to_cell(self, point: Point) -> Tuple[int, int]:
        """Return (row, column) for a map point."""
        return (self._to_index(point[1]), self._to_index(point[0]))

    def _place(self, grid: List[List[str]], point: Point, symbol: str) -> None:
        row, col = self._to_cell(point)
        grid[row][col] = symbol

    @staticmethod
    def _segment_points(start: Point, end: Point) -> List[Point]:
        """Sample points along an axis-aligned segment every 50 units."""
        dx = end[0] - start[0]
        dy = end[1] - start[1]
        steps = max(abs(dx), abs(dy)) // DISPLAY_STEP
        if steps == 0:
            return [start]
        return [(start[0] + dx * i // steps, start[1] + dy * i // steps)
                for i in range(steps + 1)]

    def render_map(self, riders: Iterable, orders: Sequence = (),
                   route: Optional[Sequence[Point]] = None) -> str:
        """Draw the street map with riders, orders and an optional route.

        Args:
            riders: Riders to mark with 'R'.
            orders: Orders whose restaurant ('S') and customer ('C')
                locations are shown while not completed.
            route: Optional list of waypoints drawn as connected '*' segments.

        Returns:
            Multi-line string containing the map and a legend.
        """
        sym = self.map_symbols
        grid = [[sym["empty"]] * MAP_DIM for _ in range(MAP_DIM)]
        for row in range(MAP_DIM):
            for col in range(MAP_DIM):
                if row % 2 == 0 or col % 2 == 0:
                    grid[row][col] = sym["street"]

        if route:
            for start, end in zip(route, route[1:]):
                for point in self._segment_points(start, end):
                    self._place(grid, point, sym["route"])

        for order in orders:
            if order.status == ORDER_COMPLETED:
                continue
            self._place(grid, order.restaurant_pos, sym["restaurant"])
            self._place(grid, order.customer_pos, sym["customer"])

        for rider in riders:
            self._place(grid, rider.position, sym["rider"])

        lines = []
        for row in range(MAP_DIM):
            label = f"{row * DISPLAY_STEP:>4}" if row % 2 == 0 else "    "
            lines.append(label + " " + " ".join(grid[row]))
        lines.append("Rows: y (top=0 to bottom=800), columns: x (left=0 to "
                     "right=800); grid lines every 100 units.")
        lines.append("Legend: R=rider S=restaurant C=customer #=street "
                     "*=route .=empty")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Text displays
    # ------------------------------------------------------------------
    def render_status(self, funds: int, riders: Sequence,
                      pending_count: int, current_time: int) -> str:
        """Return the system status snapshot.

        Args:
            funds: Current system funds.
            riders: All riders.
            pending_count: Orders waiting for assignment.
            current_time: Simulation clock.
        """
        idle = sum(1 for r in riders if r.is_idle())
        lines = [
            f"Simulation time : {current_time}",
            f"System funds    : {funds}",
            f"Riders          : {len(riders)} (idle: {idle})",
            f"Pending orders  : {pending_count}",
        ]
        for rider in riders:
            active = rider.active_orders()
            order_text = ", ".join(f"#{o.id}({o.status})"
                                   for o in rider.orders) or "none"
            lines.append(
                f"  Rider #{rider.rider_id}: location=({rider.x}, {rider.y}) "
                f"status={STATE_NAMES[rider.state]} "
                f"active={len(active)} special_case={rider.special_case}")
            lines.append(f"      orders: {order_text}")
        return "\n".join(lines)

    def render_orders(self, orders: Sequence) -> str:
        """Return a table of all orders with timing and rider data."""
        if not orders:
            return "No orders yet."
        header = ("ID   Status      Start  Restaurant   Customer     "
                  "Distance  Time  Rider")
        lines = [header]
        for o in orders:
            rest = f"({o.restaurant_x},{o.restaurant_y})"
            cust = f"({o.customer_x},{o.customer_y})"
            time_text = "-" if o.time_taken is None else str(o.time_taken)
            rider_text = "-" if o.rider_id is None else f"#{o.rider_id}"
            lines.append(
                f"#{o.id:<3} {o.status:<11} {o.start_time:<6} {rest:<12} "
                f"{cust:<12} {o.distance:<9} {time_text:<5} {rider_text}")
        return "\n".join(lines)

    def render_rider_logs(self, riders: Sequence) -> str:
        """Return the status-change history of every rider."""
        if not riders:
            return "No riders recruited yet."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} history:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_text = ("-" if entry["order_id"] is None
                              else f"#{entry['order_id']}")
                lines.append(
                    f"  t={entry['time']:<4} {entry['event']:<20} "
                    f"order={order_text:<5} at ({entry['x']}, {entry['y']})")
        return "\n".join(lines)
