[Failing test] 2.3  test_pathfinding.py::TestPathfinding::test_shortest_path; test_pathfinding.py::TestPathfinding::test_least_transfer_mode; test_pathfinding.py::TestPathfinding::test_comprehensive_mode
  message: AssertionError: Path Tiananmen East -> Xidan total distance incorrect. Expected: 2142 meters, Actual: 19499 meters
  message: AssertionError: Should be able to find valid path
  message: AssertionError: Should be able to find valid path
[Executed code during this test]
  data_loader.load_subway_data(path)
  pathfinding.ShortestPath._step_cost(edge, transfer)
  models.Edge.__init__(source, dest, distance, line)
  models.Edge.weight()
  models.Graph.__init__()
  models.Graph.add_edge(edge)
  reads COMPREHENSIVE = "comprehensive"
  reads LEAST_TRANSFER = "least_transfer"
  reads LEAST_TRANSFER_WEIGHT = 10 ** 9
  reads LINE_PREFERENCE_PENALTY_METERS = 500
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b51 "`--max_transfers`: Set maximum transfer limit"
      <- PathfindingConfig  0.83; max, maximum, limit, configur, transfer, line
  §2.5 b50 "`--mode`: Specify path query mode, supporting `shortest_distance` (shortest distance), `least_transfer` (minimum transfers), `comprehensive` (comprehensive optimal)"
      <- PathfindingConfig  0.62; least, mode, comprehensive, shortest, configur, query
  §2.6 b61 "Station data: station names, numbers, and lines"
      <- Edge  0.58; source, number, name, subway, station, line
  §2.2 b11 "Shortest-Distance Path: Minimizing the number of stations passed"
      <- ShortestPath  0.53; number, shortest, query, distance, station, path
  §2.6 b60 "Supports comprehensive management of Beijing Subway network data, with data source from `subway_data.json` file, including:"
      <- load_subway_data  0.53; source, file, json, subway
  §2.2 b10 "Provides various path query functions:"
      <- ShortestPath  0.53; query, path
  §2.5 b52 "`--line_preference`: Set line preference (e.g., "Line 1")"
      <- ShortestPath._step_cost  0.52; preference, line
  §2.2 b14 "Supports configuration of maximum transfer limits and line preference settings (configurable via command-line arguments `--max_transfers` and `--line_preference`)"
      <- PathfindingConfig  0.51; max, maximum, limit, configur, transfer, path

[Failing test] 2.4  test_pathfinding.py::TestPathfinding::test_path_preferences; test_pathfinding.py::TestPathfinding::test_max_transfers_limit; test_pathfinding.py::TestPathfinding::test_line_preference
  message: AssertionError: With max_transfers=1, should be able to find a path
  message: AssertionError: After setting preferred line, should be able to find path
[Executed code during this test]
  data_loader.load_subway_data(path)
  pathfinding.ShortestPath._step_cost(edge, transfer)
  models.Edge.__init__(source, dest, distance, line)
  models.Edge.weight()
  models.Graph.__init__()
  models.Graph.add_edge(edge)
  reads COMPREHENSIVE = "comprehensive"
  reads LEAST_TRANSFER = "least_transfer"
  reads LEAST_TRANSFER_WEIGHT = 10 ** 9
  reads LINE_PREFERENCE_PENALTY_METERS = 500
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b51 "`--max_transfers`: Set maximum transfer limit"
      <- PathfindingConfig  0.83; max, maximum, limit, configur, transfer, line
  §2.5 b50 "`--mode`: Specify path query mode, supporting `shortest_distance` (shortest distance), `least_transfer` (minimum transfers), `comprehensive` (comprehensive optimal)"
      <- PathfindingConfig  0.62; least, mode, comprehensive, shortest, configur, query
  §2.6 b61 "Station data: station names, numbers, and lines"
      <- Edge  0.58; source, number, name, subway, station, line
  §2.2 b11 "Shortest-Distance Path: Minimizing the number of stations passed"
      <- ShortestPath  0.53; number, shortest, query, distance, station, path
  §2.6 b60 "Supports comprehensive management of Beijing Subway network data, with data source from `subway_data.json` file, including:"
      <- load_subway_data  0.53; source, file, json, subway
  §2.2 b10 "Provides various path query functions:"
      <- ShortestPath  0.53; query, path
  §2.5 b52 "`--line_preference`: Set line preference (e.g., "Line 1")"
      <- ShortestPath._step_cost  0.52; preference, line
  §2.2 b14 "Supports configuration of maximum transfer limits and line preference settings (configurable via command-line arguments `--max_transfers` and `--line_preference`)"
      <- PathfindingConfig  0.51; max, maximum, limit, configur, transfer, path

