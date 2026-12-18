"""Order data model: coordinate snapping, lifecycle, and completion records."""

import config
import globalvar
from path_planner import PathPlanner

_PLANNER = PathPlanner()


def snap_to_grid(value):
    """Snap a coordinate to the nearest intersection line.

    Restaurant and customer locations are placed on intersections (multiples
    of 100 units) so that every stop lies on a street. Values are clamped to
    the map range 0-800.

    Args:
        value: Integer coordinate in units.

    Returns:
        int: The snapped coordinate.
    """
    value = int(value)
    snapped = ((value + config.CELL_SIZE // 2) // config.CELL_SIZE
               * config.CELL_SIZE)
    return min(config.MAP_SIZE, max(0, snapped))


def _next_order_id():
    """Return a new unique order ID and store the counter globally."""
    counter = (globalvar.get_value("order_counter") or 0) + 1
    globalvar.set_value("order_counter", counter)
    return counter


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        res_pos: Restaurant intersection (x, y).
        cus_pos: Customer intersection (x, y).
        status: One of "pending", "assigned", "delivering", "completed".
        rider_id: ID of the assigned rider, or None.
        created_tick: Simulated time when the order was created.
        assigned_tick: Simulated time when the order was assigned.
        picked_up_tick: Simulated time of pickup at the restaurant.
        completed_tick: Simulated time of delivery.
        distance: Street distance from restaurant to customer, in units.
        efficiency: Dict of delivery efficiency data once completed.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: Restaurant (x, y) as integers in 0-800.
            cus_pos: Customer (x, y) as integers in 0-800.
        """
        self.res_pos = (snap_to_grid(res_pos[0]), snap_to_grid(res_pos[1]))
        self.cus_pos = (snap_to_grid(cus_pos[0]), snap_to_grid(cus_pos[1]))
        self.id = _next_order_id()
        self.status = "pending"
        self.rider_id = None
        self.created_tick = globalvar.get_value("tick") or 0
        self.assigned_tick = None
        self.picked_up_tick = None
        self.completed_tick = None
        distance = _PLANNER.distance(self.res_pos, self.cus_pos)
        self.distance = distance
        self.efficiency = None

    def assign_to(self, rider_id):
        """Assign this order to a rider by appending it to ``rider.orders``.

        Args:
            rider_id: ID of the rider that receives the order.

        Raises:
            ValueError: If the rider does not exist or the order is completed.
        """
        if self.status == "completed":
            raise ValueError(f"order {self.id} is already completed")
        riders = globalvar.get_value("riders") or []
        rider = next((r for r in riders if r.rider_id == rider_id), None)
        if rider is None:
            raise ValueError(f"rider {rider_id} does not exist")
        rider.orders.append(self)
        self.rider_id = rider_id
        self.status = "assigned"
        self.assigned_tick = globalvar.get_value("tick") or 0

    def mark_picked_up(self, tick):
        """Record pickup at the restaurant and switch to delivering.

        Args:
            tick: Simulated time of pickup.
        """
        self.status = "delivering"
        self.picked_up_tick = tick

    def complete(self, tick):
        """Mark the order delivered and record efficiency and income.

        Args:
            tick: Simulated time of delivery.

        Raises:
            ValueError: If the order was already completed.
        """
        if self.status == "completed":
            raise ValueError(f"order {self.id} is already completed")
        self.status = "completed"
        self.completed_tick = tick
        time_taken = max(1, tick - self.created_tick)
        self.efficiency = {
            "distance": self.distance,
            "time_taken": time_taken,
            "units_per_tick": round(self.distance / time_taken, 2),
        }
        funds = (globalvar.get_value("funds") or 0) + config.DELIVERY_FEE
        globalvar.set_value("funds", funds)

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "created_tick": self.created_tick,
            "assigned_tick": self.assigned_tick,
            "picked_up_tick": self.picked_up_tick,
            "completed_tick": self.completed_tick,
            "distance": self.distance,
            "efficiency": self.efficiency,
        }

    def __repr__(self):
        return (f"Order(id={self.id}, status={self.status}, "
                f"rider={self.rider_id})")
