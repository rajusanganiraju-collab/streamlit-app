import os
import json
from datetime import datetime, time as dt_time
from zoneinfo import ZoneInfo
import requests
import numpy as np
import pandas as pd
import yfinance as yf
import gspread
from google.oauth2.service_account import Credentials

IST = ZoneInfo("Asia/Kolkata")
GSHEET_NAME = os.environ.get("GSHEET_NAME", "Trading_DB")
WORKSHEET_NAME = "5m_Alerts_History"
HEADERS = [
    "Date", "Lock_Time", "Symbol", "Side", "Strategies",
    "Entry", "SL", "Target", "Live_LTP", "Status", "Outcome", "PnL_Pct"
]

UNIVERSE = [
    "RELIANCE", "TCS", "HDFCBANK", "ICICIBANK", "BHARTIARTL", "INFY", "SBIN", "LICI",
    "HINDUNILVR", "ITC", "LT", "BAJFINANCE", "HCLTECH", "MARUTI", "SUNPHARMA", "ADANIENT",
    "KOTAKBANK", "TITAN", "ONGC", "TATAMOTORS", "NTPC", "AXISBANK", "ADANIPORTS", "ULTRACEMCO",
    "ASIANPAINT", "COALINDIA", "BAJAJFINSV", "WIPRO", "POWERGRID", "M&M", "NESTLEIND", "JSWSTEEL",
    "TATASTEEL", "GRASIM", "SBILIFE", "HDFCLIFE", "TECHM", "HINDALCO", "LTIM", "INDUSINDBK",
    "DIVISLAB", "CIPLA", "DRREDDY", "BPCL", "EICHERMOT", "APOLLOHOSP", "BRITANNIA", "HEROMOTOCO",
    "TATACONSUM", "BAJAJ-AUTO", "HAL", "BEL", "TRENT", "ZOMATO", "VBL", "CHOLAFIN",
    "SIEMENS", "ABB", "DLF", "INDIGO", "BANKBARODA", "PNB", "CANBK", "RECLTD",
    "PFC", "IRCTC", "BHEL", "GAIL", "IOC", "VEDL", "JINDALSTEL", "SAIL",
    "NMDC", "NATIONALUM", "TVSMOTOR", "ASHOKLEY", "MOTHERSON", "BHARATFORG", "CUMMINSIND", "BOSCHLTD",
    "MRF", "APOLLOTYRE", "ASTRAL", "POLYCAB", "HAVELLS", "VOLTAS", "DIXON", "CROMPTON",
    "PIDILITIND", "BERGEPAINT", "GODREJCP", "DABUR", "MARICO", "COLPAL", "TATAPOWER", "NHPC",
    "SJVN", "TORNTPOWER", "CESC", "IGL", "PETRONET", "MGL", "GUJGASLTD", "DEEPAKNTR",
    "SRF", "PIIND", "UPL", "COROMANDEL", "CHAMBLFERT", "NAVINFLUOR", "TATACHEM", "AARTIIND",
    "LUPIN", "AUROPHARMA", "TORNTPHARM", "ALKEM", "BIOCON", "ZYDUSLIFE", "GLENMARK", "LAURUSLABS",
    "MAXHEALTH", "FORTIS", "SYNGENE", "PERSISTENT", "COFORGE", "MPHASIS", "KPITTECH", "TATAELXSI",
    "OFSS", "LTTS", "INFOEDGE", "NAUKRI", "PAYTM", "POLICYBZR", "DELHIVERY", "IRFC",
    "RVNL", "MAZDOCK", "COCHINSHIP", "BDL", "SOLARINDS", "TIINDIA", "ESCORTS", "EXIDEIND",
    "AMARAJABAT", "BALKRISIND", "SHRIRAMFIN", "MUTHOOTFIN", "MANAPPURAM", "LICHSGFIN", "ABCAPITAL", "LTF",
    "IDFCFIRSTB", "FEDERALBNK", "AUBANK", "BANDHANBNK", "RBLBANK", "ICICIGI", "ICICIPRULI", "SBICARD",
    "HDFCAMC", "CDSL", "MCX", "BSE", "ANGELONE", "CAMS", "KFINTECH", "PRESTIGE",
    "GODREJPROP", "OBEROIRLTY", "LODHA", "PHOENIXLTD", "BRIGADE", "INDHOTEL", "JUBLFOOD", "DEVYANI",
    "PAGEIND", "ABFRL", "BATAINDIA", "METROBRAND", "KALYANKJIL", "TITAGARH", "CONCOR", "GMRINFRA"
]


