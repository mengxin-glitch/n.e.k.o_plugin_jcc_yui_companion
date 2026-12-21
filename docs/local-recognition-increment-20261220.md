# 本地棋盘识别增量评估（2026-12-20）

本文件是 0.10.26 本地候选版之后一轮本地棋盘识别增量的现状盘点和体积评估。所有数字来自本机实际文件（命令与路径一并列出），估算单独标注为估算，不当作实测。

## 1. 本轮基线

- 本轮应交付的基线是工作树 `C:/Users/萌新/.codex/worktrees/jcc-dedicated-panel/jcc_yui_companion`，分支 `review/yui-0.10.26-20261219`，提交 `fc9d76e`（Release Yui JCC Companion 0.10.26 review candidate）。`plugin.toml` 为 `version = "0.10.26"`。
- `D:/ChatGPT_prj/共栖共创开发者们/金铲铲插件送审/jcc_yui_companion` 是旧的 `main`（`836e1a2`，`plugin.toml` 0.9.48），有更早的未提交改动，不是这轮 0.10.26 的交付基线，只读保留，不切换、不重置、不清理。
- 上一版安装包：`outputs/iterations/20261219/11-gear-owner/jcc_yui_companion-0.10.26-owner-win.neko-plugin`，23,792,549 字节（22.69 MiB），SHA-256 `27d50b1bdd040fd2022b8354f9c45530738906fa34de5e9e3bf22ec71bf22f4e`。更早的 `06-release/jcc_yui_companion-0.10.26-full-win.neko-plugin` 是 23,781,469 字节（22.68 MiB），是 0.10.26 最初的完整候选包。两个都量过：前序说的“约 22.69 MiB”对应 11-gear-owner 这个最新候选。

## 2. 现有识别链路（代码和资源）

主入口是 `local_board.py` 的 `LocalBoardReader`：

- 每 `SCAN_INTERVAL = 6.0` 秒由观察循环 `observation.py` 的 `local_board.schedule()` 排一次读盘；同一时间只保留一个 OCR worker，最新的手动请求用 `_pending_request` 排队。
- `_run()` 取 `capture_game()` 的前台窗口 JPEG → `BoardOCR.read()`（`board_ocr.py`）→ 结果存在 `BoardReading(values, observed_at, fingerprint, context, season)`，由 `view()` 按 12 秒 `READING_TTL`、3 秒 `MATCH_TTL`、6 秒装备库存时限给出 `status`（read/reading/waiting/unclear/backend_missing/reference/augments/lobby 等）。
- `BoardOCR.read()` 的固定顺序：`board_guides.read_guide`（攻略页）→ `board_wearers.worn_groups`（血条下的装备组）→ `board_icons.item_bar_icons`（左侧装备栏）→ RapidOCR → `board_ocr.parse_board`（回合/金币/血量/散件）→ `board_augments.read_augments`（强化三选一）→ `board_icons.visible_icons`（散落装备图标）→ `_missing_round` 漏读补救。

| 能力 | 本地实现 | 说明 |
| --- | --- | --- |
| 回合、金币、血量 | `board_ocr.parse_board`（`board_ocr.py:92`），`ROUND_LABEL`、金币图标、血量文字 | 只接受白名单文字和坐标；不是所有文字 |
| 商店牌名和价格 | `board_shop.read_shop` / `checked_offers` | 同一张图两次裁切识别一致且置信度≥0.96 才给价格 |
| 左侧装备栏、散件配方 | `board_icons.item_bar_icons`（6×6 RGB 特征）、`board_equipment` | 只用随包/官网公开图标特征 |
| 血条下装备组 | `board_wearers.worn_groups` | 用暗边/亮条找血条，再在血条下 3 个槽位比 8×8 头像/装备特征 |
| 攻略页头像、星级、站位 | `board_portraits.Templates`、`_stars`、`board_guides` | 只用于攻略页，不投影到实战 |
| 强化三选一 | `board_augments.read_augments` + `pack.augment_tiles` | 文字+图标轮廓/颜色交叉核对 |
| 装备归属 | `screen_gear.check_wearers`、`local_board.wearer_positions` | 需视觉模型给出弈子/血条，或同回合两次一致；本地只提供候选坐标 |
| 图片与特征 | `static/atlas` 709 张（21.09 MiB）、`resources/season.json`（1.24 MiB） | 19.19.2 赛季资料；分发改授权仍需核对 |

### 缺失项（明确做不了或没有的）

