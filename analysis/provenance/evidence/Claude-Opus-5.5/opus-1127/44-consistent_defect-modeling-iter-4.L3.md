[Failing test] 6.1  test_fare.py::TestFare::test_fare_boundary_conditions
  message: AssertionError: 6km boundary: distance 6000 meters fare should be 4 yuan, actually calculated as 3 yuan
[Executed code during this test]
  fare_calculator.Sum_money(distance)
  reads EXTENDED_BASE_FARE = 6
  reads EXTENDED_BASE_KM = 32
  reads EXTENDED_INCREMENT_FARE = 1
  reads EXTENDED_INCREMENT_KM = 20
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b18 "Progressive Tier: 6-12 kilometers (4 yuan), 12-22 kilometers (5 yuan), 22-35 kilometers (6 yuan)"
      <- FARE_TIERS  0.41; 22, 12, yuan, tier, fare
  §2.3 b17 "Basic Tier: 0-5 kilometers (3 yuan)"
      <- Sum_money  0.29; yuan, tier, fare
  §2.3 b20 "Provides accurate fare conversion based on the calculated distance:"
      <- Sum_money  0.28; fare, distance
  §2.3 b27 "Support for ceiling rounding support for fractional distances"
      <- Sum_money  0.27; ceil, fare, distance
  §2.2 b7 "Base Weight: Actual inter-station distance (unit: meters)"
      <- Sum_money  0.25; base, meter, distance
  §2.3 b26 "32 kilometers (32000 meters) calculated as 6 yuan (entering extended tier over 32 kilometers)"
      <- Sum_money  0.24; extend, meter, yuan, tier, fare, distance
  §2.3 b24 "12 kilometers (12000 meters) calculated as 4 yuan (entering 12-22 kilometers tier)"
      <- FARE_TIERS  0.24; 22, 12, yuan, tier, fare
  §2.3 b25 "22 kilometers (22000 meters) calculated as 6 yuan (entering 22-32 kilometers tier)"
      <- FARE_TIERS  0.24; 22, 32, yuan, tier, fare
[Possible conflict] b18 ['12', '22', '35', '4', '5', '6'] vs b17 ['0', '3', '5'] (shared: algorithm, beij, fare, kilometer, recogniz)
[Possible conflict] b18 ['12', '22', '35', '4', '5', '6'] vs b26 ['32', '32000', '6'] (shared: fare, kilometer, tier, yuan)
[Possible conflict] b18 ['12', '22', '35', '4', '5', '6'] vs b24 ['12', '12000', '22', '4'] (shared: fare, kilometer, tier, yuan)

[Failing test] 6.2  test_fare.py::TestFare::test_extended_fare_rules
  message: AssertionError: 52km boundary: distance 52000 meters fare should be 8 yuan, actually calculated as 7 yuan
[Executed code during this test]
  fare_calculator.Sum_money(distance)
  reads EXTENDED_BASE_FARE = 6
  reads EXTENDED_BASE_KM = 32
  reads EXTENDED_INCREMENT_FARE = 1
  reads EXTENDED_INCREMENT_KM = 20
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b18 "Progressive Tier: 6-12 kilometers (4 yuan), 12-22 kilometers (5 yuan), 22-35 kilometers (6 yuan)"
      <- FARE_TIERS  0.41; 22, 12, yuan, tier, fare
  §2.3 b17 "Basic Tier: 0-5 kilometers (3 yuan)"
      <- Sum_money  0.29; yuan, tier, fare
  §2.3 b20 "Provides accurate fare conversion based on the calculated distance:"
      <- Sum_money  0.28; fare, distance
  §2.3 b27 "Support for ceiling rounding support for fractional distances"
      <- Sum_money  0.27; ceil, fare, distance
  §2.2 b7 "Base Weight: Actual inter-station distance (unit: meters)"
      <- Sum_money  0.25; base, meter, distance
  §2.3 b26 "32 kilometers (32000 meters) calculated as 6 yuan (entering extended tier over 32 kilometers)"
      <- Sum_money  0.24; extend, meter, yuan, tier, fare, distance
  §2.3 b24 "12 kilometers (12000 meters) calculated as 4 yuan (entering 12-22 kilometers tier)"
      <- FARE_TIERS  0.24; 22, 12, yuan, tier, fare
  §2.3 b25 "22 kilometers (22000 meters) calculated as 6 yuan (entering 22-32 kilometers tier)"
      <- FARE_TIERS  0.24; 22, 32, yuan, tier, fare
[Possible conflict] b18 ['12', '22', '35', '4', '5', '6'] vs b17 ['0', '3', '5'] (shared: algorithm, beij, fare, kilometer, recogniz)
[Possible conflict] b18 ['12', '22', '35', '4', '5', '6'] vs b26 ['32', '32000', '6'] (shared: fare, kilometer, tier, yuan)
[Possible conflict] b18 ['12', '22', '35', '4', '5', '6'] vs b24 ['12', '12000', '22', '4'] (shared: fare, kilometer, tier, yuan)

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.1 b2 0.43, §2.2 b10 0.40, §2.5 b50 0.38, §2.4 b32 0.37, §2.6 b61 0.37, §2.2 b11 0.36, §2.2 b6 0.36, §2.5 b51 0.34
