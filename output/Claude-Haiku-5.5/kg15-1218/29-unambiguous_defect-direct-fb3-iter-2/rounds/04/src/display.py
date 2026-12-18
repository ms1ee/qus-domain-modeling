"""Status displays and ASCII map rendering."""

import logging

import grid
from order_model import STATUS_COMPLETED

logger = logging.getLogger(__name__)

STEP = grid.HALF_CELL                     # 50 units per canvas character
CANVAS_SIZE = grid.MAP_SIZE // STEP + 1   # 17 characters per side
ROUTE_SYMBOL = "*"


class DisplayManager:
    """Formats status tables and renders the 8x8 ASCII map.

    The map canvas uses 50-unit resolution: street lines fall on even
    indices, cell centers (restaurants, customers) on odd indices.
    """

    def render_map(self, riders=None, orders=None, route=None):
        """Render the map with streets, orders, riders and an optional route.

        Args:
            riders: Riders to mark with their last rider-id digit.
            orders: Orders whose restaurant (R) and customer (C) cells are shown.
                Completed orders are omitted.
            route: Optional polyline drawn as connected ``*`` segments.

        Returns:
            str: Multi-line map text including axis labels and a legend.
        """
        canvas = self._base_canvas()
        if route:
            self._draw_route(canvas, route)
        for order in orders or []:
            if order.status == STATUS_COMPLETED:
                continue
            self._put(canvas, order.res_pos, "R")
            self._put(canvas, order.cus_pos, "C")
        for rider in riders or []:
            self._put(canvas, rider.position, str(rider.rider_id % 10))
        return self._to_text(canvas)

    def format_status(self, funds, tick, riders, active_orders):
        """Return a snapshot of funds, clock and every rider.

        Args:
            funds: Current system funds.
            tick: Current simulated time.
            riders: Rider roster.
            active_orders: Number of unfinished orders.

        Returns:
            str: Multi-line status text.
        """
        lines = [
            f"Tick: {tick}",
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
            f"Active orders: {active_orders}",
        ]
        for rider in riders:
            cell = grid.cell_label(rider.position)
            order_ids = [order.id for order in rider.orders] or "none"
            lines.append(
                f"  Rider #{rider.rider_id}: position=({rider.x},{rider.y}) "
                f"cell={cell} status={rider.status_name} speed={rider.speed} "
                f"orders={order_ids}")
        return "\n".join(lines)

    def format_orders(self, orders):
        """Return a table of all orders with timing and assignment details.

        Args:
            orders: Order history list.

        Returns:
            str: Table text, or a message when there are no orders.
        """
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Dist':>5} {'Time':>6} {'Rider':>6} {'Status':<11}")
        lines = [header, "-" * len(header)]
        for order in orders:
            restaurant = f"{order.res_pos[0]},{order.res_pos[1]}"
            customer = f"{order.cus_pos[0]},{order.cus_pos[1]}"
            elapsed = order.elapsed_ticks()
            time_text = "-" if elapsed is None else str(elapsed)
            rider_text = "-" if order.rider_id is None else f"#{order.rider_id}"
            lines.append(
                f"{order.id:>4} {order.start_tick:>6} {restaurant:>12} "
                f"{customer:>12} {order.distance:>5} {time_text:>6} "
                f"{rider_text:>6} {order.status:<11}")
        return "\n".join(lines)

    def format_rider_log(self, riders):
        """Return every recorded status change for all riders.

        Args:
            riders: Rider roster.

        Returns:
            str: Text grouped by rider, one line per status change.
        """
        if not riders:
            return "No riders yet."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} ({len(rider.log)} events):")
            for entry in rider.log:
                order_text = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"  tick={entry['tick']:<5} {entry['event']:<22} "
                    f"order={order_text:<5} pos=({entry['x']},{entry['y']}) "
                    f"state={entry['state']}")
        return "\n".join(lines)

    def format_route_info(self, rider, distance, eta_ticks):
        """Return the speed, distance and time summary for a route.

        Args:
            rider: Assigned rider.
            distance: Street distance between restaurant and customer.
            eta_ticks: Estimated completion time in ticks.

        Returns:
            str: One-line summary.
        """
        return (f"Speed: {rider.speed} units/tick | Distance: {distance} units | "
                f"Estimated time: {eta_ticks} ticks")

    @staticmethod
    def help_text():
        """Return the command reference shown by the help command."""
        return "\n".join([
            "Commands (shortcut in brackets):",
            "  start [rx ry cx cy]  (n) create an order; prompts if no numbers given",
            "  status               (s) funds, clock, and every rider's state",
            "  orders               (o) all orders with timing and rider",
            "  riders               (r) full rider status-change log",
            "  map                  (m) ASCII map of riders and active orders",
            "  tick [n]             (t) advance the simulation by n ticks (default 1)",
            "  save [file]          write a JSON snapshot (default snapshot.json)",
            "  history              show recent commands",
            "  help                 (h, ?) show this help",
            "  quit | exit          (q, x) leave the simulator",
            "Coordinates are integers in 0-800. Restaurant is given first.",
        ])

    @staticmethod
    def _to_index(point):
        """Convert a map point to canvas ``(row, col)`` indices."""
        col = int(round(point[0] / STEP))
        row = (CANVAS_SIZE - 1) - int(round(point[1] / STEP))
        return row, col

    def _put(self, canvas, point, symbol):
        """Place ``symbol`` on the canvas at a map point if it is in bounds."""
        row, col = self._to_index(point)
        if 0 <= row < CANVAS_SIZE and 0 <= col < CANVAS_SIZE:
            canvas[row][col] = symbol

    @staticmethod
    def _base_canvas():
        """Return an empty canvas containing the street lattice."""
        canvas = []
        for row in range(CANVAS_SIZE):
            line = []
            for col in range(CANVAS_SIZE):
                if col % 2 == 0 and row % 2 == 0:
                    line.append("+")
                elif col % 2 == 0:
                    line.append("|")
                elif row % 2 == 0:
                    line.append("-")
                else:
                    line.append(" ")
            canvas.append(line)
        return canvas

    def _draw_route(self, canvas, points):
        """Draw connected axis-aligned route segments with ``*``."""
        for start, end in zip(points, points[1:]):
            steps = grid.manhattan(start, end) // STEP
            if steps == 0:
                self._put(canvas, start, ROUTE_SYMBOL)
                continue
            for k in range(steps + 1):
                x = start[0] + (end[0] - start[0]) * k // steps
                y = start[1] + (end[1] - start[1]) * k // steps
                self._put(canvas, (x, y), ROUTE_SYMBOL)
        if points:
            self._put(canvas, points[-1], ROUTE_SYMBOL)

    @staticmethod
    def _to_text(canvas):
        """Convert the canvas into labelled multi-line text."""
        header = "   " + "".join(
            str(col // 2) if col % 2 == 1 else " " for col in range(CANVAS_SIZE))
        lines = [header.rstrip()]
        for row_index, row in enumerate(canvas):
            if row_index % 2 == 1:
                label = str(grid.GRID_DIM - 1 - row_index // 2)
            else:
                label = " "
            lines.append(f"{label:>2} " + "".join(row))
        lines.append("Legend: R restaurant, C customer, 0-9 riders, * route, "
                     "+ intersection, - | streets")
        lines.append("Axes: grid cell indices (column across, row down from top).")
        return "\n".join(lines)
