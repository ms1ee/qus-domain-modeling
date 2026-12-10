[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (400 == 435)
[Executed code during this test]
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  order.OrderManager.__init__()
  path_planner.PathPlanner.__init__(grid_size, cell_size)
  rider.Rider.__init__(rider_id)
  reads _global_dict: Dict[str, Any] = {}
  reads DEFAULT_CELL_SIZE = 100
  reads DEFAULT_GRID_SIZE = 8
  reads RIDER_SPEED = 20
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.68; flag, deliver, pick, special, case, assign
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.62; delivery, deliver, pick, state, order, rider
  §2.4 b34 "Based on a 10x10 grid system with 100x100 unit cells."
      <- PathPlanner  0.61; 100, cell, unit, path, grid
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.60; movement, rider
  §2.2 b20 "Pathfinding based on the grid coordinate system (prioritizing movement along streets)."
      <- Rider  0.56; along, street, movement, coordinate, rider
  §2.5 b42 "Display of the current system fund balance."
      <- SystemManager  0.56; current, fund, display
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed` (fixed at 20 units/tick)."
      <- Rider  0.52; identifier, unique, attribut, tick, speed, current
[Possible conflict] b16 ['0', '1'] vs b14 ['1', '2', '3'] (shared: assign, idle, order, pick, state)
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)
[Possible conflict] b14 ['1', '2', '3'] vs b18 ['1', '2'] (shared: deliver, order, pick, state)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 20 == 10
[Executed code during this test]
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  order.OrderManager.__init__()
  path_planner.PathPlanner.__init__(grid_size, cell_size)
  rider.Rider.__init__(rider_id)
  reads _global_dict: Dict[str, Any] = {}
  reads DEFAULT_CELL_SIZE = 100
  reads DEFAULT_GRID_SIZE = 8
  reads RIDER_SPEED = 20
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.68; flag, deliver, pick, special, case, assign
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.62; delivery, deliver, pick, state, order, rider
  §2.4 b34 "Based on a 10x10 grid system with 100x100 unit cells."
      <- PathPlanner  0.61; 100, cell, unit, path, grid
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.60; movement, rider
  §2.2 b20 "Pathfinding based on the grid coordinate system (prioritizing movement along streets)."
      <- Rider  0.56; along, street, movement, coordinate, rider
  §2.5 b42 "Display of the current system fund balance."
      <- SystemManager  0.56; current, fund, display
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed` (fixed at 20 units/tick)."
      <- Rider  0.52; identifier, unique, attribut, tick, speed, current
[Possible conflict] b16 ['0', '1'] vs b14 ['1', '2', '3'] (shared: assign, idle, order, pick, state)
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)
[Possible conflict] b14 ['1', '2', '3'] vs b18 ['1', '2'] (shared: deliver, order, pick, state)

[Failing test] 4.2  test_rider_state_transition.py::test_rider_state_transition
  message: assert 0 == 1
[Executed code during this test]
  order_model.Order.__init__(res_pos, cus_pos)
  rider.Rider.move()
  globalvar._init()
  globalvar.get_value(key, default)
  path_planner.snap_to_cell(value, cell_size, map_size)
  rider.Rider.__init__(rider_id)
  reads _global_dict: Dict[str, Any] = {}
  reads STATUS_CREATED = "created"
  reads _order_ids = itertools.count(1)
  reads DEFAULT_CELL_SIZE = 100
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Order  0.76; complet, delivery, deliver, pick, order, rider
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.71; taken, start, distance, time, assign, customer
  §2.3 b29 "Order completion handling:"
      <- Order.__init__  0.68; completion, order
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.68; flag, deliver, pick, special, case, assign
  §2.3 b22 "Order creation and coordinate transformation:"
      <- Order  0.66; creation, coordinate, order
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.60; movement, rider
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b14 ['1', '2', '3'] (shared: assign, idle, order, pick, state)
[Possible conflict] b18 ['1', '2'] vs b14 ['1', '2', '3'] (shared: deliver, order, pick, state)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  order_model.Order.__init__(res_pos, cus_pos)
  rider.Rider.move()
  globalvar._init()
  globalvar.get_value(key, default)
  path_planner.snap_to_cell(value, cell_size, map_size)
  rider.Rider.__init__(rider_id)
  reads _global_dict: Dict[str, Any] = {}
  reads STATUS_CREATED = "created"
  reads _order_ids = itertools.count(1)
  reads DEFAULT_CELL_SIZE = 100
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Order  0.76; complet, delivery, deliver, pick, order, rider
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.71; taken, start, distance, time, assign, customer
  §2.3 b29 "Order completion handling:"
      <- Order.__init__  0.68; completion, order
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.68; flag, deliver, pick, special, case, assign
  §2.3 b22 "Order creation and coordinate transformation:"
      <- Order  0.66; creation, coordinate, order
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.60; movement, rider
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b14 ['1', '2', '3'] (shared: assign, idle, order, pick, state)
[Possible conflict] b18 ['1', '2'] vs b14 ['1', '2', '3'] (shared: deliver, order, pick, state)

