from __future__ import annotations

import inspect
import json
import re
import time
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

import skill_runtime as sk

try:
    import baostock as bs
except Exception:
    bs = None


st.set_page_config(
    page_title="A股数据助手 · Cloud",
    page_icon="📈",
    layout="wide",
)

st.markdown(
    """
    <style>
      .block-container {padding-top: 1rem;}
      @media (max-width: 768px) {
        .block-container {padding-left: .55rem; padding-right: .55rem;}
        div[data-testid="stMetric"] {padding: .25rem;}
      }
    </style>
    """,
    unsafe_allow_html=True,
)


APP_DIR = Path(__file__).parent
DATA_DIR = APP_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)
SNAPSHOT_FILE = DATA_DIR / "pool_snapshots.csv"


def parse_codes(text: str) -> list[str]:
    codes = re.findall(r"(?<!\d)(\d{6})(?!\d)", text or "")
    result, seen = [], set()
    for code in codes:
        if code not in seen:
            seen.add(code)
            result.append(code)
    return result


def scalar(v):
    return v is None or isinstance(v, (str, int, float, bool, np.number))


def flatten_for_df(records):
    """让嵌套对象也能先显示为表格。"""
    out = []
    for row in records:
        if isinstance(row, dict):
            r = {}
            for k, v in row.items():
                if scalar(v):
                    r[k] = v
                else:
                    try:
                        r[k] = json.dumps(v, ensure_ascii=False)
                    except Exception:
                        r[k] = str(v)
            out.append(r)
        else:
            out.append({"value": row})
    return out


def render_result(result, key="result"):
    if result is None:
        st.info("接口返回 None。")
        return

    if isinstance(result, pd.DataFrame):
        st.caption(f"{len(result)} 行 × {len(result.columns)} 列")
        st.dataframe(result, use_container_width=True, hide_index=True)
        if not result.empty:
            csv = result.to_csv(index=False, encoding="utf-8-sig").encode("utf-8-sig")
            st.download_button("下载 CSV", csv, f"{key}.csv", "text/csv", key=f"dl_{key}")
        return

    if isinstance(result, list):
        if not result:
            st.info("接口返回空列表。")
            return
        if all(isinstance(x, dict) for x in result):
            df = pd.DataFrame(flatten_for_df(result))
            st.caption(f"{len(df)} 条")
            st.dataframe(df, use_container_width=True, hide_index=True)
            csv = df.to_csv(index=False, encoding="utf-8-sig").encode("utf-8-sig")
            st.download_button("下载 CSV", csv, f"{key}.csv", "text/csv", key=f"dl_{key}")
        else:
            st.write(result)
        return

    if isinstance(result, dict):
        simple = {k: v for k, v in result.items() if scalar(v)}
        nested = {k: v for k, v in result.items() if not scalar(v)}

        if simple:
            st.json(simple, expanded=False)

        for k, v in nested.items():
            with st.expander(str(k), expanded=True):
                render_result(v, key=f"{key}_{k}")
        if not simple and not nested:
            st.info("接口返回空字典。")
        return

    st.write(result)


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def industry_map():
    if bs is None:
        return pd.DataFrame(columns=["代码", "行业"])
    lg = bs.login()
    if lg.error_code != "0":
        return pd.DataFrame(columns=["代码", "行业"])
    rows = []
    try:
        rs = bs.query_stock_industry()
        while rs.error_code == "0" and rs.next():
            rows.append(rs.get_row_data())
        df = pd.DataFrame(rows, columns=rs.fields)
    finally:
        bs.logout()

    if df.empty or "code" not in df.columns:
        return pd.DataFrame(columns=["代码", "行业"])

    df["代码"] = df["code"].astype(str).str.split(".").str[-1].str.zfill(6)
    df["行业"] = df["industry"].replace("", np.nan).fillna("未分类")
    return df[["代码", "行业"]].drop_duplicates("代码")


@st.cache_data(ttl=20, show_spinner=False)
def cached_tencent_quotes(codes_tuple):
    return sk.tencent_quote(list(codes_tuple))


