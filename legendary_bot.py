import os
import json
from io import StringIO
from datetime import datetime, time as dt_time
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import requests
import yfinance as yf
import gspread
from google.oauth2.service_account import Credentials

# =========================================================
# 🏆 LEGENDARY SWING HYBRID BOT (LIVE TRIGGERS + 3:15 PM PRE-CLOSE + EOD)
# =========================================================
SHEET_NAME = "Trading_DB"
TAB_NAME = "Legendary_Swing_Tracker"
LEG_COLS = [
    "Entry_Date", "Strategy", "Symbol", "Side",
    "Entry", "SL", "Target", "Live_LTP", "Exit_Date",
    "Days_Held", "Status", "Outcome", "PnL_Pct"
]

NIFTY_50 = [
    "ADANIENT", "ADANIPORTS", "APOLLOHOSP", "ASIANPAINT", "AXISBANK",
    "BAJAJ-AUTO", "BAJFINANCE", "BAJAJFINSV", "BEL", "BPCL",
    "BHARTIARTL", "BRITANNIA", "CIPLA", "COALINDIA", "DRREDDY",
    "EICHERMOT", "ETERNAL", "GRASIM", "HCLTECH", "HDFCBANK",
    "HDFCLIFE", "HEROMOTOCO", "HINDALCO", "HINDUNILVR", "ICICIBANK",
    "ITC", "INDUSINDBK", "INFY", "JSWSTEEL", "KOTAKBANK",
    "LT", "M&M", "MARUTI", "NTPC", "NESTLEIND",
    "ONGC", "POWERGRID", "RELIANCE", "SBILIFE", "SHRIRAMFIN",
    "SBIN", "SUNPHARMA", "TCS", "TATACONSUM", "TATAMOTORS",
    "TATASTEEL", "TECHM", "TITAN", "TRENT", "ULTRACEMCO", "WIPRO"
]

FNO_STOCKS = [
    "AARTIIND", "ABB", "ABBOTINDIA", "ABCAPITAL", "ABFRL", "ACC", "ADANIENSOL", "ADANIENT", "ADANIPORTS",
    "ALKEM", "AMBUJACEM", "ANGELONE", "APOLLOHOSP", "APOLLOTYRE", "ASHOKLEY", "ASIANPAINT", "ASTRAL", "ATUL",
    "AUBANK", "AUROPHARMA", "AXISBANK", "BAJAJ-AUTO", "BAJAJFINSV", "BAJFINANCE", "BALKRISIND", "BALRAMCHIN",
    "BANDHANBNK", "BANKBARODA", "BATAINDIA", "BEL", "BERGEPAINT", "BHARATFORG", "BHARTIARTL", "BHEL", "BIOCON",
    "BOSCHLTD", "BPCL", "BRITANNIA", "BSE", "CANBK", "CANFINHOME", "CDSL", "CHAMBLFERT", "CHOLAFIN", "CIPLA",
    "COALINDIA", "COFORGE", "COLPAL", "CONCOR", "COROMANDEL", "CROMPTON", "CUB", "CUMMINSIND", "DABUR", "DALBHARAT",
    "DEEPAKNTR", "DIVISLAB", "DIXON", "DLF", "DRREDDY", "EICHERMOT", "ESCORTS", "EXIDEIND", "FEDERALBNK", "GAIL",
    "GLENMARK", "GMRAIRPORT", "GNFC", "GODREJCP", "GODREJPROP", "GRANULES", "GRASIM", "GUJGASLTD", "HAL", "HAVELLS",
    "HCLTECH", "HDFCAMC", "HDFCBANK", "HDFCLIFE", "HEROMOTOCO", "HINDALCO", "HINDCOPPER", "HINDPETRO", "HINDUNILVR",
    "HUDCO", "ICICIBANK", "ICICIGI", "ICICILIFE", "IDEA", "IDFCFIRSTB", "IEX", "IGL", "INDHOTEL", "INDIACEM",
    "INDIAMART", "INDIGO", "INDUSINDBK", "INDUSTOWER", "INFY", "IOC", "IPCALAB", "IRCTC", "IRFC", "ITC", "JINDALSTEL",
    "JSWSTEEL", "JUBLFOOD", "KOTAKBANK", "LALPATHLAB", "LAURUSLABS", "LICHSGFIN", "LT", "LTIM", "LTTS", "LUPIN",
    "M&M", "M&MFIN", "MANAPPURAM", "MARICO", "MARUTI", "MCX", "METROPOLIS", "MFSL", "MGL", "MOTHERSON", "MPHASIS",
    "MRF", "MUTHOOTFIN", "NATIONALUM", "NAUKRI", "NAVINFLUOR", "NCC", "NESTLEIND", "NMDC", "NTPC", "OBEROIRLTY",
    "OFSS", "ONGC", "PAGEIND", "PEL", "PERSISTENT", "PETRONET", "PFC", "PIDILITIND", "PIIND", "PNB", "POLYCAB",
    "POWERGRID", "PRESTIGE", "PVRINOX", "RAMCOCEM", "RBLBANK", "RECLTD", "RELIANCE", "SAIL", "SBICARD", "SBILIFE",
    "SBIN", "SHREECEM", "SHRIRAMFIN", "SIEMENS", "SRF", "SUNPHARMA", "SUNTV", "SYNGENE", "TATACHEM", "TATACOMM",
    "TATACONSUM", "TATAMOTORS", "TATAPOWER", "TATASTEEL", "TCS", "TECHM", "TITAN", "TORNTPHARM", "TRENT", "TVSMOTOR",
    "UBL", "ULTRACEMCO", "UPL", "VEDL", "VOLTAS", "WIPRO", "ZEEL", "ETERNAL", "ZYDUSLIFE",
    "COCHINSHIP", "IREDA", "KALYANKJIL", "KPITTECH", "LODHA", "MAXHEALTH", "MAZDOCK",
    "NHPC", "OIL", "PAYTM", "PBFINTECH", "PHOENIXLTD", "POONAWALLA", "RVNL", "SJVN",
    "SONACOMS", "SUPREMEIND", "TATAELXSI", "TORNTPOWER", "UNIONBANK", "YESBANK"
]

SKIP_BAD_SYMS = {
    "PBFINTECH", "GUJGASLTD", "TVSHLDGS", "PEL", "LTIM", "JCHAC", "TIDEWATER",
    "SEQUENT", "SEAMEC", "TATAMOTORS", "INFIBEAM", "AKZOINDIA"
}


def now_ist():
    return datetime.now(ZoneInfo("Asia/Kolkata")).replace(tzinfo=None)


def get_run_mode():
    """
    Returns one of:
    - 'LIVE_INTRADAY' (Mon-Fri 09:15 - 15:05 IST): Fast trigger & SL/TGT checks only
    - 'PRE_CLOSE'     (Mon-Fri 15:05 - 15:29 IST): Live checks + 3:15 PM 5-SMA Exit Telegram alert
    - 'EOD'           (After 15:30 IST, weekends, or manual workflow_dispatch): Full EOD eval + new setups scan
    """
    if os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch" or os.environ.get("FORCE_EOD") == "1":
        return "EOD"
    n = now_ist()
    if n.weekday() < 5:
        t = n.time()
        if dt_time(9, 15) <= t < dt_time(15, 5):
            return "LIVE_INTRADAY"
        if dt_time(15, 5) <= t < dt_time(15, 30):
            return "PRE_CLOSE"
    return "EOD"


