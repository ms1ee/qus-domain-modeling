[Failing test] 6.1  test_fare.py::TestFare::test_fare_boundary_conditions
  message: AssertionError: Near 32km boundary (above): distance 32001 meters fare should be 7 yuan, actually calculated as 8 yuan
[Executed code during this test]
  fare_calculator.Sum_money(distance)
  reads EXTENDED_BASE_FARE = 7
  reads EXTENDED_START_M = 32000.0
  reads EXTENDED_STEP_M = 20000.0
  reads FARE_RULES = ( FareRule(0.0, 6000.0, 3), FareRule(6000.0, 12000.0, 4), FareRule(12000.0, 22000.0, 5), FareRule(22000.0, 32000.0, 6), )
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b26 "32 kilometers (32000 meters) calculated as 7 yuan (entering extended tier over 32 kilometers)"
      <- Sum_money  0.58; 32000, extend, 32, boundary, yuan, meter
  §2.3 b25 "22 kilometers (22000 meters) calculated as 6 yuan (entering 22-32 kilometers tier)"
      <- Sum_money  0.48; 22000, 32, boundary, yuan, meter, tier
  §2.3 b23 "6 kilometers (6000 meters) calculated as 4 yuan (entering 6-12 kilometers tier)"
      <- Sum_money  0.43; 6000, boundary, yuan, meter, tier, fare
  §2.3 b27 "Fractional distances are rounded as needed"
      <- Sum_money  0.41; round, distanc, fare, distance
  §2.3 b24 "12 kilometers (12000 meters) calculated as 5 yuan (entering 12-22 kilometers tier)"
      <- Sum_money  0.39; 12000, boundary, yuan, meter, tier, fare
  §2.3 b19 "Extended Tier: Over 32 kilometers (fares keep increasing gradually with distance)"
      <- Sum_money  0.37; extend, 32, tier, fare, distance
  §2.3 b18 "Progressive Tier: medium distances (4 to 6 yuan, increasing with distance)"
      <- Sum_money  0.34; distanc, yuan, tier, fare, distance
  §2.3 b17 "Basic Tier: short distances of about 6 kilometers (3 yuan)"
      <- Sum_money  0.33; distanc, yuan, tier, fare
[Possible conflict] b26 ['32', '32000', '7'] vs b25 ['22', '22000', '32', '6'] (shared: accurate, appropriately, boundary, calculat, case)
[Possible conflict] b26 ['32', '32000', '7'] vs b23 ['12', '4', '6', '6000'] (shared: accurate, appropriately, boundary, calculat, case)
[Possible conflict] b26 ['32', '32000', '7'] vs b24 ['12', '12000', '22', '5'] (shared: accurate, appropriately, boundary, calculat, case)

[Failing test] 6.2  test_fare.py::TestFare::test_extended_fare_rules
  message: AssertionError: 32-52km range: distance 35000 meters fare should be 7 yuan, actually calculated as 8 yuan
[Executed code during this test]
  fare_calculator.Sum_money(distance)
  reads EXTENDED_BASE_FARE = 7
  reads EXTENDED_START_M = 32000.0
  reads EXTENDED_STEP_M = 20000.0
  reads FARE_RULES = ( FareRule(0.0, 6000.0, 3), FareRule(6000.0, 12000.0, 4), FareRule(12000.0, 22000.0, 5), FareRule(22000.0, 32000.0, 6), )
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b26 "32 kilometers (32000 meters) calculated as 7 yuan (entering extended tier over 32 kilometers)"
      <- Sum_money  0.58; 32000, extend, 32, boundary, yuan, meter
  §2.3 b25 "22 kilometers (22000 meters) calculated as 6 yuan (entering 22-32 kilometers tier)"
      <- Sum_money  0.48; 22000, 32, boundary, yuan, meter, tier
  §2.3 b23 "6 kilometers (6000 meters) calculated as 4 yuan (entering 6-12 kilometers tier)"
      <- Sum_money  0.43; 6000, boundary, yuan, meter, tier, fare
  §2.3 b27 "Fractional distances are rounded as needed"
      <- Sum_money  0.41; round, distanc, fare, distance
  §2.3 b24 "12 kilometers (12000 meters) calculated as 5 yuan (entering 12-22 kilometers tier)"
      <- Sum_money  0.39; 12000, boundary, yuan, meter, tier, fare
  §2.3 b19 "Extended Tier: Over 32 kilometers (fares keep increasing gradually with distance)"
      <- Sum_money  0.37; extend, 32, tier, fare, distance
  §2.3 b18 "Progressive Tier: medium distances (4 to 6 yuan, increasing with distance)"
      <- Sum_money  0.34; distanc, yuan, tier, fare, distance
  §2.3 b17 "Basic Tier: short distances of about 6 kilometers (3 yuan)"
      <- Sum_money  0.33; distanc, yuan, tier, fare
[Possible conflict] b26 ['32', '32000', '7'] vs b25 ['22', '22000', '32', '6'] (shared: accurate, appropriately, boundary, calculat, case)
[Possible conflict] b26 ['32', '32000', '7'] vs b23 ['12', '4', '6', '6000'] (shared: accurate, appropriately, boundary, calculat, case)
[Possible conflict] b26 ['32', '32000', '7'] vs b24 ['12', '12000', '22', '5'] (shared: accurate, appropriately, boundary, calculat, case)

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.4 b40 0.29, §2.3 b26 0.24, §2.5 b51 0.23, §2.3 b25 0.22, §2.3 b20 0.20, §2.3 b23 0.19, §2.3 b27 0.19, §2.2 b7 0.18
