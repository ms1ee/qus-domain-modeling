"""System initialisation, rider recruitment, simulation clock, and persistence."""

import json
import logging
from typing import Any, Dict, List, Optional

import config
import globalvar
from path_planner import PathPlanner
from rider import Rider

logger = logging.getLogger(__name__)


def init_system(config_path: Optional[str] = None) -> None:
    """Initialise all global variables and load configuration.

    Sets funds to the configured initial amount, creates an empty rider list,
    resets the rider ID counter, sets the running flag, and starts the clock.

    Args:
        config_path: Optional path to a JSON configuration file.
    """
    globalvar._init()
    settings = config.load_settings(config_path)
    globalvar.set_value("settings", settings)
    globalvar.set_value("funds", int(settings["initial_funds"]))
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("tick", 0)
    globalvar.set_value("orders", [])
    logger.info("System initialised with funds %s.", settings["initial_funds"])


def next_rider_id() -> int:
    """Return a new unique rider ID and advance the counter."""
    counter = int(globalvar.get_value("rider_id_counter", 0)) + 1
    globalvar.set_value("rider_id_counter", counter)
    return counter


def recruit_rider() -> Optional[Rider]:
    """Recruit a new rider if funds allow and the rider limit is not reached.

    Returns:
        The newly created rider, or None when recruitment is not possible.
    """
    riders: List[Rider] = globalvar.get_value("riders")
    if len(riders) >= int(config.setting("max_riders")):
        logger.info("Recruitment skipped: rider limit reached.")
        return None
    funds = int(globalvar.get_value("funds", 0))
    cost = int(config.setting("recruit_cost"))
    if funds < cost:
        logger.warning("Recruitment skipped: funds %s below cost %s.", funds, cost)
        return None
    globalvar.set_value("funds", funds - cost)
    rider = Rider(next_rider_id(), PathPlanner())
    riders.append(rider)
    logger.info("Recruited rider %d for %d.", rider.rider_id, cost)
    return rider


def tick_once() -> int:
    """Advance the simulation clock by one tick and move every rider.

    Errors raised by a single rider are logged and the rider is repaired, so
    one faulty rider never stops the whole simulation.

    Returns:
        The new tick value.
    """
    tick = int(globalvar.get_value("tick", 0)) + 1
    globalvar.set_value("tick", tick)
    for rider in list(globalvar.get_value("riders") or []):
        try:
            rider.move()
        except Exception:  # noqa: BLE001 - recovery path must not stop simulation
            logger.exception("Error while moving rider %s; recovering.", rider.rider_id)
            try:
                rider.ensure_consistency()
            except Exception:  # noqa: BLE001
                logger.exception("Recovery failed for rider %s.", rider.rider_id)
    return tick


def save_state(path: Optional[str] = None) -> str:
    """Persist system parameters, riders, and order history to JSON.

    Args:
        path: Destination file; defaults to the configured ``state_file``.

    Returns:
        The path that was written.
    """
    target = path or str(config.setting("state_file"))
    payload: Dict[str, Any] = {
        "tick": globalvar.get_value("tick", 0),
        "funds": globalvar.get_value("funds", 0),
        "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
        "settings": dict(config.SETTINGS),
        "riders": [rider.to_dict() for rider in globalvar.get_value("riders") or []],
        "orders": [order.to_dict() for order in globalvar.get_value("orders") or []],
    }
    with open(target, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
    logger.info("State saved to %s.", target)
    return target
