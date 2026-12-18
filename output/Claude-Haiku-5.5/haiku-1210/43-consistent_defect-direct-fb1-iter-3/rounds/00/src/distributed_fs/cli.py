"""Command-line interface: reads commands from stdin and dispatches them."""

import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>      Log in as a user
  logout                           Log out the current user
  create <filename> <permission>   Create a file (writable, readonly, private; shared = full access)
  read <filename>                  Read a file
  write <filename> "<content>"     Write text content to a file
  delete <filename>                Delete a file
  search <keyword>                 Search files by name (cache and storage servers)
  ls [username]                    List files of a user and their distribution
  clear-cache                      Clear the local cache
  integrity                        Check replica integrity of all files
  status                           Show active sessions, storage servers and file distribution
  config                           Show system configuration
  init                             Initialize the directory structure
  cleanup                          Delete all user data (config/ is preserved)
  help                             Show this help
  exit                             Log out and exit"""


class Shell:
    def __init__(self):
        self.proxy = Proxy()
        self.client = Client(self.proxy)
        self.running = True
        self.commands = {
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
            "quit": self.cmd_exit,
        }

    # ------------------------------------------------------------ dispatch

    def execute(self, line):
        line = line.strip()
        if not line or line.startswith("#"):
            return
        try:
            tokens = shlex.split(line)
        except ValueError as exc:
            print(f"Error: malformed command ({exc}).")
            return
        name, args = tokens[0].lower(), tokens[1:]
        handler = self.commands.get(name)
        if handler is None:
            print(f"Unknown command '{name}'. Type 'help' for the command list.")
            return
        try:
            handler(args)
        except FSError as exc:
            print(exc)
        except Exception as exc:  # keep the shell running on unexpected errors
            print(f"Error: {exc}")

    def shutdown(self):
        try:
            self.client.logout()
        except Exception:
            pass

    @staticmethod
    def _usage(syntax):
        print(f"Usage: {syntax}")

    # ------------------------------------------------------------ commands

    def cmd_login(self, args):
        if len(args) != 2:
            return self._usage("login <username> <password>")
        if self.client.session_id:
            print(f"Already logged in as {self.client.username}. Please logout first.")
            return
        self.client.login(args[0], args[1])
        print("Login successful.")

    def cmd_logout(self, args):
        if not self.client.session_id:
            print("No user is logged in.")
            return
        self.client.logout()
        print("Logged out.")

    def cmd_create(self, args):
        if len(args) != 2:
            return self._usage("create <filename> <permission>")
        self.proxy.create_file(self.client.session_id, args[0], args[1])
        print("File created successfully.")

    def cmd_read(self, args):
        if len(args) != 1:
            return self._usage("read <filename>")
        content = self.client.read_file(args[0])
        print(f"--- Content of {args[0]} ---")
        print(content)

    def cmd_write(self, args):
        if len(args) < 2:
            return self._usage('write <filename> "<content>"')
        name = args[0]
        content = " ".join(args[1:])
        self.proxy.write_file(self.client.session_id, name, content)
        self.client.store_local_copy(name, content)
        print("File written successfully.")

    def cmd_delete(self, args):
        if len(args) != 1:
            return self._usage("delete <filename>")
        self.proxy.delete_file(self.client.session_id, args[0])
        self.client.forget(args[0])
        print("File deleted successfully.")

    def cmd_search(self, args):
        if not args:
            return self._usage("search <keyword>")
        results = self.proxy.search_files(self.client.session_id, " ".join(args))
        if not results:
            print("No matching files found.")
            return
        print("File | Owner | Permission | Locations")
        for item in results:
            locations = list(item["servers"])
            if item["name"] in self.client.cache_queue:
                locations.insert(0, "client-cache")
            where = ", ".join(locations) if locations else "none"
            print(f"{item['file_id']} | {item['owner']} | {item['permission']} | {where}")

    def cmd_ls(self, args):
        if len(args) > 1:
            return self._usage("ls [username]")
        owner = args[0] if args else None
        files = self.proxy.list_files(self.client.session_id, owner)
        label = owner or self.client.username
        if not files:
            print("No files found.")
            return
        print(f"Files of {label}:")
        for item in files:
            distribution = " ".join(
                [f"{s}=present" for s in item["servers"]] + [f"{s}=missing" for s in item["missing"]]
            )
            print(f"  {item['name']} | {item['permission']} | {item['size']} bytes | {distribution}")

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, args):
        reports = self.proxy.integrity_check()
        if not reports:
            print("No files to check.")
            return
        for report in reports:
            states = ", ".join(f"{s}={st}" for s, st in report["states"].items())
            line = f"{report['file_id']}: {report['status']} [{states}]"
            if report["repaired"]:
                line += f" repaired: {', '.join(report['repaired'])}"
            print(line)
        print("Integrity check complete.")

    def cmd_status(self, args):
        info = self.proxy.status()
        print(f"Active Sessions: {info['active_sessions']} / {info['max_clients']}")
        print("Storage Servers:")
        for name, state in info["servers"].items():
            print(f"  {name}: {state}")
        print("File Distribution:")
        if not info["files"]:
            print("  (no files)")
        for file_id, detail in info["files"].items():
            where = ", ".join(detail["servers"]) or "none"
            print(f"  {file_id}: {where}")

    def cmd_config(self, args):
        info = self.proxy.config_summary()
        print(f"Storage servers: {info['storage_servers']}")
        print(f"Maximum clients: {info['max_clients']}")
        print(f"Cache capacity limit: {info['cache_size']} files")
        print(f"Operation timeout: {info['operation_timeout']} seconds")

    def cmd_init(self, args):
        self.proxy.initialize()
        print("System initialized.")

    def cmd_cleanup(self, args):
        self.proxy.cleanup_system()
        self.client.reset_after_system_cleanup()
        print("System cleaned up.")

    def cmd_help(self, args):
        print(HELP_TEXT)

    def cmd_exit(self, args):
        self.shutdown()
        print("Goodbye.")
        self.running = False


def main(stream=None):
    stream = stream or sys.stdin
    shell = Shell()
    interactive = hasattr(stream, "isatty") and stream.isatty()
    try:
        while shell.running:
            if interactive:
                print("> ", end="", flush=True)
            line = stream.readline()
            if not line:
                break
            shell.execute(line)
    finally:
        shell.shutdown()
    return 0
