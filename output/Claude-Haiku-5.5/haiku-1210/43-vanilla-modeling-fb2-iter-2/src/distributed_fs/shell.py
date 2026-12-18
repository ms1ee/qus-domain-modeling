"""Command-line interface reading commands from a text stream."""
import os
import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

HELP_LINES = [
    "Commands:",
    "  login <username> <password>",
    "  logout",
    "  create <filename> <permission>      permission: full, writable, readonly, private",
    "  read <filename>",
    "  write <filename> \"<content>\"",
    "  delete <filename>",
    "  search <keyword>",
    "  ls [username]",
    "  clear-cache",
    "  integrity",
    "  status",
    "  config",
    "  init",
    "  cleanup",
    "  help",
    "  exit",
]


class Shell:
    def __init__(self, proxy=None):
        self.proxy = proxy if proxy is not None else Proxy()
        self.client = Client(self.proxy)
        self.running = True
        self._handlers = {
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
            "help": self._cmd_help,
            "exit": self._cmd_exit,
        }

    def run(self, lines):
        try:
            for raw in lines:
                line = raw.strip()
                if not line:
                    continue
                self.execute(line)
                if not self.running:
                    break
        finally:
            self.shutdown()

    def execute(self, line):
        try:
            tokens = shlex.split(line)
        except ValueError:
            print("Invalid command syntax.")
            return
        if not tokens:
            return
        command = tokens[0].lower()
        args = tokens[1:]
        handler = self._handlers.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for available commands.")
            return
        try:
            handler(args)
        except FSError as exc:
            print(exc.message)
        except OSError as exc:
            print(f"System error: {exc}")

    def shutdown(self):
        if self.client.session_id:
            try:
                self.proxy.logout(self.client.session_id)
            except FSError:
                pass
        self.client.cleanup()

    def _require_login(self):
        if not self.client.session_id:
            raise FSError("Please login first.")

    def _cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client.session_id:
            raise FSError(f"Already logged in as {self.client.username}. Please logout first.")
        session_id = self.proxy.login(args[0], args[1], self.client.client_id, os.getpid())
        self.client.attach_session(session_id, args[0])
        print("Login successful.")

    def _cmd_logout(self, args):
        self._require_login()
        self.proxy.logout(self.client.session_id)
        self.client.cleanup()
        print("Logged out successfully.")

    def _cmd_create(self, args):
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        self._require_login()
        self.proxy.create_file(self.client.session_id, args[0], args[1])
        print("File created successfully.")

    def _cmd_read(self, args):
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        self._require_login()
        name = args[0]
        self.proxy.authorize(self.client.session_id, name, "read")
        content = self.client.read_file(name)
        print(f"--- Content of {name} ---")
        print(content)

    def _cmd_write(self, args):
        if len(args) < 2:
            print('Usage: write <filename> "<content>"')
            return
        self._require_login()
        name = args[0]
        content = " ".join(args[1:])
        self.proxy.write_file(self.client.session_id, name, content)
        self.client.update_cache(name, content)
        print("File written successfully.")

    def _cmd_delete(self, args):
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        self._require_login()
        self.proxy.delete_file(self.client.session_id, args[0])
        self.client.invalidate(args[0])
        print("File deleted successfully.")

    def _cmd_search(self, args):
        if len(args) != 1:
            print("Usage: search <keyword>")
            return
        self._require_login()
        results = self.proxy.search(self.client.session_id, args[0])
        if not results:
            print("No matching files found.")
            return
        for item in results:
            locations = list(item["locations"])
            if item["file_name"] in self.client.cache_queue:
                locations.insert(0, "cache")
            where = ", ".join(locations) if locations else "none"
            print(f"{item['owner']}/{item['file_name']} | permission: {item['permission']} | locations: {where}")

    def _cmd_ls(self, args):
        if len(args) > 1:
            print("Usage: ls [username]")
            return
        self._require_login()
        target = args[0] if args else self.client.username
        rows = self.proxy.list_files(self.client.session_id, target)
        if not rows:
            print(f"No files found for {target}.")
            return
        print(f"Files of {target}:")
        for row in rows:
            replicas = ", ".join(f"{sid}={state}" for sid, state in row["replicas"].items())
            cached = " [cached]" if row["file_name"] in self.client.cache_queue else ""
            print(
                f"  {row['file_name']:<20} {row['permission']:<9} {row['size']:>7} bytes  "
                f"replicas: {replicas}{cached}"
            )

    def _cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def _cmd_integrity(self, args):
        results = self.proxy.integrity_check()
        if not results:
            print("No files to check.")
            return
        for item in results:
            print(f"{item['file_id']} (owner: {item['owner']}): {item['consistency']}")
            for sid, state in item["replicas"].items():
                print(f"    {sid}: {state}")
            if item["repaired"]:
                print(f"    repaired: {', '.join(item['repaired'])}")
        print(f"Checked {len(results)} file(s).")

    def _cmd_status(self, args):
        status = self.proxy.system_status()
        print(f"Active Sessions: {status['active_sessions']} / {status['max_clients']}")
        for session in status["sessions"]:
            print(f"  {session.get('client_id')}  user={session.get('username')}  pid={session.get('pid')}")
        print("Storage servers:")
        for sid, state in status["servers"].items():
            print(f"  {sid}: {state}")
        print(f"File distribution ({status['files']} file(s)):")
        for sid, count in status["distribution"].items():
            print(f"  {sid}: {count} replica(s)")
        print(
            f"Local cache: {len(self.client.cache_queue)} / {self.client.cache_size} file(s), "
            f"hits={self.client.cache_hits}, misses={self.client.cache_misses}"
        )

    def _cmd_config(self, args):
        cfg = self.proxy.system_config
        print(f"Storage server count: {cfg['storage_server_count']}")
        print(f"Maximum clients: {cfg['max_clients']}")
        print(f"Cache capacity limit: {cfg['cache_size']} file(s)")
        print(f"Operation timeout: {cfg['operation_timeout_seconds']} second(s)")
        print(f"Maximum file size: {cfg['max_file_size_kb']} KB")

    def _cmd_init(self, args):
        self.proxy.init_system()
        self.client.reset_after_cleanup()
        print("System initialized.")

    def _cmd_cleanup(self, args):
        self.proxy.cleanup_system()
        self.client.reset_after_cleanup()
        print("System cleaned up.")

    def _cmd_help(self, args):
        for line in HELP_LINES:
            print(line)

    def _cmd_exit(self, args):
        self.running = False
        print("Goodbye.")


def run_shell(stream=None):
    shell = Shell()
    shell.run(stream if stream is not None else sys.stdin)
    return 0
