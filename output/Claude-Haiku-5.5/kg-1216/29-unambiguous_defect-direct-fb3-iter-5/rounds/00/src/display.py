"""Status display and ASCII map rendering for the dispatch simulator.

The ASCII map shows the 9x9 lattice of street intersections. Each grid
coordinate step of 100 units corresponds to two character columns/rows, so
streets are drawn between intersections.

Symbols:
    @  rider            R  restaurant       C  customer
    +  intersection     -  horizontal street   |  vertical street
    *  route            (space) empty block
"""

from config import CELL_SIZE, GRID_SIZE
from order_model import STATUS_COMPLETED
from path_planner import GridMap
from rider import STATE_NAMES

SYM_EMPTY = " "
SYM_H_STREET = "-"
SYM_V_STREET = "|"
SYM_NODE = "+"
SYM_RESTAURANT = "R"
SYM_CUSTOMER = "C"
SYM_RIDER = "@"
SYM_ROUTE = "*"

_CANVAS_SIZE = GRID_SIZE * 2 + 1
_HALF = CELL_SIZE // 2
_PASSABLE = (SYM_EMPTY, SYM_H_STREET, SYM_V_STREET, SYM_NODE)
_GRID = GridMap()


def to_canvas(x, y):
    """Map a coordinate (x, y) to a canvas (row, col) index.

    Row 0 is the top of the map (y = 800); column 0 is the left edge (x = 0).
    """
    col = (x * 2 + _HALF) // CELL_SIZE
    row = GRID_SIZE * 2 - (y * 2 + _HALF) // CELL_SIZE
    col = min(max(col, 0), _CANVAS_SIZE - 1)
    row = min(max(row, 0), _CANVAS_SIZE - 1)
    return row, col


def _base_canvas():
    """Build the empty street network canvas."""
    canvas = []
    for r in range(_CANVAS_SIZE):
        line = []
        for c in range(_CANVAS_SIZE):
            if r % 2 == 0 and c % 2 == 0:
                line.append(SYM_NODE)
            elif r % 2 == 0:
                line.append(SYM_H_STREET)
            elif c % 2 == 0:
                line.append(SYM_V_STREET)
            else:
                line.append(SYM_EMPTY)
        canvas.append(line)
    return canvas


def _put(canvas, pos, symbol):
    """Place ``symbol`` on the canvas at coordinate ``pos``."""
    row, col = to_canvas(pos[0], pos[1])
    canvas[row][col] = symbol


