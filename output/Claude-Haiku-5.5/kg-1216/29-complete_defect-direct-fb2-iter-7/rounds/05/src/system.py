"""System initialization, fund management, rider recruitment and ticking."""

import json
import logging
from typing import Any, Dict, List, Optional

import globalvar
from config import CONFIG, load_config
from rider import Rider

logger = logging.getLogger("dispatch.system")


def init_system(config_path: Optional[str] = None) -> "SystemManager":
    """Initialize global variables and system parameters.

    Sets an empty rider list, rider id counter 0, running state True,
    simulated time 0 and the configured initial funds.

    Args:
        config_path: Optional JSON configuration file.

    Returns:
        A SystemManager bound to the initialized globals.
    """
    globalvar._init()
    load_config(config_path)
    globalvar.set_value("funds", int(CONFIG["initial_funds"]))
    globalvar.set_value("tick", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("orders", [])
    logger.info("System initialized")
    return SystemManager()


class SystemManager:
    """Manages funds, riders, simulated time and system state."""

    def __init__(self) -> None:
        """Create the manager; state lives in the global variable store."""

    # ----- funds -------------------------------------------------------
    @staticmethod
    def get_funds() -> int:
        """Return the current system fund balance."""
        return int(globalvar.get_value("funds") or 0)

    def add_funds(self, amount: int) -> int:
        """Adjust funds by ``amount`` (may be negative) and return the new balance."""
        new_value = self.get_funds() + int(amount)
        globalvar.set_value("funds", new_value)
        return new_value

    # ----- riders ------------------------------------------------------
    @staticmethod
    def riders() -> List[Rider]:
        """Return the live rider list."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    def rider_count(self) -> int:
        """Return the number of active riders."""
        return len(self.riders())

    def create_rider(self) -> Rider:
        """Create a rider with the next unique id and add it to the list."""
        counter = int(globalvar.get_value("rider_id_counter") or 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter)
        self.riders().append(rider)
        logger.info("Rider #%d created", counter)
        return rider

    def recruit_rider(self, forced: bool = False) -> Rider:
        """Recruit a rider and deduct the rider cost from funds.

        Args:
            forced: True when recruiting because no rider exists. The funds
                may then become negative.

        Returns:
            The new Rider.
        """
        rider = self.create_rider()
        self.add_funds(-int(CONFIG["rider_cost"]))
        if forced:
            logger.warning("Forced recruitment of rider #%d; funds=%d",
                           rider.rider_id, self.get_funds())
        return rider

    def check_recruitment(self) -> int:
        """Recruit riders while funds are at or above the threshold.

        Returns:
            Number of riders recruited by this check.
        """
        count = 0
        while self.get_funds() >= int(CONFIG["recruit_threshold"]):
            self.recruit_rider()
            count += 1
        return count

    # ----- time and consistency ----------------------------------------
    @staticmethod
    def get_tick() -> int:
        """Return the current simulated tick."""
        return int(globalvar.get_value("tick") or 0)

    def tick(self) -> int:
        """Advance the simulation by one tick.

        Every rider moves once. Exceptions are contained per rider, and the
        rider is recovered so one failure does not stop the simulation.

        Returns:
            The new tick value.
        """
        new_tick = self.get_tick() + 1
        globalvar.set_value("tick", new_tick)
        for rider in list(self.riders()):
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - keep simulation running
                logger.exception("Error while moving rider #%d", rider.rider_id)
                rider.recover()
        self.check_consistency()
        return new_tick

    def check_consistency(self) -> int:
        """Fix riders whose state contradicts their order list.

        Returns:
            Number of inconsistencies corrected.
        """
        fixed = 0
        for rider in self.riders():
            if rider.state != Rider.IDLE and not rider.orders:
                rider.state = Rider.IDLE
                rider.path = []
                fixed += 1
                logger.warning("Rider #%d had no orders; reset to idle", rider.rider_id)
        return fixed

    # ----- lifecycle ---------------------------------------------------
    @staticmethod
    def is_running() -> bool:
        """Return the system running flag."""
        return bool(globalvar.get_value("running"))

    @staticmethod
    def stop() -> None:
        """Request the main loop to exit."""
        globalvar.set_value("running", False)
        logger.info("System stop requested")

    # ----- persistence -------------------------------------------------
    def save_state(self, path: Optional[str] = None) -> str:
        """Write parameters, riders and orders to a JSON file.

        Args:
            path: Destination file; defaults to the configured state file.

        Returns:
            The path that was written.

        Raises:
            OSError: If the file cannot be written.
        """
        from order_model import Order  # local import keeps module graph simple

        target = path or str(CONFIG["state_file"])
        orders = globalvar.get_value("orders") or []
        data: Dict[str, Any] = {
            "config": dict(CONFIG),
            "funds": self.get_funds(),
            "tick": self.get_tick(),
            "rider_id_counter": globalvar.get_value("rider_id_counter") or 0,
            "riders": [rider.to_dict() for rider in self.riders()],
            "orders": [order.to_dict() for order in orders if isinstance(order, Order)],
        }
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State saved to %s", target)
        return target
