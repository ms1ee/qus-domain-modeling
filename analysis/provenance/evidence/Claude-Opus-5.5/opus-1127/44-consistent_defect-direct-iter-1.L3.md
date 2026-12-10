[Failing test] 2.3  test_pathfinding.py::TestPathfinding::test_shortest_path; test_pathfinding.py::TestPathfinding::test_least_transfer_mode; test_pathfinding.py::TestPathfinding::test_comprehensive_mode
  message: AssertionError: Path Tiananmen East -> Xidan total distance incorrect. Expected: 2142 meters, Actual: 19499 meters
  message: AssertionError: Should be able to find valid path
  message: AssertionError: Should be able to find valid path
[Executed code during this test]
  pathfinding.ShortestPath._run()
  models.Graph.__init__()
  data_loader.load_subway_data(path)
  models.Edge.__init__(source, dest, distance, line)
  models.Graph.add_edge(edge)
  models.Graph.add_vertex(v)
  reads DATA_FILE_PATH = os.path.join( os.path.dirname(os.path.abspath(__file__)), "subway_data.json" )
  reads INF = float("inf")
  reads MODE_COMPREHENSIVE = "comprehensive"
  reads MODE_LEAST_TRANSFER = "least_transfer"
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b51 "`--max_transfers`: Set maximum transfer limit"
      <- ShortestPath._run  0.55; max, limit, transfer, line
  §2.2 b10 "Provides various path query functions:"
      <- PathfindingConfig  0.53; query, path
  §2.5 b50 "`--mode`: Specify path query mode, supporting `shortest_distance` (shortest distance), `least_transfer` (minimum transfers), `comprehensive` (comprehensive optimal)"
      <- VALID_MODES  0.48; least, mode, comprehensive, shortest, transfer, distance
  §2.6 b61 "Station data: station names, numbers, and lines"
      <- Graph.__init__  0.44; number, name, station, line
  §2.2 b5 "Integrates Beijing Subway network data (loaded from `subway_data.json` file, including station names, connectivity, distances, etc.)"
      <- load_subway_data  0.41; load, file, json, subway, station, path
  §2.2 b11 "Shortest-Distance Path: Minimizing the number of stations passed"
      <- ShortestPath  0.40; number, shortest, station, path
  §2.2 b6 "Implements Dijkstra's algorithm to calculate the shortest path between stations with the following weight factors:"
      <- ShortestPath  0.40; dijkstra, shortest, station, path
  §2.6 b60 "Supports comprehensive management of Beijing Subway network data, with data source from `subway_data.json` file, including:"
      <- load_subway_data  0.37; file, json, subway

[Failing test] 2.4  test_pathfinding.py::TestPathfinding::test_path_preferences; test_pathfinding.py::TestPathfinding::test_max_transfers_limit; test_pathfinding.py::TestPathfinding::test_line_preference
  message: AssertionError: With max_transfers=1, should be able to find a path
  message: AssertionError: After setting preferred line, should be able to find path
[Executed code during this test]
  pathfinding.ShortestPath._run()
  models.Graph.__init__()
  data_loader.load_subway_data(path)
  models.Edge.__init__(source, dest, distance, line)
  models.Graph.add_edge(edge)
  models.Graph.add_vertex(v)
  reads DATA_FILE_PATH = os.path.join( os.path.dirname(os.path.abspath(__file__)), "subway_data.json" )
  reads INF = float("inf")
  reads MODE_COMPREHENSIVE = "comprehensive"
  reads MODE_LEAST_TRANSFER = "least_transfer"
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b51 "`--max_transfers`: Set maximum transfer limit"
      <- ShortestPath._run  0.55; max, limit, transfer, line
  §2.2 b10 "Provides various path query functions:"
      <- PathfindingConfig  0.53; query, path
  §2.5 b50 "`--mode`: Specify path query mode, supporting `shortest_distance` (shortest distance), `least_transfer` (minimum transfers), `comprehensive` (comprehensive optimal)"
      <- VALID_MODES  0.48; least, mode, comprehensive, shortest, transfer, distance
  §2.6 b61 "Station data: station names, numbers, and lines"
      <- Graph.__init__  0.44; number, name, station, line
  §2.2 b5 "Integrates Beijing Subway network data (loaded from `subway_data.json` file, including station names, connectivity, distances, etc.)"
      <- load_subway_data  0.41; load, file, json, subway, station, path
  §2.2 b11 "Shortest-Distance Path: Minimizing the number of stations passed"
      <- ShortestPath  0.40; number, shortest, station, path
  §2.2 b6 "Implements Dijkstra's algorithm to calculate the shortest path between stations with the following weight factors:"
      <- ShortestPath  0.40; dijkstra, shortest, station, path
  §2.6 b60 "Supports comprehensive management of Beijing Subway network data, with data source from `subway_data.json` file, including:"
      <- load_subway_data  0.37; file, json, subway

