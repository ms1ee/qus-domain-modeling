"""Command-line shell: reads commands line by line from stdin."""
import re
import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

HELP_LINES = [
    "login <username> <password>",
    "logout",
    "create <filename> <permission>     permission: writable | readonly | private",
    "read <filename>",
    'write <filename> "<content>"',
    "delete <filename>",
    "search <keyword>",
    "ls [username]",
    "clear-cache",
    "integrity",
    "status",
    "config",
    "init",
    "cleanup",
    "help",
    "exit",
]


def _is_tty(stream):
    try:
        return stream.isatty()
    except (AttributeError, ValueError):
        return False


def _split(rest):
    try:
        return shlex.split(rest)
    except ValueError:
        return rest.split()


class Shell:
    def __init__(self):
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

    # ----- main loop -----
    def run(self, stream=None):
        stream = stream or sys.stdin
        interactive = _is_tty(stream)
        try:
            while self.running:
                if interactive:
                    sys.stdout.write("> ")
                    sys.stdout.flush()
                line = stream.readline()
                if not line:
                    break
                line = line.strip()
                if line:
                    self.execute(line)
                sys.stdout.flush()
        finally:
            self.shutdown()

    def execute(self, line):
        match = re.match(r"^(\S+)\s*(.*)$", line, re.S)
        if not match:
            return
        command = match.group(1).lower()
        rest = match.group(2)
        handler = self._commands.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for available commands.")
            return
        try:
            handler(rest)
        except FSError as exc:
            print(exc.message)
        except OSError as exc:
            print(f"Error: {exc}")

    def shutdown(self):
        try:
            if self.client.session_id is not None:
                self.client.logout()
            else:
                self.client.release_resources()
        except (FSError, OSError):
            pass

    def _require_login(self):
        if self.client.session_id is None:
            raise FSError("Please login first.")

    # ----- commands -----
    def cmd_login(self, rest):
        args = _split(rest)
        if len(args) != 2:
            raise FSError("Usage: login <username> <password>")
        if self.client.session_id is not None:
            self.client.logout()
        self.client.login(args[0], args[1])
        print("Login successful.")

    def cmd_logout(self, rest):
        if self.client.session_id is None:
            print("Not logged in.")
            return
        self.client.logout()
        print("Logout successful.")

    def cmd_create(self, rest):
        args = _split(rest)
        if len(args) != 2:
            raise FSError("Usage: create <filename> <permission>")
        self._require_login()
        self.client.create_file(args[0], args[1])
        print("File created successfully.")

    def cmd_read(self, rest):
        args = _split(rest)
        if len(args) != 1:
            raise FSError("Usage: read <filename>")
        self._require_login()
        name = args[0]
        content = self.client.read_file(name)
        print(f"--- Content of {name} ---")
        sys.stdout.write(content)
        if content and not content.endswith("\n"):
            sys.stdout.write("\n")

    def cmd_write(self, rest):
        match = re.match(r"^(\S+)\s+(.*)$", rest, re.S)
        if not match:
            raise FSError('Usage: write <filename> "<content>"')
        self._require_login()
        name = match.group(1)
        content = match.group(2).strip()
        if len(content) >= 2 and content[0] == '"' and content[-1] == '"':
            content = content[1:-1]
        self.client.write_file(name, content)
        print("File written successfully.")

    def cmd_delete(self, rest):
        args = _split(rest)
        if len(args) != 1:
            raise FSError("Usage: delete <filename>")
        self._require_login()
        self.client.delete_file(args[0])
        print("File deleted successfully.")

    def cmd_search(self, rest):
        args = _split(rest)
        if len(args) != 1:
            raise FSError("Usage: search <keyword>")
        self._require_login()
        keyword = args[0]
        cache_hits = self.client.search_cache(keyword)
        server_hits = self.proxy.search(self.client.session_id, keyword)
        if not cache_hits and not server_hits:
            print("No matching files found.")
            return
        print(f"Search results for '{keyword}':")
        for name in cache_hits:
            print(f"  {name}  [local cache]")
        for item in server_hits:
            locations = ", ".join(item["servers"])
            access = "" if item["accessible"] else "  (no access)"
            print(f"  {item['name']}  owner={item['owner']}  permission={item['permission']}  "
                  f"locations={locations}{access}")

    def cmd_ls(self, rest):
        args = _split(rest)
        if len(args) > 1:
            raise FSError("Usage: ls [username]")
        self._require_login()
        target = args[0] if args else None
        files = self.proxy.list_files(self.client.session_id, target)
        print(f"Files of {target or self.client.username}:")
        if not files:
            print("No files found.")
            return
        for item in files:
            replicas = ", ".join(f"{s}={state}" for s, state in item["replicas"].items())
            print(f"  {item['name']:<20} permission={item['permission']:<9} "
                  f"size={item['size']:<7} replicas: {replicas}")

    def cmd_clear_cache(self, rest):
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, rest):
        if _split(rest):
            raise FSError("Usage: integrity")
        self._require_login()
        report = self.proxy.integrity_check(self.client.session_id)
        if not report:
            print("No files to check.")
            return
        ok = 0
        for item in report:
            replicas = ", ".join(f"{s}={state}" for s, state in item["replicas"].items())
            print(f"{item['file_id']}: {item['status']} (replicas: {replicas})")
            if item["status"] in ("OK", "RECOVERED"):
                ok += 1
        print(f"Integrity check completed: {len(report)} files, {ok} consistent, "
              f"{len(report) - ok} with issues.")

    def cmd_status(self, rest):
        summary = self.proxy.system_status()
        print(f"Active Sessions: {summary['active_sessions']} / {summary['max_clients']}")
        if summary["active_users"]:
            print("Active users: " + ", ".join(summary["active_users"]))
        print("Storage servers:")
        for server, state in summary["servers"].items():
            print(f"  {server}: {state}")
        print("File distribution:")
        for server, count in summary["distribution"].items():
            print(f"  {server}: {count} files")
        print(f"Total files: {summary['total_files']}")

    def cmd_config(self, rest):
        config = self.proxy.system_config
        print(f"Storage servers: {len(config['servers'])}")
        print(f"Maximum clients: {config['max_clients']}")
        print(f"Cache capacity limit: {config['cache_size']} files")
        print(f"Operation timeout threshold: {config['operation_timeout']} seconds")

    def cmd_init(self, rest):
        self.proxy.init_system()
        print("System initialized.")

    def cmd_cleanup(self, rest):
        self.proxy.cleanup_system()
        self.client.forget_cache()
        print("System cleaned up.")

    def cmd_help(self, rest):
        print("Commands:")
        for line in HELP_LINES:
            print("  " + line)

    def cmd_exit(self, rest):
        self.running = False


def main():
    shell = Shell()
    shell.run(sys.stdin)
    return 0
