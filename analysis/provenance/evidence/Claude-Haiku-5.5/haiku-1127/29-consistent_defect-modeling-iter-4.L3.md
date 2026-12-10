[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (400 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  order.OrderManager.__init__()
  path_planner.PathPlanner.__init__(grid_dimension, cell_size)
  reads _global_dict: Dict[str, Any] = {}
  reads DEFAULT_RIDER_SPEED = 20
  reads EVENT_SPAWN = "spawn"
  reads START_X = 400
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.69; directly, below, above, target, special, case
  §2.4 b34 "Based on a 10x10 grid system with 100x100 unit cells."
      <- PathPlanner  0.68; 100, cell, pathfind, unit, path, grid
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.62; delivery, deliver, pick, state, order, rider
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed` (fixed at 20 units/tick)."
      <- Rider  0.61; identifier, position, unique, attribut, tick, speed
  §2.2 b19 "Rider movement algorithm implementation:"
      <- PathPlanner  0.60; movement, rider
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.60; deliver, pick, special, case, assign, idle
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b14 ['1', '2', '3'] (shared: assign, idle, order, pick, state)
[Possible conflict] b34 ['10', '100'] vs b13 ['20'] (shared: unit)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 20 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  order.OrderManager.__init__()
  path_planner.PathPlanner.__init__(grid_dimension, cell_size)
  reads _global_dict: Dict[str, Any] = {}
  reads DEFAULT_RIDER_SPEED = 20
  reads EVENT_SPAWN = "spawn"
  reads START_X = 400
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.69; directly, below, above, target, special, case
  §2.4 b34 "Based on a 10x10 grid system with 100x100 unit cells."
      <- PathPlanner  0.68; 100, cell, pathfind, unit, path, grid
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.62; delivery, deliver, pick, state, order, rider
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed` (fixed at 20 units/tick)."
      <- Rider  0.61; identifier, position, unique, attribut, tick, speed
  §2.2 b19 "Rider movement algorithm implementation:"
      <- PathPlanner  0.60; movement, rider
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.60; deliver, pick, special, case, assign, idle
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b14 ['1', '2', '3'] (shared: assign, idle, order, pick, state)
[Possible conflict] b34 ['10', '100'] vs b13 ['20'] (shared: unit)

[Failing test] 4.2  test_rider_state_transition.py::test_rider_state_transition
  message: assert not [<order_model.Order object at 0x7c2ccf6d3400>]
[Executed code during this test]
  rider.Rider._deliver(order)
  path_planner.PathPlanner.next_step(x, y, tx, ty, speed)
  rider.Rider.refresh_state()
  order_model.Order.mark_completed(now)
  rider.Rider._arrive_at_merchant(order)
  rider.Rider.move()
  reads _global_dict: Dict[str, Any] = {}
  reads CELL_SIZE = 100
  reads GRID_DIMENSION = 8
  reads INPUT_MAX = 1000
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider._deliver  0.82; complet, delivery, deliver, pick, state, order
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner.next_step  0.76; horizontal, vertical, movement, special, case, rider
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.refresh_state  0.76; pick, assign, idle, state, order, rider
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.next_step  0.74; directly, below, above, target, movement, special
  §2.4 b34 "Based on a 10x10 grid system with 100x100 unit cells."
      <- PathPlanner  0.68; 100, cell, pathfind, unit, path, grid
  §2.3 b29 "Order completion handling:"
      <- Order.mark_completed  0.68; completion, order
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider._arrive_at_merchant  0.67; arriv, deliver, pick, state, restaurant
  §2.4 b37 "Special case handling:"
      <- Rider.move  0.67; case, special, handl
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  path_planner.PathPlanner.next_step(x, y, tx, ty, speed)
  rider.Rider.refresh_state()
  order_model.Order.__init__(res_pos, cus_pos, start_time)
  rider.Rider.move()
  globalvar._init()
  globalvar.get_value(key, default)
  reads _global_dict: Dict[str, Any] = {}
  reads CELL_SIZE = 100
  reads GRID_DIMENSION = 8
  reads INPUT_MAX = 1000
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner.next_step  0.76; horizontal, vertical, movement, special, case, rider
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.refresh_state  0.76; pick, assign, idle, state, order, rider
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Order  0.76; complet, delivery, deliver, pick, order, rider
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.next_step  0.74; directly, below, above, target, movement, special
  §2.4 b34 "Based on a 10x10 grid system with 100x100 unit cells."
      <- PathPlanner  0.68; 100, cell, pathfind, unit, path, grid
  §2.3 b29 "Order completion handling:"
      <- Order.__init__  0.68; completion, order
  §2.4 b37 "Special case handling:"
      <- Rider.move  0.67; case, special, handl
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)

[Failing test] 6.3a  test_rider_history.py::test_rider_history
  message: AssertionError: assert 3 >= 4
[Executed code during this test]
  rider.Rider._deliver(order)
  path_planner.PathPlanner.next_step(x, y, tx, ty, speed)
  rider.Rider.refresh_state()
  order_model.Order.mark_completed(now)
  rider.Rider._arrive_at_merchant(order)
  rider.Rider.move()
  reads _global_dict: Dict[str, Any] = {}
  reads CELL_SIZE = 100
  reads GRID_DIMENSION = 8
  reads INPUT_MAX = 1000
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider._deliver  0.82; complet, delivery, deliver, pick, state, order
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner.next_step  0.76; horizontal, vertical, movement, special, case, rider
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.refresh_state  0.76; pick, assign, idle, state, order, rider
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.next_step  0.74; directly, below, above, target, movement, special
  §2.4 b34 "Based on a 10x10 grid system with 100x100 unit cells."
      <- PathPlanner  0.68; 100, cell, pathfind, unit, path, grid
  §2.3 b29 "Order completion handling:"
      <- Order.mark_completed  0.68; completion, order
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider._arrive_at_merchant  0.67; arriv, deliver, pick, state, restaurant
  §2.4 b37 "Special case handling:"
      <- Rider.move  0.67; case, special, handl
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)

