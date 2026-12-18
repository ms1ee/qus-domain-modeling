"""Display helpers: status text, order/rider tables and ASCII maps."""

import math

import constants as C
from path_planner import PathPlanner


class DisplayManager:
    """Builds textual views of the simulation state.

    Map symbols: 'R' rider, 'S' restaurant, 'C' customer, '.' empty cell
    interior, '#' street, '*' route segment.
    """

    def __init__(self, planner=None):
        """Create a display manager.

        Args:
            planner: Optional PathPlanner used to compute route previews.
        """
        self.planner = planner or PathPlanner()
        self.size = C.MAP_SIZE // C.LATTICE_STEP + 1

    # ------------------------------------------------------------------
    # Map rendering
    # ------------------------------------------------------------------
    def _to_rc(self, x, y):
        """Convert map coordinates to canvas ``(row, col)``."""
        col = int(round(x / C.LATTICE_STEP))
        row = int(round(y / C.LATTICE_STEP))
        col = min(max(col, 0), self.size - 1)
        row = min(max(row, 0), self.size - 1)
        return row, col

    def _base_grid(self):
        """Return the empty canvas with streets and cell interiors."""
        grid = []
        for r in range(self.size):
            row = []
            for c in range(self.size):
                street = r % 2 == 0 or c % 2 == 0
                row.append("#" if street else ".")
            grid.append(row)
        return grid

    @staticmethod
    def _mark(grid, r, c):
        """Mark a route cell with '*' unless it already holds a symbol."""
        if grid[r][c] in ("#", "."):
            grid[r][c] = "*"

    def _draw_segment(self, grid, a, b):
        """Draw a connected line between two points on the canvas."""
        r, c = self._to_rc(*a)
        r2, c2 = self._to_rc(*b)
        self._mark(grid, r, c)
        while c != c2:
            c += 1 if c2 > c else -1
            self._mark(grid, r, c)
        while r != r2:
            r += 1 if r2 > r else -1
            self._mark(grid, r, c)

    def render_map(self, markers=(), routes=()):
        """Render an ASCII map.

        Args:
            markers: Iterable of ``(x, y, symbol)`` tuples.
            routes: Iterable of point lists drawn as connected segments.

        Returns:
            Multi-line string.
        """
        grid = self._base_grid()
        for route in routes:
            for a, b in zip(route, route[1:]):
                self._draw_segment(grid, a, b)
        for x, y, symbol in markers:
            r, c = self._to_rc(x, y)
            grid[r][c] = symbol
        lines = []
        for r, row in enumerate(grid):
            label = f"{r * C.LATTICE_STEP:>4} |"
            lines.append(label + " " + " ".join(row))
        legend = ("Legend: R=rider S=restaurant C=customer "
                  "#=street .=empty *=route  (each cell 50 units)")
        lines.append(legend)
        return "\n".join(lines)

    def map_view(self, riders, orders):
        """Return a map showing riders, active orders and rider routes.

        Args:
            riders: Iterable of Rider objects.
            orders: Iterable of active Order objects.
        """
        markers = []
        routes = []
        for rider in riders:
            markers.append((rider.x, rider.y, "R"))
            if rider.route:
                routes.append([rider.position] + list(rider.route))
        for order in orders:
            markers.append((order.res_pos[0], order.res_pos[1], "S"))
            markers.append((order.cus_pos[0], order.cus_pos[1], "C"))
        return self.render_map(markers, routes)

    def route_view(self, rider, order):
        """Return the route preview for an order assigned to ``rider``.

        Includes restaurant and customer grid points, the connected route
        drawn on the map, the total distance and the estimated ticks. The
        estimate covers this order only and excludes queued orders.

        Args:
            rider: The assigned Rider.
            order: The Order.
        """
        seg1 = [rider.position] + self.planner.plan(rider.position,
                                                    order.res_pos)
        seg2 = [order.res_pos] + self.planner.plan(order.res_pos,
                                                   order.cus_pos)
        total = 0
        for seg in (seg1, seg2):
            for a, b in zip(seg, seg[1:]):
                total += abs(a[0] - b[0]) + abs(a[1] - b[1])
        speed = max(rider.speed, 1)
        ticks = math.ceil(total / speed)
        markers = [
            (rider.x, rider.y, "R"),
            (order.res_pos[0], order.res_pos[1], "S"),
            (order.cus_pos[0], order.cus_pos[1], "C"),
        ]
        lines = [
            f"Route map for rider #{rider.rider_id} "
            f"(speed {rider.speed} units/tick):",
            f"Route length: {total} units, estimated time: {ticks} ticks "
            f"(excludes queued orders)",
            self.render_map(markers, [seg1, seg2]),
        ]
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Text tables
    # ------------------------------------------------------------------
    def status_text(self, system):
        """Return the system snapshot for the ``status`` command."""
        lines = [
            f"Tick: {system.time}",
            f"System funds: {system.funds}",
            f"Riders: {len(system.riders)}",
            f"Active orders: {len(system.orders.active_orders())}",
            f"Pending (unassigned) orders: {len(system.orders.pending_orders())}",
        ]
        for rider in system.riders:
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id}: position ({rider.x}, {rider.y}), "
                f"status {rider.state_name}, orders {len(rider.orders)} "
                f"{order_ids}")
        problems = system.check_consistency()
        if problems:
            lines.append("Consistency problems:")
            lines.extend(f"  - {p}" for p in problems)
        else:
            lines.append("Consistency check: OK")
        return "\n".join(lines)

    def orders_text(self, orders):
        """Return the order table for the ``orders`` command."""
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4}  {'Start':>5}  {'Restaurant':>12}  "
                  f"{'Customer':>12}  {'Distance':>8}  {'Taken':>5}  "
                  f"{'Rider':>5}  {'Status':<10}")
        lines = [header, "-" * len(header)]
        for o in orders:
            taken = "-" if o.time_taken is None else str(o.time_taken)
            rider = "-" if o.rider_id is None else f"#{o.rider_id}"
            lines.append(
                f"{o.id:>4}  {o.start_time:>5}  {str(o.res_pos):>12}  "
                f"{str(o.cus_pos):>12}  {o.distance:>8.1f}  {taken:>5}  "
                f"{rider:>5}  {o.status:<10}")
        return "\n".join(lines)

    def riders_text(self, riders):
        """Return the status change log for the ``riders`` command."""
        if not riders:
            return "No riders yet."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            if not rider.history:
                lines.append("  (no records)")
            for h in rider.history:
                order = "-" if h["order_id"] is None else f"#{h['order_id']}"
                state = C.STATE_NAMES.get(h["state"], "unknown")
                lines.append(
                    f"  t={h['time']:>4}  {h['event']:<20} order {order:<5} "
                    f"at ({h['x']}, {h['y']})  state {state}")
        return "\n".join(lines)
