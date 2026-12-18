"""Order data model for the food delivery dispatch system.

An order is described by ``[restaurant_x, restaurant_y, customer_x,
customer_y]``. Coordinates are snapped to the top-left corner of their grid
cell on creation.
"""

import itertools
import logging

import globalvar
from path_planner import PathPlanner, to_grid_origin

logger = logging.getLogger(__name__)

_order_ids = itertools.count(1)

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKED_UP = "picked_up"
STATUS_COMPLETED = "completed"


def _find_rider(rider_id):
    """Look up a rider in the global rider list by id.

    Args:
        rider_id (int): Rider identifier.

    Returns:
        Rider or None: The matching rider, if any.
    """
    for rider in globalvar.get_value("riders") or []:
        if rider.rider_id == rider_id:
            return rider
    return None


def _current_time():
    """Return the current simulated tick.

    Returns:
        int: Simulated time, 0 if unset.
    """
    value = globalvar.get_value("simulated_time")
    return value if value is not None else 0


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id (int): Unique order identifier.
        res_pos (tuple[int, int]): Restaurant grid origin.
        cus_pos (tuple[int, int]): Customer grid origin.
        status (str): "pending", "assigned", "picked_up" or "completed".
        rider_id (int or None): Assigned rider identifier.
        start_time (int or None): Tick when the order was assigned.
        pickup_time (int or None): Tick when the rider reached the restaurant.
        completion_time (int or None): Tick when the order was delivered.
        distance (int): Planned route length in map units.
        time_taken (int or None): Ticks from assignment to completion.
    """

    def __init__(self, res_pos, cus_pos):
        """Create a pending order.

        Args:
            res_pos (tuple[int, int]): Restaurant coordinate (0-800).
            cus_pos (tuple[int, int]): Customer coordinate (0-800).

        Raises:
            ValueError: If a position does not contain exactly two integers.
        """
        self.id = next(_order_ids)
        self.res_pos = self._normalise(res_pos)
        self.cus_pos = self._normalise(cus_pos)
        self.status = STATUS_PENDING
        self.rider_id = None
        self.start_time = None
        self.pickup_time = None
        self.completion_time = None
        self.distance = 0
        self.time_taken = None

    @staticmethod
    def _normalise(pos):
        """Validate a position and snap it to its grid cell origin.

        Args:
            pos (tuple): Two-element coordinate.

        Returns:
            tuple[int, int]: Grid origin of the coordinate.
        """
        if len(pos) != 2:
            raise ValueError("position must contain exactly two values")
        x, y = int(pos[0]), int(pos[1])
        return to_grid_origin(x, y)

    @property
    def restaurant_x(self):
        """int: Restaurant X grid origin."""
        return self.res_pos[0]

    @property
    def restaurant_y(self):
        """int: Restaurant Y grid origin."""
        return self.res_pos[1]

    @property
    def customer_x(self):
        """int: Customer X grid origin."""
        return self.cus_pos[0]

    @property
    def customer_y(self):
        """int: Customer Y grid origin."""
        return self.cus_pos[1]

    @property
    def efficiency(self):
        """float or None: Distance covered per tick for a completed order."""
        if not self.time_taken:
            return None
        return round(self.distance / self.time_taken, 2)

    def assign_to(self, rider_id):
        """Assign this order to a rider by appending it to the rider's orders.

        If the rider is registered in the global rider list, the order is
        appended to ``rider.orders`` and the route distance is computed from
        the rider's position. Otherwise only the order fields are updated.

        Args:
            rider_id (int): Identifier of the rider receiving the order.

        Raises:
            ValueError: If the order is not pending.
        """
        if self.status != STATUS_PENDING:
            raise ValueError("order %s is already %s" % (self.id, self.status))
        rider = _find_rider(rider_id)
        if rider is None:
            logger.warning("Rider %s is not registered; order fields only", rider_id)
            self.rider_id = rider_id
            self.status = STATUS_ASSIGNED
            self.start_time = _current_time()
            return
        planner = PathPlanner()
        path = planner.plan_route((rider.x, rider.y), [self.res_pos, self.cus_pos])
        self.distance = planner.route_distance(path)
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED
        self.start_time = _current_time()
        rider.orders.append(self)
        logger.info("Order %s assigned to rider %s", self.id, rider_id)

    def mark_picked_up(self, now=None):
        """Record arrival at the restaurant.

        Args:
            now (int or None): Current tick; defaults to the simulated clock.
        """
        self.status = STATUS_PICKED_UP
        self.pickup_time = _current_time() if now is None else now

    def mark_completed(self, now=None):
        """Record delivery to the customer and compute the time taken.

        Args:
            now (int or None): Current tick; defaults to the simulated clock.
        """
        now = _current_time() if now is None else now
        self.status = STATUS_COMPLETED
        self.completion_time = now
        start = self.start_time if self.start_time is not None else now
        self.time_taken = now - start
        logger.info("Order %s completed at tick %s", self.id, now)

    def to_dict(self):
        """Return a JSON-serialisable representation of the order.

        Returns:
            dict: Order data.
        """
        return {
            "id": self.id,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "pickup_time": self.pickup_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }

    def __repr__(self):
        """Return a short debug representation.

        Returns:
            str: Representation of the order.
        """
        return "Order(id=%s, status=%s, rider=%s)" % (self.id, self.status, self.rider_id)
