"""Status display and ASCII map visualisation."""

import config
from rider import STATE_NAMES

# Canvas resolution: one character per 50 units, so the 800-unit map becomes
# a 17x17 character canvas where even indices are street intersections.
_STEP = 50


class DisplayManager:
    """Renders the map, rider status, order list and rider logs as text.

    Attributes:
        system (SystemManager): The system being displayed.
        map_symbols (dict): Symbol used for each map element.
    """

    def __init__(self, system):
        self.system = system
        self.map_symbols = {
            "empty": " ",
            "street_h": "-",
            "street_v": "|",
            "intersection": "+",
            "restaurant": "M",
            "customer": "C",
            "route": "*",
        }

    # ------------------------------------------------------------------
    # Map
    # ------------------------------------------------------------------
    @staticmethod
    def _index(value):
        """Map a coordinate in 0-800 to a canvas index in 0-16."""
        return min(max((value + _STEP // 2) // _STEP, 0), 16)

    def _put(self, canvas, x, y, symbol):
        """Place a symbol on the canvas at map coordinates (x, y)."""
        size = len(canvas)
        col = self._index(x)
        row = (size - 1) - self._index(y)
        canvas[row][col] = symbol

    @staticmethod
    def _segment_points(start, end):
        """Return intermediate canvas sample points along an axis-aligned segment."""
        (x0, y0), (x1, y1) = start, end
        points = []
        if x0 != x1:
            step = _STEP if x1 > x0 else -_STEP
            points.extend((x, y0) for x in range(x0 + step, x1 + step, step))
        elif y0 != y1:
            step = _STEP if y1 > y0 else -_STEP
            points.extend((x0, y) for y in range(y0 + step, y1 + step, step))
        return points

    def render_map(self, route=None):
        """Render the 8x8 grid map as ASCII art.

        Args:
            route (list[tuple[int, int]] | None): Optional polyline to draw,
                starting with the origin point.

        Returns:
            str: Multi-line map with a y-axis label on each row.
        """
        size = config.GRID_DIMENSION * 2 + 1
        canvas = [[self.map_symbols["empty"]] * size for _ in range(size)]
        dim = config.GRID_DIMENSION

        # Streets and intersections.
        for xi in range(dim + 1):
            for yi in range(dim + 1):
                self._put(canvas, xi * 100, yi * 100,
                          self.map_symbols["intersection"])
        for yi in range(dim + 1):
            for xi in range(dim):
                self._put(canvas, xi * 100 + 50, yi * 100,
                          self.map_symbols["street_h"])
        for xi in range(dim + 1):
            for yi in range(dim):
                self._put(canvas, xi * 100, yi * 100 + 50,
                          self.map_symbols["street_v"])

        # Route polyline.
        if route:
            for start, end in zip(route, route[1:]):
                for point in self._segment_points(start, end):
                    self._put(canvas, point[0], point[1],
                              self.map_symbols["route"])
            for point in route:
                if point[0] % 100 == 0 and point[1] % 100 == 0:
                    self._put(canvas, point[0], point[1],
                              self.map_symbols["route"])

        # Orders (restaurants and customers).
        for order in self.system.orders:
            if order.status == order.STATUS_COMPLETED:
                continue
            self._put(canvas, order.res_pos[0], order.res_pos[1],
                      self.map_symbols["restaurant"])
            self._put(canvas, order.cus_pos[0], order.cus_pos[1],
                      self.map_symbols["customer"])

        # Riders (last digit of their ID).
        for rider in self.system.riders:
            self._put(canvas, rider.x, rider.y, str(rider.rider_id % 10))

        lines = []
        for row_index, row in enumerate(canvas):
            y_label = 800 - 50 * row_index
            lines.append(f"{y_label:>4} " + "".join(row))
        lines.append("     x: 0 .. 800 (one column = 50 units, top row y=800)")
        lines.append("     Legend: M=restaurant C=customer +=intersection "
                     "-,|=street *=route 0-9=riders")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Text reports
    # ------------------------------------------------------------------
    def render_status(self):
        """Render funds, rider list and consistency status."""
        system = self.system
        riders = system.riders
        counts = {name: 0 for name in STATE_NAMES.values()}
        for rider in riders:
            counts[rider.state_name] = counts.get(rider.state_name, 0) + 1
        lines = [
            f"System funds : {system.funds}",
            f"Simulated tick: {system.tick}",
            f"Riders       : {len(riders)} (idle {counts['idle']}, "
            f"picking up {counts['picking up']}, "
            f"delivering {counts['delivering']})",
        ]
        for rider in riders:
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider {rider.rider_id}: position=({rider.x}, {rider.y}) "
                f"state={rider.state_name} speed={rider.speed} "
                f"orders={len(rider.orders)} {order_ids} "
                f"special_case={rider.special_case}")
        problems = system.check_consistency()
        if problems:
            lines.append("Consistency: " + "; ".join(problems))
        else:
            lines.append("Consistency: OK")
        return "\n".join(lines)

    def render_orders(self):
        """Render the details of every order."""
        orders = system_orders = self.system.orders
        if not orders:
            return "No orders yet."
        lines = []
        for order in system_orders:
            lines.append(
                f"Order {order.id}: status={order.status} "
                f"start_time={order.start_time} "
                f"restaurant={order.res_pos} customer={order.cus_pos} "
                f"distance={order.distance} time_taken={order.time_taken} "
                f"rider={order.rider_id}")
        return "\n".join(lines)

    def render_rider_log(self):
        """Render every recorded status change of every rider."""
        lines = []
        for rider in self.system.riders:
            for entry in rider.log:
                order_text = entry["order_id"] if entry["order_id"] is not None \
                    else "-"
                lines.append(
                    f"[t={entry['time']}] Rider {rider.rider_id} "
                    f"{entry['event']} order={order_text} "
                    f"at ({entry['x']}, {entry['y']}) "
                    f"state={STATE_NAMES.get(entry['state'], 'unknown')}")
        if not lines:
            return "No rider events recorded."
        return "\n".join(lines)

    def render_assignment(self, result):
        """Render the outcome of the ``start`` command.

        Args:
            result (dict): Return value of ``SystemManager.submit_order``.

        Returns:
            str: Human readable assignment report with a route map.
        """
        order = result["order"]
        rider = result["rider"]
        route_points = [result["start"]] + list(result["route"])
        lines = [
            f"Order {order.id} assigned to rider {rider.rider_id}.",
            f"Restaurant grid point : {result['restaurant']}",
            f"Customer grid point   : {result['customer']}",
            f"New rider recruited   : {'yes' if result['new_rider'] else 'no'}"
            f" (funds left: {self.system.funds})",
            f"Rider speed: {rider.speed} units/tick   "
            f"Estimated time: {result['estimated_time']} tick(s)   "
            f"Route distance: {order.distance} units",
            "Route map:",
            self.render_map(route=route_points),
        ]
        return "\n".join(lines)
