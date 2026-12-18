"""Beijing Subway fare calculation system.

Modules:
    data_loader     - loads subway_data.json and builds the network model
    models          - Edge, Graph and SubwayNetwork data structures
    pathfinding     - MinPQ priority queue, PathfindingConfig and ShortestPath
    fare_calculator - Sum_money fare calculation and travel-time estimation
    report          - route summaries, console/JSON formatting and export
    data_manager    - integrity checks and data update operations
    cli             - command-line interface
"""
