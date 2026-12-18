"""Order data model and lifecycle management."""

import itertools
import logging

import config
import globalvar
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.order")

PENDING = "pending"
ASSIGNED = "assigned"
PICKING_UP = "picking_up"
DELIVERING = "delivering"
COMPLETED = "completed"

_id_source = itertools.count(1)


def _now() -> int:
    """Return the current simulated tick."""
    return globalvar.get_value("tick")


class Order:
    """A food delivery order.

    The restaurant and customer positions supplied by the user are converted
    to the centers of their grid cells. The order is recorded in the global
    order history on creation.

    Attributes:
        id: Unique order identifier (auto-incrementing).
        input_res: Restaurant position as entered by the user.
        input_cus: Customer position as entered by the user.
        res_pos: Restaurant grid cell center ``(x, y)``.
        cus_pos: Customer grid cell center ``(x, y)``.
        status: One of pending, assigned, picking_up, delivering, completed.
        rider_id: ID of the assigned rider, or None.
        start_time, assigned_time, pickup_time, completed_time: Tick stamps.
        distance: Manhattan distance between restaurant and customer.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order from restaurant and customer positions.

        Args:
            res_pos: ``[x, y]`` restaurant position, integers in 0-800.
            cus_pos: ``[x, y]`` customer position, integers in 0-800.

        Raises:
            ValueError: If a position is malformed or out of range.
        """
        input_res = self._parse_point(res_pos, "restaurant")
        input_cus = self._parse_point(cus_pos, "customer")
        self.id = next(_id_source)
        self.input_res = input_res
        self.input_cus = input_cus
        self.res_pos = PathPlanner.to_grid_point(*input_res)
        self.cus_pos = PathPlanner.to_grid_point(*input_cus)
        self.status = PENDING
        self.rider_id = None
        self.start_time = _now()
        self.assigned_time = None
        self.pickup_time = None
        self.completed_time = None
        self.distance = PathPlanner.manhattan(self.res_pos, self.cus_pos)
        globalvar.get_value("orders").append(self)
        logger.info("Order %d created", self.id)

    @staticmethod
    def _parse_point(point, label: str) -> tuple:
        """Validate a ``[x, y]`` input pair.

        Args:
            point: Candidate pair.
            label: Name used in error messages.

        Returns:
            Tuple ``(x, y)`` of validated integers.

        Raises:
            ValueError: If the pair is malformed or out of range.
        """
        if not isinstance(point, (list, tuple)) or len(point) != 2:
            raise ValueError(f"{label} position must be a pair [x, y]")
        return (PathPlanner.validate_coordinate(point[0]),
                PathPlanner.validate_coordinate(point[1]))

    @property
    def time_taken(self):
        """Return ticks from creation to completion, or None if unfinished."""
        if self.completed_time is None:
            return None
        return self.completed_time - self.start_time

    @property
    def efficiency(self):
        """Return delivery efficiency as distance units per tick, or None."""
        taken = self.time_taken
        if not taken:
            return None
        return round(self.distance / taken, 2)

    def assign_to(self, rider_id: int) -> None:
        """Assign this order to a rider by appending it to ``rider.orders``.

        Args:
            rider_id: ID of the rider to receive the order.

        Raises:
            RuntimeError: If the order is not pending.
            LookupError: If no rider with ``rider_id`` exists.
        """
        if self.status != PENDING:
            raise RuntimeError(
                f"order {self.id} cannot be assigned while {self.status}")
        rider = next((r for r in globalvar.get_value("riders")
                      if r.rider_id == rider_id), None)
        if rider is None:
            raise LookupError(f"rider {rider_id} does not exist")
        rider.orders.append(self)
        self.rider_id = rider_id
        self.status = ASSIGNED
        self.assigned_time = _now()
        logger.info("Order %d assigned to rider %d", self.id, rider_id)

    def mark_picking_up(self) -> None:
        """Mark that the assigned rider has started toward the restaurant."""
        self.status = PICKING_UP

    def mark_picked_up(self) -> None:
        """Mark that the rider has arrived at the restaurant."""
        self.status = DELIVERING
        self.pickup_time = _now()

    def complete(self) -> None:
        """Mark the order delivered and credit the delivery fee to funds.

        Raises:
            RuntimeError: If the order is not being delivered.
        """
        if self.status != DELIVERING:
            raise RuntimeError(
                f"order {self.id} cannot complete while {self.status}")
        self.status = COMPLETED
        self.completed_time = _now()
        funds = globalvar.get_value("funds")
        globalvar.set_value("funds",
                            funds + int(config.SETTINGS["delivery_fee"]))
        logger.info("Order %d completed in %s ticks", self.id,
                    self.time_taken)

    def to_dict(self) -> dict:
        """Return a JSON-serialisable snapshot of the order.

        Returns:
            Dictionary of order attributes.
        """
        return {
            "id": self.id,
            "status": self.status,
            "input_restaurant": list(self.input_res),
            "input_customer": list(self.input_cus),
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "assigned_time": self.assigned_time,
            "pickup_time": self.pickup_time,
            "completed_time": self.completed_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }
