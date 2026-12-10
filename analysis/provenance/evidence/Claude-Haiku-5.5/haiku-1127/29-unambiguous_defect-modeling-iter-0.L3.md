[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (600 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  globalvar._init()
  globalvar.get_current_tick()
  globalvar.set_value(key, value)
  grid.is_street_point(x, y)
  grid.lattice_points()
  reads _global_dict = {}
  reads CELL_SIZE = 100
  reads LATTICE_STEP = 50
  reads MAP_SIZE = 800
[PRD items linked to the executed code]  (strength; shared terms)
  §2.1 b5 "System Running State: True (to control the main execution loop)"
      <- SystemManager  0.63; runn, control, main, loop, state, core
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.63; delivery, deliver, idle, state, order, rider
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.1 b10 "Recruitment Cost: a fixed cost per rider (deducted from system funds)."
      <- SystemManager  0.61; deduct, cost, fund, recruitment, rider
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.61; movement, rider
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.57; identifier, unique, attribut, current, speed, rider
  §2.5 b42 "Display of the current system fund balance."
      <- SystemManager  0.57; current, fund, display
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.56; pick, deliver, assign, idle, special, case
[Possible conflict] b18 ['0', '2'] vs b14 ['0', '1', '2'] (shared: deliver, idle, order, state)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 100 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  globalvar._init()
  globalvar.get_current_tick()
  globalvar.set_value(key, value)
  grid.is_street_point(x, y)
  grid.lattice_points()
  reads _global_dict = {}
  reads CELL_SIZE = 100
  reads LATTICE_STEP = 50
  reads MAP_SIZE = 800
[PRD items linked to the executed code]  (strength; shared terms)
  §2.1 b5 "System Running State: True (to control the main execution loop)"
      <- SystemManager  0.63; runn, control, main, loop, state, core
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.63; delivery, deliver, idle, state, order, rider
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.1 b10 "Recruitment Cost: a fixed cost per rider (deducted from system funds)."
      <- SystemManager  0.61; deduct, cost, fund, recruitment, rider
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.61; movement, rider
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.57; identifier, unique, attribut, current, speed, rider
  §2.5 b42 "Display of the current system fund balance."
      <- SystemManager  0.57; current, fund, display
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.56; pick, deliver, assign, idle, special, case
[Possible conflict] b18 ['0', '2'] vs b14 ['0', '1', '2'] (shared: deliver, idle, order, state)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 100 == 20
[Executed code during this test]
  rider.Rider._advance()
  order_model.Order.__init__(res_pos, cus_pos)
  order_model._validate_point(point, label)
  rider.Rider.move()
  globalvar._init()
  globalvar.get_current_tick()
  reads _global_dict = {}
  reads CELL_OFFSET = CELL_SIZE // 2
  reads CELL_SIZE = 100
  reads GRID_SIZE = 8
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b37 "Special case handling:"
      <- Rider._advance  0.73; case, special, path, plann
  §2.3 b29 "Order completion handling:"
      <- Order.__init__  0.68; completion, order
  §2.6 b56 "Input validation and error handling:"
      <- _validate_point  0.65; error, valid, input
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.63; taken, distance, start, assign, time, restaurant
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider.move  0.63; delivery, deliver, idle, state, order, rider
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.61; movement, rider
  §2.3 b23 "User Input Format: `[restaurant_x, restaurant_y, customer_x, customer_y]` (range 0-800)."
      <- Order.__init__  0.59; 800, range, restaurant, customer, input, order
  §2.6 b58 "Input format validation (integer type)."
      <- _validate_point  0.58; integer, valid, error, input
[Possible conflict] b18 ['0', '2'] vs b23 ['0', '800'] (shared: order)

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b18 0.44, §2.4 b37 0.43, §2.2 b13 0.43, §2.2 b19 0.43, §2.2 b14 0.42, §2.2 b16 0.42, §2.2 b17 0.39, §2.5 b42 0.39
