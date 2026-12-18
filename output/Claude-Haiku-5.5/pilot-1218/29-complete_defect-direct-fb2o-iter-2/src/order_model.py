"""Order data model.

An order holds the restaurant (pickup) and customer (delivery) locations,
the assigned rider, lifecycle status and delivery statistics.
"""

import globalvar
from path_planner import manhattan, to_cell_center

ORDER_CREATED = "created"
ORDER_ASSIGNED = "assigned"
ORDER_PICKING_UP = "picking_up"
ORDER_DELIVERING = "delivering"
ORDER_COMPLETED = "completed"


def _next_order_id():
    """Issue the next unique order identifier.

    Returns:
        Positive integer order ID.
    """
    counter = int(globalvar.get_value("order_counter", 0)) + 1
    globalvar.set_value("order_counter", counter)
    return counter


class Order:
    """A single delivery order.

    Attributes:
        id: Unique order identifier.
        res_input: Raw restaurant coordinates as entered by the user.
        cus_input: Raw customer coordinates as entered by the user.
        res_pos: Restaurant grid cell centre ``(x, y)``.
        cus_pos: Customer grid cell centre ``(x, y)``.
        status: One of the ``ORDER_*`` constants.
        rider_id: ID of the assigned rider or None.
        start_tick: Simulated tick when the order was created.
        pickup_tick: Tick when the rider reached the restaurant.
        complete_tick: Tick when the order was delivered.
        route: List of rider positions recorded while serving the order.
        settled: True once the delivery income has been booked.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: ``(x, y)`` restaurant coordinates (0-800).
            cus_pos: ``(x, y)`` customer coordinates (0-800).
        """
        self.id = _next_order_id()
        self.res_input = (int(res_pos[0]), int(res_pos[1]))
        self.cus_input = (int(cus_pos[0]), int(cus_pos[1]))
        self.res_pos = (to_cell_center(res_pos[0]), to_cell_center(res_pos[1]))
        self.cus_pos = (to_cell_center(cus_pos[0]), to_cell_center(cus_pos[1]))
        self.status = ORDER_CREATED
        self.rider_id = None
        self.start_tick = int(globalvar.get_value("tick", 0))
        self.pickup_tick = None
        self.complete_tick = None
        self.route = []
        self.settled = False

    @property
    def distance(self):
        """Manhattan distance between restaurant and customer cell centres."""
        return manhattan(self.res_pos, self.cus_pos)

    @property
    def time_taken(self):
        """Ticks from creation to completion, or None if not completed."""
        if self.complete_tick is None:
            return None
        return self.complete_tick - self.start_tick

    @property
    def efficiency(self):
        """Delivery efficiency in distance units per tick (0.0 if unfinished)."""
        if self.time_taken is None:
            return 0.0
        return self.distance / max(self.time_taken, 1)

    def assign_to(self, rider_id):
        """Assign this order to a rider by appending it to ``rider.orders``.

        Args:
            rider_id: ID of the target rider.

        Raises:
            ValueError: If the order is already assigned or the rider is
                unknown.
        """
        if self.status != ORDER_CREATED:
            raise ValueError(f"Order #{self.id} is already {self.status}.")
        riders = globalvar.get_value("riders", [])
        rider = next((r for r in riders if r.rider_id == rider_id), None)
        if rider is None:
            raise ValueError(f"Rider #{rider_id} does not exist.")
        rider.orders.append(self)
        self.rider_id = rider_id
        self.status = ORDER_ASSIGNED

    def mark_picked_up(self, tick):
        """Record arrival at the restaurant.

        Args:
            tick: Current simulated tick.
        """
        self.status = ORDER_DELIVERING
        self.pickup_tick = tick

    def mark_completed(self, tick):
        """Record delivery to the customer.

        Args:
            tick: Current simulated tick.
        """
        self.status = ORDER_COMPLETED
        self.complete_tick = tick

    def to_dict(self):
        """Return a JSON-serialisable summary of the order.

        Returns:
            Dictionary with identifiers, locations, status and statistics.
        """
        return {
            "id": self.id,
            "restaurant": list(self.res_input),
            "customer": list(self.cus_input),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_tick": self.start_tick,
            "pickup_tick": self.pickup_tick,
            "complete_tick": self.complete_tick,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": round(self.efficiency, 4),
        }
