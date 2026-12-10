[Failing test] 2.3  test_pathfinding.py::TestPathfinding::test_shortest_path; test_pathfinding.py::TestPathfinding::test_least_transfer_mode; test_pathfinding.py::TestPathfinding::test_comprehensive_mode
  message: AssertionError: Path should start from Tiananmen East
  message: AssertionError: Should be able to find valid path
  message: AssertionError: Should be able to find valid path
[Executed code during this test]
  pathfinding.ShortestPath._run()
  data_loader._require(condition, message)
  data_loader._validate(data)
  data_loader.load_subway_data(path)
  models.Edge.__init__(source, dest, distance, line)
  models.Edge.weight()
  reads LINE_PREFERENCE_PENALTY_METERS = 1000.0
  reads MODE_COMPREHENSIVE = "comprehensive"
  reads MODE_LEAST_TRANSFER = "least_transfer"
  reads MODE_SHORTEST_DISTANCE = "shortest_distance"
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b51 "`--max_transfers`: Set maximum transfer limit"
      <- PathfindingConfig  0.62; max, maximum, configur, transfer, line
  §2.6 b61 "Station data: station names, numbers, and lines"
      <- Edge  0.58; source, number, name, subway, station, line
  §2.1 b2 "Implement subway network modeling based on graph theory, establishing a weighted directed graph data structure (each connection usable only in its listed direction)."
      <- Graph  0.56; graph, direction, direct, usable, connection, weight
  §2.2 b11 "Shortest-Distance Path: Minimizing the number of stations passed"
      <- ShortestPath  0.53; number, shortest, query, distance, station, path
  §2.2 b10 "Provides various path query functions:"
      <- ShortestPath  0.53; query, path
  §2.5 b52 "`--line_preference`: Set line preference (e.g., "Line 1")"
      <- ShortestPath._run  0.52; preference, line
  §2.5 b50 "`--mode`: Specify path query mode, supporting `shortest_distance` (shortest distance), `least_transfer` (minimum transfers), `comprehensive` (comprehensive optimal)"
      <- VALID_MODES  0.48; least, mode, comprehensive, shortest, transfer, distance
  §2.3 b21 "Distance-to-fare mapping conversion"
      <- ShortestPath  0.45; mapp, distance

[Failing test] 2.4  test_pathfinding.py::TestPathfinding::test_path_preferences; test_pathfinding.py::TestPathfinding::test_max_transfers_limit; test_pathfinding.py::TestPathfinding::test_line_preference
  message: AssertionError: With max_transfers=1, should be able to find a path
  message: AssertionError: After setting preferred line, should be able to find path
[Executed code during this test]
  pathfinding.ShortestPath._run()
  data_loader._require(condition, message)
  data_loader._validate(data)
  data_loader.load_subway_data(path)
  models.Edge.__init__(source, dest, distance, line)
  models.Graph.__init__()
  reads LINE_PREFERENCE_PENALTY_METERS = 1000.0
  reads MODE_COMPREHENSIVE = "comprehensive"
  reads MODE_LEAST_TRANSFER = "least_transfer"
  reads MODE_SHORTEST_DISTANCE = "shortest_distance"
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b51 "`--max_transfers`: Set maximum transfer limit"
      <- PathfindingConfig  0.62; max, maximum, configur, transfer, line
  §2.6 b61 "Station data: station names, numbers, and lines"
      <- Edge  0.58; source, number, name, subway, station, line
  §2.1 b2 "Implement subway network modeling based on graph theory, establishing a weighted directed graph data structure (each connection usable only in its listed direction)."
      <- Graph  0.56; graph, direction, direct, usable, connection, weight
  §2.2 b11 "Shortest-Distance Path: Minimizing the number of stations passed"
      <- ShortestPath  0.53; number, shortest, query, distance, station, path
  §2.2 b10 "Provides various path query functions:"
      <- ShortestPath  0.53; query, path
  §2.5 b52 "`--line_preference`: Set line preference (e.g., "Line 1")"
      <- ShortestPath._run  0.52; preference, line
  §2.5 b50 "`--mode`: Specify path query mode, supporting `shortest_distance` (shortest distance), `least_transfer` (minimum transfers), `comprehensive` (comprehensive optimal)"
      <- VALID_MODES  0.48; least, mode, comprehensive, shortest, transfer, distance
  §2.3 b21 "Distance-to-fare mapping conversion"
      <- ShortestPath  0.45; mapp, distance

[Failing test] 5.2  test_pathfinding.py::TestPathfinding::test_complex_transfer_handling
  message: AssertionError: Should be able to find valid path
