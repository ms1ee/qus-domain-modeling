"""Order data model."""

import config
import globalvar
from path_planner import PathPlanner


def _parse_point(point):
    """Validate an ``(x, y)`` pair of integers within the map range.

    Raises:
        ValueError: If the input is malformed or out of range.
    """
    try:
        x, y = point
    except (TypeError, ValueError) as exc:
        raise ValueError("coordinate must be a pair (x, y)") from exc
    for value in (x, y):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"coordinate {value!r} is not an integer")
        if not 0 <= value <= config.MAP_SIZE:
            raise ValueError(f"coordinate {value} is outside 0-{config.MAP_SIZE}")
    return (x, y)


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier.
        raw_restaurant, raw_customer: Coordinates exactly as entered.
        restaurant, customer: Grid cell centres used for routing.
        status: One of ``created``, ``assigned``, ``picking_up``,
            ``delivering``, ``completed``.
        rider_id: Identifier of the assigned rider, or None.
        start_time, assigned_time, completed_time: Tick stamps.
        time_taken: Ticks from creation to completion.
        distance: Street distance from restaurant to customer.
        efficiency: Distance covered per tick (None until completed).
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order and register it in the global order list.

        Args:
            res_pos: Restaurant coordinates ``[x, y]`` (0-800).
            cus_pos: Customer coordinates ``[x, y]`` (0-800).

        Raises:
            ValueError: If a coordinate is malformed or out of range.
        """
        raw_res = _parse_point(res_pos)
        raw_cus = _parse_point(cus_pos)
        self.raw_restaurant = raw_res
        self.raw_customer = raw_cus
        self.restaurant = PathPlanner.snap_to_cell_center(*raw_res)
        self.customer = PathPlanner.snap_to_cell_center(*raw_cus)

        counter = globalvar.get_value("order_counter", 0) + 1
        globalvar.set_value("order_counter", counter)
        self.id = counter

        self.start_time = globalvar.get_value("current_tick", 0)
        self.status = "created"
        self.rider_id = None
        self.assigned_time = None
        self.completed_time = None
        self.time_taken = None
        self.distance = PathPlanner.route_length(self.restaurant, self.customer)
        self.efficiency = None

        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        orders.append(self)

    def assign_to(self, rider_id):
        """Assign this order to a rider by appending it to the rider's order list.

        Args:
            rider_id: Identifier of the target rider.

        Raises:
            ValueError: If no rider with ``rider_id`` exists.
        """
        riders = globalvar.get_value("riders", [])
        rider = next((r for r in riders if r.rider_id == rider_id), None)
        if rider is None:
            raise ValueError(f"rider {rider_id} does not exist")
        self.rider_id = rider_id
        self.status = "assigned"
        self.assigned_time = globalvar.get_value("current_tick", 0)
        rider.orders.append(self)

    def complete(self, tick):
        """Mark the order as delivered and record efficiency data.

        Args:
            tick: Simulation tick at which delivery finished.
        """
        self.status = "completed"
        self.completed_time = tick
        self.time_taken = max(0, tick - self.start_time)
        if self.time_taken > 0:
            self.efficiency = round(self.distance / self.time_taken, 2)
        else:
            self.efficiency = float(self.distance)
        funds = globalvar.get_value("funds", 0)
        globalvar.set_value("funds", funds + config.DELIVERY_FEE)

    def to_dict(self):
        """Return a JSON-serialisable snapshot of the order."""
        return {
            "id": self.id,
            "status": self.status,
            "restaurant": list(self.restaurant),
            "customer": list(self.customer),
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completed_time": self.completed_time,
            "time_taken": self.time_taken,
            "distance": self.distance,
            "efficiency": self.efficiency,
        }

    def __repr__(self):
        return f"Order(id={self.id}, status={self.status}, rider={self.rider_id})"
