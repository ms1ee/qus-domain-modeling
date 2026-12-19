"""Command-line entry point.

Run as a script from anywhere:  python src/distributed_fs/main.py
Commands are read line by line from stdin until "exit" or end of input.
"""
import os
import sys

_PKG_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_PKG_DIR)
# When run as a script, sys.path[0] is the package directory; remove it so
# that its modules cannot shadow standard library modules, then make src/
# importable so that "distributed_fs.<module>" resolves.
sys.path[:] = [p for p in sys.path
               if os.path.abspath(p or os.curdir) != _PKG_DIR]
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.errors import FSError  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402

HELP_TEXT = """Commands:
  login <username> <password>
  logout
  create <filename> <permission>     permission: full | writable | readonly | private
  read <filename>
  write <filename> "<content>"       use \\" for a quote and \\n for a newline inside content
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

USAGE_WRITE = 'Usage: write <filename> "<content>"'


def parse_write(rest):
    bits = rest.strip().split(None, 1)
    if len(bits) != 2:
        raise FSError(USAGE_WRITE)
    name, body = bits[0], bits[1].strip()
    if len(body) < 2 or not (body.startswith('"') and body.endswith('"')):
        raise FSError(USAGE_WRITE)
    content = body[1:-1].replace('\\"', '"').replace("\\n", "\n")
    return name, content


def require_login(client):
    if not client.session_id:
        raise FSError("Not logged in. Use: login <username> <password>")


def cmd_login(proxy, client, args):
    if len(args) != 2:
        print("Usage: login <username> <password>")
        return
    if client.session_id:
        print(f"Already logged in as {client.username}. Use logout first.")
        return
    username, password = args
    session_id = proxy.login(username, password, client.client_id)
    client.set_session(session_id, username)
    print(f"Login successful. Welcome, {username}. Client ID: {client.client_id}")


def cmd_logout(proxy, client):
    require_login(client)
    message = proxy.logout(client.session_id)
    client.set_session(None, None)
    print(message)


def cmd_ls(proxy, client, args):
    require_login(client)
    entries = proxy.list_files(client.session_id, args[0] if args else None)
    if not entries:
        print("No files found.")
        return
    print(f"{'FILE':<20} {'OWNER':<10} {'PERMISSION':<11} {'SIZE':>7} "
          f"{'READ':<5} {'WRITE':<6} REPLICAS")
    for e in entries:
        replicas = ", ".join(f"{s}={v}" for s, v in e["replicas"].items())
        print(f"{e['file_name']:<20} {e['owner']:<10} {e['permission']:<11} "
              f"{e['size']:>7} {('yes' if e['can_read'] else 'no'):<5} "
              f"{('yes' if e['can_write'] else 'no'):<6} {replicas}")


def cmd_search(proxy, client, args):
    require_login(client)
    if len(args) != 1:
        print("Usage: search <keyword>")
        return
    keyword = args[0]
    print("Local cache matches:")
    for name in client.search_cache(keyword) or []:
        print(f"  {name}")
    print("Storage server matches:")
    results = proxy.search(client.session_id, keyword)
    if not results:
        print("  none")
    for r in results:
        locations = ", ".join(r["locations"]) or "none"
        print(f"  {r['file_name']} owner={r['owner']} permission={r['permission']} "
              f"locations={locations}")


def cmd_integrity(proxy, client):
    require_login(client)
    report = proxy.integrity(client.session_id)
    if not report:
        print("No files to check.")
        return
    for row in report:
        print(f"{row['identifier']}: {row['status']}")
        for server, state in row["replicas"].items():
            print(f"    {server}: {state}")


def cmd_status(proxy):
    st = proxy.status()
    print(f"Active clients: {len(st['active_clients'])}/{st['max_clients']}")
    for c in st["active_clients"]:
        print(f"  {c['username']} ({c['client_id']}, pid {c['pid']})")
    print("Storage servers:")
    for s in st["storage_servers"]:
        state = "ONLINE" if s["healthy"] else "OFFLINE"
        print(f"  {s['name']}: {state}, replicas={s['files']}, bytes={s['bytes']}")
    print("File distribution:")
    if not st["file_distribution"]:
        print("  no files")
    for ident, replicas in st["file_distribution"].items():
        summary = ", ".join(f"{s}={v}" for s, v in replicas.items())
        print(f"  {ident}: {summary}")
    print(f"Total files: {st['total_files']}, total stored bytes: {st['total_bytes']}")


def cmd_config(proxy):
    cfg = proxy.get_config()
    print("System configuration:")
    print(f"  Storage servers: {len(cfg['storage_servers'])} "
          f"({', '.join(cfg['storage_servers'])})")
    print(f"  Maximum clients: {cfg['max_clients']}")
    print(f"  Cache capacity limit: {cfg['cache_size']} files")
    print(f"  Operation timeout: {cfg['operation_timeout']} seconds")


def shutdown(proxy, client):
    if client.session_id:
        try:
            proxy.logout(client.session_id)
        except FSError:
            pass
        client.set_session(None, None)


def dispatch(proxy, client, line):
    """Execute one command line. Returns False when the program should exit."""
    pieces = line.strip().split(None, 1)
    cmd = pieces[0].lower()
    rest = pieces[1] if len(pieces) > 1 else ""
    args = rest.split()

    if cmd == "login":
        cmd_login(proxy, client, args)
    elif cmd == "logout":
        cmd_logout(proxy, client)
    elif cmd == "create":
        require_login(client)
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
        else:
            print(proxy.create_file(client.session_id, args[0], args[1]))
            # create_file returns the success message
    elif cmd == "read":
        require_login(client)
        if len(args) != 1:
            print("Usage: read <filename>")
        else:
            print(client.read_file(args[0]))
    elif cmd == "write":
        require_login(client)
        name, content = parse_write(rest)
        print(client.write_file(name, content))
    elif cmd == "delete":
        require_login(client)
        if len(args) != 1:
            print("Usage: delete <filename>")
        else:
            print(client.delete_file(args[0]))
    elif cmd == "search":
        cmd_search(proxy, client, args)
    elif cmd == "ls":
        cmd_ls(proxy, client, args)
    elif cmd == "clear-cache":
        client.clear_cache()
        print("Cache cleared.")
    elif cmd == "integrity":
        cmd_integrity(proxy, client)
    elif cmd == "status":
        cmd_status(proxy)
    elif cmd == "config":
        cmd_config(proxy)
    elif cmd == "init":
        print(proxy.init_system())
    elif cmd == "cleanup":
        print(proxy.cleanup())
        client.clear_cache()
    elif cmd == "help":
        print(HELP_TEXT)
    elif cmd == "exit":
        return False
    else:
        print(f"Unknown command: {cmd}. Type 'help' for commands.")
    return True


def main():
    proxy = Proxy()
    client = Client(proxy)
    interactive = sys.stdin.isatty()
    print(f"Distributed file system ready ({client.client_id}). Type 'help' for commands.")
    while True:
        if interactive:
            sys.stdout.write("> ")
            sys.stdout.flush()
        line = sys.stdin.readline()
        if not line:
            break
        if not line.strip():
            continue
        try:
            keep_running = dispatch(proxy, client, line)
        except FSError as exc:
            print(exc)
            keep_running = True
        except Exception as exc:  # keep the shell alive on unexpected errors
            print(f"Error: {exc}")
            keep_running = True
        if not keep_running:
            break
    shutdown(proxy, client)


if __name__ == "__main__":
    main()