[Failing test] 6.3b  test_rider_history.py::test_rider_history
  message: AssertionError: assert 3 >= 4
[Executed code during this test]
  rider.Rider._deliver(order)
  path_planner.PathPlanner.next_step(x, y, tx, ty, speed)
  rider.Rider.refresh_state()
  order_model.Order.mark_completed(now)
  rider.Rider._arrive_at_merchant(order)
  rider.Rider.move()
  reads _global_dict: Dict[str, Any] = {}
  reads CELL_SIZE = 100
  reads GRID_DIMENSION = 8
  reads INPUT_MAX = 1000
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider._deliver  0.82; complet, delivery, deliver, pick, state, order
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner.next_step  0.76; horizontal, vertical, movement, special, case, rider
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.refresh_state  0.76; pick, assign, idle, state, order, rider
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.next_step  0.74; directly, below, above, target, movement, special
  §2.4 b34 "Based on a 10x10 grid system with 100x100 unit cells."
      <- PathPlanner  0.68; 100, cell, pathfind, unit, path, grid
  §2.3 b29 "Order completion handling:"
      <- Order.mark_completed  0.68; completion, order
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider._arrive_at_merchant  0.67; arriv, deliver, pick, state, restaurant
  §2.4 b37 "Special case handling:"
      <- Rider.move  0.67; case, special, handl
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)

[Failing test] 8.1  test_order_completion.py::test_order_completion
  message: assert not [<order_model.Order object at 0x77af19c29de0>]
[Executed code during this test]
  rider.Rider._deliver(order)
  path_planner.PathPlanner.next_step(x, y, tx, ty, speed)
  rider.Rider.refresh_state()
  order_model.Order.mark_completed(now)
  rider.Rider._arrive_at_merchant(order)
  rider.Rider.move()
  reads _global_dict: Dict[str, Any] = {}
  reads CELL_SIZE = 100
  reads GRID_DIMENSION = 8
  reads INPUT_MAX = 1000
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider._deliver  0.82; complet, delivery, deliver, pick, state, order
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner.next_step  0.76; horizontal, vertical, movement, special, case, rider
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.refresh_state  0.76; pick, assign, idle, state, order, rider
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.next_step  0.74; directly, below, above, target, movement, special
  §2.4 b34 "Based on a 10x10 grid system with 100x100 unit cells."
      <- PathPlanner  0.68; 100, cell, pathfind, unit, path, grid
  §2.3 b29 "Order completion handling:"
      <- Order.mark_completed  0.68; completion, order
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider._arrive_at_merchant  0.67; arriv, deliver, pick, state, restaurant
  §2.4 b37 "Special case handling:"
      <- Rider.move  0.67; case, special, handl
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b16 0.73, §2.2 b18 0.70, §2.2 b15 0.64, §2.4 b37 0.64, §2.2 b14 0.62, §2.2 b19 0.62, §2.3 b29 0.62, §2.4 b38 0.62
