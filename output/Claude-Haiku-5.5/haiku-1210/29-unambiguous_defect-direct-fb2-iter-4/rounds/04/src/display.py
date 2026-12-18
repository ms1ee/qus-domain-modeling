"""Status text formatting and ASCII map visualisation."""

import globalvar
from config import PARAMS
from order import OrderManager
from rider import STATE_NAMES


class DisplayManager:
    """Builds the textual status views and the ASCII street map.

    Map legend:
        ``+`` street intersection, ``-`` and ``|`` street segments,
        ``M`` restaurant, ``C`` customer, ``R`` rider, ``*`` route.
    Canvas coordinates: each grid unit of 100 maps to two canvas cells, so
    intersections land on even indices and mid-street points on odd ones.
    """

    RESTAURANT = "M"
    CUSTOMER = "C"
    RIDER = "R"
    ROUTE = "*"

    @staticmethod
    def _index(value):
        """Convert a coordinate to a canvas index."""
        return value * 2 // PARAMS["cell_size"]

    @classmethod
    def _build_canvas(cls, route=None):
        """Return a 2D character canvas with streets and optional route."""
        size = PARAMS["grid_cells"] * 2 + 1
        canvas = [[" "] * size for _ in range(size)]
        for row in range(size):
            for col in range(size):
                if row % 2 == 0 and col % 2 == 0:
                    canvas[row][col] = "+"
                elif row % 2 == 0:
                    canvas[row][col] = "-"
                elif col % 2 == 0:
                    canvas[row][col] = "|"
        if route:
            for x, y in route:
                canvas[cls._index(y)][cls._index(x)] = cls.ROUTE
        return canvas

    @classmethod
    def render_map(cls, route=None):
        """Render the street map with places, riders and an optional route.

        Args:
            route: Optional list of (x, y) points to draw with '*'.

        Returns:
            Multi-line string containing the map and a legend.
        """
        canvas = cls._build_canvas(route)
        active = [o for o in OrderManager.active_orders()]
        for order in active:
            rx, ry = order.res_pos
            cx, cy = order.cus_pos
            canvas[cls._index(ry)][cls._index(rx)] = cls.RESTAURANT
            canvas[cls._index(cy)][cls._index(cx)] = cls.CUSTOMER
        for rider in globalvar.get_value("riders", []):
            canvas[cls._index(rider.y)][cls._index(rider.x)] = cls.RIDER

        cell = PARAMS["cell_size"]
        size = len(canvas)
        header = " " * 5 + "".join(
            str(col // 2) if col % 2 == 0 else " " for col in range(size))
        lines = [header]
        for row in range(size):
            if row % 2 == 0:
                label = f"{row * cell // 2:>4} "
            else:
                label = " " * 5
            lines.append(label + "".join(canvas[row]))
        lines.append("Header digits = grid node index (coordinate / 100).")
        lines.append("Legend: + intersection  - | street  M restaurant  "
                     "C customer  R rider  * route")
        for rider in globalvar.get_value("riders", []):
            lines.append(f"  Rider {rider.rider_id} at ({rider.x},{rider.y}) "
                         f"{rider.state_name}")
        for order in active:
            lines.append(
                f"  Order #{order.id} [{order.status}] rider "
                f"{order.rider_id} restaurant {order.res_pos} -> "
                f"customer {order.cus_pos}")
        return "\n".join(lines)

    @staticmethod
    def format_status():
        """Return the system snapshot: funds, riders and their orders."""
        riders = globalvar.get_value("riders", [])
        funds = globalvar.get_value("funds", 0)
        time_now = globalvar.get_value("time", 0)
        active = OrderManager.active_orders()
        done = OrderManager.completed_orders()
        lines = [
            f"Time: {time_now} | Funds: {funds} | "
            f"Riders: {len(riders)}/{PARAMS['max_riders']}",
            f"Active orders: {len(active)} | Completed orders: {len(done)}",
        ]
        if not riders:
            lines.append("No riders on duty.")
            return "\n".join(lines)
        lines.append(f"{'ID':>4}  {'Position':<12} {'State':<12} "
                     f"{'Speed':>5}  {'Orders':<14} Special")
        for rider in riders:
            pos = f"({rider.x},{rider.y})"
            order_ids = ",".join(f"#{o.id}" for o in rider.orders) or "-"
            special = "yes" if rider.special_case else "no"
            state = STATE_NAMES.get(rider.state, "unknown")
            lines.append(f"{rider.rider_id:>4}  {pos:<12} {state:<12} "
                         f"{rider.speed:>5}  {order_ids:<14} {special}")
        return "\n".join(lines)

    @staticmethod
    def format_orders():
        """Return a table of every order with timing and assignment data."""
        orders = OrderManager.all_orders()
        if not orders:
            return "No orders have been placed yet."
        lines = [f"{'ID':>4}  {'Start':>5}  {'Restaurant':<12} "
                 f"{'Customer':<12} {'Dist':>5}  {'Taken':>5}  "
                 f"{'Rider':>5}  {'Status':<10} {'Eff':>6}"]
        for order in orders:
            taken = "-" if order.time_taken is None else str(order.time_taken)
            eff = "-" if order.efficiency is None else f"{order.efficiency}"
            rider = "-" if order.rider_id is None else str(order.rider_id)
            res = f"{order.res_pos}"
            cus = f"{order.cus_pos}"
            lines.append(f"{order.id:>4}  {order.start_time:>5}  {res:<12} "
                         f"{cus:<12} {order.distance:>5}  {taken:>5}  "
                         f"{rider:>5}  {order.status:<10} {eff:>6}")
        return "\n".join(lines)

    @staticmethod
    def format_rider_logs():
        """Return every recorded status change for all riders."""
        riders = globalvar.get_value("riders", [])
        if not riders:
            return "No riders have been recruited yet."
        lines = []
        for rider in riders:
            lines.append(f"Rider {rider.rider_id} "
                         f"(speed {rider.speed}, delivered "
                         f"{rider.delivered_count}):")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else (
                    f"#{entry['order_id']}")
                state = STATE_NAMES.get(entry["state"], "unknown")
                lines.append(
                    f"  t={entry['time']:<5} {entry['event']:<20} "
                    f"order {order:<6} at ({entry['x']},{entry['y']}) "
                    f"state {state}")
        return "\n".join(lines)
