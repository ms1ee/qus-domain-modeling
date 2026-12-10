[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (0 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  globalvar._init()
  system.init_system()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  rider.Rider._log(event, order_id)
  reads _state = {}
  reads INITIAL_FUNDS = 300
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.61; case, special, path
  §2.2 b13 "Rider state transition logic:"
      <- Rider.__init__  0.32; state, rider
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider.__init__  0.25; special, case, state, order, rider
  §2.1 b3 "Rider ID Counter: 0 (to ensure unique rider IDs)"
      <- _init  0.25; counter, rider
  §2.1 b8 "Trigger condition: When system funds are ≥ 300, a new rider is automatically created"
      <- INITIAL_FUNDS  0.24; 300, fund
  §2.2 b18 "Support for horizontal and vertical movement, with handling for special location cases."
      <- Rider.__init__  0.24; case, special, rider
  §2.6 b43 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- _init  0.22; fund, state, order, rider
  §2.5 b35 "Display of the current system fund balance."
      <- init_system  0.22; fund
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
  reads INITIAL_FUNDS = 300
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.61; case, special, path
  §2.2 b13 "Rider state transition logic:"
      <- Rider.__init__  0.32; state, rider
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider.__init__  0.25; special, case, state, order, rider
  §2.1 b3 "Rider ID Counter: 0 (to ensure unique rider IDs)"
      <- _init  0.25; counter, rider
  §2.1 b8 "Trigger condition: When system funds are ≥ 300, a new rider is automatically created"
      <- INITIAL_FUNDS  0.24; 300, fund
  §2.2 b18 "Support for horizontal and vertical movement, with handling for special location cases."
      <- Rider.__init__  0.24; case, special, rider
  §2.6 b43 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- _init  0.22; fund, state, order, rider
  §2.5 b35 "Display of the current system fund balance."
      <- init_system  0.22; fund
[Possible conflict] b3 ['0'] vs b8 ['300'] (shared: automatically, initializ, resource)

[Failing test] 4.1  test_order_assignment.py::test_find_best_rider_for_order
  message: AttributeError: 'NoneType' object has no attribute 'rider_id'
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  order_model.to_center(v)
  order_model.Order.__init__(res_pos, cus_pos)
  order.find_best_rider_for_order(order)
  globalvar._init()
  globalvar.get_value(key, default)
  reads _state = {}
  reads _counter = itertools.count(1)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.61; case, special, path
  §2.4 b27 "Based on an 8x8 grid system with 100x100 unit cells."
      <- to_center  0.52; 100, cell, grid
  §2.1 b5 "Grid Map: An 8x8 grid representing an 800x800 coordinate system. Each 100x100 unit is a grid cell."
      <- to_center  0.47; 100, cell, 800, coordinate, grid
  §2.5 b36 "Rider count and detailed information for each rider."
      <- _counter  0.37; count
  §2.5 b34 "Status monitoring features:"
      <- Order.__init__  0.35; statu
  §2.6 b49 "Coordinate range validation (0-800)."
      <- to_center  0.33; 800, coordinate
  §2.2 b13 "Rider state transition logic:"
      <- Rider.__init__  0.32; state, rider
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- find_best_rider_for_order  0.30; idle, order, rider
[Possible conflict] b27 ['100', '8'] vs b5 ['100', '8', '800'] (shared: cell, grid, unit)
[Possible conflict] b5 ['100', '8', '800'] vs b49 ['0', '800'] (shared: coordinate)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  order_model.to_center(v)
  path_planner.PathPlanner.plan(start, end)
  rider.Rider.move()
  globalvar._init()
  globalvar.get_value(key, default)
  order_model.Order.__init__(res_pos, cus_pos)
  reads _state = {}
  reads _counter = itertools.count(1)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b30 "Special case handling:"
      <- PathPlanner  0.78; case, special, path, handl
  §2.4 b31 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner  0.72; directly, below, above, target, special, case
  §2.4 b27 "Based on an 8x8 grid system with 100x100 unit cells."
      <- to_center  0.52; 100, cell, grid
  §2.2 b18 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner.plan  0.51; horizontal, special, case, handl, rider
  §2.1 b5 "Grid Map: An 8x8 grid representing an 800x800 coordinate system. Each 100x100 unit is a grid cell."
      <- to_center  0.47; 100, cell, 800, coordinate, grid
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.move  0.38; pick, state, order
  §2.5 b36 "Rider count and detailed information for each rider."
      <- _counter  0.37; count
  §2.5 b34 "Status monitoring features:"
      <- Rider.move  0.35; statu
[Possible conflict] b27 ['100', '8'] vs b5 ['100', '8', '800'] (shared: cell, grid, unit)

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.4 b30 0.44, §2.2 b18 0.35, §2.2 b13 0.34, §2.2 b12 0.31, §2.2 b14 0.30, §2.3 b25 0.30, §2.1 b3 0.30, §2.6 b43 0.29