[Failing test] 5.2  test_pathfinding.py::TestPathfinding::test_complex_transfer_handling
  message: AssertionError: Should be able to find valid path
[Executed code during this test]
  pathfinding.ShortestPath._run()
  models.Graph.__init__()
  data_loader.load_subway_data(path)
  models.Edge.__init__(source, dest, distance, line)
  models.Graph.add_edge(edge)
  models.Graph.add_vertex(v)
  reads DATA_FILE_PATH = os.path.join( os.path.dirname(os.path.abspath(__file__)), "subway_data.json" )
  reads INF = float("inf")
  reads MODE_COMPREHENSIVE = "comprehensive"
  reads MODE_LEAST_TRANSFER = "least_transfer"
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b51 "`--max_transfers`: Set maximum transfer limit"
      <- ShortestPath._run  0.55; max, limit, transfer, line
  §2.2 b10 "Provides various path query functions:"
      <- PathfindingConfig  0.53; query, path
  §2.5 b50 "`--mode`: Specify path query mode, supporting `shortest_distance` (shortest distance), `least_transfer` (minimum transfers), `comprehensive` (comprehensive optimal)"
      <- VALID_MODES  0.48; least, mode, comprehensive, shortest, transfer, distance
  §2.6 b61 "Station data: station names, numbers, and lines"
      <- Graph.__init__  0.44; number, name, station, line
  §2.2 b5 "Integrates Beijing Subway network data (loaded from `subway_data.json` file, including station names, connectivity, distances, etc.)"
      <- load_subway_data  0.41; load, file, json, subway, station, path
  §2.2 b11 "Shortest-Distance Path: Minimizing the number of stations passed"
      <- ShortestPath  0.40; number, shortest, station, path
  §2.2 b6 "Implements Dijkstra's algorithm to calculate the shortest path between stations with the following weight factors:"
      <- ShortestPath  0.40; dijkstra, shortest, station, path
  §2.6 b60 "Supports comprehensive management of Beijing Subway network data, with data source from `subway_data.json` file, including:"
      <- load_subway_data  0.37; file, json, subway

[Failing test] 6.1  test_fare.py::TestFare::test_fare_boundary_conditions
  message: AssertionError: 6km boundary: distance 6000 meters fare should be 4 yuan, actually calculated as 3 yuan
[Executed code during this test]
  fare_calculator.Sum_money(distance)
  fare_calculator._validate(distance)
  reads BASE_EXTENDED_FARE = 6
  reads EXTENDED_START = 32000
  reads EXTENDED_STEP = 20000
  reads FARE_TABLE = [ (6000, True, 3), (12000, True, 4), (22000, False, 5), (32000, True, 6), ]
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b20 "Provides accurate fare conversion based on the calculated distance:"
      <- Sum_money  0.28; fare, distance
  §2.3 b27 "Support for ceiling rounding support for fractional distances"
      <- Sum_money  0.27; ceil, fare, distance
  §2.2 b7 "Base Weight: Actual inter-station distance (unit: meters)"
      <- Sum_money  0.25; base, meter, distance
  §2.3 b21 "Distance-to-fare mapping conversion"
      <- Sum_money  0.24; fare, distance
  §2.2 b11 "Shortest-Distance Path: Minimizing the number of stations passed"
      <- _validate  0.23; number, distance
  §2.4 b32 "Computed fare result (formatted as "Fare: X yuan")"
      <- Sum_money  0.22; yuan, fare
  §2.3 b26 "32 kilometers (32000 meters) calculated as 6 yuan (entering extended tier over 32 kilometers)"
      <- Sum_money  0.20; extend, meter, yuan, fare, distance
  §2.5 b55 "Supports multi-level error handling mechanisms:"
      <- _validate  0.19; error

