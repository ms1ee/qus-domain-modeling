"""System initialisation, funds, rider recruitment, simulation ticks, and persistence."""

import json
import logging
import os
from typing import Optional

import globalvar
from rider import IDLE, Rider

logger = logging.getLogger(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")

DEFAULT_CONFIG = {
    "initial_funds": 5000,
    "recruit_cost": 500,
    "max_riders": 20,
    "operating_cost_per_tick": 1,
    "state_file": "state.json",
}


def load_config(path: str = CONFIG_PATH) -> dict:
    """Load system parameters from a JSON file, falling back to defaults.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        Dictionary of configuration values.
    """
    config = dict(DEFAULT_CONFIG)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            config.update({k: v for k, v in data.items() if k in DEFAULT_CONFIG})
    except FileNotFoundError:
        logger.info("config file %s not found, using defaults", path)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("cannot read config %s (%s), using defaults", path, exc)
    return config


def init_system() -> None:
    """Initialise all global variables to their startup values."""
    globalvar._init()
    config = load_config()
    globalvar.set_value("config", config)
    globalvar.set_value("funds", int(config["initial_funds"]))
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("order_counter", 0)
    globalvar.set_value("orders", [])
    globalvar.set_value("running", True)
    globalvar.set_value("time", 0)
    logger.info("system initialised with funds=%s", config["initial_funds"])


def get_config_value(key: str):
    """Return a configuration parameter.

    Args:
        key: Name of the parameter.
    """
    config = globalvar.get_value("config") or DEFAULT_CONFIG
    return config.get(key, DEFAULT_CONFIG[key])


def get_funds() -> int:
    """Return the current system fund balance."""
    return globalvar.get_value("funds") or 0


def set_funds(amount: int) -> None:
    """Set the system fund balance.

    Args:
        amount: New balance (may be negative).
    """
    globalvar.set_value("funds", int(amount))


def get_riders() -> list:
    """Return the live list of riders, creating it if missing."""
    riders = globalvar.get_value("riders")
    if riders is None:
        riders = []
        globalvar.set_value("riders", riders)
    return riders


def is_running() -> bool:
    """Return True while the main loop should keep running."""
    return bool(globalvar.get_value("running"))


def stop() -> None:
    """Request that the main loop terminate."""
    globalvar.set_value("running", False)


def has_idle_rider() -> bool:
    """Return True if at least one rider is idle without orders."""
    return any(r.state == IDLE and not r.orders for r in get_riders())


def recruit_rider() -> Optional[Rider]:
    """Recruit a new rider if the fleet limit and funds allow it.

    Returns:
        The new Rider, or None if recruitment was not possible.
    """
    riders = get_riders()
    if len(riders) >= int(get_config_value("max_riders")):
        logger.info("rider limit reached")
        return None
    cost = int(get_config_value("recruit_cost"))
    funds = get_funds()
    if funds < cost:
        logger.info("insufficient funds (%s) to recruit a rider", funds)
        return None
    counter = (globalvar.get_value("rider_id_counter") or 0) + 1
    globalvar.set_value("rider_id_counter", counter)
    rider = Rider(counter)
    riders.append(rider)
    set_funds(funds - cost)
    logger.info("recruited rider %s", counter)
    return rider


def recruit_if_needed() -> bool:
    """Recruit a rider when no idle rider is available.

    Returns:
        True if a new rider was added, otherwise False.
    """
    if has_idle_rider():
        return False
    return recruit_rider() is not None


def tick() -> int:
    """Advance the simulation by one tick.

    Charges operating costs for busy riders, then moves every rider.

    Returns:
        The new simulated time.

    Raises:
        RuntimeError: If the system has been stopped.
    """
    if not is_running():
        raise RuntimeError("system is stopped")
    now = (globalvar.get_value("time") or 0) + 1
    globalvar.set_value("time", now)

    riders = get_riders()
    busy = sum(1 for r in riders if r.orders)
    if busy:
        cost = int(get_config_value("operating_cost_per_tick")) * busy
        set_funds(get_funds() - cost)

    for rider in list(riders):
        try:
            rider.move()
        except Exception:  # Error recovery: keep the simulation running.
            logger.exception("rider %s failed to move; resetting route", rider.rider_id)
            rider.special_case = False
            rider._reset_route()
    return now


def save_state(path: Optional[str] = None) -> str:
    """Persist configuration, funds, riders, and order history as JSON.

    Args:
        path: Target file path. Defaults to the configured state file in
            the src directory.

    Returns:
        The path that was written.
    """
    if path is None:
        path = os.path.join(BASE_DIR, str(get_config_value("state_file")))
    data = {
        "config": globalvar.get_value("config") or DEFAULT_CONFIG,
        "funds": get_funds(),
        "time": globalvar.get_value("time") or 0,
        "riders": [r.to_dict() for r in get_riders()],
        "orders": [o.to_dict() for o in globalvar.get_value("orders") or []],
    }
    tmp_path = path + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    os.replace(tmp_path, path)
    logger.info("state saved to %s", path)
    return path
