"""Simplified distributed file system (client - proxy - storage servers).

The package uses only the Python standard library. Modules import each other
with absolute ``distributed_fs.<module>`` paths, so the package works both when
``src/distributed_fs/main.py`` is run as a script and when ``src/`` is on
``sys.path`` and modules are imported as ``distributed_fs.<module>``.
"""
