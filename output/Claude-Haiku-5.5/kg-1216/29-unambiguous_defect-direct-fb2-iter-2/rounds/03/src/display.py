"""Status text and ASCII map rendering.

Map characters (each character column/row = 50 map units):
    +  grid intersection          -  horizontal street
    |  vertical street            .  empty restaurant/customer cell
    R  restaurant                 C  customer
    @  rider                      *  planned route
"""

import config
from order_model import STATUS_COMPLETED
from rider import STATE_NAMES

SYMBOL_INTERSECTION = "+"
SYMBOL_H_STREET = "-"
SYMBOL_V_STREET = "|"
SYMBOL_EMPTY = "."
SYMBOL_RESTAURANT = "R"
SYMBOL_CUSTOMER = "C"
SYMBOL_RIDER = "@"
SYMBOL_ROUTE = "*"

LEGEND = ("Legend: + intersection  - | street  . empty cell  "
          "R restaurant  C customer  @ rider  * planned route")


class DisplayManager:
    """Formats status tables and renders the command-line map."""

    @staticmethod
    def render_map(riders=None, orders=None, route=None):
        """Render the 8x8 grid as an ASCII map.

        Args:
            riders: Optional iterable of Rider objects to mark.
            orders: Optional iterable of Order objects; active orders have
                their restaurant (R) and customer (C) marked.
            route: Optional list of (x, y) points to draw as a route.

        Returns:
            Multi-line string containing the map and legend.
        """
        step = config.CELL_SIZE // 2
        size = 2 * config.GRID_DIM + 1
        canvas = []
        for row in range(size):
            line = []
            for col in range(size):
                on_x_line = col % 2 == 0
                on_y_line = row % 2 == 0
                if on_x_line and on_y_line:
                    line.append(SYMBOL_INTERSECTION)
                elif on_y_line:
                    line.append(SYMBOL_H_STREET)
                elif on_x_line:
                    line.append(SYMBOL_V_STREET)
                else:
                    line.append(SYMBOL_EMPTY)
            canvas.append(line)

        def plot(x, y, symbol):
            canvas[y // step][x // step] = symbol

        for x, y in route or []:
            plot(x, y, SYMBOL_ROUTE)
        for order in orders or []:
            if order.is_active():
                plot(order.res_pos[0], order.res_pos[1], SYMBOL_RESTAURANT)
                plot(order.cus_pos[0], order.cus_pos[1], SYMBOL_CUSTOMER)
        for rider in riders or []:
            plot(rider.x, rider.y, SYMBOL_RIDER)

        lines = []
        for row in range(size):
            label = f"{row * step:>4} "
            lines.append(label + "".join(canvas[row]))
        lines.append("")
        lines.append("x increases to the right; y increases downward "
                     f"(each character = {step} units)")
        lines.append(LEGEND)
        return "\n".join(lines)

    @staticmethod
    def format_status(funds, tick, riders, max_riders):
        """Build the status snapshot text.

        Args:
            funds: Current system fund balance.
            tick: Current simulated tick.
            riders: List of Rider objects.
            max_riders: Fleet capacity.

        Returns:
            Multi-line string.
        """
        lines = [
            f"System funds: {funds}",
            f"Simulation tick: {tick}",
            f"Riders: {len(riders)}/{max_riders}",
        ]
        if not riders:
            lines.append("  (no riders on duty)")
        for rider in riders:
            order_ids = ", ".join(f"#{order.id}" for order in rider.orders)
            lines.append(
                f"  Rider #{rider.rider_id}: position ({rider.x}, {rider.y}) "
                f"| status: {rider.status_name} | speed: {rider.speed} "
                f"| assigned orders: {len(rider.orders)}"
                f"{' [' + order_ids + ']' if order_ids else ''}")
        return "\n".join(lines)

    @staticmethod
    def format_orders(orders):
        """Build a table of all orders.

        Args:
            orders: Iterable of Order objects.

        Returns:
            Multi-line string.
        """
        orders = list(orders)
        if not orders:
            return "No orders recorded yet."
        header = (f"{'ID':>4}  {'Start':>6}  {'Restaurant':<12}  "
                  f"{'Customer':<12}  {'Rider':>6}  {'Status':<12}  "
                  f"{'Dist':>6}  {'Time':>6}")
        lines = [header, "-" * len(header)]
        for order in orders:
            rider = f"#{order.rider_id}" if order.rider_id is not None else "-"
            taken = order.time_taken()
            taken_text = str(taken) if taken is not None else "-"
            restaurant = f"({order.res_pos[0]},{order.res_pos[1]})"
            customer = f"({order.cus_pos[0]},{order.cus_pos[1]})"
            lines.append(
                f"{order.id:>4}  {order.start_time:>6}  {restaurant:<12}  "
                f"{customer:<12}  {rider:>6}  {order.status:<12}  "
                f"{order.distance:>6}  {taken_text:>6}")
        completed = sum(1 for o in orders if o.status == STATUS_COMPLETED)
        lines.append(f"Total: {len(orders)} orders, {completed} completed")
        return "\n".join(lines)

    @staticmethod
    def format_rider_logs(riders):
        """Build the status-change history for every rider.

        Args:
            riders: Iterable of Rider objects.

        Returns:
            Multi-line string.
        """
        riders = list(riders)
        if not riders:
            return "No riders on duty."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} "
                         f"(speed {rider.speed}, distance "
                         f"{rider.distance_travelled}):")
            for entry in rider.log:
                order_text = (f"#{entry['order_id']}"
                              if entry["order_id"] is not None else "-")
                state = STATE_NAMES.get(entry["state"], "unknown")
                lines.append(
                    f"  tick {entry['tick']:>5} | {entry['event']:<22} | "
                    f"order {order_text:<5} | pos ({entry['x']},{entry['y']}) "
                    f"| state {state}")
        return "\n".join(lines)
