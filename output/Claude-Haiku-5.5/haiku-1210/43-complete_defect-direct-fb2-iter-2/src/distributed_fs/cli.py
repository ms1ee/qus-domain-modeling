"""Command-line interface reading commands from stdin."""
import os
import shlex
import sys

from .client import Client
from .errors import FSError
from .opqueue import OperationQueue
from .proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>        log in as a user
  logout                             log out
  create <filename> <permission>     permission: full | writable | readonly | private
  read <filename>                    read a file
  write <filename> "<content>"       write text content to a file
  delete <filename>                  delete a file
  search <keyword>                   search cache and storage servers
  ls [username]                      list files of a user with distribution status
  clear-cache                        clear the local cache
  integrity                          check replica consistency of all files
  status                             show clients, storage servers and file distribution
  config                             show system configuration
  init                               create the directory structure
  cleanup                            delete user data (config is preserved)
  help                               show this help
  exit                               exit the system"""


def _fmt_locations(locations):
    return " ".join(f"{server}={locations[server]}" for server in sorted(locations))


class Shell:
    def __init__(self, out=None):
        self.out = out if out is not None else sys.stdout
        self.proxy = Proxy()
        self.client = Client(self.proxy)
        self.queue = OperationQueue()
        self.running = True
        self.handlers = {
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
            "quit": self.cmd_exit,
        }

    def say(self, text=""):
        self.out.write(f"{text}\n")
        self.out.flush()

    # ------------------------------------------------------------ main loop
    def run(self, stream):
        try:
            while self.running:
                if getattr(stream, "isatty", lambda: False)():
                    self.out.write("> ")
                    self.out.flush()
                line = stream.readline()
                if line == "":
                    break
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                self.execute(line)
        finally:
            self.shutdown()

    def shutdown(self):
        try:
            self.client.close()
        except Exception:
            pass
        self.out.flush()

    def _record_queue(self, command, args, status, message):
        """Record the command in the temp/ operation queue (best effort)."""
        try:
            target = args[0] if args else "-"
            path = self.queue.submit(f"client_{os.getpid()}",
                                     self.client.username or "-",
                                     command.upper().replace("-", "_"),
                                     target)
            self.queue.complete(path, status, message)
        except OSError:
            pass

    def execute(self, line):
        try:
            tokens = shlex.split(line)
        except ValueError as exc:
            self.say(f"Error: invalid command syntax ({exc})")
            return
        if not tokens:
            return
        command, args = tokens[0].lower(), tokens[1:]
        handler = self.handlers.get(command)
        if handler is None:
            self._record_queue(command, args, "failed", "unknown command")
            self.say(f"Unknown command: {command}. Type 'help' for the command list.")
            return
        try:
            handler(args)
        except FSError as exc:
            self._record_queue(command, args, "failed", exc.message)
            self.say(exc.message)
            return
        except Exception as exc:  # keep the shell alive on unexpected errors
            self._record_queue(command, args, "failed", str(exc))
            self.say(f"Error: {exc}")
            return
        self._record_queue(command, args, "completed", "ok")

    # ------------------------------------------------------------ commands
    def cmd_login(self, args):
        if len(args) != 2:
            return self.say("Usage: login <username> <password>")
        if self.client.session_id:
            return self.say(f"Already logged in as {self.client.username}. Please logout first.")
        self.say(self.client.login(args[0], args[1]))

    def cmd_logout(self, args):
        if not self.client.session_id:
            return self.say("Not logged in.")
        self.say(self.client.logout())

    def cmd_create(self, args):
        if len(args) != 2:
            return self.say("Usage: create <filename> <permission>")
        self.say(self.client.create_file(args[0], args[1]))

    def cmd_read(self, args):
        if len(args) != 1:
            return self.say("Usage: read <filename>")
        self.say(self.client.read_file(args[0]))

    def cmd_write(self, args):
        if len(args) < 2:
            return self.say('Usage: write <filename> "<content>"')
        content = " ".join(args[1:])
        self.say(self.client.write_file(args[0], content))

    def cmd_delete(self, args):
        if len(args) != 1:
            return self.say("Usage: delete <filename>")
        self.say(self.client.delete_file(args[0]))

    def cmd_search(self, args):
        if len(args) != 1:
            return self.say("Usage: search <keyword>")
        result = self.client.search(args[0])
        self.say("Local cache matches:")
        if not result["cache"]:
            self.say("  (none)")
        for name in result["cache"]:
            self.say(f"  {name}")
        self.say("Storage matches:")
        if not result["storage"]:
            self.say("  (none)")
        for item in result["storage"]:
            self.say(f"  {item['identifier']} owner={item['owner']} "
                     f"permission={item['permission']} [{_fmt_locations(item['locations'])}]")

    def cmd_ls(self, args):
        if len(args) > 1:
            return self.say("Usage: ls [username]")
        items = self.client.list_files(args[0] if args else None)
        if not items:
            return self.say("No files found.")
        for item in items:
            self.say(f"  {item['name']:<24} owner={item['owner']} permission={item['permission']} "
                     f"size={item['size']} [{_fmt_locations(item['locations'])}]")

    def cmd_clear_cache(self, args):
        self.say(self.client.clear_cache())

    def cmd_integrity(self, args):
        report = self.proxy.integrity_check(self.client.session_id)
        if not report:
            return self.say("No files to check.")
        for item in report:
            verdict = "CONSISTENT" if item["consistent"] else "INCONSISTENT"
            line = f"{item['identifier']}: {_fmt_locations(item['statuses'])} -> {verdict}"
            if item.get("note"):
                line += f" ({item['note']})"
            self.say(line)

    def cmd_status(self, args):
        st = self.proxy.status()
        self.say("Active clients:")
        if not st["clients"]:
            self.say("  (none)")
        for client in st["clients"]:
            self.say(f"  {client['client_id']} user={client['username']} ({client['status']})")
        self.say("Storage servers:")
        for server in sorted(st["servers"]):
            self.say(f"  {server}: {st['servers'][server]}")
        self.say("File distribution:")
        if not st["files"]:
            self.say("  (none)")
        for item in st["files"]:
            self.say(f"  {item['identifier']} owner={item['owner']} "
                     f"[{_fmt_locations(item['locations'])}]")

    def cmd_config(self, args):
        cfg = self.proxy.config_info()
        self.say("System configuration:")
        self.say(f"  Storage servers: {cfg['storage_servers']}")
        self.say(f"  Maximum clients: {cfg['max_clients']}")
        self.say(f"  Cache capacity limit: {cfg['cache_size']} files")
        self.say(f"  Operation timeout: {cfg['operation_timeout']} seconds")
        self.say(f"  Maximum file size: {cfg['max_file_size']} bytes")

    def cmd_init(self, args):
        self.say(self.proxy.init_system())

    def cmd_cleanup(self, args):
        self.say(self.proxy.cleanup_system())
        self.client.cache_queue.clear()

    def cmd_help(self, args):
        self.say(HELP_TEXT)

    def cmd_exit(self, args):
        self.running = False


def main(stream=None):
    shell = Shell()
    shell.run(stream if stream is not None else sys.stdin)
