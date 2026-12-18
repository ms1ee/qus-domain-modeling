"""Status displays and ASCII map visualisation."""

from order_model import Order
from path_planner import CELL_SIZE, MAP_SIZE, PathPlanner
from rider import STATE_LABELS

CANVAS_SIZE = MAP_SIZE // (CELL_SIZE // 2) + 1  # 17 characters per side
UNITS_PER_CHAR = CELL_SIZE // 2                 # 50 units per character

SYMBOL_RIDER = "R"
SYMBOL_RESTAURANT = "S"
SYMBOL_CUSTOMER = "C"
SYMBOL_EMPTY = "."
SYMBOL_STREET = "#"
SYMBOL_ROUTE = "*"
PROTECTED_SYMBOLS = (SYMBOL_RIDER, SYMBOL_RESTAURANT, SYMBOL_CUSTOMER)


def _to_canvas(x, y):
    """Convert a map coordinate to a ``(row, col)`` canvas index."""
    col = min(max(int(x), 0) // UNITS_PER_CHAR, CANVAS_SIZE - 1)
    row = min(max(int(y), 0) // UNITS_PER_CHAR, CANVAS_SIZE - 1)
    return row, col


class DisplayManager:
    """Renders status tables, order tables, rider logs and ASCII maps."""

    # ----- map -------------------------------------------------------------
    def _base_canvas(self):
        """Return an empty canvas with the street grid drawn."""
        return [
            [SYMBOL_STREET if (r % 2 == 0 or c % 2 == 0) else SYMBOL_EMPTY
             for c in range(CANVAS_SIZE)]
            for r in range(CANVAS_SIZE)
        ]

    @staticmethod
    def _mark(canvas, row, col, symbol=SYMBOL_ROUTE):
        """Set a canvas cell unless it holds a protected map symbol."""
        if canvas[row][col] not in PROTECTED_SYMBOLS:
            canvas[row][col] = symbol

    def _draw_segment(self, canvas, start, end):
        """Draw a straight route segment between two canvas cells."""
        r1, c1 = start
        r2, c2 = end
        if r1 == r2:
            for col in range(min(c1, c2), max(c1, c2) + 1):
                self._mark(canvas, r1, col)
        elif c1 == c2:
            for row in range(min(r1, r2), max(r1, r2) + 1):
                self._mark(canvas, row, c1)
        else:
            steps = max(abs(r2 - r1), abs(c2 - c1))
            for i in range(steps + 1):
                row = r1 + round((r2 - r1) * i / steps)
                col = c1 + round((c2 - c1) * i / steps)
                self._mark(canvas, row, col)

    @staticmethod
    def _canvas_text(canvas):
        """Join canvas rows into printable text."""
        return "\n".join(" ".join(row) for row in canvas)

    def render_map(self, riders, orders, route=None):
        """Render the ASCII map with riders, orders and an optional route.

        Symbols: ``R`` rider, ``S`` restaurant, ``C`` customer, ``#`` street,
        ``.`` empty cell, ``*`` route line.

        Args:
            riders: Riders to plot.
            orders: Orders whose restaurant and customer points are plotted
                (completed orders are omitted).
            route: Optional list of ``(x, y)`` points to draw as a route.

        Returns:
            The map as a multi-line string, followed by a legend.
        """
        canvas = self._base_canvas()
        if route:
            for start, end in zip(route, route[1:]):
                self._draw_segment(canvas, _to_canvas(*start), _to_canvas(*end))

        active = [o for o in orders if o.status != Order.COMPLETED]
        for order in active:
            if order.status != Order.PICKED_UP:
                row, col = _to_canvas(*order.res_pos)
                canvas[row][col] = SYMBOL_RESTAURANT
            row, col = _to_canvas(*order.cus_pos)
            canvas[row][col] = SYMBOL_CUSTOMER
        for rider in riders:
            row, col = _to_canvas(rider.x, rider.y)
            canvas[row][col] = SYMBOL_RIDER

        lines = [
            "ASCII map (800x800 units, 8x8 cells of 100 units; 1 char = 50 units)",
            self._canvas_text(canvas),
            "Legend: R=rider  S=restaurant  C=customer  #=street  .=empty  *=route",
        ]
        if active:
            lines.append("Active order status:")
            for order in active:
                lines.append(
                    f"  Order #{order.id}: S{order.res_pos} -> C{order.cus_pos} "
                    f"[{order.status}] rider={order.rider_id if order.rider_id is not None else '-'}")
        return "\n".join(lines)

    # ----- status ----------------------------------------------------------
    def render_status(self, funds, riders, tick, pending_count, issues=None):
        """Render the system snapshot shown by the ``status`` command."""
        lines = [
            "=== System Status ===",
            f"Tick: {tick}",
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
            f"Pending (unassigned) orders: {pending_count}",
        ]
        if not riders:
            lines.append("  (no riders on duty)")
        for rider in riders:
            active = rider.active_orders()
            order_text = ", ".join(f"#{o.id}({o.status})" for o in active) or "none"
            lines.append(
                f"  Rider #{rider.rider_id:<3} pos=({rider.x},{rider.y}) "
                f"state={rider.state_label:<11} speed={rider.speed} "
                f"active={len(active)} orders=[{order_text}] "
                f"completed={len(rider.completed_orders())}"
            )
        if issues is not None:
            if issues:
                lines.append("Consistency issues:")
                lines.extend(f"  ! {issue}" for issue in issues)
            else:
                lines.append("Consistency: OK")
        return "\n".join(lines)

    def render_orders(self, orders):
        """Render a table of all orders with timing and assignment data."""
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Dist':>6} {'Time':>6} {'Rider':>6} {'Status':<10}")
        lines = ["=== Orders ===", header, "-" * len(header)]
        if not orders:
            lines.append("  (no orders yet)")
        for order in orders:
            restaurant = f"({order.res_pos[0]},{order.res_pos[1]})"
            customer = f"({order.cus_pos[0]},{order.cus_pos[1]})"
            time_text = "-" if order.time_taken is None else str(order.time_taken)
            rider_text = "-" if order.rider_id is None else f"#{order.rider_id}"
            lines.append(
                f"{order.id:>4} {order.created_tick:>6} {restaurant:>12} "
                f"{customer:>12} {order.distance:>6} {time_text:>6} "
                f"{rider_text:>6} {order.status:<10}"
            )
        return "\n".join(lines)

    def render_rider_history(self, riders):
        """Render every recorded status change of every rider."""
        lines = ["=== Rider Status Change Log ==="]
        if not riders:
            lines.append("  (no riders)")
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_text = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                state_text = STATE_LABELS.get(entry["state"], "unknown")
                lines.append(
                    f"  t={entry['time']:<5} {entry['event']:<22} "
                    f"order={order_text:<6} at ({entry['x']},{entry['y']}) "
                    f"state={state_text}"
                )
        return "\n".join(lines)

    def render_route(self, rider, order):
        """Render the planned route of a rider for an order, with speed and time.

        Returns:
            Multi-line text containing the leg distances, ticks and the map.
        """
        to_restaurant = PathPlanner.plan_path(rider.position, order.res_pos)
        full_route = PathPlanner.plan_route(
            [rider.position, order.res_pos, order.cus_pos])
        leg_one = PathPlanner.path_length(to_restaurant)
        leg_two = PathPlanner.path_length(
            PathPlanner.plan_path(order.res_pos, order.cus_pos))
        total = PathPlanner.path_length(full_route)
        speed = rider.speed
        lines = [
            f"Route for rider #{rider.rider_id} / order #{order.id}",
            f"  Speed: {speed} units/tick",
            f"  Rider -> restaurant {order.res_pos}: {leg_one} units, "
            f"~{PathPlanner.ticks_for_distance(leg_one, speed)} tick(s)",
            f"  Restaurant -> customer {order.cus_pos}: {leg_two} units, "
            f"~{PathPlanner.ticks_for_distance(leg_two, speed)} tick(s)",
            f"  Total: {total} units, ~{PathPlanner.ticks_for_distance(total, speed)} tick(s)",
            self.render_map([rider], [order], full_route),
        ]
        return "\n".join(lines)
