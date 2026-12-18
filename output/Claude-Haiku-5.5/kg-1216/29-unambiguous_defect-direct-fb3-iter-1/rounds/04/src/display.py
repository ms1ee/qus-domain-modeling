"""Status displays and the ASCII map visualisation."""

import globalvar
import settings
from order_model import ORDER_COMPLETED
from rider import STATE_NAMES


class DisplayManager:
    """Builds text reports and the 8x8 ASCII city map.

    Map symbols:
        +  street intersection      -  horizontal street segment
        |  vertical street segment  (blank)  city block interior
        R  restaurant               C  customer
        X  restaurant and customer at the same point
        0-9  rider (last digit of rider id)
        =  planned route, horizontal   :  planned route, vertical
    """

    def render_map(self, route=None, route_start=None):
        """Render the city map with riders, active orders and an optional route.

        Args:
            route: optional list of intersections forming a planned route.
            route_start: optional intersection where the route begins.

        Returns:
            str: multi-line map text.
        """
        step = settings.INTERSECTION_STEP
        n = settings.MAP_SIZE // step
        dim = 2 * n + 1
        canvas = [[" "] * dim for _ in range(dim)]

        def cell(x, y):
            return 2 * n - int(round(2 * y / step)), int(round(2 * x / step))

        for j in range(n + 1):
            for i in range(n + 1):
                row, col = cell(i * step, j * step)
                canvas[row][col] = "+"
        for j in range(n + 1):
            for i in range(n):
                row, col = cell(i * step + step // 2, j * step)
                canvas[row][col] = "-"
        for j in range(n):
            for i in range(n + 1):
                row, col = cell(i * step, j * step + step // 2)
                canvas[row][col] = "|"

        points = ([tuple(route_start)] if route_start else []) + [tuple(p) for p in (route or [])]
        for a, b in zip(points, points[1:]):
            if a == b:
                continue
            row, col = cell((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            canvas[row][col] = "=" if a[1] == b[1] else ":"

        def mark(point, symbol):
            row, col = cell(*point)
            current = canvas[row][col]
            if current in ("R", "C") and current != symbol:
                canvas[row][col] = "X"
            else:
                canvas[row][col] = symbol

        for order in globalvar.get_value("orders") or []:
            if order.status == ORDER_COMPLETED:
                continue
            mark(order.res_pos, "R")
            mark(order.cus_pos, "C")

        for rider in globalvar.get_value("riders") or []:
            row, col = cell(rider.x, rider.y)
            canvas[row][col] = str(rider.rider_id % 10)

        lines = ["Map (x across, y up; units are hundreds of map units)"]
        header = "    +" + "".join(str(i) if i % 2 == 0 else " " for i in range(dim))
        lines.append("     " + "".join(str(i // 2) if i % 2 == 0 else " " for i in range(dim)))
        lines.append(header)
        for row_index, row in enumerate(canvas):
            if row_index % 2 == 0:
                label = "%2d |" % (n - row_index // 2)
            else:
                label = "   |"
            lines.append(label + "".join(row))
        lines.append(
            "Legend: + intersection, - | street, R restaurant, C customer, X both, "
            "0-9 rider, = : planned route, blank block"
        )
        return "\n".join(lines)

    def status_report(self):
        """Return the system snapshot: funds, riders, states and order lists.

        Returns:
            str
        """
        riders = globalvar.get_value("riders") or []
        active = [
            o for o in (globalvar.get_value("orders") or []) if o.status != ORDER_COMPLETED
        ]
        lines = [
            "Tick: %s" % globalvar.get_value("tick", 0),
            "System funds: %s" % globalvar.get_value("funds", 0),
            "Riders: %d" % len(riders),
            "Active orders: %d" % len(active),
        ]
        if not riders:
            lines.append("  (no riders)")
        for rider in riders:
            lines.append(
                "  Rider #%-3d pos=(%d,%d) state=%-11s speed=%d orders=%s"
                % (
                    rider.rider_id,
                    rider.x,
                    rider.y,
                    STATE_NAMES.get(rider.state, "unknown"),
                    rider.speed,
                    [o.id for o in rider.orders],
                )
            )
        return "\n".join(lines)

    def orders_report(self):
        """Return details of every order.

        Returns:
            str
        """
        orders = globalvar.get_value("orders") or []
        if not orders:
            return "No orders yet."
        lines = ["Orders:"]
        for order in orders:
            taken = order.time_taken()
            efficiency = order.efficiency()
            lines.append(
                "  #%-4d status=%-11s start=t%s restaurant=%s customer=%s rider=%s "
                "distance=%s time=%s efficiency=%s"
                % (
                    order.id,
                    order.status,
                    order.start_time,
                    order.res_pos,
                    order.cus_pos,
                    "#%d" % order.rider_id if order.rider_id is not None else "-",
                    order.distance,
                    "%s ticks" % taken if taken is not None else "in progress",
                    "%.2f" % efficiency if efficiency is not None else "-",
                )
            )
        return "\n".join(lines)

    def riders_report(self):
        """Return the status-change history of every rider.

        Returns:
            str
        """
        riders = globalvar.get_value("riders") or []
        if not riders:
            return "No riders."
        lines = ["Rider event history:"]
        for rider in riders:
            lines.append("  Rider #%d" % rider.rider_id)
            for entry in rider.log:
                order_text = "-" if entry["order_id"] is None else str(entry["order_id"])
                lines.append(
                    "    t=%-4s %-22s order=%-4s pos=(%d,%d) state=%s"
                    % (
                        entry["time"],
                        entry["event"],
                        order_text,
                        entry["x"],
                        entry["y"],
                        STATE_NAMES.get(entry["state"], "unknown"),
                    )
                )
        return "\n".join(lines)

    def order_result_report(self, result):
        """Format the result returned by ``OrderManager.submit_order``.

        Args:
            result: dict from submit_order.

        Returns:
            str
        """
        route_text = " -> ".join(str(p) for p in result["route"]) or "(already at restaurant)"
        return "\n".join(
            [
                "Order #%d accepted." % result["order_id"],
                "  Restaurant grid point: %s" % (result["restaurant"],),
                "  Customer grid point:   %s" % (result["customer"],),
                "  New rider added:       %s" % ("yes" if result["new_rider"] else "no"),
                "  Assigned rider:        #%d" % result["rider_id"],
                "  Rider speed:           %d units/tick" % result["speed"],
                "  Planned distance:      %d units" % result["distance"],
                "  Estimated time:        %d ticks" % result["eta_ticks"],
                "  Route from %s: %s" % (result["route_start"], route_text),
            ]
        )
