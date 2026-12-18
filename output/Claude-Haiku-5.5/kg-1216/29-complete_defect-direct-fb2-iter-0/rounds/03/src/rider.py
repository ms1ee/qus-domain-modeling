"""Rider model: state machine, movement and order handling."""

import logging

import globalvar
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.rider")

MAP_CENTER = 400
GRID_CELL = 100
# Map center converted with the PRD rule center = (grid // 100) * 100 + 50.
DEFAULT_SPAWN_POSITION = (
    (MAP_CENTER // GRID_CELL) * GRID_CELL + GRID_CELL // 2,
    (MAP_CENTER // GRID_CELL) * GRID_CELL + GRID_CELL // 2,
)  # (450, 450)
DEFAULT_SPEED = 10  # units per tick


class Rider:
    """A delivery rider that moves on the street grid.

    State values:
        0 = IDLE (available), 1 = PICKING_UP (en route to restaurant),
        2 = DELIVERING (en route to customer).

    Transitions:
        IDLE -> PICKING_UP when an order is assigned (event "accepted_order").
        PICKING_UP -> DELIVERING on reaching the restaurant
            (event "arrived_at_merchant").
        DELIVERING -> IDLE on delivery (event "delivered_to_customer").

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position (integers), spawned at the center of the
            map's middle grid cell.
        speed: Movement in units per tick.
        state: Current state enum (0-2).
        orders: Assigned orders; the first one is the active order.
        special_case: True when the current target lies directly above,
            below or beside the rider.
        log: List of dict entries recording status changes.
    """

    IDLE = 0
    PICKING_UP = 1
    DELIVERING = 2
    STATE_NAMES = {0: "idle", 1: "picking up", 2: "delivering"}

    def __init__(self, rider_id):
        """Create a rider at the spawn position with state idle.

        Args:
            rider_id: Unique integer identifier.
        """
        self.rider_id = rider_id
        self.x, self.y = DEFAULT_SPAWN_POSITION
        self.speed = DEFAULT_SPEED
        self.state = Rider.IDLE
        self.orders = []
        self.special_case = False
        self.log = []
        self._path = []
        self._path_target = None
        self._stall_ticks = 0
        self._record("spawn", None)
        logger.info("Rider %d spawned", rider_id)

    @property
    def position(self):
        """Return the current position as an (x, y) tuple."""
        return (self.x, self.y)

    def state_name(self):
        """Return a human-readable name for the current state."""
        return Rider.STATE_NAMES.get(self.state, "unknown")

    def move(self):
        """Advance the rider by one tick.

        Handles state transitions, movement toward the active target and the
        log entries produced by each transition.
        """
        if self.state == Rider.IDLE:
            if not self.orders:
                return
            self._accept_next_order()
        if not self.orders:
            # Defensive recovery: no order to serve while not idle.
            self.state = Rider.IDLE
            self._reset_path()
            return
        order = self.orders[0]
        target = order.res_pos if self.state == Rider.PICKING_UP else order.cus_pos
        if not self._advance_towards(target):
            return
        if self.state == Rider.PICKING_UP:
            self._arrive_at_merchant(order)
        else:
            self._deliver(order)

    def to_dict(self):
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "orders": [order.id for order in self.orders],
            "special_case": self.special_case,
            "log": self.log,
        }

    def _now(self):
        """Return the current simulated tick."""
        return globalvar.get_value("tick", 0)

    def _record(self, event, order_id):
        """Append a status-change entry to the rider log."""
        self.log.append({
            "event": event,
            "order_id": order_id,
            "tick": self._now(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
            "rider_id": self.rider_id,
        })

    def _accept_next_order(self):
        """Transition to PICKING_UP for the first queued order."""
        self.state = Rider.PICKING_UP
        order = self.orders[0]
        order.status = "picking_up"
        self._reset_path()
        self._record("accepted_order", order.id)

    def _arrive_at_merchant(self, order):
        """Handle arrival at the restaurant and switch to DELIVERING."""
        self.state = Rider.DELIVERING
        order.status = "delivering"
        self._reset_path()
        self._record("arrived_at_merchant", order.id)

    def _deliver(self, order):
        """Handle delivery completion and return to IDLE (or next order)."""
        order.complete(self._now())
        self.orders.pop(0)
        self._record("delivered_to_customer", order.id)
        self.state = Rider.IDLE
        self._reset_path()
        if self.orders:
            self._accept_next_order()

    def _reset_path(self):
        """Clear the planned route and stall counter."""
        self._path = []
        self._path_target = None
        self._stall_ticks = 0

    def _advance_towards(self, target):
        """Move along the planned route toward ``target`` for one tick.

        Returns:
            True if the rider is now located at ``target``.
        """
        here = self.position
        if here == target:
            self._reset_path()
            return True
        if self._path_target != target or not self._path:
            self._path = PathPlanner.plan(here, target)
            self._path_target = target
            self.special_case = here[0] == target[0] or here[1] == target[1]
        if self._is_blocked():
            self._stall_ticks += 1
            if self._stall_ticks <= globalvar.get_param("max_stall_ticks"):
                # Yield to the idle rider occupying the next waypoint.
                return False
            logger.info("Rider %d forcing progress after stall", self.rider_id)
        self._stall_ticks = 0
        self._walk(self.speed)
        return self.position == target

    def _is_blocked(self):
        """Return True if an idle rider sits on the next waypoint."""
        if not self._path:
            return False
        next_point = self._path[0]
        for other in globalvar.get_value("riders", []):
            if other is self:
                continue
            if other.position == next_point and other.state == Rider.IDLE:
                return True
        return False

    def _walk(self, budget):
        """Consume ``budget`` units of movement along the planned route."""
        while budget > 0 and self._path:
            nx, ny = self._path[0]
            dx = nx - self.x
            dy = ny - self.y
            dist = abs(dx) + abs(dy)
            if dist <= budget:
                self.x, self.y = nx, ny
                self._path.pop(0)
                budget -= dist
            else:
                if dx != 0:
                    step = min(budget, abs(dx))
                    self.x += step if dx > 0 else -step
                else:
                    step = min(budget, abs(dy))
                    self.y += step if dy > 0 else -step
                budget -= step
