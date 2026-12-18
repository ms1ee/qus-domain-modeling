"""Command-line shell reading commands from stdin."""
import sys
import shlex

from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>
  logout
  create <filename> <permission>      permission: writable | readonly | private | shared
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
    def __init__(self, stdin=None, stdout=None):
        self.stdin = stdin or sys.stdin
        self.out = stdout or sys.stdout
        self.proxy = Proxy()
        self.client = Client(self.proxy)
        self.running = True
        self.handlers = {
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
            "exit": self.cmd_exit,
        }

    def say(self, message=""):
        self.out.write(f"{message}\n")
        self.out.flush()

    # ------------------------------------------------------------ main loop
    def run(self):
        interactive = hasattr(self.stdin, "isatty") and self.stdin.isatty()
        try:
            while self.running:
                if interactive:
                    self.out.write("dfs> ")
                    self.out.flush()
                line = self.stdin.readline()
                if line == "":
                    break
                line = line.strip()
                if not line:
                    continue
                self.dispatch(line)
        finally:
            self.shutdown()

    def shutdown(self):
        if self.client.session_id:
            try:
                self.client.logout()
            except FSError:
                pass
        self.client.remove_local_files()

    def dispatch(self, line):
        try:
            tokens = shlex.split(line)
        except ValueError as exc:
            self.say(f"Invalid command syntax: {exc}")
            return
        if not tokens:
            return
        command = tokens[0].lower()
        handler = self.handlers.get(command)
        if handler is None:
            self.say(f"Unknown command: {tokens[0]}. Type 'help' for available commands.")
            return
        try:
            handler(tokens[1:])
        except FSError as exc:
            self.say(str(exc))

    # ------------------------------------------------------------- handlers
    def cmd_help(self, args):
        self.say(HELP_TEXT)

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
        content = self.client.read_file(args[0])
        self.say(f"--- Content of {args[0]} ---")
        self.out.write(content)
        if content and not content.endswith("\n"):
            self.out.write("\n")
        self.out.flush()

    def cmd_write(self, args):
        if len(args) < 2:
            return self.say('Usage: write <filename> "<content>"')
        self.say(self.client.write_file(args[0], " ".join(args[1:])))

    def cmd_delete(self, args):
        if len(args) != 1:
            return self.say("Usage: delete <filename>")
        self.say(self.client.delete_file(args[0]))

    def cmd_search(self, args):
        if len(args) != 1:
            return self.say("Usage: search <keyword>")
        result = self.client.search_files(args[0])
        if not result["cache"] and not result["storage"]:
            return self.say("No matching files found.")
        for name in result["cache"]:
            self.say(f"[cache] {name}")
        for rec in result["storage"]:
            replicas = ", ".join(f"{sid}={st}" for sid, st in sorted(rec["replicas"].items()))
            self.say(f"[storage] {rec['file_name']} | owner={rec['owner']} | "
                     f"permission={rec['permission']} | replicas: {replicas}")

    def cmd_ls(self, args):
        owner = args[0] if args else self.client.username
        if owner is None:
            return self.say("Not logged in. Please login first.")
        records = self.client.list_files(owner)
        if not records:
            return self.say("No files found.")
        self.say(f"Files of {owner}:")
        cached = set(self.client.cache_queue)
        for rec in records:
            replicas = ", ".join(f"{sid}={st}" for sid, st in sorted(rec["replicas"].items()))
            self.say(f"  {rec['file_name']} | permission={rec['permission']} | "
                     f"size={rec['size']} | replicas: {replicas} | "
                     f"cached={'yes' if rec['file_name'] in cached else 'no'}")

    def cmd_clear_cache(self, args):
        self.say(self.client.clear_cache())

    def cmd_integrity(self, args):
        report = self.proxy.integrity_check()
        if not report:
            return self.say("No files to check.")
        self.say("Integrity check report:")
        for item in report:
            replicas = ", ".join(f"{sid}={st}" for sid, st in sorted(item["replicas"].items()))
            self.say(f"  {item['identifier']} | owner={item['owner']} | "
                     f"status={item['status']} | replicas: {replicas or '-'}")

    def cmd_status(self, args):
        report = self.proxy.status_report()
        self.say(f"Active Sessions: {report['active_sessions']} / {report['max_clients']}")
        self.say("Storage Servers:")
        for srv in report["servers"]:
            self.say(f"  {srv['server_id']}: {srv['health_status']} | files={srv['file_count']} "
                     f"| path={srv['directory']}")
        self.say("File Distribution:")
        if not report["distribution"]:
            self.say("  (no files)")
        for ident, locations in report["distribution"].items():
            self.say(f"  {ident}: {', '.join(locations)}")

    def cmd_config(self, args):
        cfg = self.proxy.system_config
        self.say("System Configuration:")
        self.say(f"  Storage Servers: {len(cfg.get('storage_servers', []))}")
        self.say(f"  Max Clients: {cfg.get('max_clients')}")
        self.say(f"  Cache Capacity Limit: {cfg.get('cache_size')}")
        self.say(f"  Operation Timeout: {cfg.get('operation_timeout')} seconds")

    def cmd_init(self, args):
        self.say(self.proxy.initialize())

    def cmd_cleanup(self, args):
        self.say(self.proxy.cleanup_data())

    def cmd_exit(self, args):
        self.running = False
        self.say("Goodbye.")


def main(argv=None):
    shell = Shell()
    shell.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
