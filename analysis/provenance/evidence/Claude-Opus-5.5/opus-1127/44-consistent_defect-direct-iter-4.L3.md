[Failing test] 2.3  test_pathfinding.py::TestPathfinding::test_shortest_path; test_pathfinding.py::TestPathfinding::test_least_transfer_mode; test_pathfinding.py::TestPathfinding::test_comprehensive_mode
  message: AssertionError: Path Tiananmen East -> Xidan total distance incorrect. Expected: 2142 meters, Actual: 19499 meters
  message: AssertionError: Should be able to find valid path
  message: AssertionError: Should be able to find valid path
[Executed code during this test]
  models.Graph.__init__()
  data_loader.load_subway_data(path)
  pathfinding.ShortestPath._state(station, line, transfers)
  models.Edge.__init__(source, dest, distance, line)
  models.Graph.add_edge(edge)
  models.Graph.add_vertex(v)
  reads DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")
  reads MODES = ("shortest_distance", "least_transfer", "comprehensive")
  reads NON_PREFERRED_FACTOR = 0.2
  reads TRANSFER_PENALTY_METERS = 3000
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b10 "Provides various path query functions:"
      <- PathfindingConfig  0.53; query, path
  §2.2 b6 "Implements Dijkstra's algorithm to calculate the shortest path between stations with the following weight factors:"
      <- ShortestPath  0.52; dijkstra, shortest, algorithm, station, path
  §2.5 b50 "`--mode`: Specify path query mode, supporting `shortest_distance` (shortest distance), `least_transfer` (minimum transfers), `comprehensive` (comprehensive optimal)"
      <- MODES  0.48; least, mode, comprehensive, shortest, transfer, distance
  §2.6 b61 "Station data: station names, numbers, and lines"
      <- Graph.__init__  0.44; number, name, station, line
  §2.2 b5 "Integrates Beijing Subway network data (loaded from `subway_data.json` file, including station names, connectivity, distances, etc.)"
      <- load_subway_data  0.41; load, file, json, subway, station, path
  §2.6 b60 "Supports comprehensive management of Beijing Subway network data, with data source from `subway_data.json` file, including:"
      <- load_subway_data  0.37; file, json, subway
  §2.5 b51 "`--max_transfers`: Set maximum transfer limit"
      <- ShortestPath._state  0.34; max, transfer, line
  §2.2 b11 "Shortest-Distance Path: Minimizing the number of stations passed"
      <- ShortestPath  0.32; shortest, distance, station, path

[Failing test] 2.4  test_pathfinding.py::TestPathfinding::test_path_preferences; test_pathfinding.py::TestPathfinding::test_max_transfers_limit; test_pathfinding.py::TestPathfinding::test_line_preference
  message: AssertionError: With max_transfers=1, should be able to find a path
  message: AssertionError: After setting preferred line, should be able to find path
[Executed code during this test]
  models.Graph.__init__()
  data_loader.load_subway_data(path)
  pathfinding.ShortestPath._state(station, line, transfers)
  models.Edge.__init__(source, dest, distance, line)
  models.Graph.add_edge(edge)
  models.Graph.add_vertex(v)
  reads DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")
  reads MODES = ("shortest_distance", "least_transfer", "comprehensive")
  reads NON_PREFERRED_FACTOR = 0.2
  reads TRANSFER_PENALTY_METERS = 3000
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b10 "Provides various path query functions:"
      <- PathfindingConfig  0.53; query, path
  §2.2 b6 "Implements Dijkstra's algorithm to calculate the shortest path between stations with the following weight factors:"
      <- ShortestPath  0.52; dijkstra, shortest, algorithm, station, path
  §2.5 b50 "`--mode`: Specify path query mode, supporting `shortest_distance` (shortest distance), `least_transfer` (minimum transfers), `comprehensive` (comprehensive optimal)"
      <- MODES  0.48; least, mode, comprehensive, shortest, transfer, distance
  §2.6 b61 "Station data: station names, numbers, and lines"
      <- Graph.__init__  0.44; number, name, station, line
  §2.2 b5 "Integrates Beijing Subway network data (loaded from `subway_data.json` file, including station names, connectivity, distances, etc.)"
      <- load_subway_data  0.41; load, file, json, subway, station, path
  §2.6 b60 "Supports comprehensive management of Beijing Subway network data, with data source from `subway_data.json` file, including:"
      <- load_subway_data  0.37; file, json, subway
  §2.5 b51 "`--max_transfers`: Set maximum transfer limit"
      <- ShortestPath._state  0.34; max, transfer, line
  §2.2 b11 "Shortest-Distance Path: Minimizing the number of stations passed"
      <- ShortestPath  0.32; shortest, distance, station, path

