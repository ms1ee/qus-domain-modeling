"""Rider entity: state machine, movement and order execution.

Rider states:
    0 (IDLE)        - available for new orders
    1 (PICKING_UP)  - travelling to the restaurant of the current order
    2 (DELIVERING)  - travelling to the customer of the current order

Log events recorded in ``Rider.log``:
    spawn, accepted_order, arrived_at_merchant, delivered_to_customer
"""

import logging

import config
import globalvar
from order_model import Order
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up",
               DELIVERING: "delivering"}

# Upper bound on state transitions handled within a single tick.
MAX_STAGE_STEPS = 16


def _current_tick():
    """Return the current simulated tick."""
    return globalvar.get_value("tick") or 0


def _normalise_rider_id(rider_id):
    """Validate and convert a rider identifier.

    Args:
        rider_id: Non-negative integer, or a string of digits.

    Returns:
        int: The validated identifier.

    Raises:
        ValueError: If the identifier is negative, boolean or not numeric.
    """
    if isinstance(rider_id, bool):
        raise ValueError("rider_id must be a non-negative integer")
    if isinstance(rider_id, str) and rider_id.strip().lstrip("+").isdigit():
        rider_id = int(rider_id)
    if not isinstance(rider_id, int) or rider_id < 0:
        raise ValueError("rider_id must be a non-negative integer")
    return rider_id


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Attributes:
        rider_id: Unique non-negative integer identifier.
        x, y: Current road position (integers, 0-800).
        speed: Movement budget in units per tick.
        state: Current state (0, 1 or 2).
        orders: Queue of assigned orders; the first is in progress.
        special_case: True when the current target lies directly above,
            below or beside the rider on the same street line.
        path: Remaining points to visit on the current leg.
        distance_travelled: Total units moved so far.
        log: Chronological list of status-change records (dicts).
    """

    def __init__(self, rider_id):
        """Create a rider at a road position with a rider-specific speed.

        Args:
            rider_id: Non-negative integer identifier (the ID counter starts
                at 0, so 0 is a valid ID).

        Raises:
            ValueError: If ``rider_id`` is not a non-negative integer.
        """
        rider_id = _normalise_rider_id(rider_id)
        self.rider_id = rider_id
        self.x, self.y = PathPlanner.spawn_node(rider_id)
        levels = max(1, int(config.get_setting("speed_levels")))
        self.speed = (int(config.get_setting("base_speed"))
                      + int(config.get_setting("speed_step"))
                      * (rider_id % levels))
        self.state = IDLE
        self.orders = []
        self.special_case = False
        self.path = []
        self.distance_travelled = 0
        self.log = []
        self._record("spawn", None)
        logger.info("Rider %d spawned at (%d,%d) speed=%d", rider_id,
                    self.x, self.y, self.speed)

    # ------------------------------------------------------------------
    # Properties and helpers
    # ------------------------------------------------------------------
    @property
    def position(self):
        """Return the current ``(x, y)`` position."""
        return (self.x, self.y)

    @property
    def is_idle(self):
        """Return True if the rider is in the idle state."""
        return self.state == IDLE

    @property
    def state_name(self):
        """Return a human-readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    def _record(self, event, order_id):
        """Append a status-change record to the rider log."""
        self.log.append({
            "event": event,
            "order_id": order_id,
            "tick": _current_tick(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    def _set_state(self, new_state):
        """Change the rider state."""
        self.state = new_state

    def _occupied_nodes(self):
        """Return intersections currently occupied by other riders."""
        occupied = set()
        for other in globalvar.get_value("riders") or []:
            if other is not self and PathPlanner.is_intersection(
                    other.x, other.y):
                occupied.add((other.x, other.y))
        return occupied

    def _plan_to(self, target):
        """Plan a street route from the current position to ``target``.

        The target is snapped to an intersection so that restaurant and
        customer coordinates that were not on a grid node are still served.
        """
        target = PathPlanner.snap_to_intersection(*target)
        planner = PathPlanner()
        self.path = planner.plan_from_point(
            self.position, target, self._occupied_nodes())
        self.special_case = self.x == target[0] or self.y == target[1]

    def _advance(self, budget):
        """Move along the planned path using up to ``budget`` units.

        Args:
            budget: Units available for movement this tick.

        Returns:
            int: Units left unused after movement.
        """
        while budget > 0 and self.path:
            tx, ty = self.path[0]
            if self.x != tx:
                delta = tx - self.x
            else:
                delta = ty - self.y
            if delta == 0:
                self.path.pop(0)
                continue
            step = min(budget, abs(delta))
            sign = 1 if delta > 0 else -1
            if self.x != tx:
                self.x += sign * step
            else:
                self.y += sign * step
            budget -= step
            self.distance_travelled += step
            if (self.x, self.y) == (tx, ty):
                self.path.pop(0)
        return budget

    def _finish_order(self, order):
        """Complete the current order, release the rider and record revenue."""
        order.complete(_current_tick())
        if self.orders and self.orders[0] is order:
            self.orders.pop(0)
        elif order in self.orders:
            self.orders.remove(order)
        self.path = []
        self._set_state(IDLE)
        self._record("delivered_to_customer", order.id)

        fee = config.get_setting("delivery_fee")
        funds = globalvar.get_value("funds") or 0
        globalvar.set_value("funds", funds + fee)

        history = globalvar.get_value("order_history")
        if history is not None:
            history.append(order.to_dict())
        logger.info("Rider %d delivered order %d", self.rider_id, order.id)

    # ------------------------------------------------------------------
    # Public behaviour
    # ------------------------------------------------------------------
    def move(self):
        """Advance the rider by one tick.

        Handles all state transitions that occur during the tick:
        idle -> picking up when an order is accepted, picking up -> delivering
        on arrival at the restaurant, and delivering -> idle on delivery.
        Remaining movement budget carries into the next stage.
        """
        remaining = self.speed
        for _ in range(MAX_STAGE_STEPS):
            if not self.orders:
                if self.state != IDLE:
                    self._set_state(IDLE)
                    self.path = []
                return

            if self.state == IDLE:
                order = self.orders[0]
                self._set_state(PICKING_UP)
                order.mark_picking_up()
                self._record("accepted_order", order.id)
                self._plan_to(order.res_pos)

            if self.path:
                remaining = self._advance(remaining)
                if self.path:
                    return

            order = self.orders[0]
            if self.state == PICKING_UP:
                self._set_state(DELIVERING)
                order.mark_delivering()
                self._record("arrived_at_merchant", order.id)
                self._plan_to(order.cus_pos)
            elif self.state == DELIVERING:
                self._finish_order(order)
            else:
                return

    def to_dict(self):
        """Serialise the rider to a JSON-compatible dictionary."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "orders": [order.id for order in self.orders],
            "special_case": self.special_case,
            "path": [list(node) for node in self.path],
            "distance_travelled": self.distance_travelled,
            "log": list(self.log),
        }

    @classmethod
    def from_dict(cls, data, order_lookup):
        """Rebuild a rider from :meth:`to_dict` output.

        Args:
            data: Dictionary produced by :meth:`to_dict`.
            order_lookup: Mapping of order ID to :class:`Order` objects.

        Returns:
            Rider: Restored rider.

        Raises:
            KeyError, TypeError, ValueError: If the data is malformed.
        """
        rider = cls(int(data["rider_id"]))
        rider.x = int(data["x"])
        rider.y = int(data["y"])
        rider.speed = int(data["speed"])
        rider.state = int(data["state"])
        rider.orders = [order_lookup[oid] for oid in data["orders"]
                        if oid in order_lookup]
        rider.special_case = bool(data["special_case"])
        rider.path = [tuple(node) for node in data["path"]]
        rider.distance_travelled = int(data["distance_travelled"])
        rider.log = list(data.get("log", []))
        return rider

    def __repr__(self):
        return (f"Rider(id={self.rider_id}, pos=({self.x},{self.y}), "
                f"state={self.state_name}, orders={len(self.orders)})")
