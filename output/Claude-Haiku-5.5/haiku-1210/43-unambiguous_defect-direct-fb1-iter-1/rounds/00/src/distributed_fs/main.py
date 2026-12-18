"""Command-line entry point.

Run from the task root with:  python src/distributed_fs/main.py
"""

import os
import shlex
import sys
import time

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_THIS_DIR)


def _prepare_sys_path():
    # When run as a script, sys.path[0] is this package directory. Replace it with src/
    # so that the "distributed_fs" package is importable and the package directory
    # does not shadow standard library module names.
    sys.path[:] = [p for p in sys.path if os.path.abspath(p or os.curdir) != _THIS_DIR]
    if _SRC_DIR not in sys.path:
        sys.path.insert(0, _SRC_DIR)


_prepare_sys_path()

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.errors import FSError  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402

HELP_TEXT = """Commands:
  init                              Initialize the system directories
  login <username> <password>       Log in as a user
  logout                            Log out the current user
  create <filename> <permission>    Create a file (full | writable | readonly | private)
  read <filename>                   Read a file
  write <filename> "<content>"      Write text content to a file
  delete <filename>                 Delete a file
  search <keyword>                  Search the local cache and all storage servers
  ls [username]                     List files of a user and their distribution
  clear-cache                       Clear the local cache
  integrity                         Check integrity and replica consistency of all files
  status                            Show active clients, storage servers and file distribution
  config                            Show system configuration
  cleanup                           Delete all user data (config/ is preserved)
  help                              Show this help
  exit                              Log out and exit"""


def _print_table(records):
    if not records:
        print("No files found.")
        return
    print(f"{'FILE ID':<30} {'PERMISSION':<11} {'SIZE':>8}  LOCATIONS")
    for rec in records:
        locations = ", ".join(rec["locations"]) or "none (unavailable)"
        print(f"{rec['file_id']:<30} {rec['permission']:<11} {rec['size']:>8}  {locations}")


def cmd_login(client, proxy, args):
    if len(args) != 2:
        raise FSError("Usage: login <username> <password>")
    if client.session_id:
        raise FSError(f"Already logged in as {client.username}. Please logout first.")
    client.login(args[0], args[1])
    print(f"Login successful. Welcome, {client.username}.")


def cmd_logout(client, proxy, args):
    if not client.session_id:
        raise FSError("Not logged in.")
    client.logout()
    print("Logged out successfully.")


def cmd_create(client, proxy, args):
    if len(args) != 2:
        raise FSError("Usage: create <filename> <permission>")
    client.create_file(args[0], args[1])
    print("File created successfully.")


def cmd_read(client, proxy, args):
    if len(args) != 1:
        raise FSError("Usage: read <filename>")
    hits_before = client.cache_hits
    content = client.read_file(args[0])
    source = "local cache" if client.cache_hits > hits_before else "storage servers"
    print(f"--- {args[0]} (source: {source}) ---")
    print(content)
    print("--- end of file ---")


def cmd_write(client, proxy, args):
    if len(args) < 2:
        raise FSError('Usage: write <filename> "<content>"')
    content = " ".join(args[1:])
    client.write_file(args[0], content)
    print("File written successfully.")


def cmd_delete(client, proxy, args):
    if len(args) != 1:
        raise FSError("Usage: delete <filename>")
    client.delete_file(args[0])
    print("File deleted successfully.")


def cmd_search(client, proxy, args):
    if not args:
        raise FSError("Usage: search <keyword>")
    result = client.search(" ".join(args))
    print("Local cache matches:")
    if result["cache"]:
        for name in result["cache"]:
            print(f"  {name}")
    else:
        print("  (none)")
    print("Storage server matches:")
    if result["servers"]:
        for rec in result["servers"]:
            locations = ", ".join(rec["locations"]) or "none (unavailable)"
            print(f"  {rec['file_id']} [{rec['permission']}] on {locations}")
    else:
        print("  (none)")


def cmd_ls(client, proxy, args):
    if len(args) > 1:
        raise FSError("Usage: ls [username]")
    owner = args[0] if args else None
    _print_table(client.list_files(owner))


