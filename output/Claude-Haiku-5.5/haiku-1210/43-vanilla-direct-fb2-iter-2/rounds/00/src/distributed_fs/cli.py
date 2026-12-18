"""Interactive command loop reading commands line by line from stdin."""
import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.errors import AuthError, DFSError, MaxClientsError
from distributed_fs.proxy import Proxy

USAGE = {
    "login": "Usage: login <username> <password>",
    "create": "Usage: create <filename> <permission>  (permission: full, writable, readonly, private)",
    "read": "Usage: read <filename>",
    "write": 'Usage: write <filename> "<content>"',
    "delete": "Usage: delete <filename>",
    "search": "Usage: search <keyword>",
    "ls": "Usage: ls [username]",
}

HELP_LINES = [
    "Commands:",
    "  login <username> <password>        log in as a user",
    "  logout                             log out",
    "  create <filename> <permission>     create a file (full, writable, readonly, private)",
    "  read <filename>                    read a file",
    '  write <filename> "<content>"       write text content to a file',
    "  delete <filename>                  delete a file",
    "  search <keyword>                   search cache and storage servers",
    "  ls [username]                      list files and their distribution",
    "  clear-cache                        clear the local cache",
    "  integrity                          check replica integrity and recover",
    "  status                             show sessions, servers and file distribution",
    "  config                             show system configuration",
    "  init                               initialize directory structure",
    "  cleanup                            delete user data (config is kept)",
    "  help                               show this help",
    "  exit                               exit the system",
]


