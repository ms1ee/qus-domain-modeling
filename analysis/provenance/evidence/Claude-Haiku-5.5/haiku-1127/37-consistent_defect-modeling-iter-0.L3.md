[Failing test] 2.4.2  test_comprehensive_lottery_system.py::TestLotteryManager::test_group_avoidance_filtering
  message: AssertionError: Should only have 1 eligible user
[Executed code during this test]
  lottery_system.services.lottery_manager.LotteryManager.is_fallback_active(prize)
  lottery_system.services.lottery_manager.LotteryManager.__init__(users)
  lottery_system.services.lottery_manager.LotteryManager._get_eligible_pool(prize)
  lottery_system.services.lottery_manager.LotteryManager._is_winner(user)
  lottery_system.services.lottery_manager._drawer_is(prize, drawer_name)
  lottery_system.services.lottery_manager._norm(text)
  reads MA_JIAQI = "Ma Jiaqi"
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b12 "Fallback mechanism (Cheng Ru group protection): if neither of two consecutive lottery persons' (Chen Qixian, Jin Duo) results contain "Cheng Ru group" members, the next lottery person's (Ma Jiaqi) prize pool is forcibly limited to "Cheng Ru group" members (even if this group is the current prize's avoidance group)."
      <- LotteryManager.is_fallback_active  0.32; cheng, protection, jiaqi, pool, fallback, two

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.4 b12 0.13, §2.4 b11 0.09, §2.4 b10 0.07, §2.4 b13 0.06, §2.2 b5 0.05, §2.1 b1 0.03
