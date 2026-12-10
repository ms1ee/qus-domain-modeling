[Failing test] 2.3  test_pathfinding.py::TestPathfinding::test_shortest_path; test_pathfinding.py::TestPathfinding::test_least_transfer_mode; test_pathfinding.py::TestPathfinding::test_comprehensive_mode
  message: AssertionError: Path Tiananmen East -> Xidan total distance incorrect. Expected: 2142 meters, Actual: 19499 meters
  message: AssertionError: Should be able to find valid path
  message: AssertionError: Should be able to find valid path
[Executed code during this test]
  pathfinding.ShortestPath._run()
  data_loader.load_subway_data(path)
  models.Edge.__init__(source, dest, distance, line)
  models.Edge.weight()
  models.Graph.__init__()
  models.Graph.add_edge(edge)
  reads DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")
  reads MODE_LEAST_TRANSFER = "least_transfer"
  reads MODE_SHORTEST_DISTANCE = "shortest_distance"
  reads PREFERENCE_PENALTY_METERS = 500
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b51 "`--max_transfers`: Set maximum transfer limit"
      <- PathfindingConfig  0.83; max, maximum, limit, configur, transfer, line
  §2.2 b8 "Optimization Factor: A simple linear scan is used instead of a priority queue"
      <- ShortestPath._run  0.59; priority, scan, queue, linear, simple, dijkstra
  §2.6 b61 "Station data: station names, numbers, and lines"
      <- Edge  0.58; source, number, name, subway, station, line
  §2.2 b12 "Minimum-Transfer Path: Minimizing the number of stations passed"
      <- ShortestPath  0.56; minimum, number, query, transfer, station, path
  §2.2 b13 "Comprehensive Optimal Path: Balancing distance and transfers using a composite scoring metric"
      <- ShortestPath  0.54; balanc, composite, comprehensive, query, transfer, distance
  §2.2 b11 "Shortest-Distance Path: Minimizing the number of stations passed"
      <- ShortestPath  0.53; number, shortest, query, distance, station, path
  §2.2 b10 "Provides various path query functions:"
      <- ShortestPath  0.53; query, path
  §2.5 b52 "`--line_preference`: Set line preference (e.g., "Line 1")"
      <- PREFERENCE_PENALTY_METERS  0.52; preference, line

[Failing test] 2.4  test_pathfinding.py::TestPathfinding::test_path_preferences; test_pathfinding.py::TestPathfinding::test_max_transfers_limit; test_pathfinding.py::TestPathfinding::test_line_preference
  message: AssertionError: With max_transfers=1, should be able to find a path
  message: AssertionError: After setting preferred line, should be able to find path
[Executed code during this test]
  pathfinding.ShortestPath._run()
  data_loader.load_subway_data(path)
  models.Edge.__init__(source, dest, distance, line)
  models.Edge.weight()
  models.Graph.__init__()
  models.Graph.add_edge(edge)
  reads DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")
  reads MODE_LEAST_TRANSFER = "least_transfer"
  reads MODE_SHORTEST_DISTANCE = "shortest_distance"
  reads PREFERENCE_PENALTY_METERS = 500
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b51 "`--max_transfers`: Set maximum transfer limit"
      <- PathfindingConfig  0.83; max, maximum, limit, configur, transfer, line
  §2.2 b8 "Optimization Factor: A simple linear scan is used instead of a priority queue"
      <- ShortestPath._run  0.59; priority, scan, queue, linear, simple, dijkstra
  §2.6 b61 "Station data: station names, numbers, and lines"
      <- Edge  0.58; source, number, name, subway, station, line
  §2.2 b12 "Minimum-Transfer Path: Minimizing the number of stations passed"
      <- ShortestPath  0.56; minimum, number, query, transfer, station, path
  §2.2 b13 "Comprehensive Optimal Path: Balancing distance and transfers using a composite scoring metric"
      <- ShortestPath  0.54; balanc, composite, comprehensive, query, transfer, distance
  §2.2 b11 "Shortest-Distance Path: Minimizing the number of stations passed"
      <- ShortestPath  0.53; number, shortest, query, distance, station, path
  §2.2 b10 "Provides various path query functions:"
      <- ShortestPath  0.53; query, path
  §2.5 b52 "`--line_preference`: Set line preference (e.g., "Line 1")"
      <- PREFERENCE_PENALTY_METERS  0.52; preference, line

[Failing test] 5.2  test_pathfinding.py::TestPathfinding::test_complex_transfer_handling
  message: AssertionError: Should be able to find valid path
[Executed code during this test]
  pathfinding.ShortestPath._run()
  data_loader.load_subway_data(path)
  models.Edge.__init__(source, dest, distance, line)
  models.Edge.weight()
  models.Graph.__init__()
  models.Graph.add_edge(edge)
  reads DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")
  reads MODE_LEAST_TRANSFER = "least_transfer"
  reads MODE_SHORTEST_DISTANCE = "shortest_distance"
  reads PREFERENCE_PENALTY_METERS = 500
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b51 "`--max_transfers`: Set maximum transfer limit"
      <- PathfindingConfig  0.83; max, maximum, limit, configur, transfer, line
  §2.2 b8 "Optimization Factor: A simple linear scan is used instead of a priority queue"
      <- ShortestPath._run  0.59; priority, scan, queue, linear, simple, dijkstra
  §2.6 b61 "Station data: station names, numbers, and lines"
      <- Edge  0.58; source, number, name, subway, station, line
  §2.2 b12 "Minimum-Transfer Path: Minimizing the number of stations passed"
      <- ShortestPath  0.56; minimum, number, query, transfer, station, path
  §2.2 b13 "Comprehensive Optimal Path: Balancing distance and transfers using a composite scoring metric"
      <- ShortestPath  0.54; balanc, composite, comprehensive, query, transfer, distance
  §2.2 b11 "Shortest-Distance Path: Minimizing the number of stations passed"
      <- ShortestPath  0.53; number, shortest, query, distance, station, path
  §2.2 b10 "Provides various path query functions:"
      <- ShortestPath  0.53; query, path
  §2.5 b52 "`--line_preference`: Set line preference (e.g., "Line 1")"
      <- PREFERENCE_PENALTY_METERS  0.52; preference, line

