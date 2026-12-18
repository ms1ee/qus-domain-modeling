"""Order data model with lifecycle tracking."""

import globalvar
from path_planner import PathPlanner


def _current_tick():
    """Return the current simulated tick from the global store."""
    return globalvar.get_value("tick", 0)


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order number.
        res_pos: Restaurant ``(x, y)`` on the grid (snapped to a lattice point).
        cus_pos: Customer ``(x, y)`` on the grid (snapped to a lattice point).
        status: ``created``, ``assigned``, ``picking_up``, ``delivering`` or
            ``completed``.
        rider_id: ID of the assigned rider, or None.
        created_tick, assigned_tick, completed_tick: Simulation timestamps.
        distance: Street distance from restaurant to customer.
        efficiency: Distance per tick measured on completion, or None.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order with a fresh unique ID.

        Args:
            res_pos: Restaurant ``(x, y)``; off-grid values are snapped to the
                nearest lattice point.
            cus_pos: Customer ``(x, y)``; off-grid values are snapped likewise.
        """
        counter = int(globalvar.get_value("order_counter", 0)) + 1
        globalvar.set_value("order_counter", counter)
        self.id = counter
        self.res_pos = (PathPlanner.snap(res_pos[0]), PathPlanner.snap(res_pos[1]))
        self.cus_pos = (PathPlanner.snap(cus_pos[0]), PathPlanner.snap(cus_pos[1]))
        self.status = "created"
        self.rider_id = None
        self.created_tick = _current_tick()
        self.assigned_tick = None
        self.completed_tick = None
        self.distance = PathPlanner().path_length(self.res_pos, self.cus_pos)
        self.efficiency = None

    def assign_to(self, rider_id):
        """Assign this order to a rider by appending it to ``rider.orders``.

        Args:
            rider_id: ID of the rider that receives the order.

        Raises:
            ValueError: If the rider does not exist or the order is already
                assigned or completed.
        """
        if self.status != "created":
            raise ValueError(f"Order {self.id} cannot be assigned in status '{self.status}'")
        riders = globalvar.get_value("riders", []) or []
        rider = next((r for r in riders if r.rider_id == rider_id), None)
        if rider is None:
            raise ValueError(f"Rider {rider_id} does not exist")
        self.rider_id = rider_id
        self.status = "assigned"
        self.assigned_tick = _current_tick()
        rider.orders.append(self)

    def complete(self, tick):
        """Mark the order as delivered and record efficiency data.

        Args:
            tick: Simulated tick at which delivery finished.
        """
        self.status = "completed"
        self.completed_tick = tick
        duration = max(1, tick - self.created_tick)
        self.efficiency = round(self.distance / duration, 2)

    @property
    def duration(self):
        """Ticks from creation to completion, or None while unfinished."""
        if self.completed_tick is None:
            return None
        return self.completed_tick - self.created_tick

    def to_list(self):
        """Return the order as ``[restaurant_x, restaurant_y, customer_x, customer_y]``."""
        return [self.res_pos[0], self.res_pos[1], self.cus_pos[0], self.cus_pos[1]]

    def to_dict(self):
        """Return a JSON-serialisable snapshot of the order."""
        return {
            "id": self.id,
            "coordinates": self.to_list(),
            "status": self.status,
            "rider_id": self.rider_id,
            "created_tick": self.created_tick,
            "assigned_tick": self.assigned_tick,
            "completed_tick": self.completed_tick,
            "distance": self.distance,
            "efficiency": self.efficiency,
        }

    def __repr__(self):
        return f"Order(id={self.id}, status={self.status}, rider={self.rider_id})"
