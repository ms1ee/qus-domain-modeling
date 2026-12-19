"""Order data model: coordinates, lifecycle and delivery records."""

import itertools

import globalvar
from path_planner import PathPlanner

_ORDER_IDS = itertools.count(1)


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier.
        res_pos: Restaurant location snapped to a road intersection.
        cus_pos: Customer location snapped to a road intersection.
        raw_res_pos, raw_cus_pos: Coordinates as entered by the user.
        status: "pending", "assigned", "picking_up", "delivering" or
            "completed".
        rider_id: Assigned rider identifier or None.
        created_tick, accepted_tick, completed_tick: Lifecycle timestamps.
        distance: Restaurant-to-customer route length in units.
        fee: Income earned when the order is delivered.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order and snap its coordinates to the road grid.

        Args:
            res_pos: ``(x, y)`` restaurant coordinates (0-800).
            cus_pos: ``(x, y)`` customer coordinates (0-800).
        """
        planner = PathPlanner()
        self.id = next(_ORDER_IDS)
        self.raw_res_pos = (int(res_pos[0]), int(res_pos[1]))
        self.raw_cus_pos = (int(cus_pos[0]), int(cus_pos[1]))
        self.res_pos = PathPlanner.snap_location(*res_pos)
        self.cus_pos = PathPlanner.snap_location(*cus_pos)
        self.status = "pending"
        self.rider_id = None
        self.created_tick = globalvar.get_value("tick", 0)
        self.accepted_tick = None
        self.completed_tick = None
        self.distance = planner.path_length(
            planner.plan_route(self.res_pos, [self.cus_pos]))
        self.fee = globalvar.get_value("params", {}).get("order_fee", 0)

    def assign_to(self, rider_id):
        """Assign this order to a rider by appending it to ``rider.orders``.

        Args:
            rider_id: Identifier of an existing rider.

        Raises:
            ValueError: If the rider does not exist or the order is completed.
        """
        if self.status == "completed":
            raise ValueError(f"Order {self.id} is already completed.")
        riders = globalvar.get_value("riders", [])
        rider = next((r for r in riders if r.rider_id == rider_id), None)
        if rider is None:
            raise ValueError(f"Rider {rider_id} does not exist.")
        rider.orders.append(self)
        self.rider_id = rider_id
        self.status = "assigned"

    def complete(self, tick):
        """Mark the order as delivered at simulated time ``tick``."""
        self.status = "completed"
        self.completed_tick = tick

    @property
    def time_taken(self):
        """Ticks between creation and completion, or None if not completed."""
        if self.completed_tick is None:
            return None
        return self.completed_tick - self.created_tick

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "created_tick": self.created_tick,
            "accepted_tick": self.accepted_tick,
            "completed_tick": self.completed_tick,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "fee": self.fee,
        }