class Shell:
    def __init__(self, stdin=None):
        self.stdin = stdin if stdin is not None else sys.stdin
        self.proxy = Proxy()
        self.client = Client(self.proxy)
        self.session_id = None
        self.commands = {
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

    # ----- main loop --------------------------------------------------------------
    def _is_interactive(self):
        try:
            return self.stdin.isatty()
        except (AttributeError, ValueError):
            return False

    def run(self):
        try:
            self.session_id = self.proxy.connect()
        except MaxClientsError as exc:
            print(str(exc))
            return 1
        self.client.session_id = self.session_id
        interactive = self._is_interactive()
        try:
            while True:
                if interactive:
                    sys.stdout.write("dfs> ")
                    sys.stdout.flush()
                line = self.stdin.readline()
                if not line:
                    break
                line = line.strip()
                if not line:
                    continue
                if not self.execute(line):
                    break
        except KeyboardInterrupt:
            pass
        finally:
            self.shutdown()
        return 0

    def shutdown(self):
        try:
            if self.client.username:
                self.client.logout()
        except DFSError:
            pass
        try:
            self.client.cleanup_resources()
        finally:
            if self.session_id:
                self.proxy.disconnect(self.session_id)

    def execute(self, line):
        """Run one command. Returns False when the shell should stop."""
        try:
            parts = shlex.split(line)
        except ValueError:
            print("Invalid command syntax. Check quotes.")
            return True
        if not parts:
            return True
        command = parts[0].lower()
        args = parts[1:]
        handler = self.commands.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for available commands.")
            return True
        try:
            result = handler(args)
        except DFSError as exc:
            print(str(exc))
            return True
        except OSError as exc:
            print(f"System error: {exc}")
            return True
        return result is not False

    def _require_login(self):
        if not self.client.username:
            raise AuthError("Please login first.")

    # ----- handlers -----------------------------------------------------------------
    def _cmd_login(self, args):
        if len(args) != 2:
            print(USAGE["login"])
            return
        username, password = args
        self.client.login(username, password)
        print("Login successful.")

    def _cmd_logout(self, args):
        if not self.client.username:
            print("Not logged in.")
            return
        self.client.logout()
        print("Logged out.")

    def _cmd_create(self, args):
        if len(args) != 2:
            print(USAGE["create"])
            return
        self._require_login()
        file_name, permission = args[0], args[1].lower()
        self.client.create_file(file_name, permission)
        print("File created successfully.")

    def _cmd_read(self, args):
        if len(args) != 1:
            print(USAGE["read"])
            return
        self._require_login()
        file_name = args[0]
        content = self.client.read_file(file_name)
        print(f"--- Content of {file_name} ---")
        print(content)

    def _cmd_write(self, args):
        if len(args) < 2:
            print(USAGE["write"])
            return
        self._require_login()
        file_name = args[0]
        content = " ".join(args[1:])
        self.client.write_file(file_name, content)
        print("File written successfully.")

    def _cmd_delete(self, args):
        if len(args) != 1:
            print(USAGE["delete"])
            return
        self._require_login()
        self.client.delete_file(args[0])
        print("File deleted successfully.")

    def _cmd_search(self, args):
        if len(args) != 1:
            print(USAGE["search"])
            return
        self._require_login()
        keyword = args[0]
        results = self.proxy.search_files(self.session_id, keyword)
        cached = [n for n in self.client.cached_names() if keyword.lower() in n.lower()]
        if not results and not cached:
            print("No files found.")
            return
        print(f"Found {len(results)} file(s) matching '{keyword}':")
        result_names = set()
        for info in results:
            result_names.add(info["name"])
            mark = " [cached]" if info["name"] in cached else ""
            replicas = ", ".join(info["replicas"]) or "none"
            print(
                f"  {info['name']} (owner: {info['owner']}, permission: {info['permission']}, "
                f"replicas: {replicas}){mark}"
            )
        for name in cached:
            if name not in result_names:
                print(f"  {name} (local cache only)")

    def _cmd_ls(self, args):
        if len(args) > 1:
            print(USAGE["ls"])
            return
        self._require_login()
        target = args[0] if args else self.client.username
        files = self.proxy.list_files(self.session_id, target)
        if not files:
            print(f"No files found for {target}.")
            return
        print(f"Files of {target}:")
        for info in files:
            replicas = ", ".join(info["replicas"]) or "none"
            print(
                f"  {info['name']} | permission: {info['permission']} | "
                f"replicas: {replicas} | size: {info['size']} bytes"
            )

    def _cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def _cmd_integrity(self, args):
        self._require_login()
        reports = self.proxy.check_integrity(self.session_id)
        if not reports:
            print("No files to check.")
            return
        print(f"Integrity check of {len(reports)} file(s):")
        consistent = 0
        for report in reports:
            states = ", ".join(f"{server}={state}" for server, state in sorted(report["states"].items()))
            if report["status"] == "consistent":
                consistent += 1
            print(f"  {report['identifier']}: {report['status'].upper()} [{states}]")
        print(f"Summary: {consistent} consistent, {len(reports) - consistent} needing attention or recovered.")

    def _cmd_status(self, args):
        info = self.proxy.status(self.session_id)
        print(f"Active Sessions: {info['active_sessions']} / {info['max_clients']}")
        for session in info["sessions"]:
            print(
                f"  {session['session_id']} | user: {session.get('username') or '-'} | "
                f"status: {session.get('status', 'offline')}"
            )
        print("Storage Servers:")
        for name, state in sorted(info["servers"].items()):
            status = "online" if state["online"] else "offline"
            print(f"  {name}: {status} ({state['files']} file(s))")
        print("File Distribution:")
        if not info["distribution"]:
            print("  (no files)")
        for identifier, replicas in sorted(info["distribution"].items()):
            print(f"  {identifier}: {', '.join(replicas) or 'none'}")

    def _cmd_config(self, args):
        config = self.proxy.config_info()
        print("System Configuration:")
        print(f"  Storage servers: {config['storage_servers']}")
        print(f"  Maximum clients: {config['max_clients']}")
        print(f"  Cache capacity limit: {config['cache_size']} files")
        print(f"  Operation timeout threshold: {config['operation_timeout']} seconds")

    def _cmd_init(self, args):
        self.proxy.init_system()
        print("System initialized.")

    def _cmd_cleanup(self, args):
        self.proxy.cleanup()
        self.client.clear_cache()
        print("System cleaned up.")

    def _cmd_help(self, args):
        for line in HELP_LINES:
            print(line)

    def _cmd_exit(self, args):
        print("Exiting system.")
        return False
