"""Status display and ASCII map rendering."""

from order_model import CELL_SIZE, MAP_SIZE
from rider import STATE_NAMES

LEGEND = "Legend: R rider  S restaurant  C customer  # street  . empty  * route"


class DisplayManager:
    """Render system status, order details, rider logs and the ASCII map.

    The map is drawn at half-cell resolution: each 50-unit step is one
    character.  Streets lie on even indices and cell centers on odd indices,
    so the 8x8 grid appears as a 17x17 character canvas.
    """

    def __init__(self, map_size=MAP_SIZE, cell_size=CELL_SIZE):
        """Create a display manager.

        Args:
            map_size: Map width and height in units.
            cell_size: Grid cell size in units.
        """
        self.map_size = map_size
        self.cell_size = cell_size
        self.unit = cell_size // 2
        self.steps = map_size // self.unit + 1

    def _index(self, value):
        """Convert a coordinate to a canvas index."""
        idx = int(value) // self.unit
        return max(0, min(self.steps - 1, idx))

    def _sample(self, a, b):
        """Yield points sampled along an axis-aligned segment."""
        ax, ay = a
        bx, by = b
        dist = abs(bx - ax) + abs(by - ay)
        steps = max(1, dist // 10)
        for i in range(steps + 1):
            t = i / steps
            yield (round(ax + (bx - ax) * t), round(ay + (by - ay) * t))

    def render_map(self, riders=(), orders=(), route=None):
        """Render the ASCII map.

        Args:
            riders: Riders to mark with 'R'.
            orders: Orders whose restaurants ('S') and customers ('C') are
                shown; completed orders are skipped.
            route: Optional list of waypoints drawn with '*'.

        Returns:
            Multi-line string of the map.
        """
        n = self.steps
        canvas = [["#" if (r % 2 == 0 or c % 2 == 0) else "." for c in range(n)] for r in range(n)]

        if route:
            for a, b in zip(route, route[1:]):
                for px, py in self._sample(a, b):
                    row, col = self._index(py), self._index(px)
                    if canvas[row][col] in "#.":
                        canvas[row][col] = "*"

        for order in orders:
            if order.status == "completed":
                continue
            rx, ry = order.res_pos
            cx, cy = order.cus_pos
            canvas[self._index(ry)][self._index(rx)] = "S"
            canvas[self._index(cy)][self._index(cx)] = "C"

        for rider in riders:
            canvas[self._index(rider.y)][self._index(rider.x)] = "R"

        return "\n".join("".join(row) for row in canvas)

    def status_text(self, funds, tick, riders, pending_count, issues):
        """Return the status snapshot text.

        Args:
            funds: Current system funds.
            tick: Current simulated tick.
            riders: List of riders.
            pending_count: Number of pending orders.
            issues: List of consistency problems.

        Returns:
            Formatted status string.
        """
        idle = sum(1 for r in riders if r.is_idle())
        lines = [
            f"=== System Status (tick {tick}) ===",
            f"System funds: {funds}",
            f"Riders: {len(riders)} (idle {idle}, busy {len(riders) - idle})",
            f"Pending orders: {pending_count}",
        ]
        for rider in riders:
            order_ids = ", ".join(f"#{o.id}" for o in rider.orders) or "none"
            lines.append(
                f"  Rider #{rider.rider_id} | position ({rider.x}, {rider.y}) | "
                f"state: {STATE_NAMES.get(rider.state, 'unknown')} | "
                f"orders: {len(rider.orders)} [{order_ids}]"
            )
        if issues:
            lines.append("Consistency issues:")
            lines.extend(f"  - {issue}" for issue in issues)
        else:
            lines.append("Consistency: OK")
        return "\n".join(lines)

    def orders_text(self, orders):
        """Return a table of order details.

        Args:
            orders: Iterable of Order objects.

        Returns:
            Formatted multi-line string.
        """
        orders = list(orders)
        if not orders:
            return "No orders yet."
        lines = ["Orders:"]
        for o in orders:
            rider = f"#{o.rider_id}" if o.rider_id is not None else "-"
            taken = o.time_taken if o.time_taken is not None else "-"
            lines.append(
                f"  Order #{o.id} | start tick {o.start_tick} | "
                f"restaurant {o.res_pos} | customer {o.cus_pos} | "
                f"distance {o.distance} | time taken {taken} | "
                f"rider {rider} | status {o.status}"
            )
        return "\n".join(lines)

    def riders_log_text(self, riders):
        """Return the status change log for all riders.

        Args:
            riders: List of riders.

        Returns:
            Formatted multi-line string.
        """
        if not riders:
            return "No riders have been recruited."
        lines = ["Rider event log:"]
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            for entry in rider.log:
                order = f"order #{entry['order_id']}" if entry["order_id"] is not None else "-"
                lines.append(
                    f"  t={entry['time']:<5} {entry['event']:<22} {order:<12} "
                    f"pos ({entry['x']}, {entry['y']}) state {STATE_NAMES.get(entry['state'], 'unknown')}"
                )
        return "\n".join(lines)

    def order_placed_text(self, result, riders, orders):
        """Return the message displayed after a successful order.

        Args:
            result: Dictionary returned by OrderManager.submit_order.
            riders: All riders, used for the map.
            orders: All orders, used for the map.

        Returns:
            Formatted multi-line string.
        """
        order = result["order"]
        rider = result["rider"]
        new_rider = result["new_rider"]
        route = result["route"]
        new_text = f"yes (Rider #{new_rider.rider_id})" if new_rider else "no"
        queued_text = " (queued behind existing orders)" if result["queued"] else ""
        lines = [
            f"Order #{order.id} accepted.",
            f"Restaurant grid point: {order.res_pos}",
            f"Customer grid point: {order.cus_pos}",
            f"New rider added: {new_text}",
            f"Assigned rider: #{rider.rider_id}{queued_text}",
            f"Speed: {result['speed']} units/tick",
            f"Route length: {self._route_length(route)} units",
            f"Estimated time: {result['estimated_ticks']} ticks",
            "Route map:",
            self.render_map(riders=riders, orders=orders, route=route),
            LEGEND,
        ]
        return "\n".join(lines)

    @staticmethod
    def _route_length(route):
        """Return the Manhattan length of a route."""
        return sum(abs(b[0] - a[0]) + abs(b[1] - a[1]) for a, b in zip(route, route[1:]))
