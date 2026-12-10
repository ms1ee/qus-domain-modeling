[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (50 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  system.init_system()
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  rider.Rider._log(event, order_id)
  reads _state = {}
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.50; case, special
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.__init__  0.37; idle, state, order, rider
  §2.2 b13 "Rider state transition logic:"
      <- init_system  0.32; state, rider
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider.__init__  0.32; idle, special, case, state, order, rider
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider.__init__  0.29; idle, state, order, rider
  §2.1 b8 "Trigger condition: When system funds are ≥ 300, a new rider is automatically created"
      <- init_system  0.28; 300, fund, rider
  §2.1 b3 "Rider ID Counter: 0 (to ensure unique rider IDs)"
      <- init_system  0.25; counter, rider
  §2.2 b18 "Support for horizontal and vertical movement, with handling for special location cases."
      <- Rider.__init__  0.24; case, special, rider
[Possible conflict] b14 ['0', '1'] vs b12 ['0', '1', '2'] (shared: assign, idle, order, pick, state)
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)
[Possible conflict] b12 ['0', '1', '2'] vs b15 ['0', '2'] (shared: deliver, idle, order, state)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 50 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  system.init_system()
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  rider.Rider._log(event, order_id)
  reads _state = {}
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.50; case, special
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.__init__  0.37; idle, state, order, rider
  §2.2 b13 "Rider state transition logic:"
      <- init_system  0.32; state, rider
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider.__init__  0.32; idle, special, case, state, order, rider
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider.__init__  0.29; idle, state, order, rider
  §2.1 b8 "Trigger condition: When system funds are ≥ 300, a new rider is automatically created"
      <- init_system  0.28; 300, fund, rider
  §2.1 b3 "Rider ID Counter: 0 (to ensure unique rider IDs)"
      <- init_system  0.25; counter, rider
  §2.2 b18 "Support for horizontal and vertical movement, with handling for special location cases."
      <- Rider.__init__  0.24; case, special, rider
[Possible conflict] b14 ['0', '1'] vs b12 ['0', '1', '2'] (shared: assign, idle, order, pick, state)
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)
[Possible conflict] b12 ['0', '1', '2'] vs b15 ['0', '2'] (shared: deliver, idle, order, state)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  rider.Rider.move()
  rider.Rider.__init__(rider_id)
  path_planner.to_center(v)
  order_model.Order.__init__(res_pos, cus_pos)
  globalvar._init()
  globalvar.get_value(key, default)
  reads _state = {}
  reads CELL = 100
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.move  0.55; pick, idle, state, order
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.50; case, special
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider.move  0.42; deliver, idle, state, order
  §2.4 b27 "Based on an 8x8 grid system with 100x100 unit cells."
      <- CELL  0.40; 100, cell
  §2.4 b29 "Supports right-angle turns and straight-line movement."
      <- PathPlanner  0.37; angle, right, path, grid
  §2.1 b5 "Grid Map: An 8x8 grid representing an 800x800 coordinate system. Each 100x100 unit is a grid cell."
      <- to_center  0.36; cell, 800, coordinate, grid
  §2.6 b43 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- Rider.move  0.36; pick, deliver, idle, state, order
  §2.5 b34 "Status monitoring features:"
      <- Order.__init__  0.35; statu
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)
[Possible conflict] b27 ['100', '8'] vs b5 ['100', '8', '800'] (shared: cell, grid, unit)

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.4 b30 0.44, §2.2 b18 0.35, §2.2 b13 0.34, §2.2 b12 0.31, §2.2 b14 0.30, §2.3 b25 0.30, §2.1 b3 0.30, §2.6 b43 0.29
