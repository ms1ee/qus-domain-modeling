"""Status display and ASCII map visualisation."""

import config
from order_model import Order


class DisplayManager:
    """Builds text output for the command-line interface.

    Map symbols: 'R' rider, 'S' restaurant, 'C' customer, '.' empty,
    '#' street, '*' planned route.
    """

    @staticmethod
    def render_map(riders=None, orders=None, route=None):
        """Render the 8x8 cell map as ASCII text.

        The canvas has one character per half-cell (17x17 for 8x8 cells),
        so streets (multiples of 100) and cell centres (50 + 100k) are both
        visible.

        Args:
            riders: Riders to plot as 'R'.
            orders: Orders whose restaurant ('S') and customer ('C') points
                are plotted; completed orders are skipped.
            route: Optional list of points drawn as '*'.

        Returns:
            Multi-line string.
        """
        size = 2 * config.GRID_SIZE + 1
        half = config.CELL_SIZE // 2
        canvas = []
        for row in range(size):
            line = []
            for col in range(size):
                on_street = ((row * half) % config.CELL_SIZE == 0
                             or (col * half) % config.CELL_SIZE == 0)
                line.append("#" if on_street else ".")
            canvas.append(line)

        def plot(point, symbol):
            x, y = point
            col = min(size - 1, max(0, (x + half // 2) // half))
            row = min(size - 1, max(0, (y + half // 2) // half))
            canvas[row][col] = symbol

        for point in route or []:
            plot(point, "*")
        for order in orders or []:
            if order.status == Order.COMPLETED:
                continue
            plot(order.res_pos, "S")
            plot(order.cus_pos, "C")
        for rider in riders or []:
            plot(rider.position, "R")

        lines = [f"Map {config.MAP_SIZE}x{config.MAP_SIZE} units, "
                 f"{config.GRID_SIZE}x{config.GRID_SIZE} cells of "
                 f"{config.CELL_SIZE}x{config.CELL_SIZE}"]
        lines.extend(" ".join(row) for row in canvas)
        lines.append("Legend: R=rider S=restaurant C=customer "
                     "#=street .=empty *=route")
        return "\n".join(lines)

    @staticmethod
    def render_status(system):
        """Return a snapshot of funds, riders and pending work."""
        riders = system.riders
        idle = len(system.idle_riders())
        lines = [
            f"System time: {system.time}",
            f"System funds: {system.funds}",
            f"Riders: {len(riders)} (idle: {idle})",
            f"Pending orders: {len(system.pending_orders())}",
            f"Active orders: {len(system.active_orders())}",
            f"Completed orders: {len(system.completed_orders())}",
        ]
        for rider in riders:
            ids = ", ".join(str(o.id) for o in rider.orders) or "-"
            special = "yes" if rider.special_case else "no"
            lines.append(
                f"  Rider {rider.rider_id:>3} | pos ({rider.x:>3}, {rider.y:>3})"
                f" | {config.STATE_NAMES[rider.state]:<11}"
                f" | orders: {len(rider.orders)} [{ids}]"
                f" | special: {special}"
            )
        return "\n".join(lines)

    @staticmethod
    def render_orders(orders):
        """Return a table of order details."""
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} "
                  f"{'Customer':>12} {'Distance':>9} {'Time':>6} "
                  f"{'Efficiency':>10} {'Rider':>6} {'Status':<12}")
        lines = [header, "-" * len(header)]
        for o in orders:
            res = f"({o.res_pos[0]},{o.res_pos[1]})"
            cus = f"({o.cus_pos[0]},{o.cus_pos[1]})"
            taken = str(o.time_taken) if o.time_taken is not None else "-"
            eff = str(o.efficiency) if o.efficiency is not None else "-"
            rider = str(o.rider_id) if o.rider_id is not None else "-"
            lines.append(
                f"{o.id:>4} {o.start_time:>6} {res:>12} {cus:>12} "
                f"{o.distance:>9} {taken:>6} {eff:>10} {rider:>6} "
                f"{o.status:<12}"
            )
        return "\n".join(lines)

    @staticmethod
    def render_rider_log(riders):
        """Return every recorded status change for all riders."""
        if not riders:
            return "No riders yet."
        lines = []
        for rider in riders:
            lines.append(f"Rider {rider.rider_id}:")
            for entry in rider.log:
                order = entry["order_id"] if entry["order_id"] is not None else "-"
                lines.append(
                    f"  [t={entry['time']:>4}] {entry['event']:<20} "
                    f"order={order!s:<4} pos=({entry['x']}, {entry['y']}) "
                    f"state={config.STATE_NAMES[entry['state']]}"
                )
        return "\n".join(lines)

    @staticmethod
    def render_start_summary(result):
        """Return the text summary shown after an order is submitted."""
        order = result["order"]
        lines = [
            f"Order #{order.id} accepted at time {order.start_time}.",
            f"Restaurant grid point: {order.res_pos}   "
            f"Customer grid point: {order.cus_pos}",
            f"Straight-line distance: {order.distance}",
            f"New rider added: {'yes' if result['new_rider'] else 'no'}",
        ]
        rider = result["rider"]
        if rider is None:
            lines.append("No rider available yet; the order is pending.")
        else:
            lines.extend([
                f"Assigned rider: {rider.rider_id} "
                f"(state: {config.STATE_NAMES[rider.state]}, "
                f"position ({rider.x}, {rider.y}))",
                f"Speed: {rider.speed} units/tick",
                f"Estimated time to deliver: {result['eta']} tick(s) "
                f"over {len(result['route'])} unit(s) of route",
            ])
        return "\n".join(lines)
