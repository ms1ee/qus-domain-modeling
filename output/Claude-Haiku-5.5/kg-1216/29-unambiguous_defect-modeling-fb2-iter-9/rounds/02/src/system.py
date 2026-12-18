"""System resource management: funds, rider roster, clock and persistence."""

import json
import logging
import os
from typing import Any, Dict, List, Optional

import globalvar
from config import load_config
from rider import Rider

logger = logging.getLogger("dispatch")


class SystemManager:
    """Manages funds, the rider roster, the simulated clock and saving.

    Runtime values are kept in the global variable store so that all modules
    share the same state.
    """

    def __init__(self, config: Dict[str, Any]) -> None:
        """Create a manager bound to the given configuration.

        Args:
            config: Parameters as returned by ``config.load_config``.
        """
        self.config = config

    # ----- global state accessors -------------------------------------
    @property
    def funds(self) -> int:
        """Current system fund balance (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def recruitment_cost(self) -> int:
        """Fixed cost deducted for each recruited rider."""
        return int(globalvar.get_value("recruitment_cost", self.config["recruitment_cost"]))

    @property
    def rider_id_counter(self) -> int:
        """Last rider identifier issued."""
        return int(globalvar.get_value("rider_id_counter", 0))

    @rider_id_counter.setter
    def rider_id_counter(self, value: int) -> None:
        globalvar.set_value("rider_id_counter", int(value))

    @property
    def current_tick(self) -> int:
        """Number of simulated ticks elapsed."""
        return int(globalvar.get_value("current_tick", 0))

    @current_tick.setter
    def current_tick(self, value: int) -> None:
        globalvar.set_value("current_tick", int(value))

    @property
    def is_running(self) -> bool:
        """True while the main loop should keep running."""
        return bool(globalvar.get_value("is_running", False))

    @is_running.setter
    def is_running(self, value: bool) -> None:
        globalvar.set_value("is_running", bool(value))

    @property
    def riders(self) -> List[Rider]:
        """The mutable rider roster."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    @property
    def max_riders(self) -> int:
        """Maximum number of riders the system will employ."""
        return int(self.config["max_riders"])

    @property
    def min_riders(self) -> int:
        """Minimum number of riders the system tries to keep employed."""
        return int(self.config["min_riders"])

    # ----- rider management -------------------------------------------
    def recruit_rider(self) -> Optional[Rider]:
        """Recruit a new rider if funds and capacity allow.

        Returns:
            The newly created Rider, or None if recruitment was not possible.
        """
        if len(self.riders) >= self.max_riders:
            logger.warning("Maximum rider capacity (%d) reached", self.max_riders)
            return None
        if self.funds < self.recruitment_cost:
            logger.warning("Insufficient funds to recruit a rider (%d)", self.funds)
            return None
        self.funds = self.funds - self.recruitment_cost
        self.rider_id_counter = self.rider_id_counter + 1
        rider = Rider(self.rider_id_counter)
        self.riders.append(rider)
        logger.info("Recruited rider #%d", rider.rider_id)
        return rider

    def auto_recruit(self) -> List[Rider]:
        """Recruit riders until the minimum headcount is reached or funds run out.

        Returns:
            List of riders recruited by this call.
        """
        created: List[Rider] = []
        while len(self.riders) < self.min_riders:
            rider = self.recruit_rider()
            if rider is None:
                break
            created.append(rider)
        return created

    def has_idle_rider(self) -> bool:
        """Return True if at least one rider is idle and free."""
        return any(rider.is_idle() for rider in self.riders)

    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Look up a rider by identifier."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def remove_rider(self, rider_id: int) -> bool:
        """Dismiss an idle rider from the roster.

        Args:
            rider_id: Identifier of the rider to remove.

        Returns:
            True if the rider was removed; False if missing or busy.
        """
        rider = self.get_rider(rider_id)
        if rider is None or not rider.is_idle():
            return False
        self.riders.remove(rider)
        logger.info("Dismissed rider #%d", rider_id)
        return True

    # ----- simulation control -----------------------------------------
    def tick(self) -> None:
        """Advance the simulation by one unit of time.

        Each rider moves once. A rider that raises an unexpected error is reset
        to idle so the rest of the system keeps running. Afterwards the clock
        advances and minimum staffing is enforced.
        """
        if not self.is_running:
            return
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # pragma: no cover - defensive recovery
                logger.exception("Error moving rider #%d; resetting state", rider.rider_id)
                rider.state = 0
                rider.special_case = False
        self.current_tick = self.current_tick + 1
        self.auto_recruit()

    def stop(self) -> None:
        """Request that the main loop terminate."""
        self.is_running = False

    # ----- persistence -------------------------------------------------
    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the whole system."""
        return {
            "funds": self.funds,
            "current_tick": self.current_tick,
            "rider_id_counter": self.rider_id_counter,
            "config": dict(self.config),
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in globalvar.get_value("orders", [])],
        }

    def save_state(self, path: Optional[str] = None) -> str:
        """Write the system state to a JSON file atomically.

        Args:
            path: Destination file. Defaults to the configured state file.

        Returns:
            The path that was written.

        Raises:
            OSError: If the file cannot be written.
        """
        path = path or self.config["state_file"]
        temp_path = path + ".tmp"
        with open(temp_path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
        os.replace(temp_path, path)
        logger.info("State saved to %s", path)
        return path


def init_system(config_path: Optional[str] = None) -> SystemManager:
    """Initialise global state and return the system manager.

    Sets system funds, an empty rider list, the rider id counter (0), the
    running flag (True) and the simulated clock (0), then recruits the
    minimum number of riders.

    Args:
        config_path: Optional path to a JSON configuration file.

    Returns:
        The initialised SystemManager.
    """
    globalvar._init()
    config = load_config(config_path)
    globalvar.set_value("funds", int(config["initial_funds"]))
    globalvar.set_value("recruitment_cost", int(config["recruitment_cost"]))
    globalvar.set_value("rider_speed", int(config["rider_speed"]))
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("is_running", True)
    globalvar.set_value("current_tick", 0)
    globalvar.set_value("riders", [])
    globalvar.set_value("orders", [])
    manager = SystemManager(config)
    manager.auto_recruit()
    return manager
