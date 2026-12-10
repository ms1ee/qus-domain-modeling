[Failing test] 2.5.2b  test_comprehensive_lottery_system.py::TestResultManager::test_csv_export_format
  message: AssertionError: Header format should be correct
[Executed code during this test]
  lottery_system.services.result_manager.ResultManager.export_to_csv(prizes)
  lottery_system.services.result_manager.ResultManager.get_winners_by_prize(prizes)
  lottery_system.models.Prize.__post_init__()
  lottery_system.models.parse_level_from_name(name)
  lottery_system.services.result_manager.ResultManager.__init__()
  lottery_system.services.result_manager.ResultManager.add_winner(user, prize)
  reads DEFAULT_LEVEL = 99
  reads _LEVEL_WORDS = { "first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, }
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b15 "Result export function: supports exporting complete winner list as txt file (path: current directory/awards_result_YYYYMMDD.txt), format as CSV with the relevant winner details."
      <- ResultManager.export_to_csv  0.69; path, yyyymmdd, csv, award, file, directory
  §2.5 b14 "Real-time result display: after each lottery round, displays current round results in winning order; after all rounds completed, summarizes and displays complete winner list by "prize level from high to low" and "winning time order within same prize" (including name, department, prize name)."
      <- ResultManager.get_winners_by_prize  0.51; high, level, low, order, winn, time
  §2.3 b7 "Multi-round lottery execution: starts lottery according to configured sequence, each round displays current prize name, quantity, and rule description."
      <- Prize  0.41; description, quantity, sequence, round, rule, name
  §2.4 b10 "Basic filtering logic: during each lottery round, automatically excludes previous winners and members of current prize's "avoidance groups"."
      <- Prize  0.24; member, group, round, rule, prize, lottery
  §2.3 b9 "Real-time progress display: dynamically displays "Currently drawing the Xth winner" during lottery, real-time refresh of winning results (format: "Congratulations [Name] ([Department]) for winning [Prize Name]")."
      <- ResultManager.export_to_csv  0.23; winn, time, winner, department, name, prize
  §2.1 b3 "Group information extraction: parses department groups from the list, supports viewing current valid group list and number of people in each group."
      <- Prize  0.23; number, department, group
  §2.2 b6 "Prize sorting function: adjusts lottery round sequence by inputting serial numbers in command line, defaults to arrangement by addition order."
      <- ResultManager.get_winners_by_prize  0.21; sort, order, configur, prize, lottery
  §2.2 b5 "Group avoidance rule configuration: sets "avoidance groups" for each prize (e.g., prize "Technology Department Exclusive Coupon" needs to avoid "Product Department" group), supports multiple group selection."
      <- Prize  0.21; avoid, group, department, rule, prize

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.5 b15 0.39, §2.5 b14 0.33, §2.3 b9 0.25, §2.2 b6 0.17, §2.4 b13 0.16, §2.2 b4 0.12, §2.3 b7 0.10, §2.1 b3 0.09
