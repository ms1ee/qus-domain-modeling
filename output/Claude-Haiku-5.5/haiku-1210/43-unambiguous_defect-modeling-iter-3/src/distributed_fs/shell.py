"""Command-line shell reading commands line by line from stdin."""
import shlex
import sys

from distributed_fs import paths
from distributed_fs.client import Client
from distributed_fs.errors import FSError, NotLoggedIn
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>      Log in to the system
  logout                           Log out the current user
  create <filename> <permission>   Create a file (full, writable, readonly, private)
  read <filename>                  Read a file (local cache is checked first)
  write <filename> "<content>"     Write text content to a file
  delete <filename>                Delete a file
  search <keyword>                 Search local cache and storage servers
  ls [username]                    List a user's files and their replica status
  clear-cache                      Clear the local cache
  integrity                        Check data integrity of all files
  status                           Show active clients, storage servers, file distribution
  config                           Show system configuration
  init                             Initialize system directories and configuration
  cleanup                          Delete all user data (config/ is preserved)
  help                             Show this help
  exit                             Log out and exit"""

EXPECTED_REPLICAS = len(paths.SERVER_IDS)


class Shell:
    def __init__(self, out=None):
        self.out = out or sys.stdout
        self.proxy = Proxy()
        self.client = Client(self.proxy)
        self.running = True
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
            "exit": self.cmd_exit,
        }

    def say(self, text=""):
        print(text, file=self.out)
        self.out.flush()

    # ----- main loop ------------------------------------------------------
    def run(self, stream=None):
        stream = stream or sys.stdin
        self.say("Distributed file system ready. Type 'help' for a list of commands.")
        try:
            while self.running:
                line = stream.readline()
                if line == "":
                    break
                line = line.strip()
                if not line:
                    continue
                self.execute(line)
        finally:
            self.shutdown()
        return 0

    def shutdown(self):
        try:
            self.client.close()
        except OSError:
            pass

    def execute(self, line):
        try:
            parts = shlex.split(line)
        except ValueError:
            self.say("Invalid command syntax: unmatched quotes.")
            return
        if not parts:
            return
        name = parts[0].lower()
        args = parts[1:]
        handler = self.commands.get(name)
        if handler is None:
            self.say(f"Unknown command: {parts[0]}. Type 'help' for a list of commands.")
            return
        try:
            handler(args)
        except FSError as exc:
            self.say(exc.message)
        except OSError as exc:
            self.say(f"System error: {exc}")

    # ----- commands -------------------------------------------------------
    def cmd_help(self, args):
        self.say(HELP_TEXT)

    def cmd_login(self, args):
        if len(args) != 2:
            self.say("Usage: login <username> <password>")
            return
        if self.client.session_id is not None:
            self.say(f"Already logged in as {self.client.username}. Please logout first.")
            return
        username, password = args
        self.client.login(username, password)
        self.say(f"Login successful. Welcome, {username}!")

    def cmd_logout(self, args):
        if self.client.session_id is None:
            self.say("Not logged in.")
            return
        self.client.logout()
        self.say("Logout successful.")

    def cmd_create(self, args):
        if len(args) != 2:
            self.say("Usage: create <filename> <permission>")
            return
        self.client.create_file(args[0], args[1])
        self.say("File created successfully.")

    def cmd_read(self, args):
        if len(args) != 1:
            self.say("Usage: read <filename>")
            return
        content = self.client.read_file(args[0])
        if content:
            print(content, file=self.out, end="" if content.endswith("\n") else "\n")
        info = self.client.last_info or {}
        self.say(
            f"[file: {info.get('identifier') or '-'} | owner: {info.get('owner') or '-'} "
            f"| permission: {info.get('permission') or '-'} | size: {info.get('size', 0)} bytes "
            f"| source: {info.get('source') or '-'}]"
        )

    def cmd_write(self, args):
        if len(args) < 2:
            self.say('Usage: write <filename> "<content>"')
            return
        name = args[0]
        content = args[1] if len(args) == 2 else " ".join(args[1:])
        self.client.write_file(name, content)
        self.say("File written successfully.")

    def cmd_delete(self, args):
        if len(args) != 1:
            self.say("Usage: delete <filename>")
            return
        self.client.delete_file(args[0])
        self.say("File deleted successfully.")

    def cmd_search(self, args):
        if len(args) != 1:
            self.say("Usage: search <keyword>")
            return
        keyword = args[0]
        cache_matches = self.client.search_cache(keyword)
        results = self.proxy.search(self.client.session_id, keyword)
        if not cache_matches and not results:
            self.say("No files found.")
            return
        self.say("Local cache matches:")
        if cache_matches:
            for name in cache_matches:
                self.say(f"  {name}")
        else:
            self.say("  (none)")
        self.say("Storage server matches:")
        if results:
            for item in results:
                self.say(
                    f"  {item['name']} (owner: {item['owner']}, permission: {item['permission']}, "
                    f"replicas: {len(item['replicas'])}/{EXPECTED_REPLICAS})"
                )
        else:
            self.say("  (none)")

    def cmd_ls(self, args):
        if len(args) > 1:
            self.say("Usage: ls [username]")
            return
        owner = args[0] if args else self.client.username
        if not owner:
            raise NotLoggedIn()
        files = self.proxy.list_files(self.client.session_id, owner)
        if not files:
            self.say(f"No files found for {owner}.")
            return
        self.say(f"Files owned by {owner}:")
        for item in files:
            replicas = ", ".join(item["replicas"]) or "none"
            self.say(
                f"  {item['name']:<20} permission={item['permission']:<9} "
                f"size={item['size']} bytes  version={item['version']}  "
                f"replicas({len(item['replicas'])}/{EXPECTED_REPLICAS}): {replicas}"
            )

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        self.say("Cache cleared.")

    def cmd_integrity(self, args):
        results = self.proxy.integrity_check(self.client.session_id)
        if not results:
            self.say("No files to check.")
            return
        for item in results:
            states = ", ".join(f"{key}: {value}" for key, value in sorted(item["replicas"].items()))
            line = f"{item['identifier']}: {item['status']} ({states})"
            if item["repaired"]:
                line += f" repaired: {', '.join(item['repaired'])}"
            self.say(line)

    def cmd_status(self, args):
        status = self.proxy.status(self.client.session_id)
        sessions = status["active_clients"]
        self.say(f"Active clients: {len(sessions)}/{status['max_clients']}")
        if sessions:
            self.say("  CLIENT_ID    PID        USER        LOGIN_TIME")
            for session in sessions:
                self.say(
                    f"  {str(session.get('client_id')):<12} {str(session.get('pid')):<10} "
                    f"{str(session.get('username')):<11} {session.get('login_time')}"
                )
        self.say("Storage servers:")
        for name, info in status["storage_servers"].items():
            self.say(f"  {name}: {info['status']} ({info['path']})")
        self.say("File distribution:")
        distribution = status["file_distribution"]
        if not distribution:
            self.say("  (no files)")
        for identifier, replicas in distribution.items():
            self.say(f"  {identifier}: {', '.join(replicas) or 'none'}")

    def cmd_config(self, args):
        cfg = self.proxy.get_config()
        self.say("System configuration:")
        self.say(f"  Storage server count: {cfg.get('storage_server_count')}")
        self.say(f"  Maximum clients: {cfg.get('max_clients')}")
        self.say(f"  Cache capacity limit: {cfg.get('cache_size')}")
        self.say(f"  Operation timeout (seconds): {cfg.get('operation_timeout')}")

    def cmd_init(self, args):
        self.proxy.init()
        self.say("System initialized.")

    def cmd_cleanup(self, args):
        self.client.clear_cache()
        self.proxy.cleanup()
        self.say("System cleaned up. All user data has been deleted.")

    def cmd_exit(self, args):
        self.running = False
        self.say("Goodbye.")


def run_shell():
    shell = Shell()
    return shell.run(sys.stdin)