[Failing test] 5.2  test_pathfinding.py::TestPathfinding::test_complex_transfer_handling
  message: AssertionError: Should be able to find valid path
[Executed code during this test]
  data_loader.load_subway_data(path)
  pathfinding.ShortestPath._step_cost(edge, transfer)
  models.Edge.__init__(source, dest, distance, line)
  models.Edge.weight()
  models.Graph.__init__()
  models.Graph.add_edge(edge)
  reads COMPREHENSIVE = "comprehensive"
  reads LEAST_TRANSFER = "least_transfer"
  reads LEAST_TRANSFER_WEIGHT = 10 ** 9
  reads LINE_PREFERENCE_PENALTY_METERS = 500
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b51 "`--max_transfers`: Set maximum transfer limit"
      <- PathfindingConfig  0.83; max, maximum, limit, configur, transfer, line
  §2.5 b50 "`--mode`: Specify path query mode, supporting `shortest_distance` (shortest distance), `least_transfer` (minimum transfers), `comprehensive` (comprehensive optimal)"
      <- PathfindingConfig  0.62; least, mode, comprehensive, shortest, configur, query
  §2.6 b61 "Station data: station names, numbers, and lines"
      <- Edge  0.58; source, number, name, subway, station, line
  §2.2 b11 "Shortest-Distance Path: Minimizing the number of stations passed"
      <- ShortestPath  0.53; number, shortest, query, distance, station, path
  §2.6 b60 "Supports comprehensive management of Beijing Subway network data, with data source from `subway_data.json` file, including:"
      <- load_subway_data  0.53; source, file, json, subway
  §2.2 b10 "Provides various path query functions:"
      <- ShortestPath  0.53; query, path
  §2.5 b52 "`--line_preference`: Set line preference (e.g., "Line 1")"
      <- ShortestPath._step_cost  0.52; preference, line
  §2.2 b14 "Supports configuration of maximum transfer limits and line preference settings (configurable via command-line arguments `--max_transfers` and `--line_preference`)"
      <- PathfindingConfig  0.51; max, maximum, limit, configur, transfer, path

[Failing test] 6.1  test_fare.py::TestFare::test_fare_boundary_conditions
  message: AssertionError: 6km boundary: distance 6000 meters fare should be 4 yuan, actually calculated as 3 yuan
[Executed code during this test]
  fare_calculator.Sum_money(distance)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b27 "Support for ceiling rounding support for fractional distances"
      <- Sum_money  0.81; fractional, round, ceil, distanc, fare, distance
  §2.3 b18 "Progressive Tier: 6-12 kilometers (4 yuan), 12-22 kilometers (5 yuan), 22-35 kilometers (6 yuan)"
      <- Sum_money  0.52; 22, 12, yuan, kilometer, tier, subway
  §2.3 b17 "Basic Tier: 0-5 kilometers (3 yuan)"
      <- Sum_money  0.46; yuan, kilometer, tier, subway, fare
  §2.3 b23 "6 kilometers (6000 meters) calculated as 3 yuan (entering 6-12 kilometers tier)"
      <- Sum_money  0.42; 6000, 12, boundary, meter, yuan, kilometer
  §2.3 b24 "12 kilometers (12000 meters) calculated as 4 yuan (entering 12-22 kilometers tier)"
      <- Sum_money  0.37; 22, 12, boundary, meter, yuan, kilometer
  §2.3 b25 "22 kilometers (22000 meters) calculated as 6 yuan (entering 22-32 kilometers tier)"
      <- Sum_money  0.37; 22, 32, boundary, meter, yuan, kilometer
  §2.3 b16 "Implements a fare calculation algorithm based on Beijing Subway fare structure, recognizing the following fare tiers:"
      <- Sum_money  0.33; tier, subway, fare
  §2.3 b19 "Extended Tier: Over 32 kilometers (1 yuan per additional 10 kilometers, e.g., 32-52 kilometers: 7 yuan, 52-72 kilometers: 8 yuan)"
      <- Sum_money  0.31; 32, yuan, kilometer, tier, subway, fare
[Possible conflict] b18 ['12', '22', '35', '4', '5', '6'] vs b17 ['0', '3', '5'] (shared: algorithm, beij, fare, kilometer, recogniz)
[Possible conflict] b18 ['12', '22', '35', '4', '5', '6'] vs b23 ['12', '3', '6', '6000'] (shared: fare, kilometer, tier, yuan)
[Possible conflict] b18 ['12', '22', '35', '4', '5', '6'] vs b24 ['12', '12000', '22', '4'] (shared: fare, kilometer, tier, yuan)

[Failing test] 6.2  test_fare.py::TestFare::test_extended_fare_rules
  message: AssertionError: 52km boundary: distance 52000 meters fare should be 8 yuan, actually calculated as 7 yuan
