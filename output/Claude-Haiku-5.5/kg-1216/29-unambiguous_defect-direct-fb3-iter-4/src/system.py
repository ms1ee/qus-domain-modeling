"""System resource management: funds, rider recruitment and simulated time.

Also provides JSON configuration loading and state persistence.
"""

import json
import logging
import os
from typing import Any, Dict, List, Optional

import config
import globalvar
from rider import Rider

logger = logging.getLogger(__name__)

CONFIGURABLE_PARAMETERS = (
    "INITIAL_FUNDS",
    "RECRUIT_COST",
    "DELIVERY_FEE",
    "MAX_RIDERS",
    "MAX_ORDERS_PER_RIDER",
    "LOAD_PENALTY",
    "RIDER_SPEED_RANGE",
    "TICKS_PER_COMMAND",
)


class SystemManager:
    """Facade over the global simulation state.

    Responsible for funds, the rider list, the running flag and the
    simulated clock. All state is kept in :mod:`globalvar`.
    """

    @property
    def funds(self) -> int:
        """Current system fund balance."""
        return int(globalvar.get_value("funds") or 0)

    @property
    def riders(self) -> List[Rider]:
        """The live list of riders."""
        return globalvar.get_value("riders")

    @property
    def tick_count(self) -> int:
        """Elapsed simulated time in ticks."""
        return int(globalvar.get_value("tick") or 0)

    @property
    def running(self) -> bool:
        """True while the main loop should keep running."""
        return bool(globalvar.get_value("running"))

    def stop(self) -> None:
        """Request the main loop to terminate."""
        globalvar.set_value("running", False)

    def adjust_funds(self, delta: int) -> int:
        """Add ``delta`` (may be negative) to the system funds.

        Args:
            delta: Amount to add.

        Returns:
            The new fund balance.
        """
        new_value = self.funds + int(delta)
        globalvar.set_value("funds", new_value)
        return new_value

    def recruit_rider(self) -> Optional[Rider]:
        """Recruit a new rider if funds and capacity allow."""
        return recruit_rider()

    def tick(self, count: int = 1) -> None:
        """Advance the simulation by ``count`` ticks."""
        for _ in range(max(0, int(count))):
            tick()

    def save_state(self, path: str) -> None:
        """Persist parameters, riders and order history to a JSON file.

        Args:
            path: Destination file path.
        """
        save_state(path)


def init_system() -> SystemManager:
    """Initialise the global state and return a :class:`SystemManager`.

    Resets all global variables (funds, empty rider list, rider ID counter
    at 0, running flag True, tick 0).

    Returns:
        The system manager instance.
    """
    globalvar._init()
    logger.info("System initialised with funds=%s", globalvar.get_value("funds"))
    return SystemManager()


def recruit_rider() -> Optional[Rider]:
    """Create and register a new rider if capacity and funds allow.

    The recruitment cost is deducted from the system funds. The rider ID
    is taken from the auto-incrementing counter.

    Returns:
        The new rider, or None if the rider limit is reached or funds are
        insufficient.
    """
    riders = globalvar.get_value("riders")
    if len(riders) >= config.MAX_RIDERS:
        logger.info("Recruitment skipped: rider limit %d reached", config.MAX_RIDERS)
        return None
    funds = int(globalvar.get_value("funds") or 0)
    if funds < config.RECRUIT_COST:
        logger.warning("Recruitment skipped: funds %d below cost %d", funds, config.RECRUIT_COST)
        return None

    new_id = int(globalvar.get_value("rider_id_counter") or 0) + 1
    globalvar.set_value("rider_id_counter", new_id)
    globalvar.set_value("funds", funds - config.RECRUIT_COST)

    rider = Rider(new_id)
    riders.append(rider)
    logger.info("Recruited rider %d at (%d, %d)", rider.rider_id, rider.x, rider.y)
    return rider


def tick() -> None:
    """Advance the simulated clock by one tick and move every rider.

    Exceptions raised by an individual rider are logged and do not stop the
    other riders, which provides basic error recovery.
    """
    if not bool(globalvar.get_value("running")):
        return
    globalvar.set_value("tick", int(globalvar.get_value("tick") or 0) + 1)
    for rider in list(globalvar.get_value("riders") or []):
        try:
            rider.move()
        except Exception:  # pragma: no cover - defensive recovery path
            logger.exception("Rider %d failed to move; continuing", rider.rider_id)


def load_config(path: str) -> bool:
    """Load system parameter overrides from a JSON configuration file.

    The file may contain ``{"parameters": {NAME: value, ...}}``. Only the
    names in :data:`CONFIGURABLE_PARAMETERS` are accepted. Call this before
    :func:`init_system` so that the overrides affect the initial state.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        True if a file was loaded, False if it does not exist.

    Raises:
        ValueError: If the file content is malformed or a value is invalid.
        OSError: If the file cannot be read.
    """
    if not os.path.exists(path):
        return False
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("configuration root must be a JSON object")
    params = data.get("parameters", {})
    if not isinstance(params, dict):
        raise ValueError("'parameters' must be a JSON object")

    for name, value in params.items():
        if name not in CONFIGURABLE_PARAMETERS:
            logger.warning("Ignoring unknown configuration parameter %s", name)
            continue
        if name == "RIDER_SPEED_RANGE":
            if not (
                isinstance(value, (list, tuple))
                and len(value) == 2
                and all(isinstance(v, int) and not isinstance(v, bool) for v in value)
                and 1 <= value[0] <= value[1]
            ):
                raise ValueError("RIDER_SPEED_RANGE must be [min, max] with 1 <= min <= max")
            value = (int(value[0]), int(value[1]))
        else:
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"{name} must be an integer")
            if name != "INITIAL_FUNDS" and value < 0:
                raise ValueError(f"{name} must not be negative")
        setattr(config, name, value)
    logger.info("Configuration loaded from %s", path)
    return True


def save_state(path: str) -> None:
    """Write parameters, riders and order history to a JSON file.

    Args:
        path: Destination file path.

    Raises:
        OSError: If the file cannot be written.
    """
    parameters: Dict[str, Any] = {}
    for name in CONFIGURABLE_PARAMETERS:
        value = getattr(config, name)
        parameters[name] = list(value) if isinstance(value, tuple) else value

    riders_data = [
        {
            "rider_id": rider.rider_id,
            "x": rider.x,
            "y": rider.y,
            "speed": rider.speed,
            "state": rider.state,
            "order_ids": [order.id for order in rider.orders],
            "special_case": rider.special_case,
        }
        for rider in globalvar.get_value("riders")
    ]
    data = {
        "parameters": parameters,
        "funds": globalvar.get_value("funds"),
        "tick": globalvar.get_value("tick"),
        "riders": riders_data,
        "order_history": list(globalvar.get_value("order_history") or []),
    }
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    logger.info("State saved to %s", path)
