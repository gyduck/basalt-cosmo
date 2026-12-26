# Tephra — 实现进度

> 唯一行为合同:`../CLEANROOM-SPEC.md`。本文件记录里程碑状态与留给规格维护者的疑问。
> 黑盒参考:运行中的启动器 `http://127.0.0.1:8799`(仅 HTTP API 观察,未读其源码)。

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
| M7 | 验收测试套件(镜像规格 §9) | ⏳ 未开始 | — |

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
16. **内置候选源(A2)**:BUILTIN_SOURCES 首项为本项目自有源 `https://tephra-project.github.io/engines/manifest.json`(manifest 形态 {latest,url});其余留空由用户填。engine_repo 为 owner/repo 时按 GitHub releases/latest 解析。已写入 README。
17. **i18n 落地(§8)**:zh-CN 为源文;词典维护于 `tephra/i18n.py`(测试对象),服务器以 GET /i18n-data.js 动态输出同一份数据给前端,保证测试与运行时一致。DOM 观察器带源文记忆(WeakMap)与值比较循环防护;切换语言即时生效并经 /api/settings 持久化;locale=system 时按浏览器语言映射(zh→zh-CN/zh-TW,ja→ja,其余→en)。技术标识(品牌名/auto/light/dark/locale 标签)白名单不译。
18. **M5 范围**:七页为骨架级渲染(概览/引擎/模型/设置已接真实 API;运行/对话/监测的推理与硬件数据在 M6 接)。
19. **M6 落地细节**:模型包=models_dirs 下的一级子目录;pick 同时写 auto_model 与 last_model;import=把目标目录的父目录追加进 models_dirs(权重不搬动)。chat 经 http://host:port/v1/chat/completions 转发,附 Bearer api_key,返回 reply+latency_seconds,引擎未 loaded 时 409。hw:nvidia-smi CSV 解析(容忍短行/多列),RAM 走 Windows API,磁盘走 shutil,峰值仅存内存;units=f 转华氏;不可用项带 reason。引擎 stdout/stderr 落 data/logs/engine.log,GET /api/logs?after=N 返回增量。

## 规格疑问清单(留给规格维护者)

1. §5 『专家缓存与内存预算系列』未列具体键名。现采用黑盒观察到的键名(`expert_cache`、`peer_reserve_mib`、`resident_budget_gib`、`vram_reserve_mib`、`ram_reserve_mib`、`checkpoint_pool_mib`、`spec`)。是否符合预期?
2. `engine_repo` 出厂默认:运行实例指向 fork 仓库;本项目暂以空串(未配置)为默认,候选源列表留待 M4 定义。默认值应是什么?
3. §6 看门狗『无窗口』判据:纯 Web 形态下『窗口』如何界定?现拟实现为:心跳独立于窗口标志,`window_open` 由 UI 显式上报(心跳到达不自动等价于开窗)。若规格意图是『心跳即窗口信号』,请确认。
4. §4 只列 `GET /api/session`;登录/登出/锁定的写路径未给出。现拟扩展 `POST /api/session {action: login|logout}`,失败计数与锁定期按 §5 键实现。端点形态是否接受?
5. 引擎进程就绪判据未规定。现拟:spawn 后轮询引擎端口 TCP 可连即 `loaded`,超时(常量 60s)或进程早亡即 `error`。可否?
6. `vision`/`ple_io` 等取值域为自定义枚举(见设计决策 6);若上游另有合法值(如 vision=force),请补充。
7. 版本后缀比较规则(§6『含发布后缀』)未给定义。现拟 semver 风格:数字核逐段比较;无后缀 > 有后缀;后缀按块比较(数字块按数值、字母块按字典序、数字块 precedence 低于字母块;等长前缀下块多者大)。请确认或给出上游实测期望。
8. 除 /api/session 外的端点是否要求登录态?现拟:核心 API 不强制鉴权(局域网访问码属 §4 的 GET/POST /api/web,留待 M4 实现并决定是否全局强制)。请确认。

## 下一会话接续点

- M2–M6 已完成:106 项测试通过,已提交。
- M7 计划:`tests/test_acceptance.py` 镜像规格 §9(引擎监测解析、传感器/PCIe 解析与降级、功耗积分与峰值、单实例、自启登记、窗口几何记忆、外部工具配置、自检、打包验证等价物);配套落地:单实例锁(data/launcher.lock)、开机自启登记(Startup 文件夹)、能耗积分(hw)、外部工具配置(data/external_tools.json + /api/tools)。
- 每里程碑结束:跑全量测试 → git commit(本地)→ 更新本文件。
