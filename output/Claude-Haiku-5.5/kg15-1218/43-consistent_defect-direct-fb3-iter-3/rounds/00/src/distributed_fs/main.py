"""Command line entry point: python src/distributed_fs/main.py"""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.errors import FSError  # noqa: E402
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


class Shell:
    def __init__(self):
        self.proxy = Proxy()
        self.client = Client(self.proxy)

    # ------------------------------------------------------------ loop
    def run(self, stream):
        interactive = hasattr(stream, "isatty") and stream.isatty()
        while True:
            if interactive:
                print("dfs> ", end="", flush=True)
            line = stream.readline()
            if line == "":
                break
            line = line.strip()
            if not line:
                continue
            if not self.dispatch(line):
                break

    def dispatch(self, line):
        """Execute one command line. Returns False when the shell should exit."""
        parts = line.split(None, 1)
        command = parts[0].lower()
        rest = parts[1] if len(parts) > 1 else ""
        if command in ("exit", "quit"):
            return False
        handler = getattr(self, "cmd_" + command.replace("-", "_"), None)
        if handler is None:
            print("Unknown command: %s" % command)
            print("Type 'help' for usage.")
            return True
        try:
            handler(rest)
        except FSError as exc:
            print(str(exc))
        except (OSError, ValueError) as exc:
            print("Error: %s" % exc)
        return True

    # ------------------------------------------------------------ commands
    def cmd_help(self, rest):
        print(HELP_TEXT)

    def cmd_login(self, rest):
        args = rest.split()
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        print(self.client.login(args[0], args[1]))

    def cmd_logout(self, rest):
        print(self.client.logout())

    def cmd_create(self, rest):
        args = rest.split()
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        print(self.client.create_file(args[0], args[1]))

    def cmd_read(self, rest):
        name = rest.strip()
        if not name or len(name.split()) != 1:
            print("Usage: read <filename>")
            return
        content = self.client.read_file(name)
        print("--- Content of %s ---" % name)
        print(content)

    def cmd_write(self, rest):
        parts = rest.split(None, 1)
        if len(parts) < 2:
            print('Usage: write <filename> "<content>"')
            return
        name = parts[0]
        text = parts[1].strip()
        if len(text) < 2 or not (text.startswith('"') and text.endswith('"')):
            print('Usage: write <filename> "<content>"')
            return
        content = text[1:-1]
        print(self.client.write_file(name, content))

    def cmd_delete(self, rest):
        name = rest.strip()
        if not name or len(name.split()) != 1:
            print("Usage: delete <filename>")
            return
        print(self.client.delete_file(name))

    def cmd_search(self, rest):
        keyword = rest.strip()
        if not keyword:
            print("Usage: search <keyword>")
            return
        result = self.client.search(keyword)
        print("Local cache matches:")
        if not result["cache"]:
            print("  (none)")
        for name in result["cache"]:
            print("  %s" % name)
        print("Storage server matches:")
        if not result["storage"]:
            print("  (none)")
        for item in result["storage"]:
            locations = ", ".join(item["locations"]) or "none"
            print("  %s [%s] on: %s" % (item["identifier"], item["permission"], locations))

    def cmd_ls(self, rest):
        target = rest.strip() or None
        label = target or self.client.username or "-"
        files = self.client.list_files(target)
        print("Files of %s:" % label)
        if not files:
            print("  (no files)")
        for item in files:
            replicas = " ".join("%s=%s" % (s, st) for s, st in sorted(item["replicas"].items()))
            print("  %s  permission=%s  size=%dB  replicas: %s" % (
                item["file_name"], item["permission"], item["size"], replicas))

    def cmd_clear_cache(self, rest):
        print(self.client.clear_cache())

    def cmd_integrity(self, rest):
        report = self.client.integrity_check()
        if not report:
            print("No files to check.")
            return
        for item in report:
            replicas = " ".join("%s=%s" % (s, st) for s, st in sorted(item["replicas"].items()))
            extra = ""
            if item["repaired"]:
                extra = " (recovered: %s)" % ", ".join(item["repaired"])
            print("%s/%s: %s  replicas: %s%s" % (
                item["owner"], item["file_name"], item["status"], replicas, extra))

    def cmd_status(self, rest):
        status = self.proxy.system_status()
        print("Active Sessions: %d / %d" % (status["active_sessions"], status["max_clients"]))
        print("Storage Servers:")
        for server, state in sorted(status["servers"].items()):
            print("  %s: %s" % (server, state))
        print("File Distribution:")
        for server, count in sorted(status["distribution"].items()):
            print("  %s: %d replica(s)" % (server, count))
        print("Total files: %d" % status["total_files"])

    def cmd_config(self, rest):
        summary = self.proxy.config_summary()
        print("Storage servers: %d" % summary["storage_servers"])
        print("Maximum clients: %d" % summary["max_clients"])
        print("Cache capacity limit: %d files" % summary["cache_size"])
        print("Operation timeout threshold: %d seconds" % summary["operation_timeout"])

    def cmd_init(self, rest):
        print(self.proxy.init_system())

    def cmd_cleanup(self, rest):
        print(self.proxy.cleanup_system())
        self.client.clear_cache()


def main():
    shell = Shell()
    try:
        shell.run(sys.stdin)
    except KeyboardInterrupt:
        pass
    finally:
        if shell.client.is_logged_in():
            shell.client.logout()
    return 0


if __name__ == "__main__":
    sys.exit(main())
