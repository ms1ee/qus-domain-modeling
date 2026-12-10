[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (400 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  system.init_system(config)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  order_model.Order.reset_counter(value)
  reads _global_dict = {}
  reads STATE_IDLE = 0
  reads DEFAULT_CONFIG = { "initial_funds": 500, "recruit_threshold": 300, "recruit_cost": 300, "rider_speed": 50, "spawn_x": 400, "spawn_y": 400, "order_base_fee": 30, "order_fee_per_100": 10, "ticks_per_command": 1, "max_run_ticks": 10000, "sa...
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.66; transition, assign, idle, state, order, rider
  §2.2 b13 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Order  0.63; complet, delivery, deliver, order, rider
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.61; case, special, path
  §2.4 b27 "Based on an 8x8 grid system with 100x100 unit cells."
      <- init_system  0.52; 100, cell, grid
  §2.1 b5 "Grid Map: An 8x8 grid representing an 800x800 coordinate system. Each 100x100 unit is a grid cell."
      <- init_system  0.46; 100, cell, 800, map, grid
  §2.2 b11 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Order  0.46; position, unique, attribut, coordinat, rider
  §2.3 b20 "User Input Format: `[restaurant_x, restaurant_y, customer_x, customer_y]` (range 0-800)."
      <- Order  0.38; restaurant, customer, input, user, order
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)
[Possible conflict] b14 ['0', '1'] vs b20 ['0', '800'] (shared: order)
[Possible conflict] b15 ['0', '2'] vs b20 ['0', '800'] (shared: order)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 50 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  system.init_system(config)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  order_model.Order.reset_counter(value)
  reads _global_dict = {}
  reads STATE_IDLE = 0
  reads DEFAULT_CONFIG = { "initial_funds": 500, "recruit_threshold": 300, "recruit_cost": 300, "rider_speed": 50, "spawn_x": 400, "spawn_y": 400, "order_base_fee": 30, "order_fee_per_100": 10, "ticks_per_command": 1, "max_run_ticks": 10000, "sa...
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.66; transition, assign, idle, state, order, rider
  §2.2 b13 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Order  0.63; complet, delivery, deliver, order, rider
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.61; case, special, path
  §2.4 b27 "Based on an 8x8 grid system with 100x100 unit cells."
      <- init_system  0.52; 100, cell, grid
  §2.1 b5 "Grid Map: An 8x8 grid representing an 800x800 coordinate system. Each 100x100 unit is a grid cell."
      <- init_system  0.46; 100, cell, 800, map, grid
  §2.2 b11 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Order  0.46; position, unique, attribut, coordinat, rider
  §2.3 b20 "User Input Format: `[restaurant_x, restaurant_y, customer_x, customer_y]` (range 0-800)."
      <- Order  0.38; restaurant, customer, input, user, order
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)
[Possible conflict] b14 ['0', '1'] vs b20 ['0', '800'] (shared: order)
[Possible conflict] b15 ['0', '2'] vs b20 ['0', '800'] (shared: order)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 100 == 20
[Executed code during this test]
  rider.Rider.move()
  path_planner.PathPlanner.is_special(start, target)
  path_planner.PathPlanner.to_grid_center(v)
  globalvar._init()
  globalvar.get_value(key, default)
  order_model.Order.__init__(res_pos, cus_pos)
  reads _global_dict = {}
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
  reads STATE_DELIVERING = 2
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.move  0.87; transition, pick, assign, idle, state, order
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider.move  0.74; complet, transition, deliver, idle, state, order
  §2.2 b13 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.4 b31 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.is_special  0.62; directly, below, above, target, special, rider
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider.move  0.62; pick, deliver, assign, idle, special, case
  §2.4 b30 "Special case handling:"
      <- Rider.move  0.61; case, special, path
  §2.4 b27 "Based on an 8x8 grid system with 100x100 unit cells."
      <- PathPlanner.to_grid_center  0.58; 100, cell, path, grid
  §2.6 b43 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- Rider.move  0.52; pick, current, deliver, idle, state, statu
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)
[Possible conflict] b14 ['0', '1'] vs b12 ['0', '1', '2'] (shared: assign, idle, order, pick, state)
[Possible conflict] b15 ['0', '2'] vs b12 ['0', '1', '2'] (shared: deliver, idle, order, state)

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b14 0.46, §2.4 b30 0.45, §2.2 b15 0.44, §2.2 b13 0.40, §2.2 b12 0.35, §2.4 b27 0.34, §2.6 b43 0.34, §2.2 b16 0.33
