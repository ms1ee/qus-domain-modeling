[Failing test] 2.3  test_pathfinding.py::TestPathfinding::test_shortest_path; test_pathfinding.py::TestPathfinding::test_least_transfer_mode; test_pathfinding.py::TestPathfinding::test_comprehensive_mode
  message: AssertionError: In comprehensive optimization mode, transfer count should not exceed 2, actual: 4
[Executed code during this test]
  data_loader.load_subway_data(path)
  models.Edge.__init__(source, dest, distance, line)
  models.Edge.other(vertex)
  models.Edge.weight()
  models.Graph.__init__()
  models.Graph.add_edge(edge)
  reads DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")
  reads MODE_COMPREHENSIVE = "comprehensive"
  reads MODE_LEAST_TRANSFER = "least_transfer"
  reads MODE_SHORTEST_DISTANCE = "shortest_distance"
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b41 "`--max_transfers`: Set maximum transfer limit"
      <- PathfindingConfig  0.84; max, maximum, limit, configur, transfer, line
  §2.6 b50 "Supports comprehensive management of Beijing Subway network data, with data source from `subway_data.json` file, including:"
      <- load_subway_data  0.64; source, file, json, network, subway
  §2.6 b51 "Station data: station names, numbers, and lines"
      <- Edge  0.60; number, source, name, subway, station, line
  §2.2 b5 "Integrates Beijing Subway network data (loaded from `subway_data.json` file, including station names, connectivity, distances, etc.)"
      <- load_subway_data  0.54; load, file, json, name, network, subway
  §2.6 b53 "Line data: line names, station sequences, and transfer information"
      <- load_subway_data  0.53; source, file, json, name, network, subway
  §2.5 b42 "`--line_preference`: Set line preference (e.g., "Line 1")"
      <- PREFERENCE_PENALTY_M  0.53; preference, line
  §2.2 b11 "Shortest-Distance Path: Minimizing total travel distance"
      <- ShortestPath  0.52; travel, query, shortest, distance, path
  §2.2 b12 "Supports configuration of maximum transfer limits and line preference settings (configurable via command-line arguments `--max_transfers` and `--line_preference`)"
      <- PathfindingConfig  0.51; max, maximum, limit, configur, transfer, path

[Failing test] 6.1  test_fare.py::TestFare::test_fare_boundary_conditions
  message: AssertionError: 6km boundary: distance 6000 meters fare should be 4 yuan, actually calculated as 3 yuan
[Executed code during this test]
  fare_calculator.Sum_money(distance)
  fare_calculator._ceil_distance(distance)
  reads EXTENSION_START_M = 32000
  reads EXTENSION_STEP_M = 20000
  reads EXTENSION_STEP_YUAN = 1
  reads FARE_TIERS = ( (6000, 3), # 0-6 km: 3 yuan (12000, 4), # 6-12 km: 4 yuan (22000, 5), # 12-22 km: 5 yuan (32000, 6), # 22-32 km: 6 yuan )
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b18 "Support for ceiling rounding support for fractional distances"
      <- Sum_money  0.76; fractional, round, ceil, distanc, fare, distance
  §2.3 b15 "Progressive Tier: 6-12 kilometers (4 yuan), 12-22 kilometers (5 yuan), 22-32 kilometers (6 yuan)"
      <- Sum_money  0.61; 22, 12, 32, yuan, tier, fare
  §2.3 b14 "Implements a fare calculation algorithm based on Beijing Subway fare structure, recognizing the following fare tiers:"
      <- Sum_money  0.36; tier, fare, subway
  §2.4 b23 "Computed fare result (formatted as "Fare: X yuan")"
      <- Sum_money  0.29; yuan, fare
  §2.3 b16 "Provides accurate fare conversion based on the calculated distance:"
      <- Sum_money  0.27; fare, distance
  §2.6 b51 "Station data: station names, numbers, and lines"
      <- Sum_money  0.27; number, subway
  §2.3 b17 "Distance-to-fare mapping conversion"
      <- Sum_money  0.25; fare, distance
  §2.4 b21 "Total distance summary (displayed in both meters and kilometers, using meters for short distances and kilometers for long distances)"
      <- Sum_money  0.23; meter, distanc, distance

[Failing test] 6.2  test_fare.py::TestFare::test_extended_fare_rules
  message: AssertionError: 52km boundary: distance 52000 meters fare should be 8 yuan, actually calculated as 7 yuan
[Executed code during this test]
  fare_calculator.Sum_money(distance)
  fare_calculator._ceil_distance(distance)
  reads EXTENSION_START_M = 32000
  reads EXTENSION_STEP_M = 20000
  reads EXTENSION_STEP_YUAN = 1
  reads FARE_TIERS = ( (6000, 3), # 0-6 km: 3 yuan (12000, 4), # 6-12 km: 4 yuan (22000, 5), # 12-22 km: 5 yuan (32000, 6), # 22-32 km: 6 yuan )
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b18 "Support for ceiling rounding support for fractional distances"
      <- Sum_money  0.76; fractional, round, ceil, distanc, fare, distance
  §2.3 b15 "Progressive Tier: 6-12 kilometers (4 yuan), 12-22 kilometers (5 yuan), 22-32 kilometers (6 yuan)"
      <- Sum_money  0.61; 22, 12, 32, yuan, tier, fare
  §2.3 b14 "Implements a fare calculation algorithm based on Beijing Subway fare structure, recognizing the following fare tiers:"
      <- Sum_money  0.36; tier, fare, subway
  §2.4 b23 "Computed fare result (formatted as "Fare: X yuan")"
      <- Sum_money  0.29; yuan, fare
  §2.3 b16 "Provides accurate fare conversion based on the calculated distance:"
      <- Sum_money  0.27; fare, distance
  §2.6 b51 "Station data: station names, numbers, and lines"
      <- Sum_money  0.27; number, subway
  §2.3 b17 "Distance-to-fare mapping conversion"
      <- Sum_money  0.25; fare, distance
  §2.4 b21 "Total distance summary (displayed in both meters and kilometers, using meters for short distances and kilometers for long distances)"
      <- Sum_money  0.23; meter, distanc, distance

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.3 b18 0.60, §2.3 b15 0.59, §2.3 b16 0.40, §2.4 b23 0.34, §2.3 b14 0.32, §2.4 b28 0.29, §2.3 b17 0.27, §2.4 b21 0.23
