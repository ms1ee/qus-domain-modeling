"""Entry point of the simplified distributed file system.

Run as a script from the task root:  python src/distributed_fs/main.py
Commands are read line by line from stdin.
"""
import os
import shlex
import sys

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.errors import FSError  # noqa: E402
from distributed_fs.permission import MODES  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402


HELP_TEXT = """Commands:
  login <username> <password>        log in as a user
  logout                             log out the current user
  create <filename> <permission>     create a file (full | writable | readonly | private)
  read <filename>                    read a file
  write <filename> "<content>"       write text content to a file
  delete <filename>                  delete a file
  search <keyword>                   search cache and storage servers
  ls [username]                      list files of a user and their distribution
  clear-cache                        clear the local cache
  integrity                          check data integrity of all files
  status                             show clients, storage servers and file distribution
  config                             show core system configuration
  init                               initialize system directories and config
  cleanup                            delete user data (config is preserved)
  help                               show this help
  exit                               exit the system"""


def _yes_no(value):
    return "yes" if value else "no"


class Shell:
    def __init__(self):
        self.proxy = Proxy()
        self.client = Client(self.proxy)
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

    # ----------------------------------------------------------- driver
    def run(self, lines):
        try:
            for raw in lines:
                line = raw.strip()
                if not line or line.startswith("#"):
                    continue
                try:
                    args = shlex.split(line)
                except ValueError:
                    print("Invalid command syntax.")
                    continue
                if not self.execute(args):
                    break
        finally:
            self.shutdown()

    def execute(self, args):
        cmd = args[0].lower()
        if cmd in ("exit", "quit"):
            print("Goodbye.")
            return False
        handler = self.commands.get(cmd)
        if handler is None:
            print(f"Unknown command: {cmd}. Type 'help' for usage.")
            return True
        try:
            handler(args[1:])
        except FSError as exc:
            print(exc.message)
        except OSError as exc:
            print(f"System error: {exc}")
        return True

    def shutdown(self):
        if self.client.session_id:
            self._logout_current()
        self.client.release()

    # ----------------------------------------------------------- helpers
    def _require_login(self):
        if not self.client.session_id:
            raise FSError("Please login first.")
        return self.client.session_id

    def _logout_current(self):
        try:
            self.proxy.logout(self.client.session_id)
        except FSError:
            pass
        self.client.clear_cache()
        self.client.set_session(None, None)

    # ----------------------------------------------------------- commands
    def cmd_help(self, args):
        print(HELP_TEXT)

    def cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client.session_id:
            self._logout_current()
        session_id = self.proxy.login(args[0], args[1])
        self.client.set_session(session_id, args[0])
        print(f"Login successful. Welcome, {args[0]}.")

    def cmd_logout(self, args):
        self._require_login()
        self._logout_current()
        print("Logged out successfully.")

    def cmd_create(self, args):
        if len(args) not in (1, 2):
            print("Usage: create <filename> <permission>")
            return
        session_id = self._require_login()
        permission = args[1] if len(args) == 2 else "private"
        if permission not in MODES:
            print("Invalid permission. Use one of: full, writable, readonly, private.")
            return
        print(self.proxy.create_file(session_id, args[0], permission))

    def cmd_read(self, args):
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        self._require_login()
        content = self.client.read_file(args[0])
        print(f"--- {args[0]} [source: {self.client.last_source}] ---")
        print(content)
        print("---")

    def cmd_write(self, args):
        if len(args) < 2:
            print('Usage: write <filename> "<content>"')
            return
        self._require_login()
        content = " ".join(args[1:])
        print(self.client.write_file(args[0], content))

    def cmd_delete(self, args):
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        self._require_login()
        print(self.client.delete_file(args[0]))

    def cmd_search(self, args):
        if len(args) != 1:
            print("Usage: search <keyword>")
            return
        session_id = self._require_login()
        keyword = args[0]
        cached = self.client.search_cache(keyword)
        print("Local cache: " + (", ".join(cached) if cached else "no matches"))
        results = self.proxy.search(session_id, keyword)
        if not results:
            print("Storage servers: no matches")
        for r in results:
            locs = ",".join(r["locations"]) or "none"
            print(f"{r['file_name']} owner={r['owner']} permission={r['permission']} "
                  f"readable={_yes_no(r['readable'])} locations={locs}")

    def cmd_ls(self, args):
        if len(args) > 1:
            print("Usage: ls [username]")
            return
        session_id = self._require_login()
        target = args[0] if args else self.client.username
        files = self.proxy.list_files(session_id, target)
        print(f"Files of {target}:")
        if not files:
            print("  (no files)")
        for e in files:
            replicas = ", ".join(f"{s}:{st}" for s, st in sorted(e["replicas"].items()))
            print(f"  {e['file_name']} owner={e['owner']} permission={e['permission']} "
                  f"size={e['size']}B replicas: {replicas}")

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, args):
        session_id = self._require_login()
        report = self.proxy.integrity_check(session_id)
        if not report:
            print("No files to check.")
            return
        for r in report:
            replicas = ", ".join(f"{s}:{st}" for s, st in sorted(r["replicas"].items()))
            recovered = ",".join(r["recovered"]) or "none"
            print(f"{r['file_name']} (owner {r['owner']}): exists={_yes_no(r['exists'])} "
                  f"content_ok={_yes_no(r['content_ok'])} consistent={_yes_no(r['consistent'])} "
                  f"replicas: {replicas} recovered: {recovered}")

    def cmd_status(self, args):
        report = self.proxy.status_report()
        print("Active clients:")
        if not report["clients"]:
            print("  none")
        for c in report["clients"]:
            print(f"  {c['username']} | {c['client_id']} | session {c['session_id'][:8]} "
                  f"| since {c['login_time']}")
        print("Storage servers:")
        for s in report["servers"]:
            state = "online" if s["available"] else "offline"
            print(f"  {s['name']}: {state}, {s['files']} file replica(s)")
        print("File distribution:")
        if not report["files"]:
            print("  no files")
        for f in report["files"]:
            replicas = ", ".join(f"{s}={st}" for s, st in sorted(f["replicas"].items()))
            print(f"  {f['file_name']} (owner {f['owner']}): {replicas}")

    def cmd_config(self, args):
        cfg = self.proxy.get_config()
        servers = cfg.get("storage_servers", [])
        print("System configuration:")
        print(f"  Storage servers: {len(servers)} ({', '.join(servers)})")
        print(f"  Replica count: {cfg.get('replica_count')}")
        print(f"  Maximum clients: {cfg.get('max_clients')}")
        print(f"  Cache capacity limit: {cfg.get('cache_size')} files per client")
        print(f"  Operation timeout threshold: {cfg.get('operation_timeout')} seconds")
        print(f"  Maximum file size: {cfg.get('max_file_size')} bytes")

    def cmd_init(self, args):
        print(self.proxy.init_system())

    def cmd_cleanup(self, args):
        print(self.proxy.cleanup())


def main():
    shell = Shell()
    print("Distributed file system ready. Type 'help' for commands.")
    shell.run(sys.stdin)


if __name__ == "__main__":
    main()
