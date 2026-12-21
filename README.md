# Yui 金铲铲陪伴

**0.10.36 截图稳定性修复**。修正系统捕获在取图超时、切出游戏或停止观察时的资源释放顺序，避免关闭后仍有图形对象等待回收。已安装 0.10.35 的测试用户请使用此版本。截图方式和授权范围保持不变。

**0.10.35 截图边框与语音查视频**。普通截图能看清棋盘时，Yui 会继续使用它。开启「边看边聊」后，普通截图遇到黑图才会启动 Windows 系统捕获。连续读盘会复用同一游戏窗口的捕获会话，每次取新画面，减少反复开关边框。系统边框可能常亮。切出游戏、暂停观察或长时间没有取图时会释放会话。单独「看一眼」用完即关。

仍然闪时，在「陪伴」页的「运行状态」下方看「系统捕获启动」和「复用」次数。可以点「仅普通截图」对照。若棋盘变黑或读不到，点「恢复自动截图方式」。这个选择会保存。猫娘计划自身的屏幕分享需要单独关闭。若系统捕获启动次数一直为零，仍出现整个屏幕亮灭，请记录触发时的动作和游戏显示模式，便于另查。

说「帮我找这套阵容的教学视频」时，Yui 会优先用面板选定的有效目标阵容。没有目标阵容时，再从本局已知目标和上场弈子里取最多三个不同的名字。换局待确认时可以直接说想查的阵容。

**0.10.31 本地棋盘识别补强**。暗色棋盘增加只用于定位的血条线索，不能据此判断弈子名字、装备或敌我归属。视觉模型回复较慢时，只在同一张画面、同一回合和短时限内核对先前的外观特征，不覆盖新棋盘信息。确认一颗弈子后会跳到下一个待标记位置，快捷名单也会带入目标阵容里的弈子。离线对照和限制见 [3D 弈子识别说明](docs/figure-recognition.md)。

**0.10.30 阵容库和强化选择**。小窗点「阵容」可翻看全部赛季攻略，按主 C、任意弈子、羁绊或装备查找，空格分隔多个条件。点「按本局持牌和装备推荐」按已确认的持牌和装备排序。点「站位与运营」看详细攻略，设为目标后回小窗看缺牌。首页仍只预览三套。

开启「边看边聊」后，小窗遇到强化选择会显示三个位置，点名称展开效果。没读清的格子保留空位，点「海克斯」可在本地按名字、效果或数值补查，再点「回棋盘」。识别候选和手动查询都不会自动记为已选。说话期间仍可本地读盘，刚提出问题时会短暂让出识别机会。切走游戏、按住鼠标或画面不清时，小窗会提示原因。下一次扫描仍以观察授权、游戏前台和当前对局为准。

**0.10.29 游戏悬浮窗**。接受邀请后，独立战术窗会缩到游戏右下方，给底部商店留出位置。拖动标题栏可调整位置。「置顶」只跟随游戏和战术窗，切走后自动取消。用「精简」只看数字，用「展开」回来查资料和记录买牌。在普通浏览器页面可点「悬浮窗」打开独立窗口。窗口管理不需要开启看图。

**0.10.28 本地候选版改进「3D 弈子识别」**。在陪伴页点「本地识别自检」，分别检查文字识别和立体棋子换位。开启「边看边聊」后，在我方备战时打开战术面板的「本局」。点一个编号定格位置，按名字筛选或从快捷名单里选，点「确认我方弈子」。可以接着点小地图标记其他棋子，完成后点「返回实时」。换位后等下一次读盘，出现「像某某」表示找到本局见过的相似外观。

定格只保留位置和外观特征，最多到画面采集后 24 秒。期间后台继续读新棋盘。认错了可以重选，或选中错误的名字，点「忘记」并二次确认。该名字在本局会暂停自动学习，直到你重新手动确认。新版也会屏蔽相邻棋子的部分遮挡，并提示缺少赛季名单、血条不清或棋子重叠。

第一次遇到某个外观，需要你确认名字，或由视觉模型在同一张我方备战画面中独立认出名字和位置。当前版本从游戏画面辨认立体棋子，不能首次认全所有英雄。候选不改变持牌、星级和装备记录。外观只记在本次观察的内存里，停止观察或换局会清空。详细限制见 [3D 弈子识别说明](docs/figure-recognition.md)。

这是一个面向 Windows 上的金铲铲之战 PC 版和猫娘计划 N.E.K.O. v0.9.1 的陪伴插件。看棋盘需要在猫娘计划中配置可用的视觉模型。Yui 的回复和语音沿用你在猫娘计划里的角色与语音设置。

**0.10.26 本地候选版**。接受游戏邀请时会同时请求打开金铲铲专属面板，不论你是在浮窗、陪伴页还是桌面战术面板里点击接受。装备反馈会在「本局」记录买牌后，按同一张我方棋盘核对新穿的一件成装和背包消耗，再重算剩余推荐。画面装备读数有效期为 6 秒。

散件已经挂在弈子身上也能接着判断。比如金克丝身上有弓，背包里有拳套和大剑。同一回合里，画面核实弓变成了轻语、背包只剩大剑，Yui 就会按剩下的大剑重新给建议。

背包和穿戴对不上时，合成建议会暂停。用完最后一件散件后，空栏和没看清很难区分，可以直接告诉 Yui「金克丝穿的是羊刀和轻语，背包空了」。手动记录时，在游戏里操作后点「告诉 Yui，我已装备」。看到「其余格子待核对」时，请按按钮列出的装备逐件确认。

「本局」里，粉色标出「先拿」，青色标出「再看」，金色描边表示你选中的牌。每张牌旁边写出价格、升星或暂缓的理由。看到同名牌时按标出的买价核对。画面可能漏读，牌的顺序仅供对照。

在游戏里买完后，点实际买到的牌再点「告诉 Yui：我买了这些」。按建议全买可直接点「告诉 Yui：按建议买了」。牌没买或认错了可以更正，战斗完也能报告「还在掉血」或「稳住了」。问 Yui「上轮我买了什么」可查本局的确认记录。进入下一回合后仍可更正最近一次报告，当前商店和金币以本轮观测为准。

新画面开始识别时，Yui 会撤回旧画面的买牌建议和还在排队的买牌提醒。遇到转场或商店读不清时，上一轮的购买记录仍可更正，也可以直接告诉她当前的牌和金币。陪伴页分别显示本机读盘时间和最近一次共享画面时间。

用「修正金币、留钱或备战席」重算当前商店。买完补上实际余钱，或等下一次读盘核对。已选目标阵容时，反馈下方可查看主 C 的攻略推荐与已确认穿戴，也可直接按本局比较装备，或跳到目标阵容。

「这轮怎么买」按顺序扣同一笔金币，优先看场上升星，再看已确认的其他升星和目标缺牌。可以说「这轮留 30 金，备战席只剩一个空格」。没有报空格时，会提示照买前需要确认的数量。只把核对到的实际买价计入总价。看到的商店最多使用 6 秒，口述商店最多 20 秒。买完或换牌后说「我刷新了，现在还有 32 金」，再让 Yui 看一次。未核对到的棋子只在确实缺牌时考虑补一张。

**0.10.19 本地完整版 · 2026-12-17**。在「边看边聊」里打开强化符文三选一，专属面板「本局」会按左、中、右排列读到的选项。可以问「这轮选什么」「为什么」「还有哪一个」。本机用同版本名称和图标交叉核对，按血量、阶段、已有装备和羁绊等已知信息比较。看不清的格子保留空位。同名同图对应多种效果时，需要你核对数值。刷新后等新选项出现再问，也可以直接说「我刷新了」。只有本人确认的选择会记作已选。

画面里的三选一候选最多有效 6 秒。切到对手或战斗后，上张己方画面的穿戴信息会撤下，口述更正仍按各自时限处理。当前识别已通过合成三选一和桌面后端回放，实战中的实际布局、动画和语音效果待复核。

开启「边看边聊」，把游戏内的「阵容推荐」列表停在顶部，在专属面板「本局」点选已读到的行。可以问「第二行主 C 带什么」「哪套能用上我刚说的牌」。匹配依据是本回合口述的场上或备战席名单。打开一套阵容详情，再问「六级先上谁」「主 C 站第几排」。棋格从前到后分四排，每排从画面左边数七格。过渡等级经过两次局部识别，读不清时只列先后顺序。

本地识别按接近 16∶9 的端游默认布局匹配。滚动、遮挡和缩放会影响结果。攻略页的站位、星级和装备只用于讨论推荐方案。切回实战后等待新的己方画面。资料库的搜索结果附带本地弈子头像、技能图、装备和道具图、羁绊或强化图标。

