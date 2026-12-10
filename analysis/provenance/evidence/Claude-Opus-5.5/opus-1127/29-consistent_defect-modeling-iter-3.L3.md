[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (400 == 435)
[Executed code during this test]
  config.Configuration.__init__(file_path)
  config.Configuration.get(key)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  gridmap.GridMap.__init__(width, height, cell_size)
  reads DEFAULTS = { "initial_funds": 1000, "recruitment_cost": 500, "recruit_threshold": 300, "rider_speed": 20, "rider_start_x": 400, "rider_start_y": 400, "map_size": 800, "cell_size": 100, "state_file": "dispatch_state.json", }
  reads _global_dict = {}
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner  0.69; directly, below, above, target, special, case
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner  0.64; vertical, horizontal, special, case, rider
  §2.4 b35 "Prioritizes paths along streets (where x or y coordinates align with grid lines)."
      <- PathPlanner  0.62; align, along, street, line, path, grid
  §2.4 b37 "Special case handling:"
      <- PathPlanner  0.62; case, special, path
  §2.1 b10 "Recruitment Cost: 500 per rider (deducted from system funds)."
      <- DEFAULTS  0.61; 500, cost, fund, recruitment, rider
  §2.4 b40 "Mechanisms to avoid path conflicts and deadlocks."
      <- PathPlanner  0.57; conflict, deadlock, special, case, path
  §2.5 b42 "Display of the current system fund balance."
      <- SystemManager  0.56; current, fund, display
  §2.1 b2 "System Funds: 1000 (to support rider recruitment and operational costs)"
      <- DEFAULTS  0.52; 1000, cost, fund, recruitment, rider
[Possible conflict] b10 ['500'] vs b2 ['1000'] (shared: cost, fund, initializ, recruitment, resource)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 20 == 10
[Executed code during this test]
  config.Configuration.__init__(file_path)
  config.Configuration.get(key)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  gridmap.GridMap.__init__(width, height, cell_size)
  reads DEFAULTS = { "initial_funds": 1000, "recruitment_cost": 500, "recruit_threshold": 300, "rider_speed": 20, "rider_start_x": 400, "rider_start_y": 400, "map_size": 800, "cell_size": 100, "state_file": "dispatch_state.json", }
  reads _global_dict = {}
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner  0.69; directly, below, above, target, special, case
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner  0.64; vertical, horizontal, special, case, rider
  §2.4 b35 "Prioritizes paths along streets (where x or y coordinates align with grid lines)."
      <- PathPlanner  0.62; align, along, street, line, path, grid
  §2.4 b37 "Special case handling:"
      <- PathPlanner  0.62; case, special, path
  §2.1 b10 "Recruitment Cost: 500 per rider (deducted from system funds)."
      <- DEFAULTS  0.61; 500, cost, fund, recruitment, rider
  §2.4 b40 "Mechanisms to avoid path conflicts and deadlocks."
      <- PathPlanner  0.57; conflict, deadlock, special, case, path
  §2.5 b42 "Display of the current system fund balance."
      <- SystemManager  0.56; current, fund, display
  §2.1 b2 "System Funds: 1000 (to support rider recruitment and operational costs)"
      <- DEFAULTS  0.52; 1000, cost, fund, recruitment, rider
[Possible conflict] b10 ['500'] vs b2 ['1000'] (shared: cost, fund, initializ, recruitment, resource)

[Failing test] 4.2  test_rider_state_transition.py::test_rider_state_transition
  message: assert not [Order(id=1, res=[100, 100], cus=[200, 200], status=completed)]
[Executed code during this test]
  rider.Rider.move()
  path_planner.PathPlanner.plan(start, end, speed)
  globalvar._init()
  globalvar.get_value(key, default)
  gridmap.clamp(value, low, high)
  gridmap.to_grid(value, cell)
  reads _global_dict = {}
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
  reads DELIVERING = 2
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b29 "Order completion handling:"
      <- Order  0.94; completion, handl, order
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider.move  0.74; complet, transition, deliver, pick, state, order
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner  0.69; directly, below, above, target, special, case
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.move  0.68; transition, pick, idle, state, order, rider
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider.move  0.65; arriv, transition, deliver, pick, state, rider
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner.plan  0.64; vertical, horizontal, special, case, rider
  §2.4 b35 "Prioritizes paths along streets (where x or y coordinates align with grid lines)."
      <- PathPlanner  0.62; align, along, street, line, path, grid
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 40 == 20
[Executed code during this test]
  rider.Rider.move()
  path_planner.PathPlanner.plan(start, end, speed)
  globalvar._init()
  globalvar.get_value(key, default)
  gridmap.clamp(value, low, high)
  gridmap.to_grid(value, cell)
  reads _global_dict = {}
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
  reads DELIVERING = 2
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b29 "Order completion handling:"
      <- Order  0.94; completion, handl, order
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider.move  0.74; complet, transition, deliver, pick, state, order
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner  0.69; directly, below, above, target, special, case
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.move  0.68; transition, pick, idle, state, order, rider
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider.move  0.65; arriv, transition, deliver, pick, state, rider
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner.plan  0.64; vertical, horizontal, special, case, rider
  §2.4 b35 "Prioritizes paths along streets (where x or y coordinates align with grid lines)."
      <- PathPlanner  0.62; align, along, street, line, path, grid
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)

[Failing test] 8.1  test_order_completion.py::test_order_completion
  message: assert not [Order(id=1, res=[100, 100], cus=[200, 200], status=completed)]
[Executed code during this test]
  rider.Rider.move()
  path_planner.PathPlanner.plan(start, end, speed)
  config.Configuration.__init__(file_path)
  config.Configuration.get(key)
  globalvar._init()
  globalvar.get_value(key, default)
  reads DEFAULTS = { "initial_funds": 1000, "recruitment_cost": 500, "recruit_threshold": 300, "rider_speed": 20, "rider_start_x": 400, "rider_start_y": 400, "map_size": 800, "cell_size": 100, "state_file": "dispatch_state.json", }
  reads _global_dict = {}
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b29 "Order completion handling:"
      <- Order  0.94; completion, handl, order
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider.move  0.74; complet, transition, deliver, pick, state, order
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner  0.69; directly, below, above, target, special, case
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.move  0.68; transition, pick, idle, state, order, rider
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider.move  0.65; arriv, transition, deliver, pick, state, rider
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner.plan  0.64; vertical, horizontal, special, case, rider
  §2.4 b35 "Prioritizes paths along streets (where x or y coordinates align with grid lines)."
      <- PathPlanner  0.62; align, along, street, line, path, grid
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.3 b29 0.60, §2.4 b37 0.59, §2.2 b16 0.59, §2.2 b18 0.59, §2.2 b17 0.55, §2.2 b15 0.55, §2.4 b38 0.55, §2.3 b32 0.52
