[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (400 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y)
  globalvar._init()
  globalvar.current_tick()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  rider.Rider._record(event, order_id)
  reads _global_dict: Dict[str, Any] = {}
  reads DEFAULT_SPEED = 20
  reads DEFAULT_START: Point = (400, 400)
  reads EVENT_SPAWN = "spawn"
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.82; complet, delivery, deliver, pick, state, order
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.74; directly, below, above, target, movement, special
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.60; movement, rider
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.60; deliver, pick, special, case, assign, idle
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed` (fixed at 20 units/tick)."
      <- Rider  0.57; identifier, unique, attribut, tick, speed, current
  §2.6 b51 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- Rider  0.52; current, deliver, pick, idle, state, statu
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b18 ['1', '2'] vs b14 ['1', '2', '3'] (shared: deliver, order, pick, state)
[Possible conflict] b16 ['0', '1'] vs b14 ['1', '2', '3'] (shared: assign, idle, order, pick, state)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 20 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y)
  globalvar._init()
  globalvar.current_tick()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  rider.Rider._record(event, order_id)
  reads _global_dict: Dict[str, Any] = {}
  reads DEFAULT_SPEED = 20
  reads DEFAULT_START: Point = (400, 400)
  reads EVENT_SPAWN = "spawn"
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.82; complet, delivery, deliver, pick, state, order
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.74; directly, below, above, target, movement, special
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.60; movement, rider
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.60; deliver, pick, special, case, assign, idle
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed` (fixed at 20 units/tick)."
      <- Rider  0.57; identifier, unique, attribut, tick, speed, current
  §2.6 b51 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- Rider  0.52; current, deliver, pick, idle, state, statu
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b18 ['1', '2'] vs b14 ['1', '2', '3'] (shared: deliver, order, pick, state)
[Possible conflict] b16 ['0', '1'] vs b14 ['1', '2', '3'] (shared: assign, idle, order, pick, state)

[Failing test] 4.2  test_rider_state_transition.py::test_rider_state_transition
  message: assert 0 == 1
[Executed code during this test]
  rider.Rider.move()
  order_model.Order.__init__(res_pos, cus_pos)
  globalvar._init()
  globalvar.current_tick()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads _global_dict: Dict[str, Any] = {}
  reads ORDER_PENDING = "pending"
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.82; complet, delivery, deliver, pick, state, order
  §2.4 b37 "Special case handling:"
      <- Rider.move  0.78; case, special, path, handl
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.74; directly, below, above, target, movement, special
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Order  0.74; efficiency, completion, delivery, time, order
  §2.3 b29 "Order completion handling:"
      <- Order.__init__  0.68; completion, order
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order.__init__  0.63; taken, start, distance, time, assign, customer
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.60; movement, rider
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  rider.Rider.move()
  order_model.Order.__init__(res_pos, cus_pos)
  globalvar._init()
  globalvar.current_tick()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads _global_dict: Dict[str, Any] = {}
  reads ORDER_PENDING = "pending"
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.82; complet, delivery, deliver, pick, state, order
  §2.4 b37 "Special case handling:"
      <- Rider.move  0.78; case, special, path, handl
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.74; directly, below, above, target, movement, special
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Order  0.74; efficiency, completion, delivery, time, order
  §2.3 b29 "Order completion handling:"
      <- Order.__init__  0.68; completion, order
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order.__init__  0.63; taken, start, distance, time, assign, customer
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.60; movement, rider
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)

[Failing test] 6.3a  test_rider_history.py::test_rider_history
  message: AssertionError: assert 1 >= 4
[Executed code during this test]
  rider.Rider.move()
  order_model.Order.__init__(res_pos, cus_pos)
  globalvar._init()
  globalvar.current_tick()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads _global_dict: Dict[str, Any] = {}
  reads ORDER_PENDING = "pending"
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.82; complet, delivery, deliver, pick, state, order
  §2.4 b37 "Special case handling:"
      <- Rider.move  0.78; case, special, path, handl
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.74; directly, below, above, target, movement, special
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Order  0.74; efficiency, completion, delivery, time, order
  §2.3 b29 "Order completion handling:"
      <- Order.__init__  0.68; completion, order
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order.__init__  0.63; taken, start, distance, time, assign, customer
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.60; movement, rider
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)

[Failing test] 6.3b  test_rider_history.py::test_rider_history
  message: AssertionError: assert 1 >= 4
[Executed code during this test]
  rider.Rider.move()
  order_model.Order.__init__(res_pos, cus_pos)
  globalvar._init()
  globalvar.current_tick()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads _global_dict: Dict[str, Any] = {}
  reads ORDER_PENDING = "pending"
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.82; complet, delivery, deliver, pick, state, order
  §2.4 b37 "Special case handling:"
      <- Rider.move  0.78; case, special, path, handl
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.74; directly, below, above, target, movement, special
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Order  0.74; efficiency, completion, delivery, time, order
  §2.3 b29 "Order completion handling:"
      <- Order.__init__  0.68; completion, order
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order.__init__  0.63; taken, start, distance, time, assign, customer
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.60; movement, rider
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)

[Failing test] 8.1  test_order_completion.py::test_order_completion
  message: assert not [<order_model.Order object at 0x7226cf266680>]
[Executed code during this test]
  rider.Rider.move()
  path_planner.PathPlanner.next_waypoint(position, target)
  order_model.Order.complete(tick)
  rider.Rider._arrive(order)
  globalvar._init()
  globalvar.current_tick()
  reads _global_dict: Dict[str, Any] = {}
  reads ORDER_ASSIGNED = "assigned"
  reads ORDER_COMPLETED = "completed"
  reads ORDER_PENDING = "pending"
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.82; complet, delivery, deliver, pick, state, order
  §2.4 b37 "Special case handling:"
      <- Rider.move  0.78; case, special, path, handl
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner.next_waypoint  0.76; horizontal, vertical, movement, special, case, rider
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.74; directly, below, above, target, movement, special
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Order.complete  0.74; efficiency, completion, delivery, time, order
  §2.3 b29 "Order completion handling:"
      <- Order.complete  0.68; completion, order
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider._arrive  0.67; arriv, deliver, pick, state, restaurant
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b16 0.73, §2.2 b18 0.73, §2.2 b14 0.66, §2.4 b37 0.66, §2.4 b38 0.66, §2.2 b17 0.64, §2.2 b19 0.64, §2.2 b13 0.63
