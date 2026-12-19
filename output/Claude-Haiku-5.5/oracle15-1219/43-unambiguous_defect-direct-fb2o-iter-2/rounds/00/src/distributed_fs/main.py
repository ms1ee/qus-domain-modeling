"""Command-line entry point.

Run as a script from the task root:
    python src/distributed_fs/main.py
"""

import os
import shlex
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_SRC = os.path.dirname(_HERE)
# Avoid shadowing standard modules with files in this package directory.
sys.path[:] = [p for p in sys.path if os.path.abspath(p or os.curdir) != _HERE]
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.errors import FSError  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402

HELP_TEXT = """Commands:
  login <username> <password>        Log in to the system
  logout                             Log out of the current session
  create <filename> <permission>     Create a file (full, writable, readonly, private)
  read <filename>                    Read a file
  write <filename> "<content>"       Write content to a file
  delete <filename>                  Delete a file
  search <keyword>                   Search local cache and storage servers
  ls                                 List accessible files and their distribution
  clear-cache                        Clear the local cache
  integrity                          Check replica integrity of all files
  status                             Show active clients, servers and file distribution
  config                             Show system configuration
  init                               Initialize system directories
  cleanup                            Delete user data (config/ is preserved)
  help                               Show this help
  exit                               Exit the system"""


def _table(headers, rows):
    widths = [len(h) for h in headers]
    for row in rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(str(cell)))
    lines = ["  ".join(str(h).ljust(widths[i]) for i, h in enumerate(headers))]
    lines.append("  ".join("-" * widths[i] for i in range(len(headers))))
    for row in rows:
        lines.append("  ".join(str(cell).ljust(widths[i]) for i, cell in enumerate(row)))
    return "\n".join(lines)


def _require_args(args, count, usage):
    if len(args) != count:
        print(f"Usage: {usage}")
        return False
    return True


def cmd_login(proxy, client, args):
    if not _require_args(args, 2, "login <username> <password>"):
        return
    if client.session_id:
        print(f"Already logged in as {client.username}. Please logout first.")
        return
    username, password = args
    session_id = proxy.login(username, password)
    client.set_session(session_id, username)
    info = proxy.session_info(session_id)
    print(f"Login successful. Welcome, {username}! Your client ID is {info['client_id']}.")


def cmd_logout(proxy, client, args):
    proxy.logout(client.session_id)
    client.release_resources()
    print("Logged out successfully.")


def cmd_create(proxy, client, args):
    if not _require_args(args, 2, "create <filename> <permission>"):
        return
    proxy.create_file(client.session_id, args[0], args[1])
    print("File created successfully.")


def cmd_read(proxy, client, args):
    if not _require_args(args, 1, "read <filename>"):
        return
    content = client.read_file(args[0])
    sys.stdout.write(content)
    if not content.endswith("\n"):
        print()


def cmd_write(proxy, client, args):
    if len(args) < 2:
        print('Usage: write <filename> "<content>"')
        return
    content = " ".join(args[1:])
    client.write_file(args[0], content)
    print("File written successfully.")


def cmd_delete(proxy, client, args):
    if not _require_args(args, 1, "delete <filename>"):
        return
    client.delete_file(args[0])
    print("File deleted successfully.")


def cmd_search(proxy, client, args):
    if not _require_args(args, 1, "search <keyword>"):
        return
    keyword = args[0]
    rows = proxy.search_files(client.session_id, keyword)
    cached = set(client.search_cache(keyword))
    table = []
    seen = set()
    for row in rows:
        name = row["name"]
        seen.add(name)
        locations = (["cache"] if name in cached else []) + list(row["locations"])
        table.append((name, row["owner"], ", ".join(locations) or "-"))
    for name in sorted(cached - seen):
        table.append((name, client.username or "-", "cache"))
    if not table:
        print("No matching files found.")
        return
    print(_table(["File", "Owner", "Locations"], table))


def cmd_ls(proxy, client, args):
    if not _require_args(args, 0, "ls"):
        return
    rows = proxy.list_files(client.session_id)
    if not rows:
        print("No files found.")
        return
    table = [
        (r["file_id"], r["owner"], r["permission"], r["size"], ", ".join(r["replicas"]) or "-")
        for r in rows
    ]
    print(_table(["File ID", "Owner", "Permission", "Size", "Replicas"], table))


