"""System initialisation, funds, rider management and simulation clock."""

import json
import logging
from typing import Any, Dict, List, Optional

import globalvar
from rider import STATE_IDLE, STATE_PICKING_UP, STATE_DELIVERING, Rider

logger = logging.getLogger(__name__)

DEFAULT_CONFIG: Dict[str, Any] = {
    "initial_funds": 1000,
    "recruitment_cost": 500,
    "min_funds_for_recruitment": 300,
    "rider_speed": 10,
}


class SystemManager:
    """Core manager for funds, riders, clock and system state.

    All mutable state is kept in the ``globalvar`` store.
    """

    def __init__(self, recruitment_cost: int = 500,
                 min_funds_for_recruitment: int = 300,
                 rider_speed: int = 10) -> None:
        """Create the manager on top of already-initialised global state.

        Args:
            recruitment_cost: Funds deducted per recruited rider.
            min_funds_for_recruitment: Minimum funds needed to recruit.
            rider_speed: Speed assigned to newly recruited riders.
        """
        self.recruitment_cost = recruitment_cost
        self.min_funds_for_recruitment = min_funds_for_recruitment
        self.rider_speed = rider_speed

    # ---------------------------------------------------------- global state
    @property
    def funds(self) -> int:
        """Current system fund balance (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def riders(self) -> List[Rider]:
        """Dynamic list of all riders."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    @property
    def rider_id_counter(self) -> int:
        """Last issued rider ID."""
        return int(globalvar.get_value("rider_id_counter", 0))

    @rider_id_counter.setter
    def rider_id_counter(self, value: int) -> None:
        globalvar.set_value("rider_id_counter", int(value))

    @property
    def is_running(self) -> bool:
        """Main loop control flag."""
        return bool(globalvar.get_value("is_running", True))

    @is_running.setter
    def is_running(self, value: bool) -> None:
        globalvar.set_value("is_running", bool(value))

    @property
    def current_tick(self) -> int:
        """Current simulated time."""
        return int(globalvar.get_value("current_tick", 0))

    @current_tick.setter
    def current_tick(self, value: int) -> None:
        globalvar.set_value("current_tick", int(value))

    # ------------------------------------------------------------ riders
    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with the given ID, or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def idle_riders(self) -> List[Rider]:
        """Return riders in the idle state."""
        return [r for r in self.riders if r.state == STATE_IDLE]

    def should_recruit(self, pending_count: int) -> bool:
        """Return True if a new rider should be recruited.

        Recruitment requires funds >= the minimum and more pending orders than
        idle riders.
        """
        return (self.funds >= self.min_funds_for_recruitment
                and pending_count > len(self.idle_riders()))

    def recruit_rider(self) -> Rider:
        """Create a new rider, deduct the recruitment cost and register it."""
        self.rider_id_counter = self.rider_id_counter + 1
        rider = Rider(self.rider_id_counter, speed=self.rider_speed)
        self.riders.append(rider)
        self.funds = self.funds - self.recruitment_cost
        logger.info("Recruited rider %s (funds now %s)", rider.rider_id, self.funds)
        return rider

    def try_recruit(self, pending_count: int) -> Optional[Rider]:
        """Recruit a rider if the recruitment rule is satisfied.

        Args:
            pending_count: Number of orders waiting for a rider.

        Returns:
            The new Rider, or None if no recruitment happened.
        """
        if self.should_recruit(pending_count):
            return self.recruit_rider()
        return None

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider that has no active orders.

        Args:
            rider_id: ID of the rider to remove.

        Returns:
            True if the rider was removed.
        """
        rider = self.get_rider(rider_id)
        if rider is None or rider.state != STATE_IDLE or rider.active_order_count():
            return False
        self.riders.remove(rider)
        logger.info("Removed rider %s", rider_id)
        return True

    # ------------------------------------------------------------ clock
    def tick(self, steps: int = 1) -> None:
        """Advance the simulation by ``steps`` ticks.

        A failure in one rider's movement is logged and does not stop the
        other riders (error recovery).
        """
        for _ in range(steps):
            self.current_tick = self.current_tick + 1
            for rider in list(self.riders):
                try:
                    rider.move()
                except Exception:  # pragma: no cover - defensive recovery
                    logger.exception("Rider %s failed to move; recovering",
                                     rider.rider_id)
                    rider.sync_state()

    # ------------------------------------------------------- consistency
    def check_consistency(self) -> List[str]:
        """Verify and repair system state consistency.

        Returns:
            A list of human-readable problems found (empty if consistent).
        """
        problems: List[str] = []
        seen = set()
        for rider in self.riders:
            if rider.rider_id in seen:
                problems.append(f"duplicate rider id {rider.rider_id}")
            seen.add(rider.rider_id)
            if rider.state not in (STATE_IDLE, STATE_PICKING_UP, STATE_DELIVERING):
                problems.append(f"rider {rider.rider_id} has invalid state {rider.state}")
                rider.state = STATE_IDLE
            before = rider.state
            rider.sync_state()
            if rider.state != before:
                problems.append(f"rider {rider.rider_id} state repaired")
        if self.riders:
            max_id = max(r.rider_id for r in self.riders)
            if self.rider_id_counter < max_id:
                problems.append("rider id counter behind existing riders; repaired")
                self.rider_id_counter = max_id
        for problem in problems:
            logger.warning("Consistency issue: %s", problem)
        return problems

    # ------------------------------------------------------- persistence
    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of funds and riders."""
        return {
            "funds": self.funds,
            "current_tick": self.current_tick,
            "rider_id_counter": self.rider_id_counter,
            "recruitment_cost": self.recruitment_cost,
            "min_funds_for_recruitment": self.min_funds_for_recruitment,
            "riders": [r.to_dict() for r in self.riders],
        }

    def shutdown(self) -> None:
        """Stop the main loop."""
        self.is_running = False


def load_config(path: str) -> Dict[str, Any]:
    """Load system parameters from a JSON configuration file.

    Args:
        path: Path to the JSON file.

    Returns:
        A dictionary of parameters; empty if the file is unreadable.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Could not load config %s: %s", path, exc)
        return {}
    if not isinstance(data, dict):
        logger.error("Config %s must contain a JSON object", path)
        return {}
    return data


def init_system(config: Optional[Dict[str, Any]] = None) -> SystemManager:
    """Initialise global state and return the SystemManager.

    Args:
        config: Optional parameter overrides (see DEFAULT_CONFIG).

    Returns:
        A ready-to-use SystemManager.
    """
    params = dict(DEFAULT_CONFIG)
    if config:
        params.update(config)

    globalvar._init()
    globalvar.set_value("funds", int(params["initial_funds"]))
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("is_running", True)
    globalvar.set_value("current_tick", 0)

    logger.info("System initialised with funds %s", params["initial_funds"])
    return SystemManager(
        recruitment_cost=int(params["recruitment_cost"]),
        min_funds_for_recruitment=int(params["min_funds_for_recruitment"]),
        rider_speed=int(params["rider_speed"]),
    )
