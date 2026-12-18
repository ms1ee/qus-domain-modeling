"""Beijing Subway fare calculation system package.

Modules:
    data_loader      - loading of the subway_data.json dataset
    models           - Edge, Graph and Route data structures
    pathfinding      - MinPQ, PathfindingConfig and Dijkstra-based ShortestPath
    fare_calculator  - fare tiers, Sum_money and estimated travel time
    network          - SubwayNetwork facade (station numbering, graph building, data updates)
    integrity        - DataIntegrityChecker for --check_data
    reporting        - route building, summaries, text/JSON reports and export
    cli              - command-line interface and continuous query loop
    main             - program entry point
"""
