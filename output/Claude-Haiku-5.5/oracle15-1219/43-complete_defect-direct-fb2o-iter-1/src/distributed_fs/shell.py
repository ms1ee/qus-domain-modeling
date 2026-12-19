"""Command line interface reading commands line by line from stdin."""
import os
import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.errors import DFSError
from distributed_fs.permissions import LEVELS
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>        Log in as a user
  logout                             Log out the current user
  create <filename> <permission>     Create a file (full, writable, readonly, private)
  read <filename>                    Read a file (local cache is checked first)
  write <filename> "<content>"       Write text content to a file
  delete <filename>                  Delete a file
  search <keyword>                   Search local cache and storage servers by name
  ls [username]                      List a user's files and their distribution
  clear-cache                        Clear the local cache
  integrity                          Check and repair replica integrity
  status                             Show clients, storage servers and file distribution
  config                             Show core system configuration
  init                               Initialize system directories and configuration
  cleanup                            Delete all user data (config/ is kept)
  help                               Show this help
  logout / exit                      Leave the system"""


class Shell:
    """Reads and executes commands until exit or end of input."""

    def __init__(self, input_stream=None):
        self.input_stream = input_stream if input_stream is not None else sys.stdin
        self.proxy = Proxy()
        self.client = Client(self.proxy)
        self.running = True
        self._commands = {
            "login": self.cmd_login,
            "logout": self.cmd_logout,
            "create": self.cmd_create,
            "read": self.cmd_read,
            "write": self.cmd_write,
            "delete": self.cmd_delete,
            "search": self.cmd_search,
            "ls": self.cmd_ls,
            "clear-cache": self.cmd_clear_cache,
            "integrity": self.cmd_integrity,
            "status": self.cmd_status,
            "config": self.cmd_config,
            "init": self.cmd_init,
            "cleanup": self.cmd_cleanup,
            "help": self.cmd_help,
            "exit": self.cmd_exit,
        }

    # ----- main loop ---------------------------------------------------------

    def run(self):
        interactive = False
        try:
            interactive = bool(self.input_stream.isatty())
        except (AttributeError, ValueError):
            interactive = False
        try:
            while self.running:
                if interactive:
                    print("dfs> ", end="", flush=True)
                line = self.input_stream.readline()
                if line == "":
                    break
                line = line.strip()
                if not line:
                    continue
                self.execute(line)
        except KeyboardInterrupt:
            print()
        finally:
            self._shutdown()
        return 0

    def _shutdown(self):
        if self.client.session_id:
            try:
                self.proxy.logout(self.client.session_id)
            except DFSError:
                pass
            self.client.detach()

    def execute(self, line):
        try:
            tokens = shlex.split(line)
        except ValueError:
            print("Error: unmatched quote in command.")
            return
        if not tokens:
            return
        name = tokens[0].lower()
        args = tokens[1:]
        handler = self._commands.get(name)
        if handler is None:
            print(f"Unknown command: {name}. Type 'help' for a list of commands.")
            return
        try:
            handler(args)
        except DFSError as exc:
            print(str(exc))
        except OSError as exc:
            print(f"System error: {exc}")

    # ----- helpers -----------------------------------------------------------

    def _require_login(self):
        if not self.client.session_id:
            raise DFSError("Not logged in. Please use the login command.")
        return self.client.session_id

    @staticmethod
    def _usage(text):
        raise DFSError(f"Usage: {text}")

    # ----- commands ----------------------------------------------------------

    def cmd_login(self, args):
        if len(args) != 2:
            self._usage("login <username> <password>")
        if self.client.session_id:
            raise DFSError(f"Already logged in as {self.client.username}. Please logout first.")
        username, password = args
        session_id = self.proxy.login(username, password, self.client.client_id)
        self.client.attach(session_id, username)
        print(f"Login successful. Welcome, {username}!")

    def cmd_logout(self, args):
        session_id = self._require_login()
        self.proxy.logout(session_id)
        self.client.detach()
        print("Logged out.")

    def cmd_create(self, args):
        if len(args) != 2:
            self._usage("create <filename> <permission>")
        session_id = self._require_login()
        file_name, permission = args
        if permission not in LEVELS:
            raise DFSError("Invalid permission. Choose one of: full, writable, readonly, private.")
        print(self.client.create_file(file_name, permission))

    def cmd_read(self, args):
        if len(args) != 1:
            self._usage("read <filename>")
        self._require_login()
        print(self.client.read_file(args[0]))

    def cmd_write(self, args):
        if len(args) < 2:
            self._usage('write <filename> "<content>"')
        self._require_login()
        content = " ".join(args[1:])
        print(self.client.write_file(args[0], content))

    def cmd_delete(self, args):
        if len(args) != 1:
            self._usage("delete <filename>")
        self._require_login()
        print(self.client.delete_file(args[0]))

    def cmd_search(self, args):
        if len(args) != 1:
            self._usage("search <keyword>")
        session_id = self._require_login()
        keyword = args[0]
        results = self.proxy.search_files(session_id, keyword)
        seen = set()
        for row in results:
            seen.add(row["name"])
            cached = " [cached]" if row["name"] in self.client.cache_queue else ""
            servers = ",".join(row["servers"]) or "-"
            print(f"{row['name']}  owner={row['owner']}  permission={row['permission']}  "
                  f"storage={servers}{cached}")
        for name in self.client.cache_queue:
            if keyword.lower() in name.lower() and name not in seen:
                print(f"{name}  [local cache only]")
                seen.add(name)
        if not seen:
            print("No matching files found.")

    def cmd_ls(self, args):
        if len(args) > 1:
            self._usage("ls [username]")
        session_id = self._require_login()
        rows = self.proxy.list_files(session_id, args[0] if args else None)
        if not rows:
            print("No files found.")
            return
        for row in rows:
            replicas = ", ".join(f"{server}={state}" for server, state in row["replicas"].items())
            print(f"{row['name']}  owner={row['owner']}  permission={row['permission']}  "
                  f"size={row['size']}B  replicas: {replicas}")

    def cmd_clear_cache(self, args):
        self._require_login()
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, args):
        session_id = self._require_login()
        results = self.proxy.integrity(session_id)
        if not results:
            print("No files to check.")
            return
        consistent = 0
        for result in results:
            states = ", ".join(f"{server}={state}" for server, state in result.get("states", {}).items())
            recovered = ",".join(result.get("recovered", [])) or "-"
            if result["status"] in ("CONSISTENT", "REPAIRED"):
                consistent += 1
            print(f"{result['file']}: {result['status']} [{states}] "
                  f"recovered={recovered} size_ok={result.get('size_ok')} "
                  f"elapsed_ms={result.get('elapsed_ms')}")
        print(f"Summary: {consistent}/{len(results)} file(s) consistent")

    def cmd_status(self, args):
        status = self.proxy.status()
        active = status["active_clients"]
        print(f"Active clients: {len(active)}/{status['max_clients']}")
        for record in active:
            print(f"  {record.get('client_id')} user={record.get('username')} "
                  f"session={str(record.get('session_id'))[:8]}")
        print("Storage servers:")
        for name, state in status["servers"].items():
            print(f"  {name}: {state}")
        print("File distribution:")
        for name, count in status["distribution"].items():
            print(f"  {name}: {count} replica(s)")
        print(f"Files: {status['file_count']}")

    def cmd_config(self, args):
        config = self.proxy.config()
        servers = config.get("storage_servers", [])
        print(f"Storage servers: {len(servers)} ({', '.join(servers)})")
        print(f"Maximum clients: {config['max_clients']}")
        print(f"Cache capacity limit: {config['cache_size']} file(s)")
        print(f"Operation timeout: {config['operation_timeout']} second(s)")

    def cmd_init(self, args):
        print(self.proxy.init_system())

    def cmd_cleanup(self, args):
        if self.client.session_id:
            self.proxy.logout(self.client.session_id)
            self.client.detach()
        print(self.proxy.cleanup())

    def cmd_help(self, args):
        print(HELP_TEXT)

    def cmd_exit(self, args):
        print("Goodbye.")
        self.running = False
