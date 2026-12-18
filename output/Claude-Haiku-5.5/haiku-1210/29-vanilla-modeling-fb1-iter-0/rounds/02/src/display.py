"""Status reports and ASCII map rendering for the command line."""

import math
from typing import Iterable, List, Optional, Set, Tuple

from order_model import COMPLETED, Order
from path_planner import GRID_SIZE, PathPlanner, Point, cell_index
from rider import Rider

MAP_LEGEND = "Legend: R=Rider  S=Restaurant  C=Customer  #=Route/street  .=Empty"


class DisplayManager:
    """Builds textual reports and the 8x8 ASCII map."""

    def __init__(self, system) -> None:
        """Bind the display to a SystemManager.

        Args:
            system: SystemManager providing funds, riders and orders.
        """
        self.system = system

    # ------------------------------------------------------------------
    # Reports
    # ------------------------------------------------------------------
    def funds_report(self) -> str:
        """Return the system fund balance line."""
        return f"System funds: {self.system.funds}"

    def status_report(self) -> str:
        """Return a snapshot of time, funds, riders and their orders."""
        riders = self.system.riders()
        pending, idle = self.system.dispatch_summary()
        lines = [
            f"Simulated time: {self.system.time} ticks",
            self.funds_report(),
            f"Riders: {len(riders)} (idle: {idle})",
            f"Pending orders: {pending}",
        ]
        for rider in riders:
            order_ids = [str(o.id) for o in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id}: position ({rider.x}, {rider.y}), "
                f"status {rider.state_name()}, orders {len(rider.orders)}"
                + (f" [{', '.join(order_ids)}]" if order_ids else "")
            )
        return "\n".join(lines)

    def orders_report(self) -> str:
        """Return a table of all orders with timing and rider data."""
        orders = self.system.order_manager.all_orders()
        if not orders:
            return "No orders yet."
        lines = []
        for order in orders:
            if order.time_taken is not None:
                taken = f"{order.time_taken} ticks"
            else:
                taken = "in progress"
            rider = f"rider #{order.rider_id}" if order.rider_id else "unassigned"
            lines.append(
                f"  Order #{order.id}: start t={order.start_time}, "
                f"restaurant {order.raw_res_pos}, customer {order.raw_cus_pos}, "
                f"distance {order.distance:.1f}, time {taken}, "
                f"status {order.status}, {rider}"
            )
        return "Orders:\n" + "\n".join(lines)

    def riders_report(self) -> str:
        """Return the chronological status-change log of every rider."""
        riders = self.system.riders()
        if not riders:
            return "No riders recruited yet."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            for entry in rider.log:
                order = (
                    f"order #{entry['order_id']}"
                    if entry["order_id"] is not None
                    else "-"
                )
                lines.append(
                    f"  t={entry['time']:>5}  {entry['event']:<24} {order:<12} "
                    f"at ({entry['x']}, {entry['y']})"
                )
        return "\n".join(lines)

    def route_points(self, rider: Rider, order: Order) -> List[Point]:
        """Return the full route for the rider: position, restaurant, customer.

        Args:
            rider: The assigned rider.
            order: The order whose route is required.

        Returns:
            Ordered list of points starting at the rider's position.
        """
        points: List[Point] = [(rider.x, rider.y)]
        current = (rider.x, rider.y)
        for target in (order.res_pos, order.cus_pos):
            legs = PathPlanner.plan(current, target)
            points.extend(legs)
            current = target
        return points

    def route_report(self, rider: Rider, order: Order) -> str:
        """Return the route summary for the rider assigned to an order.

        Args:
            rider: The assigned rider.
            order: The assigned order.

        Returns:
            Text describing speed, length and estimated time, and the waypoints.
        """
        points = self.route_points(rider, order)
        length = PathPlanner.path_length(points[0], points[1:])
        speed = max(1, rider.speed)
        ticks = math.ceil(length / speed)
        waypoints = " -> ".join(f"({x},{y})" for x, y in points)
        return (
            f"Route for rider #{rider.rider_id}: speed {rider.speed} units/tick, "
            f"length {length} units, estimated time {ticks} ticks\n"
            f"Waypoints: {waypoints}"
        )

    # ------------------------------------------------------------------
    # Map
    # ------------------------------------------------------------------
    @staticmethod
    def _sample_route_cells(points: List[Point]) -> Set[Tuple[int, int]]:
        """Return all grid cells touched by a polyline of points."""
        cells: Set[Tuple[int, int]] = set()
        for a, b in zip(points, points[1:]):
            steps = max(abs(b[0] - a[0]), abs(b[1] - a[1]))
            if steps == 0:
                cells.add(cell_index(*a))
                continue
            for i in range(0, steps + 1, 5):
                x = a[0] + (b[0] - a[0]) * i // steps
                y = a[1] + (b[1] - a[1]) * i // steps
                cells.add(cell_index(x, y))
            cells.add(cell_index(*b))
        if len(points) == 1:
            cells.add(cell_index(*points[0]))
        return cells

    def render_map(
        self,
        riders: Iterable[Rider] = (),
        orders: Iterable[Order] = (),
        route_cells: Optional[Set[Tuple[int, int]]] = None,
    ) -> str:
        """Render the 8x8 ASCII map.

        Args:
            riders: Riders to mark with 'R'.
            orders: Orders whose restaurant ('S') and customer ('C') are shown.
            route_cells: Cells to mark with '#' (route / street).

        Returns:
            Multi-line string containing the map and legend.
        """
        grid = [["." for _ in range(GRID_SIZE)] for _ in range(GRID_SIZE)]
        for gx, gy in route_cells or set():
            grid[gy][gx] = "#"
        for order in orders:
            if order.status == COMPLETED:
                continue
            rx, ry = cell_index(*order.res_pos)
            cx, cy = cell_index(*order.cus_pos)
            grid[ry][rx] = "S"
            grid[cy][cx] = "C"
        for rider in riders:
            gx, gy = cell_index(rider.x, rider.y)
            grid[gy][gx] = "R"

        lines = ["    " + " ".join(str(i) for i in range(GRID_SIZE))]
        for gy in reversed(range(GRID_SIZE)):
            lines.append(f"{gy:>3} " + " ".join(grid[gy]))
        lines.append("    (x across, y up; cells are 100 units)")
        lines.append(MAP_LEGEND)
        return "\n".join(lines)

    def map_report(self) -> str:
        """Return the map showing all riders and active orders."""
        orders = self.system.order_manager.all_orders()
        active = [o for o in orders if o.status != COMPLETED]
        cells: Set[Tuple[int, int]] = set()
        for rider in self.system.riders():
            if rider.path:
                cells |= self._sample_route_cells([rider.position] + rider.path)
        return self.render_map(self.system.riders(), active, cells)

    def assignment_map(self, rider: Rider, order: Order) -> str:
        """Return the map highlighting the route of a newly assigned order.

        Args:
            rider: The assigned rider.
            order: The assigned order.

        Returns:
            Map string with the route drawn as '#' cells.
        """
        cells = self._sample_route_cells(self.route_points(rider, order))
        return self.render_map([rider], [order], cells)
