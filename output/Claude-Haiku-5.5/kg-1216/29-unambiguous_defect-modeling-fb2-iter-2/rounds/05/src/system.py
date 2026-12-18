"""System state management: funds, rider recruitment and the simulation tick."""

import logging

import config as app_config
import globalvar
from rider import IDLE, Rider

logger = logging.getLogger("dispatch.system")


class SystemManager:
    """Owns the global simulation state.

    Attributes:
        config: Configuration dictionary in use.
        funds: Current system funds (integer, may become negative).
        rider_id_counter: Last rider ID issued.
        running_state: False once the user has requested exit.
        simulated_time: Number of elapsed ticks.
        recruitment_cost: Funds deducted per recruited rider.
        max_riders: Upper bound on simultaneous riders.
    """

    def __init__(self, cfg=None):
        """Create the system manager from a configuration dictionary."""
        cfg = dict(cfg or app_config.DEFAULT_CONFIG)
        self.config = cfg
        self.funds = int(cfg["initial_funds"])
        self.rider_id_counter = 0
        self.running_state = True
        self.simulated_time = 0
        self.recruitment_cost = int(cfg["recruitment_cost"])
        self.max_riders = int(cfg["max_riders"])

    @property
    def riders(self):
        """Return the shared rider list stored in the global variables."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    def has_idle_rider(self):
        """Return True if at least one rider is idle."""
        return any(rider.state == IDLE for rider in self.riders)

    def recruit_rider(self):
        """Recruit a new rider if funds and capacity allow.

        Returns:
            The new Rider, or None when recruitment is not possible.
        """
        if len(self.riders) >= self.max_riders:
            logger.warning("Maximum rider count (%s) reached", self.max_riders)
            return None
        if self.funds < self.recruitment_cost:
            logger.warning("Insufficient funds to recruit a rider")
            return None
        self.funds -= self.recruitment_cost
        self.rider_id_counter += 1
        rider = Rider(self.rider_id_counter)
        self.riders.append(rider)
        logger.info("Recruited rider %s", rider.rider_id)
        return rider

    def ensure_capacity(self):
        """Recruit a rider when no rider is idle.

        Returns:
            True if a new rider was added, otherwise False.
        """
        if self.riders and self.has_idle_rider():
            return False
        return self.recruit_rider() is not None

    def remove_rider(self, rider_id):
        """Remove an idle rider that has no assigned orders.

        Returns:
            True if the rider was removed.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                if rider.state != IDLE or rider.orders:
                    return False
                self.riders.remove(rider)
                logger.info("Removed rider %s", rider_id)
                return True
        return False

    def tick(self):
        """Advance the simulation by one unit of time.

        Every rider moves once. A failure in one rider is logged and the
        rider is reset to idle so that the rest of the system keeps running.
        """
        self.simulated_time += 1
        globalvar.set_value("simulated_time", self.simulated_time)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:
                logger.exception("Rider %s failed during tick; recovering", rider.rider_id)
                self._recover_rider(rider)

    @staticmethod
    def _recover_rider(rider):
        """Restore a rider to a consistent idle state after an error."""
        if rider.current_order is not None:
            rider.current_order.status = "assigned"
        rider.current_order = None
        rider.state = IDLE
        rider.path = []
        rider.special_case = False

    def stop(self):
        """Request that the main loop terminate."""
        self.running_state = False


def init_system(config_path=None):
    """Initialise global variables and create the system manager.

    Args:
        config_path: Optional path to a JSON configuration file.

    Returns:
        The initialised SystemManager.
    """
    cfg = app_config.load_config(config_path)
    globalvar._init()
    globalvar.set_value("config", cfg)
    globalvar.set_value("simulated_time", 0)
    system_manager = SystemManager(cfg)
    globalvar.set_value("system", system_manager)
    logger.info("System initialised with funds=%s", system_manager.funds)
    return system_manager
