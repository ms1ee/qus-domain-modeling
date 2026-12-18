"""Game lobby: main menu, battle management, history, analysis center and system settings."""
import os
import time

from data.analytics import AnalyticsCenter
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame

LAST_GAME_KEY = "last_unfinished_game_id"
GAME_OPTIONS = {"1": ("gomoku", "五子棋", GomokuGame), "2": ("xiangqi", "中国象棋", XiangqiGame)}
GAME_BY_TYPE = {"gomoku": ("五子棋", GomokuGame), "xiangqi": ("中国象棋", XiangqiGame)}
EXPORT_DIR = os.path.join(os.getcwd(), "exports")


class GameLobby:
    def __init__(self, db_manager, config_manager, input_func=input, output_func=print):
        self.db = db_manager
        self.config = config_manager
        self.input_func = input_func
        self.output_func = output_func
        self.players = PlayerManager(db_manager)
        self.analytics = AnalyticsCenter(db_manager)
        self.active_game = None
        self.running = True

    # ---- basic io ----
    def _ask(self, prompt):
        return (self.input_func(prompt) or "").strip()

    def _say(self, text=""):
        self.output_func(text)

    # ---- main loop ----
    def run(self):
        try:
            self._check_unfinished_on_startup()
            while self.running:
                self._show_main_menu()
                choice = self._ask("请输入功能编号 (1-5，系统设置输入 s): ")
                if choice == "1":
                    self.start_new_battle()
                elif choice == "2":
                    self.continue_battle()
                elif choice == "3":
                    self.view_history()
                elif choice == "4":
                    self.analysis_center()
                elif choice == "5":
                    self.exit_system()
                elif choice.lower() == "s":
                    self.system_config()
                else:
                    self._say("输入错误：请输入 1 到 5 之间的数字")
        except (EOFError, KeyboardInterrupt):
            self._say("\n检测到中断，正在保存状态...")
        finally:
            self._persist_exit_state()

    def _show_main_menu(self):
        self._say("")
        self._say("==== 棋类对战与数据统计系统 ====")
        self._say("1. 开始新对局")
        self._say("2. 继续对局")
        self._say("3. 查看历史数据")
        self._say("4. 数据分析中心")
        self._say("5. 退出系统")
        self._say("(输入 s 进入系统设置)")

    def _check_unfinished_on_startup(self):
        rec = self._last_unfinished_record()
        if rec is not None:
            self._say(f"检测到上次退出时未完成的对局 #{rec['game_id']}"
                      f"（{GAME_BY_TYPE[rec['game_type']][0]}），可通过 '继续对局' 恢复。")

    def _last_unfinished_record(self):
        gid = self.db.get_state(LAST_GAME_KEY)
        if gid is None:
            return None
        try:
            rec = self.db.get_game(int(gid))
        except ValueError:
            return None
        if rec is not None and rec["status"] == "ongoing":
            return rec
        return None

    def _persist_exit_state(self):
        """Record unfinished battles at exit so they can be resumed later."""
        game = self.active_game
        if game is not None and game.game_id is not None and not game.finished:
            game.flush()
            self.db.set_state(LAST_GAME_KEY, str(game.game_id))
            return
        ongoing = self.db.list_games(status="ongoing")
        if ongoing:
            self.db.set_state(LAST_GAME_KEY, str(ongoing[0]["game_id"]))
        else:
            self.db.clear_state(LAST_GAME_KEY)

    def exit_system(self):
        self.running = False
        self._say("感谢使用，再见！")

    # ---- battles ----
    def start_new_battle(self):
        option = self._choose_game_option()
        if option is None:
            return
        _, name, cls = option
        self._say(f"已选择: {name}")
        p1 = self._choose_player("先手（黑子 / 红方）")
        if p1 is None:
            return
        p2 = self._choose_player("后手（白子 / 黑方）", exclude=p1)
        if p2 is None:
            return
        game = cls(p1, p2, self.db, self.config)
        self._run_game(game)

    def _choose_game_option(self):
        while True:
            self._say("请选择对局类型:")
            self._say("  1. 五子棋")
            self._say("  2. 中国象棋")
            self._say("  0. 返回")
            choice = self._ask("请输入编号: ")
            if choice == "0":
                return None
            if choice in GAME_OPTIONS:
                return GAME_OPTIONS[choice]
            self._say("输入错误，请重新选择")

    def _choose_player(self, title, exclude=None):
        while True:
            players = self.players.list_players()
            self._say(f"请选择{title}:")
            if not players:
                self._say("  (暂无玩家档案)")
            for p in players:
                self._say(f"  ID {p.player_id}: {p.name}")
            text = self._ask("输入玩家ID或名称；n=新建玩家；0=返回: ")
            if text == "0":
                return None
            if text.lower() == "n":
                created = self._create_player(self._ask("请输入新玩家名称: "))
                if created is None:
                    continue
                target = created
            else:
                target = self.players.find_player(text)
                if target is None:
                    self._say("未找到该玩家，请重新输入")
                    continue
            if exclude is not None and target.player_id == exclude.player_id:
                self._say("两名玩家不能相同，请重新选择")
                continue
            return target

    def _create_player(self, name):
        count = self.players.count_players()
        limit = self.config.max_player_profiles if self.config is not None else 10
        if count >= limit:
            self._say(f"提示：玩家档案已达推荐上限 {limit} 个，仍可继续创建")
        player = self.players.create_player(name)
        if player is None:
            self._say("创建失败：名称为空、超过20个字符或已存在")
            return None
        self._say(f"已创建玩家 ID {player.player_id}: {player.name}")
        return player

    def _run_game(self, game):
        self.active_game = game
        try:
            game.play(input_func=self.input_func, output_func=self.output_func)
        finally:
            self.active_game = None
            if game.finished:
                if self.db.get_state(LAST_GAME_KEY) == str(game.game_id):
                    self.db.clear_state(LAST_GAME_KEY)
            elif game.game_id is not None:
                game.flush()
                self.db.set_state(LAST_GAME_KEY, str(game.game_id))
                self._say("对局已保存，可稍后通过 '继续对局' 恢复")

    def continue_battle(self):
        games = self.db.list_games(status="ongoing")
        if not games:
            self._say("当前没有未完成的对局")
            return
        self._say("未完成的对局:")
        for rec in games:
            self._say(f"  #{rec['game_id']}  {GAME_BY_TYPE[rec['game_type']][0]}  "
                      f"{self._name_of(rec['player1_id'])} vs {self._name_of(rec['player2_id'])}  "
                      f"已走 {rec['total_moves']} 步")
        text = self._ask("请输入要继续的对局ID（回车=上次退出的对局，0=返回）: ")
        if text == "0":
            return
        if text == "":
            last = self._last_unfinished_record()
            if last is None:
                self._say("没有上次退出的对局，请输入对局ID")
                return
            gid = last["game_id"]
        elif text.isdigit():
            gid = int(text)
        else:
            self._say("输入无效")
            return
        rec = self.db.get_game(gid)
        if rec is None or rec["status"] != "ongoing":
            self._say("未找到可继续的对局")
            return
        _, cls = GAME_BY_TYPE[rec["game_type"]]
        p1 = self.players.get_player(rec["player1_id"])
        p2 = self.players.get_player(rec["player2_id"])
        if p1 is None or p2 is None:
            self._say("玩家档案缺失，无法恢复该对局")
            return
        game = cls(p1, p2, self.db, self.config)
        try:
            game.resume(gid)
        except Exception as exc:  # restoration errors are reported to the player
            self._say(f"恢复对局失败: {exc}")
            return
        self._say(f"已恢复对局 #{gid}，共 {len(game.moves)} 步")
        self._run_game(game)

    # ---- history ----
    def _name_of(self, player_id):
        player = self.players.get_player(player_id)
        return player.name if player is not None else f"ID{player_id}"

    def _result_text(self, rec):
        if rec["status"] != "finished":
            return "进行中"
        if rec["winner_id"] is None:
            return "平局"
        return f"胜者: {self._name_of(rec['winner_id'])}"

    def view_history(self):
        games = self.db.list_games()
        if not games:
            self._say("暂无历史对局记录")
            return
        self._say(f"{'ID':>4}  {'类型':<8} {'玩家':<30} {'开始时间':<19} {'步数':>4}  结果")
        for rec in games:
            names = f"{self._name_of(rec['player1_id'])} vs {self._name_of(rec['player2_id'])}"
            start = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(rec["start_time"]))
            self._say(f"{rec['game_id']:>4}  {GAME_BY_TYPE[rec['game_type']][0]:<8} {names:<30} "
                      f"{start:<19} {rec['total_moves']:>4}  {self._result_text(rec)}")
        text = self._ask("输入对局ID查看详情（回车返回）: ")
        if text.isdigit():
            self._show_game_detail(int(text))

    def _show_game_detail(self, game_id):
        rec = self.db.get_game(game_id)
        if rec is None:
            self._say("对局不存在")
            return
        start = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(rec["start_time"]))
        end = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(rec["end_time"])) if rec["end_time"] else "-"
        self._say(f"对局 #{game_id} ({GAME_BY_TYPE[rec['game_type']][0]})")
        self._say(f"  玩家: {self._name_of(rec['player1_id'])} vs {self._name_of(rec['player2_id'])}")
        self._say(f"  开始: {start}  结束: {end}")
        self._say(f"  总步数: {rec['total_moves']}  状态: {rec['status']}  结果: {self._result_text(rec)}")
        self._say(f"  关键走法: {rec['key_move_sequence'] or '-'}")
        self._say("  走法序列:")
        for m in self.db.get_moves(game_id):
            self._say(f"    {m['sequence_number']:>3}. {self._name_of(m['player_id'])}: {m['coordinate']}")
        self._say("  操作日志:")
        for log in self.db.get_logs(game_id):
            ts = time.strftime("%H:%M:%S", time.localtime(log["timestamp"]))
            self._say(f"    [{ts}] {log['operation_type']}: {log['description']}")

    # ---- analysis center ----
    def analysis_center(self):
        while True:
            self._say("")
            self._say("==== 数据分析中心 ====")
            self._say("1. 七日活跃度排行")
            self._say("2. 胜率统计")
            self._say("3. 开局热力图")
            self._say("4. 高频走法序列挖掘")
            self._say("5. 导出分析结果(CSV)")
            self._say("0. 返回")
            choice = self._ask("请输入编号: ")
            if choice == "0":
                return
            if choice == "1":
                self._show_activity()
            elif choice == "2":
                self._show_win_rate()
            elif choice == "3":
                game_type = self._ask_game_type(required=True)
                if game_type:
                    self._say(self.analytics.render_heatmap(game_type))
            elif choice == "4":
                self._show_patterns()
            elif choice == "5":
                self._export_menu()
            else:
                self._say("输入错误，请重新选择")

    def _ask_game_type(self, required=False):
        self._say("对局类型: 1. 五子棋  2. 中国象棋" + ("" if required else "  0. 全部"))
        choice = self._ask("请输入编号: ")
        if choice == "1":
            return "gomoku"
        if choice == "2":
            return "xiangqi"
        if choice == "0" and not required:
            return None
        self._say("输入错误")
        return ""

    def _show_activity(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            self._say("暂无玩家数据")
            return
        self._say(f"{'排名':>4}  {'玩家':<20} {'近7天对局数':>10}")
        for i, (name, count) in enumerate(ranking, 1):
            self._say(f"{i:>4}  {name:<20} {count:>10}")

    def _show_win_rate(self):
        player = self.players.find_player(self._ask("请输入玩家ID或名称: "))
        if player is None:
            self._say("未找到该玩家")
            return
        game_type = self._ask_game_type(required=False)
        if game_type == "":
            return
        self._say("统计维度: 1. 总体胜率  2. 按周  3. 按月  4. 按对手等级")
        dim = self._ask("请输入编号: ")
        if dim == "1":
            self._say(f"胜率: {self.analytics.get_win_rate(player.player_id, game_type):.2%}")
        elif dim == "2":
            self._print_period(player.player_id, "weekly", game_type)
        elif dim == "3":
            self._print_period(player.player_id, "monthly", game_type)
        elif dim == "4":
            rates = self.analytics.get_opponent_level_win_rates(player.player_id, game_type)
            if not rates:
                self._say("暂无已完成对局")
            for level, rate in rates.items():
                self._say(f"  对手等级 {level}: 胜率 {rate:.2%}")
        else:
            self._say("输入错误")

    def _print_period(self, player_id, period, game_type):
        rows = self.analytics.get_period_win_rates(player_id, period, game_type)
        if not rows:
            self._say("暂无已完成对局")
        for label, rate, total in rows:
            self._say(f"  {label}: 胜率 {rate:.2%}（{total} 局）")

    def _show_patterns(self):
        game_type = self._ask_game_type(required=True)
        if not game_type:
            return
        text = self._ask("最小支持度（默认 2）: ")
        min_support = int(text) if text.isdigit() and int(text) > 0 else 2
        patterns = self.analytics.mine_move_patterns(game_type, min_support)
        if not patterns:
            self._say("未发现满足支持度的高频序列")
            return
        for seq, support in patterns[:20]:
            self._say(f"  支持度 {support}: {seq}")

    def _export_menu(self):
        self._say("导出内容: 1. 活跃度排行  2. 胜率统计  3. 开局热力图  4. 高频走法序列")
        choice = self._ask("请输入编号: ")
        stamp = time.strftime("%Y%m%d_%H%M%S")
        try:
            if choice == "1":
                path = os.path.join(EXPORT_DIR, f"activity_{stamp}.csv")
                self.analytics.export_activity_csv(path)
            elif choice == "2":
                path = os.path.join(EXPORT_DIR, f"win_rate_{stamp}.csv")
                self.analytics.export_win_rate_csv(path)
            elif choice in ("3", "4"):
                game_type = self._ask_game_type(required=True)
                if not game_type:
                    return
                if choice == "3":
                    path = os.path.join(EXPORT_DIR, f"heatmap_{game_type}_{stamp}.csv")
                    self.analytics.export_heatmap_csv(path, game_type)
                else:
                    path = os.path.join(EXPORT_DIR, f"patterns_{game_type}_{stamp}.csv")
                    self.analytics.export_pattern_csv(path, game_type)
            else:
                self._say("输入错误")
                return
            self._say(f"已导出到: {path}")
        except OSError as exc:
            self._say(f"导出失败: {exc}")

    # ---- system configuration ----
    def system_config(self):
        while True:
            self._say("")
            self._say("==== 系统设置 ====")
            self._say("1. 玩家档案管理")
            self._say("2. 棋盘显示样式")
            self._say("3. 清空全部数据")
            self._say("0. 返回")
            choice = self._ask("请输入编号: ")
            if choice == "0":
                return
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._set_display_style()
            elif choice == "3":
                self._clear_all_data()
            else:
                self._say("输入错误，请重新选择")

    def _manage_players(self):
        while True:
            players = self.players.list_players()
            self._say(f"当前玩家档案 ({len(players)} 个):")
            for p in players:
                self._say(f"  ID {p.player_id}: {p.name}")
            choice = self._ask("c=创建  d=删除  0=返回: ")
            if choice == "0":
                return
            if choice.lower() == "c":
                self._create_player(self._ask("请输入新玩家名称: "))
            elif choice.lower() == "d":
                pid = self._ask("请输入要删除的玩家ID: ")
                if self.players.delete_player(pid):
                    self._say("已删除该玩家档案")
                else:
                    self._say("未找到该玩家ID")
            else:
                self._say("输入错误")

    def _set_display_style(self):
        self._say(f"当前显示样式: {self.config.get_display_style()}")
        self._say("1. compact（紧凑）  2. standard（标准）  3. expanded（扩展）  0. 返回")
        choice = self._ask("请输入编号: ")
        styles = {"1": "compact", "2": "standard", "3": "expanded"}
        if choice in styles and self.config.set_display_style(styles[choice]):
            self._say(f"显示样式已切换为 {styles[choice]}")
        elif choice != "0":
            self._say("输入错误")

    def _clear_all_data(self):
        confirm = self._ask("此操作将清空全部玩家、对局与统计数据，输入 YES 确认: ")
        if confirm != "YES":
            self._say("已取消清空操作")
            return
        self.db.clear_all()
        self.config.reset_to_defaults()
        self._say("系统数据已清空，已恢复默认状态")