[Executed code during this test]
  pathfinding.ShortestPath._run()
  data_loader._require(condition, message)
  data_loader._validate(data)
  data_loader.load_subway_data(path)
  models.Edge.__init__(source, dest, distance, line)
  models.Graph.__init__()
  reads LINE_PREFERENCE_PENALTY_METERS = 1000.0
  reads MODE_COMPREHENSIVE = "comprehensive"
  reads MODE_LEAST_TRANSFER = "least_transfer"
  reads MODE_SHORTEST_DISTANCE = "shortest_distance"
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b51 "`--max_transfers`: Set maximum transfer limit"
      <- PathfindingConfig  0.62; max, maximum, configur, transfer, line
  §2.6 b61 "Station data: station names, numbers, and lines"
      <- Edge  0.58; source, number, name, subway, station, line
  §2.1 b2 "Implement subway network modeling based on graph theory, establishing a weighted directed graph data structure (each connection usable only in its listed direction)."
      <- Graph  0.56; graph, direction, direct, usable, connection, weight
  §2.2 b11 "Shortest-Distance Path: Minimizing the number of stations passed"
      <- ShortestPath  0.53; number, shortest, query, distance, station, path
  §2.2 b10 "Provides various path query functions:"
      <- ShortestPath  0.53; query, path
  §2.5 b52 "`--line_preference`: Set line preference (e.g., "Line 1")"
      <- ShortestPath._run  0.52; preference, line
  §2.5 b50 "`--mode`: Specify path query mode, supporting `shortest_distance` (shortest distance), `least_transfer` (minimum transfers), `comprehensive` (comprehensive optimal)"
      <- VALID_MODES  0.48; least, mode, comprehensive, shortest, transfer, distance
  §2.3 b21 "Distance-to-fare mapping conversion"
      <- ShortestPath  0.45; mapp, distance

[Failing test] 6.1  test_fare.py::TestFare::test_fare_boundary_conditions
  message: AssertionError: 6km boundary: distance 6000 meters fare should be 4 yuan, actually calculated as 3 yuan
[Executed code during this test]
  fare_calculator.Sum_money(distance)
  reads BASIC_FARE_LIMIT_M = 6000
  reads EXTENDED_START_M = 32000
  reads EXTENDED_STEP_M = 20000
  reads FARE_BASIC = 3
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b27 "Support for ceiling rounding support for fractional distances"
      <- Sum_money  0.81; fractional, round, ceil, distanc, fare, distance
  §2.3 b17 "Basic Tier: 0-5 kilometers (3 yuan)"
      <- Sum_money  0.45; basic, yuan, subway, fare
  §2.4 b37 "Total travel distance (kept in meters only)"
      <- Sum_money  0.31; travel, meter, distance
  §2.3 b20 "Provides accurate fare conversion based on the calculated distance:"
      <- Sum_money  0.28; fare, distance
  §2.3 b21 "Distance-to-fare mapping conversion"
      <- Sum_money  0.24; fare, distance
  §2.6 b61 "Station data: station names, numbers, and lines"
      <- Sum_money  0.23; number, subway
  §2.2 b11 "Shortest-Distance Path: Minimizing the number of stations passed"
      <- Sum_money  0.23; number, distance
  §2.5 b42 "Provides real-time input validation, including:"
      <- Sum_money  0.22; real

[Failing test] 9.1  test_pathfinding.py::TestPathfinding::test_shortest_path
  message: AssertionError: Path should start from Tiananmen East
[Executed code during this test]
  pathfinding.ShortestPath._run()
  data_loader._require(condition, message)
  data_loader._validate(data)
  data_loader.load_subway_data(path)
  models.Edge.__init__(source, dest, distance, line)
  models.Edge.weight()
  reads LINE_PREFERENCE_PENALTY_METERS = 1000.0
  reads MODE_COMPREHENSIVE = "comprehensive"
  reads MODE_LEAST_TRANSFER = "least_transfer"
  reads MODE_SHORTEST_DISTANCE = "shortest_distance"
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b51 "`--max_transfers`: Set maximum transfer limit"
      <- PathfindingConfig  0.62; max, maximum, configur, transfer, line
  §2.6 b61 "Station data: station names, numbers, and lines"
      <- Edge  0.58; source, number, name, subway, station, line
  §2.1 b2 "Implement subway network modeling based on graph theory, establishing a weighted directed graph data structure (each connection usable only in its listed direction)."
      <- Graph  0.56; graph, direction, direct, usable, connection, weight
  §2.2 b11 "Shortest-Distance Path: Minimizing the number of stations passed"
      <- ShortestPath  0.53; number, shortest, query, distance, station, path
  §2.2 b10 "Provides various path query functions:"
      <- ShortestPath  0.53; query, path
  §2.5 b52 "`--line_preference`: Set line preference (e.g., "Line 1")"
      <- ShortestPath._run  0.52; preference, line
  §2.5 b50 "`--mode`: Specify path query mode, supporting `shortest_distance` (shortest distance), `least_transfer` (minimum transfers), `comprehensive` (comprehensive optimal)"
      <- VALID_MODES  0.48; least, mode, comprehensive, shortest, transfer, distance
  §2.3 b21 "Distance-to-fare mapping conversion"
      <- ShortestPath  0.45; mapp, distance

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.5 b51 0.64, §2.5 b52 0.53, §2.2 b11 0.51, §2.6 b61 0.51, §2.2 b14 0.51, §2.5 b50 0.50, §2.2 b6 0.50, §2.2 b10 0.49
