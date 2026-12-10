[Failing test] 2.3  test_pathfinding.py::TestPathfinding::test_shortest_path; test_pathfinding.py::TestPathfinding::test_least_transfer_mode; test_pathfinding.py::TestPathfinding::test_comprehensive_mode
  message: AssertionError: Path Tiananmen East -> Xidan total distance incorrect. Expected: 2142 meters, Actual: 19499.0 meters
  message: AssertionError: Should be able to find valid path
  message: AssertionError: Should be able to find valid path
[Executed code during this test]
  data_loader.load_subway_data(path)
  models.Edge.__init__(source, dest, distance, line)
  models.Edge.weight()
  models.Graph.__init__()
  models.Graph.add_edge(edge)
  models.Graph.adjacent(vertex)
  reads DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")
  reads PREFERENCE_PENALTY_METERS = 500.0
  reads VALID_MODES = ("shortest_distance", "least_transfer", "comprehensive")
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b51 "`--max_transfers`: Set maximum transfer limit"
      <- PathfindingConfig  0.83; max, maximum, limit, configur, transfer, line
  §2.5 b52 "`--line_preference`: Set line preference (e.g., "Line 1")"
      <- PathfindingConfig  0.66; preference, configur, line
  §2.1 b2 "Implement subway network modeling based on graph theory, establishing a weighted directed graph data structure (each connection usable only in its listed direction)."
      <- Graph  0.65; graph, direction, direct, usable, connection, weight
  §2.2 b14 "Supports configuration of maximum transfer limits and line preference settings (configurable via command-line arguments `--max_transfers` and `--line_preference`)"
      <- PathfindingConfig  0.62; max, maximum, limit, preference, configur, transfer
  §2.5 b50 "`--mode`: Specify path query mode, supporting `shortest_distance` (shortest distance), `least_transfer` (minimum transfers), `comprehensive` (comprehensive optimal)"
      <- ShortestPath  0.62; least, mode, optimal, comprehensive, shortest, transfer
  §2.6 b61 "Station data: station names, numbers, and lines"
      <- Edge  0.58; source, number, name, subway, station, line
  §2.6 b66 "Integrity check of connection relationships"
      <- Graph  0.56; connection, integrity, check, line
  §2.4 b40 "Estimated travel time (based on distance and transfer count: approximately 1.5 minutes per kilometer, approximately 5 minutes per transfer)"
      <- ShortestPath  0.54; minut, 1.5, travel, estimat, time, transfer

[Failing test] 2.4  test_pathfinding.py::TestPathfinding::test_path_preferences; test_pathfinding.py::TestPathfinding::test_max_transfers_limit; test_pathfinding.py::TestPathfinding::test_line_preference
  message: AssertionError: With max_transfers=1, should be able to find a path
  message: AssertionError: After setting preferred line, should be able to find path
[Executed code during this test]
  data_loader.load_subway_data(path)
  models.Edge.__init__(source, dest, distance, line)
  models.Graph.__init__()
  models.Graph.add_edge(edge)
  models.Graph.adjacent(vertex)
  models.Graph.set_station_lines(station_name, lines)
  reads DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")
  reads PREFERENCE_PENALTY_METERS = 500.0
  reads VALID_MODES = ("shortest_distance", "least_transfer", "comprehensive")
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b51 "`--max_transfers`: Set maximum transfer limit"
      <- PathfindingConfig  0.83; max, maximum, limit, configur, transfer, line
  §2.5 b52 "`--line_preference`: Set line preference (e.g., "Line 1")"
      <- PathfindingConfig  0.66; preference, configur, line
  §2.1 b2 "Implement subway network modeling based on graph theory, establishing a weighted directed graph data structure (each connection usable only in its listed direction)."
      <- Graph  0.65; graph, direction, direct, usable, connection, weight
  §2.2 b14 "Supports configuration of maximum transfer limits and line preference settings (configurable via command-line arguments `--max_transfers` and `--line_preference`)"
      <- PathfindingConfig  0.62; max, maximum, limit, preference, configur, transfer
  §2.5 b50 "`--mode`: Specify path query mode, supporting `shortest_distance` (shortest distance), `least_transfer` (minimum transfers), `comprehensive` (comprehensive optimal)"
      <- ShortestPath  0.62; least, mode, optimal, comprehensive, shortest, transfer
  §2.6 b61 "Station data: station names, numbers, and lines"
      <- Edge  0.58; source, number, name, subway, station, line
  §2.6 b66 "Integrity check of connection relationships"
      <- Graph  0.56; connection, integrity, check, line
  §2.4 b40 "Estimated travel time (based on distance and transfer count: approximately 1.5 minutes per kilometer, approximately 5 minutes per transfer)"
      <- ShortestPath  0.54; minut, 1.5, travel, estimat, time, transfer

[Failing test] 5.2  test_pathfinding.py::TestPathfinding::test_complex_transfer_handling
  message: AssertionError: Should be able to find valid path
