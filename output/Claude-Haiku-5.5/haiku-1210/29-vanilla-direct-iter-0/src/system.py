"""System-level state management.

``SystemManager`` owns funds, rider recruitment, the simulation clock and
consistency checks.  ``init_system`` resets the global state and loads the
configuration.
"""

import json
import logging

import config
import globalvar
from rider import Rider, STATE_IDLE

logger = logging.getLogger("dispatch.system")


class SystemManager:
    """Manage funds, riders, recruitment and the simulated clock."""

    def __init__(self):
        """Create a manager bound to the current global state."""
        self.recruit_cost = int(config.setting("recruit_cost"))
        self.recruit_threshold = int(config.setting("recruit_threshold"))

    @property
    def funds(self):
        """Current system funds."""
        return globalvar.get_value("funds", 0)

    @funds.setter
    def funds(self, value):
        globalvar.set_value("funds", value)

    @property
    def riders(self):
        """The list of riders."""
        return globalvar.get_value("riders", [])

    @property
    def current_tick(self):
        """Current simulated tick."""
        return globalvar.get_value("tick", 0)

    def is_running(self):
        """Return True while the main loop should continue."""
        return bool(globalvar.get_value("running", True))

    def stop(self):
        """Request termination of the main loop."""
        globalvar.set_value("running", False)

    def get_rider(self, rider_id):
        """Return the rider with ``rider_id`` or None.

        Args:
            rider_id: Identifier to look up.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def idle_riders(self):
        """Return riders that are idle and have no queued orders."""
        return [r for r in self.riders if r.is_idle()]

    def pending_orders(self):
        """Return orders that have not yet been picked up."""
        return [o for o in globalvar.get_value("orders", []) if o.is_pending()]

    def should_recruit(self):
        """Return True when a new rider should be recruited.

        Recruitment happens when funds are at least the threshold and the
        number of pending orders exceeds the number of idle riders.
        """
        return (
            self.funds >= self.recruit_threshold
            and len(self.pending_orders()) > len(self.idle_riders())
        )

    def recruit_rider(self):
        """Create a new idle rider and deduct the recruitment cost.

        Returns:
            The new Rider, or None if funds are insufficient.
        """
        if self.funds < self.recruit_cost:
            return None
        rider_id = globalvar.increment("rider_id_counter")
        self.funds = self.funds - self.recruit_cost
        rider = Rider(rider_id)
        self.riders.append(rider)
        logger.info("Recruited rider %s; funds now %s", rider_id, self.funds)
        return rider

    def recruit_if_needed(self):
        """Recruit a rider if the recruitment trigger is met.

        Returns:
            The new Rider, or None if no rider was recruited.
        """
        if self.should_recruit():
            return self.recruit_rider()
        return None

    def tick(self):
        """Advance the simulated clock by one tick and move all riders.

        Exceptions raised by a rider are logged and the rider is recovered so
        that the rest of the system keeps running.
        """
        globalvar.increment("tick")
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # pragma: no cover - defensive recovery path
                logger.exception("Rider %s failed during tick; recovering", rider.rider_id)
                rider.recover()

    def run_ticks(self, count):
        """Advance the simulation by ``count`` ticks.

        Args:
            count: Number of ticks to simulate.

        Returns:
            The number of ticks simulated.
        """
        for _ in range(count):
            self.tick()
        return count

    def check_consistency(self):
        """Check the system state for inconsistencies.

        Returns:
            List of human readable problem descriptions; empty when consistent.
        """
        issues = []
        ids = [r.rider_id for r in self.riders]
        if len(ids) != len(set(ids)):
            issues.append("duplicate rider IDs detected")
        for rider in self.riders:
            if rider.state != STATE_IDLE and not rider.orders:
                issues.append(f"rider {rider.rider_id} is busy without orders")
            for order in rider.orders:
                if order.status == "completed":
                    issues.append(f"rider {rider.rider_id} still holds completed order {order.id}")
                if order.rider_id != rider.rider_id:
                    issues.append(f"order {order.id} is held by rider {rider.rider_id} but assigned to {order.rider_id}")
        for order in self.pending_orders():
            if order.rider_id is not None and self.get_rider(order.rider_id) is None:
                issues.append(f"order {order.id} references missing rider {order.rider_id}")
        return issues

    def recover_state(self):
        """Repair inconsistent state after an unexpected error.

        Returns:
            List of actions taken.
        """
        actions = []
        for rider in self.riders:
            before = (rider.state, len(rider.orders))
            rider.recover()
            if before != (rider.state, len(rider.orders)):
                actions.append(f"repaired rider {rider.rider_id}")
        return actions

    def to_dict(self):
        """Return a JSON-serialisable snapshot of the system state.

        Returns:
            Dictionary with funds, tick, riders, orders and configuration.
        """
        return {
            "funds": self.funds,
            "tick": self.current_tick,
            "running": self.is_running(),
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in globalvar.get_value("orders", [])],
            "config": dict(globalvar.get_value("config", {}) or {}),
        }

    def save_state(self, path):
        """Write the system snapshot to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)


def init_system(config_path=None):
    """Initialise global state and return a configured SystemManager.

    Args:
        config_path: Optional JSON configuration file path.

    Returns:
        A SystemManager instance.
    """
    globalvar._init()
    cfg = config.load_config(config_path)
    globalvar.set_value("config", cfg)
    globalvar.set_value("funds", cfg["start_funds"])
    logging.getLogger("dispatch").setLevel(getattr(logging, str(cfg["log_level"]).upper(), logging.WARNING))
    return SystemManager()
