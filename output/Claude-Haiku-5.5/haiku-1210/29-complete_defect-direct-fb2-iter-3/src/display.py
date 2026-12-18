"""Status displays, route rendering and the ASCII map."""

import math

import config
from path_planner import PathPlanner
from rider import STATE_NAMES


class DisplayManager:
    """Builds text output for the command-line interface.

    Map layout: intersections are drawn at even canvas rows/columns and
    shown as '.', streets between them are '#'. Riders are 'R', restaurants
    'S', customers 'C', and planned routes '*'.
    """

    NODE_CHAR = "."
    STREET_CHAR = "#"
    EMPTY_CHAR = " "
    ROUTE_CHAR = "*"
    RIDER_CHAR = "R"
    RESTAURANT_CHAR = "S"
    CUSTOMER_CHAR = "C"

    CANVAS_SIZE = 2 * config.GRID_SIZE - 1

    @classmethod
    def to_canvas(cls, x: int, y: int) -> tuple:
        """Convert a map coordinate to a (row, col) canvas position.

        Args:
            x: Map x coordinate.
            y: Map y coordinate.

        Returns:
            Tuple ``(row, col)`` clamped to the canvas.
        """
        half = config.CELL_SIZE // 2
        col = int(round((x - config.CELL_CENTER_OFFSET) / half))
        row = int(round((y - config.CELL_CENTER_OFFSET) / half))
        top = cls.CANVAS_SIZE - 1
        return min(top, max(0, row)), min(top, max(0, col))

    def render_map(self, riders=None, orders=None, route=None) -> str:
        """Render the ASCII map with riders, orders and an optional route.

        Args:
            riders: Riders to draw as 'R'.
            orders: Orders whose restaurant ('S') and customer ('C')
                locations should be drawn.
            route: Optional node path drawn as connected '*' segments.

        Returns:
            Multi-line string containing the map and a legend.
        """
        size = self.CANVAS_SIZE
        canvas = []
        for row in range(size):
            line = []
            for col in range(size):
                if row % 2 == 0 and col % 2 == 0:
                    line.append(self.NODE_CHAR)
                elif row % 2 == 0 or col % 2 == 0:
                    line.append(self.STREET_CHAR)
                else:
                    line.append(self.EMPTY_CHAR)
            canvas.append(line)

        if route:
            for a, b in zip(route, route[1:]):
                ra, ca = self.to_canvas(*a)
                rb, cb = self.to_canvas(*b)
                canvas[ra][ca] = self.ROUTE_CHAR
                canvas[rb][cb] = self.ROUTE_CHAR
                canvas[(ra + rb) // 2][(ca + cb) // 2] = self.ROUTE_CHAR

        for order in orders or []:
            r, c = self.to_canvas(*order.restaurant)
            canvas[r][c] = self.RESTAURANT_CHAR
            r, c = self.to_canvas(*order.customer)
            canvas[r][c] = self.CUSTOMER_CHAR

        for rider in riders or []:
            r, c = self.to_canvas(rider.x, rider.y)
            canvas[r][c] = self.RIDER_CHAR

        lines = ["    " + "".join(
            str(c // 2) if c % 2 == 0 else " " for c in range(size))]
        for row_index, line in enumerate(canvas):
            label = f"{row_index // 2} |" if row_index % 2 == 0 else "  |"
            lines.append(label + "".join(line))
        lines.append("Legend: R=Rider S=Restaurant C=Customer "
                     ".=intersection #=street *=route")
        lines.append("Rows = y cell index (top 0), columns = x cell index "
                     "(left 0)")
        return "\n".join(lines)

    def render_status(self, funds: int, riders, tick: int) -> str:
        """Render a snapshot of funds, riders and their orders.

        Args:
            funds: Current fund balance.
            riders: Iterable of Rider objects.
            tick: Current simulated tick.

        Returns:
            Multi-line status text.
        """
        riders = list(riders)
        lines = [
            f"Simulation tick: {tick}",
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
        ]
        for rider in riders:
            order_text = ", ".join(
                f"#{o.id}({o.status})" for o in rider.orders) or "none"
            lines.append(
                f"  Rider {rider.rider_id}: {STATE_NAMES[rider.state]} at "
                f"({rider.x},{rider.y}) speed={rider.speed} "
                f"orders={order_text}"
            )
        return "\n".join(lines)

    def render_orders(self, orders) -> str:
        """Render details for every order.

        Args:
            orders: Iterable of Order objects.

        Returns:
            Multi-line text, one line per order.
        """
        orders = list(orders)
        if not orders:
            return "No orders yet."
        lines = []
        for o in orders:
            taken = o.time_taken if o.time_taken is not None else "-"
            rider = o.rider_id if o.rider_id is not None else "-"
            lines.append(
                f"#{o.id} start_tick={o.start_tick} "
                f"restaurant={o.raw_restaurant}->{o.restaurant} "
                f"customer={o.raw_customer}->{o.customer} "
                f"distance={o.distance} time={taken} rider={rider} "
                f"status={o.status}"
            )
        return "\n".join(lines)

    def render_riders(self, riders) -> str:
        """Render the complete event log of every rider.

        Args:
            riders: Iterable of Rider objects.

        Returns:
            Multi-line text with one row per recorded status change.
        """
        riders = list(riders)
        if not riders:
            return "No riders."
        lines = []
        for rider in riders:
            lines.append(f"Rider {rider.rider_id} "
                         f"(speed {rider.speed}, state "
                         f"{STATE_NAMES[rider.state]}):")
            for entry in rider.log:
                order = entry["order_id"] if entry["order_id"] else "-"
                lines.append(
                    f"  tick {entry['tick']:>4} | {entry['event']:<20} | "
                    f"order {order} | at ({entry['x']},{entry['y']}) | "
                    f"state {STATE_NAMES[entry['state']]}"
                )
        return "\n".join(lines)

    def render_route(self, rider, order) -> str:
        """Render the planned route for an order from the rider's position.

        Args:
            rider: The assigned rider.
            order: The order being routed.

        Returns:
            Text with speed, length, estimated ticks and the route map.
        """
        path, _ = PathPlanner.plan_route(
            (rider.x, rider.y), [order.restaurant, order.customer])
        length = PathPlanner.path_length(path)
        ticks = math.ceil(length / rider.speed) if length else 0
        header = [
            f"Route for rider {rider.rider_id} (speed {rider.speed} "
            f"units/tick):",
            f"Length {length} units, estimated {ticks} tick(s) to deliver.",
        ]
        return "\n".join(header) + "\n" + self.render_map(
            riders=[rider], orders=[order], route=path)
