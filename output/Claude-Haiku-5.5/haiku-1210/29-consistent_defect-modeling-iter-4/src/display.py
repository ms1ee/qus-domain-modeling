"""Status text and ASCII map rendering."""

from typing import Iterable, List, Optional

from order_model import Order
from path_planner import Route
from rider import STATE_NAMES

MAP_STEP = 50
MAP_POINTS = 17  # coordinates 0..800 sampled every 50 units


class DisplayManager:
    """Formats status reports and renders the command-line map.

    Map symbols: 'R' rider, 'S' restaurant, 'C' customer, '.' empty,
    '#' street, '*' route.
    """

    map_symbols = {
        "rider": "R",
        "restaurant": "S",
        "customer": "C",
        "empty": ".",
        "street": "#",
        "route": "*",
    }

    @staticmethod
    def _index(value: float) -> int:
        """Map a coordinate to a grid index, clamped to the map."""
        return min(max(int(round(value / MAP_STEP)), 0), MAP_POINTS - 1)

    def _put(self, grid: List[List[str]], x: float, y: float, symbol: str) -> None:
        """Place ``symbol`` on the grid at the cell for coordinate (x, y)."""
        grid[self._index(y)][self._index(x)] = symbol

    def render_map(
        self,
        riders: Iterable = (),
        orders: Iterable[Order] = (),
        route: Optional[Route] = None,
    ) -> str:
        """Render the ASCII map with riders, orders and an optional route.

        Args:
            riders: Riders to mark with 'R'.
            orders: Orders whose restaurant ('S') and customer ('C') are shown.
            route: Optional route drawn with '*' as a connected line.

        Returns:
            The map as a multi-line string.
        """
        grid = [
            [
                self.map_symbols["street"]
                if (c * MAP_STEP) % 100 == 0 or (r * MAP_STEP) % 100 == 0
                else self.map_symbols["empty"]
                for c in range(MAP_POINTS)
            ]
            for r in range(MAP_POINTS)
        ]

        if route is not None:
            wps = route.waypoints
            for (x0, y0), (x1, y1) in zip(wps, wps[1:]):
                dx = (x1 > x0) - (x1 < x0)
                dy = (y1 > y0) - (y1 < y0)
                steps = max(abs(x1 - x0), abs(y1 - y0)) // MAP_STEP
                for i in range(steps + 1):
                    self._put(grid, x0 + dx * MAP_STEP * i, y0 + dy * MAP_STEP * i,
                              self.map_symbols["route"])

        for order in orders:
            self._put(grid, order.restaurant_x, order.restaurant_y,
                      self.map_symbols["restaurant"])
            self._put(grid, order.customer_x, order.customer_y,
                      self.map_symbols["customer"])

        for rider in riders:
            self._put(grid, rider.x, rider.y, self.map_symbols["rider"])

        lines = [" ".join(row) for row in grid]
        legend = "Legend: R=rider S=restaurant C=customer #=street *=route .=empty"
        return "\n".join(lines + [legend])

    def format_status(self, manager) -> str:
        """Return a snapshot of funds and every rider's state and orders.

        Args:
            manager: The SystemManager.
        """
        lines = [
            f"System funds: {manager.funds}",
            f"Simulated tick: {manager.tick}",
            f"Riders: {len(manager.riders)}",
        ]
        for rider in manager.riders:
            active = rider.active_orders()
            active_ids = ", ".join(str(o.id) for o in active) or "none"
            lines.append(
                f"  Rider #{rider.rider_id}: position ({rider.x}, {rider.y}), "
                f"status {STATE_NAMES.get(rider.state, 'unknown')}, "
                f"assigned orders {len(active)} [{active_ids}]"
            )
        pending = manager.orders.pending_orders
        lines.append(f"Pending orders: {len(pending)}")
        return "\n".join(lines)

    def format_orders(self, orders: Iterable[Order]) -> str:
        """Return a table with details of every order.

        Args:
            orders: Orders to list.
        """
        rows = [
            "ID  Start  Restaurant   Customer     Distance  Taken  Rider  Status"
        ]
        for o in orders:
            taken = o.time_taken()
            rider = o.rider_id if o.rider_id is not None else "-"
            rows.append(
                f"{o.id:<3} {o.start_time:<6} {str((o.restaurant_x, o.restaurant_y)):<12} "
                f"{str((o.customer_x, o.customer_y)):<12} {o.distance:<9.1f} "
                f"{('-' if taken is None else taken):<6} {rider:<6} {o.status}"
            )
        if len(rows) == 1:
            rows.append("No orders yet.")
        return "\n".join(rows)

    def format_rider_logs(self, riders: Iterable) -> str:
        """Return every recorded status change for all riders.

        Args:
            riders: Riders whose logs are displayed.
        """
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            for entry in rider.log:
                order = entry["order_id"] if entry["order_id"] is not None else "-"
                lines.append(
                    f"  tick {entry['tick']:>4}  {entry['event']:<22} "
                    f"order {order:<4} at ({entry['x']}, {entry['y']}) "
                    f"state {STATE_NAMES.get(entry['state'], 'unknown')}"
                )
        return "\n".join(lines) if lines else "No rider activity yet."
