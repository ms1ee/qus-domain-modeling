[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (0 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  globalvar._init()
  rider.Rider._log(event, order_id)
  globalvar.get_value(key, default)
  system.init_system()
  reads _state = {}
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
  §2.2 b15 "Rider state transition logic:"
      <- Rider.__init__  0.32; state, rider
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- _init  0.26; time, state, order, rider
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- Rider.__init__  0.25; case, special, rider
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider.__init__  0.25; special, case, state, order, rider
  §2.1 b4 "Rider ID Counter: 0 (to ensure unique rider IDs)"
      <- _init  0.24; counter, rider
  §2.1 b5 "System Running State: True (to control the main execution loop)"
      <- _init  0.21; runn, state
  §2.3 b29 "Order completion handling:"
      <- Rider._log  0.20; order
[Possible conflict] b16 ['0', '1'] vs b14 ['0', '1', '2'] (shared: assign, idle, order, pick, state)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 50 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  globalvar._init()
  rider.Rider._log(event, order_id)
  globalvar.get_value(key, default)
  system.init_system()
  reads _state = {}
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
  §2.2 b15 "Rider state transition logic:"
      <- Rider.__init__  0.32; state, rider
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- _init  0.26; time, state, order, rider
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- Rider.__init__  0.25; case, special, rider
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider.__init__  0.25; special, case, state, order, rider
  §2.1 b4 "Rider ID Counter: 0 (to ensure unique rider IDs)"
      <- _init  0.24; counter, rider
  §2.1 b5 "System Running State: True (to control the main execution loop)"
      <- _init  0.21; runn, state
  §2.3 b29 "Order completion handling:"
      <- Rider._log  0.20; order
[Possible conflict] b16 ['0', '1'] vs b14 ['0', '1', '2'] (shared: assign, idle, order, pick, state)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  order_model.to_center(v)
  rider.Rider.__init__(rider_id)
  path_planner.PathPlanner.step(pos, target, speed)
  rider.Rider._current()
  globalvar._init()
  globalvar.get_value(key, default)
  reads _state = {}
  reads _ids = itertools.count(1)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b33 "Grid-based pathfinding algorithm:"
      <- PathPlanner  0.59; pathfind, path, grid
  §2.4 b34 "Based on an 8x8 grid system with 100x100 unit cells."
      <- to_center  0.51; 100, cell, grid
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner.step  0.39; vertical, horizontal
  §2.5 b43 "Rider count and detailed information for each rider."
      <- _ids  0.38; count
  §2.5 b41 "Status monitoring features:"
      <- Rider._current  0.34; statu
  §2.2 b15 "Rider state transition logic:"
      <- Rider.__init__  0.32; state, rider
  §2.3 b30 "Handle completed orders in the rider's order list appropriately."
      <- Rider._current  0.29; complet, order

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.4 b37 0.41, §2.2 b15 0.33, §2.2 b14 0.30, §2.1 b4 0.30, §2.2 b16 0.30, §2.2 b21 0.29, §2.2 b18 0.29, §2.3 b32 0.29
