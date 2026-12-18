"""Rider model: state machine, movement and event logging.

Rider states:
    0 = idle, 1 = picking up (en route to restaurant),
    2 = delivering (en route to customer).

Events recorded in ``rider.log`` (dict entries with key ``"event"`` and
``"order_id"``):
    "spawn", "accepted_order", "arrived_at_merchant", "delivered_to_customer"
"""

import logging
import random

from globalvar import get_value, set_value
from order_model import STATUS_COMPLETED, manhattan
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.rider")

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

MAX_WAIT_TICKS = 2          # Ticks a rider waits for a blocked node before forcing through.
MAX_LOG_ENTRIES = 500       # Memory bound for per-rider event history.
DEFAULT_SPEED_RANGE = (40, 60)
DEFAULT_DELIVERY_FEE = 30

_planner = PathPlanner()


class Rider:
    """A delivery rider moving along the street grid.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position (integers, lattice road node when stationary).
        speed: Movement speed in units per tick.
        state: Current state (0=idle, 1=picking up, 2=delivering).
        orders: Assigned orders; ``orders[0]`` is the current order when busy.
        special_case: Flag set for straight-line moves and conflict waits.
        path: Remaining road nodes to visit.
        log: Chronological list of status-change records.
    """

    def __init__(self, rider_id):
        """Create a rider at a random road node with a random speed.

        Args:
            rider_id: Unique integer identifier for the rider.
        """
        self.rider_id = rider_id
        self.x, self.y = random.choice(PathPlanner.cell_centers())
        low, high = get_value("speed_range", DEFAULT_SPEED_RANGE)
        self.speed = random.randint(int(low), int(high))
        self.state = IDLE
        self.orders = []
        self.special_case = False
        self.path = []
        self.wait_ticks = 0
        self.log = []
        self._log("spawn", None)

    @property
    def position(self):
        """Return the current position as ``(x, y)``."""
        return (self.x, self.y)

    @property
    def is_available(self):
        """True if the rider is idle and has no assigned orders."""
        return self.state == IDLE and not self.orders

    def move(self, occupied=None):
        """Advance the rider by one tick.

        Handles idle-to-picking-up transitions, movement along the planned
        path, arrival at the restaurant and delivery to the customer.

        Args:
            occupied: Optional set of ``(x, y)`` nodes currently occupied by
                other riders. The rider waits instead of entering them, up to
                ``MAX_WAIT_TICKS`` ticks, after which it proceeds to avoid
                deadlock.
        """
        occupied = occupied or set()
        now = get_value("time", 0)
        if self.state == IDLE:
            if not self.orders:
                return
            self._accept_next_order(now)
        self._advance(occupied, now)

    def _advance(self, occupied, now):
        """Consume this tick's movement budget along the path."""
        budget = self.speed
        while True:
            if self.state == IDLE:
                return
            if not self.path:
                self._on_path_complete(now)
                continue
            if budget <= 0:
                return
            target = self.path[0]
            if target in occupied and self.wait_ticks < MAX_WAIT_TICKS:
                self.wait_ticks += 1
                self.special_case = True
                return
            self.wait_ticks = 0
            budget = self._step_towards(target, budget)
            if (self.x, self.y) == target:
                self.path.pop(0)

    def _step_towards(self, target, budget):
        """Move along one axis toward ``target`` by up to ``budget`` units.

        Returns:
            Remaining movement budget for this tick.
        """
        dx = target[0] - self.x
        dy = target[1] - self.y
        if dx != 0:
            step = min(budget, abs(dx))
            self.x += step if dx > 0 else -step
        else:
            step = min(budget, abs(dy))
            self.y += step if dy > 0 else -step
        return budget - step

    def _accept_next_order(self, now):
        """Start the pickup for the order nearest to the rider (idle -> picking up)."""
        candidates = [o for o in self.orders if o.status != STATUS_COMPLETED]
        if not candidates:
            return
        nearest = min(candidates, key=lambda o: manhattan(self.position, o.restaurant))
        self.orders.remove(nearest)
        self.orders.insert(0, nearest)
        self.state = PICKING_UP
        self._log("accepted_order", nearest.id, now)
        self._set_path(nearest.restaurant)

    def _on_path_complete(self, now):
        """Handle arrival at the end of the current path."""
        if not self.orders:
            logger.warning("Rider %s busy without orders; resetting to idle.", self.rider_id)
            self.state = IDLE
            self.path = []
            return
        if self.state == PICKING_UP:
            order = self.orders[0]
            self.state = DELIVERING
            order.mark_picked_up(now)
            self._log("arrived_at_merchant", order.id, now)
            self._set_path(order.customer)
        elif self.state == DELIVERING:
            order = self.orders.pop(0)
            order.complete(now)
            self._log("delivered_to_customer", order.id, now)
            fee = get_value("delivery_fee", DEFAULT_DELIVERY_FEE)
            set_value("funds", get_value("funds", 0) + fee)
            self.state = IDLE
            self.path = []
            self.special_case = False
            self.wait_ticks = 0

    def _set_path(self, goal):
        """Plan a path from the current node to ``goal``."""
        self.path = _planner.plan(self.position, goal)
        self.wait_ticks = 0
        self.special_case = PathPlanner.is_special_case(self.position, goal)

    def _log(self, event, order_id, now=None):
        """Append a status-change record to the rider's log."""
        if now is None:
            now = get_value("time", 0)
        self.log.append({
            "event": event,
            "order_id": order_id,
            "time": now,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })
        if len(self.log) > MAX_LOG_ENTRIES:
            del self.log[:len(self.log) - MAX_LOG_ENTRIES]

    def to_dict(self):
        """Return a JSON-serializable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "state_name": STATE_NAMES[self.state],
            "order_ids": [o.id for o in self.orders],
            "special_case": self.special_case,
            "log": self.log[-50:],
        }

    def __repr__(self):
        return (f"Rider(id={self.rider_id}, pos=({self.x}, {self.y}), "
                f"state={STATE_NAMES[self.state]}, orders={len(self.orders)})")
