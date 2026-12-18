"""Rider model: state machine, street-grid movement and delivery logging.

Rider states (``state``):
    0 = idle            (no active orders)
    1 = picking up      (heading to the restaurant of the current order)
    2 = delivering      (heading to the customer of the current order)

Orders are processed in first-in, first-out order. Assigning a new order to a
busy rider appends it to ``orders``; the rider serves it after the current
order is delivered. Riders move along streets only, one ``speed`` budget per
tick.
"""

import logging
from typing import Any, Dict, List, Optional, Set, Tuple

try:
    from . import globalvar
    from .order_model import STATUS_ASSIGNED, STATUS_COMPLETED, STATUS_CREATED
    from .path_planner import PathPlanner
except ImportError:  # executed as a top-level module (src/ on sys.path)
    import globalvar
    from order_model import STATUS_ASSIGNED, STATUS_COMPLETED, STATUS_CREATED
    from path_planner import PathPlanner

logger = logging.getLogger(__name__)

Point = Tuple[int, int]

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

START_X = 400
START_Y = 400
DEFAULT_SPEED = 20


def _current_tick() -> int:
    """Return the current simulated tick stored in the global variables."""
    return int(globalvar.get_value("tick", 0))


class _OrderList(list):
    """List of a rider's orders that notifies the rider when an order is appended.

    Appending an order is how an order is assigned to a rider, so the rider
    registers the acceptance (log entry and state change) immediately.
    """

    def __init__(self, owner: "Rider") -> None:
        super().__init__()
        self._owner = owner

    def append(self, item: Any) -> None:
        """Append an order and let the owning rider register it."""
        super().append(item)
        self._owner.sync_orders()


class Rider:
    """A delivery rider who moves along the street grid.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current coordinates (integers in 0-800).
        speed: Movement budget in units per tick.
        state: Current status, one of STATE_IDLE, STATE_PICKING_UP,
            STATE_DELIVERING.
        orders: Every order ever assigned to this rider, including completed
            ones kept as delivery history.
        special_case: True while following an aligned (straight) route.
        log: Chronological list of event dictionaries. Each entry has the keys
            "event", "order_id", "time", "x", "y", "state" and "rider_id".
    """

    def __init__(self, rider_id: int, speed: int = DEFAULT_SPEED) -> None:
        """Create a rider at the default start position (400, 400).

        Args:
            rider_id: Unique identifier of the rider.
            speed: Movement speed in units per tick.
        """
        self.rider_id = int(rider_id)
        self.x = START_X
        self.y = START_Y
        self.speed = int(speed)
        self.state = STATE_IDLE
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self.path: List[Point] = []
        self._path_target: Optional[Point] = None
        self._accepted_ids: Set[int] = set()
        self.orders: _OrderList = _OrderList(self)
        self._record("spawn", None)

    @property
    def position(self) -> Point:
        """Current ``(x, y)`` position."""
        return (self.x, self.y)

    def active_orders(self) -> List[Any]:
        """Return orders that have not been completed yet, in service order."""
        return [order for order in self.orders if order.status != STATUS_COMPLETED]

    def current_order(self) -> Optional[Any]:
        """Return the order currently being served, or None if idle."""
        active = self.active_orders()
        return active[0] if active else None

    def sync_orders(self) -> None:
        """Register newly appended orders and refresh the rider state.

        Each new order produces an "accepted_order" log entry once, and the
        state is updated (idle -> picking up when an order is accepted).
        """
        for order in list(self.orders):
            if order.id in self._accepted_ids or order.status == STATUS_COMPLETED:
                continue
            self._accepted_ids.add(order.id)
            self._record("accepted_order", order.id)
        self._update_state()

    def move(self) -> None:
        """Advance this rider by one tick.

        The rider spends up to ``speed`` units moving along street segments
        towards the target of its current order (restaurant while picking up,
        customer while delivering). Reaching the target triggers the state
        transition and log entry for that event. Arrival ends the tick.
        """
        self.sync_orders()
        order = self.current_order()
        if order is None:
            self.path = []
            self._path_target = None
            return

        budget = self.speed
        while True:
            position = self.position
            target = self._target_for(order)
            if position == target:
                self._arrive(order)
                return
            if budget <= 0:
                return
            if not self.path or self._path_target != target:
                self.special_case = PathPlanner.is_special_case(position, target)
                self.path = PathPlanner.find_path(
                    position, target, self._occupied_nodes()
                )[1:]
                self._path_target = target
            next_node = self.path[0]
            distance = PathPlanner.manhattan(position, next_node)
            if distance <= budget:
                self.x, self.y = next_node
                self.path.pop(0)
                budget -= distance
            else:
                self._step_towards(next_node, budget)
                return

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "state_name": STATE_NAMES.get(self.state, "unknown"),
            "special_case": self.special_case,
            "order_ids": [order.id for order in self.orders],
            "log": list(self.log),
        }

    def _is_pickup(self, order: Any) -> bool:
        """Return True when the rider's next destination is the restaurant."""
        return order.status in (STATUS_CREATED, STATUS_ASSIGNED)

    def _target_for(self, order: Any) -> Point:
        """Return the destination point for the given order's current leg."""
        return order.res_pos if self._is_pickup(order) else order.cus_pos

    def _update_state(self) -> None:
        """Derive the rider state from the order currently being served."""
        order = self.current_order()
        if order is None:
            self.state = STATE_IDLE
            self.special_case = False
        elif self._is_pickup(order):
            self.state = STATE_PICKING_UP
        else:
            self.state = STATE_DELIVERING

    def _arrive(self, order: Any) -> None:
        """Handle arrival at the restaurant or at the customer.

        Arriving at the restaurant moves the rider to the delivering state.
        Arriving at the customer completes the order and either moves the
        rider to picking up (next order queued) or to idle.
        """
        tick = _current_tick()
        if self._is_pickup(order):
            order.mark_picked_up(tick)
            self._record("arrived_at_merchant", order.id)
        else:
            order.complete(tick)
            self._record("delivered_to_customer", order.id)
        self.path = []
        self._path_target = None
        self.special_case = False
        self._update_state()

    def _step_towards(self, node: Point, amount: int) -> None:
        """Move ``amount`` units along the single axis that separates us from ``node``."""
        dx = node[0] - self.x
        dy = node[1] - self.y
        if dx != 0:
            self.x += amount if dx > 0 else -amount
        else:
            self.y += amount if dy > 0 else -amount

    def _occupied_nodes(self) -> Set[Point]:
        """Return nodes occupied by other busy riders, used to avoid conflicts."""
        occupied: Set[Point] = set()
        for other in globalvar.get_value("riders", []) or []:
            if other is self or other.state == STATE_IDLE:
                continue
            if PathPlanner.is_node(other.position):
                occupied.add(other.position)
        return occupied

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change entry to the rider log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "time": _current_tick(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
            "rider_id": self.rider_id,
        }
        self.log.append(entry)
        logger.info(
            "rider %d tick %d event=%s order=%s pos=(%d,%d)",
            self.rider_id,
            entry["time"],
            event,
            order_id,
            self.x,
            self.y,
        )

    def __repr__(self) -> str:
        return f"Rider(id={self.rider_id}, pos=({self.x},{self.y}), state={self.state})"
