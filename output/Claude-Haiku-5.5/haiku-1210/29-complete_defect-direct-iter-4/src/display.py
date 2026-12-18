"""Display helpers: ASCII map, status, order and rider log views."""

import grid

RIDER_SYMBOL = "R"
RESTAURANT_SYMBOL = "S"
CUSTOMER_SYMBOL = "C"
EMPTY_SYMBOL = "."
STREET_SYMBOL = "#"

STATE_LABELS = {0: "idle", 1: "picking up", 2: "delivering"}


class DisplayManager:
    """Renders text views of the simulation state."""

    def render_map(self, riders=None, orders=None, route=None):
        """Render the 8x8 ASCII map.

        Row 7 is printed at the top so that y grows upward. Symbols:
        ``R`` rider, ``S`` restaurant, ``C`` customer, ``#`` street cell
        on the route, ``.`` empty. Route links between adjacent cells are
        drawn as ``-`` (horizontal) and ``|`` (vertical).

        Args:
            riders: Iterable of riders to mark.
            orders: Iterable of orders; active ones show S and C.
            route: Optional list of ``(x, y)`` points to draw.

        Returns:
            str: Multi-line map text.
        """
        size = grid.GRID_DIM
        cells = [[EMPTY_SYMBOL] * size for _ in range(size)]
        links = set()
        if route:
            cell_path = [grid.cell_of(*p) for p in route]
            for col, row in cell_path:
                cells[row][col] = STREET_SYMBOL
            for cell_a, cell_b in zip(cell_path, cell_path[1:]):
                if cell_a != cell_b:
                    links.add(frozenset((cell_a, cell_b)))
        for order in orders or []:
            if not order.is_active():
                continue
            col, row = grid.cell_of(*order.res_pos)
            cells[row][col] = RESTAURANT_SYMBOL
            col, row = grid.cell_of(*order.cus_pos)
            cells[row][col] = CUSTOMER_SYMBOL
        for rider in riders or []:
            col, row = grid.cell_of(rider.x, rider.y)
            cells[row][col] = RIDER_SYMBOL

        lines = ["Map (8x8, 100x100 units per cell, y increases upward):"]
        width = 2 * size - 1
        for row in range(size - 1, -1, -1):
            line = [" "] * width
            for col in range(size):
                line[2 * col] = cells[row][col]
                if (col < size - 1 and frozenset(
                        ((col, row), (col + 1, row))) in links):
                    line[2 * col + 1] = "-"
            lines.append(f"{row * grid.CELL_SIZE + 50:>4} "
                         + "".join(line).rstrip())
            if row > 0:
                vline = [" "] * width
                for col in range(size):
                    if frozenset(((col, row), (col, row - 1))) in links:
                        vline[2 * col] = "|"
                lines.append("     " + "".join(vline).rstrip())
        lines.append("     " + " ".join(str(c) for c in range(size)))
        lines.append("Legend: R=rider S=restaurant C=customer "
                     "#=route street .=empty -,|=route link")
        return "\n".join(lines)

    def render_status(self, funds, riders, orders):
        """Render the system snapshot shown by the ``status`` command.

        Args:
            funds: Current fund balance.
            riders: List of riders.
            orders: List of active orders.

        Returns:
            str: Multi-line status text.
        """
        lines = [f"System funds: {funds}",
                 f"Riders: {len(riders)}",
                 f"Active orders: {len(orders)}"]
        for rider in riders:
            order_text = ", ".join(
                f"#{order.id}({order.status})" for order in rider.orders)
            lines.append(
                f"  Rider #{rider.rider_id}: {rider.state_name} at "
                f"({rider.x},{rider.y}) speed={rider.speed} "
                f"orders=[{order_text or 'none'}]")
        return "\n".join(lines)

    def render_orders(self, orders):
        """Render a table of all orders.

        Args:
            orders: Iterable of ``Order`` objects.

        Returns:
            str: Table text.
        """
        orders = list(orders)
        if not orders:
            return "No orders recorded."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} "
                  f"{'Customer':>12} {'Distance':>9} {'Time':>6} "
                  f"{'Rider':>6} {'Status':>12}")
        lines = [header, "-" * len(header)]
        for order in orders:
            rider = "-" if order.rider_id is None else f"#{order.rider_id}"
            time_taken = "-" if order.time_taken is None else order.time_taken
            res = f"({order.res_pos[0]},{order.res_pos[1]})"
            cus = f"({order.cus_pos[0]},{order.cus_pos[1]})"
            lines.append(
                f"{order.id:>4} {order.start_tick:>6} {res:>12} "
                f"{cus:>12} {order.distance:>9} {str(time_taken):>6} "
                f"{rider:>6} {order.status:>12}")
        return "\n".join(lines)

    def render_rider_log(self, riders):
        """Render the status change history of all riders.

        Args:
            riders: Iterable of riders.

        Returns:
            str: Log text, one line per event.
        """
        lines = []
        for rider in riders:
            for entry in rider.log:
                order_text = ("-" if entry["order_id"] is None
                              else f"#{entry['order_id']}")
                lines.append(
                    f"tick {entry['tick']:>5} | rider #{rider.rider_id} | "
                    f"{entry['event']:<20} | order {order_text:>5} | "
                    f"pos ({entry['x']},{entry['y']})")
        return "\n".join(lines) if lines else "No rider events recorded."

    def render_route_summary(self, rider, order, route, eta_ticks):
        """Render the summary shown after an order is assigned.

        Args:
            rider: The assigned rider.
            order: The newly assigned order.
            route: Planned waypoint list.
            eta_ticks: Estimated number of ticks to complete the order.

        Returns:
            str: Summary text.
        """
        distance = self_distance(rider, route)
        return "\n".join([
            f"Rider #{rider.rider_id} assigned to order #{order.id}",
            f"  Speed: {rider.speed} units/tick",
            f"  Route: {len(route)} waypoints, {distance} units, "
            f"about {eta_ticks} ticks",
            f"  Rider state: {rider.state_name}, "
            f"queued orders: {len(rider.orders)}",
        ])


def self_distance(rider, route):
    """Return the Manhattan length of ``route`` from the rider position."""
    total = 0
    current = (rider.x, rider.y)
    for point in route:
        total += grid.manhattan(current, point)
        current = point
    return total
