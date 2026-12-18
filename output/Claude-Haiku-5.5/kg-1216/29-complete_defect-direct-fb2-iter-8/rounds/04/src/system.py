"""System-level state management: initialisation, funds, riders and persistence."""

from __future__ import annotations

import json
import logging
import os
from typing import Any

import globalvar
from rider import Rider

LOGGER = logging.getLogger(__name__)

DEFAULT_CONFIG_PATH = "config.json"
DEFAULT_STATE_PATH = "dispatch_state.json"
CONFIG_KEYS = ("hire_threshold", "hire_cost", "delivery_fee", "fuel_divisor", "rider_speed")


def init_system() -> None:
    """Initialise all global variables to their startup values.

    Sets the rider list to empty, the rider ID counter to 0, the system state
    to running and the simulated time to 0.
    """
    globalvar._init()
    globalvar.set_value("riders", [])
    LOGGER.info("System initialised with funds=%s", globalvar.get_value("funds"))


class SystemManager:
    """Manages funds, the rider list, simulation ticks and persistence."""

    # ------------------------------------------------------------------ #
    # Funds and state
    # ------------------------------------------------------------------ #
    @staticmethod
    def funds() -> int:
        """Return the current system funds."""
        return int(globalvar.get_value("funds", 0))

    def add_funds(self, amount: int) -> int:
        """Add ``amount`` (may be negative) to the system funds.

        Returns:
            The new fund balance.
        """
        new_total = self.funds() + int(amount)
        globalvar.set_value("funds", new_total)
        return new_total

    @staticmethod
    def riders() -> list[Rider]:
        """Return the live list of riders."""
        return globalvar.get_value("riders", [])

    @staticmethod
    def is_running() -> bool:
        """Return whether the main loop should keep running."""
        return bool(globalvar.get_value("running", False))

    @staticmethod
    def stop() -> None:
        """Signal the main loop to terminate."""
        globalvar.set_value("running", False)

    @staticmethod
    def current_tick() -> int:
        """Return the current simulated tick."""
        return int(globalvar.get_value("tick", 0))

    # ------------------------------------------------------------------ #
    # Rider recruitment
    # ------------------------------------------------------------------ #
    def create_rider(self) -> Rider:
        """Create a new idle rider with an auto-incremented ID.

        Returns:
            The newly created Rider, already added to the rider list.
        """
        counter = int(globalvar.get_value("rider_id_counter", 0)) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter)
        self.riders().append(rider)
        LOGGER.info("Recruited rider %d", counter)
        return rider

    def recruit_rider_if_needed(self) -> Rider | None:
        """Recruit one rider when funds reach the hiring threshold.

        The hiring cost is deducted from the funds.

        Returns:
            The new Rider, or None when funds are below the threshold.
        """
        threshold = int(globalvar.get_value("hire_threshold", 300))
        if self.funds() >= threshold:
            cost = int(globalvar.get_value("hire_cost", 300))
            self.add_funds(-cost)
            return self.create_rider()
        return None

    # ------------------------------------------------------------------ #
    # Simulation
    # ------------------------------------------------------------------ #
    def advance_tick(self, count: int = 1) -> list[Rider]:
        """Advance the simulation by ``count`` ticks.

        Each tick increments the clock, moves every rider and checks the
        recruitment trigger. Exceptions raised by a single rider are logged and
        do not stop the rest of the system (error recovery).

        Args:
            count: Number of ticks to simulate.

        Returns:
            Riders recruited during these ticks.
        """
        hired: list[Rider] = []
        for _ in range(count):
            globalvar.set_value("tick", self.current_tick() + 1)
            for rider in list(self.riders()):
                try:
                    rider.move()
                except Exception:  # noqa: BLE001 - keep the system running
                    LOGGER.exception("Error while moving rider %s", rider.rider_id)
                    rider.state = 0
                    rider.orders = []
                    rider.special_case = False
            new_rider = self.recruit_rider_if_needed()
            if new_rider is not None:
                hired.append(new_rider)
        return hired

    # ------------------------------------------------------------------ #
    # Configuration and persistence
    # ------------------------------------------------------------------ #
    @staticmethod
    def load_config(path: str = DEFAULT_CONFIG_PATH) -> bool:
        """Load system parameters from a JSON configuration file.

        The file may either be a flat object or contain a ``"parameters"``
        object. Missing files are ignored.

        Args:
            path: Path to the JSON configuration file.

        Returns:
            True if a configuration file was read successfully.
        """
        if not os.path.exists(path):
            return False
        try:
            with open(path, encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            LOGGER.warning("Could not read config %s: %s", path, exc)
            return False
        if not isinstance(data, dict):
            LOGGER.warning("Config %s must contain a JSON object", path)
            return False
        params = data.get("parameters", data)
        if not isinstance(params, dict):
            return False
        for key in CONFIG_KEYS:
            value = params.get(key)
            if isinstance(value, int) and not isinstance(value, bool):
                globalvar.set_value(key, value)
        LOGGER.info("Loaded configuration from %s", path)
        return True

    @staticmethod
    def save_state(path: str = DEFAULT_STATE_PATH) -> None:
        """Persist parameters, riders and order history as JSON.

        The file is written to a temporary name first and then moved into
        place so that a crash never leaves a half-written file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        data: dict[str, Any] = {
            "parameters": {k: globalvar.get_value(k) for k in CONFIG_KEYS},
            "funds": globalvar.get_value("funds"),
            "tick": globalvar.get_value("tick"),
            "rider_id_counter": globalvar.get_value("rider_id_counter"),
            "order_id_counter": globalvar.get_value("order_id_counter"),
            "riders": [r.to_dict() for r in globalvar.get_value("riders", [])],
            "orders": [o.to_dict() for o in globalvar.get_value("orders", [])],
        }
        temp_path = f"{path}.tmp"
        with open(temp_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        os.replace(temp_path, path)
        LOGGER.info("State saved to %s", path)