def quotes_to_df(codes):
    q = cached_tencent_quotes(tuple(codes))
    rows = []
    for code in codes:
        x = q.get(code)
        if not x:
            continue
        row = {"代码": code, **x}
        rows.append(row)
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows)
    rename = {
        "name": "名称",
        "price": "最新价",
        "last_close": "昨收",
        "open": "今开",
        "change_amt": "涨跌额",
        "change_pct": "涨跌幅",
        "high": "最高",
        "low": "最低",
        "amount_wan": "成交额(万)",
        "turnover_pct": "换手率",
        "pe_ttm": "PE_TTM",
        "amplitude_pct": "振幅",
        "float_mcap_yi": "流通市值(亿)",
        "mcap_yi": "总市值(亿)",
        "pb": "PB",
        "limit_up": "涨停价",
        "limit_down": "跌停价",
        "vol_ratio": "量比",
        "pe_static": "静态PE",
        "is_stale": "疑似僵尸报价",
        "stale_reason": "僵尸原因",
    }
    return df.rename(columns=rename)


def save_pool_snapshot(stats: pd.DataFrame):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    out = stats.copy()
    out.insert(0, "时间", now)
    if SNAPSHOT_FILE.exists():
        old = pd.read_csv(SNAPSHOT_FILE)
        out = pd.concat([old, out], ignore_index=True)
    out.to_csv(SNAPSHOT_FILE, index=False, encoding="utf-8-sig")
    return now


def endpoint(source, func, fields=None, note="", risk=""):
    return {
        "source": source,
        "func": func,
        "fields": fields or [],
        "note": note,
        "risk": risk,
    }


