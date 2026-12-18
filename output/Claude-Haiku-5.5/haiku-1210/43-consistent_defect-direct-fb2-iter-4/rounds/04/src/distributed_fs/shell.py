"""Command shell: reads commands line by line from stdin and drives Proxy and Client."""

import sys

from distributed_fs import oplog, settings
from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>        log in (default users: user1/password123, user2/password234, user3/password345)
  logout                             log out and clean up this client
  create <filename> <permission>     permission: writable | readonly | private | full (alias: shared)
  read <filename>                    read a file (own file first, otherwise another user's file)
  write <filename> "<content>"       write text content (use \\n for newlines)
  delete <filename>                  delete a file
  search <keyword>                   search local cache and all storage servers
  ls [username]                      list a user's files and their distribution
  clear-cache                        clear this client's local cache
  integrity                          check and repair replica consistency
  status                             show active sessions, storage servers and file distribution
  config                             show system configuration
  init                               create the directory structure
  cleanup                            delete all user data (config is preserved)
  help                               show this help
  exit                               log out (if needed) and exit"""


def _is_tty(stream):
    try:
        return stream.isatty()
    except (AttributeError, ValueError):
        return False


class Shell:
    def __init__(self):
        self.proxy = Proxy()
        self.client = None
        self.commands = {
            "help": self.cmd_help,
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
        }

    # ------------------------------------------------------------------
    def run(self, stream):
        print("Simplified Distributed File System. Type 'help' for commands.")
        sys.stdout.flush()
        interactive = _is_tty(stream)
        try:
            while True:
                if interactive:
                    sys.stdout.write("dfs> ")
                    sys.stdout.flush()
                line = stream.readline()
                if not line:
                    break
                line = line.strip()
                if not line:
                    continue
                keep_running = self.dispatch(line)
                sys.stdout.flush()
                if not keep_running:
                    break
        except KeyboardInterrupt:
            print()
        finally:
            self._shutdown()
            sys.stdout.flush()
        return 0

    def dispatch(self, line):
        """Execute one command line. Returns False when the shell should stop."""
        parts = line.split(None, 1)
        command = parts[0].lower()
        rest = parts[1] if len(parts) > 1 else ""
        if command in ("exit", "quit"):
            self._shutdown()
            print("Goodbye.")
            return False
        handler = self.commands.get(command)
        if handler is None:
            print("Unknown command: {}. Type 'help' for commands.".format(command))
            return True
        try:
            handler(rest)
        except FSError as exc:
            print(str(exc))
        except Exception as exc:  # keep the session alive on unexpected errors
            print("Error: {}".format(exc))
        return True

    def _shutdown(self):
        if self.client is None:
            return
        try:
            self._logout()
        except Exception:
            pass
        self.client = None

    def _require_login(self):
        if self.client is None:
            raise FSError("Please login first.")
        return self.client

    @staticmethod
    def _single_arg(rest, usage):
        parts = rest.split()
        if len(parts) != 1:
            raise FSError(usage)
        return parts[0]

    def _logout(self):
        client = self.client
        try:
            client.clear_cache()
            return self.proxy.logout(client.session_id)
        finally:
            self.client = None

    # ------------------------------------------------------------------
    # Commands
    # ------------------------------------------------------------------
    def cmd_help(self, rest):
        print(HELP_TEXT)

    def cmd_login(self, rest):
        parts = rest.split()
        if len(parts) != 2:
            raise FSError("Usage: login <username> <password>")
        if self.client is not None:
            raise FSError("Already logged in. Use 'logout' first.")
        session_id, message = self.proxy.login(parts[0], parts[1])
        print(message)
        if session_id is None:
            return
        info = self.proxy.session_info(session_id)
        client = Client(self.proxy)
        client.attach(session_id, info["username"], info["client_id"])
        self.client = client

    def cmd_logout(self, rest):
        self._require_login()
        print(self._logout())

    def cmd_create(self, rest):
        client = self._require_login()
        parts = rest.split()
        if len(parts) != 2:
            raise FSError("Usage: create <filename> <permission>")
        print(self.proxy.create_file(client.session_id, parts[0], parts[1]))

    def cmd_read(self, rest):
        client = self._require_login()
        name = self._single_arg(rest, "Usage: read <filename>")
        self.proxy.authorize(client.session_id, name, "read")
        content = client.read_file(name)
        print("--- Content of {} ---".format(name))
        print(content)

    def cmd_write(self, rest):
        client = self._require_login()
        usage = 'Usage: write <filename> "<content>"'
        parts = rest.strip().split(None, 1)
        if len(parts) != 2:
            raise FSError(usage)
        name, content = parts[0], parts[1].strip()
        if len(content) < 2 or content[0] != '"' or content[-1] != '"':
            raise FSError(usage)
        content = content[1:-1].replace("\\n", "\n")
        message = self.proxy.write_file(client.session_id, name, content)
        client.update_cache(name, content)
        print(message)

    def cmd_delete(self, rest):
        client = self._require_login()
        name = self._single_arg(rest, "Usage: delete <filename>")
        message = self.proxy.delete_file(client.session_id, name)
        client.invalidate(name)
        print(message)

    def cmd_search(self, rest):
        client = self._require_login()
        keyword = rest.strip()
        if not keyword:
            raise FSError("Usage: search <keyword>")
        results = self.proxy.search(client.session_id, keyword)
        if not results:
            print("No matching files.")
            return
        print("Search results for '{}':".format(keyword))
        for item in results:
            if item["location"] == "local cache":
                print("  [local cache] {}".format(item["identifier"]))
            else:
                print("  [{}] {} (owner: {})".format(item["location"], item["identifier"], item["owner"]))

    def cmd_ls(self, rest):
        client = self._require_login()
        owner = rest.strip() or None
        files = self.proxy.list_files(client.session_id, owner)
        if not files:
            print("No files found.")
            return
        print("{:<24} {:<10} {:<10} {:>8}  {}".format("NAME", "OWNER", "PERMISSION", "SIZE", "DISTRIBUTION"))
        for item in files:
            distribution = ", ".join("{}:{}".format(s, state) for s, state in sorted(item["replicas"].items()))
            print("{:<24} {:<10} {:<10} {:>8}  {}".format(
                item["name"], item["owner"], item["permission"], item["size"], distribution))

    def cmd_clear_cache(self, rest):
        client = self._require_login()
        client.clear_cache()
        oplog.log_event(client.username, "CLEAR_CACHE", None, "SUCCESS", "client={}".format(client.client_id))
        print("Cache cleared.")

    def cmd_integrity(self, rest):
        results = self.proxy.integrity_check()
        if not results:
            print("No files to check.")
            return
        for item in results:
            print("{}: {}".format(item["identifier"], item["status"]))
            for server, state in sorted(item["replicas"].items()):
                print("    {}: {}".format(server, state))
            if item["recovered"]:
                print("    recovered on: {}".format(", ".join(item["recovered"])))
        print("Integrity check completed.")

    def cmd_status(self, rest):
        status = self.proxy.system_status()
        print("Active Sessions: {} / {}".format(status["active_sessions"], status["max_clients"]))
        print("Storage Servers:")
        for server, state in status["servers"].items():
            print("  {}: {}".format(server, state))
        print("File Distribution:")
        for server, count in status["distribution"].items():
            print("  {}: {} replica(s)".format(server, count))
        print("Total files: {}".format(status["total_files"]))

    def cmd_config(self, rest):
        cfg = self.proxy.system_config
        print("System configuration:")
        print("  Storage server count: {}".format(len(cfg["storage_servers"])))
        print("  Storage servers: {}".format(", ".join(cfg["storage_servers"])))
        print("  Maximum client count: {}".format(cfg["max_clients"]))
        print("  Cache capacity limit: {} files".format(cfg["cache_size"]))
        print("  Operation timeout threshold: {} seconds".format(cfg["operation_timeout"]))
        print("  Maximum file size: {} bytes".format(cfg["max_file_size"]))

    def cmd_init(self, rest):
        settings.ensure_layout()
        print("System initialized.")

    def cmd_cleanup(self, rest):
        if self.client is not None:
            self.client.clear_cache()
        print(self.proxy.cleanup_system())


def main():
    shell = Shell()
    return shell.run(sys.stdin)
