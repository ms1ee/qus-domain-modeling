[Failing test] 2.5.2b  test_comprehensive_lottery_system.py::TestResultManager::test_csv_export_format
  message: AssertionError: Header format should be correct
[Executed code during this test]
  lottery_system.services.result_manager.ResultManager.export_to_csv(prizes)
  lottery_system.services.result_manager.ResultManager.get_winners_by_prize(prizes)
  lottery_system.models.Prize.__post_init__()
  lottery_system.models.Prize.level_rank()
  lottery_system.models.User.__post_init__()
  lottery_system.models.level_label_from_rank(rank)
  reads CUSTOM_LEVEL_RANK = 99
  reads _LEVEL_KEYWORDS = [ (0, "Special Prize", ("special", "grand", "特等")), (1, "First Prize", ("first", "一等")), (2, "Second Prize", ("second", "二等")), (3, "Third Prize", ("third", "三等")), (4, "Fourth Prize", ("fourth", "四等")), (5, "Fifth Priz...
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b15 "Result export function: supports exporting complete winner list as txt file (path: current directory/awards_result_YYYYMMDD.txt), format as CSV with the relevant winner details."
      <- ResultManager.export_to_csv  0.42; path, csv, award, export, txt, winner
  §2.3 b7 "Multi-round lottery execution: starts lottery according to configured sequence, each round displays current prize name, quantity, and rule description."
      <- Prize  0.41; description, quantity, sequence, round, rule, name
  §2.5 b14 "Real-time result display: after each lottery round, displays current round results in winning order; after all rounds completed, summarizes and displays complete winner list by "prize level from high to low" and "winning time order within same prize" (including name, department, prize name)."
      <- ResultManager.get_winners_by_prize  0.28; level, order, time, winner, name, prize
  §2.3 b9 "Real-time progress display: dynamically displays "Currently drawing the Xth winner" during lottery, real-time refresh of winning results (format: "Congratulations [Name] ([Department]) for winning [Prize Name]")."
      <- ResultManager.get_winners_by_prize  0.22; draw, time, winner, name, prize
  §2.2 b6 "Prize sorting function: adjusts lottery round sequence by inputting serial numbers in command line, defaults to arrangement by addition order."
      <- Prize  0.21; sequence, number, round, prize, lottery
  §2.4 b13 "Anti-duplication verification: system maintains winner list in real time, ensuring the same person cannot win repeatedly (regardless of prize type)."
      <- ResultManager.get_winners_by_prize  0.18; win, time, winner, prize
  §2.2 b4 "Prize library management: supports preset prize library (e.g., "Third Prize - Movie Tickets", "Second Prize - Shopping Cards", "First Prize - 1 Day Annual Leave") and custom prize addition (input prize name, quantity, associated lottery person)."
      <- _LEVEL_KEYWORDS  0.18; third, first, second, prize
  §2.2 b5 "Group avoidance rule configuration: sets "avoidance groups" for each prize (e.g., prize "Technology Department Exclusive Coupon" needs to avoid "Product Department" group), supports multiple group selection."
      <- Prize  0.18; avoid, group, rule, prize

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.5 b15 0.34, §2.3 b9 0.32, §2.3 b7 0.21, §2.4 b13 0.21, §2.5 b14 0.20, §2.2 b6 0.15, §2.1 b1 0.10, §2.2 b4 0.10
