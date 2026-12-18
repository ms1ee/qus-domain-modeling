"""Command line interface reading commands line by line from stdin."""
import shlex
import sys

from distributed_fs import settings
from distributed_fs.client import Client
from distributed_fs.exceptions import FSError
from distributed_fs.proxy import Proxy

HELP_LINES = [
    "Commands:",
    "  init                                 Initialize directories and configuration",
    "  login <username> <password>          Log in",
    "  logout                               Log out",
    "  create <filename> <permission>       Create a file (full|writable|readonly|private)",
    "  read <filename>                      Read a file",
    '  write <filename> "<content>"         Write a file',
    "  delete <filename>                    Delete a file",
    "  search <keyword>                     Search local cache and storage servers",
    "  ls [username]                        List a user's files and their distribution",
    "  clear-cache                          Clear the local cache",
    "  integrity                            Check integrity of all replicas",
    "  status                               Show system status",
    "  config                               Show system configuration",
    "  cleanup                              Delete all user data (config/ is kept)",
    "  exit                                 Exit the system",
]


def _is_tty(stream):
    try:
        return stream.isatty()
    except (AttributeError, ValueError):
        return False


class CommandLineInterface:
    def __init__(self, proxy=None):
        self.proxy = proxy if proxy is not None else Proxy()
        self.client = Client(self.proxy)
        self.running = True
        self.commands = {
            "help": self._cmd_help,
            "init": self._cmd_init,
            "login": self._cmd_login,
            "logout": self._cmd_logout,
            "create": self._cmd_create,
            "read": self._cmd_read,
            "write": self._cmd_write,
            "delete": self._cmd_delete,
            "search": self._cmd_search,
            "ls": self._cmd_ls,
            "clear-cache": self._cmd_clear_cache,
            "integrity": self._cmd_integrity,
            "status": self._cmd_status,
            "config": self._cmd_config,
            "cleanup": self._cmd_cleanup,
            "exit": self._cmd_exit,
        }

    # ----- main loop --------------------------------------------------------
    def run(self, stream=None):
        stream = stream if stream is not None else sys.stdin
        interactive = _is_tty(stream)
        try:
            while self.running:
                if interactive:
                    print("> ", end="", flush=True)
                line = stream.readline()
                if line == "":
                    break
                line = line.strip()
                if line:
                    self.execute(line)
        finally:
            self.shutdown()
        return 0

    def execute(self, line):
        try:
            parts = shlex.split(line, posix=True)
        except ValueError as exc:
            self._out(f"Error: invalid command syntax: {exc}")
            return
        if not parts:
            return
        command, args = parts[0].lower(), parts[1:]
        handler = self.commands.get(command)
        if handler is None:
            self._out(f"Unknown command: {command}. Type 'help' for available commands.")
            return
        try:
            handler(args)
        except FSError as exc:
            self._out(str(exc))
        except Exception as exc:  # keep the interactive loop alive
            self._out(f"Error: {exc}")

    def shutdown(self):
        if self.client.session_id is not None:
            try:
                self.client.logout()
            except FSError:
                pass

    # ----- helpers ----------------------------------------------------------
    def _out(self, text=""):
        print(text, flush=True)

    def _usage(self, text):
        self._out(f"Usage: {text}")

    # ----- command handlers -------------------------------------------------
    def _cmd_help(self, args):
        for line in HELP_LINES:
            self._out(line)

    def _cmd_init(self, args):
        settings.initialize_system()
        self._out("System initialized.")

    def _cmd_login(self, args):
        if len(args) != 2:
            return self._usage("login <username> <password>")
        username, password = args
        self.client.login(username, password)
        self._out(f"Login successful. Welcome, {username}.")

    def _cmd_logout(self, args):
        if self.client.session_id is None:
            self._out("Not logged in.")
            return
        self.client.logout()
        self._out("Logged out.")

    def _cmd_create(self, args):
        if len(args) != 2:
            return self._usage("create <filename> <permission>")
        self.client.create_file(args[0], args[1])
        self._out("File created successfully.")

    def _cmd_read(self, args):
        if len(args) != 1:
            return self._usage("read <filename>")
        self._out(self.client.read_file(args[0]))

    def _cmd_write(self, args):
        if len(args) < 2:
            return self._usage('write <filename> "<content>"')
        file_name = args[0]
        content = " ".join(args[1:])
        self.client.write_file(file_name, content)
        self._out("File written successfully.")

    def _cmd_delete(self, args):
        if len(args) != 1:
            return self._usage("delete <filename>")
        self.client.delete_file(args[0])
        self._out("File deleted successfully.")

    def _cmd_search(self, args):
        if len(args) != 1:
            return self._usage("search <keyword>")
        result = self.client.search(args[0])
        self._out("Local cache matches:")
        for name in result["cache"]:
            self._out(f"  {name}")
        if not result["cache"]:
            self._out("  (none)")
        self._out("Storage server matches:")
        for item in result["storage"]:
            self._out(
                f"  {item['file_name']} owner={item['owner']} "
                f"permission={item['permission']} "
                f"locations={','.join(item['locations'])} "
                f"readable={'yes' if item['readable'] else 'no'}"
            )
        if not result["storage"]:
            self._out("  (none)")

    def _cmd_ls(self, args):
        if len(args) > 1:
            return self._usage("ls [username]")
        username = args[0] if args else None
        entries = self.client.list_files(username)
        if not entries:
            self._out("No files found.")
            return
        self._out("Name | Owner | Permission | Size(bytes) | Created | Locations | Distribution")
        for entry in entries:
            self._out(
                f"{entry['file_name']} | {entry['owner']} | {entry['permission']} | "
                f"{entry['size']} | {entry['created']} | "
                f"{','.join(entry['locations'])} | {entry['distribution']}"
            )

    def _cmd_clear_cache(self, args):
        self.client.clear_cache()
        self._out("Cache cleared.")

    def _cmd_integrity(self, args):
        report = self.client.integrity_check()
        if not report:
            self._out("No files to check.")
            return
        for item in report:
            replicas = ", ".join(f"{sid}={state}" for sid, state in item["replicas"].items())
            self._out(f"{item['identifier']}: {item['status']} ({replicas})")

    def _cmd_status(self, args):
        status = self.proxy.status()
        active = status["active_clients"]
        self._out(f"Active clients: {len(active)}")
        for item in active:
            self._out(
                f"  {item['client_id']} user={item['username']} "
                f"session={item['session_id']} pid={item['pid']} status={item['login_status']}"
            )
        self._out("Storage servers:")
        for server in status["storage_servers"]:
            self._out(f"  {server['server_id']}: {server['status']} ({server['path']})")
        self._out("File distribution:")
        if not status["files"]:
            self._out("  (no files)")
        for item in status["files"]:
            self._out(
                f"  {item['owner']}_{item['file_name']}: {','.join(item['locations'])}"
            )
        self._out(
            f"Local cache: hits={self.client.cache_hits} "
            f"misses={self.client.cache_misses} "
            f"hit_rate={self.client.hit_rate():.0%}"
        )

    def _cmd_config(self, args):
        config = self.proxy.config()
        self._out(f"Storage server count: {config['storage_server_count']}")
        self._out(f"Maximum client count: {config['max_clients']}")
        self._out(f"Cache capacity limit: {config['cache_size']} files")
        self._out(f"Operation timeout: {config['operation_timeout']} seconds")

    def _cmd_cleanup(self, args):
        self.proxy.cleanup()
        self.client.clear_cache()
        self._out("System cleanup completed.")

    def _cmd_exit(self, args):
        self.running = False
        self._out("Exiting system.")


def main():
    cli = CommandLineInterface()
    try:
        return cli.run(sys.stdin)
    except KeyboardInterrupt:
        return 0