己方备战时，插件在本机查找血条下的装备组。视觉模型确认的弈子、血条位置和图标相符时，「本局」头像下方会显示对应的装备。位置或装备有一项缺失时，尝试用同回合 15 秒内两次经过视角核对的画面复核。比如只看清了布隆的位置，金克丝仍可凭两次一致的独有装备组合和稳定的血条位置确认穿戴。重名、血条重叠、其他人占用同一位置或证据冲突时，展开名单可查看待确认项。

画面里的装备记录最多保留 6 秒。玩家可以说「场上那只金克丝两星，已经穿了羊刀」，纠正的字段独立计时，在本回合内最多保留 55 秒，前 35 秒优先采信玩家。自动看游戏窗口时，若同一张图已在本地读到回合和独立的装备组，就在这次看图请求里附上血条中心坐标。弈子三维模型、实战星级和敌我归属仍需视觉模型或玩家确认。每 6 秒的本地读盘只能定位图标，自动看图间隔较长时，第二次核对可能需要玩家主动再问一次。

在「本局」可以核对我方上场弈子和备战席，查看已记录的星级、形态及装备。已确认空装和装备待确认分别显示。同名弈子逐只列出。名单来自本轮已确认的己方画面和玩家口述，头像用于核对记录。

进入「边看边聊」后，在专属面板「本局」核对商店牌名、读到的价格、回合、金币和装备。Yui 会结合本轮已知对子或追牌进度，列出升星还要买几张、共花多少、买完剩多少。买完会低于留钱目标时，面板会提醒你。「资料库」展示本地图鉴和装备图标的准备进度。重启后先加载已保存的官网资料，再核对赛季。

