"""System bootstrap: resets global state to the initial simulator values."""

import config
import globalvar


def init_system():
    """Initialise global variables and core simulator state.

    Sets the rider list to empty, the rider ID counter to 0, the running flag
    to True, the simulated time to 0 and the funds to the configured initial
    amount. No rider is created here; riders are recruited automatically when
    funds reach the recruitment threshold.
    """
    globalvar._init()
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("system_running", True)
    globalvar.set_value("funds", int(config.PARAMS["initial_funds"]))
    globalvar.set_value("tick", 0)
    globalvar.set_value("orders", [])
    globalvar.set_value("completed_orders", [])