def now_ist():
    return datetime.now(IST)


def send_telegram(msg_text):
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        print("[Telegram] Missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID")
        return
    try:
        url = f"https://api.telegram.org/bot{token}/sendMessage"
        resp = requests.post(
            url,
            json={"chat_id": chat_id, "text": msg_text, "parse_mode": "HTML"},
            timeout=10
        )
        print(f"[Telegram] Status: {resp.status_code}")
    except Exception as e:
        print(f"[Telegram Warning] {e}")


def get_worksheet():
    sa_raw = (os.environ.get("GCP_SERVICE_ACCOUNT") or os.environ.get("GCP_CREDENTIALS") or "").strip()
    if not sa_raw:
        raise RuntimeError("Missing GCP_SERVICE_ACCOUNT / GCP_CREDENTIALS secret!")
    sa_info = json.loads(sa_raw)
    scopes = [
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive"
    ]
    creds = Credentials.from_service_account_info(sa_info, scopes=scopes)
    gc = gspread.authorize(creds)
    sh = gc.open(GSHEET_NAME)
    try:
        ws = sh.worksheet(WORKSHEET_NAME)
    except gspread.WorksheetNotFound:
        ws = sh.add_worksheet(title=WORKSHEET_NAME, rows=2000, cols=len(HEADERS))
        ws.append_row(HEADERS)
    return ws


def load_sheet_records(ws, today_str):
    vals = ws.get_all_values()
    if not vals or len(vals) <= 1:
        return [], {}
    hdr = vals[0]
    other_rows = []
    today_map = {}
    for r in vals[1:]:
        if not r or not r[0]:
            continue
        row_dict = {hdr[i]: (r[i] if i < len(r) else "") for i in range(len(hdr))}
        dt_s = str(row_dict.get("Date", "")).strip()[:10]
        sym_s = str(row_dict.get("Symbol", "")).strip().upper()
        if not dt_s or not sym_s:
            continue
        if dt_s == today_str:
            st_txt = str(row_dict.get("Status", ""))
            oc_txt = str(row_dict.get("Outcome", ""))
            triggered = ("WAITING" not in st_txt) and ("NO ENTRY" not in st_txt) and (oc_txt not in ("WAIT", "EXP"))
            today_map[sym_s] = {
                "Date": dt_s,
                "Lock_Time": str(row_dict.get("Lock_Time", "09:20 AM")),
                "Symbol": sym_s,
                "Side": str(row_dict.get("Side", "BUY")).upper(),
                "Strategies": str(row_dict.get("Strategies", "")),
                "Entry": float(row_dict.get("Entry", 0) or 0),
                "SL": float(row_dict.get("SL", 0) or 0),
                "Target": float(row_dict.get("Target", 0) or 0),
                "Live_LTP": float(row_dict.get("Live_LTP", 0) or 0),
                "Status": st_txt,
                "Outcome": oc_txt,
                "PnL_Pct": float(row_dict.get("PnL_Pct", 0) or 0),
                "_triggered": triggered
            }
        else:
            other_rows.append([row_dict.get(h, "") for h in HEADERS])
    return other_rows, today_map


