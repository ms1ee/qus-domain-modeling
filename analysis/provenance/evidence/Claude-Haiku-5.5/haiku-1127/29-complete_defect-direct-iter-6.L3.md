[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (50 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  rider.Rider._record(event, order_id)
  rider.Rider._tick()
  reads _DEFAULTS = { "initial_funds": 300, "recruit_threshold": 300, "recruit_cost": 300, "delivery_fee": 100, "default_speed": 50, "max_ticks_per_order": 2000, }
  reads _store = {}
  reads SPAWN_POSITION = (50, 50)
  reads STATE_IDLE = 0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b11 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.69; identifier, position, unique, speed, attribut, current
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.61; case, special, path
  §2.2 b16 "Rider movement algorithm implementation:"
      <- Rider  0.60; movement, rider
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.56; assign, idle, state, order, rider
  §2.2 b17 "Pathfinding based on the grid coordinate system (prioritizing movement along streets)."
      <- Rider  0.54; along, street, movement, grid, rider
  §2.4 b27 "Based on an 8x8 grid system with 100x100 unit cells."
      <- Rider  0.49; cell, unit, grid
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.45; delivery, idle, state, order, rider
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.40; assign, idle, special, case, state, order
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)
[Possible conflict] b14 ['0', '1'] vs b12 ['0', '1', '2'] (shared: assign, idle, order, pick, state)
[Possible conflict] b15 ['0', '2'] vs b12 ['0', '1', '2'] (shared: deliver, idle, order, state)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 50 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  rider.Rider._record(event, order_id)
  rider.Rider._tick()
  reads _DEFAULTS = { "initial_funds": 300, "recruit_threshold": 300, "recruit_cost": 300, "delivery_fee": 100, "default_speed": 50, "max_ticks_per_order": 2000, }
  reads _store = {}
  reads SPAWN_POSITION = (50, 50)
  reads STATE_IDLE = 0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b11 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.69; identifier, position, unique, speed, attribut, current
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.61; case, special, path
  §2.2 b16 "Rider movement algorithm implementation:"
      <- Rider  0.60; movement, rider
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.56; assign, idle, state, order, rider
  §2.2 b17 "Pathfinding based on the grid coordinate system (prioritizing movement along streets)."
      <- Rider  0.54; along, street, movement, grid, rider
  §2.4 b27 "Based on an 8x8 grid system with 100x100 unit cells."
      <- Rider  0.49; cell, unit, grid
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.45; delivery, idle, state, order, rider
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.40; assign, idle, special, case, state, order
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)
[Possible conflict] b14 ['0', '1'] vs b12 ['0', '1', '2'] (shared: assign, idle, order, pick, state)
[Possible conflict] b15 ['0', '2'] vs b12 ['0', '1', '2'] (shared: deliver, idle, order, state)

[Failing test] 4.2  test_rider_state_transition.py::test_rider_state_transition
  message: assert 0 == 1
[Executed code during this test]
  rider.Rider._start_next_order()
  rider.Rider.move()
  order_model.Order.__init__(res_pos, cus_pos)
  geometry.cell_center(x, y)
  geometry.cell_index(value)
  geometry.cell_to_point(col, row)
  reads CELL_HALF = CELL_SIZE // 2
  reads CELL_SIZE = 100
  reads GRID_DIM = 8
  reads MAP_SIZE = 800
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider._start_next_order  0.87; transition, pick, assign, idle, state, order
  §2.3 b25 "Record order completion time and delivery efficiency data."
      <- Order  0.76; efficiency, completion, delivery, time, order
  §2.4 b30 "Special case handling:"
      <- Rider.move  0.72; case, special, path, plann
  §2.3 b24 "Order completion handling:"
      <- Order  0.70; completion, order
  §2.2 b11 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.69; identifier, position, unique, speed, attribut, current
  §2.3 b19 "Order creation and coordinate transformation:"
      <- Order  0.66; creation, coordinate, order
  §2.6 b44 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order.__init__  0.65; taken, distance, start, assign, time, restaurant
  §2.2 b13 "Rider state transition logic:"
      <- Rider._start_next_order  0.64; transition, state, rider

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  rider.Rider._start_next_order()
  rider.Rider.move()
  order_model.Order.__init__(res_pos, cus_pos)
  geometry.cell_center(x, y)
  geometry.cell_index(value)
  geometry.cell_to_point(col, row)
  reads CELL_HALF = CELL_SIZE // 2
  reads CELL_SIZE = 100
  reads GRID_DIM = 8
  reads MAP_SIZE = 800
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider._start_next_order  0.87; transition, pick, assign, idle, state, order
  §2.3 b25 "Record order completion time and delivery efficiency data."
      <- Order  0.76; efficiency, completion, delivery, time, order
  §2.4 b30 "Special case handling:"
      <- Rider.move  0.72; case, special, path, plann
  §2.3 b24 "Order completion handling:"
      <- Order  0.70; completion, order
  §2.2 b11 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.69; identifier, position, unique, speed, attribut, current
  §2.3 b19 "Order creation and coordinate transformation:"
      <- Order  0.66; creation, coordinate, order
  §2.6 b44 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order.__init__  0.65; taken, distance, start, assign, time, restaurant
  §2.2 b13 "Rider state transition logic:"
      <- Rider._start_next_order  0.64; transition, state, rider

