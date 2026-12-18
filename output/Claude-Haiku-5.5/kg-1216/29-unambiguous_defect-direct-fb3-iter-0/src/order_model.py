"""Order data model: coordinates, lifecycle and completion statistics.

An order is described by ``[restaurant_x, restaurant_y, customer_x, customer_y]``.
Coordinates are snapped to street intersections on creation.
"""

import config
import globalvar
from path_planner import PathPlanner


def _current_tick():
    return globalvar.get_value("tick", 0)


class Order:
    """A single food delivery order.

    Attributes:
        id: Unique order identifier (auto-incremented).
        res_pos: Restaurant intersection ``(x, y)``.
        cus_pos: Customer intersection ``(x, y)``.
        status: ``"pending"``, ``"assigned"``, ``"picked_up"`` or ``"completed"``.
        rider_id: Assigned rider identifier or None.
        start_tick: Tick when the order was created.
        pickup_tick: Tick when the rider reached the restaurant.
        complete_tick: Tick when the order was delivered.
        distance: Street distance from restaurant to customer.
        time_taken: Ticks from creation to delivery.
        efficiency: Distance covered per tick (``distance / time_taken``).
        picked_up: True once the rider has collected the food.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order and snap its coordinates to the street grid.

        Args:
            res_pos: Restaurant coordinates ``(x, y)``.
            cus_pos: Customer coordinates ``(x, y)``.
        """
        counter = globalvar.get_value("order_counter", 0) + 1
        globalvar.set_value("order_counter", counter)
        self.id = counter
        self.res_pos = PathPlanner.snap_to_road(res_pos[0], res_pos[1])
        self.cus_pos = PathPlanner.snap_to_road(cus_pos[0], cus_pos[1])
        self.status = "pending"
        self.rider_id = None
        self.start_tick = _current_tick()
        self.pickup_tick = None
        self.complete_tick = None
        self.time_taken = None
        self.efficiency = None
        self.picked_up = False
        self.distance = PathPlanner.path_length(
            self.res_pos, PathPlanner.find_path(self.res_pos, self.cus_pos))

    def __repr__(self):
        return (f"Order(id={self.id}, status={self.status}, "
                f"res={self.res_pos}, cus={self.cus_pos})")

    def assign_to(self, rider_id):
        """Assign this order to a rider by appending it to ``rider.orders``.

        Args:
            rider_id: Identifier of the target rider.

        Raises:
            ValueError: If the order is not pending.
            LookupError: If no rider with ``rider_id`` exists.
        """
        if self.status != "pending":
            raise ValueError(f"order {self.id} is {self.status}, cannot assign")
        target = None
        for rider in globalvar.get_value("riders", []) or []:
            if rider.rider_id == rider_id:
                target = rider
                break
        if target is None:
            raise LookupError(f"rider {rider_id} not found")
        target.accept_order(self)
        self.rider_id = target.rider_id
        self.status = "assigned"

    def mark_picked_up(self, tick):
        """Record that the rider collected the food at the restaurant."""
        self.picked_up = True
        self.pickup_tick = tick
        self.status = "picked_up"

    def mark_completed(self, tick):
        """Record delivery, compute efficiency and credit the delivery fee.

        Args:
            tick: Simulated tick at which the customer received the order.
        """
        self.status = "completed"
        self.complete_tick = tick
        self.time_taken = max(0, tick - self.start_tick)
        if self.time_taken > 0:
            self.efficiency = round(self.distance / self.time_taken, 2)
        else:
            self.efficiency = 0.0
        globalvar.set_value("funds", globalvar.get_value("funds", 0) + config.DELIVERY_FEE)

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_tick": self.start_tick,
            "pickup_tick": self.pickup_tick,
            "complete_tick": self.complete_tick,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
            "picked_up": self.picked_up,
        }

    @classmethod
    def from_dict(cls, data):
        """Rebuild an Order from :meth:`to_dict` output without changing its id.

        Args:
            data: Dictionary produced by :meth:`to_dict`.

        Returns:
            Restored Order instance.
        """
        order = cls(tuple(data["res_pos"]), tuple(data["cus_pos"]))
        order.id = int(data["id"])
        order.status = data["status"]
        order.rider_id = data.get("rider_id")
        order.start_tick = data.get("start_tick", 0)
        order.pickup_tick = data.get("pickup_tick")
        order.complete_tick = data.get("complete_tick")
        order.distance = data.get("distance", order.distance)
        order.time_taken = data.get("time_taken")
        order.efficiency = data.get("efficiency")
        order.picked_up = bool(data.get("picked_up", False))
        return order