[Executed code during this test]
  data_loader.load_subway_data(path)
  models.Edge.__init__(source, dest, distance, line)
  models.Graph.__init__()
  models.Graph.add_edge(edge)
  models.Graph.adjacent(vertex)
  models.Graph.set_station_lines(station_name, lines)
  reads DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")
  reads PREFERENCE_PENALTY_METERS = 500.0
  reads VALID_MODES = ("shortest_distance", "least_transfer", "comprehensive")
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b51 "`--max_transfers`: Set maximum transfer limit"
      <- PathfindingConfig  0.83; max, maximum, limit, configur, transfer, line
  §2.5 b52 "`--line_preference`: Set line preference (e.g., "Line 1")"
      <- PathfindingConfig  0.66; preference, configur, line
  §2.1 b2 "Implement subway network modeling based on graph theory, establishing a weighted directed graph data structure (each connection usable only in its listed direction)."
      <- Graph  0.65; graph, direction, direct, usable, connection, weight
  §2.2 b14 "Supports configuration of maximum transfer limits and line preference settings (configurable via command-line arguments `--max_transfers` and `--line_preference`)"
      <- PathfindingConfig  0.62; max, maximum, limit, preference, configur, transfer
  §2.5 b50 "`--mode`: Specify path query mode, supporting `shortest_distance` (shortest distance), `least_transfer` (minimum transfers), `comprehensive` (comprehensive optimal)"
      <- ShortestPath  0.62; least, mode, optimal, comprehensive, shortest, transfer
  §2.6 b61 "Station data: station names, numbers, and lines"
      <- Edge  0.58; source, number, name, subway, station, line
  §2.6 b66 "Integrity check of connection relationships"
      <- Graph  0.56; connection, integrity, check, line
  §2.4 b40 "Estimated travel time (based on distance and transfer count: approximately 1.5 minutes per kilometer, approximately 5 minutes per transfer)"
      <- ShortestPath  0.54; minut, 1.5, travel, estimat, time, transfer

[Failing test] 6.1  test_fare.py::TestFare::test_fare_boundary_conditions
  message: AssertionError: 6km boundary: distance 6000 meters fare should be 4 yuan, actually calculated as 3 yuan
[Executed code during this test]
  fare_calculator.Sum_money(distance)
  reads EXTENSION_BASE_METERS = 32000.0
  reads EXTENSION_STEP_METERS = 20000.0
  reads FARE_TIERS = ( FareTier(0.0, 6.0, 3, 0.0, True), FareTier(6.0, 12.0, 4, 0.0, True), FareTier(12.0, 22.0, 5, 0.0, False), FareTier(22.0, 32.0, 6, 0.0, True), )
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b27 "Support for ceiling rounding support for fractional distances"
      <- Sum_money  0.81; fractional, round, ceil, distanc, fare, distance
  §2.3 b19 "Extended Tier: Over 32 kilometers (1 yuan per additional 10 kilometers, e.g., 32-52 kilometers: 7 yuan, 52-72 kilometers: 8 yuan)"
      <- EXTENSION_BASE_METERS  0.42; additional, extend, 32, yuan, tier
  §2.3 b18 "Progressive Tier: 6-12 kilometers (4 yuan), 12-22 kilometers (5 yuan), 22-35 kilometers (6 yuan)"
      <- FARE_TIERS  0.41; 22, 12, yuan, tier, fare
  §2.3 b25 "22 kilometers (22000 meters) calculated as 6 yuan (entering 22-32 kilometers tier)"
      <- Sum_money  0.37; 22000, 32, rule, meter, yuan, tier
  §2.3 b26 "32 kilometers (32000 meters) calculated as 6 yuan (entering extended tier over 32 kilometers)"
      <- Sum_money  0.37; 32000, 32, rule, meter, yuan, tier
  §2.5 b55 "Supports multi-level error handling mechanisms:"
      <- Sum_money  0.33; error, handl
  §2.3 b23 "6 kilometers (6000 meters) calculated as 3 yuan (entering 6-12 kilometers tier)"
      <- Sum_money  0.32; 6000, rule, meter, yuan, tier, handl
  §2.4 b37 "Total travel distance (kept in meters only)"
      <- Sum_money  0.31; travel, meter, distance
[Possible conflict] b19 ['1', '10', '32', '52', '7', '72', '8'] vs b18 ['12', '22', '35', '4', '5', '6'] (shared: algorithm, beij, fare, kilometer, recogniz)
[Possible conflict] b19 ['1', '10', '32', '52', '7', '72', '8'] vs b25 ['22', '22000', '32', '6'] (shared: fare, kilometer, tier, yuan)
[Possible conflict] b19 ['1', '10', '32', '52', '7', '72', '8'] vs b26 ['32', '32000', '6'] (shared: extend, fare, kilometer, tier, yuan)

[Failing test] 6.2  test_fare.py::TestFare::test_extended_fare_rules
  message: AssertionError: 52km boundary: distance 52000 meters fare should be 8 yuan, actually calculated as 7 yuan
