[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (400 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  config.Configuration.__getattr__(name)
  config.Configuration.__init__(file_path)
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  grid_map.GridCell.__init__(grid_x, grid_y, symbol)
  reads _global_dict = {}
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
  reads DEFAULT_SPAWN = (400, 400)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b24 "Order completion handling:"
      <- Order  0.94; completion, handl, order
  §2.4 b31 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner  0.70; directly, below, above, target, special, case
  §2.2 b13 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.6 b44 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.62; taken, distance, start, assign, time, restaurant
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.61; case, special, path
  §2.2 b16 "Rider movement algorithm implementation:"
      <- Rider  0.60; movement, rider
  §2.3 b25 "Record order completion time and delivery efficiency data."
      <- Order  0.59; completion, delivery, time, handl, order
  §2.5 b35 "Display of the current system fund balance."
      <- SystemManager  0.58; current, fund, display

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 50 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  config.Configuration.__getattr__(name)
  config.Configuration.__init__(file_path)
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  grid_map.GridCell.__init__(grid_x, grid_y, symbol)
  reads _global_dict = {}
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
  reads DEFAULT_SPAWN = (400, 400)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b24 "Order completion handling:"
      <- Order  0.94; completion, handl, order
  §2.4 b31 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner  0.70; directly, below, above, target, special, case
  §2.2 b13 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.6 b44 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.62; taken, distance, start, assign, time, restaurant
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.61; case, special, path
  §2.2 b16 "Rider movement algorithm implementation:"
      <- Rider  0.60; movement, rider
  §2.3 b25 "Record order completion time and delivery efficiency data."
      <- Order  0.59; completion, delivery, time, handl, order
  §2.5 b35 "Display of the current system fund balance."
      <- SystemManager  0.58; current, fund, display

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  order_model.Order.__init__(res_pos, cus_pos, start_time, order_id)
  rider.Rider._plan_to(target)
  rider.Rider._accept_next_order()
  globalvar._init()
  globalvar.get_value(key, default)
  grid_map.to_cell_center(value)
  reads _global_dict = {}
  reads CELL_SIZE = 100
  reads GRID_DIM = MAP_SIZE // CELL_SIZE
  reads MAP_SIZE = 800
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b24 "Order completion handling:"
      <- Order  0.94; completion, handl, order
  §2.4 b31 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner  0.70; directly, below, above, target, special, case
  §2.6 b44 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order.__init__  0.65; taken, distance, start, assign, time, restaurant
  §2.2 b13 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.4 b30 "Special case handling:"
      <- Rider._plan_to  0.61; case, special, path
  §2.2 b16 "Rider movement algorithm implementation:"
      <- Rider  0.60; movement, rider
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider._accept_next_order  0.59; pick, assign, state, order, rider
  §2.3 b25 "Record order completion time and delivery efficiency data."
      <- Order  0.59; completion, delivery, time, handl, order

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.4 b30 0.45, §2.3 b24 0.43, §2.2 b13 0.42, §2.4 b27 0.41, §2.2 b14 0.41, §2.2 b15 0.39, §2.5 b35 0.39, §2.4 b31 0.38
