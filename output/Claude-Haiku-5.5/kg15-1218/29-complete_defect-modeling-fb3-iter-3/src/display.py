"""Status display and ASCII map visualization."""

from typing import List, Optional, Sequence, Tuple

from globalvar import get_value
from grid import GRID_SIZE, cell_of, to_cell_index
from order_model import STATUS_COMPLETED, Order
from path_planner import PathPlanner
from rider import STATE_NAMES, Rider

Point = Tuple[int, int]

MAP_LEGEND = "Legend: R=rider  S=restaurant  C=customer  #=street/route  .=empty"


class DisplayManager:
    """Renders the system state, order and rider tables, and the ASCII map."""

    def __init__(self, system=None) -> None:
        """Create the display.

        Args:
            system: The SystemManager being displayed (may be None).
        """
        self.system = system
        self.planner = PathPlanner()

    @staticmethod
    def _riders() -> List[Rider]:
        return get_value("riders", []) or []

    @staticmethod
    def _orders() -> List[Order]:
        return get_value("orders", []) or []

    def find_rider(self, rider_id: Optional[int]) -> Optional[Rider]:
        """Return the rider with ``rider_id`` or None."""
        for rider in self._riders():
            if rider.rider_id == rider_id:
                return rider
        return None

    def render_map(self, route_points: Optional[Sequence[Point]] = None) -> str:
        """Render the 8x8 ASCII map.

        Layers, drawn in order (later layers overwrite earlier ones):
        route/street, customers and restaurants of active orders, riders.

        Args:
            route_points: Optional route waypoints drawn as '#'.

        Returns:
            Multi-line string with the map, axis labels and legend.
        """
        rows = [["." for _ in range(GRID_SIZE)] for _ in range(GRID_SIZE)]

        def put(point: Point, symbol: str) -> None:
            gx, gy = cell_of(point)
            rows[gy][gx] = symbol

        for point in route_points or []:
            put(point, "#")
        active = [o for o in self._orders() if o.status != STATUS_COMPLETED]
        for order in active:
            put(order.customer, "C")
        for order in active:
            put(order.restaurant, "S")
        for rider in self._riders():
            put((rider.x, rider.y), "R")

        lines = ["Map (x = column 0-7, y = row 0-7, row 7 at top)"]
        lines.append("    " + " ".join(str(gx) for gx in range(GRID_SIZE)))
        for gy in reversed(range(GRID_SIZE)):
            lines.append(f"{gy:>3} " + " ".join(rows[gy]))
        lines.append(MAP_LEGEND)
        return "\n".join(lines)

    def render_status(self) -> str:
        """Render funds, rider count and each rider's details."""
        riders = self._riders()
        pending = get_value("pending_orders", []) or []
        lines = [
            f"Tick: {int(get_value('current_tick', 0) or 0)}",
            f"Funds: {int(get_value('funds', 0) or 0)}",
            f"Riders: {len(riders)}",
            f"Pending orders: {len(pending)}",
        ]
        for rider in riders:
            order_ids = ", ".join(
                f"#{o.id}({o.status})" for o in rider.orders) or "none"
            lines.append(
                f"  Rider #{rider.rider_id}: pos=({rider.x},{rider.y}) "
                f"state={STATE_NAMES.get(rider.state, rider.state)} "
                f"speed={rider.speed} special_case={rider.special_case} "
                f"orders=[{order_ids}]"
            )
        if not riders:
            lines.append("  No riders yet. Funds reach 300 to recruit one.")
        return "\n".join(lines)

    def render_orders(self) -> str:
        """Render a table of all orders with efficiency data."""
        orders = self._orders()
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Status':>11} {'Dist':>6} {'Taken':>6} {'Rider':>6}")
        lines = [header, "-" * len(header)]
        for o in orders:
            taken = "-" if o.time_taken is None else str(o.time_taken)
            rider = "-" if o.rider_id is None else f"#{o.rider_id}"
            lines.append(
                f"{o.id:>4} {o.start_time:>6} {str(o.raw_restaurant):>12} "
                f"{str(o.raw_customer):>12} {o.status:>11} {o.distance:>6} "
                f"{taken:>6} {rider:>6}"
            )
        return "\n".join(lines)

    def render_rider_log(self) -> str:
        """Render every recorded status change for all riders."""
        riders = self._riders()
        if not riders:
            return "No riders yet."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} log:")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"  tick {entry['tick']:>4}  {entry['event']:<24} "
                    f"order={order:<5} pos=({entry['x']},{entry['y']}) "
                    f"state={STATE_NAMES.get(entry['state'], entry['state'])}"
                )
            if not rider.log:
                lines.append("  (no events)")
        return "\n".join(lines)

    def render_assignment(self, order: Order) -> str:
        """Render the result of a 'start' command.

        Shows the grid cells of the restaurant and customer, the assigned
        rider with its speed, the planned route with distance and estimated
        ticks, and the route drawn on the ASCII map.

        Args:
            order: The order that was just created.

        Returns:
            Multi-line description.
        """
        lines = [
            f"Order #{order.id} created at tick {order.start_time}.",
            f"Restaurant: input {order.raw_restaurant} -> grid cell "
            f"{cell_of(order.restaurant)}, centre {order.restaurant}",
            f"Customer:   input {order.raw_customer} -> grid cell "
            f"{cell_of(order.customer)}, centre {order.customer}",
        ]
        rider = self.find_rider(order.rider_id) if order.rider_id is not None else None
        if rider is None:
            lines.append("No rider is available yet; the order is queued.")
            return "\n".join(lines)

        to_pickup = self.planner.plan((rider.x, rider.y), order.restaurant, rider.speed)
        to_customer = self.planner.plan(order.restaurant, order.customer, rider.speed)
        total_ticks = to_pickup.estimated_ticks + to_customer.estimated_ticks
        lines.append(
            f"Assigned to rider #{rider.rider_id} at ({rider.x},{rider.y}), "
            f"speed {rider.speed} units/tick, state "
            f"{STATE_NAMES.get(rider.state, rider.state)}."
        )
        lines.append(
            f"Route: pickup {to_pickup.path_length} units (~{to_pickup.estimated_ticks} ticks), "
            f"delivery {to_customer.path_length} units (~{to_customer.estimated_ticks} ticks), "
            f"total ~{total_ticks} ticks."
        )
        points = list(to_pickup.waypoints) + list(to_customer.waypoints[1:])
        lines.append(self.render_map(points))
        return "\n".join(lines)
