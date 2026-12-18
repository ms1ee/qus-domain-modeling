"""System initialization, funds management, rider recruitment and persistence."""

import json
import logging
import os
from typing import Any, Dict, List

import globalvar
from rider import STATE_IDLE, STATE_PICKING_UP, Rider

logger = logging.getLogger(__name__)

INITIAL_FUNDS = 1000
RECRUIT_FUND_THRESHOLD = 300
RECRUIT_COST = 500
GRID_DIMENSION = 8
CELL_SIZE = 100
MAP_SIZE = 800

DEFAULT_CONFIG: Dict[str, int] = {
    "initial_funds": INITIAL_FUNDS,
    "recruit_fund_threshold": RECRUIT_FUND_THRESHOLD,
    "recruit_cost": RECRUIT_COST,
}


def init_system() -> None:
    """Initialize all global variables to their startup values.

    Sets funds to 1000, an empty rider list, rider ID counter to 0, the
    running flag to True, the simulation clock to tick 0, and empty order
    histories.
    """
    globalvar._init()
    globalvar.set_value("funds", INITIAL_FUNDS)
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("current_tick", 0)
    globalvar.set_value("grid_dimension", GRID_DIMENSION)
    globalvar.set_value("cell_size", CELL_SIZE)
    globalvar.set_value("map_size", MAP_SIZE)
    globalvar.set_value("orders", [])
    globalvar.set_value("pending_orders", [])
    globalvar.set_value("config", dict(DEFAULT_CONFIG))
    logger.info("System initialized with funds=%d", INITIAL_FUNDS)


def apply_config(config: Dict[str, Any]) -> None:
    """Apply validated configuration values to the running system.

    Args:
        config: Mapping of configuration keys (see DEFAULT_CONFIG) to values.

    Raises:
        ValueError: If a value is not a non-negative integer.
    """
    current = dict(globalvar.get_value("config", DEFAULT_CONFIG))
    for key in DEFAULT_CONFIG:
        if key not in config:
            continue
        value = config[key]
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"Config '{key}' must be a non-negative integer.")
        current[key] = value
    globalvar.set_value("config", current)
    if "initial_funds" in config:
        globalvar.set_value("funds", current["initial_funds"])


def load_config(path: str) -> Dict[str, Any]:
    """Load system parameters from a JSON configuration file.

    Accepts either a flat object or a saved-state file with a "config" key.
    A missing file yields an empty dict so defaults remain in effect.

    Args:
        path: Path to the JSON file.

    Returns:
        Dict of recognized configuration keys.

    Raises:
        ValueError: If the JSON structure is invalid.
        OSError: If the file cannot be read.
    """
    if not os.path.exists(path):
        logger.warning("Config file %s not found; using defaults.", path)
        return {}
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("Configuration file must contain a JSON object.")
    section = data.get("config", data)
    if not isinstance(section, dict):
        raise ValueError("'config' section must be a JSON object.")
    return {key: section[key] for key in DEFAULT_CONFIG if key in section}


def save_state(path: str) -> None:
    """Save funds, configuration, riders and order history as JSON.

    The file is written to a temporary name first and then renamed, so a
    failure during writing does not corrupt an existing file.

    Args:
        path: Destination file path.
    """
    data = {
        "funds": globalvar.get_value("funds", 0),
        "config": globalvar.get_value("config", DEFAULT_CONFIG),
        "riders": [r.to_dict() for r in globalvar.get_value("riders", [])],
        "orders": [o.to_dict() for o in globalvar.get_value("orders", [])],
    }
    tmp_path = f"{path}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    os.replace(tmp_path, path)
    logger.info("State saved to %s", path)


class SystemManager:
    """Manages funds, the rider list, recruitment and the running state."""

    def __init__(self) -> None:
        """Attach to the global state, initializing it if necessary."""
        if globalvar.get_value("riders") is None:
            init_system()

    # ------------------------------------------------------------------
    # Properties
    # ------------------------------------------------------------------
    @property
    def config(self) -> Dict[str, int]:
        """Current configuration parameters."""
        return globalvar.get_value("config", DEFAULT_CONFIG)

    @property
    def funds(self) -> int:
        """Current system fund balance (may be negative)."""
        return globalvar.get_value("funds", 0)

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def riders(self) -> List[Rider]:
        """Live list of riders."""
        return globalvar.get_value("riders", [])

    @property
    def running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("running", False))

    @running.setter
    def running(self, value: bool) -> None:
        globalvar.set_value("running", bool(value))

    # ------------------------------------------------------------------
    # Funds and riders
    # ------------------------------------------------------------------
    def add_funds(self, amount: int) -> None:
        """Add ``amount`` (possibly negative) to the fund balance."""
        self.funds = self.funds + int(amount)

    def idle_riders(self) -> List[Rider]:
        """Return all riders in the idle state."""
        return [r for r in self.riders if r.state == STATE_IDLE]

    def _next_rider_id(self) -> int:
        """Increment and return the rider ID counter."""
        counter = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        return counter

    def create_rider(self) -> Rider:
        """Recruit a new rider, deducting the recruitment cost.

        Returns:
            The newly created idle rider.
        """
        rider = Rider(self._next_rider_id())
        self.riders.append(rider)
        self.funds = self.funds - self.config["recruit_cost"]
        logger.info("Recruited rider %d; funds now %d", rider.rider_id, self.funds)
        return rider

    def maybe_recruit(self, pending_count: int) -> List[Rider]:
        """Recruit riders while funds allow and orders outnumber idle riders.

        Trigger: funds >= recruit threshold AND pending orders > idle riders.

        Args:
            pending_count: Number of orders waiting for a rider.

        Returns:
            List of riders recruited during this call (possibly empty).
        """
        recruited: List[Rider] = []
        threshold = self.config["recruit_fund_threshold"]
        while self.funds >= threshold and pending_count > len(self.idle_riders()):
            recruited.append(self.create_rider())
        return recruited

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider that has no active orders.

        Args:
            rider_id: ID of the rider to remove.

        Returns:
            True if the rider was removed, False otherwise.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                if rider.state != STATE_IDLE or rider.active_orders():
                    return False
                self.riders.remove(rider)
                return True
        return False

    def stop(self) -> None:
        """Request that the main loop terminate."""
        self.running = False

    def check_consistency(self) -> List[str]:
        """Verify and repair internal state consistency.

        Returns:
            Human-readable descriptions of issues found and repaired.
        """
        issues: List[str] = []
        ids = [r.rider_id for r in self.riders]
        if len(ids) != len(set(ids)):
            issues.append("duplicate rider IDs detected")
        counter = globalvar.get_value("rider_id_counter", 0)
        if ids and max(ids) > counter:
            issues.append("rider ID counter was behind; corrected")
            globalvar.set_value("rider_id_counter", max(ids))
        for rider in self.riders:
            active = rider.active_orders()
            if not active and rider.state != STATE_IDLE:
                issues.append(f"rider {rider.rider_id} had no orders; reset to idle")
                rider.state = STATE_IDLE
                rider.special_case = False
            elif active and rider.state == STATE_IDLE:
                issues.append(f"rider {rider.rider_id} had orders while idle; resumed")
                rider.state = STATE_PICKING_UP
                active[0].status = "picking_up"
        for issue in issues:
            logger.warning("Consistency: %s", issue)
        return issues
