"""System state management: funds, rider recruitment, simulated time and persistence."""

import json
import logging
from typing import Any, Dict, List, Optional

from config import load_config
from globalvar import _init, get_value, set_value
from rider import Rider

logger = logging.getLogger(__name__)


class SystemManager:
    """Facade over the global simulation state.

    Funds, the rider list, the rider ID counter, the running flag and the
    simulated tick are all stored in :mod:`globalvar`.
    """

    @property
    def config(self) -> Dict[str, Any]:
        """Active configuration dictionary."""
        return get_value("config") or {}

    @property
    def funds(self) -> int:
        """Current system fund balance (may be negative)."""
        return int(get_value("funds", 0) or 0)

    @funds.setter
    def funds(self, value: int) -> None:
        set_value("funds", int(value))

    @property
    def rider_id_counter(self) -> int:
        """Last assigned rider identifier."""
        return int(get_value("rider_id_counter", 0) or 0)

    @rider_id_counter.setter
    def rider_id_counter(self, value: int) -> None:
        set_value("rider_id_counter", int(value))

    @property
    def running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(get_value("running", True))

    @running.setter
    def running(self, value: bool) -> None:
        set_value("running", bool(value))

    @property
    def current_tick(self) -> int:
        """Current simulated time in ticks."""
        return int(get_value("current_tick", 0) or 0)

    @current_tick.setter
    def current_tick(self, value: int) -> None:
        set_value("current_tick", int(value))

    @property
    def riders(self) -> List[Rider]:
        """The dynamic rider list stored under the key ``"riders"``."""
        riders = get_value("riders")
        if riders is None:
            riders = []
            set_value("riders", riders)
        return riders

    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def recruit_riders(self) -> List[Rider]:
        """Recruit riders while funds are at or above the recruitment cost.

        Each recruit consumes ``rider_cost`` from the fund balance and creates
        a new idle rider with an auto-incremented identifier.

        Returns:
            The list of riders created by this call (possibly empty).
        """
        cost = int(self.config.get("rider_cost", 300))
        added: List[Rider] = []
        while self.funds >= cost:
            self.funds = self.funds - cost
            self.rider_id_counter = self.rider_id_counter + 1
            rider = Rider(self.rider_id_counter)
            self.riders.append(rider)
            added.append(rider)
            logger.info("Recruited rider #%d (funds now %d)", rider.rider_id, self.funds)
        return added

    def advance_tick(self) -> List[Rider]:
        """Advance the simulation by one tick.

        Every rider's ``move`` is executed. A failure in one rider is logged
        and that rider is recovered without stopping the others. Afterwards,
        recruitment is re-evaluated.

        Returns:
            Riders recruited during this tick.
        """
        self.current_tick = self.current_tick + 1
        tick = self.current_tick
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # pragma: no cover - defensive recovery path
                logger.exception("Rider #%s failed at tick %s; recovering", rider.rider_id, tick)
                rider.recover()
        return self.recruit_riders()

    def save_state(self, path: str) -> None:
        """Persist configuration, funds, riders and orders as JSON.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        from globalvar import get_value as _get  # local import keeps module graph simple

        data = {
            "config": self.config,
            "funds": self.funds,
            "current_tick": self.current_tick,
            "rider_id_counter": self.rider_id_counter,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in (_get("orders") or [])],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State saved to %s", path)


def init_system(config_path: Optional[str] = None) -> SystemManager:
    """Initialise global state and return the system manager.

    Resets global storage, loads the configuration, sets the starting funds
    and leaves the rider list empty.

    Args:
        config_path: Optional JSON configuration file.

    Returns:
        A ready-to-use :class:`SystemManager`.
    """
    _init()
    config = load_config(config_path)
    set_value("config", config)
    set_value("funds", int(config["initial_funds"]))
    logger.info("System initialised with funds=%s", config["initial_funds"])
    return SystemManager()
