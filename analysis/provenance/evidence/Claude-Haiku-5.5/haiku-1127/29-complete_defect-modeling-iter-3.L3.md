[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (50 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  path_planner.PathPlanner.__init__(grid_size, cell_size)
  system.SystemManager.create_rider()
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads DEFAULT_PARAMETERS: Dict[str, int] = { "initial_funds": 300, "recruit_threshold": 300, "recruit_cost": 300, "delivery_fee": 100, "rider_speed": 10, "max_orders_per_rider": 3, "max_ticks_per_order": 10000, "stall_limit": 3, }
  reads _global_dict: Dict[str, Any] = {}
  reads CELL_SIZE = 100
  reads GRID_SIZE = 8
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b13 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.61; case, special, path
  §2.2 b16 "Rider movement algorithm implementation:"
      <- Rider  0.60; movement, rider
  §2.4 b27 "Based on an 8x8 grid system with 100x100 unit cells."
      <- PathPlanner.__init__  0.49; cell, unit, grid
  §2.2 b11 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider.__init__  0.48; identifier, position, unique, speed, rider
  §2.5 b36 "Rider count and detailed information for each rider."
      <- Rider.__init__  0.45; count, rider
  §2.5 b35 "Display of the current system fund balance."
      <- SystemManager  0.43; current, fund
  §2.1 b3 "Rider ID Counter: 0 (to ensure unique rider IDs)"
      <- SystemManager.create_rider  0.42; counter, unique, rider

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  rider.Rider.move()
  order_model.Order.__init__(res_pos, cus_pos)
  rider.Rider._set_path(target)
  path_planner.PathPlanner.plan(start, goal)
  globalvar._init()
  globalvar.get_value(key, default)
  reads DEFAULT_PARAMETERS: Dict[str, int] = { "initial_funds": 300, "recruit_threshold": 300, "recruit_cost": 300, "delivery_fee": 100, "rider_speed": 10, "max_orders_per_rider": 3, "max_ticks_per_order": 10000, "stall_limit": 3, }
  reads _global_dict: Dict[str, Any] = {}
  reads Point = Tuple[int, int]
  reads STATUS_PENDING = "pending"
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b30 "Special case handling:"
      <- Rider.move  0.89; special, case, path, plann, handl
  §2.3 b24 "Order completion handling:"
      <- Order.__init__  0.70; completion, order
  §2.4 b31 "Movement strategy for when a rider is directly above or below the target."
      <- Rider._set_path  0.70; directly, below, above, target, special, case
  §2.4 b29 "Supports right-angle turns and straight-line movement."
      <- PathPlanner.plan  0.69; straight, turn, angle, right, movement
  §2.4 b33 "Mechanisms to avoid path conflicts and deadlocks."
      <- Rider.move  0.65; avoid, deadlock, special, case, path, plann
  §2.2 b13 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.6 b44 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.62; taken, distance, start, assign, time, restaurant
  §2.2 b16 "Rider movement algorithm implementation:"
      <- Rider.move  0.60; movement, rider

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b14 0.50, §2.4 b31 0.45, §2.4 b30 0.45, §2.2 b11 0.44, §2.2 b12 0.43, §2.2 b15 0.43, §2.4 b27 0.43, §2.2 b16 0.43
