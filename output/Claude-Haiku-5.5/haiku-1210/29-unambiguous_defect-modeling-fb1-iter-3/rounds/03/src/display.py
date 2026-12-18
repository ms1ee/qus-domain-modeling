"""Status displays and ASCII map visualisation."""

import logging
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

logger = logging.getLogger(__name__)

STEP = 50
MAP_SIZE = 800
Point = Tuple[int, int]

DEFAULT_SYMBOLS: Dict[str, str] = {
    "empty": ".",
    "road_h": "-",
    "road_v": "|",
    "intersection": "+",
    "restaurant": "R",
    "customer": "C",
    "rider": "@",
    "route": "*",
}


class DisplayManager:
    """Renders system status, order and rider tables, and the ASCII map.

    The map has 17x17 characters: one character per 50 map units. Street
    intersections fall on multiples of 100, cell centres on odd multiples
    of 50.

    Attributes:
        symbol_map: Mapping from element names to display characters.
    """

    def __init__(self, symbol_map: Optional[Dict[str, str]] = None) -> None:
        """Create a display manager.

        Args:
            symbol_map: Optional overrides for DEFAULT_SYMBOLS.
        """
        self.symbol_map = dict(DEFAULT_SYMBOLS)
        if symbol_map:
            self.symbol_map.update(symbol_map)

    def _base_grid(self) -> List[List[str]]:
        """Build the empty street grid."""
        n = MAP_SIZE // STEP + 1
        sm = self.symbol_map
        grid: List[List[str]] = []
        for yi in range(n):
            row = []
            for xi in range(n):
                x, y = xi * STEP, yi * STEP
                if x % 100 == 0 and y % 100 == 0:
                    row.append(sm["intersection"])
                elif y % 100 == 0:
                    row.append(sm["road_h"])
                elif x % 100 == 0:
                    row.append(sm["road_v"])
                else:
                    row.append(sm["empty"])
            grid.append(row)
        return grid

    @staticmethod
    def _set(grid: List[List[str]], point: Point, symbol: str) -> None:
        """Place ``symbol`` at a map point if it lies on the grid."""
        x, y = point
        if 0 <= x <= MAP_SIZE and 0 <= y <= MAP_SIZE and x % STEP == 0 and y % STEP == 0:
            grid[y // STEP][x // STEP] = symbol

    @staticmethod
    def _segment(a: Point, b: Point) -> List[Point]:
        """Return the grid points along an axis-aligned segment from a to b."""
        points = []
        cur = a
        while cur != b:
            x, y = cur
            if x != b[0]:
                x += STEP if b[0] > x else -STEP
            elif y != b[1]:
                y += STEP if b[1] > y else -STEP
            cur = (x, y)
            points.append(cur)
        return points

    def render_map(
        self,
        riders: Iterable[Any] = (),
        orders: Iterable[Any] = (),
        route: Optional[Sequence[Point]] = None,
        start: Optional[Point] = None,
    ) -> str:
        """Render the ASCII map with riders, active orders and an optional route.

        Args:
            riders: Riders to draw.
            orders: Orders whose restaurant (R) and customer (C) to draw.
                Completed orders are skipped.
            route: Optional waypoint list drawn as a connected line.
            start: Optional route start point (drawn as the route origin).

        Returns:
            Multi-line string containing the map and a legend.
        """
        grid = self._base_grid()
        sm = self.symbol_map
        if route:
            prev = start if start is not None else route[0]
            for point in route:
                for p in self._segment(prev, point):
                    self._set(grid, p, sm["route"])
                prev = point
        for order in orders:
            if getattr(order, "status", "") == "completed":
                continue
            self._set(grid, order.restaurant, sm["restaurant"])
            self._set(grid, order.customer, sm["customer"])
        for rider in riders:
            self._set(grid, (rider.x, rider.y), sm["rider"])

        n = len(grid)
        lines = []
        header = "     " + " ".join(
            str(xi * STEP // 100) if (xi * STEP) % 100 == 0 else " " for xi in range(n)
        )
        lines.append(header)
        for yi in reversed(range(n)):
            y = yi * STEP
            label = f"{y:>4} " if y % 100 == 0 else "     "
            lines.append(label + " ".join(grid[yi]))
        lines.append(
            "Legend: {R} restaurant  {C} customer  {r} rider  {rt} route  "
            "{i} intersection  {h}/{v} street  {e} empty".format(
                R=sm["restaurant"], C=sm["customer"], r=sm["rider"], rt=sm["route"],
                i=sm["intersection"], h=sm["road_h"], v=sm["road_v"], e=sm["empty"],
            )
        )
        lines.append("Axis labels: x and y in hundreds (0-8).")
        return "\n".join(lines)

    def render_route(self, result: Dict[str, Any], riders: Iterable[Any]) -> str:
        """Render the route for a newly submitted order.

        Args:
            result: The dictionary returned by SystemManager.submit_order.
            riders: All riders, drawn for context.

        Returns:
            Text summary followed by the route map.
        """
        rider = result.get("rider")
        if rider is None:
            return result.get("message", "Order could not be assigned.")
        length = result.get("route_length", 0)
        eta = -(-length // rider.speed) if rider.speed else 0
        summary = (
            f"Rider #{rider.rider_id} | speed {rider.speed} units/tick | "
            f"route length {length} units | ETA {eta} tick(s)"
        )
        map_text = self.render_map(
            riders=riders,
            orders=[result["order"]],
            route=result.get("route", []),
            start=result.get("rider_position"),
        )
        return summary + "\n" + map_text

    def render_status(self, system: Any) -> str:
        """Render the system snapshot: funds, rider count and each rider.

        Args:
            system: A SystemManager-like object.

        Returns:
            Multi-line status text.
        """
        from rider import STATE_NAMES  # local import avoids import cycles

        riders = system.riders
        lines = [
            f"=== System Status (tick {system.current_tick}) ===",
            f"Funds: {system.funds}",
            f"Riders: {len(riders)}",
        ]
        for rider in riders:
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id} | pos ({rider.x}, {rider.y}) | "
                f"{STATE_NAMES.get(rider.state, 'unknown')} | "
                f"orders: {len(order_ids)} {order_ids if order_ids else ''}".rstrip()
            )
        if not riders:
            lines.append("  No riders on duty.")
        return "\n".join(lines)

    def render_orders(self, orders: Iterable[Any]) -> str:
        """Render a table of all orders.

        Args:
            orders: Iterable of Order objects.

        Returns:
            Formatted table text.
        """
        orders = list(orders)
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4} | {'Start':>6} | {'Restaurant':>12} | {'Customer':>12} | "
            f"{'Distance':>8} | {'Time':>5} | {'Rider':>6} | Status"
        )
        lines = [header, "-" * len(header)]
        for o in orders:
            rider = f"#{o.rider_id}" if o.rider_id is not None else "-"
            lines.append(
                f"{o.id:>4} | {o.start_time:>6} | "
                f"{str(o.restaurant):>12} | {str(o.customer):>12} | "
                f"{o.distance:>8} | {o.time_taken:>5} | {rider:>6} | {o.status}"
            )
        return "\n".join(lines)

    def render_rider_logs(self, riders: Iterable[Any]) -> str:
        """Render the status-change log of every rider.

        Args:
            riders: Iterable of Rider objects.

        Returns:
            Multi-line log text ordered by rider then time.
        """
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} log:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = entry["order_id"] if entry["order_id"] is not None else "-"
                lines.append(
                    f"  tick {entry['tick']:>5} | {entry['event']:<22} | "
                    f"order {order} | pos ({entry['x']}, {entry['y']}) | "
                    f"state {entry['state']}"
                )
        return "\n".join(lines) if lines else "No riders on duty."
