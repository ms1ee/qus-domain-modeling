[Failing test] 2.5.2b  test_comprehensive_lottery_system.py::TestResultManager::test_csv_export_format
  message: AssertionError: Header format should be correct
[Executed code during this test]
  lottery_system.services.result_manager.ResultManager.export_to_csv(prizes, path)
  lottery_system.models.Prize.__init__(name, quantity, avoid_groups, associated_drawer)
  lottery_system.models.Prize.__str__()
  lottery_system.models.User.__init__(name, department)
  lottery_system.services.result_manager.ResultManager.__init__()
  lottery_system.services.result_manager.ResultManager.add_winner(user, prize)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b15 "Result export function: supports exporting complete winner list as txt file (path: current directory/awards_result_YYYYMMDD.txt), format as CSV."
      <- ResultManager.export_to_csv  0.50; path, csv, award, export, txt, winner
  §2.3 b7 "Multi-round lottery execution: starts lottery according to configured sequence, each round displays current prize name, quantity, and rule description."
      <- Prize  0.35; description, quantity, sequence, rule, name, prize
  §2.2 b5 "Group avoidance rule configuration: sets "avoidance groups" for each prize (e.g., prize "Technology Department Exclusive Coupon" needs to avoid "Product Department" group), supports multiple group selection."
      <- Prize  0.24; avoid, avoidance, group, rule, prize
  §2.4 b11 "Special lottery person rules: when lottery person is specified as "Li Bin", only filters previous winners, does not apply "avoidance groups" rules."
      <- Prize  0.17; avoidance, group, rule
  §2.1 b3 "Group information extraction: parses department groups from the list, supports viewing current valid group list and number of people in each group."
      <- Prize  0.17; number, group
  §2.5 b14 "Real-time result display: after each lottery round, displays current round results in winning order; after all rounds completed, summarizes and displays complete winner list (including name, department, prize name)."
      <- ResultManager.export_to_csv  0.17; department, winner, name, prize
  §2.2 b6 "Prize sorting function: adjusts lottery round sequence by inputting serial numbers in command line, defaults to arrangement by addition order."
      <- Prize  0.16; sequence, number, prize

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.5 b15 0.36, §2.3 b7 0.21, §2.5 b14 0.18, §2.2 b6 0.15, §2.1 b3 0.12, §2.3 b9 0.10, §2.2 b5 0.09, §2.4 b11 0.03
