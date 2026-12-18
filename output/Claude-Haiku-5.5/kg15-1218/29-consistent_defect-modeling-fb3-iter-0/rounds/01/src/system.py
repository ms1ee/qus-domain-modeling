"""System-level management: funds, rider roster, recruitment, and clock."""

import json
import logging
from typing import Any, Dict, Iterable, Optional

import globalvar
from rider import Rider

LOGGER = logging.getLogger(__name__)

DEFAULT_CONFIG: Dict[str, int] = {
    "initial_funds": 1000,
    "recruit_funds_threshold": 300,
    "recruit_cost": 500,
}


def init_system() -> None:
    """Initialise the global variables to their startup defaults."""
    globalvar._init()
    LOGGER.debug("System globals initialised")


def load_config(path: str) -> Dict[str, int]:
    """Load system parameters from a JSON configuration file.

    Missing or invalid files fall back to ``DEFAULT_CONFIG``.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        A dictionary of system parameters.
    """
    config = dict(DEFAULT_CONFIG)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        LOGGER.info("Config file %s not found; using defaults", path)
        return config
    except (OSError, json.JSONDecodeError) as exc:
        LOGGER.warning("Could not read config %s: %s", path, exc)
        return config

    if isinstance(data, dict):
        for key in DEFAULT_CONFIG:
            value = data.get(key)
            if isinstance(value, int) and not isinstance(value, bool):
                config[key] = value
            elif value is not None:
                LOGGER.warning("Ignoring invalid config value for %s", key)
    return config


class SystemManager:
    """Core manager for funds, riders, recruitment, and the simulation clock.

    Attributes:
        config: Active system parameters.
    """

    def __init__(self, config: Optional[Dict[str, int]] = None) -> None:
        """Initialise the system with optional parameter overrides.

        Args:
            config: Parameter overrides merged over ``DEFAULT_CONFIG``.
        """
        self.config: Dict[str, int] = dict(DEFAULT_CONFIG)
        if config:
            self.config.update(config)
        init_system()
        globalvar.set_value("funds", int(self.config["initial_funds"]))

    # ------------------------------------------------------------------ #
    # Properties
    # ------------------------------------------------------------------ #
    @property
    def funds(self) -> int:
        """Current system fund balance (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def riders(self) -> list:
        """The list of riders managed by the system."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    @property
    def simulated_time(self) -> int:
        """Current simulated tick count."""
        return int(globalvar.get_value("simulated_time", 0))

    @property
    def is_running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("is_running", True))

    def set_running(self, running: bool) -> None:
        """Set the running state of the main loop."""
        globalvar.set_value("is_running", bool(running))

    # ------------------------------------------------------------------ #
    # Riders
    # ------------------------------------------------------------------ #
    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with the given ID, or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def create_rider(self) -> Rider:
        """Create a new rider with a unique ID and add it to the roster."""
        counter = int(globalvar.get_value("rider_id_counter", 0)) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter)
        self.riders.append(rider)
        LOGGER.info("Recruited rider %s", counter)
        return rider

    def idle_rider_count(self) -> int:
        """Return the number of riders with no unfinished orders."""
        return sum(1 for rider in self.riders if rider.is_idle())

    def recruit_if_needed(self, pending_orders: int) -> bool:
        """Recruit a rider when funds allow and pending orders exceed idle riders.

        Args:
            pending_orders: Number of orders waiting for assignment.

        Returns:
            True if a new rider was created, otherwise False.
        """
        threshold = int(self.config["recruit_funds_threshold"])
        cost = int(self.config["recruit_cost"])
        if self.funds < threshold:
            return False
        if pending_orders <= self.idle_rider_count():
            return False
        self.funds = self.funds - cost
        self.create_rider()
        return True

    # ------------------------------------------------------------------ #
    # Simulation
    # ------------------------------------------------------------------ #
    def tick(self) -> int:
        """Advance the simulation by one tick and move every rider.

        Exceptions raised by an individual rider are logged and the rider is
        recovered, so that one failure does not stop the whole system.

        Returns:
            The new simulated time.
        """
        globalvar.set_value("simulated_time", self.simulated_time + 1)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # pragma: no cover - defensive recovery
                LOGGER.exception("Error moving rider %s; recovering", rider.rider_id)
                rider.recover()
        return self.simulated_time

    # ------------------------------------------------------------------ #
    # Persistence
    # ------------------------------------------------------------------ #
    def snapshot(self, orders: Iterable[Any] = ()) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the system state.

        Args:
            orders: Order objects to include in the snapshot.
        """
        return {
            "funds": self.funds,
            "simulated_time": self.simulated_time,
            "rider_id_counter": int(globalvar.get_value("rider_id_counter", 0)),
            "config": dict(self.config),
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in orders],
        }

    def save_state(self, path: str, orders: Iterable[Any] = ()) -> None:
        """Write the system snapshot to a JSON file.

        Args:
            path: Destination file path.
            orders: Order objects to include.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.snapshot(orders), handle, indent=2)
        LOGGER.info("State saved to %s", path)
