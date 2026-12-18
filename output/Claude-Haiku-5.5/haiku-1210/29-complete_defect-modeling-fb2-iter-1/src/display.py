"""Display: ASCII map rendering and formatted text reports.

Map legend:
    R  rider          S  restaurant       C  customer
    *  route          #  street          .  empty cell
"""

from config import CONFIG, GRID_DIMENSION
from grid import Grid
from rider import STATE_NAMES


class DisplayManager:
    """Renders the map and text reports.

    Attributes:
        grid: The map being rendered.
        street_symbol: Character used for streets.
        empty_symbol: Character used for empty cells.
    """

    RIDER = "R"
    RESTAURANT = "S"
    CUSTOMER = "C"
    ROUTE = "*"

    def __init__(self, grid=None, street_symbol="#", empty_symbol="."):
        """Create a display manager.

        Args:
            grid: Grid to render (a new one is created if omitted).
            street_symbol: Symbol for streets.
            empty_symbol: Symbol for empty cells.
        """
        self.grid = grid or Grid()
        self.street_symbol = street_symbol
        self.empty_symbol = empty_symbol

    @staticmethod
    def _line(start, end):
        """Return cells on a Manhattan line from start to end (inclusive)."""
        (c0, r0), (c1, r1) = start, end
        cells = [(c0, r0)]
        col, row = c0, r0
        while col != c1:
            col += 1 if c1 > col else -1
            cells.append((col, row))
        while row != r1:
            row += 1 if r1 > row else -1
            cells.append((col, row))
        return cells

    def _trail_cells(self, points):
        """Convert a list of map points into a connected list of grid cells."""
        cells = []
        previous = None
        for x, y in points:
            cell = (Grid.cell_index(x), Grid.cell_index(y))
            if previous is None:
                cells.append(cell)
            else:
                cells.extend(self._line(previous, cell)[1:])
            previous = cell
        return cells

    def render_map(self, riders=(), orders=(), trail_points=()):
        """Render the 8x8 map as a multi-line string.

        Args:
            riders: Riders to mark with R.
            orders: Active orders whose restaurant (S) and customer (C)
                cells are marked.
            trail_points: Map points forming a route drawn with '*'.

        Returns:
            The rendered map text.
        """
        dim = GRID_DIMENSION
        canvas = [[self.empty_symbol] * dim for _ in range(dim)]

        for col, row in self._trail_cells(trail_points):
            canvas[row][col] = self.ROUTE
        for order in orders:
            if order.is_completed:
                continue
            rc, rr = Grid.cell_index(order.restaurant_x), Grid.cell_index(order.restaurant_y)
            cc, cr = Grid.cell_index(order.customer_x), Grid.cell_index(order.customer_y)
            canvas[rr][rc] = self.RESTAURANT
            canvas[cr][cc] = self.CUSTOMER
        for rider in riders:
            canvas[Grid.cell_index(rider.y)][Grid.cell_index(rider.x)] = self.RIDER

        width = 4 * dim + 1
        separator = "   " + self.street_symbol * width
        header_cells = [" "] * width
        for col in range(dim):
            header_cells[4 * col + 2] = str(col)
        lines = ["   " + "".join(header_cells).rstrip(), separator]
        for row in reversed(range(dim)):
            cells = "".join(
                f"{self.street_symbol} {canvas[row][col]} " for col in range(dim)
            )
            lines.append(f"{row:>2} {cells}{self.street_symbol}")
            lines.append(separator)
        lines.append("Legend: R=rider S=restaurant C=customer *=route "
                     f"{self.street_symbol}=street {self.empty_symbol}=empty")
        lines.append("Columns = x cell index (0-7), rows = y cell index (0-7, top is 7)")
        return "\n".join(lines)

    def render_order_route(self, order):
        """Render the route travelled for a single order.

        Args:
            order: The order whose path to draw.

        Returns:
            The rendered map text.
        """
        return self.render_map(riders=(), orders=[order], trail_points=order.path_points)

    def format_status(self, system):
        """Format the system status snapshot.

        Args:
            system: The SystemManager.

        Returns:
            Multi-line status text.
        """
        riders = system.riders
        active = system.order_manager.active_orders()
        lines = [
            f"Simulated time : {system.simulated_time} ticks",
            f"System funds   : {system.funds}",
            f"Riders         : {len(riders)} (recruit at >= {CONFIG['recruit_threshold']})",
            f"Active orders  : {len(active)}",
        ]
        for rider in riders:
            lines.append("  " + rider.describe() + (" [special]" if rider.special_case else ""))
        return "\n".join(lines)

    def format_orders(self, orders):
        """Format a table of orders.

        Args:
            orders: Iterable of Order objects.

        Returns:
            Multi-line table text.
        """
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Distance':>9} {'Taken':>6} {'Rider':>6} {'Status':<11}"
        )
        lines = [header, "-" * len(header)]
        orders = list(orders)
        if not orders:
            lines.append("No orders yet.")
        for o in orders:
            rest = f"({o.restaurant_x},{o.restaurant_y})"
            cust = f"({o.customer_x},{o.customer_y})"
            start = "-" if o.start_time is None else str(o.start_time)
            taken = "-" if o.time_taken is None else str(o.time_taken)
            rider = "-" if o.rider_id is None else f"R{o.rider_id}"
            lines.append(
                f"{o.id:>4} {start:>6} {rest:>12} {cust:>12} "
                f"{o.distance:>9.1f} {taken:>6} {rider:>6} {o.status:<11}"
            )
        return "\n".join(lines)

    def format_rider_logs(self, riders):
        """Format the status change history of every rider.

        Args:
            riders: Iterable of Rider objects.

        Returns:
            Multi-line log text.
        """
        lines = []
        for rider in riders:
            lines.append(f"Rider R{rider.rider_id}:")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                state = STATE_NAMES.get(entry["state"], "unknown")
                lines.append(
                    f"  t={entry['time']:>5}  {entry['event']:<22} order={order:<6} "
                    f"pos=({entry['x']},{entry['y']})  state={state}"
                )
        if not lines:
            lines.append("No riders.")
        return "\n".join(lines)
