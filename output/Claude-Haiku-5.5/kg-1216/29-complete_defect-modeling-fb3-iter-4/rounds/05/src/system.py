"""System manager and start-up initialisation.

Holds funds, the rider list, the rider ID counter, the running flag and the
simulated tick. Riders are recruited automatically whenever funds reach the
recruit threshold.
"""

import json
import logging
from typing import Any, Dict, List, Optional

import config
import globalvar
from order import OrderManager
from rider import Rider

logger = logging.getLogger(__name__)


class SystemManager:
    """Core controller for funds, riders, time and persistence."""

    def __init__(self) -> None:
        """Create the manager and its order manager."""
        self.order_manager = OrderManager()

    # ------------------------------------------------------------------
    # Global-backed properties
    # ------------------------------------------------------------------
    @property
    def funds(self) -> int:
        """Current system funds (may be negative)."""
        return int(globalvar.get_value("funds") or 0)

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def riders(self) -> List[Rider]:
        """The live rider list."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    @property
    def rider_id_counter(self) -> int:
        """Last rider ID issued."""
        return int(globalvar.get_value("rider_id_counter") or 0)

    @property
    def current_tick(self) -> int:
        """Current simulated tick."""
        return int(globalvar.get_value("current_tick") or 0)

    @property
    def is_running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("is_running"))

    def stop(self) -> None:
        """Request the main loop to terminate."""
        globalvar.set_value("is_running", False)

    def add_funds(self, amount: int) -> None:
        """Add ``amount`` (may be negative) to system funds."""
        self.funds = self.funds + int(amount)

    # ------------------------------------------------------------------
    # Riders
    # ------------------------------------------------------------------
    def create_rider(self) -> Rider:
        """Create a new idle rider with the next unique ID and register it."""
        new_id = self.rider_id_counter + 1
        globalvar.set_value("rider_id_counter", new_id)
        rider = Rider(new_id)
        self.riders.append(rider)
        logger.info("Recruited rider %s", new_id)
        return rider

    def recruit_riders(self) -> List[Rider]:
        """Recruit riders while funds are at or above the threshold.

        Each recruitment costs ``recruit_cost`` funds.

        Returns:
            The list of riders recruited by this call (possibly empty).
        """
        threshold = int(config.SETTINGS["recruit_threshold"])
        cost = int(config.SETTINGS["recruit_cost"])
        recruited: List[Rider] = []
        if cost <= 0:
            return recruited
        while self.funds >= threshold:
            self.funds = self.funds - cost
            recruited.append(self.create_rider())
        return recruited

    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with ``rider_id`` or ``None``."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    # ------------------------------------------------------------------
    # Simulation
    # ------------------------------------------------------------------
    def tick(self) -> List[Rider]:
        """Advance the simulation by one tick.

        Recruits riders if funds allow, then moves every rider. An exception
        raised by one rider is logged and that rider is recovered, so the
        rest of the system keeps running.

        Returns:
            Riders recruited during this tick.
        """
        globalvar.set_value("current_tick", self.current_tick + 1)
        recruited = self.recruit_riders()
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # error recovery: keep the system alive
                logger.exception("Rider %s failed; recovering", rider.rider_id)
                rider.recover()
        return recruited

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def snapshot(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the whole system."""
        return {
            "tick": self.current_tick,
            "funds": self.funds,
            "rider_id_counter": self.rider_id_counter,
            "settings": dict(config.SETTINGS),
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in self.order_manager.order_list],
        }

    def save_state(self, path: Optional[str] = None) -> str:
        """Write the system snapshot to a JSON file.

        Args:
            path: Destination file; defaults to ``settings['state_file']``.

        Returns:
            The path that was written.

        Raises:
            OSError: If the file cannot be written.
        """
        target = path or str(config.SETTINGS["state_file"])
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(self.snapshot(), handle, indent=2)
        logger.info("State saved to %s", target)
        return target


def init_system() -> SystemManager:
    """Initialise global state and return a ready :class:`SystemManager`.

    Resets the global store, sets starting funds from the configuration,
    and leaves the rider list empty. Riders are recruited once funds reach
    the recruit threshold.

    Returns:
        The initialised :class:`SystemManager`.
    """
    globalvar._init()
    globalvar.set_value("funds", int(config.SETTINGS["initial_funds"]))
    return SystemManager()