def connect_sheet():
    raw_creds = (
        os.environ.get("GCP_SERVICE_ACCOUNT")
        or os.environ.get("GCP_SERVICE_ACCOUNT_JSON")
        or os.environ.get("GOOGLE_CREDENTIALS")
        or ""
    ).strip()
    if not raw_creds:
        raise RuntimeError("Missing GCP_SERVICE_ACCOUNT secret in GitHub Actions.")
    creds_dict = json.loads(raw_creds)
    scopes = [
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive"
    ]
    creds = Credentials.from_service_account_info(creds_dict, scopes=scopes)
    client = gspread.authorize(creds)
    sh = client.open(SHEET_NAME)
    try:
        ws = sh.worksheet(TAB_NAME)
    except Exception:
        ws = sh.add_worksheet(title=TAB_NAME, rows=2000, cols=15)
        ws.update([LEG_COLS])
    return ws


def fetch_tv_live_ohlc(syms):
    """Real-time NSE Open/High/Low/Close via TradingView Scanner for zero-lag intraday trigger checks."""
    out = {}
    if not syms:
        return out
    try:
        tickers = [f"NSE:{str(s).upper().strip().replace('&', '_').replace('-', '_')}" for s in syms]
        sym_lookup = {t: str(s).upper().strip() for t, s in zip(tickers, syms)}
        payload = {
            "symbols": {"tickers": tickers, "query": {"types": []}},
            "columns": ["open", "high", "low", "close", "volume"]
        }
        r = requests.post(
            "https://scanner.tradingview.com/india/scan",
            json=payload,
            headers={"User-Agent": "Mozilla/5.0", "Content-Type": "application/json"},
            timeout=10
        )
        if r.status_code == 200:
            for item in r.json().get("data", []):
                s_key = item.get("s", "")
                d = item.get("d", [])
                orig_sym = sym_lookup.get(s_key)
                if orig_sym and len(d) >= 4 and d[3] is not None:
                    cl = float(d[3])
                    op = float(d[0]) if d[0] is not None else cl
                    hi = float(d[1]) if d[1] is not None else max(op, cl)
                    lo = float(d[2]) if d[2] is not None else min(op, cl)
                    vol = float(d[4]) if len(d) >= 5 and d[4] is not None else 0.0
                    out[orig_sym] = {"Open": op, "High": hi, "Low": lo, "Close": cl, "Volume": vol}
    except Exception:
        pass
    return out


