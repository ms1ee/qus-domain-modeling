"""Text rendering for the status, order, rider and map views."""

import math

import grid
from rider import STATE_NAMES

UNIT = 50  # each canvas character represents 50 map units
CANVAS_SIZE = grid.MAP_SIZE // UNIT + 1  # 17 characters per side


class DisplayManager:
    """Builds printable text for every command of the simulator.

    The ASCII map uses a 17x17 canvas: even rows/columns are streets ('#'),
    odd/odd positions are the 8x8 grid cells ('.'). Symbols:
    'R' rider, 'S' restaurant, 'C' customer, '*' planned route.
    """

    @staticmethod
    def _to_canvas(point):
        """Convert a map point to a ``(row, col)`` canvas position."""
        x, y = point
        return (min(y // UNIT, CANVAS_SIZE - 1),
                min(x // UNIT, CANVAS_SIZE - 1))

    def _blank_canvas(self):
        """Return a fresh canvas with streets and empty cells."""
        return [
            ["#" if (row % 2 == 0 or col % 2 == 0) else "."
             for col in range(CANVAS_SIZE)]
            for row in range(CANVAS_SIZE)
        ]

    def _put(self, canvas, point, symbol):
        """Place ``symbol`` on the canvas at the map point."""
        row, col = self._to_canvas(point)
        canvas[row][col] = symbol

    def _draw_segment(self, canvas, start, end, symbol):
        """Draw an axis-aligned line between two map points."""
        r1, c1 = self._to_canvas(start)
        r2, c2 = self._to_canvas(end)
        if r1 == r2:
            for col in range(min(c1, c2), max(c1, c2) + 1):
                canvas[r1][col] = symbol
        elif c1 == c2:
            for row in range(min(r1, r2), max(r1, r2) + 1):
                canvas[row][c1] = symbol

    def render_map(self, riders=(), orders=(), route=None):
        """Render the ASCII map with riders, orders and an optional route.

        Args:
            riders: Riders to mark with 'R'.
            orders: Orders whose restaurant/customer cells are marked
                ('S'/'C'); completed orders are skipped.
            route: Optional list of map points forming a connected polyline
                drawn with '*'.

        Returns:
            The map as a multi-line string including a legend.
        """
        canvas = self._blank_canvas()
        if route and len(route) > 1:
            for start, end in zip(route, route[1:]):
                self._draw_segment(canvas, start, end, "*")
        for order in orders:
            if order.status == "completed":
                continue
            self._put(canvas, order.res_center, "S")
            self._put(canvas, order.cus_center, "C")
        for rider in riders:
            self._put(canvas, (rider.x, rider.y), "R")
        lines = ["".join(row) for row in canvas]
        lines.append("Legend: R rider  S restaurant  C customer  "
                     "# street  * planned route  . empty cell")
        return "\n".join(lines)

    def render_status(self, snapshot):
        """Render the output of ``SystemManager.snapshot()``."""
        lines = [
            f"Tick: {snapshot['tick']}",
            f"System funds: {snapshot['funds']}",
            f"Riders: {len(snapshot['riders'])}",
            f"Pending orders: {snapshot['pending']}",
        ]
        for rider in snapshot["riders"]:
            order_text = ", ".join(f"#{oid}" for oid in rider["order_ids"])
            lines.append(
                f"  Rider #{rider['rider_id']:<3} "
                f"{rider['state_name']:<11} "
                f"pos=({rider['x']},{rider['y']}) "
                f"speed={rider['speed']} "
                f"orders: {order_text or 'none'}")
        return "\n".join(lines)

    def render_orders(self, orders):
        """Render a table with details for every order."""
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} "
                  f"{'Customer':>12} {'Status':<11} {'Dist':>6} "
                  f"{'Time':>5} {'Rider':>6} {'Eff':>6}")
        lines = [header, "-" * len(header)]
        for order in orders:
            time_text = "-" if order.time_taken is None else order.time_taken
            rider_text = "-" if order.rider_id is None else order.rider_id
            eff_text = "-" if order.efficiency is None else order.efficiency
            lines.append(
                f"{order.id:>4} {order.start_time:>6} "
                f"{str(order.res_pos):>12} {str(order.cus_pos):>12} "
                f"{order.status:<11} {order.distance:>6} "
                f"{str(time_text):>5} {str(rider_text):>6} "
                f"{str(eff_text):>6}")
        return "\n".join(lines)

    def render_riders(self, riders):
        """Render the full status-change log of every rider."""
        if not riders:
            return "No riders on duty."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} "
                         f"(speed {rider.speed}, state "
                         f"{STATE_NAMES[rider.state]})")
            if not rider.details:
                lines.append("  no events recorded")
            for entry in rider.details:
                order_text = ("-" if entry["order_id"] is None
                              else f"#{entry['order_id']}")
                lines.append(
                    f"  t={entry['time']:>4} {entry['event']:<20} "
                    f"order={order_text:<5} "
                    f"pos=({entry['x']},{entry['y']}) "
                    f"state={entry['state']}")
        return "\n".join(lines)

    def render_assignment_summary(self, rider, distance):
        """Describe the planned trip of an assigned rider.

        Args:
            rider: The assigned ``Rider``.
            distance: Total planned route length in map units.

        Returns:
            A short text with speed, distance and estimated ticks.
        """
        ticks = math.ceil(distance / rider.speed) if distance else 0
        return (f"Rider #{rider.rider_id} speed: {rider.speed} units/tick; "
                f"route distance: {distance} units; "
                f"estimated time: {ticks} ticks")

    def render_help(self):
        """Return the help text listing every command and shortcut."""
        return "\n".join([
            "Commands:",
            "  start [rx ry cx cy]  (n)  place an order; prompts if omitted",
            "  status               (s)  funds, riders and their states",
            "  orders               (o)  details for all orders",
            "  riders               (r)  status-change log for all riders",
            "  map                  (m)  ASCII map of riders and orders",
            "  wait [n]             (w)  advance the simulation n ticks",
            "  save [file]          save the system state as JSON",
            "  history              (h)  list previous commands",
            "  !! / !n                   repeat last / n-th command",
            "  help                 (?)  show this help",
            "  quit / exit          (q)  leave the program",
            "Each command (except help, history and quit) advances the",
            "simulation by one tick. Coordinates range from 0 to 800.",
        ])
