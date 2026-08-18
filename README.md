# A股数据助手 · Streamlit Cloud 手机版

这是一个面向手机浏览器的 Streamlit Cloud 部署包。

## 能做什么

- 腾讯实时行情 / 指数 / ETF
- 我的条件选股池
- 行业分布与强度
- 同花顺热点 / 题材归因
- 研报 / 一致预期
- 个股与板块资金流
- 龙虎榜 / 解禁 / 融资融券 / 大宗交易
- 新闻 / 公告
- 涨停 / 炸板 / 跌停 / 打板情绪
- ETF 期权 / Greeks / IV
- 互动易 / 热榜 / 人气榜
- PE / PEG / 估值
- 多个备用数据源

## Cloud 版为什么没有 mootdx / 通达信按钮

原始 a-stock-data Skill 的 mootdx 能力走 TCP 7709。
这个部署包专门面向 Streamlit Community Cloud，因此界面默认隐藏这部分，
优先保留腾讯、同花顺、巨潮、新浪、财联社、东方财富等 HTTP 能力。

## 部署

请看：

`DEPLOY_STEPS.md`

## 开源来源与许可证

本项目包含从 `simonlin1212/a-stock-data` 的 `SKILL.md` 中适配的代码。

原始项目：
https://github.com/simonlin1212/a-stock-data

原作者：
Simon Lin

原始许可证：
Apache License 2.0

本仓库保留：

- `LICENSE`
- `NOTICE.md`
- 原始 `SKILL.md`

`skill_runtime.py` 为适配 Streamlit 界面而修改的衍生代码。

## 免责声明

本项目仅作为数据查询与研究工具，不构成任何投资建议。
第三方数据接口的可用性、准确性和使用条款由各数据提供方决定。
