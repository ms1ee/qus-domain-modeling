"""System initialisation, rider recruitment and simulation clock.

``SystemManager`` owns the funds, the rider list and the tick loop. Optional
parameters can be loaded from a JSON configuration file with ``load_config``.
"""

import json
import logging
from typing import Optional

import globalvar
from rider import Rider

INITIAL_FUNDS = 10000
RECRUIT_COST = 500
MAX_RIDERS = 10

logger = logging.getLogger(__name__)


def init_system() -> None:
    """Initialise all core global variables.

    Sets funds, an empty rider list, the rider id counter, the running flag,
    the simulated clock and the order bookkeeping lists.
    """
    globalvar._init()
    globalvar.set_value("funds", INITIAL_FUNDS)
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("tick", 0)
    globalvar.set_value("orders", [])
    globalvar.set_value("pending_orders", [])
    globalvar.set_value("completed_orders", [])
    logger.info("System initialised with funds %d", INITIAL_FUNDS)


def load_config(path: str) -> None:
    """Load system parameters from a JSON file.

    Recognised keys: ``initial_funds``, ``recruit_cost``, ``max_riders``.
    Unknown keys are ignored.

    Args:
        path: Path to the JSON configuration file.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the JSON is malformed or a value is invalid.
    """
    global INITIAL_FUNDS, RECRUIT_COST, MAX_RIDERS
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("configuration root must be a JSON object")
    try:
        INITIAL_FUNDS = int(data.get("initial_funds", INITIAL_FUNDS))
        RECRUIT_COST = int(data.get("recruit_cost", RECRUIT_COST))
        MAX_RIDERS = int(data.get("max_riders", MAX_RIDERS))
    except (TypeError, ValueError) as exc:
        raise ValueError(f"invalid configuration value: {exc}")
    if RECRUIT_COST < 0 or MAX_RIDERS < 1:
        raise ValueError("recruit_cost must be >= 0 and max_riders >= 1")
    logger.info("Configuration loaded from %s", path)


class SystemManager:
    """Facade over the global system state: funds, riders and time."""

    @staticmethod
    def funds() -> int:
        """Return the current system fund balance."""
        return globalvar.get_value("funds", 0)

    @staticmethod
    def get_riders() -> list:
        """Return the list of riders (live list object)."""
        return globalvar.get_list("riders")

    @staticmethod
    def running() -> bool:
        """Return the main loop running flag."""
        return bool(globalvar.get_value("running", False))

    @staticmethod
    def stop() -> None:
        """Clear the main loop running flag."""
        globalvar.set_value("running", False)

    @staticmethod
    def recruit_rider() -> Optional[Rider]:
        """Recruit a new rider if funds and capacity allow.

        Deducts ``RECRUIT_COST`` from funds, issues the next rider id and
        appends the new rider to the rider list.

        Returns:
            The new ``Rider``, or None if recruitment is not possible.
        """
        riders = SystemManager.get_riders()
        if len(riders) >= MAX_RIDERS:
            logger.info("Recruitment skipped: rider limit %d reached", MAX_RIDERS)
            return None
        if SystemManager.funds() < RECRUIT_COST:
            logger.warning("Recruitment skipped: insufficient funds")
            return None
        globalvar.set_value("funds", SystemManager.funds() - RECRUIT_COST)
        rider_id = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", rider_id)
        new_rider = Rider(rider_id)
        riders.append(new_rider)
        logger.info("Recruited rider %d; funds now %d",
                    rider_id, SystemManager.funds())
        return new_rider

    @staticmethod
    def remove_rider(rider_id: int) -> bool:
        """Remove an idle rider from the system.

        Args:
            rider_id: Identifier of the rider to remove.

        Returns:
            True if the rider was removed, False if it does not exist or is busy.
        """
        riders = SystemManager.get_riders()
        for rider in riders:
            if rider.rider_id == rider_id:
                if rider.orders:
                    logger.warning("Rider %d is busy and cannot be removed",
                                   rider_id)
                    return False
                riders.remove(rider)
                logger.info("Rider %d removed", rider_id)
                return True
        return False

    @staticmethod
    def advance_tick() -> int:
        """Advance the simulated clock by one tick and move every rider.

        A failure in one rider is logged and does not stop the others; the
        faulty rider is reset to a consistent idle state if it has no orders.

        Returns:
            The new tick value.
        """
        tick = globalvar.get_value("tick", 0) + 1
        globalvar.set_value("tick", tick)
        for rider in list(SystemManager.get_riders()):
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - keep the simulation running
                logger.exception("Error moving rider %d; recovering",
                                 rider.rider_id)
                rider.path = []
                if not rider.orders:
                    rider.state = 0
        return tick

    @staticmethod
    def save_state(path: str) -> None:
        """Persist system parameters, riders and order history as JSON.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        data = {
            "funds": SystemManager.funds(),
            "tick": globalvar.get_value("tick", 0),
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "riders": [rider.to_dict() for rider in SystemManager.get_riders()],
            "orders": [order.to_dict()
                       for order in globalvar.get_list("orders")],
            "completed_orders": globalvar.get_list("completed_orders"),
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, default=str)
        logger.info("System state saved to %s", path)
