"""Status displays, ASCII map rendering and log formatting."""

import config
from order_model import COMPLETED


class DisplayManager:
    """Builds text output for the command-line interface.

    The ASCII map uses one character per half cell. Grid intersections (cell
    centers) appear at even positions, streets ('#') connect neighbouring
    intersections, and entities are drawn on top:
    ``R`` rider, ``S`` restaurant, ``C`` customer, ``.`` empty intersection,
    ``#`` street, and ``-``, ``|``, ``+`` for a route line segment graph.
    """

    def __init__(self):
        """Create a display manager for the 8x8 grid."""
        self.size = 2 * config.GRID_SIZE - 1

    def _to_canvas(self, point) -> tuple:
        """Convert a map coordinate to a canvas ``(column, row)`` pair.

        Args:
            point: Coordinate ``(x, y)`` in units.

        Returns:
            Tuple ``(col, row)`` clamped to the canvas.
        """
        half = config.CELL_SIZE // 2
        offset = config.CELL_CENTER_OFFSET
        col = int(round((point[0] - offset) / half))
        row = int(round((point[1] - offset) / half))
        col = max(0, min(self.size - 1, col))
        row = max(0, min(self.size - 1, row))
        return col, row

    def _blank_canvas(self) -> list:
        """Return a canvas with intersections and streets drawn."""
        canvas = []
        for row in range(self.size):
            line = []
            for col in range(self.size):
                if row % 2 == 0 and col % 2 == 0:
                    line.append(".")
                elif row % 2 == 0 or col % 2 == 0:
                    line.append("#")
                else:
                    line.append(" ")
            canvas.append(line)
        return canvas

    @staticmethod
    def _mark_route(canvas, col, row, char) -> None:
        """Draw one route cell without destroying entity symbols."""
        current = canvas[row][col]
        if current in ".+":
            canvas[row][col] = "+"
        elif current in "#- |":
            canvas[row][col] = char

    def _draw_route(self, canvas, trail) -> None:
        """Draw connected line segments through the visited positions.

        Args:
            canvas: Mutable 2D list of characters.
            trail: Ordered list of ``(x, y)`` positions.
        """
        points = [self._to_canvas(p) for p in trail]
        for (c1, r1), (c2, r2) in zip(points, points[1:]):
            if r1 == r2:
                for col in range(min(c1, c2), max(c1, c2) + 1):
                    self._mark_route(canvas, col, r1, "-")
            elif c1 == c2:
                for row in range(min(r1, r2), max(r1, r2) + 1):
                    self._mark_route(canvas, c1, row, "|")
            else:
                for col in range(min(c1, c2), max(c1, c2) + 1):
                    self._mark_route(canvas, col, r1, "-")
                for row in range(min(r1, r2), max(r1, r2) + 1):
                    self._mark_route(canvas, c2, row, "|")
        if points:
            col, row = points[0]
            self._mark_route(canvas, col, row, "+")

    def _render_canvas(self, canvas) -> str:
        """Convert the canvas into labelled text lines.

        Args:
            canvas: 2D list of characters.

        Returns:
            Multi-line string with grid labels and a legend.
        """
        header = "    " + "".join(
            str(col // 2) if col % 2 == 0 else " " for col in range(self.size))
        lines = [header]
        for row in range(self.size):
            label = str(row // 2) if row % 2 == 0 else " "
            lines.append(f"  {label} " + "".join(canvas[row]))
        lines.append("Legend: R rider  S restaurant  C customer  "
                     ". intersection  # street  - | + route")
        return "\n".join(lines)

    def render_map(self, riders=(), orders=(), trail=None) -> str:
        """Render the 8x8 ASCII map with riders, orders and an optional route.

        Args:
            riders: Riders to draw as ``R``.
            orders: Orders whose restaurant (``S``) and customer (``C``)
                positions should be drawn.
            trail: Optional list of ``(x, y)`` positions drawn as a route.

        Returns:
            The rendered map as a multi-line string.
        """
        canvas = self._blank_canvas()
        if trail:
            self._draw_route(canvas, trail)
        for order in orders:
            col, row = self._to_canvas(order.res_pos)
            canvas[row][col] = "S"
            col, row = self._to_canvas(order.cus_pos)
            canvas[row][col] = "C"
        for rider in riders:
            col, row = self._to_canvas(rider.position)
            canvas[row][col] = "R"
        return self._render_canvas(canvas)

    def render_status(self, snapshot: dict) -> str:
        """Render the system snapshot (funds, riders and their orders).

        Args:
            snapshot: Dictionary produced by ``SystemManager.snapshot``.

        Returns:
            Multi-line status text.
        """
        lines = [
            f"System funds : {snapshot['funds']}",
            f"Sim tick     : {snapshot['tick']}",
            f"Rider count  : {snapshot['rider_count']}",
        ]
        if not snapshot["riders"]:
            lines.append("  (no riders yet)")
        for rider in snapshot["riders"]:
            orders = ", ".join(str(i) for i in rider["orders"]) or "none"
            lines.append(
                f"  Rider #{rider['rider_id']:<3} {rider['state_name']:<11} "
                f"position ({rider['x']}, {rider['y']})  "
                f"speed {rider['speed']}  orders: {orders}")
        return "\n".join(lines)

    def render_orders(self, orders) -> str:
        """Render a table of all orders with timing and efficiency data.

        Args:
            orders: Iterable of :class:`order_model.Order`.

        Returns:
            Multi-line table text.
        """
        orders = list(orders)
        if not orders:
            return "No orders recorded yet."
        header = (f"{'ID':>4} {'Status':<11} {'Start':>6} {'Restaurant':<12} "
                  f"{'Customer':<12} {'Dist':>6} {'Time':>6} {'Rider':>6}")
        lines = [header, "-" * len(header)]
        for order in orders:
            taken = order.time_taken if order.time_taken is not None else "-"
            rider = order.rider_id if order.rider_id is not None else "-"
            res = f"({order.res_pos[0]},{order.res_pos[1]})"
            cus = f"({order.cus_pos[0]},{order.cus_pos[1]})"
            lines.append(f"{order.id:>4} {order.status:<11} "
                         f"{order.start_time:>6} {res:<12} {cus:<12} "
                         f"{order.distance:>6} {str(taken):>6} "
                         f"{str(rider):>6}")
        done = [o for o in orders if o.status == COMPLETED]
        lines.append(f"Completed: {len(done)} of {len(orders)}")
        return "\n".join(lines)

    def render_rider_log(self, riders) -> str:
        """Render every recorded status change for all riders.

        Args:
            riders: Iterable of :class:`rider.Rider`.

        Returns:
            Multi-line log text.
        """
        riders = list(riders)
        if not riders:
            return "No riders recruited yet."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} (speed {rider.speed})")
            for entry in rider.log:
                order = entry["order_id"] if entry["order_id"] is not None \
                    else "-"
                lines.append(
                    f"  tick {entry['time']:>4} | {entry['event']:<22} | "
                    f"order {order!s:>4} | pos ({entry['x']}, {entry['y']})"
                    f" | state {entry['state']}")
        return "\n".join(lines)

    def render_start_summary(self, order, rider, new_rider, ticks,
                             trail) -> str:
        """Render the result of a ``start`` command.

        Args:
            order: The delivered order.
            rider: The rider assigned to the order.
            new_rider: The rider recruited for this order, or None.
            ticks: Number of ticks used for the delivery.
            trail: Positions visited by the assigned rider.

        Returns:
            Multi-line summary including the route map.
        """
        recruited = (f"yes, rider #{new_rider.rider_id}"
                     if new_rider is not None else "no")
        lines = [
            f"Order #{order.id} delivered.",
            f"Restaurant: input {order.input_res} -> grid point "
            f"{order.res_pos}",
            f"Customer  : input {order.input_cus} -> grid point "
            f"{order.cus_pos}",
            f"New rider added: {recruited}",
            f"Assigned rider : #{rider.rider_id}, speed {rider.speed} "
            "units/tick",
            f"Delivery time : {ticks} tick(s), distance {order.distance} "
            "units",
            "Route map:",
            self.render_map(riders=[rider], orders=[order], trail=trail),
        ]
        return "\n".join(lines)
