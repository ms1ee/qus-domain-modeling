"""Rider model: state machine, street movement and delivery logging."""

import logging

import config
import globalvar
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.rider")

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {
    IDLE: "idle",
    PICKING_UP: "picking up",
    DELIVERING: "delivering",
}

MIN_SPEED = 1


def _clamp_coordinate(value) -> int:
    """Convert a rider coordinate to an integer clamped to the map.

    Args:
        value: Numeric coordinate (int, float or numeric string).

    Returns:
        Integer coordinate within ``config.COORD_MIN``-``config.COORD_MAX``.
    """
    try:
        number = int(round(float(value)))
    except (TypeError, ValueError):
        number = int(config.DEFAULT_RIDER_X)
    return max(config.COORD_MIN, min(config.COORD_MAX, number))


class Rider:
    """A delivery rider that moves along streets and processes orders.

    Orders are assigned by appending them to ``rider.orders``. Each call to
    :meth:`move` advances the rider by one tick and performs any state
    transitions:

    * Idle (0) -> Picking up (1) when an order is waiting in ``orders``.
    * Picking up (1) -> Delivering (2) on arrival at the restaurant.
    * Delivering (2) -> Idle (0) on arrival at the customer.

    Riders do not block one another, so path conflicts cannot create
    deadlocks; each rider processes its own order queue in FIFO order.

    Attributes:
        rider_id: Unique integer identifier.
        x: Current horizontal coordinate.
        y: Current vertical coordinate.
        speed: Movement speed in units per tick.
        state: Current status (0 idle, 1 picking up, 2 delivering).
        orders: Assigned orders, first element is the active one.
        special_case: True while the rider is directly above or below its
            target, moving in a straight line.
        log: List of event dictionaries with keys including ``"event"`` and
            ``"order_id"``.
    """

    def __init__(self, rider_id: int, x=None, y=None, speed=None):
        """Create a rider.

        Args:
            rider_id: Unique positive integer identifier.
            x: Optional initial horizontal coordinate. Converted to an
                integer and clamped to 0-800. Defaults to the configured
                starting x.
            y: Optional initial vertical coordinate. Converted to an integer
                and clamped to 0-800. Defaults to the configured starting y.
            speed: Optional movement speed in units per tick. Converted to an
                integer with a minimum of 1. Defaults to the configured speed.

        Raises:
            ValueError: If ``rider_id`` is not a positive integer.
        """
        if isinstance(rider_id, bool) or not isinstance(rider_id, int) \
                or rider_id <= 0:
            raise ValueError(f"invalid rider id {rider_id!r}")
        self.rider_id = rider_id
        self.x = _clamp_coordinate(
            config.DEFAULT_RIDER_X if x is None else x)
        self.y = _clamp_coordinate(
            config.DEFAULT_RIDER_Y if y is None else y)
        if speed is None:
            speed = config.SETTINGS["rider_speed"]
        try:
            self.speed = max(MIN_SPEED, int(round(float(speed))))
        except (TypeError, ValueError):
            self.speed = max(MIN_SPEED, int(config.SETTINGS["rider_speed"]))
        self.state = IDLE
        self.orders = []
        self.special_case = False
        self.travelled = 0
        self.log = []
        self._log("spawn", None)

    @property
    def position(self) -> tuple:
        """Return the current position as ``(x, y)``."""
        return (self.x, self.y)

    @property
    def state_name(self) -> str:
        """Return a human-readable name for the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    @property
    def current_order(self):
        """Return the order being served, or None when there is none."""
        return self.orders[0] if self.orders else None

    def _log(self, event: str, order_id) -> None:
        """Append a status-change record to the rider log.

        Args:
            event: Event name, e.g. ``"accepted_order"``.
            order_id: Related order ID, or None.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "time": globalvar.get_value("tick"),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider %d: %s (order %s)", self.rider_id, event,
                     order_id)

    def _advance_towards(self, target: tuple) -> None:
        """Move one tick along streets toward ``target``.

        Args:
            target: Destination point ``(x, y)``.
        """
        before = self.position
        after = PathPlanner.next_position(before, target, self.speed)
        self.x, self.y = after
        self.travelled += PathPlanner.manhattan(before, after)
        self.special_case = (after[0] == target[0] and after[1] != target[1])

    def move(self) -> list:
        """Advance the rider by one tick, applying state transitions.

        Returns:
            List of event names emitted during this tick (may be empty).
        """
        events = []
        if self.state == IDLE:
            if not self.orders:
                self.special_case = False
                return events
            order = self.current_order
            self.state = PICKING_UP
            order.mark_picking_up()
            self._log("accepted_order", order.id)
            events.append("accepted_order")

        order = self.current_order
        if order is None:
            logger.warning("Rider %d is picking up without an order; "
                           "resetting to idle", self.rider_id)
            self.state = IDLE
            return events

        target = order.res_pos if self.state == PICKING_UP else order.cus_pos
        self._advance_towards(target)
        if self.position != target:
            return events

        if self.state == PICKING_UP:
            self.state = DELIVERING
            order.mark_picked_up()
            self._log("arrived_at_merchant", order.id)
            events.append("arrived_at_merchant")
        else:
            self.orders.pop(0)
            order.complete()
            self.state = IDLE
            self.special_case = False
            self._log("delivered_to_customer", order.id)
            events.append("delivered_to_customer")
        return events

    def recover(self) -> None:
        """Repair an inconsistent rider state after an unexpected error."""
        if not self.orders:
            self.state = IDLE
        elif self.state == IDLE:
            self.state = PICKING_UP
        self.special_case = False
        self._log("recovered", self.current_order.id
                  if self.current_order else None)

    def to_dict(self) -> dict:
        """Return a JSON-serialisable snapshot of the rider.

        Returns:
            Dictionary of rider attributes.
        """
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "orders": [order.id for order in self.orders],
        }
