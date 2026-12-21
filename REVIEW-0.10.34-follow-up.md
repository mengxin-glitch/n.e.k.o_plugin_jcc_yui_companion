# 0.10.34 复审与 0.10.35、0.10.36、0.10.37 修订，2026-12-21

## 0.10.37 第一批复核

海克斯识别离线对照与 0.10.36 使用相同赛季资料及随机分组。在 1280×720 与 960×540 合计 246 组中，三张全部识别由 186 组增加至 237 组。位置正确由 665/738 增至 729/738，样例内没有错误名称或品质。另行更换字体、字号、底色、布局、图标大小和压缩质量的 123 组，117 组完整、363/369 个位置正确。上述全是合成图像。易混短后缀和部分特殊字体仍会留空，玩家须在实机确认。

截图交互增加一次性系统捕获诊断，沿用现有观察授权，结束或换局会自动恢复。离线测试覆盖自动方式、普通截图偏好、观察结束、超时、鼠标按住及权限不可用。前台窗口层级重排增加受限遍历及间隔保护。面板的气氛组发送失败和重试状态通过 1280px、390px 渲染测试。

修正 16 处只取 `is_ok` 或 `is_err` 方法引用的测试断言，改为核对实际返回值。三维识别测试改为直接输入模拟强化标题，同时覆盖资料尚未加载的情形。Windows Python 3.11 源码测试通过 1,068 项，跳过 1 项需要完整赛季资料的测试。桌面客户端 14 项通过。

## 0.10.36 复核

补做 Windows 原生空帧池测试时发现 0.10.35 的资源释放顺序可能引发进程退出。把窗口和会话替换为模拟对象，使用随包的 WinRT 和实际 Direct3D 设备，等待空帧池超时后触发回收，可复现访问冲突。修复后 7 种独立进程场景共创建并释放 42 个空帧池，全部正常退出。新增 8 项自动化回归检查对象在 WinRT 反初始化前完成释放。源码测试 `1034 passed, 1 skipped`，跳过项需要完整包内的赛季资料。真实捕获边框、整屏亮灭和游戏读盘情况待玩家验证。

## 0.10.35 复核

连续观察遇到黑图后，在同一个前台棋盘窗口复用 Windows Graphics Capture。模拟 10 次读盘的结果是 1 次普通黑图、1 次启动、9 次复用、10 张不同画面。单次看图仍立即关闭。连续观察期间，按住鼠标会暂停取图，切出、停止、换局、超时或长时间闲置会释放会话。失败后限制重试频率。面板增加「仅普通截图」、恢复自动方式及诊断计数，未增加权限或关闭系统提示。

另修复语音请求「找这套阵容的视频」缺少搜索词时对字典切片的异常。优先采用当前有效的面板目标，使用本局目标和上场弈子补充无目标时的搜索。自动取词的查询按局次和实际关键词区分，换局待确认时不使用旧局资料。测试使用模拟搜索结果。

Windows Python 3.12 含 ONNX Runtime 的源码测试为 `1026 passed, 1 skipped`，跳过项需要完整包的赛季资料。桌面客户端 14 项、1280px 和 390px 两档离线渲染均通过。下文的 GitHub 运行记录属于 0.10.34。新提交的检查结果以 PR #6 对应提交为准。

## 0.10.34 审核进度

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

提交 `6fdca5ad5d787951317695c2a9be8338b21a2e77` 的独立测试运行 `50676903348` 和 `50676908310` 通过，面板重建、Ruff 和六个 Python 矩阵全部成功。N.E.K.O 验证运行 `50676903675` 中，`verify`、`plugin-tests`、`evidence` 和 `attest` 全部通过。此前市场测试失败的根因是 Linux 模拟会话被 Windows 捕获门槛挡住，另有 45 秒与 55 秒浮点边界，以及一次全局替换 `time.monotonic` 被宿主测试插件拒绝。当前提交已修复这些问题。

