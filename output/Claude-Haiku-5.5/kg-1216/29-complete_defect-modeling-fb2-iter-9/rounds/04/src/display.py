"""Status display and ASCII map visualisation.

Map symbols:
    'R' rider, 'S' restaurant, 'C' customer, '.' empty cell centre,
    '#' street segment used by a route, ' ' unused street gap.
"""

import logging

import globalvar
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.display")

STATE_NAMES = {0: "idle", 1: "picking up", 2: "delivering"}


class DisplayManager:
    """Builds human-readable reports and the ASCII map."""

    def __init__(self):
        """Read grid geometry from the configuration."""
        cfg = globalvar.get_value("config")
        self.cell = int(cfg["cell_size"])
        self.dim = int(cfg["grid_dimension"])
        self.canvas_size = 2 * self.dim - 1
        self.half = self.cell // 2

    def to_canvas(self, x, y):
        """Convert a map coordinate to canvas (row, col) indices.

        Cell centres land on even canvas indices; points between centres
        land on odd indices, forming the street segments.
        """
        col = round((x - self.half) * 2 / self.cell)
        row = round((y - self.half) * 2 / self.cell)
        col = min(max(col, 0), self.canvas_size - 1)
        row = min(max(row, 0), self.canvas_size - 1)
        return row, col

    def render_map(self, markers, segments=None):
        """Render the ASCII map.

        Args:
            markers: Dict mapping (x, y) to a single-character symbol.
            segments: Optional list of polylines; each polyline is a list of
                (x, y) points whose consecutive axis-aligned pairs are drawn
                as '#' street segments.

        Returns:
            Multi-line string containing the map with row/column labels.
        """
        n = self.canvas_size
        canvas = [[" "] * n for _ in range(n)]
        for r in range(0, n, 2):
            for c in range(0, n, 2):
                canvas[r][c] = "."
        for segment in segments or []:
            for (x1, y1), (x2, y2) in zip(segment, segment[1:]):
                r1, c1 = self.to_canvas(x1, y1)
                r2, c2 = self.to_canvas(x2, y2)
                if r1 == r2:
                    for c in range(min(c1, c2), max(c1, c2) + 1):
                        if canvas[r1][c] in (" ", "."):
                            canvas[r1][c] = "#"
                elif c1 == c2:
                    for r in range(min(r1, r2), max(r1, r2) + 1):
                        if canvas[r][c1] in (" ", "."):
                            canvas[r][c1] = "#"
        for (x, y), symbol in markers.items():
            r, c = self.to_canvas(x, y)
            canvas[r][c] = symbol

        header = [" "] * (2 * n - 1)
        for k in range(self.dim):
            header[4 * k] = str(k)
        lines = ["   " + "".join(header).rstrip()]
        for r in range(n):
            label = f"{r // 2:<2} " if r % 2 == 0 else "   "
            lines.append(label + " ".join(canvas[r]))
        return "\n".join(lines)

    def build_markers(self, riders, orders):
        """Collect map markers and route segments for riders and orders.

        Args:
            riders: Iterable of Rider objects.
            orders: Iterable of Order objects (completed ones are skipped).

        Returns:
            Tuple (markers dict, segments list).
        """
        markers = {}
        for order in orders:
            if order.status == "completed":
                continue
            markers.setdefault(order.restaurant_cell, "S")
            markers.setdefault(order.customer_cell, "C")
        segments = []
        for rider in riders:
            markers[(rider.x, rider.y)] = "R"
            if rider.route:
                segments.append([(rider.x, rider.y)] + list(rider.route))
        return markers, segments

    def format_map(self, riders, orders):
        """Return the full map view with legend for current riders and orders."""
        markers, segments = self.build_markers(riders, orders)
        legend = "Legend: R=rider S=restaurant C=customer .=cell centre #=street"
        return self.render_map(markers, segments) + "\n" + legend

    def format_order_submission(self, order, rider, new_riders, route, speed):
        """Describe the result of a `start` command.

        Args:
            order: The created Order.
            rider: Assigned Rider, or None if the order was queued.
            new_riders: List of riders recruited during this command.
            route: Waypoint list starting at the rider's position, covering
                the restaurant then the customer.
            speed: Rider speed used for the time estimate.

        Returns:
            Multi-line report string.
        """
        rcx, rcy = order.restaurant_cell
        ccx, ccy = order.customer_cell
        lines = [
            f"Order #{order.id} received.",
            f"  Restaurant input: ({order.restaurant_x}, {order.restaurant_y}) "
            f"-> grid centre ({rcx}, {rcy})",
            f"  Customer input:   ({order.customer_x}, {order.customer_y}) "
            f"-> grid centre ({ccx}, {ccy})",
        ]
        if new_riders:
            ids = ", ".join(f"#{r.rider_id}" for r in new_riders)
            lines.append(f"  New rider added: {ids}")
        else:
            lines.append("  No new rider added.")
        if rider is None:
            lines.append("  No rider available; order is queued until a rider is free.")
            return "\n".join(lines)
        distance = PathPlanner.route_length(route)
        ticks = PathPlanner.estimate_ticks(distance, speed)
        lines.append(f"  Assigned rider: #{rider.rider_id} (state: {STATE_NAMES.get(rider.state, '?')})")
        lines.append(f"  Speed: {speed} units/tick")
        lines.append(f"  Route distance: {distance} units, estimated time: {ticks} ticks")
        markers, segments = self.build_markers([rider], [order])
        markers.setdefault(order.restaurant_cell, "S")
        markers.setdefault(order.customer_cell, "C")
        markers[(rider.x, rider.y)] = "R"
        lines.append("Route map:")
        lines.append(self.render_map(markers, [list(route)]))
        return "\n".join(lines)

    def format_status(self, system, pending_count):
        """Return a snapshot of funds, time and every rider."""
        riders = system.riders
        lines = [
            f"Simulated time: tick {system.tick}",
            f"System funds: {system.funds}",
            f"Riders: {len(riders)}",
            f"Pending orders: {pending_count}",
        ]
        for rider in riders:
            order_text = ", ".join(f"#{o.id}({o.status})" for o in rider.orders) or "none"
            lines.append(
                f"  Rider #{rider.rider_id} | state: {rider.state_name} | "
                f"pos: ({rider.x}, {rider.y}) | speed: {rider.speed} | "
                f"orders: {order_text}"
            )
        return "\n".join(lines)

    def format_orders(self, orders):
        """Return a table of all orders with their efficiency data."""
        if not orders:
            return "No orders have been placed."
        lines = [
            "ID   Start  Restaurant   Customer     Distance  Taken  Status        Rider"
        ]
        for o in orders:
            taken = "-" if o.time_taken is None else str(o.time_taken)
            rider = "-" if o.rider_id is None else f"#{o.rider_id}"
            lines.append(
                f"{o.id:<4} {o.start_time:<6} "
                f"({o.restaurant_x},{o.restaurant_y})".ljust(31)
                + f"({o.customer_x},{o.customer_y})".ljust(13)
                + f"{o.distance:<9} {taken:<6} {o.status:<13} {rider}"
            )
        return "\n".join(lines)

    def format_rider_logs(self, riders):
        """Return every recorded status change for all riders."""
        if not riders:
            return "No riders exist."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} ({len(rider.log)} events):")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"  t={entry['tick']:<5} {entry['event']:<22} order={order:<5} "
                    f"pos=({entry['x']}, {entry['y']}) "
                    f"state={STATE_NAMES.get(entry['state'], '?')}"
                )
        return "\n".join(lines)