def _segment_points(a, b):
    """Return sample points along the segment from ``a`` to ``b``."""
    (ax, ay), (bx, by) = a, b
    length = max(abs(bx - ax), abs(by - ay))
    steps = max(1, length // _HALF)
    return [
        (ax + (bx - ax) * i // steps, ay + (by - ay) * i // steps)
        for i in range(steps + 1)
    ]


def _draw_route(canvas, route):
    """Draw a polyline route with '*' over streets and empty cells."""
    for a, b in zip(route, route[1:]):
        for point in _segment_points(a, b):
            row, col = to_canvas(point[0], point[1])
            if canvas[row][col] in _PASSABLE:
                canvas[row][col] = SYM_ROUTE
    if route:
        _put(canvas, route[0], SYM_ROUTE)


def _fmt(value):
    """Format an optional value, using '-' for None."""
    return "-" if value is None else str(value)


def _cell_label(pos):
    """Return the grid cell label for a coordinate, e.g. '(1,2)'."""
    col, row = _GRID.cell_of(pos[0], pos[1])
    return f"({col},{row})"


class DisplayManager:
    """Renders status tables, order tables, rider logs and ASCII maps."""

    LEGEND = (
        "Legend: @ rider  R restaurant  C customer  + intersection  "
        "- | street  * route  (x: 0-800 left to right, y: 0-800 bottom to top)"
    )

    def render_map(self, riders=(), orders=(), route=None):
        """Render the ASCII map with riders, active orders and an optional route.

        Args:
            riders: Riders to draw as '@'.
            orders: Orders whose restaurant (R) and customer (C) are drawn;
                completed orders are skipped.
            route: Optional polyline of (x, y) points drawn as '*'.

        Returns:
            The map as a multi-line string.
        """
        canvas = _base_canvas()
        if route:
            _draw_route(canvas, route)
        for order in orders:
            if order.status == STATUS_COMPLETED:
                continue
            _put(canvas, order.res_pos, SYM_RESTAURANT)
            _put(canvas, order.cus_pos, SYM_CUSTOMER)
        for rider in riders:
            _put(canvas, rider.position, SYM_RIDER)

        lines = []
        for r, row in enumerate(canvas):
            if r % 2 == 0:
                y_value = (GRID_SIZE * 2 - r) // 2 * CELL_SIZE
                label = f"{y_value:>4} "
            else:
                label = "     "
            lines.append(label + "".join(row))
        lines.append(self.LEGEND)
        return "\n".join(lines)

    def render_status(self, funds, tick, riders, orders):
        """Render the system snapshot: funds, riders and active orders.

        Args:
            funds: Current system fund balance.
            tick: Current simulated tick.
            riders: List of Rider objects.
            orders: List of active (not completed) Order objects.
        """
        lines = [
            f"Simulated tick : {tick}",
            f"System funds   : {funds}",
            f"Riders         : {len(riders)}",
        ]
        if not riders:
            lines.append("  (no riders recruited yet)")
        for rider in riders:
            order_ids = ", ".join(f"#{o.id}" for o in rider.orders) or "none"
            lines.append(
                f"  Rider #{rider.rider_id:<3} pos=({rider.x},{rider.y})"
                f"  state={STATE_NAMES.get(rider.state, 'unknown'):<11}"
                f" orders={rider.load} [{order_ids}]"
            )
        lines.append(f"Active orders  : {len(orders)}")
        for order in orders:
            lines.append(
                f"  Order #{order.id:<4} status={order.status:<11}"
                f" rider={_fmt(order.rider_id)}"
            )
        return "\n".join(lines)

    def render_orders(self, orders):
        """Render a table of all orders with timing and assignment details.

        Args:
            orders: List of Order objects (completed and active).
        """
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Dist':>5} {'Time':>5} {'Rider':>6} {'Status':<11}"
        )
        lines = [header, "-" * len(header)]
        for o in orders:
            restaurant = f"({o.res_pos[0]},{o.res_pos[1]})"
            customer = f"({o.cus_pos[0]},{o.cus_pos[1]})"
            lines.append(
                f"{o.id:>4} {o.start_tick:>6} {restaurant:>12} {customer:>12} "
                f"{o.distance:>5} {_fmt(o.time_taken):>5} "
                f"{_fmt(o.rider_id):>6} {o.status:<11}"
            )
        return "\n".join(lines)

    def render_rider_log(self, riders):
        """Render the status-change history of every rider.

        Args:
            riders: List of Rider objects.
        """
        if not riders:
            return "No riders recruited yet."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} history:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                lines.append(
                    f"  tick {entry['tick']:>5} | {entry['event']:<22}"
                    f" | order {_fmt(entry['order_id']):>5}"
                    f" | pos ({entry['x']},{entry['y']})"
                    f" | state {STATE_NAMES.get(entry['state'], '?')}"
                )
        return "\n".join(lines)

    def render_assignment(self, order, rider, is_new, length, est_ticks, funds):
        """Render the result of accepting a new order.

        Args:
            order: The newly assigned Order.
            rider: The Rider that received the order.
            is_new: True if the rider was recruited for this order.
            length: Total route length in units (pickup plus delivery).
            est_ticks: Estimated ticks to complete the route.
            funds: System funds after the assignment.
        """
        return "\n".join(
            [
                f"Order #{order.id} accepted and assigned to rider #{rider.rider_id}.",
                f"  Restaurant   : ({order.res_pos[0]},{order.res_pos[1]})"
                f"  grid cell {_cell_label(order.res_pos)}",
                f"  Customer     : ({order.cus_pos[0]},{order.cus_pos[1]})"
                f"  grid cell {_cell_label(order.cus_pos)}",
                f"  New rider    : {'yes' if is_new else 'no'}"
                f" (system funds: {funds})",
                f"  Rider speed  : {rider.speed} units/tick",
                f"  Route        : {length} units, about {est_ticks} tick(s)",
                "  Note: estimate covers this order only, not queued orders.",
            ]
        )
