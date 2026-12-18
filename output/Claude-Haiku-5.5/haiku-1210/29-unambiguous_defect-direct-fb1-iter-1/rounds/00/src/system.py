"""System initialisation, rider resource management and simulation tick."""

import json
import logging

import globalvar
from config import CONFIG, load_config
from rider import Rider

LOGGER = logging.getLogger("dispatch.system")


class SystemManager:
    """Manages funds, riders and the simulation clock.

    All state lives in the global variable store so that other modules can
    read and update it consistently.
    """

    @property
    def funds(self):
        """Current system fund balance (may be negative)."""
        return globalvar.get_value("funds", 0)

    @funds.setter
    def funds(self, value):
        globalvar.set_value("funds", int(value))

    @property
    def riders(self):
        """The dynamic list of riders."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    @property
    def current_tick(self):
        """Current simulated time."""
        return globalvar.get_value("tick", 0)

    @property
    def running(self):
        """Whether the main loop should keep running."""
        return globalvar.get_value("running", True)

    def recruit_rider(self):
        """Create a new rider if funds, the cap and the cost allow it.

        Returns:
            The new ``Rider``, or ``None`` if recruitment is not possible.
        """
        if len(self.riders) >= CONFIG["max_riders"]:
            return None
        if self.funds < CONFIG["rider_cost"]:
            return None
        counter = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter)
        self.funds = self.funds - CONFIG["rider_cost"]
        self.riders.append(rider)
        LOGGER.info("Recruited rider %d", rider.rider_id)
        return rider

    def find_rider(self, rider_id):
        """Return the rider with ``rider_id`` or ``None``."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def remove_rider(self, rider_id):
        """Remove an idle rider from the system.

        Args:
            rider_id: Identifier of the rider to remove.

        Raises:
            ValueError: If the rider does not exist or still has orders.
        """
        rider = self.find_rider(rider_id)
        if rider is None:
            raise ValueError(f"rider {rider_id} does not exist")
        if rider.orders:
            raise ValueError(f"rider {rider_id} still has active orders")
        self.riders.remove(rider)
        LOGGER.info("Removed rider %d", rider_id)

    def tick(self):
        """Advance the whole simulation by one tick.

        Charges operating costs, then moves each rider. An exception raised
        while moving one rider is logged and the rider is reset, so the
        rest of the system keeps running.
        """
        globalvar.set_value("tick", self.current_tick + 1)
        riders = list(self.riders)
        self.funds = self.funds - CONFIG["operating_cost_per_tick"] * len(
            riders)
        for rider in riders:
            try:
                rider.move()
            except Exception:  # pylint: disable=broad-except
                LOGGER.exception("Error moving rider %d; resetting it",
                                 rider.rider_id)
                rider.reset()

    def snapshot(self):
        """Return a JSON-serialisable snapshot of the system state."""
        return {
            "tick": self.current_tick,
            "funds": self.funds,
            "config": dict(CONFIG),
            "riders": [
                {
                    "rider_id": r.rider_id,
                    "x": r.x,
                    "y": r.y,
                    "speed": r.speed,
                    "state": r.state,
                    "special_case": r.special_case,
                    "orders": [o.id for o in r.orders],
                }
                for r in self.riders
            ],
            "orders": [o.to_dict()
                       for o in (globalvar.get_value("orders") or [])],
        }

    def save_state(self, path):
        """Write the system snapshot to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            ValueError: If the file cannot be written.
        """
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(self.snapshot(), handle, indent=2)
        except OSError as exc:
            raise ValueError(f"cannot save state to {path}: {exc}") from exc
        LOGGER.info("State saved to %s", path)


def init_system(config_path=None):
    """Initialise configuration, global variables and the system manager.

    Args:
        config_path: Optional JSON configuration file path.

    Returns:
        The ready-to-use ``SystemManager``.
    """
    load_config(config_path)
    globalvar._init()  # pylint: disable=protected-access
    globalvar.set_value("funds", CONFIG["initial_funds"])
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("tick", 0)
    globalvar.set_value("orders", [])
    manager = SystemManager()
    globalvar.set_value("system_manager", manager)
    LOGGER.info("System initialised with funds=%d", manager.funds)
    return manager
