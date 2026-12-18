"""System-level state management: funds, rider recruitment, clock and persistence."""

from __future__ import annotations

import json
import logging
import os

from config import DEFAULT_CONFIG_PATH, load_params, param
from globalvar import _init, get_value, set_value
from rider import Rider

logger = logging.getLogger(__name__)


class SystemManager:
    """Facade over the global state for funds, riders, clock and saving.

    All state lives in the globalvar store so that every module sees the
    same values.
    """

    @property
    def funds(self) -> int:
        """Current system fund balance (may be negative)."""
        return int(get_value("funds") or 0)

    @funds.setter
    def funds(self, value: int) -> None:
        set_value("funds", int(value))

    @property
    def rider_id_counter(self) -> int:
        """Last rider ID handed out."""
        return int(get_value("rider_id_counter") or 0)

    @rider_id_counter.setter
    def rider_id_counter(self, value: int) -> None:
        set_value("rider_id_counter", int(value))

    @property
    def is_running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(get_value("is_running", False))

    @property
    def current_tick(self) -> int:
        """Number of simulated ticks elapsed."""
        return int(get_value("current_tick") or 0)

    @property
    def riders(self) -> list:
        """List of all riders currently employed."""
        riders = get_value("riders")
        if riders is None:
            riders = []
            set_value("riders", riders)
        return riders

    def add_funds(self, amount: int) -> None:
        """Add (or subtract, for negative values) funds.

        Args:
            amount: Integer amount to add.
        """
        self.funds = self.funds + int(amount)

    def recruit_riders(self) -> list:
        """Automatically recruit riders while funds allow it.

        A rider is created whenever funds are at least ``recruit_threshold``.
        Each recruitment consumes ``recruit_cost`` from the funds.

        Returns:
            List of riders recruited by this call (possibly empty).
        """
        new_riders = []
        threshold = param("recruit_threshold")
        cost = max(1, param("recruit_cost"))
        while self.funds >= threshold:
            self.rider_id_counter = self.rider_id_counter + 1
            rider = Rider(self.rider_id_counter)
            self.riders.append(rider)
            self.funds = self.funds - cost
            new_riders.append(rider)
            logger.info("Recruited rider #%d; funds now %d", rider.rider_id, self.funds)
        return new_riders

    def advance_tick(self) -> None:
        """Advance the simulation clock by one tick and move every rider."""
        set_value("current_tick", self.current_tick + 1)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # pragma: no cover - defensive recovery
                logger.exception("Rider #%d failed during tick; recovering", rider.rider_id)
                rider.recover()

    def stop(self) -> None:
        """Signal the main loop to exit."""
        set_value("is_running", False)
        logger.info("System stop requested")

    def to_dict(self, order_manager=None) -> dict:
        """Return a JSON-serialisable snapshot of the whole system.

        Args:
            order_manager: Optional OrderManager whose orders are included.

        Returns:
            Dictionary with parameters, system state, riders and orders.
        """
        return {
            "params": dict(get_value("params") or {}),
            "system": {
                "funds": self.funds,
                "rider_id_counter": self.rider_id_counter,
                "current_tick": self.current_tick,
            },
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in order_manager.orders] if order_manager else [],
        }

    def save_state(self, path: str, order_manager=None) -> None:
        """Write the system snapshot to a JSON file.

        Args:
            path: Destination file path.
            order_manager: Optional OrderManager whose orders are saved.

        Raises:
            OSError: If the file cannot be written.
        """
        data = self.to_dict(order_manager)
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("System state saved to %s", path)


def init_system(config_path=DEFAULT_CONFIG_PATH) -> None:
    """Initialise all core parameters and global state.

    Sets the rider list to empty, the rider ID counter to 0, the running state
    to True, the tick to 0 and the funds to the configured initial value. Then
    it performs the first automatic rider recruitment.

    Args:
        config_path: Optional JSON configuration file path.
    """
    _init()
    params = load_params(config_path)
    set_value("params", params)
    set_value("riders", [])
    set_value("rider_id_counter", 0)
    set_value("funds", params["initial_funds"])
    set_value("is_running", True)
    set_value("current_tick", 0)
    SystemManager().recruit_riders()
    logger.info("System initialised with funds %s", get_value("funds"))
