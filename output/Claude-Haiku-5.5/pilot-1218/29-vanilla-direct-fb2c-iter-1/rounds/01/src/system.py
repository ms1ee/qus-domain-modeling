"""System state management: funds, recruitment, dispatch and ticks."""

import json
import logging
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple

import globalvar
from order import OrderManager
from rider import STATE_IDLE, Rider

if TYPE_CHECKING:
    from order_model import Order

logger = logging.getLogger(__name__)

START_FUNDS = 1000
RECRUIT_COST = 300
RECRUIT_MIN_FUNDS = 300
RIDER_SPEED = 10

# Mapping from JSON configuration keys to global parameter names.
CONFIG_TO_PARAM = {
    "start_funds": "funds",
    "recruit_cost": "recruit_cost",
    "recruit_min_funds": "recruit_min_funds",
    "rider_speed": "rider_speed",
}


def init_system(overrides: Optional[Dict[str, int]] = None) -> None:
    """Reset the global state and set initial system parameters.

    Args:
        overrides: Optional mapping of global parameter names
            ("funds", "recruit_cost", "recruit_min_funds", "rider_speed")
            to replacement values.
    """
    globalvar._init()
    params: Dict[str, Any] = {
        "funds": START_FUNDS,
        "recruit_cost": RECRUIT_COST,
        "recruit_min_funds": RECRUIT_MIN_FUNDS,
        "rider_speed": RIDER_SPEED,
    }
    if overrides:
        for key, value in overrides.items():
            if key in params:
                params[key] = value
            else:
                logger.warning("Ignoring unknown parameter %r", key)
    for key, value in params.items():
        globalvar.set_value(key, value)
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("time", 0)
    globalvar.set_value("pending_orders", [])
    globalvar.set_value("orders", [])


def load_config(path: str) -> Dict[str, int]:
    """Load system parameter overrides from a JSON configuration file.

    Args:
        path: Path to a JSON object, e.g. ``{"rider_speed": 12}``.

    Returns:
        Overrides suitable for :func:`init_system`.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the JSON is malformed or values are invalid.
    """
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("configuration root must be a JSON object")
    overrides: Dict[str, int] = {}
    for cfg_key, param in CONFIG_TO_PARAM.items():
        if cfg_key not in data:
            continue
        value = data[cfg_key]
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"'{cfg_key}' must be an integer")
        if cfg_key == "rider_speed" and value < 1:
            raise ValueError("'rider_speed' must be at least 1")
        if cfg_key != "start_funds" and value < 0:
            raise ValueError(f"'{cfg_key}' must not be negative")
        overrides[param] = value
    return overrides


class SystemManager:
    """Coordinates funds, riders, orders and the simulation clock."""

    def __init__(self, overrides: Optional[Dict[str, int]] = None) -> None:
        """Initialise the global system state.

        Args:
            overrides: Optional configuration overrides.
        """
        init_system(overrides)

    @property
    def funds(self) -> int:
        """Current system funds."""
        return globalvar.get_value("funds", 0)

    @property
    def riders(self) -> List[Rider]:
        """The live rider list."""
        return globalvar.get_value("riders", [])

    @property
    def time(self) -> int:
        """Current simulation tick."""
        return globalvar.get_value("time", 0)

    @property
    def running(self) -> bool:
        """Whether the main loop should continue."""
        return bool(globalvar.get_value("running", False))

    def stop(self) -> None:
        """Signal the main loop to exit."""
        globalvar.set_value("running", False)

    def idle_rider_count(self) -> int:
        """Return the number of riders that are idle and unassigned."""
        return sum(1 for rider in self.riders if rider.is_idle)

    def create_rider(self) -> Rider:
        """Create a new rider with an auto-incremented id.

        Returns:
            The newly created Rider (already appended to the rider list).
        """
        counter = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter)
        self.riders.append(rider)
        logger.info("Recruited rider %s", counter)
        return rider

    def _recruit_if_needed(self, pending_count: int) -> Optional[Rider]:
        """Recruit a rider when funds allow and demand exceeds idle riders.

        Args:
            pending_count: Number of orders waiting for a rider.

        Returns:
            The new Rider, or None if no recruitment happened.
        """
        min_funds = globalvar.get_value("recruit_min_funds", RECRUIT_MIN_FUNDS)
        cost = globalvar.get_value("recruit_cost", RECRUIT_COST)
        if self.funds >= min_funds and pending_count > self.idle_rider_count():
            globalvar.set_value("funds", self.funds - cost)
            return self.create_rider()
        return None

    def dispatch_pending(self) -> Tuple[List[Tuple["Order", Rider]],
                                        List[Rider]]:
        """Assign pending orders to riders, recruiting when required.

        Returns:
            A tuple ``(assigned, recruited)`` where ``assigned`` is a list of
            ``(order, rider)`` pairs and ``recruited`` lists new riders.
        """
        manager = OrderManager()
        assigned: List[Tuple["Order", Rider]] = []
        recruited: List[Rider] = []
        for order in manager.pending_orders():
            new_rider = self._recruit_if_needed(manager.pending_count())
            if new_rider is not None:
                recruited.append(new_rider)
            rider = manager.assign_order(order)
            if rider is None:
                break
            assigned.append((order, rider))
        return assigned, recruited

    def tick(self) -> Tuple[List[Tuple["Order", Rider]], List[Rider]]:
        """Advance the simulation by one unit of time.

        Pending orders are dispatched first, then every rider moves.

        Returns:
            The ``(assigned, recruited)`` result of the dispatch step.
        """
        globalvar.set_value("time", self.time + 1)
        assigned, recruited = self.dispatch_pending()
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # pragma: no cover - defensive recovery
                logger.exception("Rider %s failed to move; resetting",
                                 rider.rider_id)
                rider.state = STATE_IDLE
        return assigned, recruited

    def check_consistency(self) -> List[str]:
        """Check internal invariants and report any problems.

        Returns:
            A list of human-readable problem descriptions (empty when OK).
        """
        problems: List[str] = []
        if not isinstance(self.funds, int):
            problems.append("funds is not an integer")
        seen_ids = set()
        for rider in self.riders:
            if rider.rider_id in seen_ids:
                problems.append(f"duplicate rider id {rider.rider_id}")
            seen_ids.add(rider.rider_id)
            if rider.state != STATE_IDLE and not rider.orders:
                problems.append(
                    f"rider {rider.rider_id} is busy without orders")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    problems.append(
                        f"order {order.id} not bound to rider "
                        f"{rider.rider_id}")
                if order.status == "completed":
                    problems.append(
                        f"completed order {order.id} still on rider "
                        f"{rider.rider_id}")
        for order in globalvar.get_value("pending_orders", []):
            if order.rider_id is not None:
                problems.append(f"pending order {order.id} has a rider")
        return problems

    def save_state(self, path: str) -> None:
        """Persist parameters, riders and order history as JSON.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        data: Dict[str, Any] = {
            "time": self.time,
            "funds": self.funds,
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict()
                       for order in globalvar.get_value("orders", [])],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State saved to %s", path)
