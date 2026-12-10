[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: AssertionError: assert (400 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  rider.Rider.__repr__()
  rider.Rider._now()
  reads _global_dict = {}
  reads RIDER_SPEED = 20
  reads SPAWN_POSITION = (400, 400)
  reads STATE_IDLE = 0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.74; directly, below, above, target, movement, special
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed` (fixed at 20 units/tick)."
      <- Rider  0.69; 20, fixed, identifier, unique, attribut, tick
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.62; delivery, deliver, pick, state, order, rider
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.60; movement, rider
  §2.2 b20 "Pathfinding based on the grid coordinate system (prioritizing movement along streets)."
      <- Rider  0.56; along, street, movement, coordinate, rider
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.56; deliver, pick, special, case, assign, idle
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b14 ['1', '2', '3'] (shared: assign, idle, order, pick, state)
[Possible conflict] b13 ['20'] vs b14 ['1', '2', '3'] (shared: design, object, structure)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: AssertionError: assert 20 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  rider.Rider.__repr__()
  rider.Rider._now()
  reads _global_dict = {}
  reads RIDER_SPEED = 20
  reads SPAWN_POSITION = (400, 400)
  reads STATE_IDLE = 0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.74; directly, below, above, target, movement, special
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed` (fixed at 20 units/tick)."
      <- Rider  0.69; 20, fixed, identifier, unique, attribut, tick
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.62; delivery, deliver, pick, state, order, rider
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.60; movement, rider
  §2.2 b20 "Pathfinding based on the grid coordinate system (prioritizing movement along streets)."
      <- Rider  0.56; along, street, movement, coordinate, rider
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.56; deliver, pick, special, case, assign, idle
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b14 ['1', '2', '3'] (shared: assign, idle, order, pick, state)
[Possible conflict] b13 ['20'] vs b14 ['1', '2', '3'] (shared: design, object, structure)

[Failing test] 4.2  test_rider_state_transition.py::test_rider_state_transition
  message: AssertionError: assert 0 == 1
[Executed code during this test]
  rider.Rider.move()
  globalvar._init()
  globalvar.get_value(key, default)
  order_model.Order.__init__(res_pos, cus_pos, created_tick)
  path_planner.PathPlanner.manhattan(a, b)
  path_planner.PathPlanner.snap_point(x, y)
  reads _global_dict = {}
  reads ORDER_PENDING = "pending"
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b33 "Grid-based pathfinding algorithm:"
      <- PathPlanner  0.78; pathfind, path, grid, algorithm
  §2.4 b37 "Special case handling:"
      <- PathPlanner  0.78; case, special, path, handl
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider.move  0.77; arriv, transition, deliver, pick, state, restaurant
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.74; directly, below, above, target, movement, special
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Order  0.74; efficiency, completion, delivery, time, order
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed` (fixed at 20 units/tick)."
      <- Rider  0.69; 20, fixed, identifier, unique, attribut, tick
  §2.3 b29 "Order completion handling:"
      <- Order  0.68; completion, order
[Possible conflict] b17 ['1', '2'] vs b16 ['0', '1'] (shared: logic, pick, state, transition)
[Possible conflict] b17 ['1', '2'] vs b13 ['20'] (shared: coordinat)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: AssertionError: assert 0 == 20
[Executed code during this test]
  rider.Rider.move()
  globalvar._init()
  globalvar.get_value(key, default)
  order_model.Order.__init__(res_pos, cus_pos, created_tick)
  path_planner.PathPlanner.manhattan(a, b)
  path_planner.PathPlanner.snap_point(x, y)
  reads _global_dict = {}
  reads ORDER_PENDING = "pending"
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b33 "Grid-based pathfinding algorithm:"
      <- PathPlanner  0.78; pathfind, path, grid, algorithm
  §2.4 b37 "Special case handling:"
      <- PathPlanner  0.78; case, special, path, handl
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider.move  0.77; arriv, transition, deliver, pick, state, restaurant
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.74; directly, below, above, target, movement, special
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Order  0.74; efficiency, completion, delivery, time, order
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed` (fixed at 20 units/tick)."
      <- Rider  0.69; 20, fixed, identifier, unique, attribut, tick
  §2.3 b29 "Order completion handling:"
      <- Order  0.68; completion, order
[Possible conflict] b17 ['1', '2'] vs b16 ['0', '1'] (shared: logic, pick, state, transition)
[Possible conflict] b17 ['1', '2'] vs b13 ['20'] (shared: coordinat)

[Failing test] 6.3a  test_rider_history.py::test_rider_history
  message: AssertionError: assert 1 >= 4
[Executed code during this test]
  rider.Rider.move()
  globalvar._init()
  globalvar.get_value(key, default)
  order_model.Order.__init__(res_pos, cus_pos, created_tick)
  path_planner.PathPlanner.manhattan(a, b)
  path_planner.PathPlanner.snap_point(x, y)
  reads _global_dict = {}
  reads ORDER_PENDING = "pending"
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b33 "Grid-based pathfinding algorithm:"
      <- PathPlanner  0.78; pathfind, path, grid, algorithm
  §2.4 b37 "Special case handling:"
      <- PathPlanner  0.78; case, special, path, handl
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider.move  0.77; arriv, transition, deliver, pick, state, restaurant
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.74; directly, below, above, target, movement, special
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Order  0.74; efficiency, completion, delivery, time, order
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed` (fixed at 20 units/tick)."
      <- Rider  0.69; 20, fixed, identifier, unique, attribut, tick
  §2.3 b29 "Order completion handling:"
      <- Order  0.68; completion, order
[Possible conflict] b17 ['1', '2'] vs b16 ['0', '1'] (shared: logic, pick, state, transition)
[Possible conflict] b17 ['1', '2'] vs b13 ['20'] (shared: coordinat)

[Failing test] 6.3b  test_rider_history.py::test_rider_history
  message: AssertionError: assert 1 >= 4
[Executed code during this test]
  rider.Rider.move()
  globalvar._init()
  globalvar.get_value(key, default)
  order_model.Order.__init__(res_pos, cus_pos, created_tick)
  path_planner.PathPlanner.manhattan(a, b)
  path_planner.PathPlanner.snap_point(x, y)
  reads _global_dict = {}
  reads ORDER_PENDING = "pending"
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b33 "Grid-based pathfinding algorithm:"
      <- PathPlanner  0.78; pathfind, path, grid, algorithm
  §2.4 b37 "Special case handling:"
      <- PathPlanner  0.78; case, special, path, handl
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider.move  0.77; arriv, transition, deliver, pick, state, restaurant
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.74; directly, below, above, target, movement, special
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Order  0.74; efficiency, completion, delivery, time, order
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed` (fixed at 20 units/tick)."
      <- Rider  0.69; 20, fixed, identifier, unique, attribut, tick
  §2.3 b29 "Order completion handling:"
      <- Order  0.68; completion, order
[Possible conflict] b17 ['1', '2'] vs b16 ['0', '1'] (shared: logic, pick, state, transition)
[Possible conflict] b17 ['1', '2'] vs b13 ['20'] (shared: coordinat)

[Failing test] 8.1  test_order_completion.py::test_order_completion
  message: AssertionError: assert not [Order(id=1, status='completed', res=(100, 100), cus=(200, 200))]
[Executed code during this test]
  order_model.Order.complete(tick)
  path_planner.PathPlanner.next_position(x, y, target_x, target_y, speed)
  rider.Rider.move()
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads _global_dict = {}
  reads ORDER_ASSIGNED = "assigned"
  reads ORDER_COMPLETED = "completed"
  reads ORDER_DELIVERING = "delivering"
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Order.complete  0.78; efficiency, record, delivery, time, order
  §2.4 b33 "Grid-based pathfinding algorithm:"
      <- PathPlanner  0.78; pathfind, path, grid, algorithm
  §2.4 b37 "Special case handling:"
      <- PathPlanner  0.78; case, special, path, handl
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.next_position  0.77; directly, below, above, target, movement, special
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider.move  0.77; arriv, transition, deliver, pick, state, restaurant
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed` (fixed at 20 units/tick)."
      <- Rider  0.69; 20, fixed, identifier, unique, attribut, tick
  §2.3 b29 "Order completion handling:"
      <- Order  0.68; completion, order
[Possible conflict] b17 ['1', '2'] vs b16 ['0', '1'] (shared: logic, pick, state, transition)
[Possible conflict] b17 ['1', '2'] vs b13 ['20'] (shared: coordinat)

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b16 0.73, §2.2 b18 0.73, §2.2 b14 0.66, §2.4 b37 0.66, §2.4 b38 0.66, §2.2 b17 0.64, §2.2 b19 0.64, §2.2 b13 0.63
