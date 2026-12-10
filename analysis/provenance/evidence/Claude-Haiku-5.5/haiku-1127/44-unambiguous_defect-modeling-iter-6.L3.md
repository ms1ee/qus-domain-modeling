[Failing test] 6.1  test_fare.py::TestFare::test_fare_boundary_conditions
  message: AssertionError: Near 32km boundary (above): distance 32001 meters fare should be 7 yuan, actually calculated as 8 yuan
[Executed code during this test]
  fare_calculator.Sum_money(distance)
  fare_calculator._validate_distance(distance)
  reads BASIC_FARE_RULES = ( FareRule(0.0, 6000.0, 3), FareRule(6000.0, 12000.0, 4), FareRule(12000.0, 22000.0, 5), FareRule(22000.0, 32000.0, 6), )
  reads EXTENDED_BASE_DISTANCE_METERS = 32000.0
  reads EXTENDED_BASE_FARE_YUAN = 7
  reads EXTENDED_STEP_FARE_YUAN = 1
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b26 "32 kilometers (32000 meters) calculated as 7 yuan (entering extended tier over 32 kilometers)"
      <- Sum_money  0.58; 32000, extend, 32, boundary, yuan, meter
  §2.3 b25 "22 kilometers (22000 meters) calculated as 6 yuan (entering 22-32 kilometers tier)"
      <- Sum_money  0.48; 22000, 32, boundary, yuan, meter, tier
  §2.3 b23 "6 kilometers (6000 meters) calculated as 4 yuan (entering 6-12 kilometers tier)"
      <- Sum_money  0.43; 6000, boundary, yuan, meter, tier, fare
  §2.3 b17 "Basic Tier: short distances of about 6 kilometers (3 yuan)"
      <- Sum_money  0.39; basic, yuan, tier, fare
  §2.3 b24 "12 kilometers (12000 meters) calculated as 5 yuan (entering 12-22 kilometers tier)"
      <- Sum_money  0.39; 12000, boundary, yuan, meter, tier, fare
  §2.3 b19 "Extended Tier: Over 32 kilometers (fares keep increasing gradually with distance)"
      <- Sum_money  0.37; extend, 32, tier, fare, distance
  §2.3 b20 "Provides accurate fare conversion based on the calculated distance:"
      <- Sum_money  0.28; fare, distance
  §2.2 b7 "Base Weight: Actual inter-station distance (unit: meters)"
      <- Sum_money  0.25; base, meter, distance
[Possible conflict] b26 ['32', '32000', '7'] vs b25 ['22', '22000', '32', '6'] (shared: accurate, appropriately, boundary, calculat, case)
[Possible conflict] b26 ['32', '32000', '7'] vs b23 ['12', '4', '6', '6000'] (shared: accurate, appropriately, boundary, calculat, case)
[Possible conflict] b26 ['32', '32000', '7'] vs b17 ['3', '6'] (shared: fare, kilometer, tier, yuan)

[Failing test] 6.2  test_fare.py::TestFare::test_extended_fare_rules
  message: AssertionError: 32-52km range: distance 35000 meters fare should be 7 yuan, actually calculated as 8 yuan
