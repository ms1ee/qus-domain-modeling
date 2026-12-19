"""Command-line interface for the simplified distributed file system.

Run from the task root with: python src/distributed_fs/main.py
"""
import os
import shlex
import sys

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.errors import FSError  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402


class Shell:
    """Reads commands and dispatches them to the proxy and the client."""

    def __init__(self):
        self.proxy = Proxy()
        self.client = Client(self.proxy)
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
            "status": self.cmd_status,
            "integrity": self.cmd_integrity,
            "config": self.cmd_config,
            "init": self.cmd_init,
            "cleanup": self.cmd_cleanup,
        }

    @property
    def logged_in(self):
        return self.client.session_id is not None

    def _require_session(self):
        if not self.logged_in:
            raise FSError("Please login first.")
        return self.client.session_id

    def _logout_current(self):
        try:
            self.proxy.logout(self.client.session_id)
        except FSError:
            pass
        self.client.cleanup_resources()
        self.client.session_id = None
        self.client.username = None

    def shutdown(self):
        if self.logged_in:
            self._logout_current()

    def handle(self, line):
        """Process one command line. Returns False when the shell should stop."""
        line = line.strip()
        if not line:
            return True
        try:
            parts = shlex.split(line)
        except ValueError:
            print("Invalid command syntax.")
            return True
        if not parts:
            return True
        command, args = parts[0].lower(), parts[1:]
        if command == "exit":
            self.shutdown()
            print("Goodbye.")
            return False
        handler = self.commands.get(command)
        if handler is None:
            print(f"Unknown command: {command}")
            return True
        try:
            handler(args)
        except FSError as error:
            print(error)
        except OSError as error:
            print(f"Error: {error}")
        sys.stdout.flush()
        return True

    # ----- session commands --------------------------------------------------

    def cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.logged_in:
            print(f"Already logged in as {self.client.username}. Please logout first.")
            return
        session_id = self.proxy.login(args[0], args[1])
        self.client.bind_session(session_id, args[0])
        print("Login successful.")

    def cmd_logout(self, args):
        if not self.logged_in:
            print("Not logged in.")
            return
        self._logout_current()
        print("Logged out successfully.")

    # ----- file commands -----------------------------------------------------

    def cmd_create(self, args):
        if len(args) not in (1, 2):
            print("Usage: create <filename> <permission>")
            return
        session_id = self._require_session()
        permission = args[1] if len(args) == 2 else "writable"
        self.proxy.create_file(session_id, args[0], permission)
        print("File created successfully.")

    def cmd_read(self, args):
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        session_id = self._require_session()
        file_id = self.proxy.authorize(session_id, args[0], "read")
        content = self.client.read_file(file_id)
        print(f"--- Content of {args[0]} ---")
        print(content)

    def cmd_write(self, args):
        if not args:
            print('Usage: write <filename> "<content>"')
            return
        session_id = self._require_session()
        content = " ".join(args[1:])
        file_id = self.proxy.write_file(session_id, args[0], content)
        self.client.update_cache(file_id, content)
        print("File written successfully.")

    def cmd_delete(self, args):
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        session_id = self._require_session()
        file_id = self.proxy.delete_file(session_id, args[0])
        self.client.invalidate(file_id)
        print("File deleted successfully.")

    def cmd_search(self, args):
        if len(args) != 1:
            print("Usage: search <keyword>")
            return
        session_id = self._require_session()
        keyword = args[0]
        print("Local cache matches:")
        cached = [name for name in self.client.cached_names() if keyword.lower() in name.lower()]
        if cached:
            for name in cached:
                print(f"  {name}")
        else:
            print("  (none)")
        print("Storage server matches:")
        results = self.proxy.search(session_id, keyword)
        if not results:
            print("  (none)")
        for item in results:
            locations = ", ".join(item["locations"]) or "none"
            access = "yes" if item["accessible"] else "no"
            print(f"  {item['file_id']}  owner={item['owner']} permission={item['permission']} "
                  f"servers={locations} accessible={access}")

    def cmd_ls(self, args):
        if len(args) > 1:
            print("Usage: ls [username]")
            return
        session_id = self._require_session()
        target = args[0] if args else self.client.username
        files = self.proxy.list_files(session_id, target)
        print(f"Files of {target}:")
        if not files:
            print("  (no files)")
        for item in files:
            replicas = " ".join(f"{server}={state}" for server, state in item["replicas"].items())
            print(f"  {item['name']}  permission={item['permission']} size={item['size']} {replicas}")

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    # ----- system commands ---------------------------------------------------

    def cmd_status(self, args):
        status = self.proxy.system_status()
        print(f"Active Sessions: {status['active_sessions']} / {status['max_clients']}")
        print("Storage servers:")
        for server, info in status["servers"].items():
            print(f"  {server}: {info['status']} ({info['files']} files)")
        print("File distribution:")
        if not status["distribution"]:
            print("  (no files)")
        for file_id, locations in status["distribution"].items():
            print(f"  {file_id}: {', '.join(locations) or 'none'}")

    def cmd_integrity(self, args):
        report = self.proxy.integrity_check()
        if not report:
            print("No files to check.")
        for item in report:
            replicas = " ".join(f"{server}={state}" for server, state in item["replicas"].items())
            print(f"{item['file_id']}: {item['status']}")
            print(f"  replicas: {replicas}")
        print("Integrity check completed.")

    def cmd_config(self, args):
        info = self.proxy.config_info()
        print(f"Storage servers: {info['storage_servers']}")
        print(f"Max clients: {info['max_clients']}")
        print(f"Cache capacity limit: {info['cache_size']} files")
        print(f"Operation timeout threshold: {info['operation_timeout']} seconds")

    def cmd_init(self, args):
        self.proxy.init_system()
        print("System initialized.")

    def cmd_cleanup(self, args):
        self.proxy.cleanup_system()
        print("System cleaned up.")


def main():
    shell = Shell()
    try:
        while True:
            line = sys.stdin.readline()
            if line == "":
                break
            if not shell.handle(line):
                break
    except KeyboardInterrupt:
        pass
    finally:
        shell.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
