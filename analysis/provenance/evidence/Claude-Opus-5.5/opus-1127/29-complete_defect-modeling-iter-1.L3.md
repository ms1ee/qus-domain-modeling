[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (400 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  system.init_system(config_path)
  grid_map.clamp_coord(value)
  config.Configuration.__init__(file_path)
  config.Configuration.get(key, default)
  globalvar._ensure()
  reads DEFAULTS = { "initial_funds": 1000, "recruitment_threshold": 300, "rider_cost": 300, "rider_speed": 50, "rider_start": [400, 400], "max_riders": 20, "base_fee": 30, "fee_per_100_units": 10, "max_order_history": 10000, "max_log_entries": ...
  reads _global_dict = None
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b24 "Order completion handling:"
      <- OrderManager  0.94; completion, handl, order
  §2.2 b13 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.61; case, special, path
  §2.5 b35 "Display of the current system fund balance."
      <- SystemManager  0.58; current, fund, display
  §2.4 b27 "Based on an 8x8 grid system with 100x100 unit cells."
      <- init_system  0.56; 100, unit, path, grid
  §2.6 b49 "Coordinate range validation (0-800)."
      <- clamp_coord  0.50; range, valid, coordinate
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider.__init__  0.50; complet, idle, state, order, rider
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.49; transition, assign, state, order, rider
[Possible conflict] b15 ['0', '2'] vs b14 ['0', '1'] (shared: idle, logic, order, state, transition)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 50 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  system.init_system(config_path)
  grid_map.clamp_coord(value)
  config.Configuration.__init__(file_path)
  config.Configuration.get(key, default)
  globalvar._ensure()
  reads DEFAULTS = { "initial_funds": 1000, "recruitment_threshold": 300, "rider_cost": 300, "rider_speed": 50, "rider_start": [400, 400], "max_riders": 20, "base_fee": 30, "fee_per_100_units": 10, "max_order_history": 10000, "max_log_entries": ...
  reads _global_dict = None
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b24 "Order completion handling:"
      <- OrderManager  0.94; completion, handl, order
  §2.2 b13 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.61; case, special, path
  §2.5 b35 "Display of the current system fund balance."
      <- SystemManager  0.58; current, fund, display
  §2.4 b27 "Based on an 8x8 grid system with 100x100 unit cells."
      <- init_system  0.56; 100, unit, path, grid
  §2.6 b49 "Coordinate range validation (0-800)."
      <- clamp_coord  0.50; range, valid, coordinate
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider.__init__  0.50; complet, idle, state, order, rider
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.49; transition, assign, state, order, rider
[Possible conflict] b15 ['0', '2'] vs b14 ['0', '1'] (shared: idle, logic, order, state, transition)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  order_model.Order.__init__(res_pos, cus_pos, start_time)
  rider.Rider.move()
  rider.Rider._set_route(goal)
  globalvar._ensure()
  globalvar._init()
  globalvar.get_value(key, default)
  reads _global_dict = None
  reads CELL_SIZE = 100
  reads GRID_DIM = MAP_SIZE // CELL_SIZE
  reads MAP_SIZE = 800
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b24 "Order completion handling:"
      <- Order  0.94; completion, handl, order
  §2.3 b25 "Record order completion time and delivery efficiency data."
      <- Order  0.77; record, completion, delivery, time, handl, order
  §2.4 b27 "Based on an 8x8 grid system with 100x100 unit cells."
      <- Order.__init__  0.75; 100, cell, unit, path, grid
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider.move  0.66; complet, deliver, idle, state, order, rider
  §2.2 b13 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.6 b44 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.62; taken, distance, start, assign, time, restaurant
  §2.4 b30 "Special case handling:"
      <- Rider._set_route  0.61; case, special, path
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.move  0.58; pick, idle, state, order, rider
[Possible conflict] b15 ['0', '2'] vs b14 ['0', '1'] (shared: idle, logic, order, state, transition)

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.4 b30 0.45, §2.3 b24 0.43, §2.2 b13 0.42, §2.4 b27 0.41, §2.2 b14 0.41, §2.2 b15 0.39, §2.5 b35 0.39, §2.4 b31 0.38
