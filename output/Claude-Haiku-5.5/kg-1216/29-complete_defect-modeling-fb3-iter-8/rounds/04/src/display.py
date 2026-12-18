"""Status display and ASCII map visualisation."""

from typing import Iterable, List, Optional, Tuple

import grid
from order_model import Order
from rider import STATE_NAMES

SYMBOLS = {
    "rider": "R",
    "restaurant": "S",
    "customer": "C",
    "empty": ".",
    "street": "#",
}


class DisplayManager:
    """Formats system state for the command line."""

    def __init__(self, system):
        """Create a display bound to a system manager.

        Args:
            system: A ``SystemManager`` instance.
        """
        self.system = system
        self.map_symbols = dict(SYMBOLS)

    def render_map(self, route: Optional[Iterable[Tuple[int, int]]] = None) -> str:
        """Render the 8x8 ASCII map.

        Streets (route cells) are drawn with ``#``. Active restaurants are
        ``S``, active customers are ``C`` and riders are ``R``.

        Args:
            route: Optional extra route to highlight.

        Returns:
            Multi-line string containing the map and legend.
        """
        size = grid.GRID_DIMENSION
        cells = [[self.map_symbols["empty"]] * size for _ in range(size)]

        def put(point, symbol):
            col, row = grid.cell_index(point)
            cells[row][col] = symbol

        for point in route or []:
            put(point, self.map_symbols["street"])
        for rider in self.system.riders:
            for point in rider.route_points():
                put(point, self.map_symbols["street"])
        for order in self.system.order_manager.active_orders():
            put(order.restaurant, self.map_symbols["restaurant"])
            put(order.customer, self.map_symbols["customer"])
        for rider in self.system.riders:
            put(rider.position, self.map_symbols["rider"])

        lines = ["     " + " ".join(str(c) for c in range(size))]
        for row in reversed(range(size)):
            lines.append(f"y{row:>2}  " + " ".join(cells[row]))
        lines.append("Legend: R rider  S restaurant  C customer  "
                     "# street  . empty")
        return "\n".join(lines)

    def format_status(self) -> str:
        """Return a snapshot of funds, tick, riders and their orders."""
        system = self.system
        riders = system.riders
        pending = len(system.order_manager.pending)
        lines = [
            f"System funds : {system.funds}",
            f"Current tick : {system.current_tick}",
            f"Rider count  : {len(riders)}",
            f"Pending orders: {pending}",
        ]
        for rider in riders:
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider {rider.rider_id:<3} pos=({rider.x},{rider.y}) "
                f"state={rider.state_name:<11} speed={rider.speed} "
                f"orders={order_ids} special_case={rider.special_case}"
            )
        return "\n".join(lines)

    def format_orders(self, orders: Iterable[Order]) -> str:
        """Return a table of order details.

        Args:
            orders: Orders to display.

        Returns:
            Formatted table text.
        """
        orders = list(orders)
        if not orders:
            return "No orders."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Dist':>6} {'Taken':>6} {'Rider':>6} {'Status':>10}")
        lines = [header, "-" * len(header)]
        for o in orders:
            rest = f"({o.restaurant[0]},{o.restaurant[1]})"
            cust = f"({o.customer[0]},{o.customer[1]})"
            taken = "-" if o.time_taken is None else str(o.time_taken)
            rider = "-" if o.rider_id is None else str(o.rider_id)
            lines.append(
                f"{o.id:>4} {o.start_time:>6} {rest:>12} {cust:>12} "
                f"{o.distance:>6} {taken:>6} {rider:>6} {o.status:>10}"
            )
        return "\n".join(lines)

    def format_riders(self) -> str:
        """Return every recorded status event for all riders."""
        entries = []
        for rider in self.system.riders:
            entries.extend(rider.log)
        if not entries:
            return "No status events."
        entries.sort(key=lambda e: (e["time"], e["rider_id"]))
        lines = []
        for e in entries:
            order = "-" if e["order_id"] is None else str(e["order_id"])
            state = STATE_NAMES.get(e["state"], "unknown")
            lines.append(
                f"[t={e['time']:>4}] Rider {e['rider_id']:<3} {e['event']:<22} "
                f"state={state:<11} pos=({e['x']},{e['y']}) order={order}"
            )
        return "\n".join(lines)

    def format_order_result(self, result: dict) -> str:
        """Return a summary for a newly submitted order.

        Args:
            result: Dictionary returned by ``SystemManager.submit_order``.

        Returns:
            Multi-line summary including the route map.
        """
        order = result["order"]
        rx, ry = order.raw_coordinates[0], order.raw_coordinates[1]
        cx, cy = order.raw_coordinates[2], order.raw_coordinates[3]
        rest = result["restaurant"]
        cust = result["customer"]
        lines = [
            f"Order #{order.id} created.",
            f"  Restaurant input ({rx},{ry}) -> grid centre {rest}",
            f"  Customer   input ({cx},{cy}) -> grid centre {cust}",
        ]
        new_riders = result["new_riders"]
        if new_riders:
            ids = ", ".join(str(r.rider_id) for r in new_riders)
            lines.append(f"  New rider added: {ids}")
        else:
            lines.append("  New rider added: no")
        rider = result["rider"]
        if rider is None:
            lines.append("  Assignment: pending (no idle rider available)")
            return "\n".join(lines)
        lines.append(f"  Assigned rider: {rider.rider_id} (state: "
                     f"{rider.state_name})")
        lines.append(f"  Speed: {rider.speed} units/tick")
        lines.append(f"  Route distance: {result['distance']} units, "
                     f"estimated time: {result['eta']} ticks")
        lines.append("  Route map:")
        lines.append(self.render_map(result["route"]))
        return "\n".join(lines)


HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant and customer coordinates 0-800).
                       Prompts for the four values if none are given.
  status (st)          Show funds, riders and their orders.
  orders (o)           Show all order details.
  riders (r)           Show the status-change log of every rider.
  map (m)              Show the ASCII map.
  tick [n] (t)         Advance the simulation by n ticks (default 1).
  history              Show command history.
  !!                   Repeat the previous command.
  help (h, ?)          Show this help.
  quit (q) / exit (e)  Exit the program."""