def cmd_clear_cache(client, proxy, args):
    print(client.clear_cache())


def cmd_integrity(client, proxy, args):
    reports = client.integrity_check()
    if not reports:
        print("No files to check.")
        return
    for report in reports:
        replicas = ", ".join(f"{s}={st}" for s, st in sorted(report["replicas"].items()))
        print(f"{report['file_id']}: {report['status']} [{replicas}]")
    print(f"Checked {len(reports)} file(s).")


def cmd_status(client, proxy, args):
    status = client.status()
    active = status["active_clients"]
    print(f"Active clients: {len(active)}/{status['max_clients']}")
    for session in active:
        since = time.strftime("%H:%M:%S", time.localtime(session["login_time"]))
        print(f"  user={session['username']} session={session['session_id'][:8]} "
              f"client={session['client_id']} since={since}")
    print("Storage servers:")
    for name, state in status["storage_servers"].items():
        print(f"  {name}: {state}")
    print("File distribution:")
    if not status["files"]:
        print("  (no files)")
    for file_id, info in status["files"].items():
        locations = ", ".join(info["locations"]) or "none (unavailable)"
        print(f"  {file_id}: owner={info['owner']} permission={info['permission']} locations={locations}")
    used_mb = status["storage_bytes"] / (1024 * 1024)
    limit_mb = status["storage_limit_bytes"] / (1024 * 1024)
    print(f"Disk usage: {used_mb:.2f}MB of {limit_mb:.0f}MB limit")


def cmd_config(client, proxy, args):
    cfg = client.config()
    print(f"Storage servers: {cfg['storage_server_count']} ({', '.join(cfg['storage_servers'])})")
    print(f"Replicas per file: {cfg['replicas']}")
    print(f"Maximum clients: {cfg['max_clients']}")
    print(f"Cache capacity limit: {cfg['cache_size']} files")
    print(f"Operation timeout: {cfg['operation_timeout']:g} seconds")
    print(f"Maximum file size: {cfg['max_file_size'] // 1024}KB")


def cmd_init(client, proxy, args):
    print(proxy.init_system())


def cmd_cleanup(client, proxy, args):
    print(proxy.cleanup())
    client.clear_cache()


def cmd_help(client, proxy, args):
    print(HELP_TEXT)


COMMANDS = {
    "login": cmd_login,
    "logout": cmd_logout,
    "create": cmd_create,
    "read": cmd_read,
    "write": cmd_write,
    "delete": cmd_delete,
    "search": cmd_search,
    "ls": cmd_ls,
    "clear-cache": cmd_clear_cache,
    "integrity": cmd_integrity,
    "status": cmd_status,
    "config": cmd_config,
    "init": cmd_init,
    "cleanup": cmd_cleanup,
    "help": cmd_help,
}


def run_command(client, proxy, line):
    """Execute one command line. Returns False when the session should end."""
    try:
        tokens = shlex.split(line)
    except ValueError:
        raise FSError("Invalid command: unbalanced quotes.")
    if not tokens:
        return True
    command = tokens[0].lower()
    args = tokens[1:]
    if command in ("exit", "quit"):
        return False
    handler = COMMANDS.get(command)
    if handler is None:
        print(f"Unknown command: {command}. Type 'help' for commands.")
        return True
    handler(client, proxy, args)
    return True


def main():
    proxy = Proxy()
    client = Client(proxy)
    interactive = sys.stdin.isatty()
    print("Simplified Distributed File System. Type 'help' for commands.")
    try:
        while True:
            if interactive:
                print("dfs> ", end="", flush=True)
            line = sys.stdin.readline()
            if line == "":
                break
            line = line.strip()
            if not line:
                continue
            keep_running = True
            try:
                keep_running = run_command(client, proxy, line)
            except FSError as exc:
                print(exc.message)
            except Exception as exc:  # keep the shell alive on unexpected errors
                print(f"Unexpected error: {exc}")
            if not keep_running:
                break
    except KeyboardInterrupt:
        pass
    finally:
        client.close()
    print("Goodbye.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
