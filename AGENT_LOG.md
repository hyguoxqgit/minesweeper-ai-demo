# AGENT_LOG

扫雷课程作业项目的开发记录，按时间顺序记录用户与助手的交互过程、产出与验证结果。

- 项目：扫雷（Minesweeper）Python 课程作业展示
- 日期：2026-10-30（Asia/Shanghai）
- 工作目录：`d:\Project\minesweeper-ai-demo`
- 环境：Windows，Python 3.11.9，pygame 2.6.1，pytest（后装）
- 当前状态：核心逻辑 + pygame 界面已完成并验证；文档与演示配套材料待补

---

## 1. 需求设计阶段

**用户请求（原文）**

> 你是一个资深 Python 开发助手。我要做一个经典扫雷游戏，用于课程作业展示。
> 请先不要写代码，先输出一份需求设计文档（Markdown），包含：
> 1. 技术选型（Python + pygame 或纯终端版，二选一，推荐 pygame）
> 2. 游戏规则与界面布局
> 3. 模块划分（棋盘生成、数字计算、点击揭开、旗子标记、胜负判定、计时器）
> 4. 文件结构规划
> 5. 验收标准（怎么算做完了）
> 写完后等我确认，再进入编码阶段。

**助手处理**

- 先确认工作目录为空，且无相关历史记忆；按"先文档、后编码"的要求未写任何代码。
- 产出 [DESIGN.md](DESIGN.md)，包含：
  - 技术选型对比表，结论为 **Python 3.10+ / pygame 2.6+**（理由：鼠标交互直观、课堂投影效果好；逻辑层不依赖 pygame，可单测）
  - 规则：首击安全（首击格及 8 邻域无雷）、0 区 BFS 扩散、右键插旗、踩雷失败并展示全雷、非雷全揭开判胜并自动补旗、计时 000–999
  - 难度表：初级 9×9/10、中级 16×16/40、高级 16×30/99（展示用）
  - 界面布局：顶部状态栏（剩余雷数 / 笑脸重开 / 计时）+ 居中棋盘 + 底部提示；含格子视觉规范、数字传统配色
  - 模块划分：`Board`、`GameSession`、`Timer`、`Renderer`、`Controller`，并给出接口约定与数据结构
  - 文件结构：`main.py`、`src/config.py`、`src/controller.py`、`src/game/*`、`src/ui/*`、`tests/*`
  - 验收：功能 11 条、工程 5 条、8 条手动测试用例、里程碑与风险对策
- 结束语列出 3 个待确认项（pygame 方案、三档难度、加分项取舍），等待用户确认后再编码。

**结论/决策**

- 采用 pygame 图形版；逻辑与渲染分层；默认有 pytest、无音效、无双击快速展开（chord）。

---

## 2. 核心逻辑层实现

**用户请求（原文）**

> 按上面需求文档，先实现核心逻辑层，不接界面：
> - board.py：生成 NxN 棋盘，随机放雷，计算周围雷数
> - game.py：揭开格子、BFS 展开空白区、插旗、胜负判断
> 要求：
> - 纯函数+类，带中文注释
> - 不依赖 pygame
> - 写简单单测 test_board.py

**助手处理**

- 产出文件：
  - [src/__init__.py](src/__init__.py)、[src/game/__init__.py](src/game/__init__.py)（对外导出 `Board / Cell / CellState / Game / GameState / RevealResult`）
  - [src/game/board.py](src/game/board.py)：`CellState` 枚举、`Cell` 数据类、`Board`
    - `place_mines()` 延迟到首击之后执行，排除首击 3×3 安全区，保证首击安全
    - `count_adjacent_mines()` / `recompute_adjacent()` 计算 8 邻域雷数
    - `neighbors()` / `in_bounds()` 统一处理越界
    - 参数校验：尺寸、雷数、重复布雷、棋盘过小放不下安全区
  - [src/game/game.py](src/game/game.py)：`GameState`（READY→PLAYING→WON/LOST）、`RevealResult`、`Game`
    - `reveal()`：首次揭开才布雷；0 格用 `collections.deque` 做 BFS（不用递归）；踩雷进入 LOST 并锁定
    - `toggle_flag()`：仅未揭开格可插旗/取消，已揭开与结束后无效
    - `_check_win()`：非雷格全部揭开即胜，剩余雷自动补旗
    - 只读属性：`flagged_count`、`revealed_count`、`remaining_mines`（可为负）、`is_over`
  - 测试：[tests/test_board.py](tests/test_board.py)（8 项）、[tests/test_game.py](tests/test_game.py)（11 项，补充覆盖 Game 逻辑）
