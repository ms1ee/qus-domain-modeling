"""Command-line entry point.

Run from the task root with:  python src/distributed_fs/main.py
Commands are read line by line from stdin until 'exit' or end of input.
"""

import os
import shlex
import sys

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.common import FSError  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402


class Shell:
    """Parses and executes user commands."""

    def __init__(self):
        self.proxy = Proxy()
        self.client = Client(self.proxy)
        self.running = True
        self.commands = {
            "login": self.cmd_login,
            "logout": self.cmd_logout,
            "exit": self.cmd_exit,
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
        }

    # ------------------------------------------------------------------
    def run(self, stream=None):
        stream = stream or sys.stdin
        try:
            while self.running:
                line = stream.readline()
                if line == "":
                    break
                line = line.strip()
                if not line:
                    continue
                self.dispatch(line)
        except KeyboardInterrupt:
            pass
        finally:
            if self.client.session_id is not None:
                try:
                    self.client.logout()
                except FSError:
                    pass

    def dispatch(self, line):
        parts = line.split(None, 1)
        cmd = parts[0].lower()
        rest = parts[1] if len(parts) > 1 else ""
        handler = self.commands.get(cmd)
        if handler is None:
            print(f"Unknown command: {cmd}. Type 'help' for a list of commands.")
            return
        try:
            handler(rest)
        except FSError as exc:
            print(str(exc))
        except OSError as exc:
            print(f"System error: {exc}")

    def _require_login(self):
        if not self.client.session_id:
            raise FSError("Please login first.")

    # ------------------------------------------------------------------
    def cmd_help(self, rest):
        print("Commands:")
        print("  login <username> <password>")
        print("  logout")
        print("  create <filename> <permission>   (writable | readonly | private | shared)")
        print('  read <filename>')
        print('  write <filename> "<content>"')
        print("  delete <filename>")
        print("  search <keyword>")
        print("  ls")
        print("  clear-cache")
        print("  integrity")
        print("  status")
        print("  config")
        print("  init")
        print("  cleanup")
        print("  exit")

    def cmd_login(self, rest):
        if self.client.session_id:
            raise FSError(f"Already logged in as {self.client.username}. Use logout first.")
        try:
            args = shlex.split(rest)
        except ValueError:
            args = []
        if len(args) != 2:
            raise FSError("Usage: login <username> <password>")
        self.client.login(args[0], args[1])
        print("Login successful.")

    def cmd_logout(self, rest):
        if not self.client.session_id:
            raise FSError("Not logged in.")
        self.client.logout()
        print("Logged out.")

    def cmd_exit(self, rest):
        if self.client.session_id:
            try:
                self.client.logout()
            except FSError:
                pass
        print("Goodbye.")
        self.running = False

    def cmd_create(self, rest):
        self._require_login()
        args = rest.split()
        if len(args) != 2:
            raise FSError("Usage: create <filename> <permission>")
        self.client.create_file(args[0], args[1])
        print("File created successfully.")

    def cmd_read(self, rest):
        self._require_login()
        args = rest.split()
        if len(args) != 1:
            raise FSError("Usage: read <filename>")
        name = args[0]
        content = self.client.read_file(name)
        print(f"--- Content of {name} ---")
        sys.stdout.write(content)
        if not content.endswith("\n"):
            sys.stdout.write("\n")
        sys.stdout.flush()

    def cmd_write(self, rest):
        self._require_login()
        parts = rest.split(None, 1)
        if not parts:
            raise FSError('Usage: write <filename> "<content>"')
        name = parts[0]
        body = parts[1].strip() if len(parts) > 1 else ""
        if len(body) >= 2 and body[0] == '"' and body[-1] == '"':
            body = body[1:-1]
        body = body.replace("\\n", "\n")
        self.client.write_file(name, body)
        print("File written successfully.")

    def cmd_delete(self, rest):
        self._require_login()
        args = rest.split()
        if len(args) != 1:
            raise FSError("Usage: delete <filename>")
        self.client.delete_file(args[0])
        print("File deleted successfully.")

    def cmd_search(self, rest):
        self._require_login()
        keyword = rest.strip()
        if not keyword:
            raise FSError("Usage: search <keyword>")
        cache_hits = self.client.search_cache(keyword)
        results = self.client.search_files(keyword)
        if cache_hits:
            print("Local cache matches: " + ", ".join(cache_hits))
        if not results:
            if not cache_hits:
                print("No matching files found.")
            return
        print("Storage matches:")
        for item in results:
            locations = ", ".join(item["locations"]) or "none"
            print(
                f"  {item['file']}  owner={item['owner']}  "
                f"permission={item['permission']}  locations={locations}"
            )

    def cmd_ls(self, rest):
        self._require_login()
        files = self.client.list_files()
        if not files:
            print("No files found.")
            return
        print(f"Files of {self.client.username}:")
        for item in files:
            locations = ", ".join(item["locations"]) or "none"
            print(
                f"  {item['file']}  permission={item['permission']}  size={item['size']} bytes  "
                f"distribution={locations} ({len(item['locations'])}/{item['total_replicas']})"
            )

    def cmd_clear_cache(self, rest):
        self._require_login()
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, rest):
        self._require_login()
        reports = self.client.integrity()
        if not reports:
            print("No files to check.")
            return
        for report in reports:
            print(f"{report['file']}: {report['status']}")
            if report["replicas"]:
                replicas = ", ".join(f"{s}={st}" for s, st in report["replicas"].items())
                print(f"  replicas: {replicas}")
        print("Integrity check completed.")

    def cmd_status(self, rest):
        st = self.proxy.status()
        print(f"Active Sessions: {st['active_sessions']} / {st['max_clients']}")
        print("Storage Servers:")
        for name, info in st["servers"].items():
            print(f"  {name}: {info['status']} ({info['files']} files)")
        print("File Distribution:")
        if not st["distribution"]:
            print("  (no files)")
        for fid, locations in st["distribution"].items():
            print(f"  {fid}: {', '.join(locations) or 'none'}")

    def cmd_config(self, rest):
        cfg = self.proxy.config()
        print("System Configuration:")
        print(f"  Storage servers: {len(cfg['storage_servers'])}")
        print(f"  Maximum clients: {cfg['max_clients']}")
        print(f"  Cache capacity limit: {cfg['cache_size']} files")
        print(f"  Operation timeout threshold: {cfg['operation_timeout']} seconds")

    def cmd_init(self, rest):
        self.proxy.init_system()
        print("System initialized.")

    def cmd_cleanup(self, rest):
        self.proxy.cleanup_system()
        self.client.clear_cache()
        print("System cleaned up.")


def main():
    shell = Shell()
    shell.run(sys.stdin)


if __name__ == "__main__":
    main()
