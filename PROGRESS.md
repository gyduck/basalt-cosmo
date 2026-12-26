# Basalt Cosmo — 实现进度

> 唯一行为合同:`../CLEANROOM-SPEC.md`。本文件记录里程碑状态与留给规格维护者的疑问。
> 黑盒参考:运行中的启动器 `http://127.0.0.1:8799`(仅 HTTP API 观察,未读其源码)。

## Rename 注记(2026-12-26)

- 项目由 **Tephra** 改名为 **Basalt Cosmo**:目录 tephra-launcher → basalt-cosmo,包目录 tephra/ → cosmo/;远程仓库 https://github.com/gyduck/basalt-cosmo,首版 tag v0.1.0。
- 纯机械改名,零行为变化:标识符(CosmoApp、CosmoServer、CosmoHttpService、CosmoRequestHandler、CosmoI18n、COSMO_I18N、COSMO_STATE)、导入、测试、_live_ui.py、脚本路径与自启动项(cosmo.cmd)全仓更新;显示名定稿为 "Basalt Cosmo"。
- 内置候选源 URL 机械迁移:"https://cosmo-project.github.io/engines/manifest.json"(见设计决策 16)。
- 全量 161 项测试改名前后各跑一次,均全绿。

## 里程碑状态

| 里程碑 | 内容 | 状态 | 测试 |
|---|---|---|---|
| M0 | 项目骨架、LICENSE(MIT)、git 本地初始化、PROGRESS.md | ✅ 完成 | — |
| M1 | 配置 schema + JSON 存储 + 校验(类型/枚举/边界/保护键/脱敏/损坏恢复) | ✅ 完成 | tests/test_settings.py 21 项通过 |
| M2 | HTTP 服务 + 核心 API(/api/state、/api/settings、/api/heartbeat、/api/session)+ 静态资源服务 | ✅ 完成 | tests/test_api.py 21 项通过(全量 42 项) |
| M3 | 引擎生命周期(spawn/stop/restart、相位)+ 看门狗 + 引擎版本解析(含发布后缀) | ✅ 完成 | tests/test_engine.py 17 项通过(全量 59 项) |
| M4 | 引擎管理 API(list/check/activate/remove/repair/import/reveal)+ 缺环境自动修复 | ✅ 完成 | tests/test_engine_manage.py 21 项通过(全量 80 项) |
| M5 | Web UI 七页骨架 + i18n 机制(四语+跟随系统+往返稳定) | ✅ 完成 | tests/test_i18n.py 9 项通过(全量 89 项) |
| M6 | 模型/对话/监测 API 与页面 | ✅ 完成 | tests/test_m6.py 17 项通过(全量 106 项) |
| M7 | 验收测试套件(镜像规格 §9) | ✅ 完成 | tests/test_acceptance.py 23 项通过(全量 129 项) |

## 收尾条目(第三任,非里程碑;回应 §13 与页面补齐)

