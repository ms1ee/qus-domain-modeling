"""Status displays and ASCII map visualisation.

The ASCII map shows the 8x8 cell grid. Each cell centre is drawn at an even
position on a 15x15 character canvas (one character per 50 map units), so
streets between cell centres are the odd positions. Symbols:
    R  rider          S  restaurant (pickup)
    C  customer       .  cell centre (empty)
    #  street segment used by a route
"""

import logging
import math

import globalvar
from order_model import STATUS_COMPLETED
from path_planner import PathPlanner
from rider import STATE_NAMES

LOGGER = logging.getLogger("dispatch.display")

CANVAS_SIZE = 15
MAX_CANVAS_INDEX = CANVAS_SIZE - 1


def _canvas_index(point):
    """Map a point in map units to canvas (col, row) indices.

    Args:
        point: Tuple ``(x, y)`` in map units.

    Returns:
        Tuple ``(xi, yi)`` with 0-based canvas indices (yi grows upwards).
    """
    xi = int(round((point[0] - 50) / 50))
    yi = int(round((point[1] - 50) / 50))
    xi = min(max(xi, 0), MAX_CANVAS_INDEX)
    yi = min(max(yi, 0), MAX_CANVAS_INDEX)
    return xi, yi


def _put(canvas, index, symbol):
    """Write a symbol to the canvas at the given (xi, yi) index."""
    xi, yi = index
    canvas[yi][xi] = symbol


def _draw_segment(canvas, a, b):
    """Draw a street segment between two canvas indices with '#'."""
    ax, ay = a
    bx, by = b
    if ax == bx:
        for yi in range(min(ay, by), max(ay, by) + 1):
            _put(canvas, (ax, yi), "#")
    elif ay == by:
        for xi in range(min(ax, bx), max(ax, bx) + 1):
            _put(canvas, (xi, ay), "#")
    else:
        _draw_segment(canvas, a, (bx, ay))
        _draw_segment(canvas, (bx, ay), b)


