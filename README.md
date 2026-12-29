<div align="center">

# `stock_monitor` · A股全景量化状态与科技-红利哑铃驾驶舱

**Local-First 零密钥实盘多资产量化观测 · 框架级零断层连续性引擎 · 6 大模块 / 56 项机构级指标与规则（支持 L1 每日必看 / L2 深度验证分层）**

[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-38bdf8?style=flat-square&logo=python&logoColor=white)](pyproject.toml)
[![Zero API Keys](https://img.shields.io/badge/Data_Feeds-100%25_Zero_Key_Live-10b981?style=flat-square)](#2-框架工程优势零断层连续性与严格因果底座)
[![Storage](https://img.shields.io/badge/Storage-SQLite_WAL_Non--Destructive-a78bfa?style=flat-square)](src/stock_monitor/data/sqlite_store.py)
[![Frontend](https://img.shields.io/badge/Frontend-Zero--Dep_60fps_SVG-f59e0b?style=flat-square)](src/stock_monitor/web/static/js/chart_engine.js)
[![Schema v16](https://img.shields.io/badge/Snapshot_Schema-v16-fb7185?style=flat-square)](src/stock_monitor/domain/signals.py)
[![Coverage >=85%](https://img.shields.io/badge/Line_Coverage-91%25%2B_(Gate_%E2%89%A585%25)-22c55e?style=flat-square)](scripts/check_coverage.py)

**语言 / Language**: **简体中文** · [English](README.en.md) &nbsp;|&nbsp;
[指标矩阵全景](#1-设计哲学与哑铃量化全景) · [框架工程优势](#2-框架工程优势零断层连续性与严格因果底座) · [指标口径优势](#3-指标设计优势机构级口径如何规避散户盲区) · [六层架构与边界](#4-六层单向依赖架构与模组边界契约) · [六大模块目录](#5-六大量化模块与主从图拓扑) · [快速开始](#6-快速开始与命令行手册)

</div>

---

## 1. 设计哲学与哑铃量化全景

`stock_monitor` 是一套面向 **A 股实盘跟踪、微观流动性剖析与风格轮动观测** 的本地优先（Local-First）全景量化驾驶舱。系统围绕 **「双层泛科技进攻（顶层 4 大官方宽基无幸存者偏差基准 × 中层 7 大零重叠硬科技赛道） × 中证红利全收益防守（`000922` 价格 / `H00922` 全收益严格分离）」** 哑铃框架构建：

- **只输出客观事实与规则触发，拒绝拍脑袋仓位建议**：所有指标统一转化为当前读数、物理单位、3 年滚动因果分位数（`0–100%`）、`Z-Score`、5D/20D 边际变化与五态客观信号（`BULLISH_ENTRY` / `NEUTRAL_HOLD` / `WARNING` / `BEARISH_EXIT` / `WARMUP`）。
- **主从图零重复正交升维**：顶部 **6 张高密度交互主图**完整承载宏观量能、TMT 走廊、100% 帕累托全分层、市值阶梯去向、2D 相对旋转（`JdK RRG`）与多周期剪刀差；底部矩阵仅渲染 **39 张零重复正交细分指标卡** + **5 条显式红利进退清单**，消除同质化信息噪音。

<p align="center">
  <img src="docs/assets/barbell-quant-edge.svg" alt="哑铃量化观测矩阵与100%完备流动性截面" width="100%"/>
</p>

---

## 2. 框架工程优势：零断层连续性与严格因果底座

传统个人量化看板在实盘增量运行中最致命的隐患，是 **「`T+0` 实时行情与 `T+1` 估值/两融/结算数据混频拼接」** 导致的末端假断崖、增量覆盖历史实测值以及跨时区未来函数泄露。`stock_monitor` 在存储层与数据层之间内建了独立的 **`DataContinuityEngine`（零断层连续性引擎）** 与 **非破坏性 SQLite 合并引擎**：

<p align="center">
  <img src="docs/assets/zero-cliff-continuity.svg" alt="零断层数据连续性引擎与跨时区因果对齐流水线" width="100%"/>
</p>

| 工程维度 | 传统量化脚本 / 看板常见缺陷 | `stock_monitor` 框架级解法 |
| :--- | :--- | :--- |
| **增量落库安全性** | 使用 `INSERT OR REPLACE` 全行覆写；一旦晚间/次晨接口（`PE`、股息率、期权、席位持仓）尚未披露或超时返回 `NaN`，直接抹除已入库历史实测值。 | **`ON CONFLICT DO UPDATE` + `COALESCE` 非破坏性落库**：所有可空衍生/估值字段采用 `COALESCE(excluded.col, db.col)` 原子保护；任何增量 `NULL` 绝不擦除既有权威观测。 |
| **数据源保真度保护** | 快速增量同步用小样本估算值覆盖了全市场 `5,200+` 股精算历史。 | **SQL 级保真度单调锁**：内置 `full_all_a [Rank 3] > live_all_a [Rank 2] > stratified_120 [Rank 1]` 等级契约，低等级同步永远无法降级高等级截面，同时允许 `T+1` 两融无损补齐。 |
| **`T+0 / T+1` 混频拼接** | 收盘后指数价格已更新至 `T` 日，但官方估值仍停在 `T-1`，直接回退到固定魔法常数（如 `3.60%` 或 `PE=16.5`），在图上制造虚假暴跌断崖。 | **滞后估值因果价格比缩放（零魔法常数）**：自动以最近锚点 $t^*$ 按 $\text{DY}_t = \text{DY}_{t^*} \cdot (P_{t^*}/P_t)$、$\text{PE}_t = \text{PE}_{t^*} \cdot (P_t/P_{t^*})$ 精确传导当日价格变动，次日官方结算到达后无缝收敛。 |
| **增量窗口边界缝合** | 拉取 `lmt=5` 增量 K 线时将窗口首日 `prev_close` 误设为 `open`，或因北交所 `43/83/87 → 920` 新旧代码并存导致实时股票数虚增数百只。 | **SQLite 锚点缝合 + 北交所别名归一化**：自动从历史库提取前置收盘价缝合 `prev_close` 与复权因子（预热不足 260 根自动扩窗）；实时快照自动合并北证新旧代码别名，确保全 A 截面口径恒一。 |
| **跨市场时点因果性** | 直接按自然日对齐美股 `SOXX/US10Y` 或夜盘 `A50`，混入次日凌晨收盘的未来函数。 | **UTC 真实收盘时间轴对齐 + `effective_as_of_ts` 午夜封顶**：严格要求 $\text{Close}_{\text{UTC}}(\text{src}) \le \text{Close}_{\text{UTC}}(\text{SSE})$；`00:00` 后自动截断离岸 `T+1` 抢跑K线，底层算子库通过单测强制 **0 `.bfill()`**。 |
| **前端交互与安全性** | 引入数 MB 第三方图表库，多图联动卡顿，且字符串拼接 HTML 存在 XSS 风险。 | **零依赖两阶段 60fps SVG 引擎（`mountInteractiveChart`）**：静态背景层与 `rAF` 悬浮层分离，2D `(x, y)` 就近吸附单曲线高亮与气泡翻转，全仓 **0 `innerHTML`**。 |

```mermaid
flowchart LR
    Req["Web / CLI 请求"] --> Gate{"30s 盘中防抖 /<br/>休市秒开策略"}
    Gate -- "命中本地新鲜快照 (<30ms)" --> Out["Schema v16 双语快照 + 60fps SVG"]
    Gate -- "穿透同步 / 强制刷新" --> Fetch["6 路免密钥并发抓取<br/>(中证/腾讯/新浪/中金所/东财)"]
    Fetch --> Cont["DataContinuityEngine<br/>(价格比缩放 · 边界缝合 · 920去重 · 同源期权)"]
    Cont --> DB[("SQLite WAL<br/>(ON CONFLICT COALESCE + 保真度单调锁)")]
    DB --> Prov["MarketDataProvider<br/>(UTC 因果对齐 + 午夜封顶)"]
    Prov --> Eval["Factors & Modules M1–M6<br/>(纯向量化算子 · 极性精确评分)"]
    Eval --> Out
```

---

## 3. 指标设计优势：机构级口径如何规避散户盲区

普通行情软件中的许多经典指标直接套用美股教科书公式，忽视了 **A 股涨跌停制度、集中除权除息、静态成分股幸存者偏差与日内 U 型成交分布**。`stock_monitor` 对每一项核心指标均做了本土机构级微结构修正：

| 监测领域 | 普通看板 / 散户常见误区 | `stock_monitor` 机构级口径与优势 |
| :--- | :--- | :--- |
| **1. 全A头部虹吸与长尾结构** (`#pareto-conc-chart` / `M1.07`) | 只看单一头部拥挤线条，剩余百分比去向不明，无法分辨“龙头抱团抽干中腰部”还是“全场普涨”。 | **100% 完备截面分层（`前10% + 10%-50%中坚 + 后50%长尾 ≡ 100%`，内嵌 `前5%核心`）+ 下窗联立 `40D` 个股相关性 $\rho$**：完整刻画头部（~520只）、中坚层（~2,080只）与长尾（~2,600只）资金搬家全貌，悬停同时换算 `%` 与对应 `亿元` 成交额。 |
| **2. 市值阶梯与弹性去向** (`#index-tier-chart` / `M1.12`) | 把沪深300、创业板、科创50简单堆叠（存在成分股交叉重叠，加总不等于 100%）。 | **互斥市值四阶梯守恒 + 弹性板块双轨展示**：`沪深300(内嵌上证50) + 中证500 + 中证1000 + 微盘残差 ≡ 100%`，并独立追踪 `20cm 双创` 与 `30cm 北证50` 游资热度；盘中按 A 股实证 **U 型累计成交曲线** 预测全天万亿量能。 |
| **3. 红利股息率与黄金坑** (`M4.24` / `M4.31`) | 直接看中证红利价格指数（`000922`），每年 5–7 月密集分红除息时误判为“破位下跌”，且静态股息率跳变严重。 | **`000922` 价格指数 × `H00922` 全收益指数双轨分离**：由两条官方序列精确反推滚动 244 交易日真实实现分红点计算 `TTM` 股息率，与 `10Y/30Y` 国债构成双利差走廊，并在全收益口径下度量真实 `250D` 黄金坑回撤，叠加 **焦煤/焦炭/原油期货破位一票否决排雷**。 |
| **4. 泛科技基准与赛道轮动** (`M3.17 – M3.25`) | 用当前热门龙头静态回测过去 3 年，存在严重事后幸存者偏差；单票暴涨掩盖板块内部缩圈。 | **双层无幸存者偏差架构**：顶层采用 `45% 全指信息 + 20% 全指通信 + 20% 中证新能 + 15% 恒科ETF` 官方宽基合成（覆盖逾千股）；中层切分为 **7 大零重叠硬科技赛道**（单票流通市值权重 `15%` 封顶），配齐内部 `MA20/60` 宽度、`JdK RRG` 四象限旋转与 60 股融资背离。 |
| **5. 涨跌停修正 `Log-TRIN`** (`M1.02`) | 传统阿姆斯指数（`TRIN`）在 A 股千股涨停一字板缩量时反而数值飙升、误报“极度恐慌卖压”。 | **剔除一字锁死板的成交额修正 `Log-TRIN`**：分子分母同步剔除全天一字涨跌停锁死标的，并对数对称化消除右偏畸变，真实反映可交易筹码的资金供需。 |
| **6. 期指真基差与同源期权** (`M2.09 – M2.15`) | 把每年 5–7 月成分股分红引起的期指自然贴水误判为“主力大举做空”；混用不同交易所期权 PCR 制造假跳变。 | **季节分红点修正年化真基差 + 中金所 `IO/MO` 与上交所 4 到期月全链 `588000` 同源锁定**：精确剥离未除息预期分红点，结合主力换月无跳空 `OI×价格×基差` 三维共振、前 20 会员席位净空比与波动率风险溢价 `VRP = IV - RV20`。 |
| **7. 符号安全右偏 `RSRS`** (`operators/regression.py`) | 传统右偏 `RSRS = Z * R² * β` 在负 `Z` 乘以负斜率 $\beta < 0$ 时负负得正，在暴跌趋势中产出致命假多头信号！ | **符号保持右偏 `RSRS`**：采用 `Z * R² * |β|` 严格保持统计标准分方向，既放大高拟合度强斜率右侧突破，又彻底根除下跌趋势符号反转漏洞。 |
| **8. 哑铃风险预算度量** (`M5.35`) | 误以为“50% 科技 + 50% 红利”等资金持有就是风险均衡（实则高波科技贡献了 80%+ 组合波动）。 | **欧拉协方差风险贡献（Euler Variance Share）**：精确计算 1:1 等资金基准下科技端贡献的组合方差占比 $\frac{\sigma_T^2 + \rho\sigma_T\sigma_D}{\sigma_T^2 + \sigma_D^2 + 2\rho\sigma_T\sigma_D}$，直观揭示真实波动暴露。 |

---

## 4. 六层单向依赖架构与模组边界契约

代码库遵循严格的 **向内单向依赖原则**，每个子包职责单一、边界清晰，且全仓每一个源码文件均受自动化架构门禁约束（**单文件严格 `<= 710` 行、零循环依赖、零旧版兼容胶水代码**）：

<p align="center">
  <img src="docs/assets/architecture-overview.svg" alt="stock_monitor 六层单向依赖架构与严格模组边界" width="100%"/>
</p>

### 模组边界与依赖契约表（由 `tests/unit/` 架构门禁强制执行）

| 层级 | 包路径 | 核心职责边界 | 允许依赖（向内） | 严禁触碰（架构红线） |
| :--- | :--- | :--- | :--- | :--- |
| **L1 交付层** | `web/` · `cli.py` | Starlette REST/静态托管、零依赖 60fps ES Module 图表渲染、CLI 命令入口 | `engine/service.py`, `catalog/`, `i18n.py` | 严禁直接读写 SQLite、严禁调用外部 HTTP 抓取器、JS 严禁 `innerHTML` |
| **L2 编排层** | `engine/` · `i18n.py` | `CockpitService`（30s TTL/休市缓存、动态资产池 CRUD）与 `DashboardEngine` 快照编排 | `modules/`, `factors/`, `data/`, `catalog/`, `domain/` | 严禁硬编码散落阈值（统一从 `config/*.yaml` 注入） |
| **L3 业务层** | `modules/` · `catalog/` | 五大量化模块信号合成（`M1–M5`）与 51 项中英双语公式百科单一事实源 | `factors/`, `operators/`, `data/provider.py`, `domain/` | 严禁直接导入 `data/sources/*` 爬虫实现；`catalog` 严禁反向耦合引擎 |
| **L4 因子层** | `factors/` | 板块合成流水线、个股三级共振流水线、750D 全景流动性序列、极性精确评分重构 | `operators/`, `data/provider.py`, `domain/` | `scoring.py` 只能向内依赖 `domain/indicator_meta.py`，严禁向上依赖 `catalog/` |
| **L5 算子层** | `operators/` | 纯无状态 `numpy/pandas` 向量化算子（宽度、微结构、换月衍生品、`RSRS`、`LLT/RRG`、因果分位） | `domain/`（仅基础枚举/辅助） | **零 I/O、零网络、零全局状态、严禁 `.bfill()` 后视填充** |
| **L6 领域层** | `domain/` | 快照 DTO 与契约校验（`Schema v16`）、物理单位注册表、指标极性拓扑、代表性成分股面板 | 仅 Python 标准库 | 严禁依赖任何上层业务、数据库或第三方网络包 |
| **正交数据层** | `data/` | 免密钥 6 路并发同步、`DataContinuityEngine` 零断层缝合、非破坏性 SQLite WAL 存储、UTC 因果 `MarketDataProvider` | `operators/`, `domain/` | 演示场景必须物理隔离至 `stock_monitor_demo_*.db`，严禁污染实盘库；严禁 `.bfill()` |

<details>
<summary><b>📂 点击展开完整源码目录树（全文件 ≤ 710 行模块化拆分）</b></summary>

```text
stock_monitor/
├── config/
│   ├── settings.yaml              # 滚动窗口、客观信号阈值与实盘缓存参数
│   ├── indicators.yaml            # 指标参数字典
│   └── universe.yaml              # 核心基准、双层泛科技(4宽基×7赛道)、红利与观察池定义
├── docs/
│   ├── architecture.md            # 跨市场 UTC 因果对齐规范与数学算子推导文档
│   └── assets/                    # 高清矢量架构图与数据流图谱 (SVG)
├── src/stock_monitor/
│   ├── domain/                    # L6 领域核心：signals(v16), indicator_meta, unit_registry, constituent_panels, chart_spec, trace_spec
│   ├── operators/                 # L5 纯向量化算子：breadth, microstructure, derivatives, regression(RSRS), trend(LLT/RRG), normalization
│   ├── factors/                   # L4 因子流水线：basket_pipeline, equity_pipeline, liquidity_pipeline, scoring
│   ├── data/                      # 正交数据底座
│   │   ├── calendar.py            # 交易所日历、UTC 收盘时间轴对齐与 30s TTL / 休市秒开策略
│   │   ├── continuity.py          # ★ 零断层数据连续性引擎（T+1估值价格比缩放、窗口边界缝合、920去重、宽度经验贝叶斯收缩）
│   │   ├── sqlite_store.py        # ★ 非破坏性 SQLite WAL 存储（ON CONFLICT COALESCE + 保真度单调锁 + T-1涨停名录）
│   │   ├── provider.py            # 统一因果面板提供器 MarketDataProvider（含 effective_as_of_ts 午夜封顶与动态篮子合成）
│   │   └── sources/
│   │       ├── live_source.py             # 多源并发实盘同步门面（精确解析除权除息与拆股因子）
│   │       ├── live_calendar_policy.py    # 股指/商品主力换月日历与自适应增量窗口计算
│   │       ├── live_breadth_backfill.py   # 全 A ~5,200 股实时截面与 850 日历史宽度/帕累托全分层回填
│   │       ├── live_margin_sync.py        # 分层日度宽度与 RPTA_RZRQ_LSHJ T+1 因果两融同步
│   │       ├── live_macro_sector_sync.py  # 宽基 ETF 流通份额、TMT 4×16 行业宽度与国债/离岸/原价 A+H 溢价同步
│   │       ├── live_derivatives_sync.py   # 中金所期指/期权同源锁定、上交所 4 到期月 ETF 期权与商品期货同步
│   │       ├── live_options_backfill.py   # 含连续分红率 q 的 Black-Scholes 隐波反解与历史曲面回填
│   │       └── demo_source.py             # 物理隔离的极端行情离线压力测试生成器
│   ├── modules/                   # L3 模块 1–5 独立量化评估器 (broad_market, smart_money, tech_offense, dividend_defense, barbell)
│   ├── catalog/                   # L3 51 项中英双语指标原理、公式与实战防坑百科引擎 (entries_m1 .. entries_m5_m6)
│   ├── engine/                    # L2 应用门面 CockpitService (service.py) 与全局编排器 DashboardEngine (runner.py)
│   ├── i18n.py                    # L2 后端中英双语本地化派生器
│   └── web/                       # L1 Web 服务与零依赖 ES Module 前端
│       ├── app.py                 # Starlette ASGI REST API (/api/v1/* 与 /guide)
│       └── static/
│           ├── index.html & guide.html
│           ├── styles.css & styles_charts.css
│           └── js/
│               ├── dom.js, lang.js, i18n.js, guide_i18n.js, axis_scale.js
│               ├── chart_engine.js & chart_modal.js  # 两阶段 60fps SVG 交互内核与全屏模态放大容器
│               ├── hero_panel.js & main.js & guide.js
│               └── charts/
│                   ├── turnover_chart.js       # 主图 1 & 2：全A成交均量图 · 科技(TMT)成交占比走廊图
│                   ├── concentration_chart.js  # 主图 3 & 4：全A帕累托 100% 全分层图 · 市值阶梯与双创北证去向图
│                   ├── rrg_chart.js            # 主图 5：7赛道 2D JdK RRG 相对旋转轨迹与 20D 夏普图
│                   ├── scissors_chart.js       # 主图 6：科技-红利 20D/60D/纯A股 多周期超额剪刀差图
│                   ├── indicator_chart.js      # 底部 39 张正交多曲线细分指标卡渲染器
│                   └── curve_readout.js        # 指标卡底部五列逐线读数明细表
└── tests/                         # 全链路单元、契约与 Node ESM 交互测试（覆盖率 > 91%）
```

</details>

---

## 5. 六大量化模块与主从图拓扑

系统共管理 **56 项目录条目**（**49 项核心指标**［其中 5 项升维合并至顶部 6 张主大图，底部渲染 44 张零重复细分卡，并支持 **`L1 每日必看 / L1+L2 全部`** 渐进学习切换］+ **5 条红利清单规则** + **2 套动态板块/个股合成流水线**）：

| 模块 | 编号范围 | 顶部全景主图 / 底部正交矩阵分布 | 核心监测维度 |
| :--- | :--- | :--- | :--- |
| **1. 大盘总量与微观宽度** | `M1.01 – M1.15` | **3 张顶部主图**（全A量能均量 · 帕累托 `5%/10%/10%-50%/50%` 全分层 · 市值阶梯去向）+ **13 张细分卡** | 全A `ERP` 与 **上证指数 `PE_TTM` 及3年分位**、剔一字板 `Log-TRIN`、`MA20/60/200` 宽度、归一化 `McClellan` 与 `Zweig` 冲力、`60D/250D` 净新高、总流通市值换手与 `Amihud` 冲击、100% 帕累托成交分层与 `40D` 相关性、两融流量/宽基 ETF 真实份额流/涨停炸板率、华泰牛熊比、`T+1` 融资占比、万亿成交额、**A股五宽基风格光谱 (`M1.13`)**、**银行间 `DR007` vs 央行政策利率锚（含2026-11换锚1.25%隔夜）& `1Y AAA` 同业存单 (`M1.14`)**、**央行公开市场（质押式逆回购/买断式逆回购/MLF）双向红绿净投放柱图 (`M1.15`)** |
| **2. 期权与期货聪明钱** | `M2.09 – M2.20` | **12 张细分卡**（3 期指核心 + 4 期权曲面 + 5 跨资产与离岸宏观） | `IH/IF/IC/IM` 分红修正年化基差、远近月斜率 `pp`、`OI×价格×基差` 共振合并前 20 席位净空比、`沪深300 IO` 与 `中证1000 MO` 隐波/PCR/25D 偏度、波动率溢价 `VRP`、大小盘隐波剪刀差 `MO - IO`、股债双杀护栏、离岸 `A50/恒科/CNH`、中美 `10Y` 利差、**铜金比 (`CU/AU`) & 南华工业品 (`NHCI`) & `M1-M2` 剪刀差宏观时钟 (`M2.19`)**、**离岸人民币香港同业拆息 `CNH HIBOR` (O/N, 1W, 3M) (`M2.20`)** |
| **3. 双层泛科技与 7 赛道进攻** | `M3.17 – M3.25` | **2 张顶部主图**（TMT 成交占比 `38.5%` 走廊 · 7 赛道 `JdK RRG` 四象限旋转）+ **7 张细分卡** | 官方宽基合成基准（`000993/000994/399808/513180`）× 7 大零重叠硬科技赛道（算力/国产替代/半导体/AI软件/机器人智驾/新能源/港股恒科）：TMT 占比走廊、TMT 与赛道内部 `MA20/60` 宽度、`泛科技/纯A科技/港股恒科` 三轨超额 `RS` 与 `BIAS`、符号安全右偏 `RSRS` 与 `LLT`、`科创50 (588000)` 期权 25D 偏度、因果对齐 `SOXX + QQQ + 工业硅 SI`、`20D VPC` 量价相关与赛道离散度、60 股科技融资拥挤背离 |
| **4. 中证红利全收益防守** | `M4.24 – M4.31` + `R1–R5` | **8 张细分卡** + **5 条显式进退清单面板** | `H00922/000922` 实现股息率减 `10Y/30Y` 国债双利差、红利成交占比、`20D` 波动率飙升与 `RSI(14)` 顶背离、16 稳健股 vs 16 周期股内部宽度分化、`JM/J/SC` 煤油商品期货破位排雷、20 对 A+H 原价溢价指数（`HSAHP`）、分红日历季节窗口、全收益 `250D` 黄金坑回撤与 `60D` 国债 Beta |
| **5. 科技-红利剪刀差与总控** | `M5.31 – M5.35` | **1 张顶部主图**（`20D/60D/纯A科技` 超额收益剪刀差）+ **4 张细分卡** | 多周期科技-红利超额剪刀差、`TMT/红利` 成交拥挤度比值、`IM/IH + 30Y国债` 三因子罗盘、五态客观总控状态与触发计数引擎、1:1 等资金欧拉协方差风险贡献占比 |
| **6. 动态主题板块与自选个股** | `M6.A – M6.B` | **底部动态合成面板**（支持 Web / CLI 零代码增删） | 任意自定义成分股篮子实时合成（自动接入宽度、拥挤度、`RRG` 与 `RSRS`），以及自选个股 **「大盘 × 所属赛道 × 个股」三级共振诊断** 与前复权人民币口径 Wilder `2×ATR(14)` 波动率参考位 |

---

## 6. 快速开始与命令行手册

### 1. 启动本地实盘交互驾驶舱
```bash
.venv/bin/stock_monitor serve --host 127.0.0.1 --port 8050
```
- **实盘主驾驶舱**：浏览器访问 **http://127.0.0.1:8050**（支持 **`中文 | EN`** 实时切换、`7天 ~ 三年` 观察窗口联动、历史交易日回溯复盘、多曲线自由开关、2D 单线就近吸附提示以及 **`⛶ 放大 / ⤢ 全屏 (F)`**）。
- **双语公式与实战百科**：访问 **http://127.0.0.1:8050/guide**（或点击任意卡片右上角 **`指标原理 ↗`** 定向跳转），查阅全部 56 项指标与主图面板的精确数学公式、数据源、信号阈值与常见陷阱。

### 2. 实盘数据同步、历史全市场宽度回填与终端巡检
```bash
# 触发全量多源实盘行情同步并更新最新快照
.venv/bin/stock_monitor sync

# （可选）一次性回填全 A ~5,200 只活跃股票近 3.5 年历史宽度与 100% 帕累托成交分层（约 75 秒）
.venv/bin/stock_monitor backfill-breadth

# 在终端打印最新客观市场状态判定、四维评分与规则触发摘要
.venv/bin/stock_monitor status --scenario live
```

### 3. 零代码动态扩展自定义板块与观察个股
可直接在 Web 页面底部表单一键添加/移除，或通过 CLI 管理（持久化于 SQLite `universe_overrides`，零代码改动自动接入全部算子流水线）：
```bash
# 动态合成自定义主题板块（自动计算成分股合成净值、内部宽度、拥挤度、RSRS 并汇入 RRG 旋转图）
.venv/bin/stock_monitor universe add-sector \
  --symbol SECTOR:ROBOTICS \
  --name "人形机器人" \
  --members "002050.SZ,603728.SH"

# 动态添加自选观察个股（独立输出大盘×赛道×个股三级共振与 2×ATR 波动参考位）
.venv/bin/stock_monitor universe add-stock \
  --symbol 603019.SH \
  --name "中科曙光" \
  --parent-sector SECTOR:COMPUTING

# 查看当前完整资产池
.venv/bin/stock_monitor universe list
```

### 4. 运行测试套件与架构/覆盖率门禁（`>= 85%`）
```bash
.venv/bin/pytest -v
.venv/bin/python scripts/check_coverage.py
```

> **进阶阅读**：跨市场 UTC 收盘时间轴因果对齐证明、无跳空主力合约换月算子与完整架构约束请参阅 [docs/architecture.md](docs/architecture.md)。
