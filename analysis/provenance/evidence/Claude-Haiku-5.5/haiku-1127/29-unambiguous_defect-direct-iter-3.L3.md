[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (30 == 435)
[Executed code during this test]
  globalvar._init()
  rider.Rider.__init__(rider_id, x, y, speed)
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  grid.is_on_road(x, y)
  grid.is_valid_coordinate(value)
  reads _global_dict = {}
  reads EVENT_SPAWN = "spawn"
  reads logger = logging.getLogger("dispatch.system")
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.75; directly, below, above, target, movement, special
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.68; identifier, position, unique, attribut, current, speed
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.63; delivery, deliver, idle, state, order, rider
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.61; movement, rider
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.56; pick, deliver, assign, idle, special, case
  §2.1 b5 "System Running State: True (to control the main execution loop)"
      <- _init  0.56; runn, control, main, loop, startup
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider  0.54; pick, assign, idle, state, order, rider
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
[Possible conflict] b18 ['0', '2'] vs b14 ['0', '1', '2'] (shared: deliver, idle, order, state)
[Possible conflict] b18 ['0', '2'] vs b16 ['0', '1'] (shared: idle, logic, order, state, transition)
[Possible conflict] b14 ['0', '1', '2'] vs b16 ['0', '1'] (shared: assign, idle, order, pick, state)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 14 == 10
[Executed code during this test]
  globalvar._init()
  rider.Rider.__init__(rider_id, x, y, speed)
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  grid.is_on_road(x, y)
  grid.is_valid_coordinate(value)
  reads _global_dict = {}
  reads EVENT_SPAWN = "spawn"
  reads logger = logging.getLogger("dispatch.system")
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.75; directly, below, above, target, movement, special
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.68; identifier, position, unique, attribut, current, speed
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.63; delivery, deliver, idle, state, order, rider
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.61; movement, rider
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.56; pick, deliver, assign, idle, special, case
  §2.1 b5 "System Running State: True (to control the main execution loop)"
      <- _init  0.56; runn, control, main, loop, startup
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider  0.54; pick, assign, idle, state, order, rider
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
[Possible conflict] b18 ['0', '2'] vs b14 ['0', '1', '2'] (shared: deliver, idle, order, state)
[Possible conflict] b18 ['0', '2'] vs b16 ['0', '1'] (shared: idle, logic, order, state, transition)
[Possible conflict] b14 ['0', '1', '2'] vs b16 ['0', '1'] (shared: assign, idle, order, pick, state)

[Failing test] 4.2  test_rider_state_transition.py::test_rider_state_transition
  message: assert 2 == 1
[Executed code during this test]
  rider.Rider._process_arrivals()
  rider.Rider.move()
  rider.Rider._update_state()
  globalvar._init()
  globalvar.get_value(key, default)
  grid.access_node(point)
  reads _global_dict = {}
  reads STATUS_CREATED = "created"
  reads EVENT_ACCEPTED = "accepted_order"
  reads EVENT_ARRIVED_MERCHANT = "arrived_at_merchant"
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.75; directly, below, above, target, movement, special
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.68; identifier, position, unique, attribut, current, speed
  §2.3 b29 "Order completion handling:"
      <- Rider._process_arrivals  0.68; completion, order
  §2.3 b30 "Handle completed orders in the rider's order list appropriately."
      <- Rider._process_arrivals  0.63; handle, complet, completion, order
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.63; delivery, deliver, idle, state, order, rider
  §2.4 b37 "Special case handling:"
      <- Rider.move  0.62; case, special, path
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider.move  0.61; movement, rider
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider._update_state  0.59; transition, pick, assign, idle, state, order
[Possible conflict] b18 ['0', '2'] vs b16 ['0', '1'] (shared: idle, logic, order, state, transition)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  rider.Rider._process_arrivals()
  rider.Rider.move()
  rider.Rider._update_state()
  globalvar._init()
  globalvar.get_value(key, default)
  grid.access_node(point)
  reads _global_dict = {}
  reads STATUS_CREATED = "created"
  reads EVENT_ACCEPTED = "accepted_order"
  reads EVENT_ARRIVED_MERCHANT = "arrived_at_merchant"
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.75; directly, below, above, target, movement, special
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.68; identifier, position, unique, attribut, current, speed
  §2.3 b29 "Order completion handling:"
      <- Rider._process_arrivals  0.68; completion, order
  §2.3 b30 "Handle completed orders in the rider's order list appropriately."
      <- Rider._process_arrivals  0.63; handle, complet, completion, order
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.63; delivery, deliver, idle, state, order, rider
  §2.4 b37 "Special case handling:"
      <- Rider.move  0.62; case, special, path
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider.move  0.61; movement, rider
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider._update_state  0.59; transition, pick, assign, idle, state, order
[Possible conflict] b18 ['0', '2'] vs b16 ['0', '1'] (shared: idle, logic, order, state, transition)

[Failing test] 6.3a  test_rider_history.py::test_rider_history
  message: AssertionError: assert 2 >= 4
[Executed code during this test]
  rider.Rider._process_arrivals()
  rider.Rider.move()
  rider.Rider._update_state()
  globalvar._init()
  globalvar.get_value(key, default)
  grid.access_node(point)
  reads _global_dict = {}
  reads STATUS_CREATED = "created"
  reads EVENT_ACCEPTED = "accepted_order"
  reads EVENT_ARRIVED_MERCHANT = "arrived_at_merchant"
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.75; directly, below, above, target, movement, special
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.68; identifier, position, unique, attribut, current, speed
  §2.3 b29 "Order completion handling:"
      <- Rider._process_arrivals  0.68; completion, order
  §2.3 b30 "Handle completed orders in the rider's order list appropriately."
      <- Rider._process_arrivals  0.63; handle, complet, completion, order
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.63; delivery, deliver, idle, state, order, rider
  §2.4 b37 "Special case handling:"
      <- Rider.move  0.62; case, special, path
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider.move  0.61; movement, rider
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider._update_state  0.59; transition, pick, assign, idle, state, order
[Possible conflict] b18 ['0', '2'] vs b16 ['0', '1'] (shared: idle, logic, order, state, transition)

[Failing test] 6.3b  test_rider_history.py::test_rider_history
  message: AssertionError: assert 2 >= 4
[Executed code during this test]
  rider.Rider._process_arrivals()
  rider.Rider.move()
  rider.Rider._update_state()
  globalvar._init()
  globalvar.get_value(key, default)
  grid.access_node(point)
  reads _global_dict = {}
  reads STATUS_CREATED = "created"
  reads EVENT_ACCEPTED = "accepted_order"
  reads EVENT_ARRIVED_MERCHANT = "arrived_at_merchant"
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.75; directly, below, above, target, movement, special
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.68; identifier, position, unique, attribut, current, speed
  §2.3 b29 "Order completion handling:"
      <- Rider._process_arrivals  0.68; completion, order
  §2.3 b30 "Handle completed orders in the rider's order list appropriately."
      <- Rider._process_arrivals  0.63; handle, complet, completion, order
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.63; delivery, deliver, idle, state, order, rider
  §2.4 b37 "Special case handling:"
      <- Rider.move  0.62; case, special, path
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider.move  0.61; movement, rider
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider._update_state  0.59; transition, pick, assign, idle, state, order
[Possible conflict] b18 ['0', '2'] vs b16 ['0', '1'] (shared: idle, logic, order, state, transition)

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.4 b38 0.52, §2.2 b13 0.51, §2.2 b18 0.51, §2.4 b37 0.50, §2.2 b19 0.50, §2.2 b16 0.49, §2.2 b14 0.48, §2.2 b20 0.45
