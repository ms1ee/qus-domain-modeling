"""Status display and ASCII map rendering."""

from typing import Dict, Iterable, List, Optional

import config
import globalvar
from order_model import Order
from path_planner import Point, cell_size, grid_dim
from rider import Rider, STATE_NAMES


class DisplayManager:
    """Renders the ASCII map and textual status reports.

    The ASCII map has 2*grid_dim+1 characters per side. Street grid lines are
    drawn as '#', cell interiors as '.', and cell centers are placed at odd
    indices. Symbols: 'R' rider, 'S' restaurant, 'C' customer, '*' route.
    """

    def __init__(self, map_symbols: Optional[Dict[str, str]] = None) -> None:
        """Create a display manager with the default symbol mapping."""
        self.map_symbols: Dict[str, str] = {
            "rider": "R",
            "restaurant": "S",
            "customer": "C",
            "empty": ".",
            "street": "#",
            "route": "*",
        }
        if map_symbols:
            self.map_symbols.update(map_symbols)

    # ------------------------------------------------------------------
    # Map rendering
    # ------------------------------------------------------------------
    def _scale(self) -> int:
        """Return the number of map units represented by one character."""
        return cell_size() // 2

    def _draw_route(self, canvas: List[List[str]], route: Iterable[Point]) -> None:
        """Draw axis-aligned connected segments for the route."""
        scale = self._scale()
        points = list(route)
        for (x1, y1), (x2, y2) in zip(points, points[1:]):
            c1, r1 = x1 // scale, y1 // scale
            c2, r2 = x2 // scale, y2 // scale
            for r in range(min(r1, r2), max(r1, r2) + 1):
                for c in range(min(c1, c2), max(c1, c2) + 1):
                    if canvas[r][c] in (self.map_symbols["street"],
                                        self.map_symbols["empty"]):
                        canvas[r][c] = self.map_symbols["route"]

    def render_map(
        self,
        riders: Optional[Iterable[Rider]] = None,
        orders: Optional[Iterable[Order]] = None,
        route: Optional[Iterable[Point]] = None,
    ) -> str:
        """Render the ASCII map.

        Args:
            riders: Riders to mark with 'R'.
            orders: Orders whose restaurant ('S') and customer ('C') are shown.
            route: Optional list of waypoints to draw as a line graph.

        Returns:
            A multi-line string containing the map and a legend.
        """
        size = 2 * grid_dim() + 1
        scale = self._scale()
        canvas = [
            [
                self.map_symbols["street"] if (r % 2 == 0 or c % 2 == 0)
                else self.map_symbols["empty"]
                for c in range(size)
            ]
            for r in range(size)
        ]
        if route:
            self._draw_route(canvas, route)
        for order in orders or []:
            rx, ry = order.res_center
            cx, cy = order.cus_center
            canvas[ry // scale][rx // scale] = self.map_symbols["restaurant"]
            canvas[cy // scale][cx // scale] = self.map_symbols["customer"]
        for rider in riders or []:
            canvas[rider.y // scale][rider.x // scale] = self.map_symbols["rider"]

        lines = ["".join(row) for row in canvas]
        legend = (
            f"Legend: {self.map_symbols['rider']}=Rider "
            f"{self.map_symbols['restaurant']}=Restaurant "
            f"{self.map_symbols['customer']}=Customer "
            f"{self.map_symbols['empty']}=Empty "
            f"{self.map_symbols['street']}=Street "
            f"{self.map_symbols['route']}=Route"
        )
        return "\n".join(lines) + "\n" + legend

    # ------------------------------------------------------------------
    # Text reports
    # ------------------------------------------------------------------
    def status_text(self) -> str:
        """Return a snapshot of funds, riders and their orders."""
        riders = globalvar.get_value("riders") or []
        pending = globalvar.get_value("pending_orders") or []
        lines = [
            f"Tick: {globalvar.get_value('current_tick') or 0}",
            f"System funds: {globalvar.get_value('funds') or 0}",
            f"Riders: {len(riders)}",
            f"Pending orders: {len(pending)}",
        ]
        for rider in riders:
            order_ids = ", ".join(f"#{o.id}" for o in rider.orders) or "-"
            lines.append(
                f"  R{rider.rider_id}: {STATE_NAMES.get(rider.state, 'unknown'):<11} "
                f"pos=({rider.x},{rider.y}) speed={rider.speed} orders={order_ids}"
            )
        return "\n".join(lines)

    def riders_text(self) -> str:
        """Return the chronological status-change log of all riders."""
        entries: List[Dict] = []
        for rider in globalvar.get_value("riders") or []:
            entries.extend(rider.log)
        if not entries:
            return "No rider records."
        entries.sort(key=lambda e: (e["time"], e["rider_id"]))
        lines = []
        for e in entries:
            order = "-" if e["order_id"] is None else f"#{e['order_id']}"
            lines.append(
                f"t={e['time']:>5} R{e['rider_id']:<3} {e['event']:<22} "
                f"pos=({e['x']},{e['y']}) order={order}"
            )
        return "\n".join(lines)

    def orders_text(self) -> str:
        """Return the details of every order."""
        orders = globalvar.get_value("orders") or []
        if not orders:
            return "No orders."
        lines = []
        for o in orders:
            rider = "-" if o.rider_id is None else f"R{o.rider_id}"
            taken = "-" if o.time_taken is None else str(o.time_taken)
            lines.append(
                f"#{o.id} start={o.start_time} restaurant={o.res_center} "
                f"customer={o.cus_center} distance={o.distance:.0f} "
                f"time_taken={taken} rider={rider} status={o.status}"
            )
        return "\n".join(lines)
