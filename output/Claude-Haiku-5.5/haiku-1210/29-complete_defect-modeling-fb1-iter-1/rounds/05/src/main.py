"""Entry point for the food delivery dispatch simulator.

Run with: ``python src/main.py [config.json]``
"""

import logging
import os
import sys

import globalvar
from config import load_config
from display import DisplayManager
from grid import cell_index
from input_manager import CommandError, HELP_TEXT, InputManager
from path_planner import PathPlanner
from persistence import save_state
from system import init_system

logger = logging.getLogger("dispatch.main")

DEFAULT_CONFIG_PATH = "dispatch_config.json"


def setup_logging(config):
    """Configure logging to the configured log file (falls back to stderr)."""
    level_name = str(config.get("log_level", "INFO")).upper()
    level = getattr(logging, level_name, logging.INFO)
    fmt = "%(asctime)s %(levelname)s %(name)s: %(message)s"
    try:
        logging.basicConfig(filename=config["log_file"], level=level, format=fmt)
    except OSError:
        logging.basicConfig(level=level, format=fmt)


class Dispatcher:
    """Application controller tying input, system and display together.

    Attributes:
        system: The SystemManager.
        display: The DisplayManager.
        inputs: The InputManager.
        planner: PathPlanner used for route previews.
        config: Configuration dict.
    """

    def __init__(self, system, display, inputs, planner, config, out=print):
        self.system = system
        self.display = display
        self.inputs = inputs
        self.planner = planner
        self.config = config
        self.out = out

    def run(self):
        """Run the main loop. Each iteration is one command plus one tick."""
        self.out("Food Delivery Dispatch Simulator - type 'help' for commands.")
        while globalvar.get_value("is_running"):
            prompt = f"[tick {self.system.current_tick}] > "
            try:
                line = self.inputs.read_line(prompt)
            except (EOFError, KeyboardInterrupt):
                self.out("")
                self.system.shutdown()
                break
            try:
                line = self.inputs.expand_repeat(line)
                command, args = self.inputs.parse_command(line)
                if command is not None:
                    self.inputs.record(line)
                    self.dispatch(command, args)
            except CommandError as exc:
                self.out(f"Error: {exc}")
            except Exception as exc:  # keep the simulator alive
                logger.exception("command failed: %s", line)
                self.out(f"Unexpected error: {exc}. The system state has been preserved.")
            if globalvar.get_value("is_running"):
                self.system.tick()

    def dispatch(self, command, args):
        """Execute a canonical command name."""
        handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "step": self.cmd_step,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
        }
        handler = handlers.get(command)
        if handler is None:
            raise CommandError(f"Unsupported command '{command}'.")
        if command in ("start", "step"):
            handler(args)
        else:
            handler()

    def cmd_start(self, args):
        """Create an order and show the assigned rider's route."""
        if args:
            coords = self.inputs.parse_coordinates(args)
        else:
            coords = self.inputs.prompt_coordinates()
        rx, ry, cx, cy = coords
        order, rider, new_riders = self.system.submit_order([rx, ry], [cx, cy])

        self.out(f"Order #{order.id} created at tick {order.start_time}.")
        self.out(f"  Restaurant: input ({rx}, {ry}) -> grid cell "
                 f"({cell_index(rx)}, {cell_index(ry)}), center {order.res_center}")
        self.out(f"  Customer:   input ({cx}, {cy}) -> grid cell "
                 f"({cell_index(cx)}, {cell_index(cy)}), center {order.cus_center}")
        if new_riders:
            ids = ", ".join(str(r.rider_id) for r in new_riders)
            self.out(f"  New rider(s) recruited: {ids}")
        else:
            threshold = self.system.settings["recruit_threshold"]
            self.out(f"  No new rider recruited (funds {self.system.funds}, "
                     f"threshold {threshold}).")
        if rider is None:
            self.out("  No rider available; the order is pending assignment.")
            return
        self.out(f"  Assigned to rider {rider.rider_id}.")
        route = self.planner.plan_sequence(
            (rider.x, rider.y), [order.res_center, order.cus_center], rider.speed)
        self.out("  " + self.display.format_route(rider, route))
        points = [(rider.x, rider.y)] + [(w.x, w.y) for w in route.waypoints]
        self.out(self.display.render_map(self.system.riders, [order], points))
        self.out(self.display.legend())

    def cmd_status(self):
        """Show the system status snapshot."""
        self.out(self.display.format_status(self.system))

    def cmd_orders(self):
        """Show details for all orders."""
        self.out(self.display.format_orders(self.system.order_manager.orders))

    def cmd_riders(self):
        """Show status-change events for all riders."""
        self.out(self.display.format_riders(self.system.riders))

    def cmd_map(self):
        """Show the ASCII map with riders and active orders."""
        self.out(self.display.render_map(self.system.riders,
                                         self.system.order_manager.orders))
        self.out(self.display.legend())

    def cmd_step(self, args):
        """Advance the simulation by several ticks."""
        steps = self.inputs.parse_steps(args)
        for _ in range(steps):
            self.system.tick()
        self.out(f"Advanced {steps} tick(s). Current tick: {self.system.current_tick}.")

    def cmd_history(self):
        """Show previously entered commands."""
        if not self.inputs.command_history:
            self.out("No commands entered yet.")
            return
        for index, line in enumerate(self.inputs.command_history, start=1):
            self.out(f"  {index:>3}: {line}")

    def cmd_help(self):
        """Show the help text."""
        self.out(HELP_TEXT)

    def cmd_quit(self):
        """Stop the main loop."""
        self.system.shutdown()
        self.out("Goodbye.")


def main(argv=None):
    """Program entry point.

    Args:
        argv: Command-line arguments (argv[0] is the program name).

    Returns:
        Process exit code.
    """
    argv = list(sys.argv if argv is None else argv)
    config_path = argv[1] if len(argv) > 1 else DEFAULT_CONFIG_PATH
    config = load_config(config_path)
    setup_logging(config)
    system = init_system(config)
    app = Dispatcher(system, DisplayManager(), InputManager(), PathPlanner(), config)
    try:
        app.run()
    finally:
        if save_state(system, config["save_file"]):
            print(f"State saved to {os.path.abspath(config['save_file'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
