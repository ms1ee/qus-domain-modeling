"""Text rendering for status reports, tables, route maps, and help."""

from order_model import STATUS_COMPLETED
from settings import CELL_SIZE, LATTICE_STEP, MAP_SIZE, STATE_NAMES

SYM_RESTAURANT = "S"
SYM_CUSTOMER = "C"
SYM_INTERSECTION = "+"
SYM_H_STREET = "-"
SYM_V_STREET = "|"
SYM_EMPTY = "."
SYM_ROUTE = "*"

HELP_TEXT = """Commands (aliases in parentheses; every command advances one tick):
  start (s) [rx ry cx cy]  Create an order: restaurant then customer (0-800).
                           Without arguments you are prompted for them.
  status (st)              System funds, riders, their state and orders.
  orders (o)               Details of all orders.
  riders (r)               Status-change log of all riders.
  map (m)                  ASCII map with riders, restaurants and customers.
  tick (t) [n]             Advance the simulation by n extra ticks (default 1).
  save (sv) [file]         Save a JSON snapshot (default snapshot.json).
  history (hi)             Show the command history.
  help (h, ?)              Show this help.
  quit (q, exit, x)        Exit the program.
Tip: at the coordinate prompt type 'cancel' to abort."""


class DisplayManager:
    """Builds human-readable text for the command-line interface."""

    def render_map(self, riders=(), orders=(), route=()):
        """Render the 17x17 lattice map as ASCII text.

        Args:
            riders: Rider objects to draw (digit = last digit of rider ID).
            orders: Order objects whose restaurant (S) and customer (C)
                locations are drawn; completed orders are skipped.
            route: (x, y) points to highlight with '*'.

        Returns:
            str: Multi-line map text including a legend.
        """
        steps = MAP_SIZE // LATTICE_STEP + 1
        grid = [[self._base_symbol(col * LATTICE_STEP, row * LATTICE_STEP)
                 for col in range(steps)] for row in range(steps)]

        for x, y in route:
            col, row = x // LATTICE_STEP, y // LATTICE_STEP
            if grid[row][col] not in (SYM_RESTAURANT, SYM_CUSTOMER):
                grid[row][col] = SYM_ROUTE

        for order in orders:
            if order.status == STATUS_COMPLETED:
                continue
            rx, ry = order.res_pos
            cx, cy = order.cus_pos
            grid[ry // LATTICE_STEP][rx // LATTICE_STEP] = SYM_RESTAURANT
            grid[cy // LATTICE_STEP][cx // LATTICE_STEP] = SYM_CUSTOMER

        for rider in riders:
            grid[rider.y // LATTICE_STEP][rider.x // LATTICE_STEP] = str(
                rider.rider_id % 10)

        labels = []
        for col in range(steps):
            x = col * LATTICE_STEP
            labels.append(str(x // CELL_SIZE) if x % CELL_SIZE == 0 else " ")
        lines = ["      x (hundreds) " + " ".join(labels)]
        for row in reversed(range(steps)):
            cells = " ".join(grid[row])
            lines.append(f"{row * LATTICE_STEP:>4} {cells}")
        lines.append("Legend: S restaurant  C customer  + intersection  "
                     "-/| street  . empty cell  * route  0-9 riders")
        return "\n".join(lines)

    @staticmethod
    def _base_symbol(x, y):
        """Return the static map symbol for a lattice point."""
        if x % CELL_SIZE == 0 and y % CELL_SIZE == 0:
            return SYM_INTERSECTION
        if y % CELL_SIZE == 0:
            return SYM_H_STREET
        if x % CELL_SIZE == 0:
            return SYM_V_STREET
        return SYM_EMPTY

    def render_status(self, funds, riders, pending_count):
        """Render the system status snapshot.

        Args:
            funds: Current system funds.
            riders: List of Rider objects.
            pending_count: Number of orders waiting for a rider.

        Returns:
            str: Formatted status text.
        """
        lines = [
            f"System funds   : {funds}",
            f"Riders        : {len(riders)}",
            f"Pending orders: {pending_count}",
        ]
        if not riders:
            lines.append("  (no riders on duty)")
        for rider in riders:
            ids = ", ".join(f"#{order.id}" for order in rider.orders) or "none"
            flag = "  [special]" if rider.special_case else ""
            lines.append(
                f"  Rider #{rider.rider_id:<3} at ({rider.x:>3},{rider.y:>3})"
                f"  {rider.state_name:<11} speed={rider.speed:<4}"
                f" orders={len(rider.orders)} [{ids}]{flag}")
        return "\n".join(lines)

    def render_orders(self, orders):
        """Render a table with the details of every order.

        Args:
            orders: Iterable of Order objects.

        Returns:
            str: Formatted table text.
        """
        orders = list(orders)
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4}  {'Start':>5}  {'Restaurant':<11}  "
                  f"{'Customer':<11}  {'Dist':>5}  {'Taken':>5}  "
                  f"{'Rider':>6}  {'Status':<11}")
        lines = [header, "-" * len(header)]
        for order in orders:
            res = f"({order.res_pos[0]},{order.res_pos[1]})"
            cus = f"({order.cus_pos[0]},{order.cus_pos[1]})"
            taken = order.elapsed
            taken_text = str(taken) if taken is not None else "-"
            rider_text = (f"#{order.rider_id}"
                          if order.rider_id is not None else "-")
            lines.append(
                f"{order.id:>4}  {order.start_time:>5}  {res:<11}  "
                f"{cus:<11}  {order.distance:>5}  {taken_text:>5}  "
                f"{rider_text:>6}  {order.status:<11}")
        return "\n".join(lines)

    def render_rider_log(self, riders):
        """Render every recorded status change of all riders in time order.

        Args:
            riders: Iterable of Rider objects.

        Returns:
            str: Chronological log text.
        """
        entries = []
        for rider in riders:
            entries.extend(rider.log)
        if not entries:
            return "No rider events recorded."
        entries.sort(key=lambda e: (e["tick"], e["rider_id"]))
        lines = []
        for entry in entries:
            order_text = (f"order #{entry['order_id']}"
                          if entry["order_id"] is not None else "-")
            state = STATE_NAMES.get(entry["state"], "unknown")
            lines.append(
                f"t={entry['tick']:>4}  rider #{entry['rider_id']:<3}  "
                f"{entry['event']:<20}  {order_text:<12}  "
                f"at ({entry['x']:>3},{entry['y']:>3})  state={state}")
        return "\n".join(lines)

    def render_route_summary(self, rider, pickup_ticks, delivery_ticks,
                             total_units, queued_orders):
        """Render the route summary shown after an order is assigned.

        Args:
            rider: The assigned Rider.
            pickup_ticks: Estimated ticks to reach the restaurant.
            delivery_ticks: Estimated ticks from restaurant to customer.
            total_units: Total route length in map units.
            queued_orders: Number of orders queued ahead of this one.

        Returns:
            str: Summary text.
        """
        lines = [
            "Route summary:",
            f"  Rider #{rider.rider_id} speed {rider.speed} units/tick",
            f"  Pickup leg  : {pickup_ticks} tick(s)",
            f"  Delivery leg: {delivery_ticks} tick(s)",
            f"  Total       : {total_units} units, "
            f"~{pickup_ticks + delivery_ticks} tick(s)",
        ]
        if queued_orders > 0:
            lines.append(f"  Note: {queued_orders} order(s) queued ahead; "
                         "the estimate ignores the queue.")
        return "\n".join(lines)

    def render_help(self):
        """Return the command help text."""
        return HELP_TEXT