- 测试过程中发现 `test_zero_region_does_not_cross_flag` 用例场景可能空转，改为用 seed=0 在首击安全区内预插旗的确定性用例 `test_flag_blocks_bfs_expansion`。
- 结果：`python -m pytest tests -q` → **19 passed**；确认 `src/` 中无 pygame 依赖。

**与文档的差异（按用户本轮指令调整）**

- 状态机放在 `game.py`，而非文档中的 `game_session.py`。
- 计时器未实现（仅核心逻辑阶段），后续放在界面层。
- 棋盘支持 `rows × cols`，N×N 传相同值，高级难度 16×30 仍可用。

---

## 3. pygame 界面层实现

**用户请求（原文）**

> 在已有逻辑层基础上，用 pygame 写界面：
> - 10x10 网格，左键揭开，右键插旗
> - 顶部显示剩余雷数、计时
> - 点到雷结束并展示全部雷
> - 非雷全揭开则胜利
> - 第一次点击保证不踩雷
> 代码放到 ui.py，main.py 做入口

**助手处理**

- 环境：本机未装 pygame，执行 `pip install pygame` 后得到 pygame 2.6.1。
- 产出：
  - [ui.py](ui.py)：全部界面与交互
  - [main.py](main.py)：入口，仅 `MinesweeperUI().run()`
- 关键实现：
  - `ROWS, COLS, MINE_COUNT = 10, 10, 15`（10×10 网格、15 雷；单格 40px，窗口逻辑尺寸 424×532）
  - 状态栏：深色数字面板显示"剩余雷数"与"用时"（三位补零、负数为 `-01`），中间笑脸按钮兼作重开
  - `Timer`：`pygame.time.get_ticks()` 毫秒差计算，首击开始、胜负定格、上限 999，不按帧累加
  - 绘制：未揭开凸起灰块、揭开浅底 + 传统数字配色、旗子/地雷/错误旗用图元绘制（无图片资源依赖）
  - 失败：触发雷用红底强调，其余雷全部铺开，插错的旗打红叉，状态栏变 X 眼、底部提示变红
  - 胜利：逻辑层自动补旗；笑脸戴墨镜，底部显示用时
  - 快捷键：`R` 重开、`Esc` 退出
  - 字体：直接用 `C:\Windows\Fonts` 下的 msyh/consola 等文件加载，绕开 pygame 2.6 在部分 Windows 环境 `SysFont` 枚举注册表报 `TypeError` 的问题；找不到时回退内置字体

**验证**

- 用 dummy 视频驱动跑无窗口冒烟脚本，依次截图并核对 5 个状态：初始 → 首击展开 → 插旗 → 踩雷 → 胜利。
- 首次截图发现状态栏"剩余雷数"标签与数字重叠，调整为标签 12px 在上、数字 24px 在下，面板高 52px，复查通过。
- 逻辑层测试不受影响：仍 **19 passed**；`py_compile` 通过。

---

## 4. 实际运行验证

**用户请求（原文）**

> 请帮我运行 main.py 验证一下界面效果

**助手处理**

- 后台执行 `python main.py`，窗口正常创建（标题「扫雷 - Python 课程作业」）。
- 用 PowerShell + user32 `GetWindowRect` 截取真实窗口（并处理了 125% DPI 缩放导致的坐标偏移）：
  - 物理窗口 550×706（含标题栏与系统缩放），逻辑画布 424×532
  - 实时画面：剩余雷数 `006`、用时 `050`、9 面旗、数字与 0 区展开正常，底部提示正常
  - 截图显示游戏中已发生用户点击，证明计时、左键揭开、右键插旗在真实窗口中均生效
- 随后进程正常结束（退出码 0；SDL 关闭时输出一条无害的 "can't open file for write !" 提示）。
- 提示可选的观感优化：当前系统 125% 缩放下文字边缘略糊，可在 `pygame.init()` 前开启 Windows DPI 感知，代价是窗口物理尺寸变小（尚未实施）。

