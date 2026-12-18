"""Simplified distributed file system (client - proxy - storage servers).

Modules inside this package import each other with absolute imports of the
form ``from distributed_fs import <module>``. This works both when
``src/distributed_fs/main.py`` is run as a script and when the package is
imported with ``src/`` on ``sys.path``.
"""

__version__ = "1.0.0"