[Failing test] 6.3a  test_rider_history.py::test_rider_history
  message: AssertionError: assert 1 >= 4
[Executed code during this test]
  rider.Rider._start_next_order()
  rider.Rider.move()
  order_model.Order.__init__(res_pos, cus_pos)
  geometry.cell_center(x, y)
  geometry.cell_index(value)
  geometry.cell_to_point(col, row)
  reads CELL_HALF = CELL_SIZE // 2
  reads CELL_SIZE = 100
  reads GRID_DIM = 8
  reads MAP_SIZE = 800
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider._start_next_order  0.87; transition, pick, assign, idle, state, order
  §2.3 b25 "Record order completion time and delivery efficiency data."
      <- Order  0.76; efficiency, completion, delivery, time, order
  §2.4 b30 "Special case handling:"
      <- Rider.move  0.72; case, special, path, plann
  §2.3 b24 "Order completion handling:"
      <- Order  0.70; completion, order
  §2.2 b11 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.69; identifier, position, unique, speed, attribut, current
  §2.3 b19 "Order creation and coordinate transformation:"
      <- Order  0.66; creation, coordinate, order
  §2.6 b44 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order.__init__  0.65; taken, distance, start, assign, time, restaurant
  §2.2 b13 "Rider state transition logic:"
      <- Rider._start_next_order  0.64; transition, state, rider

[Failing test] 6.3b  test_rider_history.py::test_rider_history
  message: AssertionError: assert 1 >= 4
[Executed code during this test]
  rider.Rider._start_next_order()
  rider.Rider.move()
  order_model.Order.__init__(res_pos, cus_pos)
  geometry.cell_center(x, y)
  geometry.cell_index(value)
  geometry.cell_to_point(col, row)
  reads CELL_HALF = CELL_SIZE // 2
  reads CELL_SIZE = 100
  reads GRID_DIM = 8
  reads MAP_SIZE = 800
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider._start_next_order  0.87; transition, pick, assign, idle, state, order
  §2.3 b25 "Record order completion time and delivery efficiency data."
      <- Order  0.76; efficiency, completion, delivery, time, order
  §2.4 b30 "Special case handling:"
      <- Rider.move  0.72; case, special, path, plann
  §2.3 b24 "Order completion handling:"
      <- Order  0.70; completion, order
  §2.2 b11 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.69; identifier, position, unique, speed, attribut, current
  §2.3 b19 "Order creation and coordinate transformation:"
      <- Order  0.66; creation, coordinate, order
  §2.6 b44 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order.__init__  0.65; taken, distance, start, assign, time, restaurant
  §2.2 b13 "Rider state transition logic:"
      <- Rider._start_next_order  0.64; transition, state, rider

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b14 0.54, §2.2 b11 0.50, §2.4 b30 0.50, §2.2 b16 0.49, §2.2 b15 0.47, §2.2 b12 0.46, §2.2 b17 0.44, §2.2 b13 0.43
