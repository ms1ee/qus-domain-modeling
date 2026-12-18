"""Presentation layer: text tables and ASCII map rendering.

The map is drawn on a canvas of ``2 * grid_size + 1`` characters per side.
Even canvas indices are streets ('#'), odd indices are cell interiors ('.'),
so a coordinate v maps to index ``(v // 100) * 2 + (1 if v % 100 else 0)``.
"""

from typing import Any, List, Optional, Sequence, Tuple

from config import CONFIG
from path_planner import Point
from rider import Rider

STREET = "#"
EMPTY = "."
ROUTE = "*"
MARKERS = ("R", "S", "C")


class DisplayManager:
    """Renders status text, order tables and the command-line map."""

    def __init__(self) -> None:
        """Read grid geometry from configuration."""
        self.cell_size = int(CONFIG["cell_size"])
        self.grid_size = int(CONFIG["grid_size"])
        self.canvas_size = 2 * self.grid_size + 1

    # ------------------------------------------------------------------ #
    # Map
    # ------------------------------------------------------------------ #
    def canvas_index(self, value: int) -> int:
        """Map a coordinate in map units to a canvas index."""
        return (int(value) // self.cell_size) * 2 + (
            1 if int(value) % self.cell_size else 0
        )

    def _put(self, canvas: List[List[str]], point: Point, symbol: str) -> None:
        """Place a symbol at the canvas position of ``point``."""
        row = self.canvas_index(point[1])
        col = self.canvas_index(point[0])
        canvas[row][col] = symbol

    def _mark_route(self, canvas: List[List[str]], row: int, col: int) -> None:
        """Draw a route tile unless a marker already occupies it."""
        if canvas[row][col] not in MARKERS:
            canvas[row][col] = ROUTE

    def _draw_segment(self, canvas, a: Point, b: Point) -> None:
        """Draw an axis-aligned route segment between two points."""
        ra, ca = self.canvas_index(a[1]), self.canvas_index(a[0])
        rb, cb = self.canvas_index(b[1]), self.canvas_index(b[0])
        if ra == rb:
            for col in range(min(ca, cb), max(ca, cb) + 1):
                self._mark_route(canvas, ra, col)
        elif ca == cb:
            for row in range(min(ra, rb), max(ra, rb) + 1):
                self._mark_route(canvas, row, ca)
        else:
            self._mark_route(canvas, ra, ca)
            self._mark_route(canvas, rb, cb)

    def render_map(
        self,
        riders: Sequence[Rider],
        orders: Sequence[Any],
        routes: Optional[Sequence[Sequence[Point]]] = None,
    ) -> str:
        """Render the ASCII map with riders, orders and planned routes.

        Args:
            riders: Riders to mark with 'R'.
            orders: Orders whose restaurant ('S') and customer ('C') are shown.
            routes: Optional list of point sequences drawn as '*'.

        Returns:
            The multi-line map text.
        """
        n = self.canvas_size
        canvas = [
            [STREET if (r % 2 == 0 or c % 2 == 0) else EMPTY for c in range(n)]
            for r in range(n)
        ]
        for route in routes or []:
            for a, b in zip(route, route[1:]):
                self._draw_segment(canvas, a, b)
        for order in orders:
            if order.status == "completed":
                continue
            self._put(canvas, order.res_pos, "S")
            self._put(canvas, order.cus_pos, "C")
        for rider in riders:
            self._put(canvas, (rider.x, rider.y), "R")

        lines = ["   " + " ".join(str(c // 2) if c % 2 else " " for c in range(n))]
        for r in range(n):
            label = str(r // 2) if r % 2 else " "
            lines.append(f"{label:>2} " + " ".join(canvas[r]))
        lines.append(
            "Legend: R rider  S restaurant  C customer  # street  "
            ". block  * planned route"
        )
        lines.append("Labels are grid cell indices; each cell is 100x100 units.")
        return "\n".join(lines)

    # ------------------------------------------------------------------ #
    # Text tables
    # ------------------------------------------------------------------ #
    @staticmethod
    def format_point(point: Point) -> str:
        """Format a point as ``x,y``."""
        return f"{point[0]},{point[1]}"

    @staticmethod
    def format_rider_line(rider: Rider) -> str:
        """Return one summary line for a rider."""
        order_ids = ", ".join(f"#{o.id}" for o in rider.orders) or "-"
        return (
            f"  Rider #{rider.rider_id:<3} state={rider.state_name:<11} "
            f"pos=({rider.x},{rider.y}) speed={rider.speed} "
            f"orders=[{order_ids}]"
        )

    def format_status(
        self,
        funds: int,
        tick: int,
        riders: Sequence[Rider],
        pending_count: int,
    ) -> str:
        """Return the system status snapshot text."""
        lines = [
            "=== System Status ===",
            f"Tick: {tick}",
            f"Funds: {funds}",
            f"Riders: {len(riders)}",
            f"Pending orders: {pending_count}",
        ]
        lines.extend(self.format_rider_line(r) for r in riders)
        if not riders:
            lines.append("  No riders on duty.")
        return "\n".join(lines)

    def format_orders(self, orders: Sequence[Any]) -> str:
        """Return a table of all orders."""
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Dist':>6} {'Time':>6} {'Rider':>6} {'Status':>11}"
        )
        lines = [header, "-" * len(header)]
        for o in orders:
            taken = o.time_taken if o.time_taken is not None else "-"
            rider = f"#{o.rider_id}" if o.rider_id is not None else "-"
            lines.append(
                f"{o.id:>4} {o.start_tick:>6} "
                f"{self.format_point(o.raw_res_pos):>12} "
                f"{self.format_point(o.raw_cus_pos):>12} "
                f"{o.distance:>6} {str(taken):>6} {rider:>6} {o.status:>11}"
            )
        return "\n".join(lines)

    def format_rider_log(self, riders: Sequence[Rider]) -> str:
        """Return every status-change entry for all riders, by time."""
        entries: List[Tuple[int, int, str]] = []
        for rider in riders:
            for entry in rider.log:
                oid = entry["order_id"] if entry["order_id"] is not None else "-"
                text = (
                    f"t={entry['tick']:>5} Rider #{rider.rider_id:<3} "
                    f"{entry['event']:<22} order={oid!s:<5} "
                    f"pos=({entry['x']},{entry['y']}) "
                    f"state={Rider.STATE_NAMES.get(entry['state'], '?')}"
                )
                entries.append((entry["tick"], rider.rider_id, text))
        if not entries:
            return "No rider events recorded."
        entries.sort(key=lambda item: (item[0], item[1]))
        return "\n".join(text for _, _, text in entries)

    @staticmethod
    def format_eta(distance: int, speed: int) -> int:
        """Return the number of ticks needed to cover ``distance``."""
        speed = max(1, int(speed))
        return -(-int(distance) // speed)
