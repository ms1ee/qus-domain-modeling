"""Command-line shell for the distributed file system."""

import shlex
import sys
import time

from distributed_fs.client import Client
from distributed_fs.errors import DFSError
from distributed_fs.proxy import Proxy

PROMPT = "dfs> "

HELP_TEXT = """Available commands:
  login <username> <password>      Log in as a user
  logout                           Log out the current user
  create <filename> <permission>   Create a file (full|writable|readonly|private)
  read <filename>                  Read a file (cache first)
  write <filename> "<content>"     Write text content to a file
  delete <filename>                Delete a file
  search <keyword>                 Search cache and storage servers
  ls [username]                    List files of a user and their distribution
  clear-cache                      Clear the local cache
  integrity [filename]             Check data integrity and replica consistency
  status                           Show active clients, servers and file distribution
  config                           Show system configuration
  init                             Initialize system directories
  cleanup                          Delete user data (config is preserved)
  help                             Show this help
  exit                             Exit the system"""


def _fmt_time(value):
    try:
        return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(float(value)))
    except (TypeError, ValueError, OSError):
        return "-"


def _is_tty(stream):
    try:
        return stream.isatty()
    except (AttributeError, ValueError):
        return False


class Shell:
    def __init__(self, stream=None, out=None):
        self.stream = stream if stream is not None else sys.stdin
        self.out = out if out is not None else sys.stdout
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
        }

    # ------------------------------------------------------------------
    # Output helpers
    # ------------------------------------------------------------------
    def println(self, text=""):
        self.out.write(str(text) + "\n")
        self.out.flush()

    def _usage(self, text):
        self.println(f"Usage: {text}")

    def _require_login(self):
        if not self.client.logged_in:
            raise DFSError("Not logged in. Please use: login <username> <password>", 401)

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self):
        interactive = _is_tty(self.stream)
        try:
            while self.running:
                if interactive:
                    self.out.write(PROMPT)
                    self.out.flush()
                line = self.stream.readline()
                if line == "":
                    break
                line = line.strip()
                if line:
                    self.execute(line)
        except KeyboardInterrupt:
            self.println()
        finally:
            self.shutdown()

    def execute(self, line):
        try:
            parts = shlex.split(line)
        except ValueError as exc:
            self.println(f"Invalid command syntax: {exc}")
            return
        if not parts:
            return
        command, args = parts[0].lower(), parts[1:]
        handler = self.commands.get(command)
        if handler is None:
            self.println(f"Unknown command: {command}. Type 'help' for available commands.")
            return
        try:
            handler(args)
        except DFSError as exc:
            self.println(str(exc))
        except OSError as exc:
            self.println(f"System error: {exc}")

    def shutdown(self):
        if self.client.logged_in:
            try:
                self.proxy.logout(self.client.session_id)
            except DFSError:
                pass
            self.client.reset()

    # ------------------------------------------------------------------
    # Commands
    # ------------------------------------------------------------------
    def cmd_login(self, args):
        if len(args) != 2:
            return self._usage("login <username> <password>")
        if self.client.logged_in:
            self.println(f"Already logged in as {self.client.username}. Please logout first.")
            return
        username, password = args
        session_id = self.proxy.login(username, password)
        info = self.proxy.session_info(session_id)
        self.client.attach(session_id, username)
        self.println(f"Login successful. Welcome, {username}! (client ID: {info['client_id']})")

    def cmd_logout(self, args):
        if not self.client.logged_in:
            self.println("Not logged in.")
            return
        try:
            self.proxy.logout(self.client.session_id)
        except DFSError:
            pass
        self.client.reset()
        self.println("Logged out successfully.")

    def cmd_create(self, args):
        self._require_login()
        if len(args) != 2:
            return self._usage("create <filename> <permission>")
        self.client.create_file(args[0], args[1].lower())
        self.println("File created successfully.")

    def cmd_read(self, args):
        self._require_login()
        if len(args) != 1:
            return self._usage("read <filename>")
        name = args[0]
        content = self.client.read_file(name)
        info = self.proxy.verify_access(self.client.session_id, name, "read")
        self.println(
            f"--- {info['file_name']} | owner: {info['owner']} | permission: {info['permission']} "
            f"| size: {info.get('size', 0)} bytes | source: {self.client.last_read_source} ---"
        )
        self.println(content)
        self.println("--- end of file ---")

    def cmd_write(self, args):
        self._require_login()
        if len(args) < 2:
            return self._usage('write <filename> "<content>"')
        content = " ".join(args[1:])
        self.client.write_file(args[0], content)
        self.println("File written successfully.")

    def cmd_delete(self, args):
        self._require_login()
        if len(args) != 1:
            return self._usage("delete <filename>")
        self.client.delete_file(args[0])
        self.println("File deleted successfully.")

    def cmd_search(self, args):
        self._require_login()
        if len(args) != 1:
            return self._usage("search <keyword>")
        keyword = args[0]
        cache_matches = self.client.search_cache(keyword)
        storage_matches = self.proxy.search_files(self.client.session_id, keyword)

        self.println("Local cache matches:")
        if not cache_matches:
            self.println("  (none)")
        for name in cache_matches:
            self.println(f"  {name}")

        self.println("Storage matches:")
        if not storage_matches:
            self.println("  (none)")
        for item in storage_matches:
            locations = ", ".join(item["locations"]) if item["locations"] else "none"
            self.println(
                f"  {item['file_name']} (owner: {item['owner']}, permission: {item['permission']}, "
                f"size: {item['size']} bytes, locations: {locations})"
            )

    def cmd_ls(self, args):
        self._require_login()
        if len(args) > 1:
            return self._usage("ls [username]")
        target = args[0] if args else self.client.username
        rows = self.proxy.list_files(self.client.session_id, target)
        self.println(f"Files of {target}:")
        if not rows:
            self.println("  (no files)")
            return
        for row in rows:
            cached = " [cached]" if row["file_name"] in self.client.cache_queue and target == self.client.username else ""
            replicas = ", ".join(f"{s}:{st}" for s, st in row["replicas"].items())
            self.println(
                f"  {row['file_name']} | owner: {row['owner']} | permission: {row['permission']} | "
                f"size: {row['size']} | {replicas}{cached}"
            )

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        self.println("Cache cleared.")

    def cmd_integrity(self, args):
        if len(args) > 1:
            return self._usage("integrity [filename]")
        file_name = args[0] if args else None
        results = self.proxy.integrity_check(file_name=file_name, username=self.client.username)
        if not results:
            self.println("No files to check.")
            return
        consistent = 0
        for item in results:
            states = ", ".join(f"{s}={st}" for s, st in item["replicas"].items())
            if item["consistent"]:
                consistent += 1
            recovered = f" (recovered: {', '.join(item['recovered'])})" if item["recovered"] else ""
            self.println(
                f"{item['file_name']} (owner: {item['owner']}): {states} -> {item['status']}{recovered}"
            )
        self.println(f"Integrity check complete: {len(results)} file(s), {consistent} consistent.")

    def cmd_status(self, args):
        status = self.proxy.system_status()
        self.println("Active clients:")
        if not status["active_clients"]:
            self.println("  (none)")
        for item in status["active_clients"]:
            self.println(
                f"  {item['client_id']} | user: {item['username']} | pid: {item['pid']} "
                f"| logged in: {_fmt_time(item.get('login_time'))}"
            )
        self.println("Storage servers:")
        for server in status["storage_servers"]:
            self.println(f"  {server['name']}: {server['status']} (files stored: {server['files']})")
        self.println("File distribution:")
        if not status["file_distribution"]:
            self.println("  (no files)")
        for item in status["file_distribution"]:
            replicas = ", ".join(f"{s}:{st}" for s, st in item["replicas"].items())
            self.println(f"  {item['file_name']} (owner: {item['owner']}) -> {replicas}")

    def cmd_config(self, args):
        cfg = self.proxy.system_config
        self.println(f"Storage servers: {len(self.proxy.servers)} ({', '.join(self.proxy.servers)})")
        self.println(f"Maximum clients: {cfg.get('max_clients')}")
        self.println(f"Cache capacity limit: {cfg.get('cache_size')} files per client")
        self.println(f"Operation timeout threshold: {cfg.get('operation_timeout')} seconds")

    def cmd_init(self, args):
        self.proxy.init_system()
        self.println("System initialized.")

    def cmd_cleanup(self, args):
        self.proxy.cleanup_system()
        self.client.reset()
        self.println("System cleaned up. User data removed; configuration preserved.")

    def cmd_help(self, args):
        self.println(HELP_TEXT)

    def cmd_exit(self, args):
        self.running = False
        self.println("Goodbye.")


def main(argv=None):
    shell = Shell()
    shell.run()
    return 0