---

## 5. 日志文件生成

**用户请求（原文）**

> 生成AGENT_LOG.md文件，将我与你交互过程添加到该文件中

**助手处理**

- 新建本文件，汇总以上全部交互、决策、产出与验证记录；后续交互可继续在文末追加。

---

## 6. 补齐验收缺口（难度切换 / 界面单测 / 音效与 chord）

**用户请求（原文）**

> 实现AGENT_LOG.md文件中"验收状态"状态为"未实现"功能

**助手处理**

- 逻辑层：新增 `Game.chord(row, col)`——仅对已揭开且周围有雷的数字格生效，要求 8 邻域旗数等于该数字，才揭开其余未插旗邻格；展开中踩雷即判负。`RevealResult` 复用原有结构。
- 界面层 `ui.py` 重构为按难度计算布局：
  - 三档难度：初级 10×10/15、中级 16×16/40、高级 16×30/99；`1/2/3` 切换难度并重建窗口
  - 单格边长 `min(40, 960 ÷ 列数, 560 ÷ 行数)`，窗口尺寸 424×532 / 584×692 / 984×644
  - 双击同一格（≤350ms）触发 chord；插旗后清除双击记录
  - 新增 `SoundKit`：用 `wave` 在内存合成正弦波（揭开 / 插旗 / 胜利 / 失败），无音频设备时自动静音
  - 底部提示改为两行，显示当前难度、雷数、双击与快捷键说明
- 测试：
  - `tests/test_game.py` 补 4 项 chord 用例（旗数匹配展开 / 旗数不匹配无操作 / 非数字格无效 / 旗插错踩雷）
  - 新增 `tests/test_ui.py`（10 项）：dummy 视频/音频驱动下验证点击坐标换算、左右键行为、笑脸与 `R` 重开、棋盘外点击、双击 chord、三档难度切换与窗口尺寸、各难度绘制、计时器起停
- 结果：`python -m pytest tests -q` → **33 passed**；三档布局用 dummy 驱动截图核对，页脚与棋盘无裁切。
- 注：第 7 节新增难度栏后，中级单格边长与三档窗口尺寸有调整，最终数值以第 7 节为准。

**备注**

- 为保留之前"10×10 网格"的要求，初级固定为 10×10/15（DESIGN.md 中的 9×9/10 不再作为默认）。

---

## 7. 执行剩余待办（DPI / 难度菜单 / 成绩排行榜）

**用户请求（原文）**

> 好的，执行吧

**助手处理**

- DPI：`ui.py` 新增 `_enable_dpi_awareness()`，在 `pygame.init()` 前调用 `ctypes.windll.shcore.SetProcessDpiAwareness(2)`，失败时回退 `SetProcessDPIAware()`，非 Windows 静默跳过。
- 难度菜单：状态栏下方新增三枚难度按钮（当前项蓝色高亮），点击与 `1/2/3` 等效；布局相应加高（`MAX_BOARD_HEIGHT` 560→520，中级单格 35→32px），窗口尺寸变为 424×570 / 536×682 / 984×682。
- 成绩与排行榜：
  - 新增 `src/game/scores.py`（`ScoreStore`，纯 Python）：按难度保存前 5 名用时到项目根目录 `best_times.json`，文件缺失 / 损坏 / 只读时静默降级。
  - 胜利时由 `ui.py` 写入成绩并记录名次，页脚显示"新纪录 / 第 N 名 / 未进前 5"。
  - `L` 打开排行榜浮层（当前难度前 5 名），`Esc` 或点击任意处关闭；浮层打开时棋盘点击被拦截。
- 测试：新增 `tests/test_scores.py`（5 项：持久化、排序与前 5 截断、分难度隔离、脏数据、无效条目过滤）；`tests/test_ui.py` 增至 13 项（增加难度按钮点击、排行榜开关与拦截、逐格揭开胜利后写入成绩）。
- 结果：`python -m pytest tests -q` → **41 passed**；重新生成 3 张截图（进行中 / 失败 / 排行榜）并更新 README。

**备注**

- 排行榜仅本地保存，不涉及联网或多用户。
- 成绩文件只在首次胜利后生成，未胜利时项目目录保持干净。

---

## 8. 多人竞速（PvP）功能

**用户请求（原文）**

