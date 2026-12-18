"""Command-line interface: reads commands line by line from stdin."""

import shlex
import sys

from distributed_fs import layout
from distributed_fs.client import Client
from distributed_fs.proxy import Proxy, ProxyError

HELP_LINES = [
    "Commands:",
    "  login <username> <password>        log in as a user",
    "  logout                             log out",
    "  create <filename> <permission>     create a file (full, writable, readonly, private)",
    "  read <filename>                    read a file",
    "  write <filename> \"<content>\"       write a file",
    "  delete <filename>                  delete a file",
    "  search <keyword>                   search cache and storage servers",
    "  ls [username]                      list files of a user and their distribution",
    "  clear-cache                        clear the local cache",
    "  integrity                          check replica integrity and repair",
    "  status                             show clients, servers and file distribution",
    "  config                             show system configuration",
    "  init                               create the directory structure",
    "  cleanup                            delete user data (config is kept)",
    "  logout / exit                      log out / exit the system",
]


class Shell:
    def __init__(self, output=None):
        self.output = output if output is not None else sys.stdout
        self.proxy = Proxy()
        self.client = Client(self.proxy)
        self.handlers = {
            "help": self._cmd_help,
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
            "exit": self._cmd_exit,
            "quit": self._cmd_exit,
        }

    # ------------------------------------------------------------------
    def _print(self, text=""):
        print(text, file=self.output, flush=True)

    def _usage(self, text):
        self._print(f"Usage: {text}")
        return True

    def _require_login(self):
        if self.client.session_id is None:
            raise ProxyError("Not logged in. Use: login <username> <password>")
        return self.client.username

    def _shutdown(self):
        if self.client.session_id is not None:
            try:
                self.client.logout()
            except ProxyError:
                pass

    # ------------------------------------------------------------------
    def run(self, stream):
        interactive = hasattr(stream, "isatty") and stream.isatty()
        while True:
            if interactive:
                print("> ", end="", file=self.output, flush=True)
            line = stream.readline()
            if line == "":
                break
            if not self.execute(line):
                break
        self._shutdown()

    def execute(self, line):
        """Execute one command line. Returns False when the shell should stop."""
        line = line.strip()
        if not line or line.startswith("#"):
            return True
        try:
            tokens = shlex.split(line)
        except ValueError:
            self._print("Invalid command syntax.")
            return True
        command, args = tokens[0].lower(), tokens[1:]
        handler = self.handlers.get(command)
        if handler is None:
            self._print(f"Unknown command: {command}. Type 'help' for available commands.")
            return True
        try:
            result = handler(args)
        except ProxyError as exc:
            self._print(str(exc))
            return True
        except OSError as exc:
            self._print(f"Error: {exc}")
            return True
        return result is not False

    # ------------------------------------------------------------------
    def _cmd_help(self, args):
        for line in HELP_LINES:
            self._print(line)
        return True

    def _cmd_login(self, args):
        if len(args) != 2:
            return self._usage("login <username> <password>")
        if self.client.session_id is not None:
            self._print(f"Already logged in as {self.client.username}.")
            return True
        self.client.login(args[0], args[1])
        self._print(f"Login successful. Welcome, {args[0]}.")
        return True

    def _cmd_logout(self, args):
        self.client.logout()
        self._print("Logged out.")
        return True

    def _cmd_create(self, args):
        if len(args) != 2:
            return self._usage("create <filename> <permission>")
        self._require_login()
        self.client.create_file(args[0], args[1])
        self._print("File created successfully.")
        return True

    def _cmd_read(self, args):
        if len(args) != 1:
            return self._usage("read <filename>")
        self._require_login()
        self._print(self.client.read_file(args[0]))
        return True

    def _cmd_write(self, args):
        if not args:
            return self._usage('write <filename> "<content>"')
        self._require_login()
        content = " ".join(args[1:])
        self.client.write_file(args[0], content)
        self._print("File written successfully.")
        return True

    def _cmd_delete(self, args):
        if len(args) != 1:
            return self._usage("delete <filename>")
        self._require_login()
        self.client.delete_file(args[0])
        self._print("File deleted successfully.")
        return True

    def _cmd_search(self, args):
        if len(args) != 1:
            return self._usage("search <keyword>")
        self._require_login()
        cached, remote = self.client.search(args[0])
        if not cached and not remote:
            self._print("No matching files found.")
            return True
        for name in cached:
            self._print(f"[cache] {name}")
        for entry in remote:
            access_text = "readable" if entry["readable"] else "restricted"
            self._print(f"[server] {entry['file_name']} owner={entry['owner']} "
                        f"permission={entry['permission']} "
                        f"locations={','.join(entry['locations'])} access={access_text}")
        return True

    def _cmd_ls(self, args):
        if len(args) > 1:
            return self._usage("ls [username]")
        user = self._require_login()
        owner = args[0] if args else None
        entries = self.client.list_files(owner)
        self._print(f"Files of {owner or user}:")
        if not entries:
            self._print("  No files found.")
            return True
        for entry in entries:
            distribution = ", ".join(f"{sid}={state}"
                                     for sid, state in sorted(entry["distribution"].items()))
            self._print(f"  {entry['file_name']:<20} permission={entry['permission']} "
                        f"size={entry['size']} distribution: {distribution}")
        return True

    def _cmd_clear_cache(self, args):
        self.client.clear_cache()
        self._print("Cache cleared.")
        return True

    def _cmd_integrity(self, args):
        self._require_login()
        report = self.client.integrity_check()
        if not report:
            self._print("No files to check.")
            return True
        consistent_count = 0
        for item in report:
            if item["consistent"]:
                consistent_count += 1
            status = "CONSISTENT" if item["consistent"] else "INCONSISTENT"
            if item.get("note"):
                self._print(f"{item['file_id']}: {item['note']} -> {status}")
                continue
            replicas = ", ".join(f"{sid}={state}" for sid, state in sorted(item["replicas"].items()))
            self._print(f"{item['file_id']}: {replicas} -> {status}")
        self._print(f"Checked {len(report)} file(s); {consistent_count} consistent.")
        return True

    def _cmd_status(self, args):
        info = self.proxy.status()
        self._print(f"Active clients: {len(info['clients'])} / {info['max_clients']}")
        for client in info["clients"]:
            self._print(f"  {client['client_id']} user={client['username']} "
                        f"status={client['login_status']} since={client['login_time']}")
        self._print("Storage servers:")
        for server in info["servers"]:
            self._print(f"  {server['name']}: {server['status']} ({server['path']})")
        self._print("File distribution:")
        if not info["files"]:
            self._print("  (no files)")
        for item in info["files"]:
            self._print(f"  {item['file_id']} owner={item['owner']} "
                        f"replicas={','.join(item['locations'])}")
        return True

    def _cmd_config(self, args):
        info = self.proxy.config_info()
        self._print(f"Storage server count: {info['storage_server_count']}")
        self._print(f"Maximum clients: {info['max_clients']}")
        self._print(f"Cache capacity limit: {info['cache_capacity']} files")
        self._print(f"Operation timeout: {info['operation_timeout']} seconds")
        return True

    def _cmd_init(self, args):
        layout.init_system()
        self._print("System initialized.")
        return True

    def _cmd_cleanup(self, args):
        layout.cleanup_user_data()
        self.client.clear_cache()
        self._print("System cleaned up.")
        return True

    def _cmd_exit(self, args):
        self._shutdown()
        self._print("Goodbye.")
        return False


def run(argv=None):
    shell = Shell()
    shell.run(sys.stdin)
    return 0
