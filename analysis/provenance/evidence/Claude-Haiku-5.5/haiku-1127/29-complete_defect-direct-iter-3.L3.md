[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (50 == 435)
[Executed code during this test]
  path_planner.validate_coordinate(value, label)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  rider.Rider.__init__(rider_id, x, y, speed)
  rider.Rider._record(event, order_id)
  reads _global_dict = {}
  reads MAP_SIZE = 800
  reads DEFAULT_SPEED = 50
  reads DEFAULT_START_X = 50
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.87; transition, pick, assign, idle, state, order
  §2.4 b31 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.75; directly, below, above, target, movement, special
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.69; transition, delivery, deliver, idle, state, order
  §2.2 b13 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.6 b49 "Coordinate range validation (0-800)."
      <- validate_coordinate  0.61; range, 800, error, coordinate
  §2.2 b16 "Rider movement algorithm implementation:"
      <- Rider  0.60; movement, rider
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.57; pick, deliver, assign, idle, special, case
  §2.2 b11 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.56; identifier, unique, speed, attribut, current, rider
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)
[Possible conflict] b14 ['0', '1'] vs b12 ['0', '1', '2'] (shared: assign, idle, order, pick, state)
[Possible conflict] b15 ['0', '2'] vs b12 ['0', '1', '2'] (shared: deliver, idle, order, state)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 50 == 10
[Executed code during this test]
  path_planner.validate_coordinate(value, label)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  rider.Rider.__init__(rider_id, x, y, speed)
  rider.Rider._record(event, order_id)
  reads _global_dict = {}
  reads MAP_SIZE = 800
  reads DEFAULT_SPEED = 50
  reads DEFAULT_START_X = 50
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.87; transition, pick, assign, idle, state, order
  §2.4 b31 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.75; directly, below, above, target, movement, special
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.69; transition, delivery, deliver, idle, state, order
  §2.2 b13 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.6 b49 "Coordinate range validation (0-800)."
      <- validate_coordinate  0.61; range, 800, error, coordinate
  §2.2 b16 "Rider movement algorithm implementation:"
      <- Rider  0.60; movement, rider
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.57; pick, deliver, assign, idle, special, case
  §2.2 b11 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.56; identifier, unique, speed, attribut, current, rider
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)
[Possible conflict] b14 ['0', '1'] vs b12 ['0', '1', '2'] (shared: assign, idle, order, pick, state)
[Possible conflict] b15 ['0', '2'] vs b12 ['0', '1', '2'] (shared: deliver, idle, order, state)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  order_model.Order.__init__(res_pos, cus_pos)
  rider.Rider.move()
  path_planner.validate_coordinate(value, label)
  globalvar._init()
  globalvar.get_value(key, default)
  order_model._parse_point(point, label)
  reads _global_dict = {}
  reads DELIVERY_FEE = 100
  reads CELL_CENTER_OFFSET = CELL_SIZE // 2
  reads CELL_SIZE = 100
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.87; transition, pick, assign, idle, state, order
  §2.4 b31 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.75; directly, below, above, target, movement, special
  §2.3 b24 "Order completion handling:"
      <- Order.__init__  0.70; completion, order
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.69; transition, delivery, deliver, idle, state, order
  §2.2 b13 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.6 b44 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order.__init__  0.61; distance, start, assign, time, location, restaurant
  §2.6 b49 "Coordinate range validation (0-800)."
      <- validate_coordinate  0.61; range, 800, error, coordinate
  §2.2 b16 "Rider movement algorithm implementation:"
      <- Rider.move  0.60; movement, rider
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b14 0.54, §2.2 b11 0.50, §2.4 b30 0.50, §2.2 b16 0.49, §2.2 b15 0.47, §2.2 b12 0.46, §2.2 b17 0.44, §2.2 b13 0.43
