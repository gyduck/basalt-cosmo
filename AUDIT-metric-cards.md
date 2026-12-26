# AUDIT-metric-cards.md — 监测指标归属审计(F6 checkpoint 2)

> 纯 cosmo 侧审计:字段全部枚举自本仓源码(cosmo/hw.py、cosmo/chat.py、cosmo/api.py、cosmo/app.py)与页面渲染层(cosmo/web/app.js、index.html、monitor-charts.js、i18n.py、style.css);未读 fork 源码。审计只汇报归属,不实现新卡。
> 审计日期:2026-12-26。关联提交:654cd2b(F6a 集成:自适应高度+九卡 sparkline 接线+调色板+i18n 占位)、38de352(F6 checkpoint 1:Node harness + tests/test_monitor_charts.py)。

## 0. 归属标记与口径

- **有卡**:专属监测卡的主值(mon-*-value + 进度条/sparkline)。
- **foot/meta 标签**:出现在卡片 foot 或 head meta 行的辅助标签(经 i18n 观察器翻译的标签段)。
- **其他页面**:概览/运行/对话页(非监测卡)。
- **无展示**:存在于 API 载荷但页面无任何消费点;附降级 reason 说明与建议归属。

端点口径:
- 硬件类:`GET /api/hw?units=c|f` → `cosmo/hw.py` `HardwareSampler.sample()`;每维度自带 available/reason/source,峰值记忆于 peaks,功率对时间积分 energy_mwh。
- 引擎自报类:**cosmo 无 `/api/engine-stats` 端点**(全仓 grep 0 命中)。等价物为 `POST /api/chat` 的 stats 中转:引擎 OpenAI 兼容响应的 `timings`/`usage` 字段经 `cosmo/chat.py` `_reported_metrics()` 转发(容忍缺省与畸形,未知形状忽略);另有 `GET /api/state` 的 engine/machine/console 三块(cosmo 侧观察与自身簿记,非引擎自报,一并列出以免混淆)。

## 1. 硬件类字段(/api/hw 逐字段)

### 1.1 gpu 维度(nvidia-smi 七列:NVIDIA_QUERY = name, temperature.gpu, power.draw, memory.used, memory.total, pcie.link.gen.current, utilization.gpu)

| 字段 | 归属 | 消费点 / 无卡 reason 与建议 |
|---|---|---|
| gpu.available / gpu.reason | foot/meta 标签 | 温度/GPU 负载/GPU 显存/PCIe/功耗五卡的降级 foot 依据(reasonFor(snap,"gpu"));无 GPU 时 reason="no gpu reported",nvidia-smi 缺失时 reason 带异常文本 |
| gpus[].name | foot/meta 标签(行标签) | GPU 负载/GPU 显存/PCIe 三卡的逐卡行标签(data-no-translate,不翻译) |
| gpus[].temperature_c | 有卡 | 温度卡主值(只取 gpus[0])+ sparkline;峰值计入 peaks.gpu_temperature_c;units=f 时换算为 °F |
| gpus[].power_draw_w | 有卡 | 功耗卡主值(多卡求和)+ sparkline;喂 energy_mwh 积分;峰值计入 peaks.gpu_power_w |
| gpus[].memory_used_mib / memory_total_mib | 有卡 | GPU 显存卡逐卡行(GiB)+ sparkline(求和) |
| gpus[].pcie_link_gen | 有卡 | PCIe 链路卡逐卡行(Gen N)+ sparkline(gpus[0]) |
| gpus[].utilization_pct | 有卡 | GPU 负载卡逐卡行 + sparkline(求和);缺报计数写入 foot「无数据: N」 |
| gpus[].source | 无展示 | 各卡 meta 已硬编码等价文本「nvidia-smi」,字段本身无消费点。建议:无需变更;若 meta 改动态读取,此字段即现成来源 |

### 1.2 memory 维度(windows-api GlobalMemoryStatusEx)

| 字段 | 归属 | 消费点 / 说明 |
|---|---|---|
| available / reason | foot/meta 标签 | 内存卡降级 foot;reason 形如 "memory api unavailable: …" |
| total_mib / used_mib | foot/meta 标签 | 内存卡 foot「X / Y GiB」 |
| used_pct | 有卡 | 内存卡主值 + 进度条 + sparkline |
| source | foot/meta 标签 | 内存卡 meta(「windows-api」) |

### 1.3 disk 维度(shutil,data_dir 所在卷)

| 字段 | 归属 | 消费点 / 说明 |
|---|---|---|
| available / reason | foot/meta 标签 | 磁盘卡降级 foot |
| total_bytes / used_bytes | foot/meta 标签 | 磁盘卡 foot「X GiB / Y GiB」 |
| used_pct | 有卡 | 磁盘卡主值 + 进度条 + sparkline |
| source | foot/meta 标签 | 磁盘卡 meta(「shutil」) |

