"""Beijing Subway fare calculation system.

Package layout:
    data_loader      - reads the subway_data.json dataset
    models           - Edge and Graph (weighted undirected graph)
    network          - SubwayNetwork: station registry, lines and graph management
    pathfinding      - MinPQ, PathfindingConfig and ShortestPath (Dijkstra)
    fare_calculator  - Sum_money and estimated travel time
    route            - Segment, TransferStation, Route, PathSummary and builders
    reporter         - console text and JSON report rendering
    data_manager     - DataManager and DataIntegrityChecker
    cli              - command-line interface (run with `python -m src`)
"""

__version__ = "1.0.0"
