"""System-level resource management: funds, rider fleet and simulation clock."""

import json
import logging
import os

import globalvar
from rider import Rider

logger = logging.getLogger("dispatch.system")


def init_system():
    """Initialise all global state for a fresh simulation run.

    Sets the system funds, an empty rider list, the rider ID counter to 0,
    the running state to True, the simulated tick to 0 and default config.
    """
    globalvar._init()
    config = globalvar.get_value("config")
    globalvar.set_value("funds", config["initial_funds"])
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("tick", 0)
    globalvar.set_value("orders", [])
    globalvar.set_value("order_counter", 0)
    logger.info("System initialised with funds=%s", config["initial_funds"])


class SystemManager:
    """Manages funds, rider recruitment, simulation ticks and persistence."""

    @property
    def funds(self):
        """Current system fund balance (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @property
    def current_tick(self):
        """Current simulated tick."""
        return int(globalvar.get_value("tick", 0))

    @property
    def is_running(self):
        """True while the main loop should keep running."""
        return bool(globalvar.get_value("running", False))

    @staticmethod
    def riders():
        """Return the live list of riders."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    @staticmethod
    def _config(key):
        """Return a configuration parameter by name."""
        return globalvar.get_value("config")[key]

    def add_funds(self, amount):
        """Add ``amount`` (may be negative) to the system funds."""
        globalvar.set_value("funds", self.funds + int(amount))

    def stop(self):
        """Request the main loop to terminate."""
        globalvar.set_value("running", False)
        logger.info("System stop requested")

    def recruit_rider(self):
        """Create a new rider if funds and fleet capacity allow.

        Returns:
            The new ``Rider``, or None when recruitment is not possible.
        """
        riders = self.riders()
        if len(riders) >= self._config("max_riders"):
            logger.warning("Fleet at capacity; cannot recruit")
            return None
        cost = self._config("recruit_cost")
        if self.funds < cost:
            logger.warning("Insufficient funds (%s) to recruit a rider", self.funds)
            return None
        rider_id = int(globalvar.get_value("rider_id_counter", 0)) + 1
        globalvar.set_value("rider_id_counter", rider_id)
        self.add_funds(-cost)
        rider = Rider(rider_id)
        riders.append(rider)
        logger.info("Recruited rider %d for %d", rider_id, cost)
        return rider

    def ensure_available_rider(self):
        """Recruit a rider when no rider is free of assigned orders.

        Returns:
            True when a new rider was recruited, otherwise False.
        """
        if any(not rider.orders for rider in self.riders()):
            return False
        return self.recruit_rider() is not None

    def advance_tick(self):
        """Advance the simulation by one tick.

        Every rider moves once. Riders that raise an error are recovered.
        Each completed delivery adds the delivery fee to system funds.

        Returns:
            The new current tick.
        """
        tick = self.current_tick + 1
        globalvar.set_value("tick", tick)
        for rider in list(self.riders()):
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - keep the simulation alive
                logger.exception("Error while moving rider %d", rider.rider_id)
                rider.recover()
        fee = self._config("delivery_fee")
        for rider in self.riders():
            for _ in rider.pop_completed():
                self.add_funds(fee)
        return tick

    def save_state(self, path):
        """Persist parameters, funds, riders and orders as JSON.

        Args:
            path: Destination file path.
        """
        data = {
            "tick": self.current_tick,
            "funds": self.funds,
            "config": globalvar.get_value("config"),
            "riders": [rider.to_dict() for rider in self.riders()],
            "orders": [order.to_dict() for order in (globalvar.get_value("orders", []) or [])],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State saved to %s", path)

    def load_config(self, path):
        """Load system parameters from a JSON file.

        Only integer values for known keys are applied. The fund balance is
        reset to the configured initial funds, so call this before recruiting.

        Args:
            path: Path to the configuration file.

        Returns:
            True when a file was loaded, False when it does not exist.

        Raises:
            ValueError: If the file contains invalid JSON.
        """
        if not os.path.exists(path):
            return False
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid configuration file {path}: {exc}") from exc
        config = globalvar.get_value("config")
        source = data.get("config", data) if isinstance(data, dict) else {}
        for key, value in source.items():
            if key in config and isinstance(value, int) and not isinstance(value, bool):
                config[key] = value
        globalvar.set_value("funds", config["initial_funds"])
        logger.info("Configuration loaded from %s", path)
        return True
