[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (50 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  globalvar._init()
  system.init_system()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  rider.Rider._log(event, order_id)
  reads _state = {}
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.50; case, special
  §2.2 b13 "Rider state transition logic:"
      <- Rider.__init__  0.32; state, rider
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider.__init__  0.25; special, case, state, order, rider
  §2.1 b3 "Rider ID Counter: 0 (to ensure unique rider IDs)"
      <- _init  0.25; counter, rider
  §2.1 b8 "Trigger condition: When system funds are ≥ 300, a new rider is automatically created"
      <- init_system  0.24; 300, fund
  §2.2 b18 "Support for horizontal and vertical movement, with handling for special location cases."
      <- Rider.__init__  0.24; case, special, rider
  §2.6 b47 "Supports shortcut keys and command history."
      <- _init  0.22; history
  §2.6 b43 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- _init  0.22; fund, state, order, rider
[Possible conflict] b3 ['0'] vs b8 ['300'] (shared: automatically, initializ, resource)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 50 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  globalvar._init()
  system.init_system()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  rider.Rider._log(event, order_id)
  reads _state = {}
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.50; case, special
  §2.2 b13 "Rider state transition logic:"
      <- Rider.__init__  0.32; state, rider
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider.__init__  0.25; special, case, state, order, rider
  §2.1 b3 "Rider ID Counter: 0 (to ensure unique rider IDs)"
      <- _init  0.25; counter, rider
  §2.1 b8 "Trigger condition: When system funds are ≥ 300, a new rider is automatically created"
      <- init_system  0.24; 300, fund
  §2.2 b18 "Support for horizontal and vertical movement, with handling for special location cases."
      <- Rider.__init__  0.24; case, special, rider
  §2.6 b47 "Supports shortcut keys and command history."
      <- _init  0.22; history
  §2.6 b43 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- _init  0.22; fund, state, order, rider
[Possible conflict] b3 ['0'] vs b8 ['300'] (shared: automatically, initializ, resource)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  rider.Rider.move()
  rider.Rider.__init__(rider_id)
  path_planner.to_center(v)
  globalvar._init()
  globalvar.get_value(key, default)
  order_model.Order.__init__(res_pos, cus_pos)
  reads _state = {}
  reads CELL = 100
  reads SIZE = 800
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider.move  0.50; complet, deliver, state, order
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.50; case, special
  §2.4 b27 "Based on an 8x8 grid system with 100x100 unit cells."
      <- CELL  0.40; 100, cell
  §2.2 b18 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner  0.38; vertical, horizontal
  §2.5 b34 "Status monitoring features:"
      <- Rider.move  0.35; statu
  §2.4 b29 "Supports right-angle turns and straight-line movement."
      <- PathPlanner  0.33; angle, right, path
  §2.2 b13 "Rider state transition logic:"
      <- Rider.__init__  0.32; state, rider
  §2.1 b5 "Grid Map: An 8x8 grid representing an 800x800 coordinate system. Each 100x100 unit is a grid cell."
      <- to_center  0.26; cell, coordinate, grid
[Possible conflict] b27 ['100', '8'] vs b5 ['100', '8', '800'] (shared: cell, grid, unit)

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.4 b30 0.44, §2.2 b18 0.35, §2.2 b13 0.34, §2.2 b12 0.31, §2.2 b14 0.30, §2.3 b25 0.30, §2.1 b3 0.30, §2.6 b43 0.29
