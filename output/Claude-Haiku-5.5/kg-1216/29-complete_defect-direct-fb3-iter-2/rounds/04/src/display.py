"""Text rendering for the map, status, order table and event logs."""

from path_planner import GRID_SIZE, PathPlanner

CANVAS_SIZE = 2 * GRID_SIZE - 1
LEGEND = ("Legend: R=Rider S=Restaurant C=Customer .=Intersection "
          "#=Street *=Route (x/y index 0-7 = cell, centre = index*100+50)")


def _node_pos(gx, gy):
    """Return the (column, row) canvas position of a grid node.

    Row 0 is the top of the map, which corresponds to the highest y index.
    """
    return 2 * gx, 2 * (GRID_SIZE - 1 - gy)


def _mark_edge(canvas, cell_a, cell_b, symbol):
    """Mark the street segment between two adjacent cells on the canvas."""
    ca, ra = _node_pos(*cell_a)
    cb, rb = _node_pos(*cell_b)
    if abs(cell_a[0] - cell_b[0]) + abs(cell_a[1] - cell_b[1]) != 1:
        return
    canvas[(ra + rb) // 2][(ca + cb) // 2] = symbol


class DisplayManager:
    """Builds the textual views shown by the command-line interface."""

    @staticmethod
    def render_map(riders=(), orders=(), route=None):
        """Render the 8x8 street map with riders, restaurants and customers.

        Args:
            riders: Iterable of Rider objects to display as 'R'.
            orders: Iterable of Order objects; restaurants are shown as 'S'
                and customers as 'C' for orders that are not completed.
            route: Optional ordered list of (x, y) points drawn as '*' segments.

        Returns:
            Multi-line string containing the map and a legend.
        """
        canvas = [[" "] * CANVAS_SIZE for _ in range(CANVAS_SIZE)]
        for gx in range(GRID_SIZE):
            for gy in range(GRID_SIZE):
                col, row = _node_pos(gx, gy)
                canvas[row][col] = "."
                if gx < GRID_SIZE - 1:
                    canvas[row][col + 1] = "#"
                if gy < GRID_SIZE - 1:
                    canvas[row - 1][col] = "#"

        if route:
            cells = [PathPlanner.cell_of(x, y) for x, y in route]
            for a, b in zip(cells, cells[1:]):
                _mark_edge(canvas, a, b, "*")

        def place(cell, symbol):
            col, row = _node_pos(*cell)
            canvas[row][col] = symbol

        for order in orders:
            if order.status == "completed":
                continue
            place(PathPlanner.cell_of(*order.cus_pos), "C")
            place(PathPlanner.cell_of(*order.res_pos), "S")
        for rider in riders:
            place(PathPlanner.cell_of(rider.x, rider.y), "R")

        lines = ["   " + "".join(str(c // 2) if c % 2 == 0 else " "
                                 for c in range(CANVAS_SIZE))]
        for row in range(CANVAS_SIZE):
            if row % 2 == 0:
                label = f"{GRID_SIZE - 1 - row // 2} "
            else:
                label = "  "
            lines.append(label + " " + "".join(canvas[row]))
        lines.append(LEGEND)
        return "\n".join(lines)

    @staticmethod
    def render_route(rider, order, route, eta, speed):
        """Render the route map for a newly assigned order.

        Args:
            rider: The assigned Rider.
            order: The Order that was assigned.
            route: Waypoints from the rider's position to restaurant and customer.
            eta: Estimated ticks until delivery.
            speed: The rider's speed in units per tick.

        Returns:
            Multi-line string with route information and the map.
        """
        points = [(rider.x, rider.y)] + list(route)
        lines = [
            f"Route for rider #{rider.rider_id}: speed {speed} units/tick, "
            f"estimated {eta} tick(s) to deliver",
            DisplayManager.render_map(riders=[rider], orders=[order], route=points),
        ]
        return "\n".join(lines)

    @staticmethod
    def render_status(funds, riders, tick):
        """Render the system snapshot including funds and every rider.

        Args:
            funds: Current system funds.
            riders: List of Rider objects.
            tick: Current simulated tick.

        Returns:
            Multi-line status string.
        """
        lines = [
            f"Tick: {tick}",
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
        ]
        for rider in riders:
            order_ids = [o.id for o in rider.orders] or "none"
            lines.append(
                f"  Rider #{rider.rider_id}: {rider.state_name} (state {rider.state}) "
                f"position=({rider.x},{rider.y}) speed={rider.speed} orders={order_ids}"
            )
        return "\n".join(lines)

    @staticmethod
    def render_orders(orders):
        """Render a table of order details.

        Args:
            orders: Iterable of Order objects.

        Returns:
            Multi-line table string, or a message when there are no orders.
        """
        orders = list(orders)
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Dist':>6} {'Taken':>6} {'Rider':>6} {'Status':>12}")
        lines = [header, "-" * len(header)]
        for o in orders:
            taken = "-" if o.time_taken is None else str(o.time_taken)
            rider = "-" if o.rider_id is None else f"#{o.rider_id}"
            lines.append(
                f"{o.id:>4} {o.start_time:>6} "
                f"{str(o.res_pos):>12} {str(o.cus_pos):>12} "
                f"{o.distance:>6} {taken:>6} {rider:>6} {o.status:>12}"
            )
        return "\n".join(lines)

    @staticmethod
    def render_riders_log(riders):
        """Render every recorded status change for all riders.

        Args:
            riders: List of Rider objects.

        Returns:
            Multi-line string with one line per logged event.
        """
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} (completed {rider.completed_count}):")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"  t={entry['time']:>4} {entry['event']:<20} order={order:<6} "
                    f"pos=({entry['x']},{entry['y']}) state={entry['state']}"
                )
        return "\n".join(lines) if lines else "No riders yet."
