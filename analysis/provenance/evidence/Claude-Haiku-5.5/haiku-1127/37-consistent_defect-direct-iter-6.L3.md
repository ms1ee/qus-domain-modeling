[Failing test] 2.4.4  test_chenru_group_guarantee.py::test_chenru_group_guarantee_mechanism
  message: assert False
[Executed code during this test]
  lottery_system.services.lottery_manager.LotteryManager._get_eligible_pool(prize)
  lottery_system.services.lottery_manager.LotteryManager.__init__(users, rng)
  lottery_system.services.lottery_manager.LotteryManager._candidates()
  lottery_system.services.lottery_manager.LotteryManager._cheng_ru_protection_active()
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b11 "Special lottery person rules: when lottery person is specified as "Li Bin", only filters previous winners, does not apply "avoidance groups" rules."
      <- LotteryManager._get_eligible_pool  0.47; bin, filter, previou, avoidance, group, winner
  §2.4 b10 "Basic filtering logic: during each lottery round, automatically excludes previous winners and members of current prize's "avoidance groups", with no exceptions for any lottery person."
      <- LotteryManager._get_eligible_pool  0.45; exclud, filter, previou, member, avoidance, group
  §2.4 b12 "Fallback mechanism (Cheng Ru group protection): if neither of two consecutive lottery persons' (Chen Qixian, Jin Duo) results contain "Cheng Ru group" members, the next lottery person's (Ma Jiaqi) prize pool is forcibly limited to "Cheng Ru group" members (even if this group is the current prize's avoidance group)."
      <- LotteryManager._get_eligible_pool  0.44; cheng, protection, jiaqi, next, pool, limit
  §2.2 b5 "Group avoidance rule configuration: sets "avoidance groups" for each prize (e.g., prize "Technology Department Exclusive Coupon" needs to avoid "Product Department" group); members of avoidance groups remain eligible but are drawn after other members, supports multiple group selection."
      <- LotteryManager._get_eligible_pool  0.42; avoid, eligible, drawn, but, other, member

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.4 b12 0.26, §2.4 b11 0.26, §2.4 b10 0.23, §2.2 b5 0.21, §2.4 b13 0.14, §2.3 b9 0.07, §2.5 b14 0.03