可以问「左边有哪些散件」「这两件能合什么」。确认是自己的棋盘后，Yui 会用同一张图里的散件查当季配方。拖走装备后再问，新画面还在识别时会提示等待。共用散件的配方只能选其中一种。你也可以直接说「我手里只有一把弓和一根大棒」来更正。新版的整局体验和连续语音仍待复测。[本轮验证记录与复测步骤](REVIEW.md#本轮验证记录)

**English.** Yui JCC Companion is a Windows plugin for N.E.K.O. and Golden Spatula PC (金铲铲之战). Use **Chat only** for build, trait and augment questions, or **Watch and chat** to have your companion check the foreground game window. The **Yui Tactics Panel** groups match facts, lineup recommendations, equipment, matchups, videos and the searchable catalogue. Its matchup analysis uses the opponents you report and the same season data used by the chat adviser. Scores are rule-based estimates, not win-rate statistics. Use **Open tactics in browser** from the companion panel to view the same match in a browser. N.E.K.O. processes screenshots with your configured vision model. Third-party cloud providers receive the images when you use their service. Both panels follow the language selected in N.E.K.O.

**0.10.31 local board recognition update.** Dark-board bar cues now help locate unit positions. They do not establish names, equipment or ownership. A late vision reply can be checked against features from its exact, still-current image for a short period without replacing newer board facts. Confirming one unit advances to the next unmarked position, and quick picks include units from the target lineup. See the [3D unit recognition notes](docs/figure-recognition.md) for offline comparisons and limitations.

**0.10.28 local candidate.** On your preparation board, select a number to hold the map for labeling. Filter by name, pick a unit and select “Confirm ally”. Select “Back to live” when done. The map expires 24 seconds after capture. Forgetting a unit removes its examples and pauses automatic learning for that name until you confirm it again. A new appearance needs a manual label or a separate, verified board observation. Suggestions leave your roster unchanged. Stopping observation or starting another match clears the in-memory gallery.

Accepting a game invitation requests the dedicated tactics panel from the floating card, companion page, or desktop tactics page. Open the carry comparison after recording a purchase. If one new equipped item and the exact inventory cost agree on the same view of your board, Yui updates the comparison using the remaining items. Screen evidence expires after six seconds. Conflicting evidence pauses crafting advice. You can tell Yui which items are equipped and what’s left, or select “Tell Yui I equipped it” after equipping the item in game.

On the Match tab, pink marks the first purchase, cyan marks a follow-up, and a gold outline marks your selection. After buying in game, select the cards you actually took and tell Yui to record them, or tell her you bought the full recommendation. These controls only record what you did. They do not click the game. While a card is selected, the main balance shows only that purchase and the full-plan budget stays in its collapsed details. Correct the gold, reserve or free bench slots to recalculate. “Still losing HP” prioritizes immediate upgrades through the next round. Shop plans expire after six seconds for a screen observation or twenty seconds for a spoken report.

**0.10.19 local full build.** In Watch and chat, the Match tab compares visible augment names with their icons and keeps left, middle and right slots in place. Missing cards stay unverified. Ask which choice fits the current board and why. Refreshing the offer retires the previous recommendation. Screen options expire after six seconds. The reader has been tested with synthetic choice panels. Live layouts and voice responses still need a full match test.

In Watch and chat, open the top of the PC recommendation list and select a detected row in Match to compare suggested items and units you reported this round. Open a single guide for verified positions on the 4 × 7 grid, target stars and leveling steps. Blurry level labels fall back to step numbers. Scrolling, overlaps and nonstandard layouts can hide matches. Library results now include local portraits, ability art, items, traits and augments. On your preparation board it checks item icons below health bars against the unit and position reported by your vision model. Ambiguous assignments stay unconfirmed. Screen-based equipment expires after six seconds. Spoken corrections to stars and equipment have separate clocks within the current round. Live unit identity still depends on the configured model or your report.

The match panel shows the recorded board and bench with separate entries for each unit, including known stars, forms and items. A bundled edition lets you browse the reference library before the first online sync. Portraits illustrate recorded units. Live analysis uses data verified for your patch.

Check the match panel for shop cards, readable prices and possible upgrades. When Yui can match your holdings, the current shop and your gold, the purchase plan shows the cost and running balance for each step. Cards with unclear prices show their names only. Shop scans and recipe suggestions expire six seconds after capture. The library shows download progress. Yui stores public game data and item icon signatures locally. Match records, screenshots and chat stay out of this store. Fresh entries are ready for local lookups after a restart. The item reader works best on near-16:9 PC boards and can miss unclear icons. A full match and live voice follow-ups still need player testing.

In the companion panel, set **Chat mode** to **Auto** to follow the Golden Spatula game process. Switching windows keeps Game chat active. The panel also offers manual Game and Everyday modes, and you can add other games by executable path in plugin settings. Mode changes quietly guide the character's replies. N.E.K.O. manages its own proactive conversations separately.

**采集边界**。插件只自行截取已识别的前台金铲铲游戏窗口，不读取游戏进程内存，不向游戏进程注入代码，也不模拟键盘输入、鼠标点击或拖拽。使用前请核对游戏规则，反作弊判定及账号处罚风险由使用者自行承担。

**语音共享棋盘**。接受「边看边聊」后，在猫娘计划开启语音控制和「屏幕分享」，选金铲铲棋盘窗口并勾选「记住窗口」。切回棋盘后可以直接问「这三个海克斯选哪个」。专属面板顶部会显示最近一次使用了语音共享还是窗口截图，以及距今秒数。宿主单独管理共享范围，部分情况下窗口丢失可能切为全屏。结束时在猫娘计划里关闭屏幕分享。

**Voice sharing.** Choose **Watch and chat**, start a voice call in N.E.K.O., then share the Golden Spatula window and enable **Remember window**. The panel reports the source and age of the last board check. N.E.K.O. manages screen sharing separately and may switch to the whole screen if a window disappears. Stop sharing in N.E.K.O. when finished.

**Capture border.** If ordinary screenshots are blank, Watch and chat can keep one Windows capture session open for the foreground game window. A steady border may remain visible. In the companion panel, try **Use basic screenshots only** to compare. Choose **Restore automatic capture method** if the board becomes unreadable. This preference persists across restarts.

审核说明包含所需权限、数据去向和复测步骤。[审核说明](REVIEW.md)

## 语音和自动解说

原版 N.E.K.O. 0.9.1 可以在「语音控制」里问装备、阵容和对位。实际收音、转写、合成和静默退出由猫娘计划管理。遇到「已离开」先核对角色和语音连接。遇到「繁忙」时，在陪伴页展开「聊天工具活动」，可以确认问题是否到达插件。

实时语音开启时，想听自动看图解说，请允许插件「读取会话」并保持面板打开。收到玩家输入、角色回复或正在播放的回执时，Yui 会让出这一轮。面板停止刷新约 20 秒、权限撤销或语音连接状态不明时，自动看图回复和事件播报暂停。本地读盘仍按原有条件运行，也可以直接问 Yui 或点「看一眼棋盘」。

陪伴页「运行状态」会分别显示游戏窗口、最近读盘时间、语音连接、主动语音推荐条件和专属面板入口。主动推荐显示就绪只表示当前模式、播报设置和语音回执允许提交提醒，不代表每次识别都准确，也不等于猫娘计划已经实际播放声音。

独立测试宿主 v14 另加了 Lanlan 打断后的轮次恢复、短暂音频拥堵处理，以及离线思考单次请求最多 17 张图的限制。使用原版时，打断后连续追问仍可能遇到繁忙、超时或漏答。上述补丁需要单独的宿主支持，实时云端的跨轮历史由服务端管理。

**Voice on stock N.E.K.O.** The host handles microphone access, transcription, playback and idle disconnects. For automatic commentary during a voice call, allow **Read conversations** and keep the panel open. If activity signals are unavailable, you can still ask for a board check. The separate v14 test host adds interrupted-turn recovery, audio buffering fixes and a 17-image cap per offline reasoning request. Stock builds may still time out after interruptions.

The companion page’s **Runtime status** shows game detection, the latest board read, voice connection, proactive-commentary readiness and the dedicated panel entry. “Ready” means the current mode, narration settings and voice receipts allow a tip to be submitted. It does not guarantee recognition accuracy or confirm that N.E.K.O. played audio.

## 让 Yui 讲讲

点首页推荐或阵容、装备、对位、强化结果旁的「让 YUI 讲讲」，角色会话会收到这条建议和理由。打开猫娘计划的实时语音后，可以直接问「这把弓和大棒怎么合」「对面谁是主力」「这三个海克斯怎么选」。再问「那给谁呢」「换一个呢」「为什么呀」或「再说一次」，会沿用最近一次有效建议。普通追问最多保留 90 秒，换局、换人设或局面更新时提前失效。

「自动讲解」默认关闭。开启陪伴后打开它，主动查询本局阵容、装备、对位或强化时会简短讲一次。连续查询会合并，后台刷新保持安静。想让 Yui 根据画面主动提醒，确认「边看边聊」，在陪伴页的自动事件播报里打开「战术提醒」。每次确认棋盘后最多选一条建议，优先考虑稳血、能立即升星的商店牌、可合装备和有来牌依据的转阵容机会。人设会调整可行选项的优先顺序。

侦察时由你切到对手棋盘。画面能确认归属和弈子时，Yui 会估计对方主力、伤害类型和可用的反制装备。对位页可切换侦察结果和手动名单。侦察随截图、回合或对局变化失效，最多保留 55 秒。商店升星提醒最多保留 20 秒。

面板向本机猫娘计划读取所选角色的语音连接状态。只有宿主提供相应信号，才会显示收音或播放中。支持会话事件的宿主还可单独授权 `plugin_sdk.main_agent.conversations:read`，让面板显示输入、回复和播放进度。该权限允许接收含正文的会话事件，插件只提取状态和临时编号。面板停止刷新约 20 秒后解除订阅。讲解已提交表示猫娘计划已接收请求，实际出声取决于当前语音会话。

**English.** Choose **Ask YUI to explain** next to a result, then ask who should take the item, why, or what else could work. **Automatic explanations** are off by default. **Watch and chat** can suggest one move per confirmed board and analyze enemies you scout. The panel checks the local voice connection. Optional conversation access enables reply and playback indicators on supported hosts. Events can include message text. The plugin retains only short-lived status and identifiers for these indicators.

## 近期更新

- 0.10.15 本地完整版随附固定版本的图鉴、阵容和图片。首次联网前可先在「资料库」查装备、弈子、羁绊和强化，或在「阵容」浏览攻略。界面标明随包来源，联网核对后优先使用对应版本的官网资料。问「我场上和备战席各有谁，谁穿了什么」时，Yui 可以查阅本轮已记录的名单。
- 0.10.14 商店识别按当季弈子名核对。重复牌按格计数，同一格出现冲突时跳过。对牌名右侧金币图案旁的数字做两次局部识别，两次结果一致且置信度足够才列出买价。换牌后可问「现在这排能升谁，买完还能剩多少」。旧版单独列出每条升星机会。0.10.20 起「这轮怎么买」会在同一笔预算内计算拿牌顺序。
- 0.10.13 图鉴刷新由独立定时任务负责。启动时先恢复本地资料，再在线核对版本。缺少的资料表和装备图标会自动重试。「本局」只用同一张己方棋盘里看到的散件列出配方，采集满 6 秒就撤下。弈子出装沿用本轮己方记录。散件移出装备栏后，穿戴者需要通过画面或玩家口述确认。
- 0.10.12 自动分析会在发送前复查语音状态。接通语音却收不到回执时，面板显示暂停原因。自动观察最多等 3 秒核对同一张图，教练和聊天都只引用最近 6 秒的装备栏候选。启动时校验角色名格式，鼠标保护遇到连续异常会在清理后等待 30 秒重试。
- 0.10.11 同一张己方棋盘上的散件可以查询当季配方。拖走装备或收到新画面后，先前截图里的空闲装备会失效，玩家口述的更正单独保留。
- 0.10.10 定时任务结束前等本地识别完成。端游左侧装备栏逐格比对图标，同名散件按格计数，模糊格留空。
- 0.10.9 区分游戏窗口、组队房间和局内读数。自动观察遇到首次识别较慢时，等待本机识别完成后再检查新画面。面板重载时，自动模式也可以从已打开的游戏窗口发出一次邀请。
- 0.10.8 支持 Windows 单窗口捕获重试，捕获时 Windows 可能短暂显示窗口边框。识别金币时排除商店底部的卡牌价格。语音提问触发的补图过期后，恢复按原间隔观察。主动点击「看一眼」时仍保留手动重试。
- 0.10.7 语音直接提问时，本地识别最多等待 120 毫秒。后台忙时只保留最近一次有效请求的画面。切换对局、暂停观察或玩家更正信息后，清除等待中的画面。重新打开面板会及时恢复已授权的语音回执。旧版战术窗口首次升级后需重新打开一次。
- 0.10.6 在「边看边聊」里主动请 Yui 看棋盘时，本地识别会复用本次已授权的画面。连续说话时自动解说仍会让你先说。共享画面的时效从实际采集时刻算起。
- 0.10.5 默认可以直接拖动已解锁的 Yui 和聊天框顶栏。从棋盘拖装备时，遮住游戏的桌宠和聊天框临时让开，松开鼠标后恢复。战术面板可切换「直接拖动」与「全程穿透」。
- **Move Yui and chat.** Drag the unlocked character or the chat title bar directly. Drags that start on the board pass through overlapping windows until release. Choose **Always pass through** if an overlay covers the start of a drag, then **Direct drag** when ready.
- 0.10.4 主动点「看一眼」后会保留这次请求，等候对局分析。超过 40 秒未收到回执，自动发图暂停，已开启的本地识别继续运行。收到这次分析或手动重试成功后恢复。接受开局邀请后会核实战术窗口是否出现，启动较慢时给出手动入口。
- 0.10.3 在开局浮窗或聊天邀请里点「边看边聊」或「安静陪聊」，会一并打开本机战术面板。已打开的独立窗口会恢复显示。点「这次跳过」或直接在面板回应时不会重复打开。
- **Invitation and tactics.** Accepting a pop-up or chat invitation opens the local tactics page in a Microsoft Edge app window. On hosts with permission controls, this uses the optional **Start external programs** permission. You can also open the page from the companion panel.
- 选择「全程穿透」后，仍可按住 `Ctrl` 和左侧 `Alt` 临时拖动角色，或在陪伴页点「临时调整位置」。临时调整持续 20 秒，正在拖动时会等待松手。
- 0.10.1 加入本地读盘。开启「边看边聊」后，空闲时约每 6 秒检查一次前台棋盘。战术面板「本局」显示最多 12 秒的候选读数。可问「本地读到了什么」，或在陪伴页点「本地识别自检」检查内置 OCR，样例在内存中生成。
- 本地识别使用猫娘计划附带的中文 RapidOCR。回合按位置和格式核对，金币需有文字或金币图标，血量需有明确文字或本人标识。商店按画面从左到右显示读到的弈子，保留重名。装备名按赛季图鉴核对，基础装备与常规成装还会比对官网图标。画面可见装备仅供核对归属，空闲背包与已穿装备仍需单独确认。
- 陪伴页的「本地识别自检」会区分样例通过、识别失败和 OCR 后端缺失。后端缺失时先修复宿主运行环境再依赖本地读盘，视觉模型仍可按原有授权处理单次看图。
- 在己方视角得到确认后，教练只用最近 3 秒内、画面特征吻合且回合相容的读数补缺。玩家口述和当前问题中已有的数字优先。OCR 在本机运行，图标比对会下载官网公开参考图。单次看图、云端视觉和语音共享仍按各自的授权处理。
- **Local recognition** runs during Watch and chat. The Match page shows recent candidate readings for round, gold, explicitly labeled player health, shop cards and visible items. The companion page offers a local sample test. The plugin fetches public item references from the official catalogue and compares them locally.
- 0.10.0 优先复用猫娘计划在语音中已经送到模型的共享棋盘，支持直接提问和画面变化后提前分析。回到安静陪聊时，插件停止自动检查。
- 0.9.80 引入启动后后台预取的机制。0.10.13 起由图鉴定时任务独立完成下载和保存。
- 0.9.78 对局问答优先给出下一步。单次提问等待官网资料的预算从 6 秒缩短到 2 秒，连续追问复用同一次下载。官网较慢时先按已确认的局面回答，稍后可以再问。云端识别、生成和播音另计。
- 0.9.78 连续问两件装备时，后到的旧结果会让位给最新问题。收到宿主的说话、回复或播放信号时，自动看图和讲解会暂缓，减少抢话。
- 0.9.77 开局邀请支持「就绪」和「安静陪聊」。猫娘计划会优先弹出可点击的陪玩邀请，兼容模式会在角色聊天发卡片并提示。选择「边看边聊」才会开始定时看图。
- 0.9.76 修复猫娘计划重启插件时，已结束的预览和图鉴任务可能中断退出清理的问题。退出时会优先恢复桌宠和鼠标交互。
- 0.9.75 增加战术讲解、短追问、按人设排序的主动提醒、侦察分析和语音状态。面板与聊天共用同一套配装和对位规则。

- 0.9.74 装备建议在聊天里用“羊刀”“青龙刀”等当前版本已核对的俗称，装备图鉴和结构化结果保留正式名称。第一次查询刚加载图鉴时也会应用对应赛季的叫法。陪伴页会用中英文显示需要补充信息、这回合没有常规强化等查询结果。
- 0.9.73 修复桌宠主体移开棋盘后，单独覆盖棋盘的触摸层仍会拦住鼠标的问题。插件分别检查各层的位置，切出游戏时恢复原有窗口样式。
- 0.9.73 遇到慢查询时会给回复留出时间，追问可以重新查询之前失败的资料。普通播报在 75 秒后过期，整局胜负保留 180 秒。宿主拒收时每隔 10 秒重试，最多重试 3 次。陪伴页会显示后台查询数和未送达状态。
- 0.9.73 同一回合内口述血量、金币和人口最多保留 80 秒，切换回合时清理。只更新普通装备时保留已有纹章。追牌和商店共用留钱规则，濒临淘汰时优先考虑已经在商店里的升星牌，玩家明确指定的底线优先。可以告诉 Yui「这张牌七人口才出，我现在六人口」，她会先建议停搜。最低人口由你确认。
- 0.9.72 的专属窗口在开局前展示同版本官网阵容、主 C 和出装。手选目标可带入首次陪伴，明确开新局时清空。对局中按数值显示来源与时间，结算后可展开最近六个有记录的回合。陪伴页的「聊天工具记录」显示最近三次调用及耗时。
- 0.9.72 修复自动欢呼误报发送失败、旧刷新覆盖新操作、过期预览和窄窗口站位图越界。手动刷新官网资料时也会更新阵容攻略和弈子解锁条件。
- 0.9.71 在「陪伴面板 → 主动播报」增加「吃鸡欢呼」。开启边看边聊后，视觉模型从有效截图中确认本人整局结算为第一名，Yui 会按当前人设提交一次欢呼。单次看图在当前对话回应。已口头报喜、重复观察、静音和预演均会抑制额外播报。
- 0.9.70 结合手里的主 C、已穿装备、空闲成装和可合散件讲清首选阵容。教练回复保留站位和出装，图片地址留给专属面板。配装会考虑娑娜无法触发普攻回蓝。
- 0.9.70 可识别“三杠二”“金”“彩色”和 `gold` 等档位或回合表述。已核对 19.19.2 的客串名单、K/DA 总星级、纳什男爵占位、回蓝装、开场奇遇和金克丝攻略的牌库参考。
- 0.9.69 将单次看图和连续观察分别确认。语音教练一次提问中的官网查询共用 6 秒预算。超时后优先按已确认的持牌数和强化说明回答。
- 0.9.69 发送邀请、点评与模式提示时释放对局和聊天状态锁。播报期间新到的事件会保留到下次。默认观察间隔下，切到对手再回来仍可对比己方升星，旧棋盘仅用于对比变化。
- 0.9.68 修复了自动看图在截图或上传期间撞上新提问时仍插入点评的问题。检测到新的工具回合后，自动点评会让出当前对话，空闲后重新观察。手动看图按请求继续。
- 0.9.68 修复了首次查图鉴误报忙碌、换局后沿用旧建议和结束陪伴再开游戏时看图超时的问题。面板会显示当前聊天对应的游戏，路径失效时提示更新设置。聊天状态只返回安装状态，完整安装路径留在本机。
- 0.9.68 的目标阵容跟随本局，继续本局时保留，开新一局时清除。截图可以记录已确认的连胜或连败。选秀和纹章建议会核对已上场的同名弈子、佩戴人选和材料数量。强化选择回合或历史档位有冲突时，Yui 会先请玩家确认。
- 0.9.67 修复了后台开着其他游戏时，金铲铲棋盘进程短暂消失就切换聊天模式并暂停看图的问题。连续约 6 秒检测不到棋盘后，才结束自动看图并保留本局记录。
- 0.9.66 修复了多个启动器注册项并存时，陪伴面板可能把已安装的棋盘资源判断为缺失的问题。启动器的注册表图标路径带资源编号时，也能找到对应的程序。
- 0.9.65 为主动播报增加了静默预演和逐项事件开关，面板会显示待处理、延后、去重、提交和失败重试状态。自动游戏模式会按已配置的金铲铲棋盘路径识别进程，兼容 `x64/package/jkchess_hd.exe` 和 `game/x64/package/jkchess_hd.exe` 两种布局。退出棋盘后停止自动看图并保留本局记录。
- 0.9.65：陪伴面板会显示本机金铲铲安装状态。启动器已安装但棋盘资源未下载时，会明确提示先在启动器中完成安装或更新。
- 0.9.64：增加主动事件播报仲裁。屏幕识别产生的关键事件会在语音空闲后优先播报，普通事件等待短窗口合并，环境变化只留在面板；用户正在说话、角色工具仍在处理、需要确认新旧对局时会延后。发送失败会保留待播报事件并重试，面板会显示待播报数量、延后次数、去重次数和最近仲裁结果。
- 0.9.63 为事件增加了气氛提示。整局输掉优先安慰，三星完成会明确欢呼，危险掉血会先提醒保血，普通升星或强化只做一句轻量承接。
- 0.9.62：增加 `jcc_coach` 旧宿主入口兼容转发，旧路由误把模型工具当普通插件入口时会复用同一套对局教练逻辑，不再直接返回入口不存在。
- 0.9.61：连续识别到多次局面变化时，在 8 秒短窗口内合并最近事件，保留掉血、回合、升星和装备等变化的优先级与来源；超过窗口后只显示新事件，避免旧事件跨回合堆积。
- 0.9.60：「结束陪伴」和对局中的「新一局」会先确认再清空本局记录。边看边聊满 90 分钟转为安静陪聊时，角色聊天和陪伴面板都会提示，本局记录保留。专属窗口在等待邀请、换局确认、棋盘或看图结果时每 2 秒刷新。窄窗口下局面速览自动换行，资料核对时间按插件语言显示。语音里的「阳刀」可识别为鬼索的狂暴之刃；牌库查询的星级参数改为整数范围，Gemini 实时语音线路调用更稳定。对局教练结果增加最近局面变化、来源、新鲜度和本局修订号。
- 0.9.59 为鬼索的狂暴之刃补充语音识别俗称「阳刀」。
- 0.9.58 恢复完整工具参数说明，将牌库查询的星级参数改为整数范围。
- 0.9.57 调整聊天工具的参数声明，按层级保留描述。
- 0.9.56 精简聊天工具文案和嵌套参数中的重复说明。
- 0.9.55。金铲铲专属窗口随猫娘计划的语言打开，连接失败时会提示如何回到战术面板。插件重启时会检查并恢复上次中断留下的桌宠鼠标穿透和聊天浮窗层级。装备俗称已核对到 S20 的 19.19.2 图鉴。
- 0.9.54：陪玩回复使用自然的玩家口语，按赛季资料优先使用「羊刀」「青龙刀」等装备常用叫法。查询和资料面板保留官网名称。
- 新增「资料库与建议」接口，面板和角色聊天共用：分类浏览资料库、合成建议、装备适配度、装备和强化强度分、强化搭配、敌方对位、阵营纹章、阵容需求、选秀建议和弈子星级数值。
- 战术面板改为分区：本局、阵容、装备、对位、视频、资料库，顶部按钮切换。
- 「问阵容」分步流程：按手牌推荐、按主C或羁绊找、或浏览攻略；阵容卡显示站位格子、已有和还缺的弈子，可定为目标阵容或直接问 Yui。
- 「视频」区搜索 B 站攻略视频，搜不到时给出 B 站搜索页链接。
- 「对位」区可输入侦察到的敌方弈子，按本局确认的阵容与背包分析威胁和可做的针对装备；「本局」区可查询阵容需求和选秀建议。装备、强化和阵容评分按官网效果、攻略与当前局面估算，不是胜率。
- 战术面板换成新的视觉设计：顶部渐变状态栏、分区标签、六边形站位格子和评分条。
- 战术面板新增「查资料」搜索和「资料库」手动刷新，和角色聊天共用同一份官网资料。
- 陪伴面板可在浏览器直接打开战术面板，沿用猫娘计划中正在运行的插件与对局状态。
- 陪玩面板增加局面速览、游戏识别状态和专注模式，战术面板也可单独进入该模式。
- 在战术面板报告单轮或整局结果后，插件会提交按当前人设生成回应的请求。面板只确认猫娘计划是否接受了请求，无法确认角色是否生成了回复或播放了语音。

## 安装

1. 有安装包时，在猫娘计划的「插件管理」里导入 `.neko-plugin`，然后启动 **Yui 金铲铲陪伴**。已安装旧版时，导入后确认升级。要在打开猫娘计划时自动加载，请同时开启猫娘计划的插件总开关和插件卡片的「自动启动」。
2. 让金铲铲启动器或棋盘在前台停留几秒，YUI 会通过猫娘计划的浮窗邀请你。自动模式下，如果插件启动时游戏已经开着，确认游戏进程和唯一未最小化的棋盘后也会发出邀请。可以在角色聊天或陪伴面板回应。点「边看边聊」授权本次观察，切回前台棋盘后开始读盘。点「安静陪聊」只聊天。点「这次跳过」后，同一次启动期间会保持当前模式。邀请默认开启，可在陪伴面板关闭。自定义角色可以在插件配置改「角色名称」，重启插件后生效。
3. 进入游戏后可以在角色聊天里提问。要看图，点面板里的「看一眼棋盘」，在 25 秒内切回游戏。也可以在角色聊天里说「Yui，陪我打一把金铲铲」或直接请她看棋盘。

「角色名称」默认是 `YUI`，请填写猫娘计划里实际使用的名字。英文字符计 1 个单位，汉字计 2 个，最多 60 个单位。名称格式无效时，启动提示会引导你修改配置。名称格式正确但角色选错时，请核对当前角色和插件配置。

用源码调试时，可在插件管理器的「开发模式」加载包含 `plugin.toml` 的 `jcc_yui_companion` 文件夹。

**随包资料**。本地完整版的 `resources/season.json` 和 `static/atlas` 由构建工具从金铲铲官网图鉴和公开攻略生成。2026 年 12 月 16 日的 19.19.2 版收录 8 份资料、97 张弈子、形态和召唤物头像、150 张装备图片和 49 份常规装备识别特征。启动时检查资料摘要，图片单独校验。离线版供查阅，实时装备认定需要官网版本和图标地址相符。后续版本会继续自动核对官网，跨赛季的旧图片停止匹配。本轮发布文件保存在本地，源码仓库只包含构建工具。

**本地图鉴**。首次联网时，插件从官网获取赛季索引，优先下载装备和弈子，随后分批补齐羁绊、阵容、强化、解锁条件等资料。装备图标下载后提取 6×6 的颜色特征。猫娘计划给本插件分配的 SQLite 存储只保存官网公开资料、核对时间、图标特征及校验信息。截图、对局记录和聊天内容均排除在该资料库之外。宿主关闭存储时使用内存缓存。

重启后先按原始核对时间恢复。30 分钟内的有效资料可直接查询，后台会核对官网索引。断网时过期资料标为缓存，仅供查阅。启动时跳过超过 7 天的资料、来源异常或校验失败的记录。赛季或版本变更后按新索引重建。网络恢复后自动补齐缺项，图标按名称、来源和版本复用。可在「资料库」手动刷新。玩家配置的云端视觉、聊天和语音服务仍需联网。

## Yui 战术面板

### 金铲铲专属窗口

0.9.53 优化金铲铲专属窗口的启动状态、侧栏、导航和卡片样式，并修复本局速览卡片的内边距。页面提供本局、阵容、装备、对位、视频、资料库和 Yui 陪伴控制，直接复用原有的战术界面、阵容卡、站位图和目标阵容流程。桌面「Yui 金铲铲战术面板」快捷方式可直接打开此页面。请保持原版猫娘计划和插件运行，窗口会读取同一局的状态。

**English.** The dedicated Golden Spatula window provides match advice, lineups, items, matchups, videos, the catalogue and companion controls. Open `/plugin/jcc_yui_companion/ui/` on your N.E.K.O. plugin server. It shares the running plugin's match state.

从陪伴面板打开时，专属窗口沿用面板语言。桌面快捷方式会读取猫娘计划的语言，读取失败时用浏览器语言。界面提供简体中文和英文，图鉴内容沿用国服原文。宿主未提供专属窗口时，可以直接在插件详情打开「Yui 战术面板」。

此页面的前端由 `ui/panel.tsx`、`ui/tactics.tsx`、`ui/tactics-*.tsx`、`ui/desktop.tsx` 和中英文文案生成。在插件目录执行 `node scripts/build-desktop.mjs <猫娘计划源码目录>` 后，将生成的 `static/` 文件一起打包。`static/build.json` 记录构建所用猫娘计划源码的提交及 UI Kit 文件校验值。

在插件详情打开「Yui 战术面板」，点「进入专注模式」可隐藏插件管理器的其他页面区域并展开面板。本局速览显示近期确认的回合、血量、金币和人口，以及已记住的建议。先告诉 Yui 手上的棋子和装备，再点「按本局推荐」。匹配时会考虑主 C 已穿的装备、空闲成装和能合的装备。同名弈子有多种形态时，可以报「场上是 K/DA 阿卡丽」。想在开局前找方向时，可直接点「浏览赛季攻略」。

面板顶部按钮在「本局」「阵容」「装备」「对位」「视频」「资料库」之间切换。「阵容」里的「问阵容」先选怎么找：按本局手牌推荐、输入想玩的主C/羁绊/阵容名，或浏览官网攻略。官网攻略带坐标时，阵容卡会画出 4×7 站位格子，金色边框是主C，可以翻转前后排。点「定为目标阵容」后，「本局」会按已确认的弈子显示已有几只、还缺哪些。开新一局时目标会清空，继续本局时保留。「问 Yui 这套怎么玩」会把攻略内容和缺牌情况发到角色聊天，也可以附一句自己的问题。

「视频」区和聊天工具都能按阵容、弈子或问题搜索 B 站视频。查询会自动加上「金铲铲」，通过 B 站网页搜索接口发送临时访客标识和搜索词。说「搜这套」时，搜索词可能包含目标阵容名或本局弈子名。接口失效时可以使用返回的 B 站搜索页链接。

在「对位」区填写侦察到的对手弈子并运行分析，可查看对手威胁、活跃羁绊、同行弈子，以及当前背包可做的针对装备。结果结合本局已确认的阵容、装备和官网资料。没有录入对手时，Yui 会提示补充；图鉴匹配不上的名字也会单独提示。「本局」里的「阵容当前需求」和「选秀建议」可分别按按钮运行。顶部连胜或连败只显示当前对局已确认的识别结果。

在「金铲铲陪伴」里点「打开金铲铲专属面板」可直接进入游戏工作区。桌面快捷方式会把此页面打开为独立窗口。该窗口和桌宠共用猫娘计划当前的插件进程，请保持猫娘计划和插件运行。

从邀请打开独立窗口使用 Windows 注册的 Microsoft Edge。支持细分权限的猫娘计划需要为插件允许可选的「启动外部程序」。未授权或系统找不到 Edge 时，陪伴模式仍会生效，聊天中会提示手动入口。麦克风由猫娘计划的「语音控制」单独开启。

「装备适配与性价比」可沿用已报阵容和库存，也可以指定弈子、形态和最多三件装备。面板会列出适配理由、已持有成装、所需散件、装备格和装备效果。适配收益相同时，优先省散件的方案。

「查资料」可以直接搜弈子、羁绊、装备和强化，也认常用简称和装备俗称。聊天回复会优先使用已核对版本的玩家常用装备叫法，例如「羊刀」；资料面板继续展示官网名称。面板和角色聊天走同一个官网查询，每次结果都标明赛季、版本和核对时间，用的是缓存时会提示。面板底部的「资料库」显示当前官网资料的版本和核对时间，点「立即刷新官网资料」会重新下载，半分钟内只能刷新一次。官网连不上时继续用上次成功取得的快照。

「资料库与建议」（面板动作 `tactics_analyze`，聊天工具 `jcc_advisor`）使用同一套分析规则。装备页的「更多分析」可查询合成顺序、已穿装备适配、装备或强化评分、强化搭配、纹章、弈子星级数值；本局页可查阵容需求和选秀；对位页结合玩家输入的敌方弈子给出威胁与针对装备。分数按官网效果、同版本官网攻略和已确认局面估算，不是对局胜率统计。查询会标记赛季、版本和缓存状态，局内事实或官网数据版本变更后旧结果会失效。

「气氛组」按当前人设回应一轮或整局的胜负。点战术面板的胜负按钮后，插件会向猫娘计划提交回应请求。面板会显示猫娘计划是否接受了请求。接受只代表请求已进入本地提交流程，不代表角色已生成回复或播放语音，实际处理由猫娘计划当前会话决定。你也可以在角色聊天说「这轮赢了」「这轮输了」或「我吃鸡了」。

看图或口述局面时，Yui 会按本局情况庆祝吃鸡和三星、安慰失利或提醒保血。自动欢呼需要定时观察恰好看到本人结算页。结算页很快关闭时，也可以说「我吃鸡了」或在「本局」里报喜。玩家纠正误读的零血后，插件撤销待发的安慰并恢复事件播报。面板的「已提交」表示消息已交给猫娘计划，实际出声取决于当前角色语音会话。

## 角色和说话节奏

插件把建议发给配置里绑定的角色，由这个角色用自己的称呼、语气和音色回复。局内发问先给一句能用的结论，必要时再补理由。开了「边看边聊」时可以简短回应升星、掉血或结算。复盘时先接住你刚说的结果，再回看一两手。自定义角色也按同样的方式陪玩。

在「陪伴面板 → 聊天模式」选择「自动」「游戏」或「日常」。默认的「自动」在检测到棋盘进程 `jkchess_hd.exe` 后切到金铲铲聊天，切到别的窗口时继续保持。持续约 6 秒检测不到棋盘进程后，聊天模式转到已检测到的其他游戏，或回到日常。单独打开金铲铲启动器时，面板仍显示「日常聊天」。如果在配置里指定了金铲铲程序完整路径，自动模式会核对对应棋盘进程的完整路径。文字或实时语音也可以说「切到游戏模式」或「恢复自动切换」。

手动选「游戏」或「日常」会保持到再次切换。棋盘进程退出时，插件会结束自动看图并保留本局记录。其他游戏可以手动切换，也可以在插件「配置 → 自定义游戏」添加运行中的程序并重启插件。游戏聊天把模式提示静默交给 Yui，让她优先聊当前游戏。开局邀请、看图、对局记录和胜负回应按各自的设置与操作运行。猫娘计划 0.9.1 的新闻、梗图等主动搭话由宿主自己的设置管理。

在「陪伴面板 → 陪玩人设」选原版语气、冷静军师、吐槽搭子、热血解说或赌狗搭子。面板会显示当前人设的思路和一句示例。也可以跟角色说「这把切赌狗搭子」或问「你们几种人设分别怎么想？」。切换后可以接着聊本局，配装、海克斯、看图和复盘都会用选中的口吻。选择会记到下次，陪玩沿用当前角色的音色。

三项强化都已核对、局势有余裕、最高分并列时，军师偏前排，吐槽搭子偏装备，热血解说偏输出，赌狗搭子偏免费刷新。你说了这轮想补什么时，优先按你的目标比较。

追牌时，原版语气的首次试搜上限是 10 金，冷静军师先试最多 6 金。赌狗搭子在血量有余裕、差一张三星且核过同行占用时，愿意试到 14 金。实际预算取决于本轮金币、买牌花费和你要求留的钱。需要稳血或同行把牌卡住时，会重新判断并建议收手。

## 问本赛季的打法

插件按需查询金铲铲之战官网资料站，跟随官网当前默认的国服常规赛季。可以查弈子费用和技能、羁绊档位、装备合成、强化效果，以及官网刊载的阵容攻略。问资料时，直接在 Yui 的聊天里说即可，游戏可以关着。

- 「Yui，查一下这赛季心之钢几人口开，各档有什么效果。」
- 「羊刀要哪两个散件？我手上有弓。」
- 「帮我查金克丝的两星技能，再找一套有她做主 C 的阵容参考。」
- 「珠光莲花 I 和 II 的区别是什么？」

文字回答可附带官网链接。阵容攻略提供作者的出装、过渡和站位思路，可以根据你手上的牌和装备一起取舍。查询需要联网。官网暂时不可用时，当前运行中已查到的资料可以继续使用，回复会注明它是上次查询的结果。

## 让 Yui 帮你决定这一手

- 「4-2，28 血，42 金，7 人口，前排有一对扎克。我这轮搜还是存？」
- 「我刚补到两星扎克，剩 32 金了。」可以接着前一条说，Yui 会用你新确认的情况重新判断。
- 「我有金克丝、希瓦娜、一把弓和一根大棒。照这赛季的攻略，我可以走哪套？」Yui 会比较官网阵容里与你手牌、装备匹配的位置。

切到下一轮后，可以直接告诉她新回合和最新血量、金币。短时间内会记住你已确认的对局事实。结束陪伴会清掉这些事实。聊假设题时，可以先说「假设有一局」，方便 Yui 把它和正在打的这一局分开。看图时请她帮忙判断，Yui 会结合这次看清的内容给建议。

刚说错回合时，可以说「刚才报错了，现在是 4-2」，Yui 会用订正后的回合继续，并保留更早的复盘。棋盘窗口临时消失时，面板会等待它回来。检测到新的棋盘进程，或者刚看到的回合比记录更早时，Yui 会暂停看图和局内建议，请你确认「继续本局」或「新一局」。下一局也可以直接说「我开新一局了」。

「我的扎克差一张两星，商店有一张，卖 4 金。现在 32 金，帮我看看该买还是搜。」YUI 会先判断直接拿下升星牌能不能守住预算，再考虑免费上替补、搜牌和升人口。已知场上和备战席有两张同名一星时，可以据此核对升星机会。确认过的买价够凑齐且在预算内时优先采用，涉及估价时会提示核对实际买价。要看升人口能多开哪档羁绊，可以报完整上场名单、备战席和升级还差多少金币。识图商店记录最多保留 6 秒，口述商店记录最多保留 20 秒。买牌、刷新或换回合后重新核对。截图和你刚报的血量或金币有出入时，只有结论受影响才会问你确认。

遇到同名的多形态弈子时，可以直接报场上、备战席和商店的形态。例如「两张一星阿卡丽(K/DA)，商店又来了这形态，卖 5 金」。Yui 会据此核对升星机会和实际买价。

## 给弈子配装备

- 「YUI，金克丝和扎克各适合什么装备？」可以分别查主 C 和前排，参考当前版本官网刊载攻略。没有同形态攻略时，YUI 会按技能和装备效果给搭配思路。
- 「现在金克丝有无尽，扎克是空装。我有一把弓、一根大棒和一个腰带，先合什么？」YUI 会按你报的散件和空装备格给建议。连续合两件会扣掉第一件用过的散件。
- 「羊刀和板甲给谁？」报场上有哪些弈子和它们已经穿了什么，她能分配给合适的目标。她也会提示重复的技能暴击、护甲或魔抗击碎、重伤，以及需要三格的秘法手套。

查阿卡丽时可以说「K/DA 阿卡丽」或「真实伤害阿卡丽」。合成、穿戴、拆卸或重铸后报一下变化，YUI 会用这次告诉她的库存重算。神器和光明装备可以报全名请她对比，遇到限定弈子或特殊玩法时以游戏面板为准。

报过弈子身上的纹章后，可以接着问「这个羁绊开了几档」。选强化时请告诉 YUI 谁是当前主 C，她会参考该弈子已经穿着的装备，例如已有无尽时，比较再拿珠光莲花的收益。

同一回合报过场上名单后，可以说「我拆了扎克身上的离子火花纹章，这羁绊还开着吗？」YUI 会按扎克现在的纹章重算羁绊。要查出装，也可以告诉她「扎克现在只穿狂徒，还有几个装备格？」场上和备战席各有一只同名弈子时，报一下换装的是哪一只。

「金克丝身上已经有弓，背包只有大棒，能合羊刀吗？」YUI 会在配方里用上已经穿着的弓，只从背包扣大棒。装备格已满或记得不全时，她会提醒核对客户端的合成预览。[装备合成与穿戴说明](https://bbs.4399.cn/thread-view-tid-41755859)

局内问完「金克丝出什么」，可以紧接着问「给她合哪个」。刚聊到一件装备时，也可以直接问「这件给谁」。同时聊了几件时，YUI 会请你点名。她用这一局最近两分钟内的配装话题，开新局后重新记录。

## 海克斯怎么选

「4-2，我 18 血，金克丝已经有无尽，海克斯是珠光莲花 I、应急护盾、耐心学习。这轮要稳血，选哪个？」Yui 会核对当前国服常规赛季的候选效果，结合回合、血量、主 C 的装备、羁绊和已有强化，给一个首选和理由。开着实时语音时可以口述，使用看图时也可以说「YUI，看一下这三个海克斯怎么选」。

有 I、II、+ 或 ++ 的名称请带上后缀。同名强化可以念一下界面上的具体效果。点完告诉 Yui「我选了应急护盾」，她会在本局后续选强化时参考这项。刷新后报新的候选，换回合或过一会儿会清掉旧面板的选项。

只看清两项时，可以先问「这两项哪个好」。YUI 会先比较已经核对的两条，并说明还有哪项没核对到。只核实了一项时，她会问你最需要补充的那一项。

你可以先说「4-2 我看到珠光莲花 I」，再问「这轮能刷到珠光莲花 I 吗」。YUI 会用本局已记录的面板回答。告诉她「我刷新了」以后，刚才的候选会留在这一回合的记录里。再问怎么选时，她会等你报新候选。离开这个回合后可以点名回查，开新局后重新记录。

开启看图后也能问「帮我看这轮哪些海克斯不出」。YUI 可以一次处理看清的面板和查询；截图过期时会提示重看。

## 查这阶段哪些海克斯不出

- 「Yui，我这把是黄金终章。4-2 哪些海克斯不出？」在棱彩音乐盛典常规玩法中，黄金终章把最后一次三选一设为金色。确认金色面板后，可排除银色的潘朵拉的装备 I 和棱彩的对冲基金。Yui 会核对 3-2 是否选了强化之能量、高级贷款等会变更下次档位的强化。3-2 的选择未记清或会改档时，以 4-2 实际面板为准。
- 「这阶段的面板是金色，珠光莲花 I 和 II 都能刷到吗？」Yui 会按全名核对档位。有同名不同效果时可以念一下具体效果。只说「这阶段」时，她用对局里最近确认且未过期的回合。
- 「4-2 帮我把确定不出的都列出来。」有已确认的档位时，Yui 可以按档列出图鉴里能排除的条目。局内简短问时，先说被排除的档位和几个例子。

首发覆盖常规三选一的回合和当轮锁档。只有回合时，Yui 会根据已知奇遇或面板判断，档位未知时会问一句。同档强化的具体限出条件还要等同版本的逐回合资料。图鉴里的效果有时会额外给强化，这些赠送效果有自己的规则。

[金铲铲官网强化符文图鉴](https://jcc.qq.com/#/hex) · [19.19.2 官网开场奇遇资料](https://game.gtimg.cn/images/lol/act/jkzlk/js/19/19.19.2-S20/galaxy.js) · [金铲铲大数据强化回合筛选](https://www.dataj.cc/hex)

## 判断要不要继续追牌

你可以问「4-2，我 28 血、42 金，金克丝有一只两星和一张一星，同行拿了两张，还要追三星吗？」YUI 会结合牌库剩余上限和保血压力给出下一步。有确定的空位和备战席补羁绊时，会把这个不用花钱的选择一起考虑。

如果建议小搜，YUI 会给这次能花多少金币刷新商店、要留多少买牌、到哪一步停手。可以说「这局追金克丝三星，追她时帮我留 30 金」。到了下一轮只要说「4-3，32 金，我有 5 张了，还追吗」，她会沿用金克丝、三星和 30 金，按本轮确认的局势重算。遇到会改变建议的缺失信息，她会问一句。

同一回合先说「我追金克丝三星，场上和备战席有一只两星和两张一星」，再说「刚又买了一张，还差几张」。YUI 会把持有量从 5 张更新成 6 张，告诉你还差 3 张。换回合或之前的张数过期时，直接报买完后的总数就能接着算。只报看见的同行张数时，牌库回答给的是剩余上限。

「这轮留 40 金」可以临时调整本轮预算。结束陪伴、确认出局或开新局时会清掉追牌目标。想提前取消这条计划，可以说「不追金克丝了」。

## 算羁绊和找补位

「场上有瑟提、凯隐和莉莉娅，替补有伊泽瑞尔，还空一个位置。上谁能开下一档？」Yui 会根据官网弈子表和羁绊档位，查看这个替补能开哪一档。满员时，可以把完整名单报给她对比换人前后，看看哪些羁绊会掉档。也可以问「心之钢有哪些弈子、各是几费」。

可以直接问「3 心之钢比 1 心之钢多了什么」或「护卫 2、4、6 档分别加多少」。请她分析换人时，她也能把升档新增的效果和掉档丢失的效果一起说清楚。

发截图或口述时，请说明看得清的星级、已装备的纹章和特殊形态，例如 K/DA 阿卡丽。K/DA 按总星级计算，缺少星级或形态时会提示补充。羁绊估算使用官网常规赛季资料与已确认信息，其他特殊加成以对局羁绊栏为准。

同一回合刚报过站场和备战席，可以接着说「莉莉娅刚升到两星，谁能补下一档 K/DA」。YUI 会按最新星级重算。场上位置、形态或新一回合的名单不清楚时，她会先问你确认。

## 算共享牌库

- 「金克丝我有一只两星和一张一星，看到同行两张，牌库最多还剩多少？我追三星还差几张？」
- 「这个模式假设同一张四费卡有 10 张，我拿了 3 张，同行拿了 2 张，还剩多少？」
- 「帮我看看这个赛季四费有几种，金克丝怎么解锁。」

牌库估算使用同版本有出处的单卡总量，或者你明确提供的模式基数，再扣掉你报出的已占用张数。问多形态弈子时可以指定「K/DA 阿卡丽」，以便查对应的费用与解锁条件。问某一费有几张时，YUI 会给已找到出处的单卡张数和图鉴中的弈子种类数。当前收录的是官网刊载的爵士金克丝攻略所给基数。双人作战等玩法可以直接报该模式的基数来算。官网连不上或图鉴没查到弈子时，报已持有的张数和目标星级，YUI 仍然能算出升星差几张。实际剩余会受未看到的商店、备战席和特殊机制影响。

[金铲铲官网羁绊图鉴](https://jcc.qq.com/#/synergy) · [棱彩音乐盛典 19.1 更新公告](https://jcc.qq.com/#/news/16683212306413942401) · [爵士金克丝阵容攻略数据](https://game.gtimg.cn/images/lol/act/jkzlkauto/json/lineupJson/total/5013.json)

## 可以怎么聊

| 你可以说 | Yui 会怎么做 |
| --- | --- |
| 「Yui，陪我打一把金铲铲」 | 开始安静陪聊。已经在陪玩时，保持当前模式和本局记录。 |
| 「Yui，我开新一局了」 | 从空的对局记录重新开始，沿用原来的陪伴模式。首次开启时进入安静陪聊。 |
| 「Yui，看下这轮。我该先留钱还是稳血？」 | 取一张当前游戏窗口的画面，针对你问的选择聊两句。 |
| 「Yui，打开边看边聊」 | 游戏在前台时按变化观察，语音共享期间可以提前分析明显变化。 |
| 「Yui，先安静一会儿」 | 回到安静陪聊，暂停看图。 |
| 「Yui，刚才 4-2 你推荐哪个海克斯？我选了什么？」 | 回看 4-2 的建议和你确认的实际选择，可以接着打。 |
| 「打完了，第四，最后两轮差点锁住。陪我复盘一下」 | 停止看图，结合你说的名次和关键回合一起聊。 |
| 「结束金铲铲陪伴」 | 结束本局陪伴。 |

一次「边看边聊」最多持续 90 分钟。普通窗口观察默认间隔 90 秒。共享画面通过核对后，间隔至少 20 秒才考虑提前分析，之后约每 6 秒检查一次商店、中央面板或整体画面变化。提前检查只使用共享画面。拖动装备或切出游戏时暂停检查，主动提问可随时发起。

确认看图后，插件读取宿主已经发给模型的最新屏幕帧，限授权后 5 秒内的近期画面，并在本机提取前台棋盘窗口的缩略特征进行比对。匹配时复用共享画面，只发送分析提示。普通观察或主动提问需要补看时，会把游戏窗口截图交给你在猫娘计划中配置的视觉模型。若使用第三方云服务，图片会发送到该服务。原图只在内存中处理，插件记录最近的画面编号、时间和缩略特征。画面匹配存在误差，重要信息请结合游戏界面核对。

在 Windows 原版猫娘计划里，直接按住 Yui 本体或聊天框顶栏即可拖动。角色锁定时先点开小锁。插件只在前台棋盘判断拖动起点，起点坐标只在本机保留到松手。拖装备途中，桌宠与触控层暂时放行鼠标，聊天浮窗退到游戏后方。松手或切出游戏时恢复。若装备起点被遮住，在战术面板选「全程穿透」，随后可点「直接拖动」。陪伴页「关闭拖动保护」将鼠标交互交回猫娘计划。暂停看图后拖动保护依然有效。

When the game is in front, the plugin keeps the drag origin in memory only until release. The companion panel also lets you turn off drag protection or move Yui temporarily while **Always pass through** is active.

第一次确认鼠标已放行时，插件会往 YUI 聊天发一条文字提示。未开启连续观察时，从聊天请求「看一眼」或「边看边聊」，Yui 会先说明截图去向和使用范围。请在 90 秒内确认原来的操作。单次确认只授权看这一张。连续观察期间可以主动看图，切换到新一局也沿用最初的 90 分钟截止时间。面板里点「边看边聊」会弹出确认框，也可以直接在邀请卡上选择。陪伴面板会显示等待游戏窗口、画面已提交、角色已读取或等待时间较长。角色已读取表示她已经开始处理截图，回复和语音以角色会话为准。

看图时可以说「这是我自己的棋盘，帮我算羁绊」或「我正在看对手的棋盘，他有哪些要防的弈子？」。只有确认是自己的备战棋盘，YUI 才用画面更新自己的上场名单。战斗里可以分别聊能认出归属的棋子，视角看不清时会先问一句。

同一回合可以继续追问刚才那张图，也可以补报刚认出来的己方或敌方棋子。超过有效时间或进入新回合后，再看一次棋盘。

截图只看清部分弈子，并且和本轮已确认的完整阵容对得上时，YUI 会说明她用的是上一次确认的名单。战斗中若她问哪几只是你这边的，直接补一句即可。照片仍有效时她可以沿用刚才的画面。

## 回看关键回合

可以说「我选了存心失利」或「补记一下，3-2 我选的是珠光莲花 I」。YUI 会把你确认的选择记在对应回合。你可以随时问「刚才推荐了哪个强化」，也可以查某轮建议、实际做法和结果。

记错了可以说「3-2 原先记的是高级贷款，实际选的是存心失利」。她会在该回合订正这条选择。

局中换过人设，可以问「刚才是谁建议搜多少金？」。回看会用当时人设给出的预算、理由和重新判断的时机。

比如说「4-2 我花 4 金买了扎克，升到两星」，下一轮说「4-3，上轮掉了 6 血」。说「打完了，帮我复盘」时，YUI 会从这些记录里回看一两次决定。记录保存在本局插件内存中，赛后复盘返回后会清除。开启了声纹验证时，使用猫娘计划实时语音需要本人先开口。

## 找不到棋盘画面

- **窗口没识别到**。自动识别会核对窗口标题和游戏程序名称。可以用任务管理器给游戏窗口对应的进程「打开文件所在的位置」，将 `.exe` 的完整路径复制到插件「配置」里的「游戏程序完整路径」，再重启插件。
- **还在启动器**。启动器可以触发陪玩邀请。主动看图会等待棋盘窗口，并在陪伴面板提示你进入棋盘。
- **出现黑屏**。等棋盘加载完成，或把游戏切换到无边框窗口模式再喊 Yui 看一次。也可以从猫娘计划里手动共享游戏窗口。
- **Yui 看不到图**。确认猫娘计划的视觉模型可用，先在 Yui 的文字聊天里试一句「看一下金铲铲棋盘」，再切回游戏窗口。
- **桌宠没有自动放行鼠标**。面板会提示猫娘计划版本或安装目录不匹配。可以启用猫娘计划自己的鼠标穿透，或把桌宠移出棋盘。
- **插件意外退出后桌宠点不动或聊天窗沉底**。先切到桌面，再重新启动「Yui 金铲铲陪伴」以恢复它记录过的窗体。旧版留下的窗口状态需要从系统托盘退出并重新启动猫娘计划。也可以在陪伴面板点「关闭拖动保护」。

## 源码入口

- 猫娘计划加载 `__init__.py`。普通入口共 26 个。陪伴状态在 `companion.py`，6 个聊天工具在 `tool_registration.py` 注册。
- `prompts.py` 保存主要的模型回复指引，`tool_copy.py` 保存聊天工具的整体描述。参数说明随各工具的输入定义维护，例如 `match_input.py`、`screen_context.py`、`chase.py` 和 `augment_pool.py`。人设指引在 `personas.py`，实际回复和追问随对应规则维护。
- 开局邀请在 `invitation.py`。看图时机和消息回传在 `observation.py`，抓取游戏窗口在 `capture.py`，拖动起点判断在 `board_drag.py`，桌宠鼠标放行在 `desktop_input.py`。
- `game_process.py` 核对 Windows 当前桌面会话的游戏进程，`game_chat.py` 管理模式和静默提示。
- 对局工具由 `coach.py` 处理。`match_input.py` 校验对局数据，`coach_screen.py` 和 `screen_context.py` 核验截图归属、时效和装备，`match_state.py` 保存本局信息，`turn_advice.py` 用已知局势给下一步建议。
- `advisor.py` 分派战术问题。`advisor_input.py` 定义每类问题所需的参数、局面和资料表，`advisor_context.py` 构建当季弈子和装备资料，`advisor_equipment.py` 计算合成、配装和装备评分。
- `reference_pack.py` 校验随包资料，`match_roster.py` 把本局信息提供给聊天工具和面板。`scripts/build_library.py` 从官网重新生成资料。构建本地完整版时，在已安装宿主 SDK 和 Pillow、可导入 `jcc_yui_companion` 的 Python 环境中，运行 `python scripts/build_library.py <干净源码暂存目录> --cache <独立图片缓存目录>`，再对暂存目录执行发布预检。
- `catalogue.py` 读取和校验官网数据，`catalogue_store.py` 保存与恢复本地图鉴，`catalogue_entries.py` 匹配名称和图鉴条目，`knowledge.py` 负责搜索，`lineups.py` 读取阵容攻略并根据手牌和装备匹配。`reference_queries.py` 供聊天和对局工具查询。
- `equipment_rules.py` 核对装备适配和合成条件，`equipment.py` 给手头的装备排分配和合成顺序。

## 不装猫娘计划也能跑测试

`tests/conftest.py` 会在找不到猫娘计划的 `plugin.sdk` 时装上一个精简的替身，并把本仓库映射成 `plugin.plugins.jcc_yui_companion`。使用 Python 3.11 或更高版本，在仓库根目录安装测试依赖并运行测试。Pillow 用来构造模拟棋盘，NumPy 用来比对装备图标。

```bash
python -m pip install pytest pillow numpy
python -m pip install "pywin32; sys_platform == 'win32'"
python -m pytest tests
```

用到 Windows 窗口或进程接口的用例会在其他系统上自动跳过。替身只覆盖插件实际用到的接口，发布前仍以猫娘计划的 `neko-plugin check --release` 为准。

面板重建检查使用 `static/build.json` 记录的宿主提交和 `frontend/plugin-manager/package-lock.json`。在宿主前端目录执行 `npm ci` 后，回到插件目录执行 `node scripts/build-desktop.mjs <宿主源码目录>` 和 `git diff --exit-code -- static/`。浏览器回归使用 `node tests/render-panel.mjs <宿主源码目录>`，Windows 使用 Edge，Linux 使用 Playwright 的 Chromium。测试用本地样例模拟对局与面板接口。

## 换赛季和版本时怎么维护

1. 从官网索引核对玩法编号、赛季编号和图鉴版本。三项与 `season_rules.py` 的记录均吻合时，插件才使用对应的手工规则和俗称。尚未核对的版本仍可查询官网名称、效果和配方，并按玩家确认的实际强化面板回答。
2. 在 `season_rules.py` 为确认的新版本加一条记录。逐项核对客串羁绊和可客串名单、占多格与按星级计数的羁绊、重点回蓝装备、弈子和装备的输入俗称，以及聊天回复优先采用的装备叫法 `spoken_names`、强化回合与奇遇改档条件和有出处的牌库基数。记录引用来源，只填已经核实的规则。
3. 更新 `tests/test_season_rules.py` 的版本和羁绊、装备、俗称用例。涉及回合或牌库数据时同步补 `tests/test_augment_pool.py` 和 `tests/test_pool.py`，保留未知版本的回归。

## 许可证

本仓库的插件代码采用 Apache-2.0，版权归 mengxin-glitch（2026）。[许可证](LICENSE)
