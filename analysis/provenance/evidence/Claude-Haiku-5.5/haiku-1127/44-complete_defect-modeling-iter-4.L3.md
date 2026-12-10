[Failing test] 6.1  test_fare.py::TestFare::test_fare_boundary_conditions
  message: AssertionError: 6km boundary: distance 6000 meters fare should be 4 yuan, actually calculated as 3 yuan
[Executed code during this test]
  fare_calculator.ceil_distance_km(distance)
  fare_calculator.Sum_money(distance)
  reads EXTENSION_BLOCK_KM = 20
  reads EXTENSION_INCREMENT_YUAN = 1
  reads EXTENSION_THRESHOLD_KM = 32
  reads FARE_TIERS: Tuple[FareTier, ...] = ( FareTier(0, 6, 3), FareTier(6, 12, 4), FareTier(12, 22, 5), FareTier(22, 32, 6), )
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b15 "Progressive Tier: 6-12 kilometers (4 yuan), 12-22 kilometers (5 yuan), 22-32 kilometers (6 yuan)"
      <- FARE_TIERS  0.60; 22, progressive, 12, 32, tier, fare
  §2.4 b28 "Total travel distance (converted from meters to kilometers)"
      <- ceil_distance_km  0.46; convert, kilometer, meter, distance
  §2.3 b18 "Support for ceiling rounding support for fractional distances"
      <- ceil_distance_km  0.40; ceil, round, distance
  §2.3 b14 "Implements a fare calculation algorithm based on Beijing Subway fare structure, recognizing the following fare tiers:"
      <- Sum_money  0.36; tier, fare, subway
  §2.4 b23 "Computed fare result (formatted as "Fare: X yuan")"
      <- Sum_money  0.29; yuan, fare
  §2.3 b16 "Provides accurate fare conversion based on the calculated distance:"
      <- Sum_money  0.27; fare, distance
  §2.3 b17 "Distance-to-fare mapping conversion"
      <- Sum_money  0.25; fare, distance
  §2.4 b21 "Total distance summary (displayed in both meters and kilometers, using meters for short distances and kilometers for long distances)"
      <- ceil_distance_km  0.24; kilometer, meter, distance

[Failing test] 6.2  test_fare.py::TestFare::test_extended_fare_rules
  message: AssertionError: 52km boundary: distance 52000 meters fare should be 8 yuan, actually calculated as 7 yuan
[Executed code during this test]
  fare_calculator.ceil_distance_km(distance)
  fare_calculator.Sum_money(distance)
  reads EXTENSION_BLOCK_KM = 20
  reads EXTENSION_INCREMENT_YUAN = 1
  reads EXTENSION_THRESHOLD_KM = 32
  reads FARE_TIERS: Tuple[FareTier, ...] = ( FareTier(0, 6, 3), FareTier(6, 12, 4), FareTier(12, 22, 5), FareTier(22, 32, 6), )
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b15 "Progressive Tier: 6-12 kilometers (4 yuan), 12-22 kilometers (5 yuan), 22-32 kilometers (6 yuan)"
      <- FARE_TIERS  0.60; 22, progressive, 12, 32, tier, fare
  §2.4 b28 "Total travel distance (converted from meters to kilometers)"
      <- ceil_distance_km  0.46; convert, kilometer, meter, distance
  §2.3 b18 "Support for ceiling rounding support for fractional distances"
      <- ceil_distance_km  0.40; ceil, round, distance
  §2.3 b14 "Implements a fare calculation algorithm based on Beijing Subway fare structure, recognizing the following fare tiers:"
      <- Sum_money  0.36; tier, fare, subway
  §2.4 b23 "Computed fare result (formatted as "Fare: X yuan")"
      <- Sum_money  0.29; yuan, fare
  §2.3 b16 "Provides accurate fare conversion based on the calculated distance:"
      <- Sum_money  0.27; fare, distance
  §2.3 b17 "Distance-to-fare mapping conversion"
      <- Sum_money  0.25; fare, distance
  §2.4 b21 "Total distance summary (displayed in both meters and kilometers, using meters for short distances and kilometers for long distances)"
      <- ceil_distance_km  0.24; kilometer, meter, distance

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.3 b18 0.56, §2.3 b15 0.55, §2.3 b16 0.43, §2.3 b14 0.39, §2.4 b28 0.37, §2.4 b23 0.32, §2.5 b49 0.29, §2.4 b21 0.29