[Failing test] 5.2  test_pathfinding.py::TestPathfinding::test_complex_transfer_handling
  message: AssertionError: Should be able to find valid path
[Executed code during this test]
  models.Graph.__init__()
  data_loader.load_subway_data(path)
  pathfinding.ShortestPath._state(station, line, transfers)
  models.Edge.__init__(source, dest, distance, line)
  models.Graph.add_edge(edge)
  models.Graph.add_vertex(v)
  reads DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")
  reads MODES = ("shortest_distance", "least_transfer", "comprehensive")
  reads NON_PREFERRED_FACTOR = 0.2
  reads TRANSFER_PENALTY_METERS = 3000
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b10 "Provides various path query functions:"
      <- PathfindingConfig  0.53; query, path
  §2.2 b6 "Implements Dijkstra's algorithm to calculate the shortest path between stations with the following weight factors:"
      <- ShortestPath  0.52; dijkstra, shortest, algorithm, station, path
  §2.5 b50 "`--mode`: Specify path query mode, supporting `shortest_distance` (shortest distance), `least_transfer` (minimum transfers), `comprehensive` (comprehensive optimal)"
      <- MODES  0.48; least, mode, comprehensive, shortest, transfer, distance
  §2.6 b61 "Station data: station names, numbers, and lines"
      <- Graph.__init__  0.44; number, name, station, line
  §2.2 b5 "Integrates Beijing Subway network data (loaded from `subway_data.json` file, including station names, connectivity, distances, etc.)"
      <- load_subway_data  0.41; load, file, json, subway, station, path
  §2.6 b60 "Supports comprehensive management of Beijing Subway network data, with data source from `subway_data.json` file, including:"
      <- load_subway_data  0.37; file, json, subway
  §2.5 b51 "`--max_transfers`: Set maximum transfer limit"
      <- ShortestPath._state  0.34; max, transfer, line
  §2.2 b11 "Shortest-Distance Path: Minimizing the number of stations passed"
      <- ShortestPath  0.32; shortest, distance, station, path

[Failing test] 6.1  test_fare.py::TestFare::test_fare_boundary_conditions
  message: AssertionError: 6km boundary: distance 6000 meters fare should be 4 yuan, actually calculated as 3 yuan
[Executed code during this test]
  fare_calculator.Sum_money(distance)
  reads EXTENDED_BASE_DISTANCE = 32000
  reads EXTENDED_BASE_FARE = 6
  reads EXTENDED_STEP = 20000
  reads FARE_TIERS = [ (6000, 3, True), (12000, 4, True), (22000, 5, False), (32000, 6, True), ]
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b16 "Implements a fare calculation algorithm based on Beijing Subway fare structure, recognizing the following fare tiers:"
      <- FARE_TIERS  0.39; structure, tier, fare
  §2.3 b17 "Basic Tier: 0-5 kilometers (3 yuan)"
      <- Sum_money  0.29; yuan, tier, fare
  §2.3 b20 "Provides accurate fare conversion based on the calculated distance:"
      <- Sum_money  0.28; fare, distance
  §2.3 b27 "Support for ceiling rounding support for fractional distances"
      <- Sum_money  0.27; ceil, fare, distance
  §2.2 b7 "Base Weight: Actual inter-station distance (unit: meters)"
      <- Sum_money  0.25; base, meter, distance
  §2.3 b26 "32 kilometers (32000 meters) calculated as 6 yuan (entering extended tier over 32 kilometers)"
      <- Sum_money  0.24; extend, meter, yuan, tier, fare, distance
  §2.3 b19 "Extended Tier: Over 32 kilometers (1 yuan per additional 10 kilometers, e.g., 32-52 kilometers: 7 yuan, 52-72 kilometers: 8 yuan)"
      <- Sum_money  0.24; extend, yuan, tier, fare
  §2.3 b21 "Distance-to-fare mapping conversion"
      <- Sum_money  0.24; fare, distance
[Possible conflict] b17 ['0', '3', '5'] vs b26 ['32', '32000', '6'] (shared: fare, kilometer, tier, yuan)
[Possible conflict] b17 ['0', '3', '5'] vs b19 ['1', '10', '32', '52', '7', '72', '8'] (shared: algorithm, beij, fare, kilometer, recogniz)
[Possible conflict] b26 ['32', '32000', '6'] vs b19 ['1', '10', '32', '52', '7', '72', '8'] (shared: extend, fare, kilometer, tier, yuan)

[Failing test] 6.2  test_fare.py::TestFare::test_extended_fare_rules
  message: AssertionError: 52km boundary: distance 52000 meters fare should be 8 yuan, actually calculated as 7 yuan
