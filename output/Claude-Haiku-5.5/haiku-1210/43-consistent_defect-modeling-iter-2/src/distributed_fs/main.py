"""Command-line entry point.

Run as a script:  python src/distributed_fs/main.py
Commands are read line by line from stdin.
"""
import os
import sys

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.errors import DFSError  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402

HELP_TEXT = """Commands:
  login <username> <password>
  logout
  create <filename> <permission>     permission: writable | readonly | private | shared
  read <filename>
  write <filename> "<content>"
  delete <filename>
  search <keyword>
  ls [username]
  clear-cache
  integrity
  status
  config
  init
  cleanup
  help
  exit"""


def _parse_write(rest):
    parts = rest.split(None, 1)
    if len(parts) < 2:
        return None, None
    name = parts[0]
    content = parts[1].strip()
    if len(content) >= 2 and content[0] == '"' and content[-1] == '"':
        content = content[1:-1]
    return name, content


class Shell:
    """Dispatches user commands to the client and proxy."""

    def __init__(self, proxy, client):
        self.proxy = proxy
        self.client = client

    def run(self, stream):
        try:
            while True:
                raw = stream.readline()
                if raw == "":
                    break
                line = raw.strip()
                if not line:
                    continue
                if not self.execute(line):
                    break
                sys.stdout.flush()
        finally:
            if self.client.session_id:
                try:
                    self.client.logout()
                except DFSError:
                    pass
            sys.stdout.flush()

    def execute(self, line):
        """Execute one command. Returns False when the shell should exit."""
        parts = line.split(None, 1)
        cmd = parts[0].lower()
        rest = parts[1].strip() if len(parts) > 1 else ""
        args = rest.split()
        try:
            return self._dispatch(cmd, rest, args)
        except DFSError as exc:
            print(str(exc))
        except OSError as exc:
            print("Error: %s" % exc)
        return True

    def _dispatch(self, cmd, rest, args):
        if cmd == "login":
            if len(args) != 2:
                print("Usage: login <username> <password>")
                return True
            self.client.login(args[0], args[1])
            print("Login successful.")

        elif cmd == "logout":
            self.client.logout()
            print("Logged out.")

        elif cmd == "create":
            if len(args) != 2:
                print("Usage: create <filename> <permission>")
                return True
            self.client.create_file(args[0], args[1])
            print("File created successfully.")

        elif cmd == "read":
            if len(args) != 1:
                print("Usage: read <filename>")
                return True
            content = self.client.read_file(args[0])
            print("--- Content of %s ---" % args[0])
            print(content)

        elif cmd == "write":
            name, content = _parse_write(rest)
            if name is None:
                print('Usage: write <filename> "<content>"')
                return True
            self.client.write_file(name, content)
            print("File written successfully.")

        elif cmd == "delete":
            if len(args) != 1:
                print("Usage: delete <filename>")
                return True
            self.client.delete_file(args[0])
            print("File deleted successfully.")

        elif cmd == "search":
            if not rest:
                print("Usage: search <keyword>")
                return True
            local, remote = self.client.search(rest)
            print("Local cache matches:")
            if not local:
                print("  (none)")
            for name in local:
                print("  %s" % name)
            print("Storage server matches:")
            if not remote:
                print("  (none)")
            for item in remote:
                print("  %s/%s (permission=%s, servers=%s)" % (
                    item["owner"], item["file_name"], item["permission"],
                    ",".join(item["servers"])))

        elif cmd == "ls":
            if len(args) > 1:
                print("Usage: ls [username]")
                return True
            target = args[0] if args else None
            files = self.client.list_files(target)
            print("Files of %s:" % (target or self.client.username))
            if not files:
                print("  (no accessible files)")
            for item in files:
                replicas = ", ".join("%s=%s" % pair for pair in sorted(item["replicas"].items()))
                print("  %s | permission=%s | size=%d | replicas: %s" % (
                    item["file_name"], item["permission"], item["size"], replicas))

        elif cmd == "clear-cache":
            self.client.clear_cache()
            print("Cache cleared.")

        elif cmd == "integrity":
            self.client._require_session()
            results = self.proxy.integrity_check(self.client.session_id)
            if not results:
                print("No files to check.")
            for item in results:
                replicas = ", ".join("%s=%s" % pair for pair in sorted(item["replicas"].items()))
                print("%s: %s [%s]" % (item["file_id"], item["status"], replicas))

        elif cmd == "status":
            self._print_status(self.proxy.system_status())

        elif cmd == "config":
            config = self.proxy.get_config()
            print("System configuration:")
            print("  Storage server count: %d" % len(config["storage_servers"]))
            print("  Maximum clients: %d" % config["max_clients"])
            print("  Cache capacity limit: %d" % config["cache_size"])
            print("  Operation timeout threshold: %d seconds" % config["operation_timeout"])

        elif cmd == "init":
            self.proxy.init_system()
            print("System initialized.")

        elif cmd == "cleanup":
            self.proxy.cleanup()
            print("System cleaned up.")

        elif cmd == "help":
            print(HELP_TEXT)

        elif cmd == "exit":
            print("Goodbye.")
            return False

        else:
            print("Unknown command: %s" % cmd)
        return True

    @staticmethod
    def _print_status(status):
        print("Active Sessions: %d / %d" % (status["active_sessions"], status["max_clients"]))
        if status["active_users"]:
            print("Active users: %s" % ", ".join(status["active_users"]))
        print("Storage servers:")
        for server in status["servers"]:
            print("  %s: %s (files: %d)" % (server["server_id"], server["health"], server["file_count"]))
        print("File distribution:")
        distribution = status["distribution"]
        if not distribution:
            print("  (no files)")
        for file_id in sorted(distribution):
            print("  %s: %s" % (file_id, ", ".join(distribution[file_id])))


def main():
    proxy = Proxy()
    client = Client(proxy)
    shell = Shell(proxy, client)
    shell.run(sys.stdin)
    return 0


if __name__ == "__main__":
    sys.exit(main())
