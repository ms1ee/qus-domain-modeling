"""Status displays and ASCII map visualisation."""

import constants as C

ROAD_H = "-"
ROAD_V = "|"
INTERSECTION = "+"
EMPTY = "."
RESTAURANT = "M"
CUSTOMER = "C"
RIDER = "@"
ROUTE = "*"

ROAD_SYMBOLS = (ROAD_H, ROAD_V, INTERSECTION, ROUTE)


class DisplayManager:
    """Renders the map, status tables, orders and rider logs as text.

    The 800x800 map is drawn on a 17x17 character canvas where each character
    represents a 50x50 unit block. Street intersections (restaurant and
    customer candidates) fall on even canvas positions.
    """

    UNIT = 50
    SIZE = C.MAP_SIZE // UNIT  # 16 units -> 17 canvas positions

    def to_canvas(self, x, y):
        """Convert map coordinates to canvas ``(column, row)``."""
        half = self.UNIT // 2
        col = min(max((x + half) // self.UNIT, 0), self.SIZE)
        row = min(max((C.MAP_SIZE - y + half) // self.UNIT, 0), self.SIZE)
        return col, row

    def _base_canvas(self):
        """Return the street network canvas."""
        count = self.SIZE + 1
        canvas = [[EMPTY] * count for _ in range(count)]
        for row in range(count):
            for col in range(count):
                if row % 2 == 0 and col % 2 == 0:
                    canvas[row][col] = INTERSECTION
                elif row % 2 == 0:
                    canvas[row][col] = ROAD_H
                elif col % 2 == 0:
                    canvas[row][col] = ROAD_V
        return canvas

    def _draw_path(self, canvas, points):
        """Draw straight route segments between consecutive points."""
        for start, end in zip(points, points[1:]):
            c1, r1 = self.to_canvas(*start)
            c2, r2 = self.to_canvas(*end)
            if c1 == c2:
                cells = [(c1, r) for r in range(min(r1, r2), max(r1, r2) + 1)]
            elif r1 == r2:
                cells = [(c, r1) for c in range(min(c1, c2), max(c1, c2) + 1)]
            else:
                continue
            for col, row in cells:
                if canvas[row][col] in ROAD_SYMBOLS:
                    canvas[row][col] = ROUTE

    def render_map(self, riders=(), orders=(), routes=()):
        """Render the map with riders, active orders and routes.

        Args:
            riders: Riders to display.
            orders: Orders whose restaurant and customer should be shown;
                completed orders are skipped.
            routes: Iterable of point lists (start point followed by waypoints).

        Returns:
            Multi-line string containing the map and a legend.
        """
        canvas = self._base_canvas()
        for points in routes:
            if len(points) > 1:
                self._draw_path(canvas, points)

        for order in orders:
            if order.status == C.ORDER_COMPLETED:
                continue
            col, row = self.to_canvas(*order.restaurant_pos)
            canvas[row][col] = RESTAURANT
            col, row = self.to_canvas(*order.customer_pos)
            canvas[row][col] = CUSTOMER

        for rider in riders:
            col, row = self.to_canvas(rider.x, rider.y)
            canvas[row][col] = RIDER

        lines = []
        for row in range(self.SIZE + 1):
            y_value = C.MAP_SIZE - row * self.UNIT
            label = f"{y_value:>4} " if row % 2 == 0 else "     "
            lines.append(label + " ".join(canvas[row]))
        lines.append("")
        lines.append("x: 0 (left) .. 800 (right)   y: 0 (bottom) .. 800 (top)")
        lines.append("Legend: M restaurant  C customer  @ rider  "
                     "* route  + intersection  - | street  . empty")
        if riders:
            lines.append("Riders:")
            for rider in riders:
                lines.append(f"  #{rider.rider_id} at ({rider.x}, {rider.y}) "
                             f"{rider.state_name}")
        return "\n".join(lines)

    def render_preview(self, rider, points, order):
        """Render the planned route of ``rider`` for ``order``.

        Args:
            rider: Assigned rider.
            points: Waypoints of the preview route (start excluded).
            order: The newly accepted order.

        Returns:
            Map string showing the route as a connected line graph.
        """
        route = [(rider.x, rider.y)] + list(points)
        return self.render_map(riders=[rider], orders=[order], routes=[route])

    @staticmethod
    def _table(headers, rows):
        """Format rows as an aligned text table."""
        texts = [[str(cell) for cell in row] for row in rows]
        widths = [len(h) for h in headers]
        for row in texts:
            for index, cell in enumerate(row):
                widths[index] = max(widths[index], len(cell))
        lines = ["  ".join(h.ljust(w) for h, w in zip(headers, widths)),
                 "  ".join("-" * w for w in widths)]
        for row in texts:
            lines.append("  ".join(c.ljust(w) for c, w in zip(row, widths)))
        return "\n".join(lines)

    def render_status(self, funds, sim_time, riders):
        """Render the system snapshot.

        Args:
            funds: Current system funds.
            sim_time: Simulated tick.
            riders: List of riders.

        Returns:
            Multi-line status text.
        """
        lines = ["=== System Status ===",
                 f"Simulated time : {sim_time} tick(s)",
                 f"System funds   : {funds}",
                 f"Rider count    : {len(riders)}"]
        if not riders:
            lines.append("No riders recruited yet.")
            return "\n".join(lines)
        rows = []
        for rider in riders:
            rows.append([f"#{rider.rider_id}", f"({rider.x}, {rider.y})",
                         rider.state_name, rider.speed, len(rider.orders),
                         ", ".join(str(o.id) for o in rider.orders) or "-"])
        lines.append(self._table(
            ["Rider", "Position", "Status", "Speed", "Orders", "Order IDs"],
            rows))
        for rider in riders:
            for order in rider.orders:
                lines.append(
                    f"  Rider #{rider.rider_id} order #{order.id} "
                    f"[{order.status}] restaurant {order.restaurant_pos} "
                    f"-> customer {order.customer_pos}")
        return "\n".join(lines)

    def render_orders(self, orders):
        """Render the order history table.

        Args:
            orders: Iterable of Order objects.

        Returns:
            Multi-line text table.
        """
        orders = list(orders)
        if not orders:
            return "No orders yet."
        rows = []
        for order in orders:
            time_taken = order.time_taken if order.time_taken is not None else "-"
            rider = f"#{order.rider_id}" if order.rider_id is not None else "-"
            rows.append([order.id, order.start_time, order.restaurant_pos,
                         order.customer_pos, order.distance, time_taken,
                         rider, order.status])
        return self._table(
            ["ID", "Start", "Restaurant", "Customer", "Distance", "Time",
             "Rider", "Status"], rows)

    def render_rider_logs(self, riders):
        """Render every recorded rider status change in time order.

        Args:
            riders: Iterable of Rider objects.

        Returns:
            Multi-line text table.
        """
        entries = []
        for rider in riders:
            entries.extend(rider.log)
        if not entries:
            return "No rider events recorded."
        entries.sort(key=lambda e: (e["time"], e["rider_id"]))
        rows = []
        for entry in entries:
            order_text = "-" if entry["order_id"] is None else entry["order_id"]
            rows.append([entry["time"], f"#{entry['rider_id']}",
                         entry["event"], order_text,
                         f"({entry['x']}, {entry['y']})",
                         C.STATE_NAMES.get(entry["state"], "unknown")])
        return self._table(
            ["Time", "Rider", "Event", "Order", "Position", "State"], rows)
