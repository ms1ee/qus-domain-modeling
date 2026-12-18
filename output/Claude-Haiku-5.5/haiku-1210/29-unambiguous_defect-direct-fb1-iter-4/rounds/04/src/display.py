"""Status displays and ASCII map visualisation."""

import globalvar
from path_planner import CELL_SIZE, HALF_CELL, MAP_SIZE
from rider import STATE_NAMES

SYMBOLS = {
    "intersection": "+",
    "vertical": "|",
    "horizontal": "-",
    "empty": " ",
    "restaurant": "R",
    "customer": "C",
    "route": "*",
}


class DisplayManager:
    """Render status information and the command-line map as text.

    The map is drawn on a 17x17 canvas where each character represents 50
    units. Street grid lines fall on even columns/rows; cell centres (where
    restaurants and customers are located) fall on odd columns/rows.
    """

    def render_map(self, riders, orders, route=None):
        """Render the ASCII map.

        Args:
            riders: Iterable of Rider objects (shown as their id modulo 10).
            orders: Iterable of Order objects; active orders show R and C.
            route: Optional list of points drawn as ``*``.

        Returns:
            Multi-line string of the map.
        """
        size = MAP_SIZE // HALF_CELL + 1
        canvas = [[" "] * size for _ in range(size)]
        for r in range(size):
            y = MAP_SIZE - r * HALF_CELL
            for c in range(size):
                x = c * HALF_CELL
                if x % CELL_SIZE == 0 and y % CELL_SIZE == 0:
                    ch = SYMBOLS["intersection"]
                elif x % CELL_SIZE == 0:
                    ch = SYMBOLS["vertical"]
                elif y % CELL_SIZE == 0:
                    ch = SYMBOLS["horizontal"]
                else:
                    ch = SYMBOLS["empty"]
                canvas[r][c] = ch

        def place(point, symbol):
            """Draw ``symbol`` at the canvas cell nearest to ``point``."""
            x, y = point
            c = min(max(round(x / HALF_CELL), 0), size - 1)
            r = min(max(round((MAP_SIZE - y) / HALF_CELL), 0), size - 1)
            canvas[r][c] = symbol

        for point in route or []:
            place(point, SYMBOLS["route"])
        for order in orders or []:
            if order.status == "completed":
                continue
            place(order.res_pos, SYMBOLS["restaurant"])
            place(order.cus_pos, SYMBOLS["customer"])
        for rider in riders or []:
            place((rider.x, rider.y), str(rider.rider_id % 10))

        lines = ["     x/100: " + "".join(
            str(c // 2) if c % 2 == 0 else " " for c in range(size)
        )]
        for r in range(size):
            y = MAP_SIZE - r * HALF_CELL
            label = f"{y:>4} " if y % CELL_SIZE == 0 else "     "
            lines.append(label + "".join(canvas[r]))
        lines.append(
            "Legend: + intersection  | / - street  R restaurant  "
            "C customer  * route  0-9 rider id (mod 10)"
        )
        return "\n".join(lines)

    def render_status(self, funds, riders, time):
        """Render the system snapshot: funds, riders, states and orders."""
        lines = [
            f"Simulated time: {time} tick(s)",
            f"System funds:   {funds}",
            f"Riders:         {len(riders)}",
        ]
        for rider in riders:
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id:<3} state={STATE_NAMES.get(rider.state, '?'):<12}"
                f" pos=({rider.x},{rider.y}) speed={rider.speed}"
                f" orders={len(rider.orders)} {order_ids}"
            )
        return "\n".join(lines)

    def render_orders(self, orders):
        """Render a table of all orders."""
        header = (
            f"{'ID':>4} {'Status':<12} {'Start':>6} {'Restaurant':<12} "
            f"{'Customer':<12} {'Dist':>5} {'Taken':>6} {'Rider':>6}"
        )
        lines = [header, "-" * len(header)]
        if not orders:
            lines.append("No orders yet.")
        for order in orders:
            taken = "-" if order.time_taken is None else str(order.time_taken)
            rider = "-" if order.rider_id is None else f"#{order.rider_id}"
            lines.append(
                f"{order.id:>4} {order.status:<12} {order.created_time:>6} "
                f"{str(order.res_pos):<12} {str(order.cus_pos):<12} "
                f"{order.distance:>5} {taken:>6} {rider:>6}"
            )
        return "\n".join(lines)

    def render_rider_events(self, riders):
        """Render every status change logged by every rider."""
        lines = []
        for rider in riders:
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else entry["order_id"]
                lines.append(
                    f"t={entry['time']:>5} rider #{rider.rider_id:<3} "
                    f"{entry['event']:<22} order={order!s:<5} "
                    f"pos=({entry['x']},{entry['y']}) "
                    f"state={STATE_NAMES.get(entry['state'], '?')}"
                )
        return "\n".join(lines) if lines else "No rider events recorded."

    def render_order_result(self, result):
        """Render the summary returned by OrderManager.create_and_dispatch."""
        order = result["order"]
        rider = result["rider"]
        lines = [
            f"Order #{order.id} created.",
            f"Restaurant grid position: {result['restaurant']}",
            f"Customer grid position:   {result['customer']}",
            f"Assigned rider: #{rider.rider_id} (speed {rider.speed} units/tick, "
            f"state {STATE_NAMES.get(rider.state, '?')})",
            f"New rider added: {'Yes' if result['new_rider'] else 'No'}",
            f"Estimated time: {result['eta_ticks']} tick(s) "
            f"({len(result['route']) - 1} units of travel)",
        ]
        return "\n".join(lines)

    def render_help(self):
        """Return the help text for all commands."""
        return "\n".join([
            "Commands:",
            "  start [rx ry cx cy]  create an order (prompts when args omitted)",
            "  status (s)           system funds and rider states  [alias: st]",
            "  orders (o)           all orders",
            "  riders (r)           rider status change log",
            "  map (m)              ASCII map with riders and active orders",
            "  tick [n] (t)         advance the simulation by n ticks",
            "  save                 save state to state.json",
            "  history              show command history",
            "  !! / !n              repeat last / n-th command from history",
            "  help (h, ?)          show this help",
            "  quit / exit (q, x)   leave the program",
            f"Coordinates range 0-{MAP_SIZE}.",
        ])

    def show_summary(self):
        """Return a one-line summary of the simulation."""
        return (
            f"[time={globalvar.get_value('time', 0)} "
            f"funds={globalvar.get_value('funds', 0)} "
            f"riders={len(globalvar.get_value('riders') or [])}]"
        )
