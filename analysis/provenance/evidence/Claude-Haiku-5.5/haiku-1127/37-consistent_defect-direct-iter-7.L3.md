[Failing test] 2.4.2  test_comprehensive_lottery_system.py::TestLotteryManager::test_group_avoidance_filtering
  message: AssertionError: Should only have 1 eligible user
[Executed code during this test]
  lottery_system.services.lottery_manager.LotteryManager._get_eligible_pool(prize)
  lottery_system.services.lottery_manager.LotteryManager.__init__(users)
  lottery_system.services.lottery_manager.LotteryManager._build_pool(prize)
  lottery_system.services.lottery_manager.LotteryManager._candidates()
  lottery_system.services.lottery_manager.LotteryManager._drawer_is(prize, drawer)
  lottery_system.services.lottery_manager.LotteryManager._is_avoided(user, prize)
  reads LI_BIN = "Li Bin"
  reads MA_JIAQI = "Ma Jiaqi"
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b11 "Special lottery person rules: when lottery person is specified as "Li Bin", only filters previous winners, does not apply "avoidance groups" rules."
      <- LotteryManager._get_eligible_pool  0.55; special, bin, previou, avoidance, group, rule
  §2.4 b10 "Basic filtering logic: during each lottery round, automatically excludes previous winners and members of current prize's "avoidance groups", with no exceptions for any lottery person."
      <- LotteryManager._get_eligible_pool  0.40; exclud, previou, member, avoidance, group, rule
  §2.4 b12 "Fallback mechanism (Cheng Ru group protection): if neither of two consecutive lottery persons' (Chen Qixian, Jin Duo) results contain "Cheng Ru group" members, the next lottery person's (Ma Jiaqi) prize pool is forcibly limited to "Cheng Ru group" members (even if this group is the current prize's avoidance group)."
      <- LotteryManager  0.38; cheng, duo, chen, qixian, fallback, jin
  §2.2 b5 "Group avoidance rule configuration: sets "avoidance groups" for each prize (e.g., prize "Technology Department Exclusive Coupon" needs to avoid "Product Department" group); members of avoidance groups remain eligible but are drawn after other members, supports multiple group selection."
      <- LotteryManager._get_eligible_pool  0.36; eligible, remain, but, other, member, avoidance
  §2.4 b13 "Anti-duplication verification: system maintains winner list in real time, ensuring the same person cannot win repeatedly (regardless of prize type)."
      <- ResultManager  0.21; maintain, real, time, winner

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.4 b12 0.26, §2.4 b11 0.26, §2.4 b10 0.23, §2.2 b5 0.21, §2.4 b13 0.14, §2.3 b9 0.07, §2.5 b14 0.03
