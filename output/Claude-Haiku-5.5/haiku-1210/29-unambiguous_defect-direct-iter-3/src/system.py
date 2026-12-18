"""System initialisation and the core SystemManager.

SystemManager owns the simulation clock, funds, rider recruitment and
persistence of system state to JSON.
"""

import json
import logging
import os

import config
import globalvar
from rider import Rider

logger = logging.getLogger(__name__)


def init_system():
    """Initialise global variables for a fresh simulation.

    Resets the global store (funds, empty rider list, rider ID counter at 0,
    running state True, tick 0) and logs the startup state.
    """
    globalvar._init()
    logger.info("System initialised with funds=%s",
                globalvar.get_value("funds"))


class SystemManager:
    """Manages funds, riders, the simulation clock and persistence."""

    @property
    def funds(self):
        """Current system fund balance (may be negative)."""
        return globalvar.get_value("funds") or 0

    @funds.setter
    def funds(self, value):
        globalvar.set_value("funds", int(value))

    @property
    def tick_count(self):
        """Current simulated time in ticks."""
        return globalvar.get_value("tick") or 0

    @property
    def riders(self):
        """The live list of riders."""
        return globalvar.get_value("riders")

    @property
    def running(self):
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("running"))

    def stop(self):
        """Request the main loop to terminate."""
        globalvar.set_value("running", False)

    def can_recruit(self):
        """Return True if capacity and funds allow recruiting a rider."""
        return (len(self.riders) < config.MAX_RIDERS
                and self.funds >= config.RECRUIT_COST)

    def recruit_rider(self):
        """Create a new idle rider if funds and capacity allow.

        The recruitment cost is deducted from system funds.

        Returns:
            Rider | None: The new rider, or None if recruitment is not
            possible.
        """
        if not self.can_recruit():
            logger.info("Recruitment skipped (funds=%s, riders=%s)",
                        self.funds, len(self.riders))
            return None
        rider_id = (globalvar.get_value("rider_id_counter") or 0) + 1
        globalvar.set_value("rider_id_counter", rider_id)
        rider = Rider(rider_id)
        self.riders.append(rider)
        self.funds = self.funds - config.RECRUIT_COST
        logger.info("Recruited rider %s at %s", rider_id, rider.position)
        return rider

    def tick(self):
        """Advance the simulation by one tick.

        Operating costs are charged per rider, then every rider moves in ID
        order. A failing rider is isolated so the rest of the system keeps
        running.

        Returns:
            int: The new tick value.
        """
        new_tick = self.tick_count + 1
        globalvar.set_value("tick", new_tick)
        self.funds = self.funds - (config.OPERATING_COST_PER_RIDER_TICK
                                   * len(self.riders))
        for rider in sorted(self.riders, key=lambda r: r.rider_id):
            try:
                rider.move()
            except Exception:  # isolate failures per rider
                logger.exception("Rider %s failed during tick %s",
                                 rider.rider_id, new_tick)
                rider.special_case = True
        return new_tick

    def save_state(self, path):
        """Persist parameters, riders and orders to a JSON file.

        Args:
            path: Destination file path. Parent directories are created.

        Raises:
            OSError: If the file cannot be written.
        """
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        data = {
            "parameters": {key: getattr(config, key)
                           for key in config.CONFIGURABLE_KEYS},
            "tick": self.tick_count,
            "funds": self.funds,
            "rider_id_counter": globalvar.get_value("rider_id_counter"),
            "riders": [
                {
                    "rider_id": r.rider_id,
                    "x": r.x,
                    "y": r.y,
                    "speed": r.speed,
                    "state": r.state,
                    "special_case": r.special_case,
                    "orders": [o.id for o in r.orders],
                    "log": r.log,
                }
                for r in self.riders
            ],
            "orders": [o.to_dict()
                       for o in (globalvar.get_value("orders") or [])],
        }
        temp_path = path + ".tmp"
        with open(temp_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        os.replace(temp_path, path)
        logger.info("State saved to %s", path)
