"""Status display and ASCII map rendering.

Map legend:
    R  rider          S  restaurant       C  customer
    .  empty block    #  street cell
    -  |  planned route segments (connected line graph)
"""

import logging

from order_model import STATUS_COMPLETED
from path_planner import PathPlanner
from rider import STATE_NAMES

logger = logging.getLogger(__name__)


class DisplayManager:
    """Renders system status, order tables, rider logs, and the ASCII map."""

    SYMBOL_RIDER = "R"
    SYMBOL_RESTAURANT = "S"
    SYMBOL_CUSTOMER = "C"
    SYMBOL_EMPTY = "."
    SYMBOL_STREET = "#"
    ROUTE_HORIZONTAL = "-"
    ROUTE_VERTICAL = "|"

    def __init__(self, system):
        """Create a display bound to a system manager.

        Args:
            system: The :class:`SystemManager` to display.
        """
        self.system = system
        self.grid = system.grid_map
        self.symbol_set = "RSC.#"

    def render_status(self):
        """Return a snapshot of funds, riders, and their orders."""
        sysm = self.system
        riders = sysm.riders
        busy = sum(1 for r in riders if r.orders)
        lines = [
            "=== System Status ===",
            f"Simulated time : {sysm.simulated_time} tick(s)",
            f"System funds   : {sysm.funds}",
            f"Rider count    : {len(riders)} (busy {busy}, idle {len(riders) - busy})",
            f"Pending orders : {len(sysm.order_manager.pending)}",
        ]
        for rider in riders:
            special = "yes" if rider.special_case else "no"
            lines.append(
                f"- Rider #{rider.rider_id}: position=({rider.x},{rider.y}) "
                f"state={rider.state_name} speed={rider.speed} "
                f"special_case={special} distance={rider.total_distance}")
            if not rider.orders:
                lines.append("    orders: none")
            for order in rider.orders:
                lines.append(
                    f"    order #{order.id} [{order.status}] "
                    f"restaurant=({order.restaurant_x},{order.restaurant_y}) "
                    f"customer=({order.customer_x},{order.customer_y})")
        return "\n".join(lines)

    def render_orders(self):
        """Return a table with details for every order."""
        orders = self.system.order_manager.orders
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Dist':>5} {'Taken':>6} {'Rider':>6} {'Status':<12}")
        lines = ["=== Orders ===", header, "-" * len(header)]
        for order in orders:
            rest = f"({order.input_coords[0]},{order.input_coords[1]})"
            cust = f"({order.input_coords[2]},{order.input_coords[3]})"
            taken = "-" if order.time_taken is None else str(order.time_taken)
            rider = "-" if order.rider_id is None else f"#{order.rider_id}"
            lines.append(
                f"{order.id:>4} {order.start_time:>6} {rest:>12} {cust:>12} "
                f"{order.distance:>5} {taken:>6} {rider:>6} {order.status:<12}")
        return "\n".join(lines)

    def render_rider_log(self):
        """Return every recorded status change for all riders."""
        lines = ["=== Rider Records ==="]
        if not self.system.riders:
            lines.append("No riders.")
        for rider in self.system.riders:
            lines.append(f"Rider #{rider.rider_id}:")
            for entry in rider.log:
                oid = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                state = STATE_NAMES.get(entry["state"], entry["state"])
                lines.append(
                    f"  t={entry['time']:>5}  {entry['event']:<22} "
                    f"order={oid:<5} at ({entry['x']},{entry['y']}) state={state}")
        return "\n".join(lines)

    def projected_route(self, rider, order):
        """Plan the route a rider would follow for ``order`` from its current position.

        Args:
            rider: The rider receiving the order.
            order: The order to deliver.

        Returns:
            A :class:`path_planner.Route`.
        """
        planner = PathPlanner(self.grid)
        stops = [(order.restaurant_pos, "merchant"), (order.customer_pos, "customer")]
        return planner.plan_route((rider.x, rider.y), stops, speed=rider.speed)

    def render_route(self, rider, order, route):
        """Return a description of a rider's route, including the ASCII map.

        Args:
            rider: The assigned rider.
            order: The assigned order.
            route: The planned :class:`Route`.
        """
        special = "yes" if route.special_case else "no"
        header = [
            f"Route for rider #{rider.rider_id} / order #{order.id}",
            f"Rider speed: {rider.speed} units/tick",
            f"Route distance: {route.distance} units, estimated time: "
            f"{route.estimated_time} tick(s)",
            f"Straight-line special case: {special}",
        ]
        return "\n".join(header + [
            self.render_map(routes=[((rider.x, rider.y), route.waypoints)])])

    def render_map(self, routes=None):
        """Render the 8x8 grid as an ASCII map.

        Args:
            routes: Optional list of ``(start, waypoints)`` pairs drawn as
                connected line segments.

        Returns:
            Multi-line string containing the map and legend.
        """
        grid = self.grid
        rows = 2 * grid.height - 1
        cols = 2 * grid.width - 1
        canvas = [[" "] * cols for _ in range(rows)]
        for gx in range(grid.width):
            for gy in range(grid.height):
                symbol = self.SYMBOL_STREET if grid.is_street(gx, gy) else self.SYMBOL_EMPTY
                canvas[2 * gy][2 * gx] = symbol

        for start, waypoints in routes or []:
            current = start
            for x, y, _label in waypoints:
                self._draw_segment(canvas, current, (x, y))
                current = (x, y)

        active = self.system.order_manager.active_orders()
        for order in active:
            gx, gy = grid.to_grid(*order.customer_pos)
            canvas[2 * gy][2 * gx] = self.SYMBOL_CUSTOMER
        for order in active:
            gx, gy = grid.to_grid(*order.restaurant_pos)
            canvas[2 * gy][2 * gx] = self.SYMBOL_RESTAURANT
        for rider in self.system.riders:
            gx, gy = grid.to_grid(rider.x, rider.y)
            canvas[2 * gy][2 * gx] = self.SYMBOL_RIDER

        lines = ["   " + "".join(str(c // 2) if c % 2 == 0 else " " for c in range(cols))]
        for r in range(rows):
            label = str(r // 2) if r % 2 == 0 else " "
            lines.append(f"{label:>2} " + "".join(canvas[r]))
        lines.append("Legend: R=Rider S=Restaurant C=Customer #=Street .=Empty "
                     "-,|=Route (columns=x grid index, rows=y grid index)")
        return "\n".join(lines)

    def _draw_segment(self, canvas, a, b):
        """Draw a straight connector between two points on the canvas."""
        ax, ay = self.grid.to_grid(*a)
        bx, by = self.grid.to_grid(*b)
        if ay == by and ax != bx:
            row = 2 * ay
            for c in range(2 * min(ax, bx) + 1, 2 * max(ax, bx)):
                canvas[row][c] = self.ROUTE_HORIZONTAL
        elif ax == bx and ay != by:
            col = 2 * ax
            for r in range(2 * min(ay, by) + 1, 2 * max(ay, by)):
                canvas[r][col] = self.ROUTE_VERTICAL

    def render_orders_summary(self):
        """Return a one-line count of completed and active orders."""
        orders = self.system.order_manager.orders
        done = sum(1 for o in orders if o.status == STATUS_COMPLETED)
        return f"Orders: {len(orders)} total, {done} completed, {len(orders) - done} open"
