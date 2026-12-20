# 0.10.34 复审补充，2026-12-21

## 审核进度

复审分支为 `review/yui-0.10.34-20261221`，PR #6 仍为 open，基线是 `main` 的 `646698cb8caa6b95c976d97d9db7b5e8b87e0fa7`。

GitHub 当前没有人工 review、review comment 或指定 reviewer。复核范围包括窗口捕获与共享画面、棋盘识别与三维外观、观察调度、教练状态更新、悬浮窗进程启动、UI 构建、权限声明和随包模型说明。代码路径复核未发现新的运行时缺陷。构建一致性和 CI 测试失败已单列处理。

## 本地验证

- Windows Python 3.12，含 ONNX Runtime 的完整 pytest 回放结果为 `995 passed, 1 skipped`。
- Windows Python 3.13，按独立 CI 的依赖组合运行得到 `994 passed, 2 skipped`。
- 唯一跳过项是 `tests/test_reference_pack.py:270`，原因是独立工作树没有完整 Windows 构建生成的 reference pack。
- `node --test tests/desktop.test.mjs` 为 14 项通过。
- `git diff --check origin/main...HEAD` 通过。
- 本地测试不能替代猫娘计划 CI 的插件测试作业，也不能替代真实对局验收。

## GitHub 检查

PR 对应的 GitHub Actions 运行号为 `50663862498`，提交为 `37b3ebfb334575e72464ae2e397259adc8ecc395`。`verify / verify` 作业通过，包含 Ruff 和市场包校验。`verify / plugin-tests` 作业失败，退出码为 1，后续 evidence 与 attest 作业被跳过。

提交 `9e88e640bcc8bd734435b44b9e4fb49367f4b81f` 的运行 `50666916903` 和 `50666917207` 未通过。独立测试的 `rebuild-panel` 失败，六个 Python 矩阵作业都在 Ruff 步骤失败。市场验证的 `verify / verify` 通过，`verify / plugin-tests` 失败。

提交 `45f148eb12fc0c23c66f71cb948550e2c154a4b9` 的运行 `50670778663` 中，面板重建和 Ruff 已通过，Windows Python 3.11、3.12、3.13 也通过。Ubuntu 三个版本的 pytest 失败。匿名 API 不开放 Actions 日志，已改用仓库 Git 凭据读取失败记录。

提交 `3a2499e7c2df5f73cfdf4e20d56a77f4ff1e3e6e` 的独立测试运行 `50675545088` 全部通过，包括面板重建、Ruff 和六个 Python 矩阵。`verify / verify` 通过，`verify / plugin-tests` 的运行 `50675545939` 从 14 项失败降为 1 项失败，其他为 `990 passed, 5 skipped`。

最后一项失败是 `test_new_evidence_retires_screen_plan_and_explanation[expired]`。N.E.K.O 测试插件拒绝全局替换标准库的 `time.monotonic`，因为这会影响进程内后台线程。当前未推送改动将假时钟限制到被测插件模块和该会话的 `live.clock`，避免改动标准库时钟。

当前未推送改动下，本地 Windows Python 3.12 为 `995 passed, 1 skipped`，桌面测试 `14 passed`。跟踪的 Python 文件 Ruff 检查也通过。假时钟测试针对性复跑为 `6 passed`。需推送并重跑 N.E.K.O `plugin-tests`，该项通过前仍不能合并。

## 安装包体积

| 候选包 | 文件大小 |
| --- | ---: |
| 0.9.80 | 500,509 字节 |
| 0.10.31 | 43,539,279 字节 |
| 0.10.34 | 43,541,410 字节 |

0.10.34 比 0.9.80 增加 43,040,901 字节，约 41.0 MiB。随包 DINOv2 模型原始大小为 24,451,943 字节，在插件包中压缩后为 19,675,271 字节。模型已在 0.10.31 包中，因此 0.10.34 相比 0.10.31 增加 2,131 字节。150 MB 目标与当前 0.10.34 功能所需包体不相称。

## 截图闪屏

插件先通过 Pillow `ImageGrab.grab(window=...)` 读取已核验的前台游戏窗口。若帧被识别为暗帧，`capture.py` 才进入 `window_capture.py`，启动一个 Windows Graphics Capture 会话读取一帧，然后立即关闭该会话。若游戏窗口的普通抓取每次都返回暗帧，这条回退路径会在每次本机读盘时重新启动。

Windows Graphics Capture 会在正在捕获的窗口周围显示系统黄色边框。因此短会话重复开启时，系统边框闪现是目前最符合代码路径的解释，但还没有实机日志证明玩家看到的闪动来自这条回退路径。微软文档要求宿主应用在包清单声明 `graphicsCaptureWithoutBorder` 能力，并调用 `GraphicsCaptureAccess.RequestAccessAsync(Borderless)` 取得用户同意，之后才能关闭边框（[捕获边框属性](https://learn.microsoft.com/en-us/uwp/api/windows.graphics.capture.graphicscapturesession.isborderrequired?view=winrt-26100)、[访问请求](https://learn.microsoft.com/en-us/uwp/api/windows.graphics.capture.graphicscaptureaccess.requestaccessasync)）。插件不能在缺少宿主能力和同意时静默隐藏系统指示。持续复用捕获会话只能把短暂闪现变成持续边框，不能直接解决体验问题。

实机复核需分别确认玩家看到的是系统彩色边框、整窗亮灭还是棋盘内容跳变，并记录出现频率。若是系统边框，下一步应在宿主侧评估声明能力和取得同意的完整流程，再决定是否支持无边框捕获。若是整窗或内容跳变，需另查游戏渲染器与 Pillow 窗口抓取，不能把现象归因给 WGC。

## 合并条件

PR 还需确认重建面板与 Python CI 修复后的结果，查明并修复 Ubuntu 和 Windows Python 3.13 的测试失败，取得 N.E.K.O `plugin-tests` 的失败日志并修复，取得 DINOv2 转换权重的随包再分发确认，并完成真实对局中的读盘、悬浮窗和截图闪屏验收。以上事项完成前不合并 `main`。