# field: (name, label, type, default/options, help)
LAYERS = {
    "1 行情层": {
        "腾讯实时行情（批量）": endpoint("腾讯", "tencent_quote", [
            ("codes", "股票/指数/ETF代码（逗号或换行）", "codes", "", ""),
        ], "价格、涨跌、PE/PB、市值、换手率、量比、涨跌停价。"),
        "通达信 K线": endpoint("mootdx/通达信", "tdx_bars", [
            ("code", "代码", "text", "600519", ""),
            ("frequency", "周期", "select", {
                "日线": 9, "1分钟": 8, "5分钟": 0, "15分钟": 1, "30分钟": 2, "60分钟": 3,
            }, ""),
            ("offset", "根数", "int", 50, ""),
        ], risk="Streamlit Cloud/海外网络可能无法访问 TCP 7709。"),
        "通达信五档盘口": endpoint("mootdx/通达信", "tdx_quotes", [
            ("codes", "代码", "codes", "600519,000858", ""),
        ], risk="Streamlit Cloud/海外网络可能无法访问 TCP 7709。"),
        "通达信逐笔成交": endpoint("mootdx/通达信", "tdx_transaction", [
            ("code", "代码", "text", "600519", ""),
            ("trade_date", "日期 YYYYMMDD（可留空）", "text", "", ""),
        ], risk="非交易时间可能为空；Cloud/海外 TCP 可能不可达。"),
        "百度K线+MA": endpoint("百度股市通", "baidu_kline_with_ma", [
            ("code", "代码", "text", "600519", ""),
            ("start_time", "起始时间（可留空）", "text", "", ""),
        ]),
    },

    "2 研报层": {
        "东财个股研报": endpoint("东方财富 reportapi", "eastmoney_reports", [
            ("code", "代码", "text", "600519", ""),
            ("max_pages", "最多页数", "int", 2, ""),
        ], risk="东财接口有风控，避免高频/并发。"),
        "东财行业研报": endpoint("东方财富 reportapi", "eastmoney_industry_reports", [
            ("industry_code", "行业代码；* = 全行业", "text", "*", ""),
            ("max_pages", "最多页数", "int", 1, ""),
            ("begin", "开始日期 YYYY-MM-DD（可留空）", "text", "", ""),
        ], risk="东财接口有风控。"),
        "同花顺一致预期EPS": endpoint("同花顺", "ths_eps_forecast", [
            ("code", "代码", "text", "600519", ""),
        ]),
        "iwencai 语义搜研报": endpoint("iwencai", "iwencai_search", [
            ("query", "查询", "text", "人形机器人 产业链 2026", ""),
            ("channel", "频道", "select", ["report"], ""),
            ("size", "条数", "int", 30, ""),
        ], note="需要在侧栏填 IWENCAI_API_KEY。"),
        "iwencai NL查询": endpoint("iwencai", "iwencai_query", [
            ("query", "查询", "text", "人形机器人 研报", ""),
            ("page", "页码", "int", 1, ""),
            ("limit", "条数", "int", 30, ""),
        ], note="需要 IWENCAI_API_KEY。"),
    },

    "3 信号层": {
        "同花顺热点/题材归因": endpoint("同花顺", "ths_hot_reason", [
            ("date", "日期 YYYY-MM-DD；留空=最近", "text", "", ""),
        ]),
        "北向分钟流向": endpoint("同花顺", "hsgt_realtime"),
        "个股所属行业/概念/地域": endpoint("东方财富 slist", "eastmoney_concept_blocks", [
            ("code", "代码", "text", "600519", ""),
        ], risk="东财接口有风控。"),
        "个股分钟资金流": endpoint("东方财富 push2", "eastmoney_fund_flow_minute", [
            ("code", "代码", "text", "600519", ""),
        ], risk="你当前网络曾遇到 push2 断连；这里只做手动调用。"),
        "个股龙虎榜+席位": endpoint("东方财富 datacenter", "dragon_tiger_board", [
            ("code", "代码", "text", "002475", ""),
            ("trade_date", "交易日 YYYY-MM-DD", "date", date.today(), ""),
            ("look_back", "回看天数", "int", 30, ""),
        ], risk="东财接口限流。"),
        "限售解禁": endpoint("东方财富 datacenter", "lockup_expiry", [
            ("code", "代码", "text", "600519", ""),
            ("trade_date", "基准日期", "date", date.today(), ""),
            ("forward_days", "向前看天数", "int", 90, ""),
        ]),
        "行业板块涨跌排名": endpoint("东方财富", "industry_comparison", [
            ("top_n", "显示数量", "int", 20, ""),
        ], risk="使用东财接口，手动刷新。"),
        "板块资金流": endpoint("东方财富", "board_fund_flow", [
            ("board_type", "板块类型", "select", {"行业": "industry", "概念": "concept", "地域": "region"}, ""),
            ("period", "周期", "select", {"今日": "today", "5日": "5d", "10日": "10d"}, ""),
            ("top_n", "数量", "int", 20, ""),
        ], risk="使用 push2；请低频手动调用。"),
        "全市场龙虎榜": endpoint("东方财富 datacenter", "daily_dragon_tiger", [
            ("trade_date", "日期；留空=最近", "text", "", ""),
            ("min_net_buy", "最低净买额（万元，可留空）", "float_optional", "", ""),
        ]),
    },

    "4 资金/筹码层": {
        "融资融券": endpoint("东方财富 datacenter", "margin_trading", [
            ("code", "代码", "text", "600519", ""),
            ("page_size", "条数", "int", 30, ""),
        ]),
        "大宗交易": endpoint("东方财富 datacenter", "block_trade", [
            ("code", "代码", "text", "600519", ""),
            ("page_size", "条数", "int", 20, ""),
        ]),
        "股东户数变化": endpoint("东方财富 datacenter", "holder_num_change", [
            ("code", "代码", "text", "600519", ""),
            ("page_size", "条数", "int", 10, ""),
        ]),
        "分红送转": endpoint("东方财富 datacenter", "dividend_history", [
            ("code", "代码", "text", "600519", ""),
            ("page_size", "条数", "int", 20, ""),
        ]),
        "个股资金流120日": endpoint("东方财富 push2his", "stock_fund_flow_120d", [
            ("code", "代码", "text", "600519", ""),
        ], risk="push2his 可能被风控；可在“备用源”页用新浪日度资金流。"),
    },

    "5 新闻层": {
        "东财个股新闻": endpoint("东方财富", "eastmoney_stock_news", [
            ("code", "代码", "text", "600519", ""),
            ("page_size", "条数", "int", 20, ""),
        ]),
        "财联社7×24快讯": endpoint("财联社", "cls_telegraph", [
            ("page_size", "条数", "int", 50, ""),
        ]),
        "东财全球资讯": endpoint("东方财富", "eastmoney_global_news", [
            ("page_size", "条数", "int", 50, ""),
        ]),
    },

    "6 基础/F10/财报": {
        "通达信财务快照": endpoint("mootdx/通达信", "tdx_finance", [
            ("code", "代码", "text", "600519", ""),
        ], risk="Cloud/海外 TCP 可能不可达。"),
        "通达信F10": endpoint("mootdx/通达信", "tdx_f10", [
            ("code", "代码", "text", "600519", ""),
            ("name", "栏目", "select", [
                "最新提示", "公司概况", "财务分析", "股东研究", "股本结构",
                "资本运作", "业内点评", "行业分析", "公司大事"
            ], ""),
        ], risk="Cloud/海外 TCP 可能不可达。"),
        "东财个股基本面": endpoint("东方财富 push2", "eastmoney_stock_info", [
            ("code", "代码", "text", "600519", ""),
        ], risk="push2 可能断连。"),
        "新浪财报三表": endpoint("新浪", "sina_financial_report", [
            ("code", "代码", "text", "600519", ""),
            ("report_type", "报表", "select", {"利润表": "lrb", "资产负债表": "fzb", "现金流量表": "llb"}, ""),
            ("num", "期数", "int", 8, ""),
        ]),
    },

    "7 公告层": {
        "巨潮公告": endpoint("巨潮资讯", "cninfo_announcements", [
            ("code", "代码", "text", "600519", ""),
            ("page_size", "条数", "int", 30, ""),
        ]),
        "通达信最新公告摘要": endpoint("mootdx/通达信", "tdx_f10", [
            ("code", "代码", "text", "600519", ""),
            ("name", "栏目", "fixed", "最新提示", ""),
        ], risk="Cloud/海外 TCP 可能不可达。"),
    },

    "8 打板/异动层": {
        "涨停池": endpoint("东方财富 push2ex", "em_zt_pool", [
            ("date", "日期 YYYYMMDD", "text", date.today().strftime("%Y%m%d"), ""),
        ]),
        "炸板池": endpoint("东方财富 push2ex", "em_zb_pool", [
            ("date", "日期 YYYYMMDD", "text", date.today().strftime("%Y%m%d"), ""),
        ]),
        "跌停池": endpoint("东方财富 push2ex", "em_dt_pool", [
            ("date", "日期 YYYYMMDD", "text", date.today().strftime("%Y%m%d"), ""),
        ]),
        "昨日涨停池": endpoint("东方财富 push2ex", "em_yzt_pool", [
            ("date", "日期 YYYYMMDD", "text", date.today().strftime("%Y%m%d"), ""),
        ]),
        "同花顺涨停揭秘": endpoint("同花顺", "ths_limit_up_pool", [
            ("date", "日期 YYYYMMDD", "text", date.today().strftime("%Y%m%d"), ""),
        ]),
        "打板情绪速算": endpoint("东方财富", "limit_up_sentiment", [
            ("date", "日期 YYYYMMDD", "text", date.today().strftime("%Y%m%d"), ""),
        ]),
        "重点监控池": endpoint("东方财富静态配置", "em_stock_monitor", [
            ("only_active", "仅当前生效", "bool", True, ""),
        ]),
        "日内严重异常波动": endpoint("东方财富", "em_price_anomaly", [
            ("page_size", "条数", "int", 200, ""),
            ("page_no", "页码", "int", 1, ""),
        ]),
        "异动次数聚合": endpoint("东方财富", "em_price_anomaly_count", [
            ("page_size", "条数", "int", 50, ""),
            ("page_no", "页码", "int", 1, ""),
            ("sort_key", "排序字段（可留空）", "text", "", ""),
            ("sort_dir", "排序方向（可留空）", "text", "", ""),
        ]),
    },

    "9 ETF期权层": {
        "期权合约清单": endpoint("新浪", "sina_option_codes", [
            ("underlying", "标的ETF代码", "text", "510050", ""),
            ("call", "认购(True)/认沽(False)", "bool", True, ""),
        ]),
        "期权T型报价": endpoint("新浪", "sina_option_tquote", [
            ("code", "期权合约代码", "text", "", ""),
        ]),
        "期权Greeks+IV": endpoint("新浪", "sina_option_greeks", [
            ("code", "期权合约代码", "text", "", ""),
        ]),
    },

    "10 舆情互动层": {
        "互动易问答": endpoint("巨潮资讯", "cninfo_irm", [
            ("code", "代码", "text", "600519", ""),
            ("page_size", "条数", "int", 30, ""),
            ("page_num", "页码", "int", 1, ""),
        ]),
        "同花顺热榜": endpoint("同花顺", "ths_hot_list", [
            ("period", "周期", "select", {"小时": "hour", "日": "day"}, ""),
        ]),
        "东财人气榜": endpoint("东方财富", "em_hot_rank", [
            ("top", "数量", "int", 50, ""),
        ]),
        "东财概念命中": endpoint("东方财富", "em_hot_concept", [
            ("code", "代码", "text", "600519", ""),
        ]),
    },

    "估值计算": {
        "前向PE": endpoint("本地计算", "forward_pe", [
            ("price", "股价", "float", 100.0, ""),
            ("eps_forecast", "预测EPS", "float", 5.0, ""),
        ]),
        "PE消化时间": endpoint("本地计算", "pe_digestion", [
            ("current_pe", "当前PE", "float", 50.0, ""),
            ("cagr", "利润CAGR（小数，如0.2）", "float", 0.2, ""),
            ("target_pe", "目标PE", "float", 30.0, ""),
        ]),
        "PEG": endpoint("本地计算", "calc_peg", [
            ("pe", "PE", "float", 30.0, ""),
            ("cagr", "利润CAGR（小数，如0.2）", "float", 0.2, ""),
        ]),
        "单票估值全景": endpoint("腾讯+同花顺等", "full_valuation", [
            ("code", "代码", "text", "600519", ""),
        ]),
    },

    "备用源": {
        "龙虎榜官方备胎": endpoint("沪深交易所官方", "dragon_tiger_backup", [
            ("trade_date", "日期 YYYY-MM-DD", "date", date.today(), ""),
        ]),
        "新浪日度资金流备胎": endpoint("新浪", "fund_flow_backup", [
            ("code", "代码", "text", "600519", ""),
            ("days", "天数", "int", 60, ""),
        ]),
        "公告备胎": endpoint("深交所官方/东财沪市", "announcements_backup", [
            ("code", "代码", "text", "000858", ""),
            ("page_size", "条数", "int", 20, ""),
        ]),
    },
}


