"""Entry point: python src/distributed_fs/main.py

Commands are read line by line from stdin until `exit` or end of input.
"""

import sys
from pathlib import Path

_SRC_DIR = Path(__file__).resolve().parent.parent
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402
from distributed_fs.shell import Shell  # noqa: E402


def main():
    proxy = Proxy()
    client = Client(proxy)
    shell = Shell(proxy, client)
    return shell.run(sys.stdin)


if __name__ == "__main__":
    sys.exit(main())
