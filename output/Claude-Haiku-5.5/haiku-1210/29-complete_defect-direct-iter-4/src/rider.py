"""Rider model: state, orders, movement and event logging.

State machine:
    IDLE (0) -> PICKING_UP (1) when an order is queued on the rider.
    PICKING_UP (1) -> DELIVERING (2) on arrival at the restaurant.
    DELIVERING (2) -> IDLE (0) on delivery to the customer.

Every transition and key moment is written to ``Rider.log`` as a dict
with at least the keys ``"event"`` and ``"order_id"``.
"""

import logging

import config
import globalvar
import grid
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2

STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"


def _current_tick():
    """Return the current simulated tick."""
    return int(globalvar.get_value("tick", 0))


class Rider:
    """A delivery rider that moves on the grid and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x: Current X coordinate (0-800).
        y: Current Y coordinate (0-800).
        speed: Movement speed in map units per tick.
        state: Integer state (0 idle, 1 picking up, 2 delivering).
        orders: Queue of assigned orders; ``orders[0]`` is active.
        special_case: True when the current leg runs straight along a
            street (target directly above/below or beside the rider).
        path: Remaining waypoints for the current leg.
        log: List of event dictionaries.
        distance_travelled: Total distance moved by this rider.
    """

    _planner = PathPlanner()

    def __init__(self, rider_id, x=None, y=None, speed=None):
        """Create a rider in the idle state.

        Args:
            rider_id: Positive unique integer identifier.
            x: Optional starting X; defaults to a spread-out cell centre.
            y: Optional starting Y; defaults to a spread-out cell centre.
            speed: Optional speed in units/tick; defaults to config.

        Raises:
            ValueError: If the ID or speed is invalid.
        """
        if not isinstance(rider_id, int) or rider_id <= 0:
            raise ValueError("rider_id must be a positive integer")
        self.rider_id = rider_id
        if x is None or y is None:
            cells = grid.GRID_DIM * grid.GRID_DIM
            index = (rider_id - 1) % cells
            x, y = grid.center_of_cell(index % grid.GRID_DIM,
                                       index // grid.GRID_DIM)
        self.x = int(x)
        self.y = int(y)
        if speed is None:
            speed = config.CONFIG.get("rider_speed", 100)
        self.speed = int(speed)
        if self.speed <= 0:
            raise ValueError("speed must be positive")
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.path = []
        self.log = []
        self.distance_travelled = 0
        self._log(EVENT_SPAWN, None)

    @property
    def state_name(self):
        """Human-readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    def move(self):
        """Advance the rider by one tick.

        Handles state transitions, movement along the planned route and
        the related log entries. The rider moves at most ``speed`` units
        per call.
        """
        if not self.orders:
            self._set_state(STATE_IDLE)
            self.path = []
            self.special_case = False
            return
        order = self.orders[0]
        budget = self.speed
        if self.state == STATE_IDLE:
            self._set_state(STATE_PICKING_UP)
            order.set_status("picking_up")
            self._log(EVENT_ACCEPTED, order.id)
            self._plan_leg(order.res_cell)
        while budget > 0 and self.state in (STATE_PICKING_UP,
                                            STATE_DELIVERING):
            budget, arrived = self._advance(budget)
            if not arrived:
                break
            if self.state == STATE_PICKING_UP:
                self._log(EVENT_ARRIVED, order.id)
                self._set_state(STATE_DELIVERING)
                order.set_status("delivering")
                self._plan_leg(order.cus_cell)
            else:
                self._complete_order(order)
                break

    def to_dict(self):
        """Return a JSON-serialisable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "state_name": self.state_name,
            "order_ids": [order.id for order in self.orders],
            "special_case": self.special_case,
            "distance_travelled": self.distance_travelled,
        }

    def _log(self, event, order_id):
        """Append an event entry to the rider log."""
        self.log.append({
            "event": event,
            "order_id": order_id,
            "tick": _current_tick(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })
        logger.debug("Rider %d: %s (order %s)", self.rider_id, event,
                     order_id)

    def _set_state(self, new_state):
        """Change the rider state."""
        self.state = new_state

    def _occupied_positions(self):
        """Return positions of other idle riders to route around."""
        riders = globalvar.get_value("riders") or []
        return [(rider.x, rider.y) for rider in riders
                if rider is not self and rider.state == STATE_IDLE]

    def _plan_leg(self, goal):
        """Compute the route for the current leg towards ``goal``."""
        start = (self.x, self.y)
        self.special_case = self._planner.is_special_case(
            grid.snap_to_center(*start), goal)
        self.path = self._planner.plan(start, goal,
                                       self._occupied_positions())

    def _advance(self, budget):
        """Move along the planned path using up to ``budget`` units.

        Movement is horizontal first, then vertical, so every turn is a
        right-angle turn.

        Args:
            budget: Remaining movement units for this tick.

        Returns:
            tuple: ``(remaining_budget, arrived)`` where ``arrived`` is
            True when the leg has no waypoints left.
        """
        order = self.orders[0]
        while self.path and budget > 0:
            target_x, target_y = self.path[0]
            d_x = target_x - self.x
            d_y = target_y - self.y
            if d_x == 0 and d_y == 0:
                self.path.pop(0)
                continue
            moved = 0
            if d_x:
                step = min(budget, abs(d_x))
                self.x += step if d_x > 0 else -step
                moved += step
                budget -= step
            if d_y and budget > 0:
                step = min(budget, abs(d_y))
                self.y += step if d_y > 0 else -step
                moved += step
                budget -= step
            self.distance_travelled += moved
            order.add_distance(moved)
            if (self.x, self.y) == (target_x, target_y):
                self.path.pop(0)
        return budget, not self.path

    def _complete_order(self, order):
        """Finish the active order, credit funds and return to idle."""
        order.complete(_current_tick())
        if order in self.orders:
            self.orders.remove(order)
        self.path = []
        self.special_case = False
        self._set_state(STATE_IDLE)
        self._log(EVENT_DELIVERED, order.id)
        funds = int(globalvar.get_value("funds", 0))
        globalvar.set_value("funds",
                            funds + int(config.CONFIG["order_fee"]))