# ---------------- Streamlit Cloud mode ----------------
# Community Cloud runs in an overseas cloud environment. The original Skill's
# mootdx/TDX functions use TCP 7709 and are not suitable as primary Cloud
# endpoints. Keep the original implementation in skill_runtime.py for
# attribution/local use, but hide these entries from the mobile Cloud UI.
CLOUD_MODE = True

def _cloud_layers():
    filtered = {}
    for layer_name, funcs in LAYERS.items():
        keep = {}
        for display_name, meta in funcs.items():
            source = str(meta.get("source", "")).lower()
            func = str(meta.get("func", "")).lower()
            if "mootdx" in source or "通达信" in source or func.startswith("tdx_"):
                continue
            keep[display_name] = meta
        if keep:
            filtered[layer_name] = keep
    return filtered

CLOUD_LAYERS = _cloud_layers()


def make_field(layer, endpoint_name, spec):
    name, label, typ, default, help_text = spec
    key = f"{layer}_{endpoint_name}_{name}"

    if typ == "text":
        return st.text_input(label, value=str(default), key=key, help=help_text or None)
    if typ == "codes":
        return parse_codes(st.text_area(label, value=str(default), height=90, key=key, help=help_text or None))
    if typ == "int":
        return int(st.number_input(label, value=int(default), step=1, key=key, help=help_text or None))
    if typ == "float":
        return float(st.number_input(label, value=float(default), key=key, help=help_text or None))
    if typ == "float_optional":
        raw = st.text_input(label, value=str(default), key=key, help=help_text or None)
        return None if not raw.strip() else float(raw)
    if typ == "bool":
        return bool(st.checkbox(label, value=bool(default), key=key, help=help_text or None))
    if typ == "date":
        d = st.date_input(label, value=default, key=key, help=help_text or None)
        return d.strftime("%Y-%m-%d")
    if typ == "fixed":
        st.text_input(label, value=str(default), disabled=True, key=key)
        return default
    if typ == "select":
        if isinstance(default, dict):
            labels = list(default.keys())
            chosen = st.selectbox(label, labels, key=key, help=help_text or None)
            return default[chosen]
        else:
            return st.selectbox(label, list(default), key=key, help=help_text or None)
    return default


