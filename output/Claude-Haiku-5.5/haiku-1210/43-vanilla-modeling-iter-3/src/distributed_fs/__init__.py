"""Simplified distributed file system (client - proxy - storage servers).

Only the standard library is used. Modules inside this package import each
other with absolute ``distributed_fs.<module>`` imports, so the package works
both when ``src/distributed_fs/main.py`` is run as a script and when
``src/`` is on ``sys.path`` and the package is imported.
"""
