[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (800 == 435)
[Executed code during this test]
  system.SystemManager.funds()
  config.cell_center(x, y)
  rider.Rider.__init__(rider_id)
  config.param(name)
  globalvar._init()
  globalvar.get_value(key, default)
  reads CELL_SIZE = 100
  reads DEFAULT_PARAMS = { "initial_funds": 10000, # Starting system funds. "recruit_cost": 1500, # Cost deducted for each recruited rider. "max_riders": 10, # Upper bound on the rider roster. "speed_min": 10, # Minimum rider speed (units per ti...
  reads GRID_DIM = 8
  reads _global_dict: Dict[str, Any] = {}
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.78; directly, below, above, target, movement, special
  §2.5 b42 "Display of the current system fund balance."
      <- SystemManager.funds  0.71; balance, current, fund
  §2.4 b34 "Based on an 8x8 grid system with 100x100 unit cells."
      <- cell_center  0.69; 100, cell, unit, grid
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.66; identifier, unique, attribut, current, speed, coordinat
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner  0.64; vertical, horizontal, special, case, rider
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.63; delivery, deliver, idle, state, order, rider
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.61; movement, rider

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 13 == 10
[Executed code during this test]
  system.SystemManager.funds()
  config.cell_center(x, y)
  rider.Rider.__init__(rider_id)
  config.param(name)
  globalvar._init()
  globalvar.get_value(key, default)
  reads CELL_SIZE = 100
  reads DEFAULT_PARAMS = { "initial_funds": 10000, # Starting system funds. "recruit_cost": 1500, # Cost deducted for each recruited rider. "max_riders": 10, # Upper bound on the rider roster. "speed_min": 10, # Minimum rider speed (units per ti...
  reads GRID_DIM = 8
  reads _global_dict: Dict[str, Any] = {}
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.78; directly, below, above, target, movement, special
  §2.5 b42 "Display of the current system fund balance."
      <- SystemManager.funds  0.71; balance, current, fund
  §2.4 b34 "Based on an 8x8 grid system with 100x100 unit cells."
      <- cell_center  0.69; 100, cell, unit, grid
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.66; identifier, unique, attribut, current, speed, coordinat
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner  0.64; vertical, horizontal, special, case, rider
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.63; delivery, deliver, idle, state, order, rider
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.61; movement, rider

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  path_planner.PathPlanner.plan(start, goal, occupancy)
  order_model.Order.__init__(res_pos, cus_pos, created_tick)
  config.is_valid_coordinate(value)
  config.param(name)
  globalvar._init()
  globalvar.get_value(key, default)
  reads DEFAULT_PARAMS = { "initial_funds": 10000, # Starting system funds. "recruit_cost": 1500, # Cost deducted for each recruited rider. "max_riders": 10, # Upper bound on the rider roster. "speed_min": 10, # Minimum rider speed (units per ti...
  reads MAP_SIZE = 800
  reads _global_dict: Dict[str, Any] = {}
  reads Point = Tuple[int, int]
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner.plan  0.84; horizontal, vertical, movement, special, case, handl
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.78; directly, below, above, target, movement, special
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Order  0.75; efficiency, delivery, completion, time, order
  §2.4 b36 "Supports right-angle turns and straight-line movement."
      <- PathPlanner.plan  0.68; straight, turn, angle, right, movement
  §2.3 b29 "Order completion handling:"
      <- Order  0.68; completion, order
  §2.4 b37 "Special case handling:"
      <- PathPlanner.plan  0.67; case, special, handl
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.66; identifier, unique, attribut, current, speed, coordinat
  §2.3 b23 "User Input Format: `[restaurant_x, restaurant_y, customer_x, customer_y]` (range 0-800)."
      <- Order.__init__  0.66; 800, range, creation, restaurant, customer, input

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.4 b38 0.52, §2.2 b13 0.51, §2.2 b18 0.51, §2.4 b37 0.50, §2.2 b19 0.50, §2.2 b16 0.49, §2.2 b14 0.48, §2.2 b20 0.45
