"""System initialization, fund management, rider recruitment and tick loop."""

import json
import logging
import os
from typing import Any, Dict, List, Optional

import globalvar
from rider import IDLE, Rider

logger = logging.getLogger("dispatch.system")

DEFAULT_PARAMETERS: Dict[str, int] = {
    "initial_funds": 1000,
    "recruit_min_funds": 300,
    "recruit_cost": 500,
}

DEFAULT_STATE_PATH = "dispatch_state.json"
DEFAULT_CONFIG_PATH = "config.json"


def init_system() -> "SystemManager":
    """Initialize global variables and return a ready-to-use system manager.

    Sets funds to 1000, an empty rider list, rider ID counter 0, the running
    flag to True and simulated time to 0.

    Returns:
        A new ``SystemManager`` bound to the initialized global state.
    """
    globalvar._init()
    globalvar.set_value("funds", DEFAULT_PARAMETERS["initial_funds"])
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("tick", 0)
    globalvar.set_value("orders", [])
    logger.info("System initialized with funds %d", DEFAULT_PARAMETERS["initial_funds"])
    return SystemManager()


def load_parameters(path: str) -> Dict[str, int]:
    """Load system parameters from a JSON configuration file.

    The file may contain a top-level ``"parameters"`` object or be a flat
    object. Unknown keys are ignored. A missing or broken file yields an empty
    dictionary so that defaults remain in effect.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        Dictionary of recognized parameter overrides.
    """
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read configuration %s: %s", path, exc)
        return {}
    params = data.get("parameters", data) if isinstance(data, dict) else {}
    if not isinstance(params, dict):
        return {}
    return {key: value for key, value in params.items() if key in DEFAULT_PARAMETERS}


class SystemManager:
    """Core manager for funds, riders, simulated time and system state."""

    def __init__(self, params: Optional[Dict[str, Any]] = None) -> None:
        """Create the manager and optionally apply parameter overrides.

        Args:
            params: Optional parameter overrides.
        """
        self.params: Dict[str, int] = dict(DEFAULT_PARAMETERS)
        if params:
            self.apply_parameters(params)

    # ---------------------------------------------------------------- properties
    @property
    def funds(self) -> int:
        """Current system funds (may be negative)."""
        return globalvar.get_value("funds", 0)

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def riders(self) -> List[Rider]:
        """List of all riders currently managed by the system."""
        return globalvar.get_value("riders", [])

    @property
    def tick(self) -> int:
        """Current simulated time."""
        return globalvar.get_value("tick", 0)

    @property
    def running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("running", True))

    # ------------------------------------------------------------- configuration
    def apply_parameters(self, params: Dict[str, Any]) -> None:
        """Apply configuration overrides after validating them as integers.

        Args:
            params: Mapping of parameter name to value.
        """
        for key in DEFAULT_PARAMETERS:
            if key not in params:
                continue
            try:
                self.params[key] = int(params[key])
            except (TypeError, ValueError):
                logger.warning("Ignoring invalid value for %s: %r", key, params[key])
        if "initial_funds" in params:
            self.funds = self.params["initial_funds"]

    # -------------------------------------------------------------------- riders
    def idle_count(self) -> int:
        """Return the number of riders in the idle state."""
        return sum(1 for rider in self.riders if rider.state == IDLE)

    def create_rider(self) -> Rider:
        """Create a new rider with an auto-incremented ID and add it to the list.

        Returns:
            The newly created rider.
        """
        counter = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter)
        self.riders.append(rider)
        logger.info("Rider #%d recruited", counter)
        return rider

    def try_recruit(self, pending_count: int) -> Optional[Rider]:
        """Recruit a rider when funds allow and demand exceeds idle capacity.

        Trigger: funds >= recruit_min_funds and pending orders > idle riders.
        Cost: recruit_cost is deducted from funds.

        Args:
            pending_count: Number of orders waiting for a rider.

        Returns:
            The new rider, or None if no recruitment happened.
        """
        if self.funds < self.params["recruit_min_funds"]:
            return None
        if pending_count <= self.idle_count():
            return None
        self.funds = self.funds - self.params["recruit_cost"]
        return self.create_rider()

    # ---------------------------------------------------------------- simulation
    def tick(self) -> int:
        """Advance simulated time by one unit and move every rider.

        Returns:
            The new simulated time.
        """
        new_tick = globalvar.get_value("tick", 0) + 1
        globalvar.set_value("tick", new_tick)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # pragma: no cover - defensive recovery path
                logger.exception("Error moving rider #%d; recovering", rider.rider_id)
                rider.recover()
        return new_tick

    def run_ticks(self, count: int) -> int:
        """Advance the simulation by ``count`` ticks.

        Args:
            count: Number of ticks to run (must be >= 0).

        Returns:
            The simulated time after the last tick.
        """
        for _ in range(max(0, count)):
            self.tick()
        return self.tick

    def stop(self) -> None:
        """Signal the main loop to stop."""
        globalvar.set_value("running", False)
        logger.info("System stop requested")

    def check_consistency(self) -> List[str]:
        """Check internal consistency of riders and orders.

        Returns:
            A list of human-readable problem descriptions (empty if healthy).
        """
        issues: List[str] = []
        seen_ids = set()
        if not isinstance(self.funds, int):
            issues.append("System funds is not an integer")
        for rider in self.riders:
            if rider.rider_id in seen_ids:
                issues.append(f"Duplicate rider id #{rider.rider_id}")
            seen_ids.add(rider.rider_id)
            active = rider.active_orders()
            if rider.state == IDLE and any(o.status != "assigned" for o in active):
                issues.append(f"Rider #{rider.rider_id} is idle but has order(s) in progress")
            if rider.state != IDLE and not active:
                issues.append(f"Rider #{rider.rider_id} is busy without active orders")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(
                        f"Order #{order.id} is listed by rider #{rider.rider_id} "
                        f"but assigned to #{order.rider_id}")
        return issues

    # ------------------------------------------------------------- persistence
    def save_state(self, path: str = DEFAULT_STATE_PATH) -> str:
        """Write parameters, funds, riders and order history to a JSON file.

        Args:
            path: Destination file path.

        Returns:
            The path that was written.
        """
        data = {
            "parameters": dict(self.params),
            "funds": self.funds,
            "tick": self.tick,
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in globalvar.get_value("orders", [])],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State saved to %s", path)
        return path
