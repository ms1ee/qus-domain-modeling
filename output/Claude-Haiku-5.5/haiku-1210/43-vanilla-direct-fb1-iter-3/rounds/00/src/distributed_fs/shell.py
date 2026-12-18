"""Command-line shell: reads commands from stdin and dispatches them."""

import re
import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>        log in
  logout                             log out
  create <filename> <permission>     permission: full | writable | readonly | private
  read <filename>                    read a file
  write <filename> "<content>"       write a file
  delete <filename>                  delete a file
  search <keyword>                   search cache and storage servers
  ls [username]                      list files of a user with distribution status
  clear-cache                        clear the local cache
  integrity                          check replica consistency of all files
  status                             show sessions, servers and file distribution
  config                             show system configuration
  init                               create the directory structure
  cleanup                            delete user data (config is kept)
  help                               show this help
  exit                               exit the system"""


class Shell:
    def __init__(self, proxy=None):
        self.proxy = proxy if proxy is not None else Proxy()
        self.client = Client(self.proxy)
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
        }

    # ----- main loop ---------------------------------------------------

    def run(self, stream=None):
        stream = stream if stream is not None else sys.stdin
        try:
            interactive = stream.isatty()
        except (AttributeError, ValueError):
            interactive = False
        print("Distributed file system started. Type 'help' for commands.")
        try:
            while True:
                if interactive:
                    print("> ", end="", flush=True)
                line = stream.readline()
                if line == "":
                    break
                line = line.strip()
                if not line:
                    continue
                if not self.execute(line):
                    break
        finally:
            self.shutdown()

    def execute(self, line):
        """Execute one command line. Returns False when the shell should exit."""
        parts = line.split(None, 1)
        cmd = parts[0].lower()
        rest = parts[1] if len(parts) > 1 else ""
        if cmd in ("exit", "quit"):
            return False
        handler = self._handlers.get(cmd)
        if handler is None:
            print(f"Unknown command: {cmd}. Type 'help' for commands.")
            return True
        try:
            handler(rest)
        except FSError as exc:
            print(exc)
        except ValueError:
            print("Invalid command syntax.")
        except OSError as exc:
            print(f"System error: {exc}")
        return True

    def shutdown(self):
        if self.client.username:
            try:
                self.client.logout()
            except FSError:
                pass
        self.client.clear_cache()
        self.client.remove_client_dir()

    # ----- helpers -----------------------------------------------------

    @staticmethod
    def _args(rest):
        return shlex.split(rest)

    def _require_login(self):
        if self.client.username is None:
            raise FSError("Please login first.")

    @staticmethod
    def _format_distribution(distribution):
        return ", ".join(f"{name}={status}" for name, status in distribution.items()) or "none"

    # ----- handlers ----------------------------------------------------

    def _cmd_login(self, rest):
        args = self._args(rest)
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client.username:
            print(f"Already logged in as {self.client.username}. Please logout first.")
            return
        self.client.login(args[0], args[1])
        print("Login successful.")

    def _cmd_logout(self, rest):
        self._require_login()
        self.client.logout()
        print("Logged out.")

    def _cmd_create(self, rest):
        args = self._args(rest)
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        self._require_login()
        self.client.create_file(args[0], args[1])
        print("File created successfully.")

    def _cmd_read(self, rest):
        args = self._args(rest)
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        self._require_login()
        content = self.client.read_file(args[0])
        print(f"--- Content of {args[0]} ---")
        print(content, end="" if content.endswith("\n") else "\n")

    def _cmd_write(self, rest):
        match = re.match(r'^\s*(\S+)\s+(.*?)\s*$', rest, re.S)
        if not match:
            print('Usage: write <filename> "<content>"')
            return
        name, content = match.group(1), match.group(2)
        if len(content) < 2 or content[0] != '"' or content[-1] != '"':
            print('Usage: write <filename> "<content>"')
            return
        content = content[1:-1].replace("\\n", "\n")
        self._require_login()
        self.client.write_file(name, content)
        print("File written successfully.")

    def _cmd_delete(self, rest):
        args = self._args(rest)
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        self._require_login()
        self.client.delete_file(args[0])
        print("File deleted successfully.")

    def _cmd_search(self, rest):
        args = self._args(rest)
        if len(args) != 1:
            print("Usage: search <keyword>")
            return
        keyword = args[0]
        cached = self.client.cache_matches(keyword)
        print("Local cache:")
        if cached:
            for name in cached:
                print(f"  {name}")
        else:
            print("  (no matches)")
        self._require_login()
        results = self.proxy.search(self.client.session_id, keyword)
        print("Storage servers:")
        if not results:
            print("  (no matches)")
        for item in results:
            locations = ", ".join(item["locations"]) or "none"
            print(f"  {item['name']} (owner: {item['owner']}) locations: {locations}")

    def _cmd_ls(self, rest):
        args = self._args(rest)
        if len(args) > 1:
            print("Usage: ls [username]")
            return
        self._require_login()
        target = args[0] if args else self.client.username
        files = self.proxy.list_files(self.client.session_id, target)
        if not files:
            print(f"No files found for user {target}.")
            return
        print(f"Files of {target}:")
        for item in files:
            print(f"  {item['name']:<20} permission={item['permission']:<9} "
                  f"size={item['size']} bytes  replicas: "
                  f"{self._format_distribution(item['distribution'])}")

    def _cmd_clear_cache(self, rest):
        self.client.clear_cache()
        print("Cache cleared.")

    def _cmd_integrity(self, rest):
        self._require_login()
        report = self.proxy.integrity(self.client.session_id)
        if not report:
            print("No files stored.")
            return
        print("Integrity report:")
        for item in report:
            print(f"  {item['key']}: {item['status']} "
                  f"[{self._format_distribution(item['replicas'])}]")

    def _cmd_status(self, rest):
        status = self.proxy.status(self.client.session_id)
        print(f"Active Sessions: {status['active_count']} / {status['max_clients']}")
        for session in status["active_sessions"]:
            print(f"  - {session['username']} ({session['session_id']})")
        print("Storage servers:")
        for name, state in status["servers"].items():
            print(f"  {name}: {state}")
        print("File distribution:")
        if not status["files"]:
            print("  (no files)")
        for item in status["files"]:
            locations = ", ".join(item["locations"]) or "none"
            print(f"  {item['key']}: {locations}")

    def _cmd_config(self, rest):
        cfg = self.proxy.config()
        servers = cfg.get("storage_servers", [])
        print("System configuration:")
        print(f"  Storage servers: {len(servers)} ({', '.join(servers)})")
        print(f"  Maximum clients: {cfg.get('max_clients')}")
        print(f"  Cache capacity limit: {cfg.get('cache_size')} files")
        print(f"  Operation timeout: {cfg.get('operation_timeout')} seconds")
        print(f"  Max file size: {cfg.get('max_file_size')} bytes")

    def _cmd_init(self, rest):
        print(self.proxy.init())

    def _cmd_cleanup(self, rest):
        self.proxy.cleanup()
        self.client.clear_cache()
        print("System cleaned up.")

    def _cmd_help(self, rest):
        print(HELP_TEXT)


def main():
    shell = Shell()
    shell.run(sys.stdin)
    return 0
