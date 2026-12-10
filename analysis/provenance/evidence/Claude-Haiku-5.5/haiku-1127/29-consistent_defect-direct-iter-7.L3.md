[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (400 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  rider.Rider.log_event(event, order_id)
  rider._current_tick()
  reads _store: Dict[str, Any] = {}
  reads DEFAULT_SPEED = 20
  reads IDLE = 0
  reads SPAWN_X = 400
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.82; complet, delivery, deliver, pick, state, order
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.74; directly, below, above, target, movement, special
  §2.3 b30 "Keep completed orders in the rider's order list as delivery history."
      <- Rider  0.64; history, complet, delivery, order, rider
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed` (fixed at 20 units/tick)."
      <- Rider  0.61; identifier, position, unique, attribut, tick, speed
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider.__init__  0.60; movement, rider
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.60; deliver, pick, special, case, assign, idle
  §2.1 b7 "Simulated Time: The main program includes a loop where each iteration represents one unit of time (a "tick")."
      <- _init  0.56; simulat, one, main, loop, tick, time
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b18 ['1', '2'] vs b14 ['1', '2', '3'] (shared: deliver, order, pick, state)
[Possible conflict] b16 ['0', '1'] vs b14 ['1', '2', '3'] (shared: assign, idle, order, pick, state)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 20 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  rider.Rider.log_event(event, order_id)
  rider._current_tick()
  reads _store: Dict[str, Any] = {}
  reads DEFAULT_SPEED = 20
  reads IDLE = 0
  reads SPAWN_X = 400
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.82; complet, delivery, deliver, pick, state, order
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.74; directly, below, above, target, movement, special
  §2.3 b30 "Keep completed orders in the rider's order list as delivery history."
      <- Rider  0.64; history, complet, delivery, order, rider
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed` (fixed at 20 units/tick)."
      <- Rider  0.61; identifier, position, unique, attribut, tick, speed
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider.__init__  0.60; movement, rider
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.60; deliver, pick, special, case, assign, idle
  §2.1 b7 "Simulated Time: The main program includes a loop where each iteration represents one unit of time (a "tick")."
      <- _init  0.56; simulat, one, main, loop, tick, time
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b18 ['1', '2'] vs b14 ['1', '2', '3'] (shared: deliver, order, pick, state)
[Possible conflict] b16 ['0', '1'] vs b14 ['1', '2', '3'] (shared: assign, idle, order, pick, state)

[Failing test] 4.2  test_rider_state_transition.py::test_rider_state_transition
  message: assert not [<order_model.Order object at 0x7d02873fadd0>]
[Executed code during this test]
  rider.Rider._arrive_at_merchant(order)
  rider.Rider.move()
  globalvar._init()
  globalvar.get_value(key, default)
  order_model.Order.__init__(res_pos, cus_pos, created_tick, order_id)
  order_model.Order.mark_completed(tick)
  reads _store: Dict[str, Any] = {}
  reads CELL_SIZE = 100
  reads GRID_CELLS = 8
  reads Point = Tuple[int, int]
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner  0.82; directly, below, above, target, movement, special
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.82; complet, delivery, deliver, pick, state, order
  §2.4 b36 "Supports right-angle turns and straight-line movement."
      <- PathPlanner  0.80; straight, turn, angle, right, movement, path
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner  0.76; horizontal, vertical, movement, special, case, rider
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.4 b37 "Special case handling:"
      <- PathPlanner  0.73; case, special, path, plann
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider._arrive_at_merchant  0.67; arriv, deliver, pick, state, restaurant
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  rider.Rider.move()
  globalvar._init()
  globalvar.get_value(key, default)
  order_model.Order.__init__(res_pos, cus_pos, created_tick, order_id)
  order_model.Order.mark_picking_up()
  order_model.snap_point(point)
  reads _store: Dict[str, Any] = {}
  reads CELL_SIZE = 100
  reads GRID_CELLS = 8
  reads Point = Tuple[int, int]
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner  0.82; directly, below, above, target, movement, special
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.82; complet, delivery, deliver, pick, state, order
  §2.4 b36 "Supports right-angle turns and straight-line movement."
      <- PathPlanner  0.80; straight, turn, angle, right, movement, path
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner  0.76; horizontal, vertical, movement, special, case, rider
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.4 b37 "Special case handling:"
      <- PathPlanner  0.73; case, special, path, plann
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.3 b30 "Keep completed orders in the rider's order list as delivery history."
      <- Rider  0.64; history, complet, delivery, order, rider
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)

[Failing test] 8.1  test_order_completion.py::test_order_completion
  message: assert not [<order_model.Order object at 0x7614c26344f0>]
[Executed code during this test]
  rider.Rider._arrive_at_merchant(order)
  rider.Rider.move()
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  order_model.Order.__init__(res_pos, cus_pos, created_tick, order_id)
  reads _store: Dict[str, Any] = {}
  reads CELL_SIZE = 100
  reads GRID_CELLS = 8
  reads Point = Tuple[int, int]
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner  0.82; directly, below, above, target, movement, special
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.82; complet, delivery, deliver, pick, state, order
  §2.4 b36 "Supports right-angle turns and straight-line movement."
      <- PathPlanner  0.80; straight, turn, angle, right, movement, path
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner  0.76; horizontal, vertical, movement, special, case, rider
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.4 b37 "Special case handling:"
      <- PathPlanner  0.73; case, special, path, plann
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider._arrive_at_merchant  0.67; arriv, deliver, pick, state, restaurant
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b16 0.73, §2.2 b18 0.73, §2.2 b14 0.66, §2.4 b37 0.66, §2.4 b38 0.66, §2.2 b17 0.64, §2.2 b19 0.64, §2.2 b13 0.63
