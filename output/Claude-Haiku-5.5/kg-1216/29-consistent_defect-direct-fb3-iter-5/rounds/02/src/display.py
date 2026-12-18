"""Status displays and ASCII map rendering."""

import config
from path_planner import PathPlanner


class DisplayManager:
    """Formats system status, order tables, rider logs and the ASCII map.

    The ASCII map has one character per 50 units, so 800x800 units become
    a 17x17 character canvas. Locations (multiples of 100) sit on even
    row/column indices; other points are streets ('#').
    """

    NODES = config.MAP_SIZE // config.DISPLAY_STEP + 1

    @classmethod
    def _index(cls, value):
        """Convert a coordinate in units to a canvas index (rounded)."""
        index = (value + config.DISPLAY_STEP // 2) // config.DISPLAY_STEP
        return min(cls.NODES - 1, max(0, index))

    @classmethod
    def render_map(cls, riders=(), orders=(), route=None):
        """Render the ASCII map.

        Symbols:
            'R' rider, 'S' restaurant, 'C' customer, '.' empty location,
            '#' street, '*' planned route.

        Args:
            riders: Riders to mark on the map.
            orders: Orders whose restaurant/customer locations are marked.
            route: Optional list of (x, y) route nodes drawn as '*'.

        Returns:
            Multi-line string containing the map and a legend.
        """
        size = cls.NODES
        canvas = [[("." if row % 2 == 0 and col % 2 == 0 else "#")
                   for col in range(size)] for row in range(size)]

        if route:
            for start, end in zip(route, route[1:]):
                r0, c0 = cls._index(start[1]), cls._index(start[0])
                r1, c1 = cls._index(end[1]), cls._index(end[0])
                for row in range(min(r0, r1), max(r0, r1) + 1):
                    for col in range(min(c0, c1), max(c0, c1) + 1):
                        canvas[row][col] = "*"

        for order in orders:
            rx, ry = order.res_pos
            cx, cy = order.cus_pos
            canvas[cls._index(ry)][cls._index(rx)] = "S"
            canvas[cls._index(cy)][cls._index(cx)] = "C"

        for rider in riders:
            canvas[cls._index(rider.y)][cls._index(rider.x)] = "R"

        lines = ["     x: 0 -> 800 (left to right)",
                 "     y: 0 -> 800 (top to bottom)"]
        for row in range(size):
            label = f"{row * config.DISPLAY_STEP:>4} " if row % 2 == 0 else "     "
            lines.append(label + " ".join(canvas[row]))
        lines.append("Legend: R=rider S=restaurant C=customer "
                     ".=location #=street *=route")
        return "\n".join(lines)

    @staticmethod
    def render_status(funds, riders, tick):
        """Render the system snapshot.

        Args:
            funds: Current system funds.
            riders: List of Rider objects.
            tick: Current simulated tick.

        Returns:
            Multi-line status text.
        """
        lines = [f"Simulation tick: {tick}",
                 f"System funds: {funds}",
                 f"Riders: {len(riders)}"]
        if not riders:
            lines.append("  (no riders recruited yet)")
        for rider in riders:
            active = rider.active_orders()
            active_ids = ", ".join(f"#{order.id}" for order in active) or "-"
            all_ids = ", ".join(f"#{order.id}" for order in rider.orders) or "-"
            lines.append(
                f"  Rider R{rider.rider_id}: position ({rider.x}, {rider.y}) | "
                f"status: {rider.state_name()} | "
                f"active orders: {len(active)} [{active_ids}] | "
                f"all orders: [{all_ids}]"
                + (" | special case" if rider.special_case else ""))
        return "\n".join(lines)

    @staticmethod
    def render_orders(orders):
        """Render a table of all orders.

        Columns: ID, start tick, restaurant, customer, distance, time taken,
        efficiency and rider.
        """
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4}  {'Start':>6}  {'Restaurant':<12}  "
                  f"{'Customer':<12}  {'Distance':>8}  {'Time taken':<12}  "
                  f"{'Eff.':>6}  {'Status':<11}  Rider")
        lines = [header, "-" * len(header)]
        for order in orders:
            restaurant = f"({order.res_pos[0]}, {order.res_pos[1]})"
            customer = f"({order.cus_pos[0]}, {order.cus_pos[1]})"
            taken = ("in progress" if order.time_taken is None
                     else f"{order.time_taken} ticks")
            efficiency = "-" if order.efficiency is None else f"{order.efficiency}"
            rider = "-" if order.rider_id is None else f"R{order.rider_id}"
            lines.append(
                f"{order.id:>4}  {order.created_tick:>6}  {restaurant:<12}  "
                f"{customer:<12}  {order.distance:>8}  {taken:<12}  "
                f"{efficiency:>6}  {order.status:<11}  {rider}")
        return "\n".join(lines)

    @staticmethod
    def render_rider_log(riders):
        """Render every recorded status change for all riders."""
        if not riders:
            return "No riders recruited yet."
        lines = []
        for rider in riders:
            lines.append(f"Rider R{rider.rider_id}:")
            for entry in rider.details:
                order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"  t={entry['time']:>4} | {entry['event']:<22} | "
                    f"order {order:<5} | pos ({entry['x']}, {entry['y']}) | "
                    f"state {config.STATE_NAMES.get(entry['state'], '?')}")
        return "\n".join(lines)

    @staticmethod
    def render_route_summary(rider, route, speed):
        """Describe the planned route, speed and estimated time."""
        length = PathPlanner.route_length(route)
        ticks = PathPlanner.estimate_ticks(length, speed)
        return (f"Rider R{rider.rider_id} speed: {speed} units/tick | "
                f"route length: {length} units | estimated time: {ticks} ticks")