def cmd_clear_cache(proxy, client, args):
    client.clear_cache()
    print("Cache cleared.")


def cmd_integrity(proxy, client, args):
    reports = proxy.integrity_check(client.session_id)
    if not reports:
        print("No files to check.")
        return
    consistent = 0
    for report in reports:
        replica_text = " ".join(f"{server}={state}" for server, state in sorted(report["statuses"].items()))
        print(f"{report['file_id']}: {replica_text or '-'} -> {report['status']}")
        if report["status"].startswith("consistent"):
            consistent += 1
    print(f"Integrity check complete: {consistent}/{len(reports)} file(s) consistent.")


def cmd_status(proxy, client, args):
    info = proxy.status()
    clients = info["clients"]
    print(f"Active clients ({len(clients)}/{info['max_clients']}):")
    if clients:
        rows = [(c["client_id"], c["username"], c["pid"], c["login_time"]) for c in clients]
        print(_table(["Client", "User", "PID", "Login time"], rows))
    else:
        print("  (none)")
    print("Storage servers:")
    server_rows = [(name, s["status"], f"{s['files']} file(s)") for name, s in info["servers"].items()]
    print(_table(["Server", "Status", "Files"], server_rows))
    print("File distribution:")
    if info["distribution"]:
        dist_rows = [(fid, ", ".join(servers) or "-") for fid, servers in info["distribution"].items()]
        print(_table(["File ID", "Replicas"], dist_rows))
    else:
        print("  (no files)")


def cmd_config(proxy, client, args):
    config = proxy.system_config
    print("System configuration:")
    print(f"  Storage servers:          {len(config['storage_servers'])} ({', '.join(config['storage_servers'])})")
    print(f"  Maximum clients:          {config['max_clients']}")
    print(f"  Cache capacity (files):   {config['cache_size']}")
    print(f"  Operation timeout (s):    {config['operation_timeout']}")


def cmd_init(proxy, client, args):
    proxy.init_system()
    print("System initialized.")


def cmd_cleanup(proxy, client, args):
    proxy.cleanup_system()
    client.clear_cache()
    print("System cleaned up.")


def cmd_help(proxy, client, args):
    print(HELP_TEXT)


# name -> (handler, requires_login)
COMMANDS = {
    "login": (cmd_login, False),
    "logout": (cmd_logout, True),
    "create": (cmd_create, True),
    "read": (cmd_read, True),
    "write": (cmd_write, True),
    "delete": (cmd_delete, True),
    "search": (cmd_search, True),
    "ls": (cmd_ls, True),
    "clear-cache": (cmd_clear_cache, False),
    "integrity": (cmd_integrity, True),
    "status": (cmd_status, False),
    "config": (cmd_config, False),
    "init": (cmd_init, False),
    "cleanup": (cmd_cleanup, False),
    "help": (cmd_help, False),
}


def dispatch(proxy, client, line):
    """Execute one command line. Returns False when the system should exit."""
    try:
        tokens = shlex.split(line)
    except ValueError:
        print("Error: invalid command syntax (check quotes).")
        return True
    if not tokens:
        return True
    command = tokens[0].lower()
    args = tokens[1:]

    if command == "exit":
        if client.session_id:
            cmd_logout(proxy, client, [])
        print("Goodbye.")
        return False

    entry = COMMANDS.get(command)
    if entry is None:
        print(f"Unknown command: {command}. Type 'help' for commands.")
        return True
    handler, requires_login = entry
    if requires_login and not client.session_id:
        print("Please login first.")
        return True
    try:
        handler(proxy, client, args)
    except FSError as exc:
        print(exc.message)
    except Exception as exc:  # keep the REPL alive on unexpected errors
        print(f"Error: {exc}")
    return True


def run():
    proxy = Proxy()
    client = Client(proxy)
    interactive = sys.stdin.isatty()
    print("Distributed file system ready. Type 'help' for commands.")
    while True:
        if interactive:
            sys.stdout.write("dfs> ")
            sys.stdout.flush()
        line = sys.stdin.readline()
        if line == "":
            break
        line = line.strip()
        if not line:
            continue
        if not dispatch(proxy, client, line):
            break
    if client.session_id:
        try:
            proxy.logout(client.session_id)
        except FSError:
            pass
        client.release_resources()


if __name__ == "__main__":
    run()
