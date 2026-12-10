[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (400 == 435)
[Executed code during this test]
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  order.OrderManager.__init__()
  rider.Rider.__init__(rider_id)
  rider.Rider._record(event, order_id)
  reads _global_dict = {}
  reads RIDER_SPEED = 20
  reads START_X = 400
  reads START_Y = 400
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.82; complet, delivery, deliver, pick, state, order
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed` (fixed at 20 units/tick)."
      <- Rider  0.78; 20, fixed, identifier, position, unique, attribut
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.5 b41 "Status monitoring features:"
      <- SystemManager  0.66; monitor, display
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.66; directly, below, above, target, special, case
  §2.3 b30 "Keep completed orders in the rider's order list as delivery history."
      <- Rider  0.64; history, complet, delivery, order, rider
  §2.5 b42 "Display of the current system fund balance."
      <- SystemManager  0.64; current, fund, monitor, display
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.60; deliver, pick, special, case, assign, idle
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b18 ['1', '2'] vs b14 ['1', '2', '3'] (shared: deliver, order, pick, state)
[Possible conflict] b13 ['20'] vs b14 ['1', '2', '3'] (shared: design, object, structure)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 20 == 10
[Executed code during this test]
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  order.OrderManager.__init__()
  rider.Rider.__init__(rider_id)
  rider.Rider._record(event, order_id)
  reads _global_dict = {}
  reads RIDER_SPEED = 20
  reads START_X = 400
  reads START_Y = 400
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.82; complet, delivery, deliver, pick, state, order
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed` (fixed at 20 units/tick)."
      <- Rider  0.78; 20, fixed, identifier, position, unique, attribut
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.5 b41 "Status monitoring features:"
      <- SystemManager  0.66; monitor, display
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.66; directly, below, above, target, special, case
  §2.3 b30 "Keep completed orders in the rider's order list as delivery history."
      <- Rider  0.64; history, complet, delivery, order, rider
  §2.5 b42 "Display of the current system fund balance."
      <- SystemManager  0.64; current, fund, monitor, display
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.60; deliver, pick, special, case, assign, idle
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b18 ['1', '2'] vs b14 ['1', '2', '3'] (shared: deliver, order, pick, state)
[Possible conflict] b13 ['20'] vs b14 ['1', '2', '3'] (shared: design, object, structure)

[Failing test] 4.2  test_rider_state_transition.py::test_rider_state_transition
  message: assert not [<order_model.Order object at 0x7020186755d0>]
[Executed code during this test]
  rider.Rider.accept_pending_orders()
  order_model.Order.complete(tick)
  rider.Rider._move_to_restaurant()
  globalvar._init()
  globalvar.get_value(key, default)
  order_model.Order.__init__(res_pos, cus_pos)
  reads _global_dict = {}
  reads _planner = PathPlanner()
  reads CELL_SIZE = 100
  reads MAP_SIZE = GRID_SIZE * CELL_SIZE
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.accept_pending_orders  0.87; transition, pick, assign, idle, state, order
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.82; complet, delivery, deliver, pick, state, order
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed` (fixed at 20 units/tick)."
      <- Rider  0.78; 20, fixed, identifier, position, unique, attribut
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner  0.76; directly, below, above, target, movement, special
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Order.complete  0.71; record, completion, delivery, time, order
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.69; taken, start, distance, time, assign, customer
  §2.3 b29 "Order completion handling:"
      <- Order.complete  0.68; completion, order
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider._move_to_restaurant  0.67; arriv, deliver, pick, state, restaurant
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)
[Possible conflict] b13 ['20'] vs b17 ['1', '2'] (shared: coordinat)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 40 == 20
[Executed code during this test]
  rider.Rider.accept_pending_orders()
  order_model.Order.__init__(res_pos, cus_pos)
  rider.Rider._move_to_restaurant()
  path_planner.to_cell_corner(x, y)
  globalvar._init()
  globalvar.get_value(key, default)
  reads _global_dict = {}
  reads _planner = PathPlanner()
  reads CELL_SIZE = 100
  reads MAP_SIZE = GRID_SIZE * CELL_SIZE
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.accept_pending_orders  0.87; transition, pick, assign, idle, state, order
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.82; complet, delivery, deliver, pick, state, order
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed` (fixed at 20 units/tick)."
      <- Rider  0.78; 20, fixed, identifier, position, unique, attribut
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner  0.76; directly, below, above, target, movement, special
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.69; taken, start, distance, time, assign, customer
  §2.3 b29 "Order completion handling:"
      <- Order.__init__  0.68; completion, order
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider._move_to_restaurant  0.67; arriv, deliver, pick, state, restaurant
  §2.3 b24 "Automatic Coordinate Transformation: Converts input coordinates to the top-left corner of the corresponding grid cell."
      <- to_cell_corner  0.65; corner, top, convert, left, cell, coordinat
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)
[Possible conflict] b13 ['20'] vs b17 ['1', '2'] (shared: coordinat)

[Failing test] 8.1  test_order_completion.py::test_order_completion
  message: assert not [<order_model.Order object at 0x7a7a5bfc2c50>]
[Executed code during this test]
  rider.Rider.accept_pending_orders()
  order_model.Order.complete(tick)
  rider.Rider._move_to_restaurant()
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads _global_dict = {}
  reads _planner = PathPlanner()
  reads CELL_SIZE = 100
  reads MAP_SIZE = GRID_SIZE * CELL_SIZE
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.accept_pending_orders  0.87; transition, pick, assign, idle, state, order
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.82; complet, delivery, deliver, pick, state, order
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed` (fixed at 20 units/tick)."
      <- Rider  0.78; 20, fixed, identifier, position, unique, attribut
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner  0.76; directly, below, above, target, movement, special
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Order.complete  0.71; record, completion, delivery, time, order
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.69; taken, start, distance, time, assign, customer
  §2.3 b29 "Order completion handling:"
      <- Order.complete  0.68; completion, order
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider._move_to_restaurant  0.67; arriv, deliver, pick, state, restaurant
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)
[Possible conflict] b13 ['20'] vs b17 ['1', '2'] (shared: coordinat)

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b16 0.73, §2.2 b18 0.70, §2.2 b15 0.64, §2.4 b37 0.64, §2.2 b14 0.62, §2.2 b19 0.62, §2.3 b29 0.62, §2.4 b38 0.62