- **实战棋盘的弈子身份、实战星级、敌我归属**：README 明说“弈子三维模型、实战星级和敌我归属仍需视觉模型或玩家确认”。本地没有对应模型/权重。
- 本地读盘只到“血条位置可给视觉模型当坐标线索”，`worn_groups` 也只在有装备时才有组；没有全量单位列表、没有格子行列、没有跨帧跟踪。
- 分辨率/遮挡/滚动只按接近 16:9 的端游默认布局匹配（`local_board.py` 的注释和 `board_icons.item_bar_icons` 的 1.70–1.85 宽高比门槛）。
- 没有置信度分数化输出和真实棋盘校准样本；现有测试全部是合成图形或模拟视角。

## 3. 150 MB 实测依据和判断

### 3.1 基线包实测（11-gear-owner，1006 个条目）

| 类别 | 文件数 | 解压字节 | 约 |
|---|---:|---:|---:|
| `static/atlas` 图鉴图片 | 709 | 22,109,961 | 21.09 MiB |
| 代码/文档 | 104 | 1,595,066 | 1.52 MiB |
| `resources/season.json` | 2 | 1,298,185 | 1.24 MiB |
| `vendor` Windows 窗口捕获依赖 | 130 | 1,259,868 | 1.20 MiB |
| `tests` | 44 | 717,971 | 0.68 MiB |
| `static` 其它 | 13 | 638,621 | 0.61 MiB |
| 其它 | 4 | 18,817 | 0.02 MiB |
| **合计** | **1006** | **27,638,489** | **26.36 MiB（解压）** |

压缩包实际文件大小 **23,792,549 字节（22.69 MiB）**。也就是说，现在包体不是代码占空间，**图鉴图片 21.09 MiB 占了绝大多数**。

### 3.2 宿主已有、不能重复打包的部分（N.E.K.O 0.9.1 安装目录）

| 组件 | 本机路径 | 字节 | 约 |
|---|---:|---:|---:|
| RapidOCR 三个 ONNX 模型 | `resources/bin/rapidocr_onnxruntime/models` | 16,189,007 | 15.44 MiB |
| ├ `ch_PP-OCRv4_det_infer.onnx` | | 4,745,517 | 4.53 MiB |
| ├ `ch_PP-OCRv4_rec_infer.onnx` | | 10,857,958 | 10.35 MiB |
| └ `ch_ppocr_mobile_v2.0_cls_infer.onnx` | | 585,532 | 0.56 MiB |
| ONNX Runtime 目录 | `resources/bin/onnxruntime` | 33,730,656 | 32.17 MiB |

`board_ocr.BoardOCR.prepare()` 直接 `from rapidocr_onnxruntime import RapidOCR`，用的是宿主 Python 3.11 自带的 `rapidocr-pillow`（本地 fork，`pyproject.toml` 标注 `license = "Apache-2.0"`，`version = 1.4.4.post1`，`requires-python >=3.11,<3.12`）。宿主已有。**这两块共 47.61 MiB 如果拿进包只是重复，不会增加任何能力**：按文件字节直接算，重复后再想“150 MB”只多 ~47.6 MiB 的无效体积。

### 3.3 判断

