[Failing test] 2.5.2b  test_comprehensive_lottery_system.py::TestResultManager::test_csv_export_format
  message: AssertionError: Header format should be correct
[Executed code during this test]
  lottery_system.services.result_manager.ResultManager.export_to_csv(prizes, directory)
  lottery_system.services.result_manager.ResultManager.__init__()
  lottery_system.services.result_manager.ResultManager.add_winner(user, prize)
  lottery_system.services.result_manager.ResultManager.get_winners_by_prize(prizes)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b15 "Result export function: supports exporting complete winner list as txt file (path: current directory/awards_result_YYYYMMDD.txt), format as CSV."
      <- ResultManager.export_to_csv  0.73; path, yyyymmdd, csv, award, directory, export
  §2.5 b14 "Real-time result display: after each lottery round, displays current round results in winning order; after all rounds completed, summarizes and displays complete winner list (including name, department, prize name)."
      <- ResultManager  0.22; order, winn, winner
  §2.1 b1 "Supports two list loading modes: loading built-in default team building list (containing name, department group information); uploading custom txt list (format: each line "Name,Department Group", e.g., "Zhang San,Technology Department")."
      <- ResultManager.export_to_csv  0.16; default, txt, department, name

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.5 b15 0.46, §2.5 b14 0.23, §2.3 b9 0.12, §2.3 b8 0.12, §2.1 b3 0.09, §2.1 b2 0.06, §2.1 b1 0.05, §2.4 b11 0.04