> 对该项目进行修改，要求支持多用户pk，请给出你的修改方案，先不修改代码
> 按方案开始 Phase 1，开放初级、中级、高级

**助手处理**

- 新增 `src/game/pvp.py`：`PvpMatch` 持有两个独立的 `Game` 实例，用同一个 seed 保证雷图一致；开局时自动在棋盘中心为双方各执行一次首击，先把雷布好；`evaluate()` 监控双方状态：
  - 一方踩雷（LOST）→ 对方直接获胜（reason=`pX_busted`）
  - 一方先清完（WON）→ 直接获胜（reason=`pX_won`）
  - 结果缓存，避免重复判定
- 界面层 `ui.py` 重构：
  - 新增 `App` 顶层状态机：`STATE_MENU` / `STATE_SINGLE` / `STATE_PVP`，主菜单两个按钮切换模式
  - 新增 `PvpUI`：左右分屏，玩家 1 蓝色边框、玩家 2 红色边框；输入按 x 坐标路由到对应侧；每侧独立 Timer、独立双击追踪
  - 棋盘绘制不依赖 `MinesweeperUI` 实例，而是 PvpUI 自己实现 `_draw_pvp_cell / _draw_pvp_mine / _draw_pvp_flag`，完全解耦
  - 底部横幅：结束时显示"玩家 X 获胜！(reason) 按 R 再来一局"
  - 难度保持现有三档（初级 / 中级 / 高级），PvP 单格自动缩小以适配双屏
- `main.py` 改为启动 `App` 而非直接进单人模式
- 测试：
  - 新增 `tests/test_pvp.py`（6 项）：同 seed 雷图一致、不同 seed 雷图不同、p1 踩雷 p2 胜、p1 先清完直接胜、双方未结束时 evaluate 返回 None、结果缓存
  - `tests/test_ui.py` 新增 5 项 PvP 路由测试：同 seed 雷图一致、左击只影响左、右击只影响右、p2 踩雷后有结果、Esc 返回菜单
- 结果：`python -m pytest tests -q` → **52 passed**；dummy 驱动截图验证 PvP 双屏布局、雷图一致、踩雷后横幅正确显示。

**设计取舍**

- 双方雷图一致通过"同 seed + 中心自动首击"实现：避免了"双方首击位置不同导致雷图漂移"的问题。
- 双屏窗口尺寸：初级 712×456、中级 1096×648、高级 1512×520；高级双屏下格子会非常窄，实际体验受限，建议 PvP 主要用初级或中级。

---

## 9. PvP Phase 2：难度切换、比分板、胜利动画

**用户请求（原文）**

> 按方案开始 Phase 2，开放初级、中级、高级

**助手处理**

- 难度切换：PvP 模式按 `1/2/3` 快捷键立即切换难度（初级 / 中级 / 高级），重算布局、创建新对局、同步比分板；窗口尺寸自动适配（App.on_pvp_resized）。
- 比分板：`ScoreStore` 扩展 `pvp_record(level)` 和 `add_pvp(level, winner)`，按难度累计胜场；顶栏实时显示"战绩 X:Y"。App 与单人模式共享同一个 ScoreStore 实例。
- 胜利横幅动画：每 400ms 切换颜色（玩家色 ↔ 白色），模拟闪烁效果。
- 测试：`test_ui.py` 新增 3 项（难度键盘切换、比分板持久化、战绩顶栏绘制）；结果 `python -m pytest tests -q` → **55 passed**。
- dummy 驱动截图验证三档布局与结果横幅：初级 712×456、中级 1096×648、高级 1512×520；结果横幅"玩家 1 获胜！(p2_busted)"正确显示。

---

## 10. Phase 3：轮流对战、合作解谜、联机占位

**用户请求（原文）**

> 按方案开始 Phase 3（轮流模式 + 合作模式 + 联机 PK）

**助手处理**

- 新增 `src/game/shared.py`：`SharedBoard` 支持两种模式：
  - 轮流模式（TURN_BASED）：共用同一张棋盘，按回合交替操作；最后一次有效揭开的玩家获胜，踩雷者所在方输。
  - 合作模式（COOP）：任意玩家可操作；共同清完即胜利（SharedWinner.COOP），踩雷共同失败（平局）。
