[Failing test] 2.5.2b  test_comprehensive_lottery_system.py::TestResultManager::test_csv_export_format
  message: AssertionError: Header format should be correct
[Executed code during this test]
  lottery_system.services.result_manager.ResultManager.export_to_csv(prizes)
  lottery_system.services.result_manager.ResultManager._ordered_winners(prizes)
  lottery_system.models.Prize.level()
  lottery_system.models.prize_level(name)
  lottery_system.services.result_manager.ResultManager.__init__()
  lottery_system.services.result_manager.ResultManager.add_winner(user, prize)
  reads UNLEVELED_PRIZE = 99
  reads _LEVEL_WORDS = { "first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6, "seventh": 7, "eighth": 8, "ninth": 9, "tenth": 10, }
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b15 "Result export function: supports exporting complete winner list as txt file (path: current directory/awards_result_YYYYMMDD.txt), format as CSV with the relevant winner details."
      <- ResultManager.export_to_csv  0.47; path, csv, file, export, txt, format
  §2.5 b14 "Real-time result display: after each lottery round, displays current round results in winning order; after all rounds completed, summarizes and displays complete winner list by "prize level from high to low" and "winning time order within same prize" (including name, department, prize name)."
      <- ResultManager.export_to_csv  0.37; level, order, winn, time, winner, department
  §2.3 b9 "Real-time progress display: dynamically displays "Currently drawing the Xth winner" during lottery, real-time refresh of winning results (format: "Congratulations [Name] ([Department]) for winning [Prize Name]")."
      <- ResultManager.export_to_csv  0.28; winn, time, format, winner, department, name
  §2.3 b7 "Multi-round lottery execution: starts lottery according to configured sequence, each round displays current prize name, quantity, and rule description."
      <- Prize  0.21; quantity, sequence, name, prize
  §2.2 b4 "Prize library management: supports preset prize library (e.g., "Third Prize - Movie Tickets", "Second Prize - Shopping Cards", "First Prize - 1 Day Annual Leave") and custom prize addition (input prize name, quantity, associated lottery person)."
      <- Prize  0.18; preset, associat, quantity, name, prize
  §2.4 b13 "Anti-duplication verification: system maintains winner list in real time, ensuring the same person cannot win repeatedly (regardless of prize type)."
      <- ResultManager.export_to_csv  0.18; win, time, winner, prize
  §2.2 b6 "Prize sorting function: adjusts lottery round sequence by inputting serial numbers in command line, defaults to arrangement by addition order."
      <- ResultManager._ordered_winners  0.18; sort, order, prize
  §2.1 b2 "List verification function: automatically detects and prompts duplicate names, format error data; supports manually removing invalid data or terminating upload."
      <- ResultManager.export_to_csv  0.17; error, format, name

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.5 b15 0.39, §2.5 b14 0.33, §2.3 b9 0.25, §2.2 b6 0.17, §2.4 b13 0.16, §2.2 b4 0.12, §2.3 b7 0.10, §2.1 b3 0.09
