"""Status display and ASCII map rendering."""

from typing import Any, Dict, List, Optional, Sequence, Tuple

from order_model import Order
from path_planner import DEFAULT_PLANNER, PathPlanner, Point
from rider import STATE_NAMES, Rider


class DisplayManager:
    """Produces text output for the status, order, rider and map views.

    The ASCII map has ``2 * grid_size + 1`` characters per side. Intersections
    (multiples of 100) sit on even indices, streets are drawn between them, and
    cell interiors are shown as empty space.
    """

    def __init__(self, planner: PathPlanner = DEFAULT_PLANNER) -> None:
        """Create the display manager.

        Args:
            planner: Planner describing the grid geometry.
        """
        self.planner = planner
        self.map_symbols: Dict[str, str] = {
            "rider": "O",
            "restaurant": "R",
            "customer": "C",
            "empty": ".",
            "street_h": "-",
            "street_v": "|",
            "intersection": "+",
            "route": "*",
        }

    def _to_index(self, x: int, y: int) -> Tuple[int, int]:
        """Convert map coordinates to (row, col) indices (row 0 is the top, y=max)."""
        step = self.planner.cell_size // 2
        top = self.planner.grid_size * 2
        col = min(max(int(x) // step, 0), top)
        row = top - min(max(int(y) // step, 0), top)
        return row, col

    def render_map(self, riders: Sequence[Rider], orders: Sequence[Order],
                   route: Optional[List[Point]] = None) -> str:
        """Render the ASCII city map.

        Args:
            riders: Riders to draw.
            orders: Orders whose restaurant/customer markers should be drawn
                (completed orders are skipped).
            route: Optional list of points to draw as a connected route.

        Returns:
            Multi-line string containing the map and a legend.
        """
        size = self.planner.grid_size * 2 + 1
        sym = self.map_symbols
        canvas = []
        for row in range(size):
            line = []
            for col in range(size):
                if row % 2 == 0 and col % 2 == 0:
                    line.append(sym["intersection"])
                elif row % 2 == 0:
                    line.append(sym["street_h"])
                elif col % 2 == 0:
                    line.append(sym["street_v"])
                else:
                    line.append(sym["empty"])
            canvas.append(line)

        if route:
            for x, y in route:
                r, c = self._to_index(x, y)
                canvas[r][c] = sym["route"]

        for order in orders:
            if order.status == "completed":
                continue
            r, c = self._to_index(order.restaurant_x, order.restaurant_y)
            canvas[r][c] = sym["restaurant"]
            r, c = self._to_index(order.customer_x, order.customer_y)
            canvas[r][c] = sym["customer"]

        for rider in riders:
            r, c = self._to_index(rider.x, rider.y)
            canvas[r][c] = sym["rider"]

        lines = [" ".join(row) for row in canvas]
        legend = (f"Legend: {sym['rider']}=rider {sym['restaurant']}=restaurant "
                  f"{sym['customer']}=customer {sym['intersection']}=intersection "
                  f"{sym['street_h']}/{sym['street_v']}=street "
                  f"{sym['empty']}=empty {sym['route']}=route  "
                  f"(map 0-{self.planner.map_size}, top-left = (0, {self.planner.map_size}))")
        return "\n".join(lines + ["", legend])

    def render_status(self, system: Any) -> str:
        """Render the system snapshot: time, funds and every rider.

        Args:
            system: SystemManager instance.

        Returns:
            Multi-line status text.
        """
        riders = system.riders
        lines = [
            f"Tick: {system.tick}",
            f"System funds: {system.funds}",
            f"Riders: {len(riders)}",
        ]
        for rider in riders:
            ids = ", ".join(str(o.id) for o in rider.orders) or "-"
            lines.append(
                f"  Rider {rider.rider_id}: position=({rider.x}, {rider.y}) "
                f"state={STATE_NAMES.get(rider.state, rider.state)} "
                f"speed={rider.speed} orders={len(rider.orders)} [{ids}] "
                f"special_case={rider.special_case}"
            )
        return "\n".join(lines)

    def render_orders(self, orders: Sequence[Order]) -> str:
        """Render a table of all orders.

        Args:
            orders: Order history.

        Returns:
            Multi-line table text.
        """
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Dist':>5} {'Time':>5} {'Eff':>6} {'Rider':>6} {'Status':>10}")
        lines = [header, "-" * len(header)]
        for o in orders:
            time_taken = "-" if o.time_taken is None else str(o.time_taken)
            eff = "-" if o.efficiency is None else f"{o.efficiency:.2f}"
            rider = "-" if o.rider_id is None else str(o.rider_id)
            lines.append(
                f"{o.id:>4} {o.start_time:>6} "
                f"{str((o.restaurant_x, o.restaurant_y)):>12} "
                f"{str((o.customer_x, o.customer_y)):>12} "
                f"{o.distance:>5} {time_taken:>5} {eff:>6} {rider:>6} {o.status:>10}"
            )
        return "\n".join(lines)

    def render_riders(self, riders: Sequence[Rider]) -> str:
        """Render the chronological status-change log of all riders.

        Args:
            riders: Riders whose logs should be merged.

        Returns:
            Multi-line log text.
        """
        entries = []
        for rider in riders:
            for index, entry in enumerate(rider.log):
                entries.append((entry["tick"], rider.rider_id, index, entry))
        if not entries:
            return "No rider events recorded."
        entries.sort(key=lambda item: (item[0], item[1], item[2]))
        lines = []
        for _, _, _, e in entries:
            order = "-" if e["order_id"] is None else str(e["order_id"])
            state = STATE_NAMES.get(e["state"], e["state"])
            lines.append(
                f"tick={e['tick']:>5} rider={e['rider_id']:>3} "
                f"event={e['event']:<22} order={order:>4} "
                f"pos=({e['x']}, {e['y']}) state={state}"
            )
        return "\n".join(lines)

    def render_route(self, rider: Rider, route: List[Point], estimated_ticks: int) -> str:
        """Render the route summary for a newly accepted order.

        Args:
            rider: Assigned rider.
            route: Route points (already computed).
            estimated_ticks: Estimated travel time in ticks.

        Returns:
            Summary text including speed and estimated time.
        """
        return (f"Assigned rider {rider.rider_id}: speed={rider.speed} units/tick, "
                f"route length={len(route)} units, "
                f"estimated time={estimated_ticks} ticks "
                f"(excludes any queued orders ahead)")