- 新增 `src/game/netplay.py`：最小 TCP 同步框架（NetplayHost/NetplayGuest），收发 seed 与结果；未实现完整联机 UI，菜单仅占位入口。
- 菜单扩展为 5 个按钮：单人模式 / 双人竞速 (PvP) / 轮流对战 / 合作解谜 / 联机 PK (占位)。
- 轮流/合作模式复用单人布局，棋盘下方显示模式提示（"当前轮到玩家 X"或"合作模式"）。
- 测试：新增 `tests/test_shared.py`（7 项：回合切换、非当前玩家操作被忽略、最后操作者判胜、踩雷惩罚、合作任意玩家可操作、合作共同胜利、合作踩雷平局）；结果 `python -m pytest tests -q` → **62 passed**。

**Bug 修复（本轮）**

- 问题：`switch_to_shared` 先设置 `self.state = mode_state`，随后调用 `switch_to_single()` 又把 state 覆盖回 `STATE_SINGLE`，导致点击"轮流对战"按钮实际进入单人模式。
- 修复：调整为最后再设置 `self.state = mode_state`，确保状态不被覆盖。
- 验证：dummy 驱动模拟点击 → state 正确为 `turn`；玩家 1 点击后回合切换为 2，玩家 2 点击后切回 1。

**设计取舍**

- 轮流/合作模式复用单人 UI 布局，避免新建一套棋盘绘制代码；只在事件路由层把点击转发给 `SharedBoard`。
- 联机 PK 只提供 socket 框架（host/guest），不做完整 IP 输入与联机同步 UI，避免超出课程作业范围。

---

## 当前文件结构

```
minesweeper-ai-demo/
├── main.py                  # 入口：启动 App 主菜单
├── ui.py                    # pygame 界面层：App 状态机（菜单/单人/PvP/轮流/合作/联机占位）
├── requirements.txt         # pygame>=2.6
├── best_times.json          # 成绩存档（首次胜利后生成）
├── README.md                # 使用说明与截图
├── DESIGN.md                # 需求设计文档
├── AGENT_LOG.md             # 本文件
├── docs/                    # README 截图
├── src/
│   ├── __init__.py
│   └── game/
│       ├── __init__.py
│       ├── board.py         # Cell / Board / 布雷与邻雷计算
│       ├── game.py          # Game 状态机 / 揭开 / BFS / 插旗 / chord / 胜负
│       ├── pvp.py           # PvpMatch：同 seed 双 Game / 竞速胜负
│       ├── shared.py        # SharedBoard：轮流 / 合作模式逻辑
│       ├── netplay.py       # NetplayHost/Guest：最小 TCP 同步框架
│       └── scores.py        # ScoreStore：前 5 名成绩读写
└── tests/
    ├── test_board.py        # 11 项
    ├── test_game.py         # 12 项
    ├── test_pvp.py          # 6 项（同 seed 一致性 / 竞速胜负）
    ├── test_shared.py       # 7 项（轮流 / 合作模式）
    ├── test_scores.py       # 5 项
    └── test_ui.py           # 21 项（含 PvP 路由、比分板、难度切换）
```

## 验收状态（对照 DESIGN.md）

