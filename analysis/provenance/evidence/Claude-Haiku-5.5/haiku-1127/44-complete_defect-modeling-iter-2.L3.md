[Failing test] 6.1  test_fare.py::TestFare::test_fare_boundary_conditions
  message: AssertionError: 6km boundary: distance 6000 meters fare should be 4 yuan, actually calculated as 3 yuan
[Executed code during this test]
  fare_calculator.ceil_kilometers(distance)
  fare_calculator.Sum_money(distance)
  fare_calculator._validate_distance(distance)
  reads EXTENSION_START_KM = 32.0
  reads EXTENSION_STEP_FARE = 1
  reads EXTENSION_STEP_KM = 20.0
  reads FARE_TIERS = ( FareTier(0.0, 6.0, 3), FareTier(6.0, 12.0, 4), FareTier(12.0, 22.0, 5), FareTier(22.0, 32.0, 6), )
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b18 "Support for ceiling rounding support for fractional distances"
      <- ceil_kilometers  0.45; ceil, round, fare, distance
  §2.3 b14 "Implements a fare calculation algorithm based on Beijing Subway fare structure, recognizing the following fare tiers:"
      <- Sum_money  0.36; tier, fare, subway
  §2.3 b15 "Progressive Tier: 6-12 kilometers (4 yuan), 12-22 kilometers (5 yuan), 22-32 kilometers (6 yuan)"
      <- Sum_money  0.35; yuan, tier, kilometer, fare, subway
  §2.4 b28 "Total travel distance (converted from meters to kilometers)"
      <- ceil_kilometers  0.30; kilometer, meter, distance
  §2.4 b23 "Computed fare result (formatted as "Fare: X yuan")"
      <- Sum_money  0.29; yuan, fare
  §2.3 b16 "Provides accurate fare conversion based on the calculated distance:"
      <- ceil_kilometers  0.27; fare, distance
  §2.6 b51 "Station data: station names, numbers, and lines"
      <- Sum_money  0.27; number, subway
  §2.3 b17 "Distance-to-fare mapping conversion"
      <- ceil_kilometers  0.25; fare, distance

[Failing test] 6.2  test_fare.py::TestFare::test_extended_fare_rules
  message: AssertionError: 52km boundary: distance 52000 meters fare should be 8 yuan, actually calculated as 7 yuan
[Executed code during this test]
  fare_calculator.ceil_kilometers(distance)
  fare_calculator.Sum_money(distance)
  fare_calculator._validate_distance(distance)
  reads EXTENSION_START_KM = 32.0
  reads EXTENSION_STEP_FARE = 1
  reads EXTENSION_STEP_KM = 20.0
  reads FARE_TIERS = ( FareTier(0.0, 6.0, 3), FareTier(6.0, 12.0, 4), FareTier(12.0, 22.0, 5), FareTier(22.0, 32.0, 6), )
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b18 "Support for ceiling rounding support for fractional distances"
      <- ceil_kilometers  0.45; ceil, round, fare, distance
  §2.3 b14 "Implements a fare calculation algorithm based on Beijing Subway fare structure, recognizing the following fare tiers:"
      <- Sum_money  0.36; tier, fare, subway
  §2.3 b15 "Progressive Tier: 6-12 kilometers (4 yuan), 12-22 kilometers (5 yuan), 22-32 kilometers (6 yuan)"
      <- Sum_money  0.35; yuan, tier, kilometer, fare, subway
  §2.4 b28 "Total travel distance (converted from meters to kilometers)"
      <- ceil_kilometers  0.30; kilometer, meter, distance
  §2.4 b23 "Computed fare result (formatted as "Fare: X yuan")"
      <- Sum_money  0.29; yuan, fare
  §2.3 b16 "Provides accurate fare conversion based on the calculated distance:"
      <- ceil_kilometers  0.27; fare, distance
  §2.6 b51 "Station data: station names, numbers, and lines"
      <- Sum_money  0.27; number, subway
  §2.3 b17 "Distance-to-fare mapping conversion"
      <- ceil_kilometers  0.25; fare, distance

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.3 b18 0.56, §2.3 b15 0.55, §2.3 b16 0.43, §2.3 b14 0.39, §2.4 b28 0.37, §2.4 b23 0.32, §2.5 b49 0.29, §2.4 b21 0.29
