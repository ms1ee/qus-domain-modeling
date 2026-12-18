"""Status displays and ASCII map visualisation."""

import math

from order_model import CELL_SIZE, MAP_SIZE
from path_planner import PathPlanner

STATE_NAMES = {0: "idle", 1: "picking up", 2: "delivering"}
MAP_STEP = 50


def _segment_points(a, b, step=10):
    """Sample points along an axis-aligned segment from a to b."""
    x1, y1 = a
    x2, y2 = b
    dx = x2 - x1
    dy = y2 - y1
    total = abs(dx) + abs(dy)
    points = []
    for s in range(0, total + 1, step):
        if s <= abs(dx):
            px = x1 + (s if dx >= 0 else -s)
            py = y1
        else:
            px = x2
            rest = s - abs(dx)
            py = y1 + (rest if dy >= 0 else -rest)
        points.append((px, py))
    points.append((x2, y2))
    return points


class DisplayManager:
    """Renders status text, order/rider tables and the ASCII map.

    Attributes:
        map_symbols (dict[str, str]): Symbol mapping for the map.
    """

    def __init__(self):
        """Create the display manager with the standard symbol mapping."""
        self.map_symbols = {
            "R": "R",
            "S": "S",
            "C": "C",
            ".": ".",
            "#": "#",
            "*": "*",
        }

    def render_status(self, manager):
        """Return a snapshot of funds, time and every rider's state."""
        lines = [
            "=== System Status ===",
            f"Funds: {manager.funds}",
            f"Simulated time: {manager.simulated_time} tick(s)",
            f"Riders: {len(manager.riders)}",
            "Active orders: "
            f"{len(manager.order_manager.active_orders())}",
        ]
        for rider in manager.riders:
            order_ids = [o.id for o in rider.orders]
            state_name = STATE_NAMES.get(rider.state, "unknown")
            lines.append(
                f"  Rider R{rider.rider_id}: position=({rider.x}, {rider.y}) "
                f"status={state_name} orders={len(rider.orders)} {order_ids}")
        return "\n".join(lines)

    def render_orders(self, orders):
        """Return a table with the details of every order."""
        if not orders:
            return "No orders recorded."
        header = (f"{'ID':>4} {'start':>6} {'restaurant':>12} "
                  f"{'customer':>12} {'distance':>9} {'ticks':>6} "
                  f"{'rider':>6} status")
        lines = ["=== Orders ===", header]
        for order in orders:
            rider_text = (f"R{order.rider_id}"
                          if order.rider_id is not None else "-")
            taken = "-" if order.time_taken is None else str(order.time_taken)
            restaurant = str((order.restaurant_x, order.restaurant_y))
            customer = str((order.customer_x, order.customer_y))
            lines.append(
                f"{order.id:>4} {order.start_time:>6} {restaurant:>12} "
                f"{customer:>12} {order.distance:>9.1f} {taken:>6} "
                f"{rider_text:>6} {order.status}")
        return "\n".join(lines)

    def render_riders(self, riders):
        """Return the status change log of every rider."""
        lines = ["=== Rider Status Log ==="]
        if not riders:
            lines.append("No riders.")
        for rider in riders:
            state_name = STATE_NAMES.get(rider.state, "unknown")
            lines.append(f"Rider R{rider.rider_id} (speed {rider.speed}, "
                         f"now {state_name}, orders {len(rider.orders)}):")
            if not rider.log:
                lines.append("  (no records)")
            for entry in rider.log:
                order_text = ("-" if entry["order_id"] is None
                              else f"#{entry['order_id']}")
                entry_state = STATE_NAMES.get(entry["state"], "unknown")
                time_text = str(entry["time"])
                lines.append(
                    f"  t={time_text:<4} {entry['event']:<22} "
                    f"order={order_text:<5} at ({entry['x']}, {entry['y']}) "
                    f"state={entry_state}")
        return "\n".join(lines)

    def describe_route(self, rider, waypoints):
        """Describe a planned route with speed and estimated time.

        Args:
            rider: Rider that will travel the route.
            waypoints: Waypoints after the rider's current position.

        Returns:
            tuple[str, int]: Multi-line description and ETA in ticks.
        """
        start = (rider.x, rider.y)
        distance = PathPlanner.route_length(start, waypoints)
        speed = max(1, rider.speed)
        eta = math.ceil(distance / speed) if distance else 0
        path_text = " -> ".join(f"({x},{y})" for x, y in waypoints)
        lines = [
            f"Route for R{rider.rider_id}: {start} -> {path_text}",
            f"Speed: {rider.speed} units/tick",
            f"Distance: {distance} units",
            f"Estimated time: {eta} tick(s)",
        ]
        return "\n".join(lines), eta

    def render_map(self, riders, orders, route=None):
        """Render the 8x8 street grid as ASCII art.

        The canvas has one character per 50 map units, so street lines are
        drawn as '#', cell centers as '.', restaurants as 'S', customers as
        'C', riders as 'R' and an optional route as '*'.

        Args:
            riders: Riders to plot.
            orders: Orders whose restaurant/customer points are plotted.
            route: Optional list of (x, y) points forming a route.

        Returns:
            str: The rendered map with a legend.
        """
        n = MAP_SIZE // MAP_STEP + 1
        canvas = []
        for row in range(n):
            y = (n - 1 - row) * MAP_STEP
            line = []
            for col in range(n):
                x = col * MAP_STEP
                if PathPlanner.is_street(x, y):
                    line.append(self.map_symbols["#"])
                else:
                    line.append(self.map_symbols["."])
            canvas.append(line)

        def put(x, y, symbol, only_over=None):
            col = round(x / MAP_STEP)
            row = n - 1 - round(y / MAP_STEP)
            if 0 <= row < n and 0 <= col < n:
                if only_over is None or canvas[row][col] in only_over:
                    canvas[row][col] = symbol

        if route and len(route) > 1:
            for a, b in zip(route, route[1:]):
                for px, py in _segment_points(a, b):
                    put(px, py, self.map_symbols["*"], only_over=("#", "."))

        for order in orders:
            if order.status == "completed":
                continue
            put(order.restaurant_x, order.restaurant_y,
                self.map_symbols["S"])
            put(order.customer_x, order.customer_y, self.map_symbols["C"])

        for rider in riders:
            put(rider.x, rider.y, self.map_symbols["R"])

        lines = ["=== Map (1 char = 50 units, cell size "
                 f"{CELL_SIZE}) ==="]
        for row in range(n):
            y = (n - 1 - row) * MAP_STEP
            label = f"{y:>4}" if y % CELL_SIZE == 0 else "    "
            lines.append(f"{label} " + "".join(canvas[row]))
        lines.append("     x: 0 (left) .. 800 (right)")
        lines.append("Legend: R=Rider S=Restaurant C=Customer "
                     ".=cell center #=street *=route")
        return "\n".join(lines)
