[Failing test] 6.1  test_fare.py::TestFare::test_fare_boundary_conditions
  message: AssertionError: Near 32km boundary (above): distance 32001 meters fare should be 7 yuan, actually calculated as 8 yuan
[Executed code during this test]
  fare_calculator.Sum_money(distance)
  fare_calculator._validate_distance(distance)
  reads BASIC_FARES = (3, 4, 5, 6, 7)
  reads BASIC_FARE_THRESHOLDS_M = (6000, 12000, 22000, 32000)
  reads EXTENSION_START_M = 32000
  reads EXTENSION_STEP_FARE = 1
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b24 "12 kilometers (12000 meters) calculated as 5 yuan (entering 12-22 kilometers tier)"
      <- BASIC_FARE_THRESHOLDS_M  0.46; 12000, 22, 12, meter, tier, fare
  §2.3 b25 "22 kilometers (22000 meters) calculated as 6 yuan (entering 22-32 kilometers tier)"
      <- BASIC_FARE_THRESHOLDS_M  0.46; 22000, 22, 32, meter, tier, fare
  §2.3 b23 "6 kilometers (6000 meters) calculated as 4 yuan (entering 6-12 kilometers tier)"
      <- Sum_money  0.43; 6000, boundary, yuan, meter, tier, fare
  §2.3 b17 "Basic Tier: short distances of about 6 kilometers (3 yuan)"
      <- Sum_money  0.42; basic, yuan, tier, subway, fare
  §2.3 b26 "32 kilometers (32000 meters) calculated as 7 yuan (entering extended tier over 32 kilometers)"
      <- BASIC_FARE_THRESHOLDS_M  0.36; 32000, 32, meter, tier, fare
  §2.3 b16 "Implements a fare calculation algorithm based on Beijing Subway fare structure, recognizing the following fare tiers:"
      <- Sum_money  0.33; tier, subway, fare
  §2.3 b20 "Provides accurate fare conversion based on the calculated distance:"
      <- _validate_distance  0.28; fare, distance
  §2.3 b18 "Progressive Tier: medium distances (4 to 6 yuan, increasing with distance)"
      <- Sum_money  0.28; yuan, tier, subway, fare, distance
[Possible conflict] b24 ['12', '12000', '22', '5'] vs b25 ['22', '22000', '32', '6'] (shared: accurate, appropriately, boundary, calculat, case)
[Possible conflict] b24 ['12', '12000', '22', '5'] vs b23 ['12', '4', '6', '6000'] (shared: accurate, appropriately, boundary, calculat, case)
[Possible conflict] b24 ['12', '12000', '22', '5'] vs b17 ['3', '6'] (shared: fare, kilometer, tier, yuan)

[Failing test] 6.2  test_fare.py::TestFare::test_extended_fare_rules
  message: AssertionError: 32-52km range: distance 35000 meters fare should be 7 yuan, actually calculated as 8 yuan
[Executed code during this test]
  fare_calculator.Sum_money(distance)
  fare_calculator._validate_distance(distance)
  reads BASIC_FARES = (3, 4, 5, 6, 7)
  reads BASIC_FARE_THRESHOLDS_M = (6000, 12000, 22000, 32000)
  reads EXTENSION_START_M = 32000
  reads EXTENSION_STEP_FARE = 1
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b24 "12 kilometers (12000 meters) calculated as 5 yuan (entering 12-22 kilometers tier)"
      <- BASIC_FARE_THRESHOLDS_M  0.46; 12000, 22, 12, meter, tier, fare
  §2.3 b25 "22 kilometers (22000 meters) calculated as 6 yuan (entering 22-32 kilometers tier)"
      <- BASIC_FARE_THRESHOLDS_M  0.46; 22000, 22, 32, meter, tier, fare
  §2.3 b23 "6 kilometers (6000 meters) calculated as 4 yuan (entering 6-12 kilometers tier)"
      <- Sum_money  0.43; 6000, boundary, yuan, meter, tier, fare
  §2.3 b17 "Basic Tier: short distances of about 6 kilometers (3 yuan)"
      <- Sum_money  0.42; basic, yuan, tier, subway, fare
  §2.3 b26 "32 kilometers (32000 meters) calculated as 7 yuan (entering extended tier over 32 kilometers)"
      <- BASIC_FARE_THRESHOLDS_M  0.36; 32000, 32, meter, tier, fare
  §2.3 b16 "Implements a fare calculation algorithm based on Beijing Subway fare structure, recognizing the following fare tiers:"
      <- Sum_money  0.33; tier, subway, fare
  §2.3 b20 "Provides accurate fare conversion based on the calculated distance:"
      <- _validate_distance  0.28; fare, distance
  §2.3 b18 "Progressive Tier: medium distances (4 to 6 yuan, increasing with distance)"
      <- Sum_money  0.28; yuan, tier, subway, fare, distance
[Possible conflict] b24 ['12', '12000', '22', '5'] vs b25 ['22', '22000', '32', '6'] (shared: accurate, appropriately, boundary, calculat, case)
[Possible conflict] b24 ['12', '12000', '22', '5'] vs b23 ['12', '4', '6', '6000'] (shared: accurate, appropriately, boundary, calculat, case)
[Possible conflict] b24 ['12', '12000', '22', '5'] vs b17 ['3', '6'] (shared: fare, kilometer, tier, yuan)

[Failing test] 12.1  test_pathfinding.py::TestPathfinding::test_time_estimation
  message: AssertionError: Estimated time 6.7 minutes should be within reasonable range [2.1, 6.4]
[Executed code during this test]
  fare_calculator.calculate_estimated_time(distance, transfer_count)
  pathfinding.ShortestPath._step_cost(distance, is_transfer, line)
  pathfinding.ShortestPath._run()
  data_loader.load_subway_data(path)
  fare_calculator._validate_distance(distance)
  models.Edge.__init__(source, dest, distance, line)
  reads DATA_FILE_PATH = os.path.join(_THIS_DIR, "subway_data.json")
  reads BOARDING_MINUTES = 3.0
  reads TRAIN_SPEED_KMH = 35.0
  reads TRANSFER_MINUTES = 5.0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b51 "`--max_transfers`: Set maximum transfer limit"
      <- PathfindingConfig  0.83; max, maximum, limit, configur, transfer, line
  §2.4 b40 "Estimated travel time (based on distance and transfer count: a reasonable estimate)"
      <- calculate_estimated_time  0.62; estimate, travel, estimat, count, time, transfer
  §2.6 b61 "Station data: station names, numbers, and lines"
      <- Edge  0.60; number, source, name, subway, station, line
  §2.2 b11 "Shortest-Distance Path: A short path"
      <- ShortestPath  0.53; shortest, query, distance, path
  §2.2 b10 "Provides various path query functions:"
      <- ShortestPath  0.53; query, path
  §2.5 b52 "`--line_preference`: Set line preference (e.g., "Line 1")"
      <- ShortestPath._step_cost  0.52; preference, line
  §2.2 b8 "Optimization Factor: Time complexity optimization via priority queue implementation"
      <- ShortestPath._run  0.52; priority, queue, complexity, dijkstra, algorithm, station
  §2.2 b14 "Supports configuration of maximum transfer limits and line preference settings (configurable via command-line arguments `--max_transfers` and `--line_preference`)"
      <- PathfindingConfig  0.51; max, maximum, limit, configur, transfer, path

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.4 b40 0.20, §2.6 b61 0.17, §2.5 b42 0.17, §2.5 b51 0.17, §2.5 b52 0.16, §2.4 b32 0.16, §2.2 b6 0.15, §2.2 b8 0.15
