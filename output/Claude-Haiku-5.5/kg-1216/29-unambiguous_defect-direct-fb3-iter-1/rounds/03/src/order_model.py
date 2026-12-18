"""Order model: coordinate validation, grid snapping and lifecycle tracking."""

import logging

import globalvar
import settings

logger = logging.getLogger("dispatch.order")

ORDER_CREATED = "created"
ORDER_PICKING_UP = "picking_up"
ORDER_DELIVERING = "delivering"
ORDER_COMPLETED = "completed"


def validate_coordinate(value, name="coordinate"):
    """Validate a single integer coordinate against the map range.

    Args:
        value: candidate value.
        name: label used in error messages.

    Returns:
        int: the validated coordinate.

    Raises:
        ValueError: if the value is not an integer or lies outside 0-MAP_SIZE.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError("%s must be an integer, got %r" % (name, value))
    if not 0 <= value <= settings.MAP_SIZE:
        raise ValueError("%s must be within 0-%d, got %d" % (name, settings.MAP_SIZE, value))
    return value


def snap_to_grid(x, y):
    """Snap a point to the nearest street intersection (a multiple of 100).

    Restaurants and customers are served at intersections, which are the
    points the PRD designates as location points. Ties round upward.

    Args:
        x: integer x coordinate (0-800).
        y: integer y coordinate (0-800).

    Returns:
        tuple[int, int]: the snapped intersection.
    """
    step = settings.INTERSECTION_STEP
    snapped_x = min(max(((x + step // 2) // step) * step, 0), settings.MAP_SIZE)
    snapped_y = min(max(((y + step // 2) // step) * step, 0), settings.MAP_SIZE)
    return snapped_x, snapped_y


def _check_point(point, name):
    """Validate an (x, y) pair and return it as a tuple of ints."""
    try:
        x, y = point
    except (TypeError, ValueError) as exc:
        raise ValueError("%s location must contain exactly two coordinates" % name) from exc
    return validate_coordinate(x, name + " x"), validate_coordinate(y, name + " y")


def _find_rider(rider_id):
    """Return the rider with ``rider_id`` from the global roster, or None."""
    for rider in globalvar.get_value("riders") or []:
        if rider.rider_id == rider_id:
            return rider
    return None


class Order:
    """A food delivery order.

    Attributes:
        id: unique order number.
        status: "created", "picking_up", "delivering" or "completed".
        res_pos: restaurant intersection (x, y) after snapping.
        cus_pos: customer intersection (x, y) after snapping.
        rider_id: assigned rider id, or None.
        start_time, assign_time, pickup_time, complete_time: tick stamps.
        distance: planned travel distance in map units.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: (x, y) restaurant location, integers in 0-800.
            cus_pos: (x, y) customer location, integers in 0-800.

        Raises:
            ValueError: if a coordinate is invalid.
        """
        raw_res = _check_point(res_pos, "restaurant")
        raw_cus = _check_point(cus_pos, "customer")
        self.raw_restaurant = raw_res
        self.raw_customer = raw_cus
        self.res_pos = snap_to_grid(*raw_res)
        self.cus_pos = snap_to_grid(*raw_cus)

        order_id = globalvar.get_value("order_counter", 0) + 1
        globalvar.set_value("order_counter", order_id)
        self.id = order_id
        self.status = ORDER_CREATED
        self.rider_id = None
        self.start_time = globalvar.get_value("tick", 0)
        self.assign_time = None
        self.pickup_time = None
        self.complete_time = None
        self.distance = 0

        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        orders.append(self)
        logger.info("Order %d created: restaurant=%s customer=%s", self.id, self.res_pos, self.cus_pos)

    def assign_to(self, rider_id):
        """Assign this order to a rider by appending it to ``rider.orders``.

        The rider accepts the order (plans its route and logs
        "accepted_order") during its next ``move()``.

        Args:
            rider_id: id of the rider in the global roster.

        Raises:
            RuntimeError: if the order is not in the created state or the
                rider cannot reach the restaurant and customer.
            ValueError: if no rider with ``rider_id`` exists.
        """
        if self.status != ORDER_CREATED:
            raise RuntimeError("order %d already assigned (status %s)" % (self.id, self.status))
        rider = _find_rider(rider_id)
        if rider is None:
            raise ValueError("no rider with id %s" % rider_id)
        _, _, distance = rider.preview_route(self)
        rider.orders.append(self)
        self.distance = distance
        self.rider_id = rider_id
        self.status = ORDER_PICKING_UP
        self.assign_time = globalvar.get_value("tick", 0)
        logger.info("Order %d assigned to rider #%d", self.id, rider_id)

    def mark_picked_up(self):
        """Record arrival at the restaurant and switch to the delivering status."""
        self.status = ORDER_DELIVERING
        self.pickup_time = globalvar.get_value("tick", 0)

    def mark_delivered(self):
        """Record delivery to the customer and mark the order completed."""
        self.status = ORDER_COMPLETED
        self.complete_time = globalvar.get_value("tick", 0)
        logger.info("Order %d completed at tick %s", self.id, self.complete_time)

    def time_taken(self):
        """Return ticks from order creation to completion.

        Returns:
            int or None: None while the order is not completed.
        """
        if self.complete_time is None:
            return None
        return self.complete_time - self.start_time

    def efficiency(self):
        """Return delivery efficiency as distance per tick.

        Returns:
            float or None: None while the order is not completed.
        """
        duration = self.time_taken()
        if duration is None:
            return None
        return self.distance / max(duration, 1)

    def to_dict(self):
        """Return a JSON-serialisable snapshot of the order.

        Returns:
            dict
        """
        return {
            "id": self.id,
            "status": self.status,
            "rider_id": self.rider_id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "start_time": self.start_time,
            "assign_time": self.assign_time,
            "pickup_time": self.pickup_time,
            "complete_time": self.complete_time,
            "distance": self.distance,
        }