[Executed code during this test]
  fare_calculator.Sum_money(distance)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b27 "Support for ceiling rounding support for fractional distances"
      <- Sum_money  0.81; fractional, round, ceil, distanc, fare, distance
  §2.3 b18 "Progressive Tier: 6-12 kilometers (4 yuan), 12-22 kilometers (5 yuan), 22-35 kilometers (6 yuan)"
      <- Sum_money  0.52; 22, 12, yuan, kilometer, tier, subway
  §2.3 b17 "Basic Tier: 0-5 kilometers (3 yuan)"
      <- Sum_money  0.46; yuan, kilometer, tier, subway, fare
  §2.3 b23 "6 kilometers (6000 meters) calculated as 3 yuan (entering 6-12 kilometers tier)"
      <- Sum_money  0.42; 6000, 12, boundary, meter, yuan, kilometer
  §2.3 b24 "12 kilometers (12000 meters) calculated as 4 yuan (entering 12-22 kilometers tier)"
      <- Sum_money  0.37; 22, 12, boundary, meter, yuan, kilometer
  §2.3 b25 "22 kilometers (22000 meters) calculated as 6 yuan (entering 22-32 kilometers tier)"
      <- Sum_money  0.37; 22, 32, boundary, meter, yuan, kilometer
  §2.3 b16 "Implements a fare calculation algorithm based on Beijing Subway fare structure, recognizing the following fare tiers:"
      <- Sum_money  0.33; tier, subway, fare
  §2.3 b19 "Extended Tier: Over 32 kilometers (1 yuan per additional 10 kilometers, e.g., 32-52 kilometers: 7 yuan, 52-72 kilometers: 8 yuan)"
      <- Sum_money  0.31; 32, yuan, kilometer, tier, subway, fare
[Possible conflict] b18 ['12', '22', '35', '4', '5', '6'] vs b17 ['0', '3', '5'] (shared: algorithm, beij, fare, kilometer, recogniz)
[Possible conflict] b18 ['12', '22', '35', '4', '5', '6'] vs b23 ['12', '3', '6', '6000'] (shared: fare, kilometer, tier, yuan)
[Possible conflict] b18 ['12', '22', '35', '4', '5', '6'] vs b24 ['12', '12000', '22', '4'] (shared: fare, kilometer, tier, yuan)

[Failing test] 9.1  test_pathfinding.py::TestPathfinding::test_shortest_path
  message: AssertionError: Path Tiananmen East -> Xidan total distance incorrect. Expected: 2142 meters, Actual: 19499 meters
[Executed code during this test]
  data_loader.load_subway_data(path)
  pathfinding.ShortestPath._step_cost(edge, transfer)
  models.Edge.__init__(source, dest, distance, line)
  models.Edge.weight()
  models.Graph.__init__()
  models.Graph.add_edge(edge)
  reads COMPREHENSIVE = "comprehensive"
  reads LEAST_TRANSFER = "least_transfer"
  reads LEAST_TRANSFER_WEIGHT = 10 ** 9
  reads LINE_PREFERENCE_PENALTY_METERS = 500
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b51 "`--max_transfers`: Set maximum transfer limit"
      <- PathfindingConfig  0.83; max, maximum, limit, configur, transfer, line
  §2.5 b50 "`--mode`: Specify path query mode, supporting `shortest_distance` (shortest distance), `least_transfer` (minimum transfers), `comprehensive` (comprehensive optimal)"
      <- PathfindingConfig  0.62; least, mode, comprehensive, shortest, configur, query
  §2.6 b61 "Station data: station names, numbers, and lines"
      <- Edge  0.58; source, number, name, subway, station, line
  §2.2 b11 "Shortest-Distance Path: Minimizing the number of stations passed"
      <- ShortestPath  0.53; number, shortest, query, distance, station, path
  §2.6 b60 "Supports comprehensive management of Beijing Subway network data, with data source from `subway_data.json` file, including:"
      <- load_subway_data  0.53; source, file, json, subway
  §2.2 b10 "Provides various path query functions:"
      <- ShortestPath  0.53; query, path
  §2.5 b52 "`--line_preference`: Set line preference (e.g., "Line 1")"
      <- ShortestPath._step_cost  0.52; preference, line
  §2.2 b14 "Supports configuration of maximum transfer limits and line preference settings (configurable via command-line arguments `--max_transfers` and `--line_preference`)"
      <- PathfindingConfig  0.51; max, maximum, limit, configur, transfer, path

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.5 b51 0.64, §2.5 b52 0.53, §2.2 b11 0.51, §2.6 b61 0.51, §2.2 b14 0.51, §2.5 b50 0.50, §2.2 b6 0.50, §2.2 b10 0.49
