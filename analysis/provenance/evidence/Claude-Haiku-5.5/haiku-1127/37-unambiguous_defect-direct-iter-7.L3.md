[Failing test] 2.5.2b  test_comprehensive_lottery_system.py::TestResultManager::test_csv_export_format
  message: AssertionError: Header format should be correct
[Executed code during this test]
  lottery_system.services.result_manager.ResultManager.export_to_csv(prizes)
  lottery_system.services.result_manager.ResultManager.get_winners_by_prize(prizes)
  lottery_system.services.result_manager.ResultManager.__init__()
  lottery_system.services.result_manager.ResultManager.add_winner(user, prize)
  lottery_system.services.result_manager.prize_level_rank(prize_name)
  reads _LEVEL_WORDS: list[tuple[str, int]] = [ ("special", 0), ("grand", 0), ("first", 1), ("second", 2), ("third", 3), ("fourth", 4), ("fifth", 5), ("sixth", 6), ]
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b15 "Result export function: supports exporting complete winner list as txt file (path: current directory/awards_result_YYYYMMDD.txt), format as CSV with the relevant winner details."
      <- ResultManager.export_to_csv  0.57; path, yyyymmdd, csv, award, export, txt
  §2.5 b14 "Real-time result display: after each lottery round, displays current round results in winning order; after all rounds completed, summarizes and displays complete winner list by "prize level from high to low" and "winning time order within same prize" (including name, department, prize name)."
      <- ResultManager.get_winners_by_prize  0.50; high, level, low, order, winn, time
  §2.3 b9 "Real-time progress display: dynamically displays "Currently drawing the Xth winner" during lottery, real-time refresh of winning results (format: "Congratulations [Name] ([Department]) for winning [Prize Name]")."
      <- ResultManager.export_to_csv  0.23; winn, format, winner, department, name, prize
  §2.1 b1 "Supports two list loading modes: loading built-in default team building list (containing name, department group information); uploading custom txt list (in a suitable line-based format)."
      <- ResultManager.export_to_csv  0.19; txt, format, group, department, name
  §2.2 b6 "Prize sorting function: adjusts lottery round sequence by inputting serial numbers in command line, defaults to arrangement by addition order."
      <- ResultManager.get_winners_by_prize  0.18; sort, order, prize
  §2.1 b3 "Group information extraction: parses department groups from the list, supports viewing current valid group list and number of people in each group."
      <- ResultManager.export_to_csv  0.17; department, group, current
  §2.1 b2 "List verification function: automatically detects and prompts duplicate names, format error data; supports manually removing invalid data or terminating upload."
      <- ResultManager.export_to_csv  0.17; error, format, name
  §2.3 b7 "Multi-round lottery execution: starts lottery according to configured sequence, each round displays current prize name, quantity, and rule description."
      <- ResultManager.export_to_csv  0.17; sequence, name, current, prize

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.5 b15 0.40, §2.5 b14 0.35, §2.3 b9 0.22, §2.2 b6 0.21, §2.2 b4 0.15, §2.1 b3 0.12, §2.4 b10 0.11, §2.1 b1 0.10
