"""Status displays and ASCII map visualisation."""

import math

from config import GRID_SIZE
from path_planner import to_cell_index
from rider import STATE_NAMES


def _cell(point):
    """Return the grid cell ``(col, row)`` containing a map point."""
    return (to_cell_index(point[0]), to_cell_index(point[1]))


def estimate_ticks(distance, speed):
    """Return the number of ticks needed to cover a distance at a given speed."""
    return int(math.ceil(distance / max(1, speed)))


class DisplayManager:
    """Formats system status, orders, rider logs and the ASCII map."""

    def render_map(self, riders, orders=(), route=None):
        """Render the 8x8 map as ASCII text.

        Intersections are drawn as nodes on a 15x15 character canvas:
        '.' empty intersection, 'S' restaurant, 'C' customer, 'R' rider.
        Streets between intersections are '#'. A route, if given, is drawn
        as connected '*' segments over the streets.

        Args:
            riders (list[Rider]): Riders to mark on the map.
            orders (iterable[Order]): Active orders whose locations are marked.
            route (list[tuple[int, int]] | None): Ordered points of a route
                (including its starting point) to draw.

        Returns:
            str: Multi-line map text.
        """
        size = 2 * GRID_SIZE - 1
        canvas = [[" "] * size for _ in range(size)]
        for row in range(GRID_SIZE):
            for col in range(GRID_SIZE):
                canvas[2 * row][2 * col] = "."
                if col + 1 < GRID_SIZE:
                    canvas[2 * row][2 * col + 1] = "#"
                if row + 1 < GRID_SIZE:
                    canvas[2 * row + 1][2 * col] = "#"

        if route:
            for start, end in zip(route, route[1:]):
                ca, cb = _cell(start), _cell(end)
                if abs(ca[0] - cb[0]) + abs(ca[1] - cb[1]) != 1:
                    continue
                row = 2 * ca[1] + (cb[1] - ca[1])
                col = 2 * ca[0] + (cb[0] - ca[0])
                canvas[row][col] = "*"

        active = [order for order in orders if order.status != "completed"]
        for order in active:
            col, row = _cell(order.cus_pos)
            canvas[2 * row][2 * col] = "C"
        for order in active:
            col, row = _cell(order.res_pos)
            canvas[2 * row][2 * col] = "S"
        for rider in riders:
            col, row = _cell(rider.position)
            canvas[2 * row][2 * col] = "R"

        lines = []
        header = [" "] * (3 + size)
        for col in range(GRID_SIZE):
            header[3 + 2 * col] = str(col)
        lines.append("".join(header).rstrip())
        for row in range(size):
            label = f"{row // 2:>2} " if row % 2 == 0 else "   "
            lines.append(label + "".join(canvas[row]))
        lines.append("Legend: R=Rider S=Restaurant C=Customer .=Intersection "
                     "#=Street *=Route (x/y cell indices shown on axes)")
        return "\n".join(lines)

    def format_status(self, funds, riders, orders):
        """Return a snapshot of system funds, riders and active orders.

        Args:
            funds (int): Current fund balance.
            riders (list[Rider]): Active riders.
            orders (list[Order]): Active orders.

        Returns:
            str: Multi-line status text.
        """
        lines = [
            f"System funds : {funds}",
            f"Riders       : {len(riders)}",
            f"Active orders: {len(orders)}",
        ]
        for rider in riders:
            order_ids = [order.id for order in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id}: {STATE_NAMES.get(rider.state, 'unknown')}"
                f" at ({rider.x}, {rider.y}) speed={rider.speed}"
                f" special_case={rider.special_case}"
                f" orders={order_ids if order_ids else 'none'}"
            )
        return "\n".join(lines)

    def format_orders(self, orders):
        """Return a table of order details.

        Args:
            orders (list[Order | dict]): Live Order objects or history dicts.

        Returns:
            str: Multi-line table text.
        """
        if not orders:
            return "No orders yet."
        lines = [
            "ID  | Start | Restaurant      | Customer        | Dist  | Time  | Rider | Status"
        ]
        for item in orders:
            data = item if isinstance(item, dict) else item.to_dict()
            restaurant = "({}, {})".format(*data["restaurant"])
            customer = "({}, {})".format(*data["customer"])
            time_taken = data["time_taken"] if data["time_taken"] is not None else "-"
            rider = data["rider_id"] if data["rider_id"] is not None else "-"
            lines.append(
                f"{data['id']:<3} | {data['start_tick']:<5} | {restaurant:<15} | "
                f"{customer:<15} | {data['distance']:<5} | {str(time_taken):<5} | "
                f"{str(rider):<5} | {data['status']}"
            )
        return "\n".join(lines)

    def format_rider_logs(self, riders):
        """Return the recorded status changes of every rider.

        Args:
            riders (list[Rider]): Riders whose logs should be shown.

        Returns:
            str: Multi-line log text.
        """
        if not riders:
            return "No riders."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} log:")
            for entry in rider.log:
                order = entry["order_id"] if entry["order_id"] is not None else "-"
                state = STATE_NAMES.get(entry["state"], "unknown")
                lines.append(
                    f"  t={entry['time']:<5} {entry['event']:<22} order={order:<4} "
                    f"at ({entry['x']}, {entry['y']}) state={state}"
                )
        return "\n".join(lines)

    def format_route_summary(self, order, rider, route_points, distance):
        """Return the text describing a new assignment.

        Args:
            order (Order): The dispatched order.
            rider (Rider): The rider that accepted it.
            route_points (list[tuple[int, int]]): Route points including start.
            distance (int): Total route length in map units.

        Returns:
            str: Multi-line summary.
        """
        eta = estimate_ticks(distance, rider.speed)
        return "\n".join([
            f"Restaurant: ({order.raw_res_pos[0]}, {order.raw_res_pos[1]}) "
            f"-> grid cell {_cell(order.res_pos)}",
            f"Customer  : ({order.raw_cus_pos[0]}, {order.raw_cus_pos[1]}) "
            f"-> grid cell {_cell(order.cus_pos)}",
            f"Assigned to rider #{rider.rider_id} (speed {rider.speed} units/tick, "
            f"route {distance} units, estimated {eta} tick(s))",
            "Route map:",
            self.render_map([rider], [order], route_points),
        ])