| 项目 | 状态 | 说明 |
| --- | --- | --- |
| 可运行 | 已通过 | `python main.py`，真实窗口已验证 |
| 棋盘与雷数 | 已通过 | 初级 10×10/15（沿用用户要求），另提供中级 16×16/40、高级 16×30/99 |
| 首击安全 | 已通过 | 逻辑层 50 组种子单测 + 真实运行 |
| 数字正确 / 边界 | 已通过 | 与暴力统计逐格比对 |
| 0 区 BFS 展开 | 已通过 | 队列实现，且插旗格不被越过 |
| 插旗与剩余雷数 | 已通过 | 可插/取消，可显示负数 |
| 失败流程 | 已通过 | 全雷展示、错误旗打叉、计时冻结、操作锁定 |
| 胜利流程 | 已通过 | 自动补旗、计时冻结、笑脸墨镜 |
| 计时器 | 已通过 | 首击开始、结束定格、三位显示 |
| 重开 | 已通过 | 笑脸按钮 / `R` |
| 难度切换 | 已通过 | 顶部难度按钮 + `1/2/3` 快捷键，窗口与格子尺寸自适应，切换即重开 |
| 界面单测 | 已通过 | `tests/test_ui.py` 13 项，dummy 驱动点击与布局验证 |
| README / requirements.txt | 已通过 | 已补充 `README.md`（运行方式、操作说明、截图、实现难点）与 `requirements.txt`（`pygame>=2.6`） |
| 加分项（音效、chord） | 已通过 | 内存合成音效（无设备自动静音）；双击数字格 chord，含单测 |
| DPI 清晰度 | 已通过 | 启动时启用 Windows DPI 感知，高缩放不再由系统拉伸画面 |
| 成绩存档与排行榜 | 已通过 | 各难度前 5 名写入 `best_times.json`，`L` 键浮层查看 |
| 双人竞速（PvP） | 已通过 | 同 seed 双 Game、左右分屏、踩雷 / 先清完立即判胜负；支持三档难度切换；比分板持久化到 `best_times.json`；胜利横幅闪烁动画；含 6 项逻辑测试与 8 项界面测试 |
| 轮流对战 | 已通过 | 共用棋盘、回合制交替操作；最后操作者判胜；踩雷者所在方输；含 4 项逻辑测试 |
| 合作解谜 | 已通过 | 共用棋盘、任意玩家可操作；共同清完即胜；踩雷共同失败（平局）；含 3 项逻辑测试 |
| 联机 PK | 占位 | 提供 `netplay.py` 最小 TCP 框架（host/guest 收发 seed 与结果）；菜单入口提示需两台电脑，未实现完整联机 UI |

## 关键决策记录

1. 图形版优先，逻辑层零 pygame 依赖，保证可测试、可替换渲染端。
2. 首击后才布雷并排除 3×3 安全区，从规则层面消灭"首击踩雷"。
3. 0 区扩散用队列 BFS，避免递归深度问题；插旗格视为屏障。
4. 计时放在界面层（`ui.py` 的 `Timer`），基于毫秒差而非帧计数。
5. 布局参数集中在 `ui.py` 顶部的 `DIFFICULTIES` 与尺寸常量，切换难度时重算格子边长与窗口大小。
6. 字体直接读系统字体文件，规避 pygame 2.6 的 `SysFont` 兼容性缺陷。
7. 音效在内存合成，不引入音频资源；音频设备不可用时 `SoundKit` 静默降级。
8. 成绩持久化放在 `src/game/scores.py`（纯 Python），界面只负责触发写入与展示；JSON 损坏或只读时静默降级。
9. 排行榜以浮层形式实现，打开时拦截棋盘点击，避免误操作；`Esc` 优先关闭浮层再退出。
10. DPI 感知在 pygame 初始化前设置，保证窗口按物理像素创建。
11. PvP 用"同 seed + 中心自动首击"保证双方雷图一致；不再依赖双方点击位置相同。
12. App 顶层状态机统一管理菜单 / 单人 / PvP 三种模式，避免 MinesweeperUI 直接接管主循环。
13. PvpUI 自带单元格绘制方法，不依赖 MinesweeperUI 实例，避免 host 耦合。
14. App 与单人模式共享同一个 ScoreStore，避免 PvP 与单人成绩分裂。
15. PvP 难度切换通过 `set_difficulty()` 一键完成：重算布局 → 重开对局 → 同步比分板 → 调整窗口。
16. 胜利横幅用 `now_ms // 400` 实现 400ms 闪烁，不依赖定时器回调。
17. 轮流/合作模式复用单人 UI 布局，事件路由层把点击转发给 SharedBoard，避免重复绘制代码。
18. `switch_to_shared` 最后再设置 state，避免被 `switch_to_single()` 覆盖。
19. 联机 PK 只提供 netplay.py socket 框架，菜单占位，不做完整 IP 输入与同步 UI。
20. 菜单窗口固定 480×460，按钮起始 y=110、间距 56、提示 y=430；曾因窗口高度 360 导致底部按钮截断，已修复为 460。
21. `switch_to_menu()` 必须使用 `self.width/self.height`（480×460），不能写死 360；曾因写死 (480,360) 导致 Esc 返回后底部按钮被截断。

## 待办

- 视需要支持自定义棋盘尺寸与雷数。
- 视需要将本地排行榜扩展为联网 / 多用户榜单。
- 视需要增加主题切换（深色模式）等外观选项。