本地 Windows Python 3.12 结果为 `995 passed, 1 skipped`，桌面测试为 `14 passed`，跟踪的 Python 文件 Ruff 检查通过。店铺过期场景的参数化测试针对性复跑为 `6 passed`。Python 3.13 按独立 CI 依赖组合上次为 `994 passed, 2 skipped`。

## DINOv2 模型来源

固定转换版本 [`c2bb04a51fab207c420665f1946016107bffc701`](https://huggingface.co/Xenova/dinov2-small/tree/c2bb04a51fab207c420665f1946016107bffc701) 的模型卡指向 `facebook/dinov2-small`，并说明仓库提供兼容 Transformers.js 的 ONNX 权重。对应的 `onnx/model_quantized.onnx` 在 Hugging Face 记录的 SHA-256 为 `3afdc8bc63b50558d6e5770f5b799bb82455c2311183a2de43803f343a29d917`，与随包文件完全一致。Meta 的 [DINOv2 项目许可证](https://github.com/facebookresearch/dinov2/blob/main/LICENSE)和[上游模型卡](https://huggingface.co/facebook/dinov2-small)标注 Apache-2.0。Apache 2.0 将机械转换得到的 object form 纳入许可定义，仓库 `NOTICE` 已附许可证与来源信息。

Xenova 转换卡没有单独声明许可字段。现有证据支持按上游 Apache-2.0 条款分发转换文件，许可证与来源也随包提供。审核时可让维护者确认这套来源记录符合仓库发布要求。

## 安装包体积

| 候选包 | 文件大小 |
| --- | ---: |
| 0.9.80 | 500,509 字节 |
| 0.10.31 | 43,539,279 字节 |
| 0.10.34 | 43,541,410 字节 |

0.10.34 比 0.9.80 增加 43,040,901 字节，约 41.0 MiB。随包 DINOv2 模型原始大小为 24,451,943 字节，在插件包中压缩后为 19,675,271 字节。模型已在 0.10.31 包中，因此 0.10.34 相比 0.10.31 增加 2,131 字节。150 MB 目标与当前 0.10.34 功能所需包体不相称。

## 0.10.34 截图闪屏分析

插件先通过 Pillow `ImageGrab.grab(window=...)` 读取已核验的前台游戏窗口。若帧被识别为暗帧，`capture.py` 才进入 `window_capture.py`，启动一个 Windows Graphics Capture 会话读取一帧，然后立即关闭该会话。若游戏窗口的普通抓取每次都返回暗帧，这条回退路径会在每次本机读盘时重新启动。

Windows Graphics Capture 会在正在捕获的窗口周围显示系统黄色边框。因此短会话重复开启时，系统边框闪现是目前最符合代码路径的解释，但还没有实机日志证明玩家看到的闪动来自这条回退路径。微软文档要求宿主应用在包清单声明 `graphicsCaptureWithoutBorder` 能力，并调用 `GraphicsCaptureAccess.RequestAccessAsync(Borderless)` 取得用户同意，之后才能关闭边框（[捕获边框属性](https://learn.microsoft.com/en-us/uwp/api/windows.graphics.capture.graphicscapturesession.isborderrequired?view=winrt-26100)、[访问请求](https://learn.microsoft.com/en-us/uwp/api/windows.graphics.capture.graphicscaptureaccess.requestaccessasync)）。插件不能在缺少宿主能力和同意时静默隐藏系统指示。持续复用捕获会话只能把短暂闪现变成持续边框，不能直接解决体验问题。

0.10.36 实机复核时，先关闭宿主单独的屏幕分享，记录「系统捕获启动」和「复用」次数。再切换「仅普通截图」对照，区分系统彩色边框、整窗亮灭和棋盘内容跳变。若没有启动过系统捕获仍闪动，需另查游戏渲染器与普通窗口抓取。普通截图读不到棋盘时恢复自动方式。

## 合并条件

请核对 0.10.36 最新提交的独立 CI 与 N.E.K.O 验证，并在真实对局中复核棋盘读盘、悬浮窗、语音查视频和截图边框。等待维护者 review 和实机验收后再合并 `main`。
