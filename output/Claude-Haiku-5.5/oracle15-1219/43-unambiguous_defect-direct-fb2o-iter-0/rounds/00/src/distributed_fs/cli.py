"""Command line interface: reads commands from stdin and dispatches them."""

import re
import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.config import PERMISSION_LEVELS
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>
  logout
  create <filename> <permission>     permission: full | writable | readonly | private
  read <filename>
  write <filename> "<content>"
  delete <filename>
  search <keyword>
  ls [username]
  clear-cache
  integrity
  status
  config
  init
  cleanup
  help
  exit"""


def _unquote(text):
    text = text.strip()
    if len(text) >= 2 and text[0] == '"' and text[-1] == '"':
        text = text[1:-1]
    return text.replace('\\n', '\n').replace('\\"', '"')


def parse_command(line):
    """Split a command line into (command, arguments)."""
    match = re.match(r"^(\S+)\s*(.*)$", line)
    command = match.group(1).lower()
    rest = match.group(2)
    if command == "write":
        m = re.match(r"^(\S+)\s+(.*)$", rest)
        if not m:
            raise ValueError('Usage: write <filename> "<content>"')
        return command, [m.group(1), _unquote(m.group(2))]
    if not rest.strip():
        return command, []
    try:
        return command, shlex.split(rest)
    except ValueError:
        raise ValueError("Invalid command syntax.")


def format_replicas(replicas):
    return ", ".join(f"{server}={state}" for server, state in sorted(replicas.items()))


class CommandInterpreter:
    """Executes commands line by line."""

    def __init__(self, proxy, client, out=None):
        self.proxy = proxy
        self.client = client
        self.out = out or sys.stdout
        self._handlers = {
            "help": self._cmd_help,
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
            "init": self._cmd_init,
            "cleanup": self._cmd_cleanup,
        }

    def _print(self, text=""):
        print(text, file=self.out, flush=True)

    def run(self, lines):
        try:
            for raw in lines:
                line = raw.strip()
                if not line:
                    continue
                if not self.execute(line):
                    break
        except KeyboardInterrupt:
            pass
        finally:
            self.shutdown()
        return 0

    def shutdown(self):
        if self.client.session_id:
            try:
                self.client.logout()
            except FSError:
                pass

    def execute(self, line):
        """Execute one command. Returns False when the system should exit."""
        try:
            command, args = parse_command(line)
        except ValueError as exc:
            self._print(str(exc))
            return True
        if command in ("exit", "quit"):
            return False
        handler = self._handlers.get(command)
        if handler is None:
            self._print(f"Unknown command: {command}. Type 'help' for available commands.")
            return True
        try:
            handler(args)
        except FSError as exc:
            self._print(exc.message)
        except OSError as exc:
            self._print(f"Error: {exc}")
        return True

    # ----- helpers -------------------------------------------------------
    def _expect(self, args, low, high, usage):
        if len(args) < low or len(args) > high:
            raise FSError(usage)

    # ----- handlers ------------------------------------------------------
    def _cmd_help(self, args):
        self._print(HELP_TEXT)

    def _cmd_login(self, args):
        self._expect(args, 2, 2, "Usage: login <username> <password>")
        if self.client.session_id:
            self._print(f"Already logged in as {self.client.username}.")
            return
        username, password = args
        self.client.login(username, password)
        self._print(f"Login successful. Welcome, {username}!")

    def _cmd_logout(self, args):
        if not self.client.session_id:
            self._print("Not logged in.")
            return
        self.client.logout()
        self._print("Logged out.")

    def _cmd_create(self, args):
        self._expect(args, 2, 2, "Usage: create <filename> <permission>")
        file_name, permission = args[0], args[1].lower()
        if permission not in PERMISSION_LEVELS:
            raise FSError("Invalid permission. Use full, writable, readonly or private.")
        self.client.create_file(file_name, permission)
        self._print("File created successfully.")

    def _cmd_read(self, args):
        self._expect(args, 1, 1, "Usage: read <filename>")
        file_name = args[0]
        content = self.client.read_file(file_name)
        self._print(content)
        try:
            info = self.client.file_info(file_name)
            self._print(
                f"[{info['name']} | owner: {info['owner']} | permission: {info['permission']} | "
                f"size: {info['size']} bytes | replicas: {format_replicas(info['replicas'])}]"
            )
        except FSError:
            pass

    def _cmd_write(self, args):
        self._expect(args, 2, 2, 'Usage: write <filename> "<content>"')
        file_name, content = args
        self.client.write_file(file_name, content)
        self._print("File written successfully.")

    def _cmd_delete(self, args):
        self._expect(args, 1, 1, "Usage: delete <filename>")
        self.client.delete_file(args[0])
        self._print("File deleted successfully.")

    def _cmd_search(self, args):
        self._expect(args, 1, 1, "Usage: search <keyword>")
        result = self.client.search(args[0])
        self._print("Local cache matches:")
        if not result["cache"]:
            self._print("  (none)")
        for name in result["cache"]:
            self._print(f"  {name}")
        self._print("Storage server matches:")
        if not result["servers"]:
            self._print("  (none)")
        for item in result["servers"]:
            access = "yes" if item["readable"] else "no"
            self._print(
                f"  {item['identifier']} | owner={item['owner']} | permission={item['permission']} "
                f"| locations={', '.join(item['servers'])} | readable={access}"
            )

    def _cmd_ls(self, args):
        self._expect(args, 0, 1, "Usage: ls [username]")
        owner = args[0] if args else self.client.username
        if not self.client.session_id:
            raise FSError("Please login first.")
        files = self.proxy.list_files(self.client.session_id, owner)
        self._print(f"Files of {owner}:")
        if not files:
            self._print("  (no files)")
        for item in files:
            self._print(
                f"  {item['name']} | permission={item['permission']} | size={item['size']} bytes "
                f"| replicas: {format_replicas(item['replicas'])}"
            )

    def _cmd_clear_cache(self, args):
        self.client.clear_cache()
        self._print("Cache cleared.")

    def _cmd_integrity(self, args):
        results = self.proxy.integrity_check(self.client.session_id)
        if not results:
            self._print("No files to check.")
            return
        for item in results:
            self._print(
                f"{item['identifier']} | status={item['status']} | "
                f"consistent={'yes' if item['consistent'] else 'no'} | "
                f"replicas: {format_replicas(item['replicas'])}"
            )

    def _cmd_status(self, args):
        status = self.proxy.status(self.client.session_id)
        self._print("Active clients:")
        if not status["clients"]:
            self._print("  (none)")
        for client in status["clients"]:
            self._print(
                f"  {client['session_id']} | user={client['username']} | "
                f"pid={client['pid']} | since={client['login_time']}"
            )
        self._print("Storage servers:")
        for name, info in status["servers"].items():
            self._print(f"  {name}: {info['status']} | files={info['files']}")
        self._print("File distribution:")
        if not status["distribution"]:
            self._print("  (no files)")
        for item in status["distribution"]:
            self._print(
                f"  {item['identifier']} (owner={item['owner']}): {format_replicas(item['replicas'])}"
            )

    def _cmd_config(self, args):
        cfg = self.proxy.get_config()
        servers = cfg.get("storage_servers", [])
        self._print(f"Storage servers: {len(servers)} ({', '.join(servers)})")
        self._print(f"Maximum clients: {cfg.get('max_clients')}")
        self._print(f"Cache capacity limit: {cfg.get('cache_size')} files")
        self._print(f"Operation timeout: {cfg.get('operation_timeout')} seconds")

    def _cmd_init(self, args):
        self.proxy.init_system()
        self._print("System initialized.")

    def _cmd_cleanup(self, args):
        self.proxy.cleanup_system()
        self.client.clear_cache()
        self._print("System cleaned up.")


def main(argv=None):
    proxy = Proxy()
    client = Client(proxy)
    interpreter = CommandInterpreter(proxy, client)
    return interpreter.run(sys.stdin)