def save_sheet_records(ws, other_rows, today_map):
    today_str = now_ist().strftime("%Y-%m-%d")
    latest_other, latest_today = load_sheet_records(ws, today_str)

    merged_today = dict(latest_today)
    for sym_s, item in today_map.items():
        if sym_s in merged_today:
            if merged_today[sym_s].get("Outcome") not in ("TGT", "SL", "EOD", "EXP"):
                merged_today[sym_s] = item
        else:
            merged_today[sym_s] = item

    all_rows = [HEADERS] + latest_other
    for sym_s, item in merged_today.items():
        all_rows.append([
            item["Date"],
            item["Lock_Time"],
            item["Symbol"],
            item["Side"],
            item["Strategies"],
            round(float(item["Entry"]), 2),
            round(float(item["SL"]), 2),
            round(float(item["Target"]), 2),
            round(float(item["Live_LTP"]), 2),
            item["Status"],
            item["Outcome"],
            round(float(item["PnL_Pct"]), 2)
        ])
    try:
        ws.update(range_name="A1", values=all_rows, value_input_option="USER_ENTERED")
    except TypeError:
        ws.update("A1", all_rows, value_input_option="USER_ENTERED")


def fix_ist_index(df):
    if df is None or df.empty:
        return pd.DataFrame()
    d = df.copy()
    if isinstance(d.columns, pd.MultiIndex):
        d.columns = d.columns.get_level_values(0)
    if d.index.tz is None:
        d.index = d.index.tz_localize("UTC").tz_convert(IST)
    else:
        d.index = d.index.tz_convert(IST)
    return d


def fetch_market_data():
    tickers = [f"{s}.NS" for s in UNIVERSE]
    df_5m_all = yf.download(tickers, period="2d", interval="5m", group_by="ticker", progress=False, threads=True)
    df_1d_all = yf.download(tickers, period="15d", interval="1d", group_by="ticker", progress=False, threads=True)
    df_nifty = yf.download("^NSEI", period="2d", interval="5m", progress=False)
    return df_5m_all, df_1d_all, fix_ist_index(df_nifty)