- 从 22.69 MiB 到 150 MiB 要再加 **约 127.3 MiB（总包体的 6.6 倍；若按 150 MB 十进制 = 143.05 MiB 口径，则约 120.4 MiB）**。目前没有在本仓库或本机找到**有许可、可验证、能装上**的棋盘检测/弈子身份模型权重，也没有真实棋盘校准样本。没有这些，堆到 150 MiB 只能靠重复宿主 OCR（无增益）或塞无关文件，**本轮不这样做**。
- **150 MB 只能当投入预算的上限，不是必须凑满的指标。** 如果将来拿到经许可的模型：先做棋盘/血条/格子检测的第一阶段，总包体 40–60 MiB 是合理的第一档（这是估算，未实测）；弈子身份+星级后再到 55–90 MiB；150 MiB 只在多模型全量套件时作为上限候选。任何一档都需要先在真实棋盘上量准确率、延迟和内存。
- **运行成本（已在本机测过的旧记录，非新模型）**：`REVIEW.md`“本地读盘开销”记 2026-12-16 在 Ryzen 9 8945HX（8 核 16 线程）用 0.10.11 的 RapidOCR、模拟棋盘和 49 个图标样本：首次冷启动约 **3.02 秒**，测试进程工作集约 **144–147 MiB**；1280×720 单次中位 2.103 秒、2560×1440 1.656 秒；按 6 秒一次折算整机 CPU 2.51–2.64%。样本量只有 5 次、非真实对局，只能当参考。新模型的第一加载耗时/内存**没有实测，不能臆造**。
- **平台/兼容风险**：当前链路是 Windows x64、N.E.K.O. 0.9.1 自带 CPython 3.11；RapidOCR fork 要求 `>=3.11,<3.12`，ONNX Runtime 是 CPU 版（安装目录没有 CUDA/DirectML 的 provider 文件，未在此环境运行核实），没有 GPU 兼容性证据。若要加新模型，必须另验 CPU/GPU、首载时长、内存峰值和并发。
- **许可**：`rapidocr-pillow` 的 pyproject 标注 Apache-2.0；[RapidOCR 上游](https://github.com/RapidAI/RapidOCR/blob/main/LICENSE) 是 Apache-2.0；[ONNX Runtime 上游](https://github.com/microsoft/onnxruntime/blob/main/LICENSE) 是 MIT；[PaddleOCR 上游](https://github.com/PaddlePaddle/PaddleOCR/blob/main/LICENSE) 是 Apache-2.0。注意：**随包的金铲铲图鉴图片仍需补齐再分发许可（REVIEW.md 第 3 行原话），模型权重许可也须逐个核实，不能只看代码库的 LICENSE**。

## 4. 本轮实际做的识别增量（不是模型）

没有新增模型权重，也没有为体积加任何东西；做的是复用已有 RapidOCR / 图标特征的低风险识别修正，全部在 `review/yui-0.10.26-20261219` 工作树的未提交改动里：

- `board_ocr.py` `_missing_round`：小窗口（<720p）短回合号漏读时只放大顶部区域补读一次，不改变争议判读；`local_board.py` 空读数保留采集时间防迟到帧、`backend_missing` 与 `unclear` 状态、`wearer_positions` 给视觉模型血条中心坐标。
- `board_equipment.py`：补上了“散件已挂在弈子身上也能算合成”的归属核对（弓在弈子身上 + 背包大剑 → 轻语）。
- `screen_gear.py`：同一血条的位置冲突/占用不借他人标记；两次观察一致才写装备。
- `board_portraits.py` / `board_guides.py` / `board_augments.py` / `board_shop.py` / `board_icons.py`：原有本地匹配路径保持不变；本轮补了匹配阈值和测试用例（`tests/test_local_board.py`、`tests/test_board_portraits.py`、`tests/test_shop_plan.py`）。
- `companion.py` / `match_state.py` / `shop_advice.py` / `tactics.py`：新帧开始识别时撤回旧商店决定及待播提醒；`ui/panel.tsx`、`static/surfaces.js`、`i18n/*.json` 的运行状态和本地读盘诊断显示。

本轮自己补完的收尾：`tests/test_smoke.py` 补上 `panel.diagnostic.board.{}` 动态文案族白名单；删掉 3 个旧 UI 删改后成为孤儿的 i18n 键（`panel.awaitBoard`、`panel.noPlaybackReceipt`、`panel.windowOnly`）；用 `scripts/build-desktop.mjs C:/Users/萌新/Conest/neko-src` 重建 `static/build.json` 的源哈希。改前基线 `python -m pytest -q` 为 1 failed / 876 passed / 3 skipped；改后为 877 passed / 3 skipped，退出码 0。

## 0.10.31 后续离线回归（同日）

后续增量将暗色棋盘的亮色血条线索只接到弈子位置定位，并为较慢的视觉模型回复保留一张同源图的短期特征核对路径。新增 3D 面板确认后的自动推进和目标阵容快捷名单。延迟回复仍受同一观察对象、像素指纹、回合与有效期约束，不能更改库存、穿戴或敌我事实。

对照实际 `.30` 安装包和 `.31` 当前源码后，常规 36 帧矩阵从定位 96 / 288 个帧内位置，变为 288 / 288；已知身份认对数从 72 / 216 变为 212 / 216。偏暗与变换 27 帧矩阵从定位 67 / 216，变为 211 / 216；已知身份认对数从 42 / 162 变为 100 / 162。两组矩阵均没有已知棋子错名或陌生棋子误报。认不出的身份保持弃权。两组均由合成画面生成，不代表实战结果。

候选压缩包为 43,537,006 字节，相比 `.30` 增加 4,366 字节。增加部分主要是代码和测试文档，没有为了接近 150 MB 填充重复权重。包内源码回归为 994 passed、2 skipped，两个跳过项是当前测试 Python 环境无法加载 `win32gui` 的原生窗口测试。中文与英文桌面浏览器渲染各 1 项通过。实战棋盘位置、名字和连续语音仍待人工测试。

## 5. 未验证 / 实机要看的

- 全部是自动化的合成样本和既有模拟回放，**没有实机验证，也不声称准确率**。
- 实机重点：真实 1280/1440 棋盘的 `_missing_round` 是否补读、血条装备组的位置是否正确、`wearer_positions` 的坐标是否帮到视觉模型、弓在弈子身上的合成归属是否认得对。
- 新模型的 150 MB 方向没有开始：缺模型权重、许可和真实标定样本是明确阻塞。下一步若要做，先拿真实棋盘样本并核对权重许可。
