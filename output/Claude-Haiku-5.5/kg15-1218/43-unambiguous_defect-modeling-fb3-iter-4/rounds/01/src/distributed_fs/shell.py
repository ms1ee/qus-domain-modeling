"""Interactive command interpreter reading commands from stdin."""
import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>     Log in to the system
  logout                          Log out of the system
  create <filename> <permission>  Create a file (full, writable, readonly, private)
  read <filename>                 Read a file
  write <filename> "<content>"    Write text content to a file
  delete <filename>               Delete a file
  search <keyword>                Search local cache and storage servers
  ls [username]                   List files and their distribution
  clear-cache                     Clear the local cache
  integrity                       Check data integrity of all files
  status                          Show clients, storage servers and file distribution
  config                          Show system configuration
  init                            Initialize the system directories
  cleanup                         Delete user data (config is preserved)
  help                            Show this help
  exit                            Exit the system"""


class Shell:
    """Dispatches command lines to the proxy and client."""

    def __init__(self):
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
            "quit": self.cmd_exit,
        }

    def handle(self, line):
        """Execute one line and return the text to print (or None)."""
        try:
            return self.execute(line)
        except FSError as exc:
            return exc.message
        except OSError as exc:
            return f"Error: {exc}"

    def execute(self, line):
        if not line.strip():
            return None
        try:
            tokens = shlex.split(line)
        except ValueError:
            return "Invalid command syntax."
        if not tokens:
            return None
        command, args = tokens[0].lower(), tokens[1:]
        handler = self.handlers.get(command)
        if handler is None:
            return f"Unknown command: {command}. Type 'help' for usage."
        return handler(args)

    # ---------------------------------------------------------------- handlers

    def cmd_help(self, args):
        return HELP_TEXT

    def cmd_login(self, args):
        if len(args) != 2:
            return "Usage: login <username> <password>"
        return self.client.login(args[0], args[1])

    def cmd_logout(self, args):
        return self.client.logout()

    def cmd_create(self, args):
        if len(args) != 2:
            return "Usage: create <filename> <permission>"
        return self.client.create_file(args[0], args[1])

    def cmd_read(self, args):
        if len(args) != 1:
            return "Usage: read <filename>"
        content = self.client.read_file(args[0])
        return content

    def cmd_write(self, args):
        if len(args) < 2:
            return 'Usage: write <filename> "<content>"'
        return self.client.write_file(args[0], " ".join(args[1:]))

    def cmd_delete(self, args):
        if len(args) != 1:
            return "Usage: delete <filename>"
        return self.client.delete_file(args[0])

    def cmd_search(self, args):
        if len(args) != 1:
            return "Usage: search <keyword>"
        cache_matches, storage_matches = self.client.search(args[0])
        lines = ["Local cache matches: " + (", ".join(cache_matches) if cache_matches else "none")]
        lines.append("Storage matches:")
        if not storage_matches:
            lines.append("  none")
        for item in storage_matches:
            lines.append(f"  {item['file_id']} (owner: {item['owner']}) on {', '.join(item['servers'])}")
        return "\n".join(lines)

    def cmd_ls(self, args):
        if len(args) > 1:
            return "Usage: ls [username]"
        owner = args[0] if args else None
        rows = self.client.list_files(owner)
        if not rows:
            return "No files found."
        lines = [f"{'FILE':<32} {'OWNER':<10} {'PERMISSION':<11} {'SIZE':>8}  {'ACCESS':<8} SERVERS"]
        for row in rows:
            access = "yes" if row["readable"] else "no"
            lines.append(
                f"{row['file_id']:<32} {str(row['owner']):<10} {str(row['permission']):<11} "
                f"{row['size']:>8}  {access:<8} {', '.join(row['servers'])}"
            )
        return "\n".join(lines)

    def cmd_clear_cache(self, args):
        return self.client.clear_cache()

    def cmd_integrity(self, args):
        report = self.proxy.integrity_check()
        if not report:
            return "No files to check."
        lines = []
        for item in report:
            states = " ".join(f"{server}={state}" for server, state in item["states"].items())
            line = f"{item['file_id']}: {item['status']} | {states}"
            if item["repaired"]:
                line += f" | recovered: {', '.join(item['repaired'])}"
            lines.append(line)
        lines.append(f"Integrity check completed: {len(report)} file(s) checked.")
        return "\n".join(lines)

    def cmd_status(self, args):
        status = self.proxy.status()
        lines = [f"Active clients: {len(status['clients'])}/{status['max_clients']}"]
        for client in status["clients"]:
            lines.append(
                f"  {client['client_id']}  user={client['username']}  "
                f"status={client['login_status']}  login_time={client['login_time']}"
            )
        lines.append("Storage servers:")
        for server in status["servers"]:
            lines.append(f"  {server['name']}: {server['status']} ({server['path']})")
        lines.append("File distribution:")
        if not status["files"]:
            lines.append("  no files")
        for item in status["files"]:
            lines.append(f"  {item['file_id']}: {', '.join(item['servers'])}")
        return "\n".join(lines)

    def cmd_config(self, args):
        cfg = self.proxy.system_config
        servers = cfg.get("storage_servers", [])
        return "\n".join([
            f"Storage server count: {len(servers)} ({', '.join(servers)})",
            f"Maximum clients: {cfg.get('max_clients')}",
            f"Cache capacity limit: {cfg.get('cache_size')} files",
            f"Operation timeout: {cfg.get('operation_timeout')} seconds",
            f"Maximum file size: {cfg.get('max_file_size')} bytes",
        ])

    def cmd_init(self, args):
        return self.proxy.init_system()

    def cmd_cleanup(self, args):
        return self.proxy.cleanup()

    def cmd_exit(self, args):
        self.running = False
        self.client.shutdown()
        return "Goodbye."

    def shutdown(self):
        self.client.shutdown()


def run():
    """Read commands line by line from stdin until exit or end of input."""
    shell = Shell()
    interactive = sys.stdin.isatty()
    try:
        while shell.running:
            if interactive:
                sys.stdout.write("dfs> ")
                sys.stdout.flush()
            line = sys.stdin.readline()
            if not line:
                break
            output = shell.handle(line.strip())
            if output is not None:
                print(output, flush=True)
    finally:
        shell.shutdown()
    return 0