[Failing test] 6.2  test_fare.py::TestFare::test_extended_fare_rules
  message: AssertionError: 52km boundary: distance 52000 meters fare should be 8 yuan, actually calculated as 7 yuan
[Executed code during this test]
  fare_calculator.Sum_money(distance)
  fare_calculator._validate(distance)
  reads BASE_EXTENDED_FARE = 6
  reads EXTENDED_START = 32000
  reads EXTENDED_STEP = 20000
  reads FARE_TABLE = [ (6000, True, 3), (12000, True, 4), (22000, False, 5), (32000, True, 6), ]
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b20 "Provides accurate fare conversion based on the calculated distance:"
      <- Sum_money  0.28; fare, distance
  §2.3 b27 "Support for ceiling rounding support for fractional distances"
      <- Sum_money  0.27; ceil, fare, distance
  §2.2 b7 "Base Weight: Actual inter-station distance (unit: meters)"
      <- Sum_money  0.25; base, meter, distance
  §2.3 b21 "Distance-to-fare mapping conversion"
      <- Sum_money  0.24; fare, distance
  §2.2 b11 "Shortest-Distance Path: Minimizing the number of stations passed"
      <- _validate  0.23; number, distance
  §2.4 b32 "Computed fare result (formatted as "Fare: X yuan")"
      <- Sum_money  0.22; yuan, fare
  §2.3 b26 "32 kilometers (32000 meters) calculated as 6 yuan (entering extended tier over 32 kilometers)"
      <- Sum_money  0.20; extend, meter, yuan, fare, distance
  §2.5 b55 "Supports multi-level error handling mechanisms:"
      <- _validate  0.19; error

[Failing test] 9.1  test_pathfinding.py::TestPathfinding::test_shortest_path
  message: AssertionError: Path Tiananmen East -> Xidan total distance incorrect. Expected: 2142 meters, Actual: 19499 meters
[Executed code during this test]
  pathfinding.ShortestPath._run()
  models.Graph.__init__()
  data_loader.load_subway_data(path)
  models.Edge.__init__(source, dest, distance, line)
  models.Graph.add_edge(edge)
  models.Graph.add_vertex(v)
  reads DATA_FILE_PATH = os.path.join( os.path.dirname(os.path.abspath(__file__)), "subway_data.json" )
  reads INF = float("inf")
  reads MODE_COMPREHENSIVE = "comprehensive"
  reads MODE_LEAST_TRANSFER = "least_transfer"
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b51 "`--max_transfers`: Set maximum transfer limit"
      <- ShortestPath._run  0.55; max, limit, transfer, line
  §2.2 b10 "Provides various path query functions:"
      <- PathfindingConfig  0.53; query, path
  §2.5 b50 "`--mode`: Specify path query mode, supporting `shortest_distance` (shortest distance), `least_transfer` (minimum transfers), `comprehensive` (comprehensive optimal)"
      <- VALID_MODES  0.48; least, mode, comprehensive, shortest, transfer, distance
  §2.6 b61 "Station data: station names, numbers, and lines"
      <- Graph.__init__  0.44; number, name, station, line
  §2.2 b5 "Integrates Beijing Subway network data (loaded from `subway_data.json` file, including station names, connectivity, distances, etc.)"
      <- load_subway_data  0.41; load, file, json, subway, station, path
  §2.2 b11 "Shortest-Distance Path: Minimizing the number of stations passed"
      <- ShortestPath  0.40; number, shortest, station, path
  §2.2 b6 "Implements Dijkstra's algorithm to calculate the shortest path between stations with the following weight factors:"
      <- ShortestPath  0.40; dijkstra, shortest, station, path
  §2.6 b60 "Supports comprehensive management of Beijing Subway network data, with data source from `subway_data.json` file, including:"
      <- load_subway_data  0.37; file, json, subway

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b10 0.40, §2.5 b50 0.40, §2.2 b11 0.38, §2.6 b61 0.38, §2.2 b6 0.37, §2.2 b7 0.37, §2.5 b51 0.36, §2.5 b47 0.32
