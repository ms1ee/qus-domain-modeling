"""Simplified distributed file system package.

Three-tier layout: client (Client), proxy server (Proxy) and storage servers
(StorageCluster). Modules import each other through the ``distributed_fs``
package, so the package works both when main.py is run as a script and when
``src/`` is placed on ``sys.path``.
"""
