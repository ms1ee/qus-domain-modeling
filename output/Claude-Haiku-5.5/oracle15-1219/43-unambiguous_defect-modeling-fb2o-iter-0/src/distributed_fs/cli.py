"""Command-line shell: reads commands line by line and prints results."""
import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.config import DEFAULT_PERMISSION, PERMISSION_LEVELS
from distributed_fs.errors import ProxyError
from distributed_fs.proxy import Proxy

HELP_LINES = [
    "Commands:",
    "  login <username> <password>        log in",
    "  logout                             log out",
    "  create <filename> <permission>     create a file (full|writable|readonly|private)",
    "  read <filename>                    read a file",
    '  write <filename> "<content>"       write text content to a file',
    "  delete <filename>                  delete a file",
    "  search <keyword>                   search cache and storage servers",
    "  ls [username]                      list a user's files and their distribution",
    "  clear-cache                        clear the local cache",
    "  integrity                          check and repair replica consistency",
    "  status                             show clients, storage servers and file distribution",
    "  config                             show system configuration",
    "  init                               create the directory structure",
    "  cleanup                            delete user data (config/ is preserved)",
    "  help                               show this help",
    "  exit                               log out (if needed) and exit",
]


def _is_interactive(stream):
    try:
        return stream.isatty()
    except (AttributeError, ValueError):
        return False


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

    def run(self, stream):
        interactive = _is_interactive(stream)
        print("Simplified Distributed File System. Type 'help' for commands.")
        while True:
            if interactive:
                sys.stdout.write("dfs> ")
                sys.stdout.flush()
            line = stream.readline()
            if line == "":
                break
            line = line.strip()
            if not line:
                continue
            if line.lower() == "exit":
                break
            try:
                parts = shlex.split(line)
            except ValueError as exc:
                print(f"Invalid command syntax: {exc}")
                continue
            command, args = parts[0].lower(), parts[1:]
            handler = self.commands.get(command)
            if handler is None:
                print(f"Unknown command: {command}. Type 'help' for a list of commands.")
                continue
            try:
                handler(args)
            except ProxyError as exc:
                print(exc)
            except OSError as exc:
                print(f"System error: {exc}")
            except Exception as exc:  # keep the shell alive on unexpected failures
                print(f"Unexpected error: {exc}")
        self.client.shutdown()
        print("Goodbye.")

    @staticmethod
    def _usage(text):
        print(f"Usage: {text}")

    def cmd_help(self, args):
        for line in HELP_LINES:
            print(line)

    def cmd_login(self, args):
        if len(args) != 2:
            return self._usage("login <username> <password>")
        print(self.client.login(args[0], args[1]))

    def cmd_logout(self, args):
        print(self.client.logout())

    def cmd_create(self, args):
        if len(args) not in (1, 2):
            return self._usage("create <filename> <permission>")
        permission = args[1] if len(args) == 2 else DEFAULT_PERMISSION
        if permission.lower() not in PERMISSION_LEVELS:
            print("Invalid permission. Use one of: full, writable, readonly, private.")
            return
        print(self.client.create_file(args[0], permission.lower()))

    def cmd_read(self, args):
        if len(args) != 1:
            return self._usage("read <filename>")
        content = self.client.read_file(args[0])
        size = len(content.encode("utf-8"))
        print(f"--- {args[0]} ({size} bytes, source: {self.client.last_read_source}) ---")
        print(content)

    def cmd_write(self, args):
        if len(args) < 2:
            return self._usage('write <filename> "<content>"')
        content = " ".join(args[1:])
        print(self.client.write_file(args[0], content))

    def cmd_delete(self, args):
        if len(args) != 1:
            return self._usage("delete <filename>")
        print(self.client.delete_file(args[0]))

    def cmd_search(self, args):
        if len(args) != 1:
            return self._usage("search <keyword>")
        result = self.client.search(args[0])
        print("Local cache matches:")
        if result["cache"]:
            for name in result["cache"]:
                print(f"  {name}")
        else:
            print("  (none)")
        print("Storage server matches:")
        if result["servers"]:
            for item in result["servers"]:
                print(f"  {item['file_id']} (owner={item['owner']}, permission={item['level']}) "
                      f"on {', '.join(item['servers'])}")
        else:
            print("  (none)")

    def cmd_ls(self, args):
        if len(args) > 1:
            return self._usage("ls [username]")
        files = self.client.list_files(args[0] if args else None)
        if not files:
            print("No files found.")
            return
        print(f"{'FILE':<28}{'OWNER':<12}{'PERMISSION':<12}{'SIZE':>8}  LOCATIONS")
        for item in files:
            print(f"{item['file_name']:<28}{item['owner']:<12}{item['level']:<12}"
                  f"{str(item['size']):>8}  {', '.join(item['servers'])}")

    def cmd_clear_cache(self, args):
        print(self.client.clear_cache())

    def cmd_integrity(self, args):
        report = self.proxy.integrity_check()
        if not report:
            print("No files found.")
            return
        for entry in report:
            replicas = " ".join(f"{name}={status}" for name, status in sorted(entry["replicas"].items()))
            line = f"{entry['file_id']}: {replicas or '-'} -> {entry['state']}"
            if entry["repaired"]:
                line += f" (repaired: {', '.join(entry['repaired'])})"
            print(line)
        consistent = sum(1 for e in report if e["state"] == "CONSISTENT")
        print(f"Summary: {len(report)} file(s), {consistent} consistent.")

    def cmd_status(self, args):
        status = self.proxy.status()
        clients = status["clients"]
        print(f"Active clients ({len(clients)}/{status['max_clients']}):")
        if not clients:
            print("  (none)")
        for item in clients:
            print(f"  {item['client_id']}  user={item['username']}  "
                  f"status={item['login_status']}  login_time={item['login_time']}")
        print("Storage servers:")
        for server in status["servers"]:
            extra = " (directory restored)" if server["restored"] else ""
            print(f"  {server['name']}: {server['status']}{extra}")
        print("File distribution:")
        if not status["files"]:
            print("  (no files)")
        for item in status["files"]:
            print(f"  {item['file_id']}: {', '.join(item['servers'])}")

    def cmd_config(self, args):
        info = self.proxy.config_info()
        print("System configuration:")
        print(f"  Storage server count:        {info['storage_server_count']}")
        print(f"  Maximum client count:        {info['max_clients']}")
        print(f"  Cache capacity limit:        {info['cache_capacity']} files")
        print(f"  Operation timeout threshold: {info['operation_timeout']} seconds")
        print(f"  Maximum file size:           {info['max_file_size_kb']} KB")

    def cmd_init(self, args):
        print(self.proxy.init_system())

    def cmd_cleanup(self, args):
        print(self.proxy.cleanup_system())


def main():
    shell = Shell()
    shell.run(sys.stdin)
