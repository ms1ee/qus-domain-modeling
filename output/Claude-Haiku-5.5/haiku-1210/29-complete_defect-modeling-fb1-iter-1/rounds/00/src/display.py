"""Status displays and ASCII map rendering."""

from grid import CELL_SIZE, LATTICE_STEP, MAP_SIZE

STATE_NAMES = {0: "idle", 1: "picking up", 2: "delivering"}

MAP_SYMBOLS = {
    "rider": "R",
    "restaurant": "S",
    "customer": "C",
    "empty": ".",
    "street": "#",
    "route": "*",
}


class DisplayManager:
    """Renders the map and text reports.

    Attributes:
        map_symbols: Mapping of element names to ASCII symbols.
    """

    def __init__(self, symbols=None):
        self.map_symbols = dict(MAP_SYMBOLS)
        if symbols:
            self.map_symbols.update(symbols)

    def legend(self):
        """Return a one-line legend for the map symbols."""
        s = self.map_symbols
        return (f"{s['rider']} rider | {s['restaurant']} restaurant | "
                f"{s['customer']} customer | {s['empty']} cell center | "
                f"{s['street']} street | {s['route']} planned route")

    def render_map(self, riders=(), orders=(), route_points=None):
        """Render the 800x800 map as ASCII.

        The map is drawn on a lattice of points 50 units apart. Street points
        are '#', cell centers are '.', and overlays (route, restaurants,
        customers, riders) are drawn on top.

        Args:
            riders: Riders to show.
            orders: Orders whose restaurant/customer markers are shown
                (completed orders are skipped).
            route_points: Optional list of (x, y) points to draw as a route.

        Returns:
            Multi-line string.
        """
        points = MAP_SIZE // LATTICE_STEP + 1
        s = self.map_symbols
        canvas = {}
        for i in range(points):
            for j in range(points):
                x = i * LATTICE_STEP
                y = j * LATTICE_STEP
                if x % CELL_SIZE == LATTICE_STEP and y % CELL_SIZE == LATTICE_STEP:
                    canvas[(i, j)] = s["empty"]
                else:
                    canvas[(i, j)] = s["street"]

        def put(x, y, symbol):
            key = (x // LATTICE_STEP, y // LATTICE_STEP)
            if key in canvas:
                canvas[key] = symbol

        for x, y in route_points or ():
            put(x, y, s["route"])
        for order in orders:
            if order.status == "completed":
                continue
            put(order.res_center[0], order.res_center[1], s["restaurant"])
            put(order.cus_center[0], order.cus_center[1], s["customer"])
        for rider in riders:
            put(rider.x, rider.y, s["rider"])

        lines = []
        for j in reversed(range(points)):
            row = "".join(canvas[(i, j)] for i in range(points))
            lines.append(f"{j * LATTICE_STEP:>4} {row}")
        axis = "".join(
            str(i * LATTICE_STEP // CELL_SIZE) if (i * LATTICE_STEP) % CELL_SIZE == 0 else " "
            for i in range(points)
        )
        lines.append("     " + axis)
        lines.append("     (columns labelled in hundreds of units; rows show y)")
        return "\n".join(lines)

    def format_status(self, system):
        """Return the system status snapshot."""
        riders = system.riders
        lines = [
            f"Simulated tick : {system.current_tick}",
            f"System funds   : {system.funds}",
            f"Riders         : {len(riders)}",
            f"Pending orders : {len(system.order_manager.pending)}",
        ]
        for rider in riders:
            order_ids = [str(o.id) for o in rider.orders]
            lines.append(
                f"  Rider {rider.rider_id}: {STATE_NAMES.get(rider.state, 'unknown')}"
                f" at ({rider.x}, {rider.y}), speed {rider.speed},"
                f" orders [{', '.join(order_ids) or '-'}],"
                f" special_case={rider.special_case}"
            )
        return "\n".join(lines)

    def format_orders(self, orders):
        """Return a table of order details."""
        if not orders:
            return "No orders have been placed yet."

        def pt(x, y):
            return f"({x},{y})"

        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Distance':>9} {'Taken':>6} {'Rider':>6} {'Status':<12}")
        rows = [header, "-" * len(header)]
        for order in orders:
            taken = order.time_taken if order.status == "completed" else "-"
            rider = order.rider_id if order.rider_id is not None else "-"
            rows.append(
                f"{order.id:>4} {order.start_time:>6} "
                f"{pt(order.restaurant_x, order.restaurant_y):>12} "
                f"{pt(order.customer_x, order.customer_y):>12} "
                f"{order.distance:>9} {taken!s:>6} {rider!s:>6} {order.status:<12}"
            )
        return "\n".join(rows)

    def format_riders(self, riders):
        """Return the chronological status-change log for all riders."""
        if not riders:
            return "No riders have been recruited yet."
        lines = []
        for rider in riders:
            lines.append(f"Rider {rider.rider_id} ({len(rider.log)} events):")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = entry["order_id"] if entry["order_id"] is not None else "-"
                lines.append(
                    f"  tick {entry['tick']:>4} | {entry['event']:<22} | "
                    f"order {order} | ({entry['x']}, {entry['y']})"
                )
        return "\n".join(lines)

    def format_route(self, rider, route):
        """Return a summary of the route assigned to ``rider``."""
        return (f"Assigned rider {rider.rider_id}: speed {rider.speed} units/tick, "
                f"estimated {route.estimated_ticks} tick(s), "
                f"distance {route.total_distance} units")