### 1.4 cpu 维度(stdlib + Win32 GetSystemTimes)

| 字段 | 归属 | 消费点 / 无卡 reason 与建议 |
|---|---|---|
| count | foot/meta 标签 | CPU 卡 meta「核心 N」 |
| load(1/5/15 均值) | 无展示 | reason:Windows 平台 os.getloadavg 缺失 → load=None 且维度 reason="load average unavailable on this platform";九卡无 load 消费点。建议:并入 CPU 卡 foot(仅对支持 loadavg 的平台有意义),或维持不配(字段留作跨平台) |
| usage_pct | 有卡 | CPU 卡主值 + 进度条 + sparkline;首采样为 None |
| usage_reason | foot/meta 标签 | CPU 卡降级 foot「无数据: …」(如 "cpu utilisation needs a second sample"/"cpu utilisation window too short") |
| source | foot/meta 标签 | CPU 卡 foot「来源 stdlib」 |
| available / reason | foot/meta 标签 | cpu 恒 available=True;reason 仅承载 load 缺失(无消费点,见 load 行) |

### 1.5 net 维度(iphlpapi GetIfTable 累计字节差分)

| 字段 | 归属 | 消费点 / 说明 |
|---|---|---|
| available / reason | foot/meta 标签 | 网卡卡降级 foot;reason 形如 "network counters unavailable: …" |
| down_mbps | 有卡 | 网卡卡主值 + sparkline |
| up_mbps | foot/meta 标签 | 网卡卡 meta「↑ N MB/s」 |
| total_in_bytes / total_out_bytes | foot/meta 标签 | 网卡卡 foot「累计 ↓ X · ↑ Y」 |
| rate_reason | foot/meta 标签 | 首采样 foot「无数据: network rate needs a second sample」 |
| source | 无展示 | meta 行只承载 up/down,source(「iphlpapi」)无消费点。建议:无需变更 |

### 1.6 battery 维度(windows-api GetSystemPowerStatus,A6 可选读取)

| 字段 | 归属 | 消费点 / 无卡 reason 与建议 |
|---|---|---|
| available / reason | 无展示 | reason="no battery"(0x80)或 "power status api failed"/"battery api unavailable: …"。unavailable 列表中的 battery 条目在九卡 UI 无消费点(reasonFor 仅以 "gpu" 调用) |
| percent / charging / ac_line_status | 无展示 | **F5 九卡重构移除的回归**:M6 时期监测页有电池行(percent/charging/on-ac),重构后未保留;F3 条目所称「监测页经既有 unavailable 原因行显示」在页面层已落空(采样层测试仍成立)。建议:并入功耗卡 foot 标签(有电池机器显示「电池 N% · 充电中/电源」),或增设第十卡「电池」(桌面无电池时经 monitor_hidden 缺省隐藏) |

### 1.7 peaks / unavailable / energy_mwh / units(快照级)

| 字段 | 归属 | 消费点 / 无卡 reason 与建议 |
|---|---|---|
| peaks.gpu_temperature_c | foot/meta 标签 | 温度卡 foot「峰值 X °C」 |
| peaks.gpu_power_w | 无展示 | 已记忆未消费。建议:并入功耗卡 foot,与温度卡「峰值」对称 |
| peaks.memory_used_mib | 无展示 | 已记忆未消费。建议:并入内存卡 foot |
| peaks.disk_used_pct | 无展示 | 已记忆未消费。建议:并入磁盘卡 foot |
| unavailable[] {item, reason} | foot/meta 标签 | 各卡降级 foot 的依据;battery 条目无消费点(见 1.6) |
| energy_mwh | 有卡(foot) | 功耗卡 foot「累计电量 X kWh」(mWh→kWh 换算后显示) |
| units | 有卡 | 温度卡单位标签 °C/°F;单位切换时 sparkline 历史重置,避免混标度线 |

## 2. 引擎自报类字段

### 2.1 /api/chat stats 中转(引擎自报;cosmo/chat.py _reported_metrics)

| 字段 | 来源 | 归属 | 消费点 / 无卡 reason 与建议 |
|---|---|---|---|
| stats.ttft_ms | 引擎 timings 自报 | 其他页面 | 运行页「实时统计」(首 token 延迟)+ 对话页每条回复 meta;监测卡无 |
| stats.decode_tps | 引擎 timings 自报 | 其他页面 | 运行页(解码速度)+ 对话页 meta;监测卡无 |
| stats.prompt_tps | 引擎 timings 自报 | **无展示** | 已中转进 stats,但 renderRunStats 与 appendReplyMeta 均不取用。建议:并入运行页「实时统计」(与解码速度对称,标「预填充速度」),或留中转层备用 |
| stats.total_tokens | 引擎 usage 自报 | 其他页面 | 运行页(词元)+ 对话页 meta(词元)+ 对话汇总条(累计词元) |
| stats.latency_seconds | cosmo 壁钟实测(非自报) | 其他页面 | 运行页(总延迟)+ 对话页 meta(延迟)+ 汇总条(平均延迟) |
| stats.engine_port | cosmo 簿记 | 无展示 | 建议:无需变更(内部簿记,无 UI 意义) |

