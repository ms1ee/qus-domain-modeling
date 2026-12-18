"""Simplified distributed file system package.

The package runs on the Python standard library only. Its modules import each
other with absolute ``distributed_fs.<module>`` imports, so the package works
both when ``src/distributed_fs/main.py`` is run as a script and when
``distributed_fs`` is imported with ``src/`` on ``sys.path``.
"""
