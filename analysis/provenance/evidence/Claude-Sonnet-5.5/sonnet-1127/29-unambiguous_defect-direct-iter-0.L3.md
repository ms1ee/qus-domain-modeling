[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (0 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  system.init_system()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  rider.Rider._log(event, order_id)
  reads _global_dict = {}
  reads INITIAL_FUNDS = 10000
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
  §2.2 b15 "Rider state transition logic:"
      <- init_system  0.32; state, rider
  §2.1 b4 "Rider ID Counter: 0 (to ensure unique rider IDs)"
      <- init_system  0.30; counter, initialize, rider
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- init_system  0.26; time, state, order, rider
  §2.1 b5 "System Running State: True (to control the main execution loop)"
      <- init_system  0.25; runn, initialize, state
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- Rider.__init__  0.25; case, special, rider
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider.__init__  0.25; special, case, state, order, rider
  §2.1 b2 "System Funds: a sufficient initial amount (to support rider recruitment and operational costs)"
      <- init_system  0.24; initial, fund, initialize, rider
[Possible conflict] b16 ['0', '1'] vs b14 ['0', '1', '2'] (shared: assign, idle, order, pick, state)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 50 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  system.init_system()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  rider.Rider._log(event, order_id)
  reads _global_dict = {}
  reads INITIAL_FUNDS = 10000
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
  §2.2 b15 "Rider state transition logic:"
      <- init_system  0.32; state, rider
  §2.1 b4 "Rider ID Counter: 0 (to ensure unique rider IDs)"
      <- init_system  0.30; counter, initialize, rider
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- init_system  0.26; time, state, order, rider
  §2.1 b5 "System Running State: True (to control the main execution loop)"
      <- init_system  0.25; runn, initialize, state
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- Rider.__init__  0.25; case, special, rider
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider.__init__  0.25; special, case, state, order, rider
  §2.1 b2 "System Funds: a sufficient initial amount (to support rider recruitment and operational costs)"
      <- init_system  0.24; initial, fund, initialize, rider
[Possible conflict] b16 ['0', '1'] vs b14 ['0', '1', '2'] (shared: assign, idle, order, pick, state)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  order_model.to_center(v)
  rider.Rider.__init__(rider_id)
  rider.Rider.move()
  path_planner.PathPlanner.step(pos, target, speed)
  globalvar._init()
  globalvar.get_value(key, default)
  reads _global_dict = {}
  reads _counter = itertools.count(1)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b34 "Based on an 8x8 grid system with 100x100 unit cells."
      <- to_center  0.51; 100, cell, grid
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider.move  0.48; complet, deliver, state, order
  §2.6 b51 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- Rider.move  0.41; current, pick, deliver, state, statu, order
  §2.2 b17 "Picking Up (1) → Delivering (2): When near the restaurant."
      <- Rider.move  0.41; deliver, pick, state
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner.step  0.39; vertical, horizontal
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider.move  0.38; pick, time, state, order
  §2.5 b43 "Rider count and detailed information for each rider."
      <- _counter  0.38; count
[Possible conflict] b18 ['0', '2'] vs b17 ['1', '2'] (shared: deliver, logic, state, transition)
[Possible conflict] b18 ['0', '2'] vs b16 ['0', '1'] (shared: idle, logic, order, state, transition)
[Possible conflict] b17 ['1', '2'] vs b16 ['0', '1'] (shared: logic, pick, state, transition)

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.4 b37 0.41, §2.2 b15 0.33, §2.2 b14 0.30, §2.1 b4 0.30, §2.2 b16 0.30, §2.2 b21 0.29, §2.2 b18 0.29, §2.3 b32 0.29