[Executed code during this test]
  fare_calculator.Sum_money(distance)
  reads EXTENDED_BASE_DISTANCE = 32000
  reads EXTENDED_BASE_FARE = 6
  reads EXTENDED_STEP = 20000
  reads FARE_TIERS = [ (6000, 3, True), (12000, 4, True), (22000, 5, False), (32000, 6, True), ]
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b16 "Implements a fare calculation algorithm based on Beijing Subway fare structure, recognizing the following fare tiers:"
      <- FARE_TIERS  0.39; structure, tier, fare
  §2.3 b17 "Basic Tier: 0-5 kilometers (3 yuan)"
      <- Sum_money  0.29; yuan, tier, fare
  §2.3 b20 "Provides accurate fare conversion based on the calculated distance:"
      <- Sum_money  0.28; fare, distance
  §2.3 b27 "Support for ceiling rounding support for fractional distances"
      <- Sum_money  0.27; ceil, fare, distance
  §2.2 b7 "Base Weight: Actual inter-station distance (unit: meters)"
      <- Sum_money  0.25; base, meter, distance
  §2.3 b26 "32 kilometers (32000 meters) calculated as 6 yuan (entering extended tier over 32 kilometers)"
      <- Sum_money  0.24; extend, meter, yuan, tier, fare, distance
  §2.3 b19 "Extended Tier: Over 32 kilometers (1 yuan per additional 10 kilometers, e.g., 32-52 kilometers: 7 yuan, 52-72 kilometers: 8 yuan)"
      <- Sum_money  0.24; extend, yuan, tier, fare
  §2.3 b21 "Distance-to-fare mapping conversion"
      <- Sum_money  0.24; fare, distance
[Possible conflict] b17 ['0', '3', '5'] vs b26 ['32', '32000', '6'] (shared: fare, kilometer, tier, yuan)
[Possible conflict] b17 ['0', '3', '5'] vs b19 ['1', '10', '32', '52', '7', '72', '8'] (shared: algorithm, beij, fare, kilometer, recogniz)
[Possible conflict] b26 ['32', '32000', '6'] vs b19 ['1', '10', '32', '52', '7', '72', '8'] (shared: extend, fare, kilometer, tier, yuan)

[Failing test] 9.1  test_pathfinding.py::TestPathfinding::test_shortest_path
  message: AssertionError: Path Tiananmen East -> Xidan total distance incorrect. Expected: 2142 meters, Actual: 19499 meters
[Executed code during this test]
  models.Graph.__init__()
  data_loader.load_subway_data(path)
  pathfinding.ShortestPath._state(station, line, transfers)
  models.Edge.__init__(source, dest, distance, line)
  models.Graph.add_edge(edge)
  models.Graph.add_vertex(v)
  reads DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")
  reads MODES = ("shortest_distance", "least_transfer", "comprehensive")
  reads NON_PREFERRED_FACTOR = 0.2
  reads TRANSFER_PENALTY_METERS = 3000
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b10 "Provides various path query functions:"
      <- PathfindingConfig  0.53; query, path
  §2.2 b6 "Implements Dijkstra's algorithm to calculate the shortest path between stations with the following weight factors:"
      <- ShortestPath  0.52; dijkstra, shortest, algorithm, station, path
  §2.5 b50 "`--mode`: Specify path query mode, supporting `shortest_distance` (shortest distance), `least_transfer` (minimum transfers), `comprehensive` (comprehensive optimal)"
      <- MODES  0.48; least, mode, comprehensive, shortest, transfer, distance
  §2.6 b61 "Station data: station names, numbers, and lines"
      <- Graph.__init__  0.44; number, name, station, line
  §2.2 b5 "Integrates Beijing Subway network data (loaded from `subway_data.json` file, including station names, connectivity, distances, etc.)"
      <- load_subway_data  0.41; load, file, json, subway, station, path
  §2.6 b60 "Supports comprehensive management of Beijing Subway network data, with data source from `subway_data.json` file, including:"
      <- load_subway_data  0.37; file, json, subway
  §2.5 b51 "`--max_transfers`: Set maximum transfer limit"
      <- ShortestPath._state  0.34; max, transfer, line
  §2.2 b11 "Shortest-Distance Path: Minimizing the number of stations passed"
      <- ShortestPath  0.32; shortest, distance, station, path

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b10 0.40, §2.5 b50 0.40, §2.2 b11 0.38, §2.6 b61 0.38, §2.2 b6 0.37, §2.2 b7 0.37, §2.5 b51 0.36, §2.5 b47 0.32
