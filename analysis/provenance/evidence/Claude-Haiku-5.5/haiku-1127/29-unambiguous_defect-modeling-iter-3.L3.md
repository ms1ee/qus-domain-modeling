[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (100 == 435)
[Executed code during this test]
  display_manager.DisplayManager.__init__()
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  input_manager.InputManager.__init__(max_history)
  path_planner.PathPlanner.__init__(prefer_streets)
  reads _global_dict = {}
  reads MAX_HISTORY = 100
  reads DEFAULT_SPEEDS = (10, 15, 20)
  reads IDLE = 0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b42 "Display of the current system fund balance."
      <- SystemManager  0.86; balance, current, fund, display
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider  0.73; transition, pick, assign, idle, time, state
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.71; delivery, transition, deliver, idle, state, order
  §2.4 b36 "Supports right-angle turns and straight-line movement."
      <- PathPlanner  0.69; straight, turn, right, movement, line, path
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.69; directly, below, above, target, special, case
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.68; identifier, position, unique, attribut, current, speed
  §2.5 b45 "Command-line map visualization:"
      <- DisplayManager  0.67; map, line, display, statu, command
  §2.5 b47 "Symbol Mapping: suitable symbols for riders, restaurants, customers, empty space, and streets."
      <- DisplayManager.__init__  0.65; symbol, mapp, empty, street, map, restaurant
[Possible conflict] b16 ['0', '1'] vs b18 ['0', '2'] (shared: idle, logic, order, state, transition)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  order_model.Order.__init__(res_pos, cus_pos)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  grid.clamp(value, low, high)
  grid.is_in_bounds(x, y)
  reads _global_dict = {}
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
  reads STATUS_CREATED = "created"
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Order  0.94; efficiency, record, delivery, completion, time, order
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider  0.73; transition, pick, assign, idle, time, state
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.71; delivery, transition, deliver, idle, state, order
  §2.4 b36 "Supports right-angle turns and straight-line movement."
      <- PathPlanner  0.69; straight, turn, right, movement, line, path
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.69; directly, below, above, target, special, case
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.69; taken, distance, start, assign, time, restaurant
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.68; identifier, position, unique, attribut, current, speed
  §2.3 b29 "Order completion handling:"
      <- Order.__init__  0.68; completion, order
[Possible conflict] b16 ['0', '1'] vs b18 ['0', '2'] (shared: idle, logic, order, state, transition)

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b18 0.44, §2.4 b37 0.43, §2.2 b13 0.43, §2.2 b19 0.43, §2.2 b14 0.42, §2.2 b16 0.42, §2.2 b17 0.39, §2.5 b42 0.39
