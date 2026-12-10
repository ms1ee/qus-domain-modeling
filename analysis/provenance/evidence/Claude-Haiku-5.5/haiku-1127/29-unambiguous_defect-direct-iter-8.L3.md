[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (600 == 435)
[Executed code during this test]
  system.init_system()
  rider.Rider.__init__(rider_id)
  globalvar._init()
  globalvar.get_value(key, default)
  path_planner.random_road_point(rng)
  rider.Rider._record(event, order_id)
  reads PARAMS: Dict[str, int] = { "initial_funds": 1000, # starting system funds "recruit_cost": 200, # cost deducted per recruited rider "delivery_fee": 50, # revenue credited per completed delivery "max_riders": 10, # upper bound on the rider...
  reads _store: Dict[str, Any] = {}
  reads Point = Tuple[int, int]
  reads ROAD_POINTS: Tuple[Point, ...] = _build_road_points()
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.68; identifier, position, unique, attribut, current, speed
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.63; delivery, deliver, idle, state, order, rider
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.61; movement, rider
  §2.2 b17 "Picking Up (1) → Delivering (2): When near the restaurant."
      <- Rider  0.57; pick, deliver, restaurant, state, rider
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.56; pick, deliver, assign, idle, special, case
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider  0.54; pick, assign, idle, state, order, rider
  §2.1 b1 "Automatically initialize core parameters on system startup:"
      <- init_system  0.51; parameter, startup, core
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
[Possible conflict] b18 ['0', '2'] vs b17 ['1', '2'] (shared: deliver, logic, state, transition)
[Possible conflict] b18 ['0', '2'] vs b14 ['0', '1', '2'] (shared: deliver, idle, order, state)
[Possible conflict] b18 ['0', '2'] vs b16 ['0', '1'] (shared: idle, logic, order, state, transition)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 30 == 10
[Executed code during this test]
  system.init_system()
  rider.Rider.__init__(rider_id)
  globalvar._init()
  globalvar.get_value(key, default)
  path_planner.random_road_point(rng)
  rider.Rider._record(event, order_id)
  reads PARAMS: Dict[str, int] = { "initial_funds": 1000, # starting system funds "recruit_cost": 200, # cost deducted per recruited rider "delivery_fee": 50, # revenue credited per completed delivery "max_riders": 10, # upper bound on the rider...
  reads _store: Dict[str, Any] = {}
  reads Point = Tuple[int, int]
  reads ROAD_POINTS: Tuple[Point, ...] = _build_road_points()
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.68; identifier, position, unique, attribut, current, speed
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.63; delivery, deliver, idle, state, order, rider
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.61; movement, rider
  §2.2 b17 "Picking Up (1) → Delivering (2): When near the restaurant."
      <- Rider  0.57; pick, deliver, restaurant, state, rider
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.56; pick, deliver, assign, idle, special, case
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider  0.54; pick, assign, idle, state, order, rider
  §2.1 b1 "Automatically initialize core parameters on system startup:"
      <- init_system  0.51; parameter, startup, core
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
[Possible conflict] b18 ['0', '2'] vs b17 ['1', '2'] (shared: deliver, logic, state, transition)
[Possible conflict] b18 ['0', '2'] vs b14 ['0', '1', '2'] (shared: deliver, idle, order, state)
[Possible conflict] b18 ['0', '2'] vs b16 ['0', '1'] (shared: idle, logic, order, state, transition)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  rider.Rider.move()
  order_model.Order.__init__(res_pos, cus_pos)
  globalvar._init()
  globalvar.get_value(key, default)
  order_model.Order.mark_picking_up()
  order_model._validate_point(point, label)
  reads PARAMS: Dict[str, int] = { "initial_funds": 1000, # starting system funds "recruit_cost": 200, # cost deducted per recruited rider "delivery_fee": 50, # revenue credited per completed delivery "max_riders": 10, # upper bound on the rider...
  reads _store: Dict[str, Any] = {}
  reads _id_counter = itertools.count(1)
  reads HALF_CELL: int = CELL_SIZE // 2
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.68; identifier, position, unique, attribut, current, speed
  §2.4 b37 "Special case handling:"
      <- Rider.move  0.67; case, special, handl
  §2.5 b44 "Display of each rider's location, status, and number of assigned orders."
      <- Order  0.65; number, assign, statu, order, rider
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.63; delivery, deliver, idle, state, order, rider
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.61; movement, rider
  §2.2 b17 "Picking Up (1) → Delivering (2): When near the restaurant."
      <- Rider  0.57; pick, deliver, restaurant, state, rider
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.56; pick, deliver, assign, idle, special, case
  §2.3 b23 "User Input Format: `[restaurant_x, restaurant_y, customer_x, customer_y]` (range 0-800)."
      <- Order.__init__  0.55; 800, range, coordinate, restaurant, customer, order
[Possible conflict] b18 ['0', '2'] vs b17 ['1', '2'] (shared: deliver, logic, state, transition)
[Possible conflict] b18 ['0', '2'] vs b14 ['0', '1', '2'] (shared: deliver, idle, order, state)
[Possible conflict] b18 ['0', '2'] vs b23 ['0', '800'] (shared: order)

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.4 b38 0.52, §2.2 b13 0.51, §2.2 b18 0.51, §2.4 b37 0.50, §2.2 b19 0.50, §2.2 b16 0.49, §2.2 b14 0.48, §2.2 b20 0.45
