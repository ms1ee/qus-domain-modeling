"""Command-line interface: reads commands from stdin, one per line."""

import shlex
import sys
import time

from distributed_fs.client import Client
from distributed_fs.config import ensure_layout
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>        Log in as a user
  logout                             Log out
  create <filename> <permission>     Create a file (full, writable, readonly, private)
  read <filename>                    Read a file
  write <filename> "<content>"       Write text content to a file
  delete <filename>                  Delete a file
  search <keyword>                   Search cache and storage servers
  ls [username]                      List a user's files and their distribution
  clear-cache                        Clear the local cache
  integrity                          Check replica integrity of all files
  status                             Show clients, storage servers and file distribution
  config                             Show system configuration
  init                               Create the system directory structure
  cleanup                            Delete user data (configuration is kept)
  help                               Show this help
  exit                               Log out (if needed) and exit"""


def _usage(text):
    return FSError(f"Usage: {text}")


def _format_time(ts):
    if not ts:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))


class Shell:
    def __init__(self):
        ensure_layout()
        self.proxy = Proxy()
        self.client = Client(self.proxy)
        self.handlers = {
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

    def run(self, lines):
        print("Simplified Distributed File System ready. Type 'help' for commands.")
        try:
            for raw in lines:
                line = raw.strip()
                if not line or line.startswith("#"):
                    continue
                try:
                    tokens = shlex.split(line)
                except ValueError as exc:
                    print(f"Invalid command syntax: {exc}")
                    continue
                command = tokens[0].lower()
                args = tokens[1:]
                if command in ("exit", "quit"):
                    break
                handler = self.handlers.get(command)
                if handler is None:
                    print(f"Unknown command: {command}. Type 'help' for commands.")
                    continue
                try:
                    handler(args)
                except FSError as exc:
                    print(exc)
                except OSError as exc:
                    print(f"Error: {exc}")
                except Exception as exc:  # keep the shell alive
                    print(f"Unexpected error: {exc}")
        finally:
            self.shutdown()
        return 0

    def shutdown(self):
        if self.client.is_logged_in():
            try:
                self.client.logout()
                print("Logged out.")
            except Exception:
                pass
        print("Goodbye.")

    # ------------------------------------------------------------ session
    def _cmd_login(self, args):
        if len(args) != 2:
            raise _usage("login <username> <password>")
        client_id = self.client.login(args[0], args[1])
        print(f"Login successful. Welcome, {args[0]}! You are client {client_id}.")

    def _cmd_logout(self, args):
        if not self.client.is_logged_in():
            print("Not logged in.")
            return
        self.client.logout()
        print("Logged out.")

    # --------------------------------------------------------- file ops
    def _cmd_create(self, args):
        if len(args) not in (1, 2):
            raise _usage("create <filename> <permission>")
        permission = args[1].lower() if len(args) == 2 else "private"
        self.client.create_file(args[0], permission)
        print("File created successfully.")

    def _cmd_read(self, args):
        if len(args) != 1:
            raise _usage("read <filename>")
        content = self.client.read_file(args[0])
        print(content)

    def _cmd_write(self, args):
        if len(args) < 2:
            raise _usage('write <filename> "<content>"')
        self.client.write_file(args[0], " ".join(args[1:]))
        print("File written successfully.")

    def _cmd_delete(self, args):
        if len(args) != 1:
            raise _usage("delete <filename>")
        self.client.delete_file(args[0])
        print("File deleted successfully.")

    def _cmd_search(self, args):
        if len(args) != 1:
            raise _usage("search <keyword>")
        local, remote = self.client.search(args[0])
        if not local and not remote:
            print("No files found.")
            return
        for name in local:
            print(f"[cache] {name}")
        for item in remote:
            replicas = ",".join(item["replicas"]) or "none"
            print(f"[storage] {item['file']} owner={item['owner']} "
                  f"permission={item['permission']} replicas={replicas}")

    def _cmd_ls(self, args):
        if len(args) > 1:
            raise _usage("ls [username]")
        owner = args[0] if args else None
        rows = self.client.list_files(owner)
        label = owner or self.client.username
        if not rows:
            print(f"No files found for {label}.")
            return
        print(f"Files of {label} ({len(rows)}):")
        print(f"{'NAME':<24}{'PERMISSION':<12}{'SIZE':>8}  {'MODIFIED':<20}"
              f"{'REPLICAS':<24}DISTRIBUTION")
        for row in rows:
            replicas = ",".join(row["replicas"]) or "none"
            print(f"{row['file']:<24}{row['permission']:<12}{row['size']:>8}  "
                  f"{_format_time(row['modified']):<20}{replicas:<24}{row['distribution']}")

    def _cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    # ------------------------------------------------------ system ops
    def _cmd_integrity(self, args):
        results = self.proxy.integrity_check()
        if not results:
            print("No files to check.")
            return
        for item in results:
            replicas = " ".join(f"{s}={state}" for s, state in sorted(item["replicas"].items()))
            print(f"{item['file_id']}: {item['status']} | {replicas}")
        consistent = sum(1 for r in results if r["status"] in ("CONSISTENT", "RECOVERED"))
        print(f"Checked {len(results)} file(s): {consistent} consistent or recovered.")

    def _cmd_status(self, args):
        status = self.proxy.system_status()
        print("Active clients:")
        if not status["active_clients"]:
            print("  none")
        for client in status["active_clients"]:
            print(f"  client {client['client_id']} | user {client['username']} | "
                  f"status {client['status']} | session {client['session_id'][:8]}")
        print("Storage servers:")
        for server in status["storage_servers"]:
            print(f"  {server['name']}: {server['status']} ({server['files']} files)")
        print(f"File distribution ({status['total_files']} file(s)):")
        if not status["file_distribution"]:
            print("  none")
        for file_id, servers in status["file_distribution"].items():
            print(f"  {file_id}: {', '.join(servers) or 'none'}")

    def _cmd_config(self, args):
        cfg = self.proxy.system_config
        print("System configuration:")
        print(f"  Storage servers: {len(cfg['storage_servers'])} "
              f"({', '.join(cfg['storage_servers'])})")
        print(f"  Maximum clients: {cfg['max_clients']}")
        print(f"  Cache capacity limit (files per client): {cfg['cache_size']}")
        print(f"  Operation timeout threshold (seconds): {cfg['operation_timeout']}")
        print(f"  Maximum file size (bytes): {cfg['max_file_size']}")

    def _cmd_init(self, args):
        ensure_layout()
        print("System initialized.")

    def _cmd_cleanup(self, args):
        self.proxy.cleanup()
        self.client.clear_cache()
        print("System cleanup completed. Configuration preserved.")

    def _cmd_help(self, args):
        print(HELP_TEXT)


def main():
    shell = Shell()
    return shell.run(sys.stdin)