def call_endpoint(meta, kwargs):
    func = getattr(sk, meta["func"])
    # Empty optional strings are accepted by most SKILL functions. For date/None-sensitive
    # functions, remove a few truly optional empty parameters.
    clean = {}
    for k, v in kwargs.items():
        if v == "" and k in {"date", "trade_date", "begin", "start_time", "sort_key", "sort_dir"}:
            # ths_hot_reason(date=None) wants None; others generally accept empty.
            if meta["func"] in {"ths_hot_reason", "daily_dragon_tiger"}:
                clean[k] = None
            else:
                clean[k] = v
        else:
            clean[k] = v
    return func(**clean)


# ---------------- Sidebar ----------------
st.sidebar.title("📱 A股数据助手")
st.sidebar.caption("Streamlit Cloud 手机版")
page = st.sidebar.radio(
    "页面",
    ["市场总览", "我的选股池", "Skill 全功能", "数据源健康", "使用说明"],
)

st.sidebar.divider()
st.sidebar.caption("iwencai（可选）")
iw_key = st.sidebar.text_input("IWENCAI_API_KEY", type="password")
if iw_key:
    sk.set_iwencai_key(iw_key)


# ---------------- Market overview ----------------
if page == "市场总览":
    st.title("市场总览")
    st.caption("手机 Cloud 版：核心实时行情优先走腾讯；高风险东财接口不做自动轮询。")

    try:
        idx = quotes_to_df(["sh000001", "000300", "399006"])
        labels = {"sh000001": "上证指数", "000300": "沪深300", "399006": "创业板指"}
        cols = st.columns(3)
        for col, (_, row) in zip(cols, idx.iterrows()):
            code = row["代码"]
            col.metric(
                labels.get(code, row.get("名称", code)),
                f'{row.get("最新价", 0):,.2f}',
                f'{row.get("涨跌幅", 0):+.2f}%',
            )
    except Exception as e:
        st.error(f"腾讯指数行情获取失败：{e}")

    st.subheader("今日题材热点")
    if st.button("读取同花顺热点", type="primary"):
        try:
            with st.spinner("读取中……"):
                hot = sk.ths_hot_reason()
            render_result(hot, "ths_hot_reason")
            if isinstance(hot, pd.DataFrame) and not hot.empty:
                # Try to infer reason/tag columns, then count text tokens roughly.
                reason_cols = [c for c in hot.columns if any(k in str(c).lower() for k in ["reason", "tag", "题材", "原因"])]
                if reason_cols:
                    texts = hot[reason_cols].astype(str).agg(" ".join, axis=1).tolist()
                    tags = []
                    for txt in texts:
                        tags += [x.strip() for x in re.split(r"[,，;；|/、\s]+", txt) if len(x.strip()) >= 2]
                    if tags:
                        cnt = pd.Series(tags).value_counts().head(20).rename_axis("题材").reset_index(name="出现次数")
                        st.markdown("**题材词频 Top 20（自动拆词，仅作辅助）**")
                        st.dataframe(cnt, use_container_width=True, hide_index=True)
        except Exception as e:
            st.error(f"同花顺热点获取失败：{e}")

    st.subheader("行业/板块资金")
    st.caption("这部分来自东财 push2，之前你的网络出现过 RemoteDisconnected，所以只手动调用，不自动刷新。")
    if st.button("读取行业资金流（今日 Top 20）"):
        try:
            render_result(sk.board_fund_flow("industry", "today", 20), "board_flow")
        except Exception as e:
            st.error(f"板块资金接口失败：{e}")
            st.info("可以到「备用源」使用新浪日度个股资金流；行业板块资金没有完全等价的独立备胎。")


