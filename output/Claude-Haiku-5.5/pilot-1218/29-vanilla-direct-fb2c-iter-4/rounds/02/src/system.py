"""System state management: funds, rider pool, clock and recruitment."""

import json
import logging
from typing import Any, Dict, List, Optional

from globalvar import _init, get_value, set_value
from path_planner import MAP_SIZE
from rider import IDLE, Rider

logger = logging.getLogger(__name__)

DEFAULT_PARAMS: Dict[str, int] = {
    "initial_funds": 1000,
    "recruit_cost": 300,
    "recruit_min_funds": 300,
}


class SystemManager:
    """Owns funds, the rider pool, the simulated clock and recruitment.

    All state is kept in the global variable store so that other modules
    can access it through ``globalvar``.
    """

    # ----- global-backed properties -------------------------------------
    @property
    def funds(self) -> int:
        """Current system funds (may be negative)."""
        return get_value("funds", 0)

    @funds.setter
    def funds(self, value: int) -> None:
        set_value("funds", int(value))

    @property
    def riders(self) -> List[Rider]:
        """The dynamic rider list."""
        return get_value("riders", [])

    @property
    def running(self) -> bool:
        """Whether the main loop should keep running."""
        return get_value("running", False)

    @running.setter
    def running(self, value: bool) -> None:
        set_value("running", bool(value))

    @property
    def tick(self) -> int:
        """Current simulated time."""
        return get_value("tick", 0)

    @property
    def params(self) -> Dict[str, int]:
        """System parameters (recruitment cost, thresholds, etc.)."""
        return get_value("params", DEFAULT_PARAMS)

    # ----- rider management ----------------------------------------------
    def create_rider(self) -> Rider:
        """Create a new rider with an auto-incremented ID.

        Returns:
            The newly created rider, already added to the rider list.
        """
        rider_id = get_value("rider_id_counter", 0) + 1
        set_value("rider_id_counter", rider_id)
        rider = Rider(rider_id)
        self.riders.append(rider)
        logger.info("Rider %d recruited", rider_id)
        return rider

    def remove_rider(self, rider_id: int) -> bool:
        """Remove a rider that has no assigned orders.

        Args:
            rider_id: Identifier of the rider to remove.

        Returns:
            True if the rider was removed, False if it does not exist.

        Raises:
            ValueError: If the rider still has orders.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                if rider.orders:
                    raise ValueError(
                        f"rider {rider_id} still has assigned orders")
                self.riders.remove(rider)
                return True
        return False

    def idle_rider_count(self) -> int:
        """Return the number of riders that are free for new orders."""
        return sum(1 for r in self.riders if r.is_idle)

    def maybe_recruit(self, pending_count: int) -> Optional[Rider]:
        """Recruit a rider when funds allow and demand exceeds idle riders.

        Args:
            pending_count: Number of orders waiting for a rider.

        Returns:
            The new rider, or ``None`` if no recruitment happened.
        """
        params = self.params
        if (self.funds >= params["recruit_min_funds"]
                and pending_count > self.idle_rider_count()):
            self.funds = self.funds - params["recruit_cost"]
            return self.create_rider()
        return None

    # ----- clock ----------------------------------------------------------
    def tick_once(self) -> None:
        """Advance the simulation by one tick and move every rider.

        Exceptions raised by a single rider are logged and that rider is
        reset to idle so the rest of the system keeps running.
        """
        set_value("tick", self.tick + 1)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - recover per rider
                logger.exception("Rider %d failed; resetting", rider.rider_id)
                rider.state = IDLE

    def run_ticks(self, count: int) -> None:
        """Advance the simulation by ``count`` ticks.

        Args:
            count: Number of ticks to run (non-negative).
        """
        for _ in range(max(count, 0)):
            self.tick_once()

    # ----- consistency ----------------------------------------------------
    def check_consistency(self) -> List[str]:
        """Check the rider pool and funds for inconsistencies.

        Returns:
            A list of human-readable issue descriptions (empty when healthy).
        """
        issues: List[str] = []
        seen = set()
        for rider in self.riders:
            if rider.rider_id in seen:
                issues.append(f"duplicate rider id {rider.rider_id}")
            seen.add(rider.rider_id)
            if rider.state == IDLE and rider.orders:
                issues.append(
                    f"rider {rider.rider_id} is idle but has orders")
            if rider.state != IDLE and not rider.orders:
                issues.append(
                    f"rider {rider.rider_id} is busy without orders")
            if not (0 <= rider.x <= MAP_SIZE and 0 <= rider.y <= MAP_SIZE):
                issues.append(
                    f"rider {rider.rider_id} is outside the map")
        if not isinstance(self.funds, int):
            issues.append("system funds are not an integer")
        return issues

    def repair(self) -> None:
        """Fix riders whose state contradicts their order list."""
        for rider in self.riders:
            if rider.state != IDLE and not rider.orders:
                rider.state = IDLE
            if rider.state == IDLE and rider.orders:
                rider.state = 1

    # ----- persistence ----------------------------------------------------
    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the whole system."""
        orders = get_value("orders", [])
        return {
            "params": dict(self.params),
            "tick": self.tick,
            "funds": self.funds,
            "rider_id_counter": get_value("rider_id_counter", 0),
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in orders],
        }

    def save(self, path: str) -> None:
        """Write the system snapshot to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
        logger.info("System state saved to %s", path)

    def load_config(self, path: str) -> None:
        """Load system parameters from a JSON configuration file.

        Only keys present in ``DEFAULT_PARAMS`` are accepted. If the file
        contains ``initial_funds`` the system funds are reset to that value.

        Args:
            path: Path to the JSON configuration file.

        Raises:
            OSError: If the file cannot be read.
            ValueError: If the file is not valid JSON.
        """
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        params = dict(get_value("params", DEFAULT_PARAMS))
        for key in DEFAULT_PARAMS:
            if key in data and isinstance(data[key], int):
                params[key] = data[key]
        set_value("params", params)
        if "initial_funds" in data and isinstance(data["initial_funds"], int):
            self.funds = data["initial_funds"]


def init_system(config_path: Optional[str] = None) -> SystemManager:
    """Initialise all global variables and return the system manager.

    Args:
        config_path: Optional JSON configuration file overriding parameters.

    Returns:
        A ready-to-use ``SystemManager``.
    """
    _init()
    set_value("params", dict(DEFAULT_PARAMS))
    set_value("funds", DEFAULT_PARAMS["initial_funds"])
    set_value("riders", [])
    set_value("rider_id_counter", 0)
    set_value("running", True)
    set_value("tick", 0)
    set_value("orders", [])
    manager = SystemManager()
    if config_path:
        manager.load_config(config_path)
    return manager
