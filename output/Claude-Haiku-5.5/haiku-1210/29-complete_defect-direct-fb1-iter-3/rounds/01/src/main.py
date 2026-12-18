"""Entry point: interactive command-line loop for the dispatch simulator."""

import logging
import sys

import globalvar
from display import DisplayManager
from input_manager import InputManager
from order_model import to_cell_index
from path_planner import PathPlanner
from system import SystemManager

LOG_FILE = "dispatch.log"
CONFIG_FILE = "config.json"
DEFAULT_STATE_FILE = "dispatch_state.json"
MAX_TICKS_PER_COMMAND = 1000

BANNER = ("Food Delivery Order Dispatch System\n"
          "Type 'help' for commands. Map is 8x8 over 0-800 units.")

logger = logging.getLogger("dispatch.main")


def setup_logging(log_file=LOG_FILE):
    """Configure file logging for debugging and auditing.

    Args:
        log_file: Path of the log file.
    """
    logging.basicConfig(
        filename=log_file,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


class Application:
    """Connects the system, display and input components to commands."""

    def __init__(self, config_path=CONFIG_FILE, reader=input, out=print):
        """Create the application.

        Args:
            config_path: Optional JSON configuration file.
            reader: Line reader (defaults to ``input``).
            out: Output function (defaults to ``print``).
        """
        self.system = SystemManager(config_path)
        self.display = DisplayManager()
        self.inputs = InputManager(reader)
        self.out = out
        self.handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "save": self.cmd_save,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
        }

    def run(self):
        """Run the main loop until quit or end of input."""
        self.out(BANNER)
        while self.system.is_running:
            try:
                command, args = self.inputs.read_command()
            except EOFError:
                self.out("")
                break
            except ValueError as exc:
                self.out(f"Error: {exc}")
                continue
            if command is None:
                continue
            try:
                self.handlers[command](args)
            except ValueError as exc:
                self.out(f"Error: {exc}")
            except Exception:  # Keep the simulator alive on unexpected faults.
                logger.exception("Unexpected error handling '%s'", command)
                self.out("Unexpected internal error; state preserved. "
                         "See dispatch.log.")

    def cmd_start(self, args):
        """Handle the 'start' command: create and assign an order."""
        rx, ry, cx, cy = self.inputs.read_order_coordinates(args)
        order = self.system.submit_order([rx, ry], [cx, cy])
        self.out(f"Order #{order.id} created at {self.system.snapshot()['tick']}"
                 f" (tick).")
        self.out(f"Restaurant ({rx}, {ry}) -> grid cell "
                 f"({to_cell_index(rx)}, {to_cell_index(ry)}), "
                 f"centre {order.res_pos}")
        self.out(f"Customer   ({cx}, {cy}) -> grid cell "
                 f"({to_cell_index(cx)}, {to_cell_index(cy)}), "
                 f"centre {order.cus_pos}")
        if self.system.last_recruited:
            new_riders = self.system.riders[-self.system.last_recruited:]
            ids = ", ".join(f"#{r.rider_id}" for r in new_riders)
            self.out(f"New rider added: {ids}")
        else:
            self.out("No new rider added.")
        if order.status == "pending":
            self.out(f"No rider available. Order #{order.id} is queued "
                     f"(funds: {self.system.funds}).")
            return
        rider = self.system.find_rider(order.rider_id)
        route = PathPlanner.plan_route(rider.position,
                                       [order.res_pos, order.cus_pos])
        self.out(f"Order #{order.id} assigned to rider #{rider.rider_id}.")
        self.out(self.display.render_route(
            rider.position, route, rider.speed,
            riders=self.system.riders, orders=[order]))

    def cmd_status(self, _args):
        """Handle 'status': print funds, tick and every rider."""
        self.out(self.display.render_status(self.system.snapshot()))

    def cmd_orders(self, _args):
        """Handle 'orders': print all order details."""
        self.out(self.display.render_orders(
            self.system.order_manager.order_records()))

    def cmd_riders(self, _args):
        """Handle 'riders': print every rider's status change log."""
        self.out(self.display.render_rider_logs(self.system.riders))

    def cmd_map(self, _args):
        """Handle 'map': print the ASCII map."""
        self.out(self.display.render_map(
            self.system.riders, globalvar.get_value("orders", [])))

    def cmd_tick(self, args):
        """Handle 'tick [n]': advance the simulation."""
        count = 1
        if args:
            if not args[0].isdigit():
                raise ValueError("Tick count must be a positive integer.")
            count = int(args[0])
        if not 1 <= count <= MAX_TICKS_PER_COMMAND:
            raise ValueError(f"Tick count must be 1-{MAX_TICKS_PER_COMMAND}.")
        for _ in range(count):
            self.system.tick()
        self.out(f"Advanced {count} tick(s). Current tick: "
                 f"{globalvar.get_value('tick', 0)}.")

    def cmd_save(self, args):
        """Handle 'save [file]': persist state to JSON."""
        path = args[0] if args else DEFAULT_STATE_FILE
        if self.system.save_state(path):
            self.out(f"State saved to {path}.")
        else:
            self.out(f"Could not save state to {path}. See dispatch.log.")

    def cmd_history(self, _args):
        """Handle 'history': print recent commands."""
        recent = self.inputs.history[-20:]
        if not recent:
            self.out("No command history.")
            return
        start_index = len(self.inputs.history) - len(recent) + 1
        for offset, line in enumerate(recent):
            self.out(f"{start_index + offset:>4}  {line}")

    def cmd_help(self, _args):
        """Handle 'help': print the command list."""
        self.out(self.display.render_help())

    def cmd_quit(self, _args):
        """Handle 'quit'/'exit': stop the main loop."""
        self.system.stop()
        self.out("Goodbye.")


def main():
    """Program entry point."""
    setup_logging()
    try:
        app = Application()
        app.run()
    except KeyboardInterrupt:
        print("\nInterrupted. Goodbye.")
        return 0
    except Exception:
        logger.exception("Fatal error")
        print("A fatal error occurred. See dispatch.log.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