def evaluate_existing_alerts(today_map, df_5m_all, today_str, now_dt):
    is_eod_now = now_dt.time() >= dt_time(15, 15)

    for sym, item in today_map.items():
        ft = f"{sym}.NS"
        try:
            raw_5m = df_5m_all[ft].dropna(subset=["Close"])
        except Exception:
            continue
        d5 = fix_ist_index(raw_5m)
        d5_today = d5[d5.index.strftime("%Y-%m-%d") == today_str]
        if d5_today.empty:
            continue

        cur_p = round(float(d5_today["Close"].iloc[-1]), 2)
        item["Live_LTP"] = cur_p

        if item["Outcome"] in ("TGT", "SL", "EOD", "EXP"):
            continue

        ent = float(item["Entry"])
        sl = float(item["SL"])
        tg = float(item["Target"])
        is_b = (item["Side"] == "BUY")

        try:
            lt_dt = pd.to_datetime(item["Lock_Time"], format="%I:%M %p")
            lt_mins = lt_dt.hour * 60 + lt_dt.minute
            bar_mins = d5_today.index.hour * 60 + d5_today.index.minute
            d5_post = d5_today[bar_mins >= lt_mins]
        except Exception:
            d5_post = d5_today

        if d5_post.empty:
            d5_post = d5_today

        if not item["_triggered"]:
            fill_bars = d5_post[d5_post["Low"] <= ent] if is_b else d5_post[d5_post["High"] >= ent]
            if not fill_bars.empty:
                item["_triggered"] = True
                d5_post = d5_post[d5_post.index >= fill_bars.index[0]]

        if item["_triggered"]:
            if is_b:
                t_bars = d5_post[d5_post["High"] >= tg]
                s_bars = d5_post[d5_post["Low"] <= sl]
            else:
                t_bars = d5_post[d5_post["Low"] <= tg]
                s_bars = d5_post[d5_post["High"] >= sl]

            tgt_ts = t_bars.index[0] if not t_bars.empty else None
            sl_ts = s_bars.index[0] if not s_bars.empty else None

            if tgt_ts is not None and (sl_ts is None or tgt_ts <= sl_ts):
                hit_tm = tgt_ts.strftime("%I:%M %p")
                item["Status"] = f"🎯 TGT HIT ({hit_tm})"
                item["Outcome"] = "TGT"
                pnl = ((tg - ent) / ent * 100.0) if is_b else ((ent - tg) / ent * 100.0)
                item["PnL_Pct"] = round(pnl, 2)
                send_telegram(f"🎯 <b>TARGET HIT: {sym}</b> ({item['Side']})\nEntry: ₹{ent} | TGT: ₹{tg}\nP&L: <b>{pnl:+.2f}%</b> at {hit_tm}")
            elif sl_ts is not None:
                hit_tm = sl_ts.strftime("%I:%M %p")
                item["Status"] = f"🛑 SL HIT ({hit_tm})"
                item["Outcome"] = "SL"
                pnl = ((sl - ent) / ent * 100.0) if is_b else ((ent - sl) / ent * 100.0)
                item["PnL_Pct"] = round(pnl, 2)
                send_telegram(f"🛑 <b>SL HIT: {sym}</b> ({item['Side']})\nEntry: ₹{ent} | SL: ₹{sl}\nP&L: <b>{pnl:+.2f}%</b> at {hit_tm}")
            elif is_eod_now:
                item["Status"] = "🔒 EOD CLOSE (03:15 PM)"
                item["Outcome"] = "EOD"
                pnl = ((cur_p - ent) / ent * 100.0) if is_b else ((ent - cur_p) / ent * 100.0)
                item["PnL_Pct"] = round(pnl, 2)
            else:
                item["Status"] = "🟢 ACTIVE" if is_b else "🔴 ACTIVE"
                item["Outcome"] = "ACTIVE"
                pnl = ((cur_p - ent) / ent * 100.0) if is_b else ((ent - cur_p) / ent * 100.0)
                item["PnL_Pct"] = round(pnl, 2)
        else:
            if is_eod_now:
                item["Status"] = "🚫 NO ENTRY"
                item["Outcome"] = "EXP"
                item["PnL_Pct"] = 0.0
            else:
                item["Status"] = "⏳ WAITING ENTRY"
                item["Outcome"] = "WAIT"
                item["PnL_Pct"] = 0.0


def detect_10ema_onesided_trend(d5_tod, is_b, ltp, vwap, ema10, ema10_slope_pct):
    """Rolling last-10-bar window (min 3 bars) to catch GRASIM/CROMPTON/AXISBANK one-sided runs."""
    if len(d5_tod) < 3 or vwap <= 0 or ema10 <= 0:
        return False

    tp_s = (d5_tod["High"] + d5_tod["Low"] + d5_tod["Close"]) / 3.0
    vol_s = d5_tod["Volume"].fillna(0.0)
    vwap_s = ((tp_s * vol_s).cumsum() / vol_s.cumsum().replace(0, np.nan)).fillna(tp_s)
    ema10_s = d5_tod["Close"].ewm(span=10, adjust=False).mean()

    rec_bars = d5_tod.tail(10)
    rec_vwap = vwap_s.tail(10)
    rec_ema = ema10_s.tail(3)

    if is_b:
        abv_vwap_ratio = float((rec_bars["Close"] > rec_vwap).mean())
        last3_abv_ema = bool((rec_bars["Close"].tail(3) > rec_ema).all())
        day_hi = float(d5_tod["High"].max())
        near_ema_or_hi = (ltp <= ema10 * 1.006) or (ltp >= day_hi * 0.996)
        return (abv_vwap_ratio >= 0.80) and last3_abv_ema and (ema10_slope_pct >= 0.08) and near_ema_or_hi
    else:
        blw_vwap_ratio = float((rec_bars["Close"] < rec_vwap).mean())
        last3_blw_ema = bool((rec_bars["Close"].tail(3) < rec_ema).all())
        day_lo = float(d5_tod["Low"].min())
        near_ema_or_lo = (ltp >= ema10 * 0.994) or (ltp <= day_lo * 1.004)
        return (blw_vwap_ratio >= 0.80) and last3_blw_ema and (ema10_slope_pct <= -0.08) and near_ema_or_lo


