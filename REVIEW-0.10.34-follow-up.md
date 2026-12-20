# 0.10.34 复审补充，2026-12-20

## 审核进度

复审分支为 `review/yui-0.10.34-20261221`，提交为 `37b3ebfb334575e72464ae2e397259adc8ecc395`。PR #6 仍为 open，基线是 `main` 的 `646698cb8caa6b95c976d97d9db7b5e8b87e0fa7`。

GitHub 当前没有人工 review、review comment 或指定 reviewer。复核范围包括窗口捕获与共享画面、棋盘识别与三维外观、观察调度、教练状态更新、悬浮窗进程启动、UI 构建、权限声明和随包模型说明。当前没有在这些路径中确认新的代码缺陷。大规模变更仍需维护者审阅。

## 本地验证

- Windows Python 3.12，含 ONNX Runtime 的完整 pytest 回放结果为 `995 passed, 1 skipped`。
- 唯一跳过项是 `tests/test_reference_pack.py:270`，原因是独立工作树没有完整 Windows 构建生成的 reference pack。
- `node --test tests/desktop.test.mjs` 为 14 项通过。
- `git diff --check origin/main...HEAD` 通过。
- 本地测试不能替代猫娘计划 CI 的插件测试作业，也不能替代真实对局验收。

## GitHub 检查

PR 对应的 GitHub Actions 运行号为 `50663862498`，提交为 `37b3ebfb334575e72464ae2e397259adc8ecc395`。`verify / verify` 作业通过，包含 Ruff 和市场包校验。`verify / plugin-tests` 作业失败，退出码为 1，后续 evidence 与 attest 作业被跳过。

匿名 API 返回 403，提示读取该次运行日志需要仓库管理员权限。因此目前无法确认失败发生在哪一条测试或哪一个断言。本地通过不代表该 CI 失败可以忽略。合并前需取得失败日志并让插件测试作业通过。

## 安装包体积

| 候选包 | 文件大小 |
| --- | ---: |
| 0.9.80 | 500,509 字节 |
| 0.10.31 | 43,539,279 字节 |
| 0.10.34 | 43,541,410 字节 |

0.10.34 比 0.9.80 增加 43,040,901 字节，约 41.0 MiB。随包 DINOv2 模型原始大小为 24,451,943 字节，在插件包中压缩后为 19,675,271 字节。模型已在 0.10.31 包中，因此 0.10.34 相比 0.10.31 增加 2,131 字节。150 MB 目标与当前 0.10.34 功能所需包体不相称。

## 截图闪屏

插件先通过 Pillow `ImageGrab.grab(window=...)` 读取已核验的前台游戏窗口。若帧被识别为暗帧，`capture.py` 才进入 `window_capture.py`，启动一个 Windows Graphics Capture 会话读取回退帧，然后关闭该会话。

Windows Graphics Capture 默认会在被捕获窗口周围显示系统边框。关闭边框需要宿主应用声明相应能力并通过系统 API 取得用户同意。现在无法确认玩家看到的闪动是否就是这条回退路径，因此没有在插件中尝试隐藏系统指示。实机复核时需记录闪动是彩色边框、整窗亮灭还是画面内容跳变，并确认本地读盘是否反复触发 Windows Graphics Capture。

## 合并条件

PR 还需处理 `plugin-tests` 失败，取得 DINOv2 转换权重的随包再分发确认，并完成真实对局中的读盘、悬浮窗和截图闪屏验收。以上事项完成前不合并 `main`。
