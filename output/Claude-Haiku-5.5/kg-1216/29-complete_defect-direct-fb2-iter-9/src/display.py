"""Status displays and ASCII map visualisation.

The ASCII map uses one character per 50 units, so both streets (multiples of
100) and cell centers (50 + 100k) fall on exact character positions. The
resulting 17x17 canvas contains:
    '#' for streets, '.' for cell centers, 'S' restaurant, 'C' customer,
    'R' rider and '*' for a planned route.
"""

from path_planner import CELL_SIZE, GRID_DIM, cell_index
from rider import STATE_NAMES

SCALE = CELL_SIZE // 2
MAP_SIZE = 2 * GRID_DIM + 1
LEGEND = "Legend: R=Rider S=Restaurant C=Customer *=Planned route .=Cell center #=Street"


def _to_index(value: int) -> int:
    """Convert a coordinate in units to a map character index."""
    return min(max(value // SCALE, 0), MAP_SIZE - 1)


def format_location(point) -> str:
    """Return a readable description of a point with its grid cell."""
    x, y = point
    return f"({x}, {y}) [grid col {cell_index(x)}, row {cell_index(y)}]"


def format_route(points) -> str:
    """Return a route as an arrow-separated list of coordinates."""
    return " -> ".join(f"({x},{y})" for x, y in points)


class DisplayManager:
    """Renders the map, status, order table and rider logs as text."""

    def _blank_canvas(self) -> list:
        """Return the base street/cell canvas."""
        return [
            ["#" if (row % 2 == 0 or col % 2 == 0) else "." for col in range(MAP_SIZE)]
            for row in range(MAP_SIZE)
        ]

    @staticmethod
    def _put(canvas, point, symbol: str) -> None:
        """Place a symbol on the canvas at a coordinate."""
        canvas[_to_index(point[1])][_to_index(point[0])] = symbol

    @staticmethod
    def _draw_route(canvas, route) -> None:
        """Draw connected axis-aligned segments of a route with '*'."""
        for start, end in zip(route, route[1:]):
            ax, ay = _to_index(start[0]), _to_index(start[1])
            bx, by = _to_index(end[0]), _to_index(end[1])
            for row in range(min(ay, by), max(ay, by) + 1):
                for col in range(min(ax, bx), max(ax, bx) + 1):
                    canvas[row][col] = "*"

    def render_map(self, riders=(), orders=(), route=None) -> str:
        """Render the ASCII map.

        Args:
            riders: Riders to draw as 'R'.
            orders: Orders whose restaurant ('S') and customer ('C') are
                drawn; completed orders are skipped.
            route: Optional list of points ``[start, wp1, wp2, ...]`` drawn
                as a connected line graph.

        Returns:
            Multi-line string containing the map and legend.
        """
        canvas = self._blank_canvas()
        if route:
            self._draw_route(canvas, route)
        for order in orders or ():
            if order.status == "completed":
                continue
            self._put(canvas, order.restaurant, "S")
            self._put(canvas, order.customer, "C")
        for rider in riders or ():
            self._put(canvas, rider.position, "R")
        header = "Map (x: 0-800 left->right, y: 0-800 top->bottom, streets every 100 units)"
        return "\n".join([header, LEGEND] + ["".join(row) for row in canvas])

    @staticmethod
    def render_status(funds: int, riders, time: int, issues=None) -> str:
        """Render the system snapshot.

        Args:
            funds: Current fund balance.
            riders: List of riders.
            time: Current simulated tick.
            issues: Optional list of consistency issues.

        Returns:
            Multi-line status text.
        """
        lines = [
            f"Simulated time: tick {time}",
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
        ]
        if not riders:
            lines.append("  (no riders yet)")
        for rider in riders:
            order_ids = ", ".join(f"#{o.id}" for o in rider.orders) or "none"
            lines.append(
                f"  Rider R{rider.rider_id}: {STATE_NAMES.get(rider.state, 'unknown')}"
                f" at {format_location(rider.position)}, speed {rider.speed},"
                f" orders: {order_ids}"
            )
        if issues:
            lines.append("Consistency issues:")
            lines.extend(f"  - {issue}" for issue in issues)
        return "\n".join(lines)

    @staticmethod
    def render_orders(orders) -> str:
        """Render the order table.

        Args:
            orders: Iterable of Order objects.

        Returns:
            Multi-line table text.
        """
        orders = list(orders)
        if not orders:
            return "No orders yet."
        lines = []
        for order in orders:
            taken = order.time_taken if order.time_taken is not None else "in progress"
            rider = f"R{order.rider_id}" if order.rider_id is not None else "unassigned"
            lines.append(
                f"Order #{order.id} | status: {order.status} | start tick: {order.start_time}"
                f" | restaurant: {format_location(order.restaurant)}"
                f" | customer: {format_location(order.customer)}"
                f" | distance: {order.distance} | time taken: {taken}"
                f" | rider: {rider}"
            )
        return "\n".join(lines)

    @staticmethod
    def render_rider_logs(riders) -> str:
        """Render every status-change entry of every rider.

        Args:
            riders: List of riders.

        Returns:
            Multi-line log text.
        """
        if not riders:
            return "No riders yet."
        lines = []
        for rider in riders:
            lines.append(f"Rider R{rider.rider_id} ({len(rider.log)} events):")
            for entry in rider.log:
                order = f"order #{entry['order_id']}" if entry["order_id"] else "-"
                lines.append(
                    f"  [tick {entry['time']}] {entry['event']} | {order}"
                    f" | pos ({entry['x']}, {entry['y']})"
                    f" | state {STATE_NAMES.get(entry['state'], 'unknown')}"
                )
        return "\n".join(lines)
