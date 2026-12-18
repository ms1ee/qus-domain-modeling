"""Beijing Subway fare calculation system.

Top-level modules:
    data_loader        - loads the subway dataset from subway_data.json
    models             - Edge, Graph and route/query data classes
    pathfinding        - MinPQ, PathfindingConfig and Dijkstra-based ShortestPath
    fare_calculator    - distance-based fare and travel time estimation
    network            - SubwayNetwork: station numbering, graph construction, updates
    data_manager       - DataManager (load/save) and DataIntegrityChecker
    report             - route building, console/JSON formatting, report export
    cli                - command-line interface (run with: python -m src)
"""

__version__ = "1.0.0"
