[Failing test] 2.5.2b  test_comprehensive_lottery_system.py::TestResultManager::test_csv_export_format
  message: AssertionError: Header format should be correct
[Executed code during this test]
  lottery_system.services.result_manager.ResultManager.export_to_csv(prizes)
  lottery_system.services.result_manager.ResultManager.__init__()
  lottery_system.services.result_manager.ResultManager.add_winner(user, prize)
  lottery_system.services.result_manager.ResultManager.get_winners_by_prize(prizes)
  lottery_system.services.result_manager.Winner.__init__(user, prize_name, order)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b15 "Result export function: supports exporting complete winner list as txt file (path: current directory/awards_result_YYYYMMDD.txt), format as CSV with the relevant winner details."
      <- ResultManager.export_to_csv  0.42; path, csv, award, export, txt, winner
  §2.1 b1 "Supports two list loading modes: loading built-in default team building list (containing name, department group information); uploading custom txt list (in a suitable line-based format)."
      <- ResultManager.export_to_csv  0.15; txt, department, group, name

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.5 b15 0.32, §2.2 b6 0.14, §2.4 b11 0.06, §2.1 b1 0.06, §2.3 b9 0.05, §2.2 b4 0.04, §2.2 b5 0.04, §2.4 b12 0.03