# ---------------- Pool ----------------
elif page == "我的选股池":
    st.title("我的条件选股池")
    st.caption("把通达信/同花顺条件选股结果直接粘贴进来；实时行情走腾讯。")

    text = st.text_area("股票名单", height=180, placeholder="300024 机器人\n600519 贵州茅台\n...")
    codes = parse_codes(text)
    st.caption(f"识别到 {len(codes)} 只")

    if st.button("读取实时行情并分析", type="primary", disabled=not bool(codes)):
        try:
            with st.spinner("读取腾讯实时行情……"):
                df = quotes_to_df(codes)
        except Exception as e:
            st.error(f"腾讯实时行情失败：{e}")
            st.stop()

        if df.empty:
            st.warning("没有返回有效行情。")
            st.stop()

        try:
            imap = industry_map()
            df = df.merge(imap, on="代码", how="left")
            df["行业"] = df["行业"].fillna("未分类")
        except Exception:
            df["行业"] = "未分类"

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("股票数", len(df))
        c2.metric("上涨", int((df["涨跌幅"] > 0).sum()))
        c3.metric("下跌", int((df["涨跌幅"] < 0).sum()))
        c4.metric("中位涨幅", f'{df["涨跌幅"].median():+.2f}%')

        stats = (
            df.groupby("行业", dropna=False)
              .agg(
                  股票数=("代码", "count"),
                  平均涨跌幅=("涨跌幅", "mean"),
                  中位涨跌幅=("涨跌幅", "median"),
                  上涨家数=("涨跌幅", lambda s: int((s > 0).sum())),
                  下跌家数=("涨跌幅", lambda s: int((s < 0).sum())),
                  成交额万=("成交额(万)", "sum"),
              )
              .reset_index()
        )
        stats["占比"] = stats["股票数"] / len(df)
        stats["上涨占比"] = stats["上涨家数"] / stats["股票数"]
        stats = stats.sort_values(["股票数", "平均涨跌幅"], ascending=False)

        st.subheader("行业分布 / 强度")
        st.dataframe(
            stats.style.format({
                "占比": "{:.1%}",
                "平均涨跌幅": "{:+.2f}%",
                "中位涨跌幅": "{:+.2f}%",
                "上涨占比": "{:.1%}",
                "成交额万": "{:,.0f}",
            }),
            use_container_width=True,
            hide_index=True,
        )

        st.subheader("个股")
        show_cols = [
            "代码", "名称", "行业", "最新价", "涨跌幅", "换手率", "量比",
            "PE_TTM", "PB", "总市值(亿)", "成交额(万)", "涨停价", "跌停价",
            "疑似僵尸报价", "僵尸原因",
        ]
        show_cols = [c for c in show_cols if c in df.columns]
        st.dataframe(
            df[show_cols].sort_values("涨跌幅", ascending=False).style.format({
                "涨跌幅": "{:+.2f}%",
                "换手率": "{:.2f}%",
                "总市值(亿)": "{:,.2f}",
                "成交额(万)": "{:,.0f}",
            }),
            use_container_width=True,
            hide_index=True,
        )

        if st.button("保存这次行业快照"):
            ts = save_pool_snapshot(stats)
            st.success(f"已保存 {ts}")

    st.divider()
    st.subheader("历史快照")
    st.caption("注意：Community Cloud 本地磁盘不是长期数据库，应用重启后快照可能丢失。")
    if SNAPSHOT_FILE.exists():
        hist = pd.read_csv(SNAPSHOT_FILE)
        st.dataframe(hist.tail(300), use_container_width=True, hide_index=True)
    else:
        st.info("还没有保存过快照。")


