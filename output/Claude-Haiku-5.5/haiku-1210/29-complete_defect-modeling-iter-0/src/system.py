"""System management: funds, rider recruitment, riders CRUD and persistence."""

import json
import logging
from typing import Any, Dict, List, Optional

from globalvar import _init, get_value, set_value
from rider import Rider

logger = logging.getLogger(__name__)

DEFAULT_CONFIG: Dict[str, Any] = {
    "initial_funds": 300,
    "recruit_threshold": 300,
    "recruit_cost": 300,
    "order_fee": 100,
    "rider_speed": 100,
    "map_size": 800,
    "cell_size": 100,
}


class SystemManager:
    """Core manager for funds, riders and the simulation clock.

    All state is kept in the global variable store so that other modules
    can read it through ``globalvar``.
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        """Initialise system parameters and global state.

        Args:
            config: Optional overrides for ``DEFAULT_CONFIG``.
        """
        self.config: Dict[str, Any] = dict(DEFAULT_CONFIG)
        if config:
            self.config.update(config)
        set_value("funds", int(self.config["initial_funds"]))
        set_value("running_state", True)
        set_value("rider_id_counter", 0)
        set_value("tick", 0)
        set_value("riders", [])

    # ------------------------------------------------------------ properties
    @property
    def funds(self) -> int:
        """System fund balance (may be negative)."""
        return int(get_value("funds", 0))

    @funds.setter
    def funds(self, value: int) -> None:
        set_value("funds", int(value))

    @property
    def running_state(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(get_value("running_state", True))

    @property
    def rider_id_counter(self) -> int:
        """Last issued rider identifier."""
        return int(get_value("rider_id_counter", 0))

    @property
    def tick(self) -> int:
        """Current simulated tick."""
        return int(get_value("tick", 0))

    @tick.setter
    def tick(self, value: int) -> None:
        set_value("tick", int(value))

    @property
    def riders(self) -> List[Rider]:
        """The live rider list."""
        return get_value("riders", [])

    # --------------------------------------------------------------- funds
    def add_funds(self, amount: int) -> int:
        """Adjust the fund balance by ``amount`` and return the new balance."""
        self.funds = self.funds + int(amount)
        return self.funds

    # ------------------------------------------------------------- riders
    def next_rider_id(self) -> int:
        """Increment the rider ID counter and return the new ID."""
        new_id = self.rider_id_counter + 1
        set_value("rider_id_counter", new_id)
        return new_id

    def recruit_rider(self) -> Rider:
        """Create a new idle rider, add it to the list and pay the cost.

        Returns:
            The newly created Rider.
        """
        rider = Rider(self.next_rider_id(), speed=int(self.config["rider_speed"]))
        self.riders.append(rider)
        self.funds = self.funds - int(self.config["recruit_cost"])
        logger.info("Recruited rider %d", rider.rider_id)
        return rider

    def check_recruitment(self) -> List[Rider]:
        """Recruit riders while funds meet the threshold.

        A rider is also recruited when none exist, so orders can always be
        served.

        Returns:
            List of riders recruited by this call (may be empty).
        """
        new_riders: List[Rider] = []
        threshold = int(self.config["recruit_threshold"])
        while self.funds >= threshold:
            new_riders.append(self.recruit_rider())
        if not self.riders:
            new_riders.append(self.recruit_rider())
        return new_riders

    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider from the system.

        Args:
            rider_id: Identifier of the rider to remove.

        Returns:
            True if the rider was removed, False if it was not found.

        Raises:
            ValueError: If the rider still has assigned orders.
        """
        rider = self.get_rider(rider_id)
        if rider is None:
            return False
        if rider.orders:
            raise ValueError(f"rider {rider_id} is busy with {len(rider.orders)} order(s)")
        self.riders.remove(rider)
        logger.info("Removed rider %d", rider_id)
        return True

    # --------------------------------------------------------------- clock
    def advance_tick(self) -> int:
        """Advance simulated time by one tick and move every rider.

        Errors from an individual rider are logged and do not stop the
        remaining riders (error recovery).

        Returns:
            The new tick value.
        """
        self.tick = self.tick + 1
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # pragma: no cover - defensive recovery
                logger.exception("Rider %d failed during tick %d", rider.rider_id, self.tick)
        return self.tick

    def stop(self) -> None:
        """Signal the main loop to exit."""
        set_value("running_state", False)

    # ---------------------------------------------------------- persistence
    def save_state(self, path: str, orders: List[Dict[str, Any]]) -> None:
        """Write configuration, riders and order history to a JSON file.

        Args:
            path: Destination file path.
            orders: Serialised order dictionaries.

        Raises:
            OSError: If the file cannot be written.
        """
        data = {
            "config": self.config,
            "funds": self.funds,
            "tick": self.tick,
            "rider_id_counter": self.rider_id_counter,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": orders,
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State saved to %s", path)


def _load_config_file(path: str) -> Dict[str, Any]:
    """Load system parameter overrides from a JSON file.

    Args:
        path: JSON file containing a parameter dictionary.

    Returns:
        The parsed dictionary (empty if the file does not exist or is invalid).
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        return {}
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Ignoring config file %s: %s", path, exc)
        return {}
    if not isinstance(data, dict):
        logger.warning("Ignoring config file %s: top level must be an object", path)
        return {}
    return {k: v for k, v in data.items() if k in DEFAULT_CONFIG}


def init_system(config_path: Optional[str] = None) -> SystemManager:
    """Initialise global state and create the SystemManager.

    Args:
        config_path: Optional JSON file with parameter overrides.

    Returns:
        The initialised SystemManager (also stored under the "system" key).
    """
    _init()
    overrides = _load_config_file(config_path) if config_path else {}
    manager = SystemManager(overrides)
    set_value("system", manager)
    logger.info("System initialised")
    return manager