| 条目 | 内容 | 状态 | 测试 |
|---|---|---|---|
| F1 | §13 A7:GET/POST /api/web + 套接字重绑 | ✅ 完成 | tests/test_web_access.py 15 项通过(全量 144 项) |
| F2 | 运行页/对话页功能化 | ✅ 完成 | tests/test_run_chat.py 10 项通过(全量 154 项) |
| F3 | §13 A6:Win32 电池读取(可选扩展) | ✅ 完成 | tests/test_battery.py 4 项通过(全量 158 项) |
| F4 | i18n 补强:观察器纯逻辑测试 + /i18n-data.js 一致性 | ✅ 完成 | tests/test_i18n_observer.py 3 项通过 + Node 观察器 harness(全量 161 项) |
| F5 | 同步 fork 线最新 UI 功能:按钮颜色自定义(accent_color)+ 监测卡片自定义九张卡(monitor_order/monitor_hidden)+ 方形圆角监测卡 | ✅ 完成 | tests/test_ui_customize.py 17 项通过 + Node 卡片自定义 harness(全量 178 项) |
| F6 | 监测图表集成 + 指标归属审计:九卡内容自适应高度(规格 §3 Plan B)、sparkline 接线、图表调色板、i18n 占位(654cd2b);Node harness + tests/test_monitor_charts.py(38de352);/api/hw 与引擎自报指标逐字段归属审计 AUDIT-metric-cards.md(本 checkpoint) | ✅ 完成 | tests/test_monitor_charts.py 6 项通过 + Node 图表 harness(全量 184 项) |
| F7 | 规格 §3「缺口补齐」条目(审计 AUDIT-metric-cards.md 无展示项逐项落地,b84c0bb/4f452a3/b6cedfa/a6dcbb1/306f236/3248bdc/本 checkpoint):电池卡第十卡(硬件条件隐藏)+ 峰值进 foot + prompt_tps 进运行页 + 概览硬件卡改活(死键复活)+ GPU 显存卡 foot 与温度卡来源标注 + console-render Node harness | ✅ 完成 | tests/test_f7.py 13 项通过 + Node console-render harness + 卡片自定义 harness 增检(全量 197 项) |
| F8 | 规格 §3「监测卡」+「卡片自定义 = 编辑模式」条目(abce74a/6b4312c/7cf5e79/ab29e9c/fbf07a0/本 checkpoint):十卡尺寸自适应(align-start,弃固定比例/统一行高)+ 编辑模式(自定义卡片按钮态 + 每卡 × 隐藏)+ 长按拖拽排序(350ms,monitor_order 持久化)+ 隐藏卡底部抽屉(还原)+ 旧面板折叠为编辑模式说明条 + 电池卡硬件条件优先;拖拽状态机/抽屉逻辑 node harness,python 侧布局 pin | ✅ 完成 | tests/test_ui_customize.py 30 项通过 + test_monitor_charts.py 8 项通过 + Node 卡片自定义 harness 扩展(全量 212 项) |
| F9 | 规格 §3「概览」+「引擎与模型管理」条目(049afde/7afdaf5/本 checkpoint):概览加「选择引擎」「选择模型」两控件(已安装列表选当前项,设为当前走 activate/pick,运行中切换 confirm→stop→activate 契约,当前项高亮,四语)+ 合并管理页(导航单入口 #/manage「引擎与模型」,引擎节/模型节全功能迁移,旧 #engines/#models 哈希兼容映射)+ 路由/哈希同步 + 测试适配;后端增 /api/models/download 族与 engine_mirror 源候选;规格条目缺口补齐(指令集标签 + 引擎日志尾) | ✅ 完成 | tests/test_f9.py 19 项通过 + Node console harness 扩展(全量 231 项) |

## 已完成设计决策(规格未明确处,自行定义并记录)

1. **配置键全集(51 个可写键)**:以黑盒观察到的运行实例键集为准(协议字段名允许复用),默认值多数沿用观察值;`password_set` 为派生只读标志(由 auth 存储是否存在口令推导),不是可写 schema 键。登录口令哈希存于独立 `data/auth.json`,不混入 settings.json。
2. **保护键**:`engine_dir`、`python` 仅特权写入(引擎页/修复工具路径);通用 `POST /api/settings` 拒绝它们,除非调用方显式声明特权(内部工具用)。
3. **损坏恢复**:settings.json 解析失败 → 隔离为 `settings.json.corrupt-<时间戳>`,回落出厂值;单个已存键值非法 → 仅该键回落,并记入 `load_warnings`。
4. **未知键容忍**:schema 之外的磁盘键保留在 `extras`,保存时原样写回。
5. **脱敏规则**:secret 键(api_key/modelscope_token/web_token)在公开视图(如 /api/state)中以 6 个圆点呈现非空值,空值保持空;`GET /api/settings` 返回完整值(与运行实例观察一致)。
6. **枚举取值域**:locale ∈ {system, zh-CN, zh-TW, en, ja}(system 即跟随系统);vision ∈ {off, dynamic, on};ple_io ∈ {ram, disk};model_source ∈ {huggingface, modelscope};theme ∈ {auto, light, dark};window_mode ∈ {edge, browser, window};window_close_action ∈ {ask, minimize, exit}。
7. **引擎可执行约定**(规格未指明引擎文件名):版本目录内优先 `engine.exe`(Windows),其次 `engine.py`(以 settings.python 启动,便于测试用假引擎)。spawn 参数约定:`--port <引擎端口>` 等;细节在 M3 固化。
8. **数据目录**:默认 `<项目根>/data/`(settings.json、auth.json、logs/),`--data-dir` 可覆盖;符合规格 §2『启动器旁的工作区目录』。
9. **M2 落地细节**:HTTP 服务用标准库 `http.server`(ThreadingHTTPServer + 自研路由),遵守 README『无第三方运行时依赖』;静态挂载带路径穿越防护,目录回落 index.html;`/api/*` 未命中返回 JSON 404。
10. **登录首跑语义**:auth.json 无口令时,首次 login 的任意非空口令即设为账户口令(password_set 由此变真);口令以盐+SHA-256 摘要存储。会话令牌仅存内存,重启即需重新登录。
11. **运行模式(A3)**:`--no-window`/`--keep-alive` → headless(看门狗禁用);否则由 window_mode 推导(edge/browser/window → window,其余 → web);模式在 /api/state 的 console.mode 显式暴露,便于测试断言。
12. **看门狗与零心跳**:从未收到心跳时视为存活(控制台可能尚未打开);首次心跳后才开始计算陈旧度。watchdog_seconds=0 亦禁用看门狗。
13. **引擎 spawn 约定(M3 固化)**:命令 = [解释器?, 引擎路径, `--host <host>`, `--port <port>`] + shlex 拆分 extra_args;cwd=版本目录;就绪判据=引擎端口 TCP 可连(轮询 0.25s,默认 60s 超时);早亡/超时→error;start 前置检查:模型存在(auto_model 路径存在,或 models_dirs 下至少一个包目录)、端口空闲;重复 start 返回 409 冲突。API:POST /api/engine/start|stop|restart。
14. **模型存在性判据**:auto_model 非空时以其路径存在为准;否则以 models_dirs 扫描到至少一个模型包目录为准。
15. **M4 落地细节**:已安装版本=engine_root 目录扫描(版本名解析)+ data/engines.json 注册表(本地 zip 导入)二者合并;has_venv=版本目录内 venv 解释器存在;environment_ok=engine.py 需可用解释器(配置值或版本内 venv),engine.exe 自足。activate 冲突(引擎运行中)返回 409;目标缺环境时后台启动修复(创建版本内 venv 并把 python 指向它)。import 的 zip 文件名主干必须是版本名。reveal 在 Windows 用 os.startfile。GET/POST /api/fix/run|status 为整机一键修复任务(python 环境/引擎目录/模型目录三步检查+自动修复),状态落盘 data/fix_status.json。
16. **内置候选源(A2)**:BUILTIN_SOURCES 首项为本项目自有源 `https://cosmo-project.github.io/engines/manifest.json`(manifest 形态 {latest,url});其余留空由用户填。engine_repo 为 owner/repo 时按 GitHub releases/latest 解析。已写入 README。
17. **i18n 落地(§8)**:zh-CN 为源文;词典维护于 `cosmo/i18n.py`(测试对象),服务器以 GET /i18n-data.js 动态输出同一份数据给前端,保证测试与运行时一致。DOM 观察器带源文记忆(WeakMap)与值比较循环防护;切换语言即时生效并经 /api/settings 持久化;locale=system 时按浏览器语言映射(zh→zh-CN/zh-TW,ja→ja,其余→en)。技术标识(品牌名/auto/light/dark/locale 标签)白名单不译。
18. **M5 范围**:七页为骨架级渲染(概览/引擎/模型/设置已接真实 API;运行/对话/监测的推理与硬件数据在 M6 接)。
19. **M6 落地细节**:模型包=models_dirs 下的一级子目录;pick 同时写 auto_model 与 last_model;import=把目标目录的父目录追加进 models_dirs(权重不搬动)。chat 经 http://host:port/v1/chat/completions 转发,附 Bearer api_key,返回 reply+latency_seconds,引擎未 loaded 时 409。hw:nvidia-smi CSV 解析(容忍短行/多列),RAM 走 Windows API,磁盘走 shutil,峰值仅存内存;units=f 转华氏;不可用项带 reason。引擎 stdout/stderr 落 data/logs/engine.log,GET /api/logs?after=N 返回增量。
20. **M7 落地细节**:单实例锁=data/launcher.lock(pid 戳;__main__ 启动即 acquire,退出 release);pid 存活探测在 Windows 用 OpenProcess+GetExitCodeProcess(**不用 os.kill**:本机实测 os.kill(自身pid,0) 之后 threading.Thread.start() 会挂死,属环境级陷阱,已写死在 pid_alive 注释)。开机自启=Startup 文件夹内 cosmo.cmd(@echo off+命令行),folder_fn 可注入。能耗积分=GPU 功率对采样间隔积分(energy_mwh,首采样仅基线)。外部工具=data/external_tools.json(id/path/preset/harness,资格=path 存在;/api/tools、/api/tools/configure)。验收套件 tests/test_acceptance.py 按 §9 八条分组镜像。
21. **release 的 Windows 细节**:锁文件须先关读句柄再 os.remove(同进程持有句柄时删除报 WinError 32)。
22. **F1(/api/web,§13 A7)落地细节**:GET /api/web 返回 {lan, token(掩码,规则同设计决策 5), port, urls};POST /api/web {enabled, token?} 校验后经 settings store 写 web_lan/web_token,由订阅监听器触发套接字重绑——web_lan 决定绑定地址(0.0.0.0 ↔ 启动地址),ui_port 决定端口,两个键各管一维;经 /api/settings 写同键同样触发重绑。替换套接字先创建后退役旧套接字,绑定失败保留现服务并把错误记在 app.rebind_error(仅随 POST /api/web 响应外显)。web_lan=True 在下次启动时即生效。__main__ 改为停靠在 app.wait_until_stopped() 上而非单个 server 对象,重绑换 socket 不终止进程;CosmoServer.stop() 对从未开始服务的实例跳过 shutdown 握手。urls 的局域网地址枚举为尽力而为(gethostbyname_ex 回落 UDP 路由探测),测试只断言回环项。
23. **F2(运行页/对话页)落地细节**:运行页表单字段与 settings 键一一对应并在 change 事件即持久化(max_context/vram_reserve_mib/kv_resident/max_running → POST /api/settings;模型下拉经 /api/models/pick);温度无 schema 键(观察到的键集无此键),作为每请求参数在运行页与对话页间共享。启动/重启/停止按钮回显后端消息并刷新相位;引擎状态行(版本/相位/PID)与实时统计(总延迟/首 token 延迟/解码速度/词元)由 /api/state 轮询与最近一次对话统计渲染,/api/chat 的 stats 增转引擎自报 timings(ttft_ms/decode_tps/prompt_tps)与 usage.total_tokens(容忍缺省与畸形)。对话页整段历史随每轮重发;§4 契约为阻塞式 POST,"流式"在 UI 层实现为对已收到文本的分块渐进渲染;每条回复附延迟元信息,会话汇总条统计轮数/平均延迟/累计词元,另有清空按钮与 Enter 发送。i18n 观察器扩展:rememberSource(动态标签换源后重学源文,相位词等动态值语言往返不残留)与 data-no-translate(对话正文为数据非文案,观察者不译不学源);全部动态 UI 文案以源文写入 DOM 交由观察器就地翻译。UI 新增 /api/heartbeat 心跳(15s 一次,window_open=标签页可见性),补齐看门狗依赖的 UI 存活信号(此前 UI 从未发心跳)。
24. **F3(电池读取,§13 A6)落地细节**:/api/hw 快照新增 battery 维度,默认读取器调 kernel32.GetSystemPowerStatus(**不在 powrprof**,本机实测);BatteryFlag 含 0x80(无系统电池)时 available=False 且 reason="no battery",不报错;有电池则报 ac_line_status/charging/percent(255=未知→null)。读取器可注入(battery_reader),能量积分维持 GPU 基线不变(A6)。监测页经既有 unavailable 原因行显示 "battery: no battery";有电池时另渲染百分比/充电/电源状态行。
25. **F4(i18n 补强)落地细节**:i18n.js 重构为可注入工厂 createCosmoI18n(env)(window/document/MutationObserver/NodeFilter 由 env 提供),浏览器路径行为不变(页面仍自动实例化),Node 侧经 module.exports 取工厂。新增 tests/js/observer_harness.js:手写 DOM 桩下跑真实工厂,验证 translate 纯规则(源文恒等/未知词典保持原文/缺条目保持原文)、逐键与 Python translate() 一致、逐键往返稳定、观察器循环守卫(已匹配不动/陈旧值修复)、childList 新文本继续翻译、rememberSource 重学、data-no-translate 旁路。顺带修复既有缺口:translateSubtree 此前只译子树根的 placeholder,现遍历后代元素译全部 placeholder(实测登录框/导入框随语言切换并还原)。Python 侧 tests/test_i18n_observer.py 以 /i18n-data.js 实际输出为夹具驱动 harness,并校验载荷形状与词典一致;node 缺失时自动 skip。测试总数 161(158+3)。
26. **F5(fork 线 UI 功能同步)落地细节**:规格 §3 新增两项跨页行为(按钮颜色自定义、监测卡片自定义)按 clean-room 独立实现,行为契约对齐 fork 线最新提交(57bb901/cad4b9b 一线)。
(a) 按钮颜色:settings schema 新增 accent_color(空串或 #rrggbb,HEX_COLOR 校验)、monitor_order/monitor_hidden(str_list)三键;前端 card-customize.js 以可注入工厂提供 createAccentControl(拾色器+预设色板+「主题默认」复位,空值移除 --btn-bg/--btn-line/--btn-bg-hover/--btn-fg 内联覆盖回落主题色板;hover 色 = 自定义色按 0.18 比例向黑收缩)与 createCardBoard(面板行 = 上移/下移/隐藏/显示,orderFrom 归一化保存序、shifted 相邻交换、写队列串行化防互相覆盖);按钮 CSS 变量族亮/暗各自适配(亮 #2563eb/悬停 #1d4ed8,暗 #3b82f6/悬停 #2563eb),theme=auto 经 matchMedia 解析为 light/dark 并随系统变化重应用。
(b) 监测卡:九张卡(CPU 占用/温度/内存/磁盘/GPU 负载/GPU 显存/PCIe 链路/网络/功耗)统一方形圆角(aspect-ratio 1/1、14px 圆角、四列等宽网格,窄屏降为两列/一列);隐藏经 display:none、排序经 style.order,持久化 monitor_order/monitor_hidden。数据全部取本机 /api/hw,为此扩展采样:CPU 占用=GetSystemTimes 两次读数的 idle/busy 比(首采样带 reason)、NIC 吞吐=GetIfTable 累计计数差分(首采样带 reason)、GPU 负载=nvidia-smi 增列 utilization.gpu;取不到的指标按 fork 降级模式显示「无数据: reason」(CPU 温度/CPU 功耗无传感器来源、首采样等待、nvidia-smi 缺失等)。
(c) 与 fork 最新形态的一处已知差异:fork 在 38ab33b 后把方形卡改为「行内自适应高度」,本实现按任务与规格 §3 的显式表述保留 aspect-ratio 1/1 方形。
(d) i18n:新增 28 条源文词条×三语;动态分段文案的标签段必须与词典键完全一致(尾随空格会破坏匹配),间距一律放入 data-no-translate 段。测试总数 178(161+17)。
27. **F6(监测图表集成与指标审计)落地细节**:
(a) 自适应高度:九卡弃用 aspect-ratio 1/1,改内容自适应高度(规格 §3 Plan B;四列等宽网格、圆角与 monitor_order/monitor_hidden 持久化保留)——化解设计决策 26(c) 记录的一处已知差异(fork 于 38ab33b 后把方形卡改为行内自适应高度)。
(b) 九卡 sparkline:monitor-charts.js 以可注入工厂 createMonitorCharts 提供(canvasFor/translate/colorFor/unitFor 注入点),每卡 canvas 绘制滚动采样历史;首采样前或降级时绘制占位「等待采样…」(四语词典收录);配色读取主题变量 --chart-1..3(亮/暗各三色)并回落模块调色板;单位切换(°C/°F)重置历史,避免混标度线。app.js feedMonitorCharts 以与卡片主值一致的口径逐卡喂样。
(c) 指标归属审计:AUDIT-metric-cards.md —— /api/hw 全部字段与引擎自报指标(/api/chat stats 中转;/api/engine-stats 不存在)逐字段标注 有卡/foot-meta 标签/其他页面/无展示(附降级 reason),无展示项给出建议归属。要点:电池展示在 F5 九卡重构中被移除(唯一行为级回归,建议并入功耗卡 foot 或第十卡);prompt_tps 已中转未渲染;peaks 三键(gpu_power_w/memory_used_mib/disk_used_pct)已记忆未消费;/api/state 的 machine/console 块已取未渲染。只汇报不实现新卡。
28. **F7(规格 §3「缺口补齐」)落地细节**:审计无展示项按用户指令逐项落地,每项独立提交(消息带 F7 条目号)。
 (a) 电池卡(第十卡):渲染层强制控显隐——GetSystemPowerStatus 报无电池(battery.available=False,含 0x80 无系统电池)或 API 失败时该卡隐藏,不进 monitor_hidden 用户控制;桌面无电池为缺省态(页面自带 display:none,首帧即隐藏;本机台式实测缺省隐藏)。有电池显示 剩余%/充电状态/市电状态 + sparkline(充电中/未充电、接通/断开 为可译标签段,数值为数据段)。自定义面板中该卡行存在但带「硬件条件」徽标,隐藏/显示按钮禁用(上移/下移保留)。
 (b) 硬件门槛机制:card-customize.js createCardBoard 新增 conditionFor(id) 注入点——applyLayout 对条件不满足的卡强制 display:none(无视 hidden 列表),renderPanel 给该行加 is-gated 类与「硬件条件」徽标并禁用显隐按钮;app.js 以 batteryCondition 读取最新快照的电池可用性(模块级 batteryConditionMet,初值 false)。
 (c) 峰值进 foot:内存/磁盘/功耗卡 foot 分别消费 peaks.memory_used_mib / peaks.disk_used_pct / peaks.gpu_power_w,沿用温度卡「峰值」标签;峰值为 null 时该标签整体不出现(null 守卫,不伪造)。
 (d) prompt_tps 进运行页:实时统计新增「预填充速度」行,与解码速度对称(同面板同单位 tok/s);引擎未自报 prompt_tps 时该行显示占位「—」而非留空(任务「缺省显示占位」口径);对话页回复 meta 维持原样(任务范围仅运行页)。
 (e) 概览硬件卡改活:renderOverview 以 /api/state 的 machine.{os,os_release,arch,python,cpus} 填充 系统/架构/Python/CPU 核心 四行(缺字段降级为「—」);静态占位「GPU / CPU / 内存 / 显存」被替换,审计死键「GPU / CPU / 内存 / 磁盘」(三语译文本在词典)作为覆盖标注复活进页面;「GPU / CPU / 内存 / 显存」词典键保留为语料(未删除)。
 (f) GPU 显存卡补 foot:新增 mon-vram-foot——多卡 used/total 求和(逐卡 memory_used_mib/memory_total_mib 非空者求和);降级 reason 与邻卡一致:无 GPU 时共享 reasonFor(snap,"gpu"),有 GPU 但无显存上报时「gpu reports no memory」(与温度卡「gpu reports no temperature」同族)。
 (g) **gpus[0] 约定(设计记录)**:温度卡与功耗卡以 gpus[0] 为代表源——温度主值恒取 gpus[0].temperature_c,功耗为全卡 power_draw_w 求和但温度卡来源标注指向 GPU 0;温度卡 foot 以「来源 GPU 0」显式标注该序号(gpuTempIndex 变量承载,当前约定恒为 0)。此约定为九卡既有设计决策(审计 §4.3:多 GPU 环境以首卡为温度代表,负载/显存/PCIe 为逐卡行),F7 保持并显式化;多卡全量表达(逐卡温度卡等)需规格层面决定,不在 F7 范围。
 (h) 测试基建:app.js 暴露 window.CosmoConsoleInternals 测试钩子(渲染函数 + setLastChatStats + cardConditionFor);tests/js/console_render_harness.js 以 index.html 真实 id 生成 DOM 桩驱动真实渲染函数(readyState="loading" 使 boot 延迟,Node 侧无需服务器);card-customize harness 增硬件门槛检查(经既有 test_ui_customize 用例执行)。测试总数 197(184+13:电池 3、峰值 2、预填充 2、概览 3、显存 foot 2、console harness 1)。
 (i) 浏览器端实测(台式无 GPU 无电池机,_live_ui.py 假引擎):电池卡缺省隐藏、面板「硬件条件」行、内存/磁盘 foot 峰值标签、显存/温度/功耗卡降级 reason、概览硬件卡活数据(Windows 11/AMD64/Python/16 核)、运行页「预填充速度: 17.3 tok/s」均符合预期。

29. **F8(规格 §3「监测卡」+「卡片自定义 = 编辑模式」)落地细节**:六项各自独立提交(消息带 F8 条目号;abce74a/6b4312c/7cf5e79/ab29e9c/fbf07a0/本 checkpoint)。
 (a) 尺寸自适应(F8-1):`.monitor-grid` 加 `align-items: start` —— 网格不再把同行卡片拉伸到最高卡的高度,每卡高度随自身内容;全 CSS 无 aspect-ratio、卡片无固定高度、14px 圆角保持;十卡(含电池卡)同等适用。布局 pin:test_monitor_charts 增无比例 pin 与十卡网格 pin。
 (b) 编辑模式(F8-2):「自定义卡片」按钮切换编辑模式,状态区分 = 文案切换(自定义卡片 ↔ 完成编辑)+ 按钮 is-editing 类(accent 填充)+ 网格 is-editing 类;编辑态每卡左上角出现 × 隐藏按钮(mon-hide-btn,绝对定位于卡左上角,默认 display:none,仅在 .monitor-grid.is-editing 下显示),非编辑态由 CSS 隐藏;× 标题复用既有「隐藏此卡片」词典键。
 (c) 旧面板折叠(F8-2):旧 monitor-board 面板的上移/下移/隐藏行整体移除,面板宿主改作编辑模式说明条(monitor-edit-hint,仅编辑态显示);说明文案为新词典键(源文+三语)。「上移/下移/显示/隐藏」等旧词典键保留为语料(未删除,沿用 F7 死键处理惯例)。
 (d) 长按拖拽排序(F8-3):pointer 事件状态机,仅编辑模式生效(非编辑态卡片为纯展示)。pointerdown → pending;长按阈值默认 350ms(env.longPressMs 可注入)、移动阈值默认 6px(env.moveThreshold 可注入);长按前移动超阈值 = 点击/滚动意图,取消 pending;达长按 = 进入拖拽(is-dragging/is-drag 类,卡片经 transform 跟随指针,落子目标 is-drop-target 高亮);达拖拽后微移不取消;释放落子 —— 插入索引由 insertionIndex 纯规则计算(行带 + 水平中线,零尺寸 rect 跳过),dropOrder + 串行写队列持久化 monitor_order;落子后紧随的 click 被 × 处理器吞掉一次(justDropped),避免误隐藏;拖拽中禁文本选择(user-select:none)与点击穿透(pointer-events:none);pointercancel 取消。状态机由 node harness 以 pointerDown/pointerMove/pointerUp/pointerCancel + 注入短阈值直接驱动(12 项)。
 (e) 底部抽屉(F8-4):#monitor-drawer 为 sticky 底部抽屉(监测页底部,滚动时吸底可达);列表项 = 卡名 + 「还原」按钮;还原 → 移出 monitor_hidden 且卡片复现;无隐藏项时抽屉不显示(hidden 属性),编辑模式开关不影响抽屉可见性(renderDrawer 只依赖 hidden 列表);抽屉文案为新词典键(源文+三语)。
 (f) 电池卡硬件条件优先(F8-2 引入 hardwareManaged,F8-5 完成):app.js 传 hardwareManaged(id === "battery")——电池卡可见性只随硬件条件(conditionFor/batteryCondition),hidden 列表两个方向都不覆盖(门槛不满足时隐藏;门槛满足且在 hidden 列表中仍显示);电池卡不生成 ×;抽屉不收电池卡。**自定解释**:「硬件条件隐藏优先于用户控制(抽屉也不收它)」解释为「电池卡完全硬件驱动」——这是使两句无条件成立且避免「用户隐藏后既不进抽屉又无 × 可用」死锁的唯一解释;电池卡参与拖拽排序(排序与硬件条件不冲突,F7 亦保留其移序)。
 (g) 测试:node 卡片自定义 harness 围绕编辑模式契约重写(编辑开关/×/说明条/串行写/硬件管理/拖拽状态机 12 项/抽屉 8 项/优先 1 项);python 侧 pin:监测布局 2 项、编辑模式结构 5 项、拖拽结构 3 项、抽屉结构 4 项、优先 1 项。总数 212(基线 197 + 15)。
 (h) 浏览器端实测(台式无 GPU 无电池机,_live_ui.py 假引擎):十卡呈 5 种不同高度(内容自适应)、align-start、无 aspect-ratio;编辑态 9 卡 × 出现(电池卡无)、非编辑态隐藏;长按拖拽 cpu/temp 换序且 monitor_order 持久化、落子高亮、拖拽中 user-select none、快速移动取消不写;隐藏卡入抽屉(卡名+还原)、编辑开关不影响抽屉、还原复现且抽屉消失、monitor_hidden 跨刷新持久;i18n 往返(en:Done editing / Edit mode… / Hidden cards / Restore,回 zh-CN 无残留;title 属性沿用既有的不译属性惯例)。

30. **F9(规格 §3「概览」+「引擎与模型管理」条目)落地细节**:三项各自独立提交(消息带 F9 条目号;049afde/7afdaf5/本 checkpoint)。
 (a) 概览选择(F9-1):「选择引擎」「选择模型」为概览页两张列表卡,数据取 /api/engines 与 /api/models;每行 = 版本/模型名 + 「设为当前」按钮(走既有端点 activate/pick),当前项行 is-current 高亮 + 「当前」徽标,当前行不再出按钮。引擎运行中切换沿用既有冲突契约:activate 运行中返 409,故 UI 先弹原生 confirm(源文经 t() 在调用时翻译——原生对话框不在观察器覆盖范围),确认后先 POST /api/engine/stop 再 activate;拒绝不发请求;idle 直接 activate。选择数据在页面显示/动作后/刷新按钮时拉取,不随 2s pollState(避免目录体积反复走盘)。
 (b) 合并管理页(F9-2):导航单入口 #/manage(「引擎与模型」);PAGES 改六页;LEGACY_PAGES {engines→manage, models→manage} 兼容映射,hashchange 与启动时 normalizeHash 把地址栏改写为 #/manage。引擎节:版本列表行 = 版本名 + 当前/最新徽标 + 环境正常/环境缺失(带 reason)+ 路径·大小 meta 行 + 打开目录/设为当前/修复环境/删除(设为当前同走 confirm 契约);当前引擎卡加「当前引擎」前缀标签;更新源下拉(数据来自 list_versions 新增 sources 字段,变更写 engine_mirror)+ 检查/下载/取消 + 进度行(下载中 1500ms 轮询);zip 导入行保留(placeholder 改「zip 路径」)。模型节:列表行 = 名称 + 当前徽标 + 设为当前;导入行;来源下拉(model_source,huggingface/modelscope);直接下载行(仓库 ID + 文件名 → /api/models/download,完成自动刷新列表);外部工具 h4 + 配置表单(工具 ID/路径/预设/挂载器 → /api/tools/configure)+ 工具列表(资格徽标 + reason)。
 (c) 后端:engine_manage.active_source() 三级优先 = engine_repo > engine_mirror 命中内置 > 首内置;新增 source_candidates()(候选 + active 标志)供 UI,list_versions 暴露 sources 字段。models_manage 新增 ModelDownloadJob 与 start_download/download_status/cancel_download(urlopen 可注入);source_download_url 为两源公开形态(huggingface resolve/main;modelscope repo 文件 API,modelscope_token 走 Authorization 头)。下载落盘 = models_dirs 首项(无则建 data/models 并注册),包目录名 = repo 路径末段,文件名 = basename(filename)——单文件下载因此成包目录而进入列表/pick 流程;一次一个下载,取消契约同引擎下载。新端点 POST /api/models/download、…/status、…/cancel(§4「模型包管理」族扩展,形态同引擎下载族)。
 (d) i18n:F9-1 四键(选择引擎/选择模型/当前/确认文本);F9-2 二十四键(合并页标签与状态词);旧「引擎管理」「模型管理」词典键保留为语料(F7 死键惯例)。huggingface/modelscope 为技术标识,入两处完整性白名单(test_i18n + acceptance)而非词典。
 (e) 测试适配:test_i18n.test_seven_pages_present → test_pages_present_after_the_f9_merge(六页 + 旧 id 消失 + 单入口);tests/test_f9.py 19 项(结构/词典/控制器 pin + 镜像源 + 模型下载单元 + HTTP 端点 + 概览缺口补齐 2 项);console harness 增 F9-1 选择/确认、F9-2 合并页渲染/旧哈希与指令集标签检查。总数 231(基线 212 + 19)。
 (f) 自定解释:「沿用确认对话契约」——F9 时仓内无既有原生对话,契约钉为 activate 409 冲突语义的 UI 表达(confirm→stop→activate,拒绝零请求);「一键配置外部工具」实现为单击配置按钮 + 资格列表(tools.py 原意:模型页提供外部工具一键配置入口,资格以 path 存在判定);「镜像可选」以 engine_mirror 键选择内置候选实现(engine_repo 配置源优先,既有行为不变)。
 (g) 浏览器端实测(台式无 GPU 无电池机,_live_ui.py 假引擎,两版本 1.0.0/9.9.9-test + 两模型包):概览两选择控件可用——引擎选择列 1.0.0/9.9.9-test(当前项 is-current 高亮 + 「当前」徽标),loaded 相位点「设为当前」弹确认契约文案,确认后先停(相位回空闲)再激活,高亮/徽标移向 1.0.0 且状态行回显;模型「设为当前」即时生效。合并页两节功能齐——引擎节:当前引擎卡随切换更新、版本行带 当前/最新 徽标 + 环境正常 + 路径·大小 + 打开目录/设为当前/修复环境/删除、更新源下拉(cosmo*)、检查/下载/取消/zip 导入行,idle 相位引擎节设为当前直接激活不弹窗;模型节:列表 当前 徽标 + 设为当前、导入行、来源下拉切 modelscope 持久化、直接下载 gpt2/config.json 真实落盘(「下载完成: downloaded config.json」)且列表自动刷新出 gpt2、外部工具配置 demo-tool → 「符合资格」徽标。旧哈希 #/engines 与 #/models 均跳合并页且地址栏规范化为 #/manage、导航单入口 active。四语:en Choose engine/Choose model/Engines & Models、ja エンジンを選択/モデルを選択/エンジンとモデル、zh-TW 選擇引擎/選擇模型/引擎與模型,回 zh-CN 无残留。注:选择数据于概览页显示时拉取(30(a) 设计),语言切换重载后停留 #/manage 时概览列表为空属设计行为。
 (h) 规格条目缺口补齐(F9-1 后续提交):「概览」条目的「指令集标签」与「引擎日志尾」此前里程碑未落地,本次补齐。指令集标签 = 硬件卡「指令集」行,以 machine.arch 折叠为 x86-64/ARM64(其余架构原样、缺字段「—」),新词典键「指令集」三语;自定解释:规格未给取值域,折叠到本启动器面向的两大指令集族。引擎日志尾 = #overview-log 带 data-no-translate(日志行是数据非文案),概览页显示期间 2s 轮询 GET /api/logs?after= 增量追加、上限 200 行、首段真实尾部替换占位「—」。

## 规格疑问清单(留给规格维护者)

1. §5 『专家缓存与内存预算系列』未列具体键名。现采用黑盒观察到的键名(`expert_cache`、`peer_reserve_mib`、`resident_budget_gib`、`vram_reserve_mib`、`ram_reserve_mib`、`checkpoint_pool_mib`、`spec`)。是否符合预期?
2. `engine_repo` 出厂默认:运行实例指向 fork 仓库;本项目暂以空串(未配置)为默认,候选源列表留待 M4 定义。默认值应是什么?
3. §6 看门狗『无窗口』判据:纯 Web 形态下『窗口』如何界定?现拟实现为:心跳独立于窗口标志,`window_open` 由 UI 显式上报(心跳到达不自动等价于开窗)。若规格意图是『心跳即窗口信号』,请确认。
4. §4 只列 `GET /api/session`;登录/登出/锁定的写路径未给出。现拟扩展 `POST /api/session {action: login|logout}`,失败计数与锁定期按 §5 键实现。端点形态是否接受?
5. 引擎进程就绪判据未规定。现拟:spawn 后轮询引擎端口 TCP 可连即 `loaded`,超时(常量 60s)或进程早亡即 `error`。可否?
6. `vision`/`ple_io` 等取值域为自定义枚举(见设计决策 6);若上游另有合法值(如 vision=force),请补充。
7. 版本后缀比较规则(§6『含发布后缀』)未给定义。现拟 semver 风格:数字核逐段比较;无后缀 > 有后缀;后缀按块比较(数字块按数值、字母块按字典序、数字块 precedence 低于字母块;等长前缀下块多者大)。请确认或给出上游实测期望。
8. 除 /api/session 外的端点是否要求登录态?现拟:核心 API 不强制鉴权(局域网访问码属 §4 的 GET/POST /api/web,留待 M4 实现并决定是否全局强制)。请确认。(注:/api/web 本身尚未实现,留待后续轮次。)
9. 外部工具配置(preset/harness)在 §5 无对应键。现独立存于 data/external_tools.json(经 /api/tools/configure 写入,资格=path 存在)。是否应并入 settings schema(如 external_tools 对象键)?
10. §9『功耗与电量积分』:桌面形态无电池可读;现仅实现 GPU 功率对时间积分(energy_mwh)。是否需要为笔记本电池补一路 Win32 POWER_STATUS 读取?

## 下一会话接续点

- M0–M7 全部完成:129 项测试通过(21+21+17+21+9+17+23),全部已提交。
- 已知留白(非阻塞):对话历史不跨页面重载持久(刷新即新会话);/api/chat 为阻塞式中转,引擎侧 SSE 流式转发未做(§4 契约未要求)。
- 已补齐(原留白):/api/web 独立端点(F1);运行页/对话页功能化(F2,含浏览器端实测:表单持久化、生命周期按钮、多轮对话、延迟元信息、汇总条、三语往返)。
- 收尾四项(F1–F4)全部完成:161 项测试通过,浏览器端实测覆盖运行页/对话页/监测页/语言往返/占位符翻译。
- F5(fork 线 UI 功能同步)完成:178 项测试通过;浏览器端实测覆盖九卡渲染与降级 reason、面板隐藏/移序/刷新恢复、accent 预设/复位/亮暗主题适配、四语往返(含面板与脚注标签)。设计决策 26 记录实现细节与对 fork 最新形态的一处已知差异(方形卡 vs 自适应高度)。
- F6(监测图表集成 + 指标归属审计)完成:184 项测试通过(178+6);设计决策 27 记录自适应高度(Plan B)与 sparkline 实现细节,以及 AUDIT-metric-cards.md 审计要点(电池展示回归、prompt_tps 未渲染、三个峰值未消费等);审计建议归属见该文件第 3 节,留待规格维护者或后续任务决定。
- F7(规格 §3「缺口补齐」)完成:197 项测试通过(184+13);审计无展示项中用户拍板的五项(电池第十卡、三个峰值、prompt_tps、概览硬件卡、显存 foot/温度来源标注)全部落地,死键复活;设计决策 28 记录各项实现细节与 gpus[0] 约定;AUDIT-metric-cards.md 第 3 节建议中余下的 cpu.load(建议维持不配)与 gpus[].source/net.source(无需变更)仍维持现状。浏览器端实测(台式无电池机)覆盖电池缺省隐藏、面板硬件条件行、峰值标签、降级 reason、概览活数据与预填充速度。
- F8(规格 §3「监测卡」+「卡片自定义 = 编辑模式」)完成:212 项测试通过(197+15);六项(尺寸自适应/编辑模式/长按拖拽/底部抽屉/旧面板折叠/电池硬件优先)各自独立提交;设计决策 29 记录实现细节与电池卡硬件优先的自定解释;浏览器端实测覆盖编辑模式 × 显隐、拖拽换序持久化、抽屉还原、i18n 往返。旧面板上移/下移/隐藏行已移除,说明条承接;「上移/下移」等旧词典键保留为语料。
- F9(规格 §3「概览」+「引擎与模型管理」条目)完成:231 项测试通过(212+19);概览条目缺口(指令集标签、引擎日志尾)随 F9-1 后续提交补齐;概览两选择控件与合并管理页各自独立提交(049afde/7afdaf5/本 checkpoint);设计决策 30 记录实现细节与三处自定解释(确认契约、一键配置语义、镜像选择);旧 #engines/#models 哈希兼容映射与地址栏规范化落地;外部工具配置 UI 入合并页模型节(原「仅 API」留白关闭)。
- 每里程碑结束:跑全量测试 → git commit(本地)→ 更新本文件。