[Failing test] 6.3a  test_rider_history.py::test_rider_history
  message: AssertionError: assert 1 >= 4
[Executed code during this test]
  order_model.Order.__init__(res_pos, cus_pos)
  rider.Rider.move()
  globalvar._init()
  globalvar.get_value(key, default)
  path_planner.snap_to_cell(value, cell_size, map_size)
  rider.Rider.__init__(rider_id)
  reads _global_dict: Dict[str, Any] = {}
  reads STATUS_CREATED = "created"
  reads _order_ids = itertools.count(1)
  reads DEFAULT_CELL_SIZE = 100
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Order  0.76; complet, delivery, deliver, pick, order, rider
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.71; taken, start, distance, time, assign, customer
  §2.3 b29 "Order completion handling:"
      <- Order.__init__  0.68; completion, order
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.68; flag, deliver, pick, special, case, assign
  §2.3 b22 "Order creation and coordinate transformation:"
      <- Order  0.66; creation, coordinate, order
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.60; movement, rider
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b14 ['1', '2', '3'] (shared: assign, idle, order, pick, state)
[Possible conflict] b18 ['1', '2'] vs b14 ['1', '2', '3'] (shared: deliver, order, pick, state)

[Failing test] 6.3b  test_rider_history.py::test_rider_history
  message: AssertionError: assert 1 >= 4
[Executed code during this test]
  order_model.Order.__init__(res_pos, cus_pos)
  rider.Rider.move()
  globalvar._init()
  globalvar.get_value(key, default)
  path_planner.snap_to_cell(value, cell_size, map_size)
  rider.Rider.__init__(rider_id)
  reads _global_dict: Dict[str, Any] = {}
  reads STATUS_CREATED = "created"
  reads _order_ids = itertools.count(1)
  reads DEFAULT_CELL_SIZE = 100
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Order  0.76; complet, delivery, deliver, pick, order, rider
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.71; taken, start, distance, time, assign, customer
  §2.3 b29 "Order completion handling:"
      <- Order.__init__  0.68; completion, order
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.68; flag, deliver, pick, special, case, assign
  §2.3 b22 "Order creation and coordinate transformation:"
      <- Order  0.66; creation, coordinate, order
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.60; movement, rider
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b14 ['1', '2', '3'] (shared: assign, idle, order, pick, state)
[Possible conflict] b18 ['1', '2'] vs b14 ['1', '2', '3'] (shared: deliver, order, pick, state)

[Failing test] 8.1  test_order_completion.py::test_order_completion
  message: assert not [<order_model.Order object at 0x770ca858b6a0>]
[Executed code during this test]
  order_model.Order.mark_completed(now)
  path_planner.PathPlanner.next_step(x, y, goal_x, goal_y, budget)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  order.OrderManager.__init__()
  reads _global_dict: Dict[str, Any] = {}
  reads STATUS_ASSIGNED = "assigned"
  reads STATUS_COMPLETED = "completed"
  reads STATUS_CREATED = "created"
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Order.mark_completed  0.94; efficiency, record, completion, delivery, time, order
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Order  0.76; complet, delivery, deliver, pick, order, rider
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner.next_step  0.75; vertical, horizontal, movement, special, case
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.next_step  0.72; directly, below, above, target, movement, special
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.71; taken, start, distance, time, assign, customer
  §2.3 b29 "Order completion handling:"
      <- Order.mark_completed  0.68; completion, order
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.68; flag, deliver, pick, special, case, assign
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b14 ['1', '2', '3'] (shared: assign, idle, order, pick, state)
[Possible conflict] b18 ['1', '2'] vs b14 ['1', '2', '3'] (shared: deliver, order, pick, state)

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b16 0.73, §2.2 b18 0.70, §2.2 b15 0.64, §2.4 b37 0.64, §2.2 b14 0.62, §2.2 b19 0.62, §2.3 b29 0.62, §2.4 b38 0.62