# ---------------- Full skill ----------------
elif page == "Skill 全功能":
    st.title("Skill 全功能")
    st.caption("Cloud 手机版：HTTP 数据能力可点击查询；mootdx/通达信 TCP 功能已隐藏。东财类接口均为手动调用，避免高频风控。")

    layer = st.selectbox("数据层", list(CLOUD_LAYERS.keys()))
    endpoint_name = st.selectbox("功能", list(CLOUD_LAYERS[layer].keys()))
    meta = CLOUD_LAYERS[layer][endpoint_name]

    c1, c2 = st.columns(2)
    c1.info(f"数据源：{meta['source']}")
    c2.code(meta["func"], language=None)

    if meta.get("note"):
        st.info(meta["note"])
    if meta.get("risk"):
        st.warning(meta["risk"])

    kwargs = {}
    for spec in meta["fields"]:
        kwargs[spec[0]] = make_field(layer, endpoint_name, spec)

    if st.button("运行", type="primary", key=f"run_{layer}_{endpoint_name}"):
        if meta["func"].startswith("iwencai") and not sk.IWENCAI_KEY:
            st.error("请先在左侧填写 IWENCAI_API_KEY。")
        else:
            start = time.time()
            try:
                with st.spinner(f"正在调用 {meta['source']}……"):
                    result = call_endpoint(meta, kwargs)
                st.success(f"完成，用时 {time.time() - start:.2f} 秒")
                render_result(result, f"{layer}_{endpoint_name}")
            except Exception as e:
                st.error(f"{type(e).__name__}: {e}")
                if "eastmoney" in str(meta["source"]).lower() or "东方财富" in meta["source"]:
                    st.caption("东财接口可能出现风控/连接重置；不要连续点击，必要时换备用源。")
                if "mootdx" in meta["source"].lower():
                    st.caption("如果是 Streamlit Cloud/海外服务器，TCP 7709 可能不可达；本地国内网络更适合 mootdx。")


