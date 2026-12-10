[Failing test] 6.1  test_fare.py::TestFare::test_fare_boundary_conditions
  message: AssertionError: 6km boundary: distance 6000 meters fare should be 4 yuan, actually calculated as 3 yuan
[Executed code during this test]
  fare_calculator.Sum_money(distance)
  reads BASE_MAX_FARE = FARE_TIERS[-1][1]
  reads BASE_MAX_KM = FARE_TIERS[-1][0]
  reads EXTENSION_STEP_FARE = 1
  reads EXTENSION_STEP_KM = 20
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b15 "Progressive Tier: 6-12 kilometers (4 yuan), 12-22 kilometers (5 yuan), 22-32 kilometers (6 yuan)"
      <- FARE_TIERS  0.68; 22, 12, 32, yuan, tier, kilometer
  §2.3 b18 "Support for ceiling rounding support for fractional distances"
      <- Sum_money  0.66; fractional, round, ceil, fare, distance, calcul
  §2.3 b14 "Implements a fare calculation algorithm based on Beijing Subway fare structure, recognizing the following fare tiers:"
      <- Sum_money  0.43; tier, fare, subway, calcul
  §2.3 b16 "Provides accurate fare conversion based on the calculated distance:"
      <- Sum_money  0.32; fare, distance, calcul
  §2.4 b28 "Total travel distance (converted from meters to kilometers)"
      <- Sum_money  0.30; kilometer, meter, distance
  §2.3 b17 "Distance-to-fare mapping conversion"
      <- Sum_money  0.30; fare, distance, calcul
  §2.4 b23 "Computed fare result (formatted as "Fare: X yuan")"
      <- Sum_money  0.29; yuan, fare
  §2.2 b7 "Base Weight: Actual inter-station distance (unit: meters)"
      <- Sum_money  0.29; base, meter, distance, calcul

[Failing test] 6.2  test_fare.py::TestFare::test_extended_fare_rules
  message: AssertionError: 52km boundary: distance 52000 meters fare should be 8 yuan, actually calculated as 7 yuan
[Executed code during this test]
  fare_calculator.Sum_money(distance)
  reads BASE_MAX_FARE = FARE_TIERS[-1][1]
  reads BASE_MAX_KM = FARE_TIERS[-1][0]
  reads EXTENSION_STEP_FARE = 1
  reads EXTENSION_STEP_KM = 20
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b15 "Progressive Tier: 6-12 kilometers (4 yuan), 12-22 kilometers (5 yuan), 22-32 kilometers (6 yuan)"
      <- FARE_TIERS  0.68; 22, 12, 32, yuan, tier, kilometer
  §2.3 b18 "Support for ceiling rounding support for fractional distances"
      <- Sum_money  0.66; fractional, round, ceil, fare, distance, calcul
  §2.3 b14 "Implements a fare calculation algorithm based on Beijing Subway fare structure, recognizing the following fare tiers:"
      <- Sum_money  0.43; tier, fare, subway, calcul
  §2.3 b16 "Provides accurate fare conversion based on the calculated distance:"
      <- Sum_money  0.32; fare, distance, calcul
  §2.4 b28 "Total travel distance (converted from meters to kilometers)"
      <- Sum_money  0.30; kilometer, meter, distance
  §2.3 b17 "Distance-to-fare mapping conversion"
      <- Sum_money  0.30; fare, distance, calcul
  §2.4 b23 "Computed fare result (formatted as "Fare: X yuan")"
      <- Sum_money  0.29; yuan, fare
  §2.2 b7 "Base Weight: Actual inter-station distance (unit: meters)"
      <- Sum_money  0.29; base, meter, distance, calcul

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.3 b18 0.60, §2.3 b15 0.59, §2.3 b16 0.40, §2.4 b23 0.34, §2.3 b14 0.32, §2.4 b28 0.29, §2.3 b17 0.27, §2.4 b21 0.23