[Executed code during this test]
  fare_calculator.Sum_money(distance)
  fare_calculator._validate_distance(distance)
  reads BASIC_FARE_RULES = ( FareRule(0.0, 6000.0, 3), FareRule(6000.0, 12000.0, 4), FareRule(12000.0, 22000.0, 5), FareRule(22000.0, 32000.0, 6), )
  reads EXTENDED_BASE_DISTANCE_METERS = 32000.0
  reads EXTENDED_BASE_FARE_YUAN = 7
  reads EXTENDED_STEP_FARE_YUAN = 1
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b26 "32 kilometers (32000 meters) calculated as 7 yuan (entering extended tier over 32 kilometers)"
      <- Sum_money  0.58; 32000, extend, 32, boundary, yuan, meter
  §2.3 b25 "22 kilometers (22000 meters) calculated as 6 yuan (entering 22-32 kilometers tier)"
      <- Sum_money  0.48; 22000, 32, boundary, yuan, meter, tier
  §2.3 b23 "6 kilometers (6000 meters) calculated as 4 yuan (entering 6-12 kilometers tier)"
      <- Sum_money  0.43; 6000, boundary, yuan, meter, tier, fare
  §2.3 b17 "Basic Tier: short distances of about 6 kilometers (3 yuan)"
      <- Sum_money  0.39; basic, yuan, tier, fare
  §2.3 b24 "12 kilometers (12000 meters) calculated as 5 yuan (entering 12-22 kilometers tier)"
      <- Sum_money  0.39; 12000, boundary, yuan, meter, tier, fare
  §2.3 b19 "Extended Tier: Over 32 kilometers (fares keep increasing gradually with distance)"
      <- Sum_money  0.37; extend, 32, tier, fare, distance
  §2.3 b20 "Provides accurate fare conversion based on the calculated distance:"
      <- Sum_money  0.28; fare, distance
  §2.2 b7 "Base Weight: Actual inter-station distance (unit: meters)"
      <- Sum_money  0.25; base, meter, distance
[Possible conflict] b26 ['32', '32000', '7'] vs b25 ['22', '22000', '32', '6'] (shared: accurate, appropriately, boundary, calculat, case)
[Possible conflict] b26 ['32', '32000', '7'] vs b23 ['12', '4', '6', '6000'] (shared: accurate, appropriately, boundary, calculat, case)
[Possible conflict] b26 ['32', '32000', '7'] vs b17 ['3', '6'] (shared: fare, kilometer, tier, yuan)

[Failing test] 12.1  test_pathfinding.py::TestPathfinding::test_time_estimation
  message: AssertionError: Estimated time 7.3 minutes should be within reasonable range [2.1, 6.4]
[Executed code during this test]
  fare_calculator.calculate_estimated_time(distance, transfer_count)
  pathfinding.ShortestPath._run()
  pathfinding.ShortestPath._key(cost, transfers)
  data_loader.load_subway_data(path)
  data_loader.validate_subway_data(data)
  fare_calculator._validate_distance(distance)
  reads DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")
  reads AVERAGE_SPEED_METERS_PER_MINUTE = 500.0
  reads BOARDING_MINUTES = 3.0
  reads TRANSFER_MINUTES = 5.0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b51 "`--max_transfers`: Set maximum transfer limit"
      <- PathfindingConfig  0.62; max, maximum, configur, transfer, line
  §2.4 b40 "Estimated travel time (based on distance and transfer count: a reasonable estimate)"
      <- calculate_estimated_time  0.62; estimate, travel, estimat, count, time, transfer
  §2.6 b61 "Station data: station names, numbers, and lines"
      <- Edge  0.60; number, source, name, subway, station, line
  §2.2 b10 "Provides various path query functions:"
      <- PathfindingConfig  0.53; query, path
  §2.5 b52 "`--line_preference`: Set line preference (e.g., "Line 1")"
      <- ShortestPath._run  0.52; preference, line
  §2.2 b6 "Implements Dijkstra's algorithm to calculate the shortest path between stations with the following weight factors:"
      <- ShortestPath  0.52; dijkstra, shortest, algorithm, station, path
  §2.5 b50 "`--mode`: Specify path query mode, supporting `shortest_distance` (shortest distance), `least_transfer` (minimum transfers), `comprehensive` (comprehensive optimal)"
      <- VALID_MODES  0.48; least, mode, comprehensive, shortest, transfer, distance
  §2.2 b11 "Shortest-Distance Path: A short path"
      <- ShortestPath._key  0.44; shortest, query, distance

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.4 b40 0.29, §2.3 b26 0.24, §2.5 b51 0.23, §2.3 b25 0.22, §2.3 b20 0.20, §2.3 b23 0.19, §2.3 b27 0.19, §2.2 b7 0.18
