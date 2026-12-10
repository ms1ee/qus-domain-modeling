[Failing test] 2.5.2b  test_comprehensive_lottery_system.py::TestResultManager::test_csv_export_format
  message: AssertionError: Header format should be correct
[Executed code during this test]
  lottery_system.services.result_manager.ResultManager.export_to_csv(prizes)
  lottery_system.models.Prize.__post_init__()
  lottery_system.services.result_manager.ResultManager.__init__()
  lottery_system.services.result_manager.ResultManager._sorted_prize_names(prizes)
  lottery_system.services.result_manager.ResultManager.add_winner(user, prize)
  lottery_system.services.result_manager.ResultManager.get_winners_by_prize(prizes)
  reads _LEVEL_KEYWORDS = [ ("special", 0), ("grand", 1), ("first", 2), ("second", 3), ("third", 4), ("fourth", 5), ("fifth", 6), ("sixth", 7), ]
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b15 "Result export function: supports exporting complete winner list as txt file (path: current directory/awards_result_YYYYMMDD.txt), format as CSV with the relevant winner details."
      <- ResultManager.export_to_csv  0.42; path, csv, award, export, txt, winner
  §2.5 b14 "Real-time result display: after each lottery round, displays current round results in winning order; after all rounds completed, summarizes and displays complete winner list by "prize level from high to low" and "winning time order within same prize" (including name, department, prize name)."
      <- ResultManager.export_to_csv  0.23; order, time, winner, department, name, prize
  §2.4 b13 "Anti-duplication verification: system maintains winner list in real time, ensuring the same person cannot win repeatedly (regardless of prize type)."
      <- ResultManager.export_to_csv  0.18; win, time, winner, prize
  §2.3 b9 "Real-time progress display: dynamically displays "Currently drawing the Xth winner" during lottery, real-time refresh of winning results (format: "Congratulations [Name] ([Department]) for winning [Prize Name]")."
      <- ResultManager.export_to_csv  0.17; time, winner, department, name, prize
  §2.2 b4 "Prize library management: supports preset prize library (e.g., "Third Prize - Movie Tickets", "Second Prize - Shopping Cards", "First Prize - 1 Day Annual Leave") and custom prize addition (input prize name, quantity, associated lottery person)."
      <- _LEVEL_KEYWORDS  0.16; third, second, first

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.5 b15 0.35, §2.3 b9 0.31, §2.5 b14 0.29, §2.4 b13 0.23, §2.2 b6 0.20, §2.2 b4 0.11, §2.3 b7 0.09, §2.1 b1 0.05