[Executed code during this test]
  fare_calculator.Sum_money(distance)
  reads EXTENSION_BASE_METERS = 32000.0
  reads EXTENSION_STEP_METERS = 20000.0
  reads FARE_TIERS = ( FareTier(0.0, 6.0, 3, 0.0, True), FareTier(6.0, 12.0, 4, 0.0, True), FareTier(12.0, 22.0, 5, 0.0, False), FareTier(22.0, 32.0, 6, 0.0, True), )
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b27 "Support for ceiling rounding support for fractional distances"
      <- Sum_money  0.81; fractional, round, ceil, distanc, fare, distance
  §2.3 b19 "Extended Tier: Over 32 kilometers (1 yuan per additional 10 kilometers, e.g., 32-52 kilometers: 7 yuan, 52-72 kilometers: 8 yuan)"
      <- EXTENSION_BASE_METERS  0.42; additional, extend, 32, yuan, tier
  §2.3 b18 "Progressive Tier: 6-12 kilometers (4 yuan), 12-22 kilometers (5 yuan), 22-35 kilometers (6 yuan)"
      <- FARE_TIERS  0.41; 22, 12, yuan, tier, fare
  §2.3 b25 "22 kilometers (22000 meters) calculated as 6 yuan (entering 22-32 kilometers tier)"
      <- Sum_money  0.37; 22000, 32, rule, meter, yuan, tier
  §2.3 b26 "32 kilometers (32000 meters) calculated as 6 yuan (entering extended tier over 32 kilometers)"
      <- Sum_money  0.37; 32000, 32, rule, meter, yuan, tier
  §2.5 b55 "Supports multi-level error handling mechanisms:"
      <- Sum_money  0.33; error, handl
  §2.3 b23 "6 kilometers (6000 meters) calculated as 3 yuan (entering 6-12 kilometers tier)"
      <- Sum_money  0.32; 6000, rule, meter, yuan, tier, handl
  §2.4 b37 "Total travel distance (kept in meters only)"
      <- Sum_money  0.31; travel, meter, distance
[Possible conflict] b19 ['1', '10', '32', '52', '7', '72', '8'] vs b18 ['12', '22', '35', '4', '5', '6'] (shared: algorithm, beij, fare, kilometer, recogniz)
[Possible conflict] b19 ['1', '10', '32', '52', '7', '72', '8'] vs b25 ['22', '22000', '32', '6'] (shared: fare, kilometer, tier, yuan)
[Possible conflict] b19 ['1', '10', '32', '52', '7', '72', '8'] vs b26 ['32', '32000', '6'] (shared: extend, fare, kilometer, tier, yuan)

[Failing test] 9.1  test_pathfinding.py::TestPathfinding::test_shortest_path
  message: AssertionError: Path Tiananmen East -> Xidan total distance incorrect. Expected: 2142 meters, Actual: 19499.0 meters
[Executed code during this test]
  data_loader.load_subway_data(path)
  models.Edge.__init__(source, dest, distance, line)
  models.Edge.weight()
  models.Graph.__init__()
  models.Graph.add_edge(edge)
  models.Graph.adjacent(vertex)
  reads DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")
  reads PREFERENCE_PENALTY_METERS = 500.0
  reads VALID_MODES = ("shortest_distance", "least_transfer", "comprehensive")
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b51 "`--max_transfers`: Set maximum transfer limit"
      <- PathfindingConfig  0.83; max, maximum, limit, configur, transfer, line
  §2.5 b52 "`--line_preference`: Set line preference (e.g., "Line 1")"
      <- PathfindingConfig  0.66; preference, configur, line
  §2.1 b2 "Implement subway network modeling based on graph theory, establishing a weighted directed graph data structure (each connection usable only in its listed direction)."
      <- Graph  0.65; graph, direction, direct, usable, connection, weight
  §2.2 b14 "Supports configuration of maximum transfer limits and line preference settings (configurable via command-line arguments `--max_transfers` and `--line_preference`)"
      <- PathfindingConfig  0.62; max, maximum, limit, preference, configur, transfer
  §2.5 b50 "`--mode`: Specify path query mode, supporting `shortest_distance` (shortest distance), `least_transfer` (minimum transfers), `comprehensive` (comprehensive optimal)"
      <- ShortestPath  0.62; least, mode, optimal, comprehensive, shortest, transfer
  §2.6 b61 "Station data: station names, numbers, and lines"
      <- Edge  0.58; source, number, name, subway, station, line
  §2.6 b66 "Integrity check of connection relationships"
      <- Graph  0.56; connection, integrity, check, line
  §2.4 b40 "Estimated travel time (based on distance and transfer count: approximately 1.5 minutes per kilometer, approximately 5 minutes per transfer)"
      <- ShortestPath  0.54; minut, 1.5, travel, estimat, time, transfer

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.5 b51 0.60, §2.2 b11 0.51, §2.5 b52 0.51, §2.6 b61 0.50, §2.2 b14 0.48, §2.2 b6 0.47, §2.5 b50 0.47, §2.3 b21 0.46
