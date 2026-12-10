[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (100 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  globalvar._init()
  globalvar.get_value(key, default)
  rider.Rider._log(event, order_id)
  system.init_system()
  reads _state = {}
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider.__init__  0.32; idle, special, case, state, order, rider
  §2.2 b15 "Rider state transition logic:"
      <- Rider.__init__  0.32; state, rider
  §2.3 b31 "Update the rider's status to idle, releasing the resource."
      <- _init  0.30; update, order, rider
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider.__init__  0.29; idle, state, order, rider
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider.__init__  0.27; idle, state, order, rider
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- Rider.__init__  0.25; case, special, rider
  §2.1 b4 "Rider ID Counter: 0 (to ensure unique rider IDs)"
      <- _init  0.24; counter, rider
[Possible conflict] b14 ['0', '1', '2'] vs b18 ['0', '2'] (shared: deliver, idle, order, state)
[Possible conflict] b14 ['0', '1', '2'] vs b16 ['0', '1'] (shared: assign, idle, order, pick, state)
[Possible conflict] b18 ['0', '2'] vs b16 ['0', '1'] (shared: idle, logic, order, state, transition)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 50 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  globalvar._init()
  globalvar.get_value(key, default)
  rider.Rider._log(event, order_id)
  system.init_system()
  reads _state = {}
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider.__init__  0.32; idle, special, case, state, order, rider
  §2.2 b15 "Rider state transition logic:"
      <- Rider.__init__  0.32; state, rider
  §2.3 b31 "Update the rider's status to idle, releasing the resource."
      <- _init  0.30; update, order, rider
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider.__init__  0.29; idle, state, order, rider
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider.__init__  0.27; idle, state, order, rider
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- Rider.__init__  0.25; case, special, rider
  §2.1 b4 "Rider ID Counter: 0 (to ensure unique rider IDs)"
      <- _init  0.24; counter, rider
[Possible conflict] b14 ['0', '1', '2'] vs b18 ['0', '2'] (shared: deliver, idle, order, state)
[Possible conflict] b14 ['0', '1', '2'] vs b16 ['0', '1'] (shared: assign, idle, order, pick, state)
[Possible conflict] b18 ['0', '2'] vs b16 ['0', '1'] (shared: idle, logic, order, state, transition)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 100 == 20
[Executed code during this test]
  rider.Rider.move()
  rider.Rider.__init__(rider_id)
  globalvar._init()
  globalvar.get_value(key, default)
  order_model.Order.__init__(res_pos, cus_pos)
  path_planner.PathPlanner.distance(a, b)
  reads _state = {}
  reads _counter = itertools.count(1)
  reads CELL = 100
  reads SIZE = 800
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider.move  0.63; complet, deliver, idle, state, order
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider.move  0.51; pick, idle, time, state, order
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
  §2.2 b17 "Picking Up (1) → Delivering (2): When near the restaurant."
      <- Rider.move  0.41; deliver, pick, state
  §2.4 b34 "Based on an 8x8 grid system with 100x100 unit cells."
      <- CELL  0.40; 100, cell
  §2.6 b51 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- Rider.move  0.40; pick, deliver, idle, state, statu, order
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider.move  0.38; pick, deliver, idle, state, statu, order
  §2.5 b43 "Rider count and detailed information for each rider."
      <- _counter  0.38; count
[Possible conflict] b18 ['0', '2'] vs b16 ['0', '1'] (shared: idle, logic, order, state, transition)
[Possible conflict] b18 ['0', '2'] vs b17 ['1', '2'] (shared: deliver, logic, state, transition)
[Possible conflict] b18 ['0', '2'] vs b14 ['0', '1', '2'] (shared: deliver, idle, order, state)

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.4 b37 0.41, §2.2 b15 0.33, §2.2 b14 0.30, §2.1 b4 0.30, §2.2 b16 0.30, §2.2 b21 0.29, §2.2 b18 0.29, §2.3 b32 0.29
