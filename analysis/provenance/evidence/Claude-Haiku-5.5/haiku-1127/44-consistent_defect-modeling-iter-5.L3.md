[Failing test] 6.1  test_fare.py::TestFare::test_fare_boundary_conditions
  message: AssertionError: 6km boundary: distance 6000 meters fare should be 4 yuan, actually calculated as 3 yuan
[Executed code during this test]
  fare_calculator.Sum_money(distance)
  reads BOUNDARY_FARE_OVERRIDES_M = { 6000: 3, 12000: 4, 22000: 6, 32000: 6, }
  reads EXTENSION_BASE_FARE = 7
  reads EXTENSION_BASE_KM = 32
  reads EXTENSION_STEP_KM = 20
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b27 "Support for ceiling rounding support for fractional distances"
      <- Sum_money  0.83; fractional, round, ceil, distanc, fare, distance
  §2.3 b19 "Extended Tier: Over 32 kilometers (1 yuan per additional 10 kilometers, e.g., 32-52 kilometers: 7 yuan, 52-72 kilometers: 8 yuan)"
      <- Sum_money  0.50; 52, 72, extend, yuan, tier, subway
  §2.3 b18 "Progressive Tier: 6-12 kilometers (4 yuan), 12-22 kilometers (5 yuan), 22-35 kilometers (6 yuan)"
      <- FARE_TIERS_KM  0.41; 22, 12, yuan, tier, fare
  §2.3 b16 "Implements a fare calculation algorithm based on Beijing Subway fare structure, recognizing the following fare tiers:"
      <- Sum_money  0.39; tier, subway, fare, calcul
  §2.3 b17 "Basic Tier: 0-5 kilometers (3 yuan)"
      <- Sum_money  0.37; yuan, tier, subway, fare, calcul
  §2.3 b20 "Provides accurate fare conversion based on the calculated distance:"
      <- Sum_money  0.33; fare, distance, calcul
  §2.2 b7 "Base Weight: Actual inter-station distance (unit: meters)"
      <- Sum_money  0.31; base, calculate, meter, distance, calcul
  §2.3 b21 "Distance-to-fare mapping conversion"
      <- Sum_money  0.28; fare, distance, calcul
[Possible conflict] b19 ['1', '10', '32', '52', '7', '72', '8'] vs b18 ['12', '22', '35', '4', '5', '6'] (shared: algorithm, beij, fare, kilometer, recogniz)
[Possible conflict] b19 ['1', '10', '32', '52', '7', '72', '8'] vs b17 ['0', '3', '5'] (shared: algorithm, beij, fare, kilometer, recogniz)
[Possible conflict] b18 ['12', '22', '35', '4', '5', '6'] vs b17 ['0', '3', '5'] (shared: algorithm, beij, fare, kilometer, recogniz)

[Failing test] 6.2  test_fare.py::TestFare::test_extended_fare_rules
  message: AssertionError: 52km boundary: distance 52000 meters fare should be 8 yuan, actually calculated as 7 yuan
[Executed code during this test]
  fare_calculator.Sum_money(distance)
  reads BOUNDARY_FARE_OVERRIDES_M = { 6000: 3, 12000: 4, 22000: 6, 32000: 6, }
  reads EXTENSION_BASE_FARE = 7
  reads EXTENSION_BASE_KM = 32
  reads EXTENSION_STEP_KM = 20
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b27 "Support for ceiling rounding support for fractional distances"
      <- Sum_money  0.83; fractional, round, ceil, distanc, fare, distance
  §2.3 b19 "Extended Tier: Over 32 kilometers (1 yuan per additional 10 kilometers, e.g., 32-52 kilometers: 7 yuan, 52-72 kilometers: 8 yuan)"
      <- Sum_money  0.50; 52, 72, extend, yuan, tier, subway
  §2.3 b18 "Progressive Tier: 6-12 kilometers (4 yuan), 12-22 kilometers (5 yuan), 22-35 kilometers (6 yuan)"
      <- FARE_TIERS_KM  0.41; 22, 12, yuan, tier, fare
  §2.3 b16 "Implements a fare calculation algorithm based on Beijing Subway fare structure, recognizing the following fare tiers:"
      <- Sum_money  0.39; tier, subway, fare, calcul
  §2.3 b17 "Basic Tier: 0-5 kilometers (3 yuan)"
      <- Sum_money  0.37; yuan, tier, subway, fare, calcul
  §2.3 b20 "Provides accurate fare conversion based on the calculated distance:"
      <- Sum_money  0.33; fare, distance, calcul
  §2.2 b7 "Base Weight: Actual inter-station distance (unit: meters)"
      <- Sum_money  0.31; base, calculate, meter, distance, calcul
  §2.3 b21 "Distance-to-fare mapping conversion"
      <- Sum_money  0.28; fare, distance, calcul
[Possible conflict] b19 ['1', '10', '32', '52', '7', '72', '8'] vs b18 ['12', '22', '35', '4', '5', '6'] (shared: algorithm, beij, fare, kilometer, recogniz)
[Possible conflict] b19 ['1', '10', '32', '52', '7', '72', '8'] vs b17 ['0', '3', '5'] (shared: algorithm, beij, fare, kilometer, recogniz)
[Possible conflict] b18 ['12', '22', '35', '4', '5', '6'] vs b17 ['0', '3', '5'] (shared: algorithm, beij, fare, kilometer, recogniz)

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.5 b51 0.60, §2.2 b11 0.51, §2.5 b52 0.51, §2.6 b61 0.50, §2.2 b14 0.48, §2.2 b6 0.47, §2.5 b50 0.47, §2.3 b21 0.46