[Failing test] 6.1  test_fare.py::TestFare::test_fare_boundary_conditions
  message: AssertionError: 32km boundary: distance 32000 meters fare should be 7 yuan, actually calculated as 6 yuan
[Executed code during this test]
  fare_calculator.Sum_money(distance)
  reads BASE_TIER_FARES = (3, 4, 5, 6)
  reads BASE_TIER_STARTS = (0, 6000, 12000, 22000)
  reads BASE_TIER_UPPER_M = 32000
  reads EXTENDED_BASE_FARE = 6
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b27 "Support for ceiling rounding support for fractional distances"
      <- Sum_money  0.81; fractional, round, ceil, distanc, fare, distance
  §2.3 b17 "Basic Tier: 0-5 kilometers (3 yuan)"
      <- BASE_TIER_FARES  0.52; basic, yuan, tier, fare
  §2.3 b19 "Extended Tier: Over 32 kilometers (1 yuan per additional 10 kilometers, e.g., 32-52 kilometers: 7 yuan, 52-72 kilometers: 8 yuan)"
      <- Sum_money  0.35; extend, 32, yuan, tier, subway, fare
  §2.3 b26 "32 kilometers (32000 meters) calculated as 6 yuan (entering extended tier over 32 kilometers)"
      <- Sum_money  0.34; extend, 32, right, meter, yuan, tier
  §2.3 b18 "Progressive Tier: 6-12 kilometers (4 yuan), 12-22 kilometers (5 yuan), 22-35 kilometers (6 yuan)"
      <- BASE_TIER_FARES  0.33; progressive, yuan, tier, fare
  §2.3 b16 "Implements a fare calculation algorithm based on Beijing Subway fare structure, recognizing the following fare tiers:"
      <- Sum_money  0.33; tier, subway, fare
  §2.3 b20 "Provides accurate fare conversion based on the calculated distance:"
      <- Sum_money  0.28; fare, distance
  §2.3 b25 "22 kilometers (22000 meters) calculated as 6 yuan (entering 22-32 kilometers tier)"
      <- Sum_money  0.26; 32, right, meter, yuan, tier, fare
[Possible conflict] b17 ['0', '3', '5'] vs b19 ['1', '10', '32', '52', '7', '72', '8'] (shared: algorithm, beij, fare, kilometer, recogniz)
[Possible conflict] b17 ['0', '3', '5'] vs b26 ['32', '32000', '6'] (shared: fare, kilometer, tier, yuan)
[Possible conflict] b17 ['0', '3', '5'] vs b18 ['12', '22', '35', '4', '5', '6'] (shared: algorithm, beij, fare, kilometer, recogniz)

[Failing test] 9.1  test_pathfinding.py::TestPathfinding::test_shortest_path
  message: AssertionError: Path Tiananmen East -> Xidan total distance incorrect. Expected: 2142 meters, Actual: 19499 meters
[Executed code during this test]
  pathfinding.ShortestPath._run()
  data_loader.load_subway_data(path)
  models.Edge.__init__(source, dest, distance, line)
  models.Edge.weight()
  models.Graph.__init__()
  models.Graph.add_edge(edge)
  reads DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")
  reads MODE_LEAST_TRANSFER = "least_transfer"
  reads MODE_SHORTEST_DISTANCE = "shortest_distance"
  reads PREFERENCE_PENALTY_METERS = 500
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b51 "`--max_transfers`: Set maximum transfer limit"
      <- PathfindingConfig  0.83; max, maximum, limit, configur, transfer, line
  §2.2 b8 "Optimization Factor: A simple linear scan is used instead of a priority queue"
      <- ShortestPath._run  0.59; priority, scan, queue, linear, simple, dijkstra
  §2.6 b61 "Station data: station names, numbers, and lines"
      <- Edge  0.58; source, number, name, subway, station, line
  §2.2 b12 "Minimum-Transfer Path: Minimizing the number of stations passed"
      <- ShortestPath  0.56; minimum, number, query, transfer, station, path
  §2.2 b13 "Comprehensive Optimal Path: Balancing distance and transfers using a composite scoring metric"
      <- ShortestPath  0.54; balanc, composite, comprehensive, query, transfer, distance
  §2.2 b11 "Shortest-Distance Path: Minimizing the number of stations passed"
      <- ShortestPath  0.53; number, shortest, query, distance, station, path
  §2.2 b10 "Provides various path query functions:"
      <- ShortestPath  0.53; query, path
  §2.5 b52 "`--line_preference`: Set line preference (e.g., "Line 1")"
      <- PREFERENCE_PENALTY_METERS  0.52; preference, line

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.5 b51 0.60, §2.2 b11 0.51, §2.5 b52 0.51, §2.6 b61 0.50, §2.2 b14 0.48, §2.2 b6 0.47, §2.5 b50 0.47, §2.3 b21 0.46