# ---------------- Health ----------------
elif page == "数据源健康":
    st.title("数据源健康检查")
    st.caption("按需测试，不会后台持续请求。")

    tests = {
        "腾讯实时行情": lambda: sk.tencent_quote(["600519"]),
        "同花顺热点": lambda: sk.ths_hot_reason(),
        "财联社快讯": lambda: sk.cls_telegraph(5),
        "新浪财报": lambda: sk.sina_financial_report("600519", "lrb", 1),
        "东财行业排名": lambda: sk.industry_comparison(3),
        "东财板块资金": lambda: sk.board_fund_flow("industry", "today", 3),
    }

    if st.button("开始健康检查", type="primary"):
        rows = []
        for name, fn in tests.items():
            t0 = time.time()
            try:
                result = fn()
                ok = result is not None
                if isinstance(result, pd.DataFrame):
                    ok = not result.empty
                elif isinstance(result, (list, dict)):
                    ok = len(result) > 0
                rows.append({
                    "数据源": name,
                    "状态": "✅ 正常" if ok else "⚠️ 空数据",
                    "耗时秒": round(time.time() - t0, 2),
                    "错误": "",
                })
            except Exception as e:
                rows.append({
                    "数据源": name,
                    "状态": "❌ 失败",
                    "耗时秒": round(time.time() - t0, 2),
                    "错误": str(e)[:240],
                })
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)


# ---------------- Help ----------------
else:
    st.title("使用说明")
    st.markdown(
        """
### Cloud 手机版的定位

这个版本用于部署到 Streamlit Community Cloud，让手机浏览器直接查询 A 股数据。

- **市场总览/选股池**：腾讯实时行情；
- **Skill 全功能**：保留适合 Cloud 的 HTTP 数据能力；
- **mootdx/通达信 TCP 7709**：Cloud 版隐藏，本地版仍可使用；
- **东方财富**：手动触发，避免自动高频请求；
- **iwencai**：如需使用，填写 API Key；
- **本地快照**：Community Cloud 重启后可能丢失，不作为长期存储。

原始工具包的完整 `SKILL.md` 和归属说明随仓库保留。


- **首页/选股池**：只放高频、稳定、真正需要盘中看的内容；
- **Skill 全功能**：把 SKILL.md 的行情、研报、信号、资金、新闻、F10、公告、打板、期权、舆情、估值、备用源全部做成按需调用；
- **东财接口**：全部手动触发，避免 Streamlit 自动刷新导致 IP 风控；
- **mootdx**：本地国内网络优先；Cloud/海外 TCP 7709 可能不可达；
- **iwencai**：唯一需要 API Key 的数据源。

### 本地启动

```powershell
python -m pip install -r requirements.txt
streamlit run app.py
```

### Streamlit Community Cloud

本 ZIP 已经整理成 GitHub 仓库结构。把解压后的**全部文件**上传到 GitHub 仓库根目录，
然后在 Streamlit Community Cloud 选择：

- Repository：你的 GitHub 仓库
- Branch：`main`
- Main file path：`app.py`
- Python：建议 `3.11`

部署完成后会得到一个 `*.streamlit.app` 手机网址。

### 重要

“资金流”是各数据网站的统计口径，用于相对比较/轮动观察，不等价于交易所直接公布的“新增资金”。
        """
    )