class DisplayManager:
    """Renders the simulator state as text for the command line."""

    def render_map(self, route=None):
        """Render the ASCII map with riders, orders and an optional route.

        Args:
            route: Optional list of points ``(x, y)`` (extra tuple items are
                ignored) drawn as a connected line.

        Returns:
            Multi-line string.
        """
        canvas = [[" "] * CANVAS_SIZE for _ in range(CANVAS_SIZE)]
        for yi in range(0, CANVAS_SIZE, 2):
            for xi in range(0, CANVAS_SIZE, 2):
                canvas[yi][xi] = "."

        if route:
            previous = None
            for point in route:
                index = _canvas_index((point[0], point[1]))
                if previous is not None:
                    _draw_segment(canvas, previous, index)
                previous = index

        for order in globalvar.get_value("orders", []) or []:
            if order.status == STATUS_COMPLETED:
                continue
            _put(canvas, _canvas_index(order.res_pos), "S")
            _put(canvas, _canvas_index(order.cus_pos), "C")

        for rider in globalvar.get_value("riders", []) or []:
            _put(canvas, _canvas_index(rider.position), "R")

        rows = ["   " + "".join(
            str(xi // 2) if xi % 2 == 0 else " " for xi in range(CANVAS_SIZE)
        )]
        for yi in range(CANVAS_SIZE - 1, -1, -1):
            label = f"{yi // 2} |" if yi % 2 == 0 else "  |"
            rows.append(label + "".join(canvas[yi]))
        rows.append(
            "Legend: R rider  S restaurant  C customer  . cell centre  "
            "# street/route  (cells 100x100, map 800x800)"
        )
        return "\n".join(rows)

    def render_status(self):
        """Render funds, rider count and per-rider details.

        Returns:
            Multi-line string.
        """
        riders = globalvar.get_value("riders", []) or []
        open_orders = [
            o for o in (globalvar.get_value("orders", []) or [])
            if o.status != STATUS_COMPLETED
        ]
        lines = [
            f"Simulated tick : {globalvar.get_value('tick', 0)}",
            f"System funds   : {globalvar.get_value('funds', 0)}",
            f"Riders         : {len(riders)}",
            f"Open orders    : {len(open_orders)}",
        ]
        for rider in riders:
            queue = ", ".join(
                f"#{o.id}({o.status})" for o in rider.orders
            ) or "none"
            lines.append(
                f"  Rider #{rider.rider_id}: {STATE_NAMES.get(rider.state, '?'):<11}"
                f" pos=({rider.x},{rider.y}) speed={rider.speed}"
                f" special_case={rider.special_case} orders=[{queue}]"
            )
        return "\n".join(lines)

    def render_orders(self):
        """Render a table of all orders.

        Returns:
            Multi-line string.
        """
        orders = globalvar.get_value("orders", []) or []
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Dist':>5} {'Taken':>6} {'Eff':>6} {'Rider':>6} {'Status':<11}"
        )
        lines = [header, "-" * len(header)]
        for order in orders:
            restaurant = f"({order.res_pos[0]},{order.res_pos[1]})"
            customer = f"({order.res_pos[0]},{order.res_pos[1]})"
            customer = f"({order.cus_pos[0]},{order.cus_pos[1]})"
            taken = "-" if order.time_taken is None else str(order.time_taken)
            eff = "-" if order.efficiency is None else f"{order.efficiency:.2f}"
            rider = "-" if order.rider_id is None else str(order.rider_id)
            lines.append(
                f"{order.id:>4} {order.start_time:>6} {restaurant:>12} "
                f"{customer:>12} {order.distance:>5} {taken:>6} {eff:>6} "
                f"{rider:>6} {order.status:<11}"
            )
        return "\n".join(lines)

    def render_rider_logs(self):
        """Render the status-change history of every rider.

        Returns:
            Multi-line string.
        """
        riders = globalvar.get_value("riders", []) or []
        if not riders:
            return "No riders have been recruited yet."
        lines = []
        for rider in riders:
            lines.append(
                f"Rider #{rider.rider_id} (speed {rider.speed}, "
                f"state {STATE_NAMES.get(rider.state, '?')}):"
            )
            for entry in rider.log:
                order_text = "-" if entry["order_id"] is None else str(entry["order_id"])
                lines.append(
                    f"  t={entry['time']:>5}  {entry['event']:<18} "
                    f"order={order_text:>4}  pos=({entry['x']},{entry['y']})  "
                    f"state={STATE_NAMES.get(entry['state'], '?')}"
                )
        return "\n".join(lines)

    def render_assignment(self, result, route):
        """Render the outcome of an order submission.

        Args:
            result: Dictionary returned by ``OrderManager.submit``.
            route: Planned waypoints ``(x, y, event)`` for the assigned rider,
                or None when no rider was assigned.

        Returns:
            Multi-line string including the route map.
        """
        order = result["order"]
        rider = result["rider"]
        lines = [
            f"Order #{order.id} created at tick {order.start_time}.",
            f"  Restaurant: input {order.raw_restaurant} -> grid centre {order.res_pos}",
            f"  Customer  : input {order.raw_customer} -> grid centre {order.cus_pos}",
            f"  Distance (Manhattan): {order.distance} units",
            f"  New rider added: {'yes' if result['new_rider'] else 'no'}",
        ]
        if rider is None:
            lines.append(
                f"  No rider available; order is pending "
                f"(funds: {globalvar.get_value('funds', 0)})."
            )
            return "\n".join(lines)

        queued_ahead = max(0, len(rider.orders) - 1)
        route_points = [(x, y) for x, y, _ in (route or [])]
        route_len = PathPlanner.route_length(rider.position, route_points)
        eta = math.ceil(route_len / rider.speed) if rider.speed else 0
        lines.append(
            f"  Assigned to rider #{rider.rider_id} "
            f"(speed {rider.speed} units/tick, {queued_ahead} order(s) queued ahead)"
        )
        lines.append(
            f"  Planned route: {route_len} units, estimated time {eta} ticks "
            f"(excluding queued orders)"
        )
        lines.append("  Route map:")
        lines.append(self.render_map(route=[rider.position] + route_points))
        return "\n".join(lines)

    def render_help(self):
        """Return the command help text.

        Returns:
            Multi-line string.
        """
        return "\n".join([
            "Commands (shortcut in brackets):",
            "  start [rx ry cx cy]  (n) create an order; prompts if no args given",
            "  status               (s) funds, riders and their orders",
            "  orders               (o) all orders and their details",
            "  riders               (r) status-change log of every rider",
            "  map                  (m) ASCII map of riders and orders",
            "  tick [n]             (t) advance the simulation by n ticks (default 1)",
            "  save [file]          save state to JSON",
            "  history              list previous commands",
            "  !! / !N              repeat last command / command number N",
            "  help                 (h, ?) show this list",
            "  quit / exit          (q, x) leave the program",
            "Each main-loop iteration advances the simulation by one tick.",
            "Coordinates are integers 0-800.",
        ])