### 2.2 /api/state engine 块(cosmo 侧观察,非引擎自报)

| 字段 | 归属 | 消费点 |
|---|---|---|
| phase(idle/starting/loaded/error) | 其他页面 | 概览卡「相位」+ 运行页引擎卡「相位」(PHASE_KEYS 中文映射) |
| version | 其他页面 | 概览卡「版本」+ 运行页「版本」 |
| pid | 其他页面 | 运行页「PID」(概览不显示 pid) |

### 2.3 /api/state machine / console 块(已取未渲染)

| 字段 | 归属 | 说明与建议 |
|---|---|---|
| machine.{os, os_release, arch, python, cpus} | 无展示 | 仅存 window.COSMO_STATE;概览页「硬件」卡为静态占位文本「GPU / CPU / 内存 / 显存」(hw-summary 从不更新)。建议:概览硬件卡改活(显示 cpus/os/arch),或接九卡 /api/hw 摘要 |
| console.{mode, heartbeat_age_seconds, load_warnings} | 无展示 | 建议:load_warnings 并入设置页或概览顶部(键降级提示,对用户有信息量);heartbeat_age 属看门狗内部判据,维持不展示 |

## 3. 无展示指标汇总(建议归属一览)

| # | 字段 | 现状 | 建议归属 |
|---|---|---|---|
| 1 | battery.percent / charging / ac_line_status(含 unavailable 的 battery 条目) | F5 九卡重构移除,采样层保留 | 并入功耗卡 foot,或第十卡「电池」 |
| 2 | cpu.load | Windows 无 loadavg,无消费点 | 并入 CPU 卡 foot(条件性)或维持不配 |
| 3 | peaks.gpu_power_w | 已记忆未消费 | 并入功耗卡 foot「峰值」 |
| 4 | peaks.memory_used_mib | 已记忆未消费 | 并入内存卡 foot「峰值」 |
| 5 | peaks.disk_used_pct | 已记忆未消费 | 并入磁盘卡 foot「峰值」 |
| 6 | gpus[].source / net.source | meta 已硬编码等价文本 | 无需变更 |
| 7 | stats.prompt_tps | 已中转未渲染 | 并入运行页「实时统计」 |
| 8 | stats.engine_port | 内部簿记 | 无需变更 |
| 9 | machine.* / console.* | 已取未渲染 | 概览硬件卡改活;load_warnings 入设置页 |

## 4. 附带发现(审计副产品,非阻塞)

1. **i18n 死键**:「GPU / CPU / 内存 / 磁盘」在词典三语(zh-TW/en/ja)均有译文,但 DOM 只含「GPU / CPU / 内存 / 显存」(index.html 概览硬件卡)。建议:删除死键,或概览硬件卡改活时启用。
2. **GPU 显存卡无 foot 元素**:index.html 中该卡无 mon-vram-foot(其余 GPU 卡均有),列表已承载逐卡数值,属有意省略但与邻卡结构不对称。
3. **温度/功耗卡只取 gpus[0]**:多 GPU 环境下温度与功耗(求和)以首卡为温度代表;负载/显存/PCIe 为逐卡行。此为九卡既有设计约定而非缺陷;多卡全量表达需规格层面决定。
4. **电池展示回归**:F3 设计决策 24 所称「监测页显示电池」在 F5 重构后失效(见 1.6),为本次审计唯一的行为级回归。

## 5. 结论

- 九卡(占用/温度/内存/磁盘/GPU 负载/GPU 显存/PCIe/网络/功耗)与 /api/hw 硬件维度的映射完整:每卡主值、进度条、foot/meta 标签、sparkline 均有明确字段来源;降级路径(首采样 reason、不可用 reason)逐卡可达。
- 引擎自报指标全部落在运行页/对话页(延迟三元组 + 词元),与监测卡无交集;prompt_tps 为唯一「已中转未渲染」的自报字段。
- 无展示项共 9 类,其中具用户价值的候选为:battery(回归)、三个未消费峰值、prompt_tps、概览机况摘要;其余为簿记/等价文本,建议维持。
- 本审计只汇报不实现;新卡与否留待规格维护者或后续任务决定。