def scan_new_5m_alerts(today_map, df_5m_all, df_1d_all, df_nifty, today_str, now_dt):
    now_t = now_dt.time()
    if not (dt_time(10, 0) <= now_t <= dt_time(14, 0)):
        return
    if len(today_map) >= 8:
        return

    nifty_c = 0.0
    if not df_nifty.empty:
        n_prev = df_nifty[df_nifty.index.strftime("%Y-%m-%d") < today_str]
        n_tod = df_nifty[df_nifty.index.strftime("%Y-%m-%d") == today_str]
        if not n_prev.empty and not n_tod.empty:
            p_close = float(n_prev["Close"].iloc[-1])
            c_close = float(n_tod["Close"].iloc[-1])
            if p_close > 0:
                nifty_c = (c_close - p_close) / p_close * 100.0

    mins_elapsed = max(10, (now_dt.hour * 60 + now_dt.minute) - 555)
    time_frac = min(1.0, mins_elapsed / 375.0)
    min_vol_x = 1.8 if now_t <= dt_time(10, 45) else 1.35

    metrics = []
    above_vwap_cnt = 0
    valid_cnt = 0

    for sym in UNIVERSE:
        ft = f"{sym}.NS"
        try:
            raw_5m = df_5m_all[ft].dropna(subset=["Close"])
            raw_1d = df_1d_all[ft].dropna(subset=["Close"])
        except Exception:
            continue
        if len(raw_1d) < 8:
            continue

        d5 = fix_ist_index(raw_5m)
        d5_tod = d5[d5.index.strftime("%Y-%m-%d") == today_str]
        if len(d5_tod) < 3:
            continue

        d1_prev = raw_1d[raw_1d.index.strftime("%Y-%m-%d") < today_str]
        if len(d1_prev) < 7:
            continue

        prev_close = float(d1_prev["Close"].iloc[-1])
        pdh = float(d1_prev["High"].iloc[-1])
        pdl = float(d1_prev["Low"].iloc[-1])
        avg_vol_10d = float(d1_prev["Volume"].tail(10).mean())

        ranges_7d = (d1_prev["High"].tail(7) - d1_prev["Low"].tail(7)).values
        is_nr7 = bool(ranges_7d[-1] <= np.min(ranges_7d))

        ltp = float(d5_tod["Close"].iloc[-1])
        day_open = float(d5_tod["Open"].iloc[0])
        day_high = float(d5_tod["High"].max())
        day_low = float(d5_tod["Low"].min())
        cum_vol = float(d5_tod["Volume"].sum())

        if prev_close <= 0 or avg_vol_10d <= 0 or ltp < 50:
            continue

        day_c = (ltp - prev_close) / prev_close * 100.0
        vol_x = (cum_vol / time_frac) / avg_vol_10d

        tp = (d5_tod["High"] + d5_tod["Low"] + d5_tod["Close"]) / 3.0
        vwap = float((tp * d5_tod["Volume"]).sum() / max(1.0, cum_vol))

        ema10_series = d5_tod["Close"].ewm(span=10, adjust=False).mean()
        ema10 = float(ema10_series.iloc[-1])
        ema10_prev3 = float(ema10_series.iloc[-4]) if len(ema10_series) >= 4 else float(ema10_series.iloc[0])
        ema10_slope_pct = ((ema10 - ema10_prev3) / ema10_prev3 * 100.0) if ema10_prev3 > 0 else 0.0

        tr = pd.concat([
            d5_tod["High"] - d5_tod["Low"],
            (d5_tod["High"] - d5_tod["Close"].shift(1)).abs(),
            (d5_tod["Low"] - d5_tod["Close"].shift(1)).abs()
        ], axis=1).max(axis=1)
        atr13 = float(tr.rolling(13, min_periods=2).mean().iloc[-1])

        valid_cnt += 1
        if ltp > vwap:
            above_vwap_cnt += 1

        metrics.append({
            "sym": sym, "ltp": ltp, "prev_close": prev_close, "day_c": day_c,
            "day_open": day_open, "day_high": day_high, "day_low": day_low,
            "vwap": vwap, "ema10": ema10, "ema10_slope_pct": ema10_slope_pct,
            "atr13": atr13, "vol_x": vol_x, "pdh": pdh, "pdl": pdl,
            "is_nr7": is_nr7, "d5": d5_tod
        })

    if valid_cnt == 0:
        return

    breadth_pct = (above_vwap_cnt / valid_cnt) * 100.0
    print(f"[Scan] Valid: {valid_cnt} | Breadth: {breadth_pct:.1f}% | Nifty: {nifty_c:+.2f}%")
    allow_buy = breadth_pct >= 58.0
    allow_sell = breadth_pct <= 42.0
    if not allow_buy and not allow_sell:
        return

    candidates = []
    for m in metrics:
        sym = m["sym"]
        if sym in today_map:
            continue

        ltp = m["ltp"]
        day_c = m["day_c"]
        vol_x = m["vol_x"]
        vwap = m["vwap"]
        ema10 = m["ema10"]
        d5 = m["d5"]

        if vol_x < min_vol_x or abs(day_c) < 1.0:
            continue
        if abs(day_c) < max(1.0, abs(nifty_c) * 1.25):
            continue

        is_b = (day_c > 0) and allow_buy and (ltp > vwap) and (ltp > ema10)
        is_s = (day_c < 0) and allow_sell and (ltp < vwap) and (ltp < ema10)
        if not is_b and not is_s:
            continue

        last_bar = d5.iloc[-1]
        prev_bar = d5.iloc[-2]
        bar_rng = max(0.01, float(last_bar["High"] - last_bar["Low"]))
        bar_vol_avg = float(d5["Volume"].tail(12).mean())

        if bar_vol_avg <= 0 or float(last_bar["Volume"]) < bar_vol_avg * 1.15:
            continue
        if is_b and m["ema10_slope_pct"] < 0.06:
            continue
        if is_s and m["ema10_slope_pct"] > -0.06:
            continue

        matched = []

        # 1. One-Sided 10-EMA Trend
        is_10ema_trend = detect_10ema_onesided_trend(d5, is_b, ltp, vwap, ema10, m["ema10_slope_pct"])
        if is_10ema_trend:
            matched.append("🌊 10EMA-Trend")

        # 2. Order-Flow Sniper
        if is_b and (last_bar["Close"] - last_bar["Low"]) / bar_rng >= 0.70 and last_bar["Volume"] >= bar_vol_avg * 1.25:
            matched.append("🎯 Sniper")
        elif is_s and (last_bar["High"] - last_bar["Close"]) / bar_rng >= 0.70 and last_bar["Volume"] >= bar_vol_avg * 1.25:
            matched.append("🎯 Sniper")

        # 3. 5m CVD Flip
        if is_b and prev_bar["Close"] < prev_bar["Open"] and last_bar["Close"] > prev_bar["High"]:
            matched.append("🔬 CVD-Flip BUY")
        elif is_s and prev_bar["Close"] > prev_bar["Open"] and last_bar["Close"] < prev_bar["Low"]:
            matched.append("🔬 CVD-Flip SELL")

        # 4. VWAP Cross
        if is_b and prev_bar["Close"] <= vwap and ltp > vwap:
            matched.append("⚡ VWAP-Cross")
        elif is_s and prev_bar["Close"] >= vwap and ltp < vwap:
            matched.append("⚡ VWAP-Cross")

        # 5. 1-Hr ORB (Active till 11:30 AM to capture 10 AM policy/news breakouts)
        if len(d5) > 12 and now_t <= dt_time(11, 30):
            orb_h = float(d5["High"].iloc[:12].max())
            orb_l = float(d5["Low"].iloc[:12].min())
            if is_b and ltp > orb_h:
                matched.append("🔥 1Hr-ORB")
            elif is_s and ltp < orb_l:
                matched.append("🔥 1Hr-ORB")

        # 6. NR7 Breakout
        if m["is_nr7"]:
            if is_b and ltp > m["pdh"]:
                matched.append("💎 NR7-BO")
            elif is_s and ltp < m["pdl"]:
                matched.append("💎 NR7-BO")

        # 7. Gap & Go (SELL-side only)
        gap_pct = (m["day_open"] - m["prev_close"]) / m["prev_close"] * 100.0
        if is_s and gap_pct <= -0.8 and ltp <= m["day_open"] and now_t <= dt_time(11, 0):
            matched.append("🩸 Gap&Go")

        # 8. PDH / PDL Breakout (All-day till 1:45 PM)
        if is_b and ltp > m["pdh"]:
            matched.append("💥 PDH-BO")
        elif (
            is_s
            and ltp < m["pdl"]
            and ltp <= vwap * 0.997
            and last_bar["High"] <= vwap * 1.001
            and ((last_bar["High"] - last_bar["Close"]) / bar_rng >= 0.58)
        ):
            matched.append("💥 PDL-BO")

        # 9. Dip-Bounce / Rally-Reject
        if is_b and last_bar["Low"] <= ema10 * 1.003 and ltp > ema10:
            matched.append("🪃 Dip-Bounce")
        elif is_s and last_bar["High"] >= ema10 * 0.997 and ltp < ema10:
            matched.append("🪃 Rally-Reject")

        # Restored Proven 2-Strategy Rule (3 strategies in 9:20-9:30 AM opening noise)
        if now_t < dt_time(9, 30):
            if len(matched) < 3 or not (any("Sniper" in s for s in matched) and any("VWAP-Cross" in s for s in matched)):
                continue
        # 10. 🤖 All Moves (AI 70%+)
            _open_drv = (abs(op - lo) < ltp * 0.003) if is_b else (abs(op - hi) < ltp * 0.003)
            _ai_m_prob = 25 + (20 if vol_x >= 1.2 else 0) + (30 if (bull_p if is_b else bear_p) >= 75 else 0) + (25 if _open_drv else 0)
            if _ai_m_prob >= 70:
                matched.append("🤖All-Moves"); bonus_prob += 5
        elif len(matched) < 2:
            continue

        prob = min(99, int(84 + len(matched) * 3 + min(6, vol_x)))
        if prob < 90:
            continue

        has_direct = any(k in " ".join(matched) for k in ("1Hr-ORB", "NR7-BO", "PDH-BO", "PDL-BO", "Gap&Go", "10EMA-Trend"))
        if has_direct:
            entry_p = round(ltp, 2)
            triggered = True
        else:
            pb_lvl = round(max(ema10, vwap), 2) if is_b else round(min(ema10, vwap), 2)
            if (is_b and ltp <= pb_lvl * 1.003) or (is_s and ltp >= pb_lvl * 0.997):
                entry_p = round(ltp, 2)
                triggered = True
            else:
                entry_p = pb_lvl
                triggered = False

        atr_dist = max(m["atr13"] * 1.35, entry_p * 0.004)
        atr_dist = min(atr_dist, entry_p * 0.014)
        if is_b:
            swing_l = float(d5["Low"].tail(5).min())
            sl_ref = min(entry_p - atr_dist, swing_l * 0.999)
            if is_10ema_trend:
                sl_ref = min(sl_ref, ema10 - (0.5 * m["atr13"]))
            sl_p = max(round(sl_ref, 2), round(entry_p * 0.986, 2))
            risk = max(entry_p * 0.004, entry_p - sl_p)
            tg_p = round(entry_p + risk * 2.2, 2)
        else:
            swing_h = float(d5["High"].tail(5).max())
            sl_ref = max(entry_p + atr_dist, swing_h * 1.001)
            if is_10ema_trend:
                sl_ref = max(sl_ref, ema10 + (0.5 * m["atr13"]))
            sl_p = min(round(sl_ref, 2), round(entry_p * 1.014, 2))
            risk = max(entry_p * 0.004, sl_p - entry_p)
            tg_p = round(entry_p - risk * 2.2, 2)

        lead_tag = "🌊 10EMA-Trend" if is_10ema_trend else "🎯 Sniper"
        other_tags = [s.split(" ", 1)[-1] for s in matched if "10EMA-Trend" not in s and "Sniper" not in s][:2]
        strat_summary = f"{lead_tag}({prob}%)" + ((" + " + " + ".join(other_tags)) if other_tags else "")

        score = prob * 10 + len(matched) * 5 + vol_x + abs(day_c)
        candidates.append({
            "score": score,
            "Date": today_str,
            "Lock_Time": now_dt.strftime("%I:%M %p"),
            "Symbol": sym,
            "Side": "BUY" if is_b else "SELL",
            "Strategies": strat_summary,
            "Entry": entry_p,
            "SL": sl_p,
            "Target": tg_p,
            "Live_LTP": round(ltp, 2),
            "Status": ("🟢 ACTIVE" if is_b else "🔴 ACTIVE") if triggered else "⏳ WAITING ENTRY",
            "Outcome": "ACTIVE" if triggered else "WAIT",
            "PnL_Pct": 0.0,
            "_triggered": triggered
        })

    slots_left = max(0, 8 - len(today_map))
    top_picks = sorted(candidates, key=lambda x: x["score"], reverse=True)[:min(2, slots_left)]
    print(f"[Scan] Qualified: {len(candidates)} | Locked Now: {len(top_picks)}")

    for pk in top_picks:
        sym = pk["Symbol"]
        today_map[sym] = pk
        send_telegram(
            f"🔔 <b>5m ALERT: {sym} ({pk['Side']})</b>\n"
            f"⏰ Time: {pk['Lock_Time']} | {pk['Status']}\n"
            f"💰 Entry: <b>₹{pk['Entry']}</b>\n"
            f"🛑 SL: <b>₹{pk['SL']}</b> | 🎯 TGT: <b>₹{pk['Target']}</b>\n"
            f"⚡ Setups: {pk['Strategies']}"
        )


def main():
    now_dt = now_ist()
    if now_dt.weekday() >= 5:
        print("Weekend — skipping scan.")
        return
    if not (dt_time(9, 15) <= now_dt.time() <= dt_time(15, 25)):
        print(f"Outside market hours ({now_dt.strftime('%H:%M IST')}) — skipping scan.")
        return

    today_str = now_dt.strftime("%Y-%m-%d")
    ws = get_worksheet()
    other_rows, today_map = load_sheet_records(ws, today_str)
    df_5m_all, df_1d_all, df_nifty = fetch_market_data()

    if today_map:
        evaluate_existing_alerts(today_map, df_5m_all, today_str, now_dt)

    scan_new_5m_alerts(today_map, df_5m_all, df_1d_all, df_nifty, today_str, now_dt)
    save_sheet_records(ws, other_rows, today_map)
    print(f"[{now_dt.strftime('%H:%M:%S IST')}] Synced {len(today_map)} alerts for {today_str}.")


if __name__ == "__main__":
    main()