def fetch_nse_delivery_pct():
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept": "text/csv,text/plain,*/*",
        "Referer": "https://www.nseindia.com/"
    }
    base_d = now_ist().date()
    for back in range(0, 7):
        d_chk = base_d - pd.Timedelta(days=back)
        if d_chk.weekday() >= 5:
            continue
        url = f"https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_{d_chk.strftime('%d%m%Y')}.csv"
        try:
            r = requests.get(url, headers=headers, timeout=8)
            if r.status_code == 200 and "DELIV_PER" in r.text[:400]:
                df_b = pd.read_csv(StringIO(r.text))
                df_b.columns = [str(c).strip().upper() for c in df_b.columns]
                if "SYMBOL" in df_b.columns and "DELIV_PER" in df_b.columns:
                    if "SERIES" in df_b.columns:
                        df_b = df_b[df_b["SERIES"].astype(str).str.strip().str.upper() == "EQ"]
                    df_b["SYMBOL"] = df_b["SYMBOL"].astype(str).str.strip().str.upper()
                    df_b["DELIV_PER"] = pd.to_numeric(df_b["DELIV_PER"], errors="coerce").fillna(0.0)
                    out_m = dict(zip(df_b["SYMBOL"], df_b["DELIV_PER"]))
                    if len(out_m) > 100:
                        return out_m
        except Exception:
            continue
    return {}


def add_daily_indicators(df):
    d = df.copy()
    d["SMA_5"] = d["Close"].rolling(5).mean()
    d["SMA_10"] = d["Close"].rolling(10).mean()
    d["EMA_10"] = d["Close"].ewm(span=10, adjust=False).mean()
    d["SMA_20"] = d["Close"].rolling(20).mean()
    d["EMA_20"] = d["Close"].ewm(span=20, adjust=False).mean()
    d["SMA_50"] = d["Close"].rolling(50).mean()
    d["SMA_150"] = d["Close"].rolling(150).mean()
    d["SMA_200"] = d["Close"].rolling(200).mean()
    d["LOW_10"] = d["Low"].rolling(10).min()
    return d


def fetch_open_only_daily_data(open_syms):
    """Fast fetch for LIVE_INTRADAY / PRE_CLOSE: downloads only open WAIT/ACTIVE stocks + overlays live TV OHLC."""
    syms = sorted(list(set(open_syms)))
    if not syms:
        return {}, ""

    tkrs = ["^NSEI"] + [f"{s}.NS" for s in syms]
    raw = yf.download(tkrs, period="1y", interval="1d", progress=False, group_by="ticker", threads=8, timeout=20)
    if raw is None or raw.empty:
        return {}, ""

    if len(tkrs) == 1 and not isinstance(raw.columns, pd.MultiIndex):
        raw.columns = pd.MultiIndex.from_product([tkrs, raw.columns])
    elif isinstance(raw.columns, pd.MultiIndex) and ("Close" in raw.columns.levels[0] or "Open" in raw.columns.levels[0]):
        raw = raw.swaplevel(axis=1)

    fetched = set(raw.columns.get_level_values(0)) if isinstance(raw.columns, pd.MultiIndex) else set()
    latest_mkt_date = ""
    if "^NSEI" in fetched:
        n_df = raw["^NSEI"].dropna(subset=["Close"])
        if not n_df.empty:
            latest_mkt_date = pd.to_datetime(n_df.index).tz_localize(None)[-1].strftime("%Y-%m-%d")

    tv_live = fetch_tv_live_ohlc(syms)
    today_dt = now_ist().date()
    today_ts = pd.Timestamp(today_dt)
    daily_map = {}

    for sym in syms:
        tkr = f"{sym}.NS"
        if tkr not in fetched:
            continue
        df = raw[tkr].dropna(subset=["Open", "High", "Low", "Close"]).copy()
        if df.empty:
            continue
        df.index = pd.to_datetime(df.index).tz_localize(None).normalize()
        df = df[~df.index.duplicated(keep="last")].sort_index()

        # Overlay real-time TradingView Open/High/Low/Close onto today's bar
        if sym in tv_live:
            lv = tv_live[sym]
            if today_ts in df.index:
                df.at[today_ts, "Open"] = lv["Open"]
                df.at[today_ts, "High"] = max(float(df.at[today_ts, "High"]), lv["High"])
                df.at[today_ts, "Low"] = min(float(df.at[today_ts, "Low"]), lv["Low"]) if float(df.at[today_ts, "Low"]) > 0 else lv["Low"]
                df.at[today_ts, "Close"] = lv["Close"]
                if "Volume" in df.columns and lv["Volume"] > 0:
                    df.at[today_ts, "Volume"] = lv["Volume"]
            else:
                new_bar = pd.DataFrame([lv], index=[today_ts])
                df = pd.concat([df, new_bar])
                latest_mkt_date = today_dt.strftime("%Y-%m-%d")

        daily_map[sym] = add_daily_indicators(df)

    return daily_map, latest_mkt_date


def fetch_universe_daily_data(extra_syms=None):
    all_syms = sorted((set(NIFTY_50 + FNO_STOCKS) | set(extra_syms or [])) - SKIP_BAD_SYMS)
    tkrs = ["^NSEI"] + [f"{s}.NS" for s in all_syms]

    frames = []
    for i in range(0, len(tkrs), 150):
        chunk = tkrs[i:i + 150]
        raw = yf.download(chunk, period="1y", interval="1d", progress=False, group_by="ticker", threads=8, timeout=20)
        if raw is None or raw.empty:
            continue
        if len(chunk) == 1 and not isinstance(raw.columns, pd.MultiIndex):
            raw.columns = pd.MultiIndex.from_product([chunk, raw.columns])
        elif isinstance(raw.columns, pd.MultiIndex) and ("Close" in raw.columns.levels[0] or "Open" in raw.columns.levels[0]):
            raw = raw.swaplevel(axis=1)
        frames.append(raw)

    if not frames:
        return pd.DataFrame(), {}, ""

    data = pd.concat(frames, axis=1)
    fetched = set(data.columns.get_level_values(0)) if isinstance(data.columns, pd.MultiIndex) else set()

    nifty_ret_20d, nifty_ret_60d, latest_mkt_date = 0.0, 0.0, ""
    if "^NSEI" in fetched:
        n_df = data["^NSEI"].dropna(subset=["Close"])
        if not n_df.empty:
            n_df.index = pd.to_datetime(n_df.index).tz_localize(None)
            latest_mkt_date = n_df.index[-1].strftime("%Y-%m-%d")
            n_ltp = float(n_df["Close"].iloc[-1])
            if len(n_df) >= 22 and float(n_df["Close"].iloc[-21]) > 0:
                nifty_ret_20d = ((n_ltp - float(n_df["Close"].iloc[-21])) / float(n_df["Close"].iloc[-21])) * 100.0
            if len(n_df) >= 62 and float(n_df["Close"].iloc[-61]) > 0:
                nifty_ret_60d = ((n_ltp - float(n_df["Close"].iloc[-61])) / float(n_df["Close"].iloc[-61])) * 100.0

    rows = []
    daily_ohlc_map = {}

    for sym in all_syms:
        tkr = f"{sym}.NS"
        if tkr not in fetched:
            continue
        try:
            df = data[tkr].dropna(subset=["Open", "High", "Low", "Close"]).copy()
            if len(df) < 25:
                continue
            df.index = pd.to_datetime(df.index).tz_localize(None).normalize()
            df = df[~df.index.duplicated(keep="last")].sort_index()
            df = add_daily_indicators(df)
            daily_ohlc_map[sym] = df

            ltp = float(df["Close"].iloc[-1])
            op = float(df["Open"].iloc[-1])
            hi = float(df["High"].iloc[-1])
            lo = float(df["Low"].iloc[-1])
            day_c = ((ltp - op) / op * 100.0) if op > 0 else 0.0

            tr = pd.concat([
                df["High"] - df["Low"],
                (df["High"] - df["Close"].shift(1)).abs(),
                (df["Low"] - df["Close"].shift(1)).abs()
            ], axis=1).max(axis=1)
            atr = float(tr.ewm(span=14, adjust=False).mean().iloc[-1])

            plus_dm = df["High"].diff()
            minus_dm = df["Low"].shift(1) - df["Low"]
            plus_dm = plus_dm.where((plus_dm > minus_dm) & (plus_dm > 0), 0.0)
            minus_dm = minus_dm.where((minus_dm > plus_dm) & (minus_dm > 0), 0.0)
            atr_w = tr.ewm(alpha=1 / 14, adjust=False).mean().replace(0, np.nan)
            plus_di = 100 * (plus_dm.ewm(alpha=1 / 14, adjust=False).mean() / atr_w)
            minus_di = 100 * (minus_dm.ewm(alpha=1 / 14, adjust=False).mean() / atr_w)
            dx = ((plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)) * 100.0
            adx14 = float(dx.ewm(alpha=1 / 14, adjust=False).mean().fillna(0).iloc[-1])

            if "Volume" in df.columns and len(df) >= 6:
                avg5 = float(df["Volume"].iloc[-6:-1].mean())
                vol_x = round(float(df["Volume"].iloc[-1]) / avg5, 1) if avg5 > 0 else 0.0
            else:
                vol_x = 0.0

            sma5 = float(df["SMA_5"].iloc[-1]) if pd.notna(df["SMA_5"].iloc[-1]) else ltp
            sma10 = float(df["SMA_10"].iloc[-1]) if pd.notna(df["SMA_10"].iloc[-1]) else ltp
            ema20 = float(df["EMA_20"].iloc[-1])
            sma20 = float(df["SMA_20"].iloc[-1])
            sma50 = float(df["SMA_50"].iloc[-1]) if len(df) >= 50 and pd.notna(df["SMA_50"].iloc[-1]) else 0.0
            sma150 = float(df["SMA_150"].iloc[-1]) if len(df) >= 150 and pd.notna(df["SMA_150"].iloc[-1]) else 0.0
            sma200 = float(df["SMA_200"].iloc[-1]) if len(df) >= 200 and pd.notna(df["SMA_200"].iloc[-1]) else 0.0
            sma150_20d = float(df["SMA_150"].iloc[-21]) if len(df) >= 170 and pd.notna(df["SMA_150"].iloc[-21]) else 0.0
            sma200_20d = float(df["SMA_200"].iloc[-21]) if len(df) >= 220 and pd.notna(df["SMA_200"].iloc[-21]) else 0.0
            high_52w = float(df["High"].rolling(252).max().iloc[-1]) if len(df) >= 252 else float(df["High"].max())
            low_52w = float(df["Low"].rolling(252).min().iloc[-1]) if len(df) >= 252 else float(df["Low"].min())

            delta_d = df["Close"].diff()
            gain_2 = delta_d.clip(lower=0).ewm(alpha=1 / 2, adjust=False).mean()
            loss_2 = -delta_d.clip(upper=0).ewm(alpha=1 / 2, adjust=False).mean()
            rsi2 = float((100 - (100 / (1 + gain_2 / loss_2.replace(0, np.nan)))).fillna(50).iloc[-1])

            box_top_20 = float(df["High"].iloc[-21:-1].max())
            box_bot_20 = float(df["Low"].iloc[-21:-1].min())
            high_10 = float(df["High"].iloc[-10:].max())
            low_10 = float(df["Low"].iloc[-10:].min())
            low_3 = float(df["Low"].iloc[-3:].min())
            pb_52w = ((high_52w - ltp) / high_52w * 100.0) if high_52w > 0 else 0.0

            vcp_contract, vcp_vol_dry = False, False
            if len(df) >= 60:
                min60 = float(df["Low"].iloc[-60:].min())
                r60 = (float(df["High"].iloc[-60:].max()) - min60) / min60 if min60 > 0 else 0.0
                r10 = (high_10 - low_10) / low_10 if low_10 > 0 else 0.0
                if r60 > 0 and r10 <= r60 * 0.75 and r10 <= 0.15:
                    vcp_contract = True
                if "Volume" in df.columns and len(df) >= 50:
                    if float(df["Volume"].iloc[-6:-1].mean()) <= float(df["Volume"].iloc[-50:].mean()) * 1.05:
                        vcp_vol_dry = True

            ud_ratio, acc_days, is_pp, rs20, rs60 = 1.0, 0, False, 0.0, 0.0
            if len(df) >= 22:
                c20 = float(df["Close"].iloc[-21])
                if c20 > 0:
                    rs20 = round(((ltp - c20) / c20 * 100.0) - nifty_ret_20d, 2)
                if len(df) >= 62 and float(df["Close"].iloc[-61]) > 0:
                    c60 = float(df["Close"].iloc[-61])
                    rs60 = round(((ltp - c60) / c60 * 100.0) - nifty_ret_60d, 2)
                if "Volume" in df.columns:
                    d20 = df.iloc[-21:].copy()
                    d20["_pc"] = d20["Close"].shift(1)
                    d20 = d20.iloc[1:]
                    up_m = d20["Close"] > d20["_pc"]
                    dn_m = d20["Close"] < d20["_pc"]
                    ud_ratio = round(float(d20.loc[up_m, "Volume"].sum()) / max(float(d20.loc[dn_m, "Volume"].sum()), 1.0), 2)
                    avg20_v = float(d20["Volume"].mean())
                    rng20 = (d20["High"] - d20["Low"]).replace(0, np.nan)
                    cpos20 = ((d20["Close"] - d20["Low"]) / rng20).fillna(0.5)
                    if avg20_v > 0:
                        acc_days = int((up_m & (d20["Volume"] >= avg20_v * 1.35) & (cpos20 >= 0.50)).sum())
                    if len(d20) >= 12:
                        for off in (-1, -2):
                            bar = d20.iloc[off]
                            p10 = d20.iloc[off - 10:off]
                            dn_p10 = p10.loc[p10["Close"] < p10["_pc"], "Volume"]
                            max_dn = float(dn_p10.max()) if not dn_p10.empty else 0.0
                            if bar["Close"] > bar["_pc"] and bar["Close"] >= bar["Open"] and max_dn > 0 and float(bar["Volume"]) > max_dn:
                                is_pp = True
                                break

            rows.append({
                "T": sym, "P": ltp, "O": op, "H": hi, "L": lo, "Day_C": day_c, "VolX": vol_x,
                "ATR": atr, "ADX14": adx14, "SMA5": sma5, "SMA10": sma10,
                "EMA20": ema20, "SMA20": sma20, "SMA50": sma50, "SMA150": sma150,
                "SMA200": sma200, "SMA150_20D": sma150_20d, "SMA200_20D": sma200_20d,
                "High52W": high_52w, "Low52W": low_52w,
                "Box_Top20": box_top_20, "Box_Bot20": box_bot_20,
                "High_10": high_10, "Low_10": low_10, "Low_3": low_3,
                "Pullback_52W": pb_52w, "VCP_Contract": vcp_contract, "VCP_Vol_Dry": vcp_vol_dry,
                "RSI2": rsi2, "UD_Vol_Ratio": ud_ratio, "Inst_Acc_Days": acc_days,
                "Pocket_Pivot": is_pp, "RS_20D": rs20, "RS_60D": rs60
            })
        except Exception:
            continue

    return pd.DataFrame(rows), daily_ohlc_map, latest_mkt_date


def calc_author_exact_levels(row_dict, strat_name):
    su = str(strat_name or "").upper()
    ltp = float(row_dict.get("P", 0) or 0)
    if ltp <= 0:
        return None
    hi = float(row_dict.get("H", ltp) or ltp)
    lo = float(row_dict.get("L", ltp) or ltp)
    sma5 = float(row_dict.get("SMA5", ltp) or ltp)
    sma10 = float(row_dict.get("SMA10", ltp) or ltp)
    ema20 = float(row_dict.get("EMA20", 0) or 0)
    sma50 = float(row_dict.get("SMA50", 0) or 0)
    sma150 = float(row_dict.get("SMA150", 0) or 0)
    box_top = float(row_dict.get("Box_Top20", hi) or hi)
    box_bot = float(row_dict.get("Box_Bot20", lo) or lo)
    hi_10 = float(row_dict.get("High_10", hi) or hi)
    lo_10 = float(row_dict.get("Low_10", lo) or lo)
    lo_3 = float(row_dict.get("Low_3", lo) or lo)
    h52 = float(row_dict.get("High52W", hi) or hi)
    is_pp = bool(row_dict.get("Pocket_Pivot", False))
    vol_x = float(row_dict.get("VolX", 1.0) or 1.0)

    if "RSI(2)" in su:
        ent = round(ltp, 2)
        sl = round(ent * 0.90, 2)
        tg = round(max(sma5, ent * 1.02), 2)
        return {"Side": "BUY", "Entry": ent, "SL": sl, "Target": tg, "Init_Outcome": "ACTIVE"}

    if "HOLY GRAIL" in su:
        ent = round(hi * 1.001, 2)
        raw_sl = min(lo_3, ema20 if ema20 > 0 else lo_3) * 0.998
        risk = float(np.clip(ent - raw_sl, ent * 0.02, ent * 0.07))
        sl = round(ent - risk, 2)
        tg = round(max(box_top, ent + 1.8 * risk), 2)
        return {"Side": "BUY", "Entry": ent, "SL": sl, "Target": tg, "Init_Outcome": "WAIT"}

    if "VCP" in su:
        pivot_p = round(max(hi_10, hi) * 1.001, 2)
        if ltp >= box_top and ltp <= box_top * 1.03 and vol_x >= 1.3:
            ent, init_oc = round(ltp, 2), "ACTIVE"
        else:
            ent, init_oc = pivot_p, "WAIT"
        raw_sl = lo_10 * 0.998
        risk = float(np.clip(ent - raw_sl, ent * 0.03, ent * 0.075))
        sl = round(ent - risk, 2)
        tg = round(max(ent + 2.5 * risk, ent * 1.18), 2)
        return {"Side": "BUY", "Entry": ent, "SL": sl, "Target": tg, "Init_Outcome": init_oc}

    if "DARVAS" in su:
        if "BREAKOUT" in su and ltp >= box_top and ltp <= box_top * 1.05:
            ent, init_oc = round(ltp, 2), "ACTIVE"
        else:
            ent, init_oc = round(box_top * 1.001, 2), "WAIT"
        raw_sl = box_bot * 0.998
        risk = float(np.clip(ent - raw_sl, ent * 0.03, ent * 0.10))
        sl = round(ent - risk, 2)
        tg = round(ent * 1.25, 2)
        return {"Side": "BUY", "Entry": ent, "SL": sl, "Target": tg, "Init_Outcome": init_oc}

    if "STAGE 2" in su or "WEINSTEIN" in su:
        if ltp >= box_top and ltp <= box_top * 1.05 and vol_x >= 1.5:
            ent, init_oc = round(ltp, 2), "ACTIVE"
        else:
            ent, init_oc = round(max(box_top, hi) * 1.001, 2), "WAIT"
        base_sup = min(sma150, box_bot) if sma150 > 0 else box_bot
        risk = float(np.clip(ent - (base_sup * 0.995), ent * 0.04, ent * 0.09))
        sl = round(ent - risk, 2)
        tg = round(ent * 1.25, 2)
        return {"Side": "BUY", "Entry": ent, "SL": sl, "Target": tg, "Init_Outcome": init_oc}

    if "ZANGER" in su:
        if ltp >= box_top and ltp <= box_top * 1.05:
            ent, init_oc = round(ltp, 2), "ACTIVE"
        else:
            ent, init_oc = round(box_top * 1.001, 2), "WAIT"
        risk = float(np.clip(ent - (lo * 0.998), ent * 0.025, ent * 0.05))
        sl = round(ent - risk, 2)
        tg = round(ent * 1.18, 2)
        return {"Side": "BUY", "Entry": ent, "SL": sl, "Target": tg, "Init_Outcome": init_oc}

    if "INST" in su:
        near_ma = (sma10 > 0 and ltp <= sma10 * 1.05) or (sma50 > 0 and ltp <= sma50 * 1.05)
        if is_pp and near_ma:
            ent, init_oc = round(ltp, 2), "ACTIVE"
        else:
            ent, init_oc = round(hi * 1.001, 2), "WAIT"
        raw_sl = min(lo, sma10 if sma10 > 0 else lo) * 0.997
        risk = float(np.clip(ent - raw_sl, ent * 0.03, ent * 0.06))
        sl = round(ent - risk, 2)
        tg = round(ent * 1.20, 2)
        return {"Side": "BUY", "Entry": ent, "SL": sl, "Target": tg, "Init_Outcome": init_oc}

    ent = round(hi * 1.001, 2)
    sup_ma = sma50 if (sma50 > 0 and sma50 <= ent * 1.01) else (sma150 if sma150 > 0 else lo_3)
    raw_sl = min(lo_3, sup_ma) * 0.997
    risk = float(np.clip(ent - raw_sl, ent * 0.025, ent * 0.06))
    sl = round(ent - risk, 2)
    tg = round(max(h52, ent + 2.5 * risk), 2)
    return {"Side": "BUY", "Entry": ent, "SL": sl, "Target": tg, "Init_Outcome": "WAIT"}


def scan_legendary_picks(df_f, del_map, cap_per_strat=8):
    if df_f.empty:
        return []
    base_set = set(NIFTY_50 + FNO_STOCKS)
    df_f = df_f[df_f["T"].isin(base_set)].drop_duplicates(subset=["T"]).copy()
    if df_f.empty:
        return []

    has_h = (df_f["SMA200"] > 0) & (df_f["SMA150"] > 0)
    min_c1 = (df_f["P"] > df_f["SMA150"]) & (df_f["P"] > df_f["SMA200"])
    min_c2 = (df_f["SMA50"] > df_f["SMA150"]) & (df_f["SMA150"] > df_f["SMA200"])
    min_c3 = df_f["SMA200"] > df_f["SMA200_20D"]
    min_c4 = df_f["P"] > df_f["SMA50"]
    min_c5 = (df_f["P"] >= df_f["Low52W"] * 1.30) & (df_f["P"] >= df_f["High52W"] * 0.75)
    vcp_base = has_h & min_c1 & min_c2 & min_c3 & min_c4 & min_c5

    picks = []

    def _push(sub_df, strat_lbl):
        if sub_df is None or sub_df.empty:
            return
        for _, rr in sub_df.sort_values(by="_lsc", ascending=False).head(cap_per_strat).iterrows():
            lv = calc_author_exact_levels(rr.to_dict(), strat_lbl)
            if lv:
                picks.append({"Strategy": strat_lbl, "Symbol": str(rr["T"]).upper().strip(), **lv})

    del_s = df_f["T"].map(lambda s: float(del_map.get(str(s).strip().upper(), 0.0))).astype(float)
    s1 = df_f[has_h & (df_f["P"] > df_f["SMA50"]) & (df_f["P"] > df_f["SMA200"]) & (df_f["Pullback_52W"] <= 22.0) & (df_f["RS_20D"] > 0) & (df_f["UD_Vol_Ratio"] >= 1.30) & ((df_f["Inst_Acc_Days"] >= 2) | df_f["Pocket_Pivot"] | (del_s >= 55.0))].copy()
    if not s1.empty:
        s1["_lsc"] = s1["UD_Vol_Ratio"] * 5 + s1["Inst_Acc_Days"] * 2 + np.where(s1["Pocket_Pivot"], 8, 0) + s1["RS_20D"] * 0.5
        _push(s1, "🏦 Inst Accumulation")

    s2 = df_f[vcp_base].copy()
    if not s2.empty:
        s2["_lsc"] = (25.0 - s2["Pullback_52W"]) + np.where(s2["VCP_Contract"], 5, 0) + np.where(s2["VCP_Vol_Dry"], 4, 0)
        _push(s2, "📈 Minervini VCP")

    s3 = df_f[vcp_base & df_f["VCP_Contract"] & df_f["VCP_Vol_Dry"]].copy()
    if not s3.empty:
        s3["_lsc"] = 20.0 - ((s3["Box_Top20"] - s3["Box_Bot20"]) / (s3["Box_Bot20"] + 0.01) * 100)
        _push(s3, "📉 Strict VCP")

    s4 = df_f[has_h & (df_f["ADX14"] >= 25.0) & (df_f["P"] > df_f["SMA50"]) & (df_f["SMA50"] > df_f["SMA150"]) & (df_f["L"] <= df_f["EMA20"] * 1.015) & (df_f["P"] >= df_f["EMA20"] * 0.992)].copy()
    if not s4.empty:
        s4["_lsc"] = s4["ADX14"] + s4["VolX"] * 3
        _push(s4, "🧲 20-EMA Holy Grail")

    s5 = df_f[has_h & (df_f["P"] > df_f["SMA200"]) & (df_f["P"] < df_f["SMA5"]) & (df_f["RSI2"] <= 10.0)].copy()
    if not s5.empty:
        s5["_lsc"] = 20.0 - s5["RSI2"]
        _push(s5, "📉 RSI(2) Connors")

    box_w = ((df_f["Box_Top20"] - df_f["Box_Bot20"]) / (df_f["Box_Bot20"] + 0.001)) <= 0.18
    d_tr = has_h & min_c1 & min_c2 & min_c3 & (df_f["P"] >= df_f["High52W"] * 0.85) & box_w
    s6a = df_f[d_tr & (df_f["P"] >= df_f["Box_Top20"] * 0.998) & (df_f["P"] <= df_f["Box_Top20"] * 1.05) & (df_f["VolX"] >= 1.2)].copy()
    if not s6a.empty:
        s6a["_lsc"] = s6a["VolX"] * 3 + s6a["Day_C"]
        _push(s6a, "📦 Darvas Breakout")
    s6b = df_f[d_tr & (df_f["P"] >= df_f["Box_Top20"] * 0.975) & (df_f["P"] < df_f["Box_Top20"] * 1.005)].copy()
    if not s6b.empty:
        s6b["_lsc"] = s6b["VolX"] * 2 + (25.0 - s6b["Pullback_52W"])
        _push(s6b, "📦 Darvas Modified")

    s7 = df_f[has_h & (df_f["P"] > df_f["SMA150"]) & (df_f["SMA50"] > df_f["SMA150"]) & (df_f["SMA150"] > df_f["SMA150_20D"]) & (df_f["P"] <= df_f["SMA150"] * 1.18) & (df_f["P"] >= df_f["High52W"] * 0.78)].copy()
    if not s7.empty:
        s7["_lsc"] = ((s7["SMA150"] - s7["SMA150_20D"]) / (s7["SMA150_20D"] + 0.01)) * 200 + s7["VolX"]
        _push(s7, "📈 Weinstein Stage 2")

    c_pos = (df_f["P"] - df_f["L"]) / ((df_f["H"] - df_f["L"]) + 0.001)
    s8 = df_f[has_h & (df_f["VolX"] >= 1.8) & min_c1 & min_c2 & (df_f["P"] >= df_f["High52W"] * 0.82) & (c_pos >= 0.70) & (df_f["P"] >= df_f["Box_Top20"] * 0.99) & (df_f["P"] <= df_f["Box_Top20"] * 1.05)].copy()
    if not s8.empty:
        s8["_lsc"] = s8["VolX"] * 4
        _push(s8, "💥 Dan Zanger")

    t50 = (df_f["L"] <= df_f["SMA50"] * 1.02) & (df_f["P"] >= df_f["SMA50"] * 0.99)
    t150 = (df_f["L"] <= df_f["SMA150"] * 1.02) & (df_f["P"] >= df_f["SMA150"] * 0.99)
    s9 = df_f[has_h & min_c2 & (t50 | t150) & (df_f["Day_C"] > 0)].copy()
    if not s9.empty:
        s9["_lsc"] = s9["Day_C"] * 2 + s9["VolX"] * 2
        _push(s9, "👑 King SMA Bounce")

    s10b = df_f[has_h & (df_f["P"] > df_f["SMA200"]) & (df_f["Pullback_52W"] <= 15.0)].copy()
    if not s10b.empty:
        s10b["_lsc"] = 15.0 - s10b["Pullback_52W"]
        _push(s10b, "🟢 52WH Pullback")

    return picks


def evaluate_author_trade(rec, d_df, eval_ref_dt, run_mode="EOD"):
    """
    Hybrid Evaluator:
    - LIVE_INTRADAY: Checks WAIT -> ACTIVE triggers + SL/TGT hits live; never closes 5-SMA early or moves Trailing SL mid-day.
    - PRE_CLOSE (3:12 PM IST): Same as live + flags RSI(2) stocks trading > 5-SMA for 3:15 PM manual exit alert.
    - EOD (3:47 PM IST): Finalises 5-SMA close exits, Trailing SL moves, and WAIT expiries.
    Returns (updated_rec, event_code, pre_close_msg)
    """
    if rec["Outcome"] in ("TGT", "SL", "EXP") or d_df is None or d_df.empty:
        return rec, None, ""

    ed_ts = pd.to_datetime(rec["Entry_Date"], errors="coerce")
    if pd.isna(ed_ts) or rec["Entry"] <= 0:
        return rec, None, ""

    su = str(rec["Strategy"]).upper()
    ent = float(rec["Entry"])
    cur_sl = float(rec["SL"])
    tg = float(rec["Target"])
    today_date = now_ist().date()
    is_eod_run = (run_mode == "EOD")
    d_post = d_df[d_df.index.date > ed_ts.date()]

    max_wait = 5 if any(k in su for k in ("VCP", "DARVAS", "STAGE 2", "WEINSTEIN")) else 3
    active_bars = d_post
    newly_triggered = False

    # Step A: Check WAIT Buy-Stop trigger
    if rec["Outcome"] == "WAIT":
        trig_pos = None
        for idx_b, (dt_i, bar) in enumerate(d_post.iterrows()):
            if idx_b >= max_wait:
                break
            if float(bar["High"]) >= ent:
                trig_pos = idx_b
                if float(bar["Open"]) > ent:
                    ent = round(float(bar["Open"]), 2)
                    rec["Entry"] = ent
                break

        if trig_pos is None:
            # Count only completed bars for expiry so live partial bar never expires prematurely
            completed_cnt = sum(1 for dt_i in d_post.index if (is_eod_run or dt_i.date() < today_date))
            if completed_cnt >= max_wait:
                exp_dt = d_post.index[min(max_wait - 1, len(d_post) - 1)]
                rec.update({
                    "Live_LTP": round(float(d_df["Close"].iloc[-1]), 2),
                    "Exit_Date": exp_dt.strftime("%Y-%m-%d"),
                    "Days_Held": 0, "Status": "🚫 NO ENTRY", "Outcome": "EXP", "PnL_Pct": 0.0
                })
                return rec, "EXP", ""
            else:
                cur_p = round(float(d_df["Close"].iloc[-1]), 2)
                rec.update({
                    "Live_LTP": cur_p, "Days_Held": 0,
                    "Status": f"⏳ WAIT ({completed_cnt}/{max_wait}d)", "PnL_Pct": 0.0
                })
                return rec, None, ""
        else:
            rec["Outcome"] = "ACTIVE"
            newly_triggered = True
            active_bars = d_post.iloc[trig_pos + 1:]
            trig_bar = d_post.iloc[trig_pos]
            trig_dt = d_post.index[trig_pos].date()
            bar_done = is_eod_run or (trig_dt < today_date)
            if bar_done and float(trig_bar["Close"]) <= cur_sl:
                pnl_p = round((cur_sl - ent) / ent * 100.0, 2)
                rec.update({
                    "Live_LTP": round(cur_sl, 2), "Exit_Date": trig_dt.strftime("%Y-%m-%d"),
                    "Days_Held": 1, "Status": f"🛑 SL HIT ({trig_dt.strftime('%d-%b')})",
                    "Outcome": "SL", "PnL_Pct": pnl_p
                })
                return rec, "SL", ""

    # Step B: Evaluate ACTIVE bars
    bars_held = 0
    pre_close_msg = ""

    for dt_i, bar in active_bars.iterrows():
        bars_held += 1
        bar_dt = dt_i.date()
        is_today_live_bar = (not is_eod_run) and (bar_dt == today_date)
        hi_v, lo_v, cl_v = float(bar["High"]), float(bar["Low"]), float(bar["Close"])
        days_h = max(1, (bar_dt - ed_ts.date()).days)

        # 1. Stop Loss / Trailing SL hit (Checked live & EOD)
        if lo_v <= cur_sl:
            pnl_p = round((cur_sl - ent) / ent * 100.0, 2)
            if cur_sl > ent:
                rec.update({
                    "SL": round(cur_sl, 2), "Live_LTP": round(cur_sl, 2),
                    "Exit_Date": bar_dt.strftime("%Y-%m-%d"), "Days_Held": days_h,
                    "Status": f"🔒 TRAIL WIN ({bar_dt.strftime('%d-%b')})", "Outcome": "TGT", "PnL_Pct": pnl_p
                })
                return rec, "TGT", ""
            else:
                rec.update({
                    "SL": round(cur_sl, 2), "Live_LTP": round(cur_sl, 2),
                    "Exit_Date": bar_dt.strftime("%Y-%m-%d"), "Days_Held": days_h,
                    "Status": f"🛑 SL HIT ({bar_dt.strftime('%d-%b')})", "Outcome": "SL", "PnL_Pct": pnl_p
                })
                return rec, "SL", ""

        # 2. Larry Connors RSI(2): Close > 5-SMA (Alert at 3:12 PM PRE_CLOSE; Lock at 3:47 PM EOD)
        if "RSI(2)" in su:
            s5 = float(bar.get("SMA_5", 0) or 0)
            if is_today_live_bar:
                if run_mode == "PRE_CLOSE" and ((s5 > 0 and cl_v > s5) or bars_held >= 10):
                    pnl_live = round((cl_v - ent) / ent * 100.0, 2)
                    why = f"LTP ₹{cl_v:.1f} > 5-SMA ₹{s5:.1f}" if (s5 > 0 and cl_v > s5) else "10D Time Stop"
                    pre_close_msg = f"{rec['Symbol']} ({why} | {pnl_live:+.1f}%)"
                continue

            if s5 > 0 and cl_v > s5:
                pnl_p = round((cl_v - ent) / ent * 100.0, 2)
                oc = "TGT" if cl_v >= ent else "SL"
                rec.update({
                    "Target": round(s5, 2), "Live_LTP": round(cl_v, 2),
                    "Exit_Date": bar_dt.strftime("%Y-%m-%d"), "Days_Held": days_h,
                    "Status": f"🎯 5-SMA EXIT ({bar_dt.strftime('%d-%b')})", "Outcome": oc, "PnL_Pct": pnl_p
                })
                return rec, oc, ""
            if bars_held >= 10:
                pnl_p = round((cl_v - ent) / ent * 100.0, 2)
                oc = "TGT" if cl_v >= ent else "SL"
                rec.update({
                    "Live_LTP": round(cl_v, 2), "Exit_Date": bar_dt.strftime("%Y-%m-%d"),
                    "Days_Held": days_h, "Status": f"⏱️ 10D EXIT ({bar_dt.strftime('%d-%b')})",
                    "Outcome": oc, "PnL_Pct": pnl_p
                })
                return rec, oc, ""
            continue

        # 3. Fixed Target hit (Checked live & EOD)
        if hi_v >= tg:
            pnl_p = round((tg - ent) / ent * 100.0, 2)
            rec.update({
                "SL": round(cur_sl, 2), "Live_LTP": round(tg, 2),
                "Exit_Date": bar_dt.strftime("%Y-%m-%d"), "Days_Held": days_h,
                "Status": f"🎯 TGT HIT ({bar_dt.strftime('%d-%b')})", "Outcome": "TGT", "PnL_Pct": pnl_p
            })
            return rec, "TGT", ""

        # 4. Trailing SL Updates (Only on completed daily closes)
        if not is_today_live_bar:
            l10_v = float(bar.get("LOW_10", 0) or 0)
            e10_v = float(bar.get("EMA_10", 0) or 0)
            s20_v = float(bar.get("SMA_20", 0) or 0)
            s50_v = float(bar.get("SMA_50", 0) or 0)
            s150_v = float(bar.get("SMA_150", 0) or 0)

            if "DARVAS" in su and cl_v >= ent * 1.06 and l10_v > 0:
                cur_sl = max(cur_sl, round(l10_v * 0.998, 2))
            elif ("STAGE 2" in su or "WEINSTEIN" in su):
                if s150_v > 0:
                    cur_sl = max(cur_sl, round(s150_v * 0.995, 2))
                if cl_v >= ent * 1.15 and s50_v > 0:
                    cur_sl = max(cur_sl, round(s50_v * 0.995, 2))
            elif any(k in su for k in ("VCP", "ZANGER", "INST")):
                if cl_v >= ent * 1.10:
                    cur_sl = max(cur_sl, round(ent, 2))
                if cl_v >= ent * 1.15:
                    trail_ma = e10_v if ("ZANGER" in su and e10_v > 0) else (s20_v if s20_v > 0 else s50_v)
                    if trail_ma > 0:
                        cur_sl = max(cur_sl, round(trail_ma * 0.995, 2))

    # Still ACTIVE
    cur_p = float(d_df["Close"].iloc[-1])
    days_h = max(0, (eval_ref_dt - ed_ts.date()).days)
    pnl_p = round((cur_p - ent) / ent * 100.0, 2)
    if "RSI(2)" in su and pd.notna(d_df["SMA_5"].iloc[-1]):
        rec["Target"] = round(float(d_df["SMA_5"].iloc[-1]), 2)
    st_lbl = f"🔒 TRAIL ({days_h}d)" if (cur_sl >= ent) else f"🟢 ACTIVE ({days_h}d)"
    rec.update({
        "SL": round(cur_sl, 2), "Live_LTP": round(cur_p, 2),
        "Days_Held": days_h, "Status": st_lbl, "PnL_Pct": pnl_p
    })
    return rec, ("TRIG" if newly_triggered else None), pre_close_msg


def send_telegram_summary(text_msg):
    tok = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    cid = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not tok or not cid:
        return
    try:
        requests.post(
            f"https://api.telegram.org/bot{tok}/sendMessage",
            json={"chat_id": cid, "text": text_msg, "parse_mode": "HTML"},
            timeout=10
        )
    except Exception:
        pass


def main():
    run_mode = get_run_mode()
    today_dt = now_ist().date()
    today_str = today_dt.strftime("%Y-%m-%d")
    now_tm_lbl = now_ist().strftime("%I:%M %p IST")
    is_manual = (os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch")

    ws = connect_sheet()
    vals = ws.get_all_values()
    records = []
    open_pairs = set()
    open_syms = set()

    if vals and len(vals) > 1:
        hdr = vals[0]
        for r in vals[1:]:
            if not r or not any(str(x).strip() for x in r):
                continue
            rd = {hdr[i]: (r[i] if i < len(r) else "") for i in range(len(hdr))}
            ed = str(rd.get("Entry_Date", "")).strip()[:10]
            st_n = str(rd.get("Strategy", "")).strip()
            sy_n = str(rd.get("Symbol", "")).upper().strip()
            if not ed or not st_n or not sy_n:
                continue
            oc = str(rd.get("Outcome", "ACTIVE")).upper().strip() or "ACTIVE"
            rec = {
                "Entry_Date": ed, "Strategy": st_n, "Symbol": sy_n,
                "Side": str(rd.get("Side", "BUY")).upper().strip(),
                "Entry": float(rd.get("Entry", 0) or 0),
                "SL": float(rd.get("SL", 0) or 0),
                "Target": float(rd.get("Target", 0) or 0),
                "Live_LTP": float(rd.get("Live_LTP", 0) or 0),
                "Exit_Date": str(rd.get("Exit_Date", "-")).strip() or "-",
                "Days_Held": int(float(rd.get("Days_Held", 0) or 0)),
                "Status": str(rd.get("Status", "🟢 ACTIVE")).strip(),
                "Outcome": oc,
                "PnL_Pct": float(rd.get("PnL_Pct", 0.0) or 0.0),
            }
            records.append(rec)
            if oc in ("ACTIVE", "WAIT"):
                open_pairs.add((st_n, sy_n))
                open_syms.add(sy_n)

    # Fetch data based on Hybrid Mode
    if run_mode in ("LIVE_INTRADAY", "PRE_CLOSE"):
        if not open_syms:
            print(f"[{run_mode} @ {now_tm_lbl}] No open WAIT/ACTIVE trades to check.")
            return
        df_univ = pd.DataFrame()
        daily_map, latest_mkt_date = fetch_open_only_daily_data(open_syms)
    else:
        df_univ, daily_map, latest_mkt_date = fetch_universe_daily_data(extra_syms=open_syms)
        if df_univ.empty:
            print("No market data fetched. Exiting.")
            return

    entry_date_to_use = latest_mkt_date or today_str
    is_trading_day = (latest_mkt_date == today_str)
    eval_ref_dt = pd.to_datetime(entry_date_to_use).date()

    # 1. Evaluate existing WAIT & ACTIVE trades
    trig_hits, tgt_hits, sl_hits, pre_close_exits = [], [], [], []
    for i, rec in enumerate(records):
        if rec["Outcome"] in ("ACTIVE", "WAIT"):
            upd_rec, evt, pc_msg = evaluate_author_trade(rec, daily_map.get(rec["Symbol"]), eval_ref_dt, run_mode=run_mode)
            records[i] = upd_rec
            if evt == "TRIG":
                trig_hits.append(f"{upd_rec['Symbol']} @₹{upd_rec['Entry']} ({upd_rec['Strategy']})")
            elif evt == "TGT":
                tgt_hits.append(f"{upd_rec['Symbol']} ({upd_rec['Strategy']}, {upd_rec['PnL_Pct']:+.1f}%)")
            elif evt == "SL":
                sl_hits.append(f"{upd_rec['Symbol']} ({upd_rec['Strategy']}, {upd_rec['PnL_Pct']:+.1f}%)")
            if pc_msg:
                pre_close_exits.append(pc_msg)

    # 2. Scan & Lock New Author-Exact Setups ONLY in EOD mode
    new_active, new_wait = [], []
    if run_mode == "EOD" and (is_trading_day or is_manual):
        open_pairs = {(r["Strategy"], r["Symbol"]) for r in records if r["Outcome"] in ("ACTIVE", "WAIT")}
        del_map = fetch_nse_delivery_pct()
        picks = scan_legendary_picks(df_univ, del_map, cap_per_strat=8)
        existing_on_date = {(r["Entry_Date"], r["Strategy"], r["Symbol"]) for r in records}
        for pk in picks:
            pair = (pk["Strategy"], pk["Symbol"])
            if pair in open_pairs or (entry_date_to_use, pk["Strategy"], pk["Symbol"]) in existing_on_date:
                continue
            is_w = (pk["Init_Outcome"] == "WAIT")
            records.append({
                "Entry_Date": entry_date_to_use, "Strategy": pk["Strategy"], "Symbol": pk["Symbol"],
                "Side": "BUY", "Entry": pk["Entry"], "SL": pk["SL"], "Target": pk["Target"],
                "Live_LTP": pk["Entry"], "Exit_Date": "-", "Days_Held": 0,
                "Status": "⏳ WAITING ENTRY" if is_w else "🟢 ACTIVE (0d)",
                "Outcome": pk["Init_Outcome"], "PnL_Pct": 0.0
            })
            open_pairs.add(pair)
            (new_wait if is_w else new_active).append(pk)

    # 3. Save updated rows back to Google Sheet
    out_rows = [LEG_COLS] + [[r.get(c, "") for c in LEG_COLS] for r in records]
    ws.clear()
    try:
        ws.update(range_name="A1", values=out_rows, value_input_option="RAW")
    except TypeError:
        ws.update("A1", out_rows, value_input_option="RAW")

    print(f"[{run_mode} @ {now_tm_lbl}] Trig={len(trig_hits)}, TGT={len(tgt_hits)}, SL={len(sl_hits)}, PreClose5SMA={len(pre_close_exits)}, NewA={len(new_active)}, NewW={len(new_wait)}")

    # 4. Telegram Notifications
    if run_mode in ("LIVE_INTRADAY", "PRE_CLOSE"):
        if trig_hits or tgt_hits or sl_hits or pre_close_exits:
            hdr_lbl = f"🔔 <b>PRE-CLOSE EXIT CHECK ({now_tm_lbl})</b>" if run_mode == "PRE_CLOSE" else f"⚡ <b>LEGENDARY LIVE UPDATE ({now_tm_lbl})</b>"
            lines = [hdr_lbl]
            if pre_close_exits:
                lines.append("🚨 <b>SELL BEFORE 3:30 PM (5-SMA Exit):</b>\n• " + "\n• ".join(pre_close_exits[:10]))
            if trig_hits:
                lines.append("🟢 <b>Buy-Stop Triggered (ACTIVE):</b> " + ", ".join(trig_hits[:8]))
            if tgt_hits:
                lines.append("🎯 <b>Targets / Trail Wins:</b> " + ", ".join(tgt_hits[:8]))
            if sl_hits:
                lines.append("🛑 <b>SL Hits:</b> " + ", ".join(sl_hits[:8]))
            send_telegram_summary("\n".join(lines))
    else:
        if trig_hits or new_active or new_wait or tgt_hits or sl_hits:
            lines = [f"🏆 <b>LEGENDARY SWING EOD ({entry_date_to_use})</b>"]
            if trig_hits:
                lines.append("🟢 <b>Triggered Today:</b> " + ", ".join(trig_hits[:8]))
            if tgt_hits:
                lines.append("🎯 <b>Targets / 5-SMA / Trail Wins:</b> " + ", ".join(tgt_hits[:8]))
            if sl_hits:
                lines.append("🛑 <b>SL Hits:</b> " + ", ".join(sl_hits[:8]))
            if new_active:
                u_a = list(dict.fromkeys([f"{p['Symbol']} @₹{p['Entry']}" for p in new_active]))
                lines.append(f"🆕 <b>EOD Entries ({len(new_active)}):</b> " + ", ".join(u_a[:10]))
            if new_wait:
                u_w = list(dict.fromkeys([f"{p['Symbol']} >₹{p['Entry']}" for p in new_wait]))
                lines.append(f"⏳ <b>Buy-Stop Triggers ({len(new_wait)}):</b> " + ", ".join(u_w[:10]))
            send_telegram_summary("\n".join(lines))


if __name__ == "__main__":
    main()
