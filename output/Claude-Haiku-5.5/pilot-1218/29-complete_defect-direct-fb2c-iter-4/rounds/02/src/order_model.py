"""Order data model: validated coordinates, lifecycle and delivery metrics."""

import itertools
from typing import Any, Dict, Optional, Sequence

from path_planner import MAP_SIZE, PathPlanner

_ORDER_IDS = itertools.count(1)

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"


def validate_coordinate(value: Any) -> int:
    """Validate a single map coordinate.

    Args:
        value: The coordinate to validate.

    Returns:
        The coordinate as an integer.

    Raises:
        ValueError: If the value is not an integer or lies outside 0-800.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError("coordinate must be an integer, got %r" % (value,))
    if value < 0 or value > MAP_SIZE:
        raise ValueError("coordinate %d is outside the range 0-%d" % (value, MAP_SIZE))
    return value


def _validate_point(point: Sequence[Any]) -> tuple:
    """Validate an (x, y) pair.

    Args:
        point: A sequence of exactly two coordinates.

    Returns:
        A validated (x, y) tuple.

    Raises:
        ValueError: If the sequence length or any coordinate is invalid.
    """
    if len(point) != 2:
        raise ValueError("a point must contain exactly two coordinates")
    return (validate_coordinate(point[0]), validate_coordinate(point[1]))


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        raw_restaurant: Restaurant coordinates as entered by the user.
        raw_customer: Customer coordinates as entered by the user.
        res_pos: Restaurant grid cell centre (x, y).
        cus_pos: Customer grid cell centre (x, y).
        status: One of pending, assigned, picking_up, delivering, completed.
        rider_id: ID of the assigned rider, or None.
        created_at: Tick when the order was created.
        accepted_at: Tick when the rider started picking up.
        picked_up_at: Tick when the rider reached the restaurant.
        completed_at: Tick when the order was delivered.
        distance: Street distance from restaurant to customer.
        efficiency: Distance per tick of elapsed time, set on completion.
    """

    def __init__(self, res_pos: Sequence[int], cus_pos: Sequence[int],
                 created_at: int = 0) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: [restaurant_x, restaurant_y] in the range 0-800.
            cus_pos: [customer_x, customer_y] in the range 0-800.
            created_at: Simulation tick at creation.

        Raises:
            ValueError: If any coordinate is invalid.
        """
        restaurant = _validate_point(res_pos)
        customer = _validate_point(cus_pos)
        self.id = next(_ORDER_IDS)
        self.raw_restaurant = restaurant
        self.raw_customer = customer
        self.res_pos = PathPlanner.snap(*restaurant)
        self.cus_pos = PathPlanner.snap(*customer)
        self.status = STATUS_PENDING
        self.rider_id: Optional[int] = None
        self.created_at = int(created_at)
        self.accepted_at: Optional[int] = None
        self.picked_up_at: Optional[int] = None
        self.completed_at: Optional[int] = None
        self.distance = PathPlanner.manhattan(self.res_pos, self.cus_pos)
        self.efficiency: Optional[float] = None

    def assign_to(self, rider_id: int) -> None:
        """Record the rider that has been assigned to this order.

        Args:
            rider_id: The ID of the assigned rider.

        Raises:
            ValueError: If the order is already completed.
        """
        if self.status == STATUS_COMPLETED:
            raise ValueError("order %d is already completed" % self.id)
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def mark_accepted(self, tick: int) -> None:
        """Mark that the assigned rider has started the pickup.

        Args:
            tick: Current simulation tick.
        """
        self.accepted_at = tick
        self.status = STATUS_PICKING_UP

    def mark_picked_up(self, tick: int) -> None:
        """Mark that the rider has arrived at the restaurant.

        Args:
            tick: Current simulation tick.
        """
        self.picked_up_at = tick
        self.status = STATUS_DELIVERING

    def complete(self, tick: int) -> None:
        """Mark the order as delivered and compute delivery efficiency.

        Args:
            tick: Current simulation tick.
        """
        self.completed_at = tick
        self.status = STATUS_COMPLETED
        elapsed = max(1, tick - self.created_at)
        self.efficiency = round(self.distance / elapsed, 2)

    def time_taken(self) -> Optional[int]:
        """Return the number of ticks from creation to completion.

        Returns:
            Elapsed ticks, or None if the order is not yet completed.
        """
        if self.completed_at is None:
            return None
        return self.completed_at - self.created_at

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the order into a JSON-compatible dictionary.

        Returns:
            A dictionary with the order's key attributes.
        """
        return {
            "id": self.id,
            "restaurant": list(self.raw_restaurant),
            "customer": list(self.raw_customer),
            "status": self.status,
            "rider_id": self.rider_id,
            "created_at": self.created_at,
            "accepted_at": self.accepted_at,
            "picked_up_at": self.picked_up_at,
            "completed_at": self.completed_at,
            "distance": self.distance,
            "efficiency": self.efficiency,
        }
