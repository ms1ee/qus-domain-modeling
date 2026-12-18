"""Command-line interface: reads commands line by line from stdin."""
import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.filelock import LockTimeout
from distributed_fs.proxy import FSError, Proxy

HELP_TEXT = """Commands:
  login <username> <password>        Log in to the system
  logout                             Log out the current user
  create <filename> <permission>     Create a file (writable, readonly, private, shared)
  read <filename>                    Read a file
  write <filename> "<content>"       Write content to a file
  delete <filename>                  Delete a file
  search <keyword>                   Search local cache and storage servers
  ls [username]                      List files and their distribution
  clear-cache                        Clear the local cache
  integrity                          Check data integrity of all files
  status                             Show system status
  config                             Show system configuration
  init                               Initialize system directories and config
  cleanup                            Delete all user data (config is kept)
  help                               Show this help
  exit                               Log out (if needed) and exit"""


def _is_tty(stream):
    try:
        return bool(stream.isatty())
    except (AttributeError, ValueError):
        return False


class Shell:
    """Command dispatcher."""

    def __init__(self, stdin=None, stdout=None):
        self.stdin = stdin if stdin is not None else sys.stdin
        self.stdout = stdout if stdout is not None else sys.stdout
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
        self.stdout.write(f"{text}\n")
        self.stdout.flush()

    def run(self):
        interactive = _is_tty(self.stdin)
        try:
            while True:
                if interactive:
                    self.stdout.write("dfs> ")
                    self.stdout.flush()
                line = self.stdin.readline()
                if line == "":
                    break
                line = line.strip()
                if not line:
                    continue
                if not self.execute(line):
                    break
        except KeyboardInterrupt:
            pass
        finally:
            if self.client.session_id:
                try:
                    self.client.logout()
                except Exception:
                    pass
        return 0

    def execute(self, line):
        """Run one command. Returns False when the shell should exit."""
        try:
            tokens = shlex.split(line)
        except ValueError:
            self.say("Invalid command: unbalanced quotes.")
            return True
        if not tokens:
            return True
        name = tokens[0].lower()
        args = tokens[1:]
        handler = self.commands.get(name)
        if handler is None:
            self.say(f"Unknown command: {name}. Type 'help' for usage.")
            return True
        try:
            result = handler(args)
        except FSError as exc:
            self.say(str(exc))
        except LockTimeout:
            self.say("System is busy. Please retry later.")
        except OSError as exc:
            self.say(f"System error: {exc}")
        else:
            return result is not False
        return True

    # ------------------------------------------------------------ commands

    def cmd_login(self, args):
        if len(args) != 2:
            self.say("Usage: login <username> <password>")
            return None
        if self.client.session_id:
            self.say(f"Already logged in as {self.client.username}. Please logout first.")
            return None
        self.client.login(args[0], args[1])
        self.say("Login successful.")

    def cmd_logout(self, args):
        if not self.client.session_id:
            self.say("Not logged in.")
            return None
        self.client.logout()
        self.say("Logged out.")

    def cmd_create(self, args):
        if len(args) not in (1, 2):
            self.say("Usage: create <filename> <permission>")
            return None
        permission = args[1] if len(args) == 2 else "shared"
        self.client.create_file(args[0], permission)
        self.say("File created successfully.")

    def cmd_read(self, args):
        if len(args) != 1:
            self.say("Usage: read <filename>")
            return None
        content = self.client.read_file(args[0])
        self.say(f"--- Content of {args[0]} ---")
        self.stdout.write(content)
        if content and not content.endswith("\n"):
            self.stdout.write("\n")
        self.stdout.flush()

    def cmd_write(self, args):
        if not args:
            self.say('Usage: write <filename> "<content>"')
            return None
        content = " ".join(args[1:])
        self.client.write_file(args[0], content)
        self.say("File written successfully.")

    def cmd_delete(self, args):
        if len(args) != 1:
            self.say("Usage: delete <filename>")
            return None
        self.client.delete_file(args[0])
        self.say("File deleted successfully.")

    def cmd_search(self, args):
        if not args:
            self.say("Usage: search <keyword>")
            return None
        keyword = " ".join(args)
        local, remote = self.client.search(keyword)
        if not local and not remote:
            self.say("No files found.")
            return None
        self.say(f"Search results for '{keyword}':")
        for name in local:
            self.say(f"  [cache] {name}")
        for item in remote:
            locations = ",".join(item["locations"]) or "none"
            self.say(
                f"  [storage] {item['file']} owner={item['owner']} "
                f"permission={item['permission']} locations={locations}"
            )

    def cmd_ls(self, args):
        if len(args) > 1:
            self.say("Usage: ls [username]")
            return None
        owner = args[0] if args else None
        rows = self.client.list_files(owner)
        if not rows:
            self.say("No files found.")
            return None
        self.say(f"{'OWNER':<10} {'FILE':<24} {'PERMISSION':<11} {'SIZE':>8}  DISTRIBUTION")
        for row in rows:
            distribution = ", ".join(f"{s}={st}" for s, st in row["distribution"].items())
            self.say(
                f"{row['owner']:<10} {row['file']:<24} {row['permission']:<11} "
                f"{row['size']:>8}  {distribution}"
            )

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        self.say("Cache cleared.")

    def cmd_integrity(self, args):
        results = self.client.integrity()
        if not results:
            self.say("No files to check.")
            return None
        self.say("Integrity check results:")
        for item in results:
            replicas = ", ".join(f"{s}={st}" for s, st in item["replicas"].items())
            self.say(f"  {item['file']} (owner={item['owner']}): {item['status']} [{replicas}]")
        self.say(f"Checked {len(results)} file(s).")

    def cmd_status(self, args):
        status = self.client.status()
        self.say(f"Active Sessions: {status['active_sessions']} / {status['max_clients']}")
        self.say("Storage servers:")
        for name, info in status["servers"].items():
            self.say(f"  {name}: {info['state']} (replicas: {info['replicas']})")
        self.say(f"Files tracked: {status['file_count']}")

    def cmd_config(self, args):
        cfg = self.client.config()
        servers = cfg.get("storage_servers", [])
        self.say("System configuration:")
        self.say(f"  Storage servers: {len(servers)} ({', '.join(servers)})")
        self.say(f"  Maximum clients: {cfg.get('max_clients')}")
        self.say(f"  Cache capacity: {cfg.get('cache_size')} files")
        self.say(f"  Operation timeout: {cfg.get('operation_timeout')} seconds")

    def cmd_init(self, args):
        self.proxy.initialize()
        self.say("System initialized.")

    def cmd_cleanup(self, args):
        self.proxy.cleanup()
        self.client.forget_session()
        self.say("System cleaned up.")

    def cmd_help(self, args):
        self.say(HELP_TEXT)

    def cmd_exit(self, args):
        if self.client.session_id:
            self.client.logout()
        self.say("Goodbye.")
        return False


def main(argv=None):
    shell = Shell()
    return shell.run()
