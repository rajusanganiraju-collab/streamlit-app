import os
import json
import urllib.parse
import xml.etree.ElementTree as ET
import concurrent.futures
from email.utils import parsedate_to_datetime
import requests
import numpy as np
import pandas as pd
import yfinance as yf
import gspread
from google.oauth2.service_account import Credentials
from datetime import datetime, time as dt_time
from zoneinfo import ZoneInfo

# =========================================================
# 1. UNIVERSE & CONSTANTS
# =========================================================
NIFTY_50 = [
    "ADANIENT", "ADANIPORTS", "APOLLOHOSP", "ASIANPAINT", "AXISBANK",
    "BAJAJ-AUTO", "BAJFINANCE", "BAJAJFINSV", "BEL", "BPCL",
    "BHARTIARTL", "BRITANNIA", "CIPLA", "COALINDIA", "DRREDDY",
    "EICHERMOT", "ETERNAL", "GRASIM", "HCLTECH", "HDFCBANK",
    "HDFCLIFE", "HEROMOTOCO", "HINDALCO", "HINDUNILVR", "ICICIBANK",
    "ITC", "INDUSINDBK", "INFY", "JSWSTEEL", "KOTAKBANK",
    "LT", "M&M", "MARUTI", "NTPC", "NESTLEIND",
    "ONGC", "POWERGRID", "RELIANCE", "SBILIFE", "SHRIRAMFIN",
    "SBIN", "SUNPHARMA", "TCS", "TATACONSUM", "TATASTEEL",
    "TECHM", "TITAN", "TRENT", "ULTRACEMCO", "WIPRO"
]

FNO_STOCKS = [
    "AARTIIND", "ABB", "ABBOTINDIA", "ABCAPITAL", "ABFRL", "ACC", "ADANIENSOL", "ADANIENT", "ADANIPORTS",
    "ALKEM", "AMBUJACEM", "ANGELONE", "APOLLOHOSP", "APOLLOTYRE", "ASHOKLEY", "ASIANPAINT", "ASTRAL", "ATUL",
    "AUBANK", "AUROPHARMA", "AXISBANK", "BAJAJ-AUTO", "BAJAJFINSV", "BAJFINANCE", "BALKRISIND", "BALRAMCHIN",
    "BANDHANBNK", "BANKBARODA", "BATAINDIA", "BEL", "BERGEPAINT", "BHARATFORG", "BHARTIARTL", "BHEL", "BIOCON",
    "BOSCHLTD", "BPCL", "BRITANNIA", "BSE", "CANBK", "CANFINHOME", "CDSL", "CHAMBLFERT", "CHOLAFIN", "CIPLA",
    "COALINDIA", "COFORGE", "COLPAL", "CONCOR", "COROMANDEL", "CROMPTON", "CUB", "CUMMINSIND", "DABUR", "DALBHARAT",
    "DEEPAKNTR", "DIVISLAB", "DIXON", "DLF", "DRREDDY", "EICHERMOT", "ESCORTS", "EXIDEIND", "FEDERALBNK", "GAIL",
    "GLENMARK", "GMRAIRPORT", "GNFC", "GODREJCP", "GODREJPROP", "GRANULES", "GRASIM", "HAL", "HAVELLS",
    "HCLTECH", "HDFCAMC", "HDFCBANK", "HDFCLIFE", "HEROMOTOCO", "HINDALCO", "HINDCOPPER", "HINDPETRO", "HINDUNILVR",
    "HUDCO", "ICICIBANK", "ICICIGI", "ICICILIFE", "IDEA", "IDFCFIRSTB", "IEX", "IGL", "INDHOTEL", "INDIACEM",
    "INDIAMART", "INDIGO", "INDUSINDBK", "INDUSTOWER", "INFY", "IOC", "IPCALAB", "IRCTC", "IRFC", "ITC", "JINDALSTEL",
    "JSWSTEEL", "JUBLFOOD", "KOTAKBANK", "LALPATHLAB", "LAURUSLABS", "LICHSGFIN", "LT", "LTTS", "LUPIN",
    "M&M", "M&MFIN", "MANAPPURAM", "MARICO", "MARUTI", "MCX", "METROPOLIS", "MFSL", "MGL", "MOTHERSON", "MPHASIS",
    "MRF", "MUTHOOTFIN", "NATIONALUM", "NAUKRI", "NAVINFLUOR", "NCC", "NESTLEIND", "NMDC", "NTPC", "OBEROIRLTY",
    "OFSS", "ONGC", "PAGEIND", "PERSISTENT", "PETRONET", "PFC", "PIDILITIND", "PIIND", "PNB", "POLYCAB",
    "POWERGRID", "PRESTIGE", "PVRINOX", "RAMCOCEM", "RBLBANK", "RECLTD", "RELIANCE", "SAIL", "SBICARD", "SBILIFE",
    "SBIN", "SHREECEM", "SHRIRAMFIN", "SIEMENS", "SRF", "SUNPHARMA", "SUNTV", "SYNGENE", "TATACHEM", "TATACOMM",
    "TATACONSUM", "TATAPOWER", "TATASTEEL", "TCS", "TECHM", "TITAN", "TORNTPHARM", "TRENT", "TVSMOTOR",
    "UBL", "ULTRACEMCO", "UPL", "VEDL", "VOLTAS", "WIPRO", "ZEEL", "ETERNAL", "ZYDUSLIFE",
    "COCHINSHIP", "IREDA", "KALYANKJIL", "KPITTECH", "LODHA", "MAXHEALTH", "MAZDOCK",
    "NHPC", "OIL", "PAYTM", "PHOENIXLTD", "POONAWALLA", "RVNL", "SJVN",
    "SONACOMS", "SUPREMEIND", "TATAELXSI", "TORNTPOWER", "UNIONBANK", "YESBANK"
]

SKIP_BAD = {"PBFINTECH", "GUJGASLTD", "TVSHLDGS", "PEL", "LTIM", "JCHAC", "TIDEWATER", "TATAMOTORS"}
SHEET_COLS = [
    "Date", "Signal_Time", "Strategy", "Symbol", "Side",
    "Entry", "SL", "Target", "Exit_Price", "Status", "Outcome", "PnL_Pct"
]
PER_STRAT_CAP = 12
MAX_VWAP_CHASE_PCT = 1.8  # VWAP nundi > 1.8% dooram vellipoyina late stocks skip


def now_ist():
    return datetime.now(ZoneInfo("Asia/Kolkata")).replace(tzinfo=None)


def is_market_open(n=None):
    n = n or now_ist()
    return n.weekday() < 5 and dt_time(9, 15) <= n.time() <= dt_time(15, 35)


def get_minutes_passed(n=None):
    n = n or now_ist()
    if n.weekday() >= 5 or n.time() < dt_time(9, 15) or n.time() > dt_time(15, 30):
        return 375
    open_t = n.replace(hour=9, minute=15, second=0, microsecond=0)
    return min(375, max(1, int((n - open_t).total_seconds() / 60)))


# =========================================================
# 2. GOOGLE SHEETS CONNECTION
# =========================================================
def connect_ai_sheet():
    raw_creds = os.environ.get("GCP_SERVICE_ACCOUNT", "").strip()
    if not raw_creds:
        raise RuntimeError("GCP_SERVICE_ACCOUNT secret ledu!")
    creds_dict = json.loads(raw_creds)
    scopes = ["https://www.googleapis.com/auth/spreadsheets", "https://www.googleapis.com/auth/drive"]
    creds = Credentials.from_service_account_info(creds_dict, scopes=scopes)
    client = gspread.authorize(creds)
    sh = client.open("Trading_DB")
    try:
        ws = sh.worksheet("AI_Strategy_Tracker")
    except Exception:
        ws = sh.add_worksheet(title="AI_Strategy_Tracker", rows=2000, cols=14)
        ws.update([SHEET_COLS])
    return ws


# =========================================================
# 3. MARKET DATA FETCHERS
# =========================================================
def fetch_tv_live_quotes(syms_set):
    out = {}
    minutes = get_minutes_passed()
    payload = {
        "filter": [{"left": "exchange", "operation": "equal", "right": "NSE"}],
        "options": {"lang": "en"},
        "markets": ["india"],
        "symbols": {"query": {"types": []}},
        "columns": ["name", "close", "open", "high", "low", "change", "change_abs", "volume", "average_volume_10d_calc"],
        "sort": {"sortBy": "volume", "sortOrder": "desc"},
        "range": [0, 2500],
    }
    try:
        r = requests.post(
            "https://scanner.tradingview.com/india/scan",
            json=payload,
            headers={"User-Agent": "Mozilla/5.0", "Content-Type": "application/json"},
            timeout=10,
        )
        if r.status_code == 200:
            for item in r.json().get("data", []):
                d = item.get("d", [])
                if len(d) >= 9 and d[0] and d[1] is not None:
                    sym = str(d[0]).upper().strip()
                    if sym not in syms_set:
                        continue
                    ltp = float(d[1])
                    op = float(d[2]) if d[2] is not None else ltp
                    hi = float(d[3]) if d[3] is not None else ltp
                    lo = float(d[4]) if d[4] is not None else ltp
                    vx = 1.0
                    if d[7] and d[8] and float(d[8]) > 0:
                        vx = round(float(d[7]) / ((float(d[8]) / 375.0) * minutes), 1)
                    out[sym] = {"P": ltp, "O": op, "H": hi, "L": lo, "VolX": vx}
    except Exception as e:
        print(f"TV quote warning: {e}")
    return out


def fetch_nse_oi_spurts():
    """NSE Live OI Spurts (+8% Buildup) — fail-safe if NSE blocks cloud IP."""
    oi_map = {}
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": "https://www.nseindia.com/market-data/oi-spurts",
        "X-Requested-With": "XMLHttpRequest",
    }
    try:
        sess = requests.Session()
        sess.get("https://www.nseindia.com/market-data/oi-spurts", headers=headers, timeout=4)
        r = sess.get("https://www.nseindia.com/api/live-analysis-oi-spurts-underlyings", headers=headers, timeout=5)
        if r.status_code == 200:
            for item in r.json().get("data", []):
                sym = str(item.get("symbol", "")).upper().strip()
                if not sym or sym in ("NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY"):
                    continue
                cur_oi = float(item.get("latestOI") or item.get("currentOI") or 0)
                prev_oi = float(item.get("prevOI") or 0)
                if item.get("avgInOI") is not None:
                    pct_oi = float(item.get("avgInOI"))
                elif prev_oi > 0:
                    pct_oi = ((cur_oi - prev_oi) / prev_oi) * 100.0
                else:
                    pct_oi = 0.0
                oi_map[sym] = round(pct_oi, 2)
    except Exception:
        pass
    return oi_map


def fetch_daily_context(universe):
    """Prev_H, Prev_L, Narrow_CPR, SMA50, UD_Vol_Ratio, Inst_Acc_Days, Pocket_Pivot, RS_20D"""
    ctx = {}
    tkrs = ["^NSEI"] + [f"{s}.NS" for s in universe]
    try:
        raw = yf.download(tkrs, period="4mo", interval="1d", progress=False, group_by="ticker", threads=8, timeout=18)
        if raw is None or raw.empty or not isinstance(raw.columns, pd.MultiIndex):
            return ctx
        lvl0 = set(raw.columns.get_level_values(0))

        nifty_ret_20d = 0.0
        if "^NSEI" in lvl0:
            nd = raw["^NSEI"].dropna(subset=["Close"])
            if len(nd) >= 22:
                c20 = float(nd["Close"].iloc[-21])
                if c20 > 0:
                    nifty_ret_20d = ((float(nd["Close"].iloc[-1]) - c20) / c20) * 100.0

        for sym in universe:
            ft = f"{sym}.NS"
            if ft not in lvl0:
                continue
            df = raw[ft].dropna(subset=["Close"])
            if len(df) < 3:
                continue
            ltp = float(df["Close"].iloc[-1])
            prev_h = float(df["High"].iloc[-2])
            prev_l = float(df["Low"].iloc[-2])
            prev_c = float(df["Close"].iloc[-2])
            piv = (prev_h + prev_l + prev_c) / 3.0
            bc = (prev_h + prev_l) / 2.0
            tc = (piv - bc) + piv
            narrow_cpr = (abs(tc - bc) / piv * 100.0) <= 0.30 if piv > 0 else False
            sma50 = float(df["Close"].rolling(50).mean().iloc[-1]) if len(df) >= 50 else 0.0

            ud_ratio, acc_days, pocket_piv, rs_20d = 1.0, 0, False, 0.0
            if len(df) >= 22:
                c20 = float(df["Close"].iloc[-21])
                if c20 > 0:
                    rs_20d = round((((ltp - c20) / c20) * 100.0) - nifty_ret_20d, 2)
                if "Volume" in df.columns and not df["Volume"].isna().all():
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
                            max_dn_v = float(dn_p10.max()) if not dn_p10.empty else 0.0
                            if (bar["Close"] > bar["_pc"]) and (bar["Close"] >= bar["Open"]) and (max_dn_v > 0) and (float(bar["Volume"]) > max_dn_v):
                                pocket_piv = True
                                break

            ctx[sym] = {
                "Prev_H": prev_h, "Prev_L": prev_l, "Prev_C": prev_c,
                "Narrow_CPR": narrow_cpr, "SMA50": sma50,
                "UD_Vol_Ratio": ud_ratio, "Inst_Acc_Days": acc_days,
                "Pocket_Pivot": pocket_piv, "RS_20D": rs_20d
            }
    except Exception as e:
        print(f"Daily context warning: {e}")
    return ctx


def sanitize_5m_df(df_in):
    if df_in is None or df_in.empty or "Close" not in df_in.columns:
        return pd.DataFrame()
    d = df_in.dropna(subset=["Close"]).copy()
    for c in ("Open", "High", "Low"):
        d[c] = d[c].fillna(d["Close"]) if c in d.columns else d["Close"]
    if "Volume" not in d.columns:
        d["Volume"] = 0.0
    d.index = pd.to_datetime(d.index)
    if d.index.tz is not None:
        d.index = d.index.tz_convert("Asia/Kolkata").tz_localize(None)
    d = d[~d.index.duplicated(keep="last")].sort_index()

    d["EMA_10"] = d["Close"].ewm(span=10, adjust=False).mean()
    tr = pd.concat([
        d["High"] - d["Low"],
        (d["High"] - d["Close"].shift(1)).abs(),
        (d["Low"] - d["Close"].shift(1)).abs(),
    ], axis=1).max(axis=1)
    d["ATR_13"] = tr.ewm(span=13, adjust=False).mean()

    tp = (d["High"] + d["Low"] + d["Close"]) / 3.0
    sdate = d.index.date
    if d["Volume"].sum() > 0:
        d["_tpv"] = tp * d["Volume"]
        vc = d.groupby(sdate)["Volume"].cumsum().replace(0, np.nan)
        d["VWAP"] = (d.groupby(sdate)["_tpv"].cumsum() / vc).fillna(tp)
        d = d.drop(columns=["_tpv"], errors="ignore")
    else:
        d["VWAP"] = tp.groupby(sdate).transform(lambda x: x.expanding().mean())
    return d.bfill().ffill()


def fetch_5m_batch(tickers):
    charts = {}
    for i in range(0, len(tickers), 120):
        chunk = tickers[i:i + 120]
        try:
            raw = yf.download(chunk, period="5d", interval="5m", progress=False, group_by="ticker", threads=8, timeout=15)
            if raw is None or raw.empty:
                continue
            if len(chunk) == 1:
                df_c = sanitize_5m_df(raw)
                if not df_c.empty:
                    charts[chunk[0]] = df_c
            elif isinstance(raw.columns, pd.MultiIndex):
                lvl0 = set(raw.columns.get_level_values(0))
                for t in chunk:
                    if t in lvl0:
                        df_c = sanitize_5m_df(raw[t])
                        if not df_c.empty:
                            charts[t] = df_c
        except Exception as e:
            print(f"5m chunk error: {e}")
    return charts


def fetch_news_syms_24h(syms_list):
    """Fast 24h Google News check for top high-volume movers."""
    now_utc = datetime.now(ZoneInfo("UTC"))
    has_news = set()

    def _chk(sym):
        try:
            q = urllib.parse.quote(f'"{sym}" share OR stock NSE when:1d')
            url = f"https://news.google.com/rss/search?q={q}&hl=en-IN&gl=IN&ceid=IN:en"
            r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=3.0)
            if r.status_code == 200 and r.content:
                root = ET.fromstring(r.content)
                for it in root.findall("./channel/item")[:4]:
                    pub_s = (it.findtext("pubDate") or "").strip()
                    if pub_s:
                        dt_p = parsedate_to_datetime(pub_s)
                        if dt_p.tzinfo is None:
                            dt_p = dt_p.replace(tzinfo=ZoneInfo("UTC"))
                        if (now_utc - dt_p.astimezone(ZoneInfo("UTC"))).total_seconds() <= 86400:
                            return sym
        except Exception:
            pass
        return None

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        for res in ex.map(_chk, syms_list[:20]):
            if res:
                has_news.add(res)
    return has_news


# =========================================================
# 4. STRATEGY DETECTORS & LEVEL CALCULATOR
# =========================================================
def detect_5m_cvd_flips(df_5m):
    bull_flips, bear_flips = [], []
    if df_5m is None or len(df_5m) < 2:
        return bull_flips, bear_flips
    running_cvd = prev_cvd = prev_delta = 0.0
    prev_day = prev_vwap_state = None
    last_b = last_s = -10
    abs_deltas = []

    for i, (dt_idx, r) in enumerate(df_5m.iterrows()):
        o, h, l, c = float(r["Open"]), float(r["High"]), float(r["Low"]), float(r["Close"])
        v = float(r.get("Volume", 0) or 0)
        vw = float(r.get("VWAP", c) or c)
        cur_day = pd.Timestamp(dt_idx).date()
        above_vw = bool(c >= vw)
        is_reset = (prev_day != cur_day) or (prev_vwap_state != above_vw)
        if is_reset:
            running_cvd = 0.0
            prev_day, prev_vwap_state = cur_day, above_vw

        rng = max(h - l, 0.001)
        clv = max(0.05, min(0.95, 0.50 + 0.50 * (0.60 * ((c - o) / rng) + 0.40 * (((c - l) - (h - c)) / rng))))
        delta_v = round(v * clv) - round(v * (1.0 - clv))
        avg_d = float(np.mean(abs_deltas[-10:])) if len(abs_deltas) >= 3 else max(abs(delta_v), 1.0)
        abs_deltas.append(abs(delta_v))
        prev_cvd = running_cvd
        running_cvd += delta_v

        if i > 0:
            g_flip = (not is_reset and prev_cvd < 0 and running_cvd > 0) or (prev_delta < 0 and delta_v > 0 and running_cvd > 0 and c > o and prev_cvd <= 0)
            r_flip = (not is_reset and prev_cvd > 0 and running_cvd < 0) or (prev_delta > 0 and delta_v < 0 and running_cvd < 0 and c < o and prev_cvd >= 0)
            b_surge = not is_reset and above_vw and c > o and prev_cvd > 0 and running_cvd >= prev_cvd * 1.65 and delta_v >= avg_d * 2.2
            s_surge = not is_reset and (not above_vw) and c < o and prev_cvd < 0 and abs(running_cvd) >= abs(prev_cvd) * 1.65 and abs(delta_v) >= avg_d * 2.2
            if (g_flip or b_surge) and running_cvd >= 0 and (i - last_b) >= 3:
                bull_flips.append(i); last_b = i
            elif (r_flip or s_surge) and running_cvd < 0 and (i - last_s) >= 3:
                bear_flips.append(i); last_s = i
        prev_delta = delta_v
    return bull_flips, bear_flips


def calc_sniper_scores(charts, nifty_day_ret, nifty_30m_ret):
    sniper_map = {}
    for ft, d in charts.items():
        if ft.startswith("^") or len(d) < 25:
            continue
        try:
            c, hi, lo, vol = d["Close"], d["High"], d["Low"], d["Volume"].fillna(0.0)
            ema9 = c.ewm(span=9, adjust=False).mean()
            ema21 = c.ewm(span=21, adjust=False).mean()
            delta = c.diff()
            gain = delta.clip(lower=0).ewm(alpha=1/14, adjust=False).mean()
            loss = (-delta.clip(upper=0)).ewm(alpha=1/14, adjust=False).mean()
            rsi14 = (100.0 - (100.0 / (1.0 + gain / loss.replace(0, np.nan)))).fillna(50.0)

            dates = sorted(list(set(d.index.date)))
            td = d[d.index.date == dates[-1]]
            if len(td) < 3:
                continue

            ltp = float(td["Close"].iloc[-1])
            day_open = float(td["Open"].iloc[0])
            vwap_s = td["VWAP"]
            vwap_now = float(vwap_s.iloc[-1])
            e9_now, e21_now, rsi_now = float(ema9.iloc[-1]), float(ema21.iloc[-1]), float(rsi14.iloc[-1])

            rng = (td["High"] - td["Low"]).replace(0, np.nan)
            clv = ((td["Close"] - td["Low"]) / rng).fillna(0.5)
            rec_v = td["Volume"].iloc[-min(len(td), 12):]
            rec_c = clv.iloc[-min(len(td), 12):]
            buy_ratio = float((rec_v * rec_c).sum() / rec_v.sum()) if rec_v.sum() > 0 else 0.5

            s_day_ret = (ltp / day_open - 1.0) * 100.0 if day_open > 0 else 0.0
            lb = max(0, len(td) - 7)
            s_30m_ret = (ltp / float(td["Close"].iloc[lb]) - 1.0) * 100.0
            rs_day, rs_30m = s_day_ret - nifty_day_ret, s_30m_ret - nifty_30m_ret

            v_base = float(vol.iloc[-25:-3].mean()) if len(vol) >= 25 else float(vol.mean())
            rvol = (float(td["Volume"].iloc[-3:].mean()) / v_base) if v_base > 0 else 1.0
            orb_h, orb_l = float(td["High"].iloc[:3].max()), float(td["Low"].iloc[:3].min())

            if ltp > vwap_now and e9_now >= e21_now and ltp >= e21_now:
                sc = 12.0 if ltp > e9_now > e21_now > vwap_now else 7.0
                pct_abv = float((td["Close"] > vwap_s).mean())
                sc += 13.0 if pct_abv >= 0.75 else (8.0 if pct_abv >= 0.60 else 0.0)
                sc += 25.0 if buy_ratio >= 0.62 else (16.0 if buy_ratio >= 0.54 else (8.0 if buy_ratio >= 0.48 else 0.0))
                sc += 20.0 if (rs_day >= 1.0 and rs_30m >= 0.25) else (13.0 if (rs_day >= 0.4 or rs_30m >= 0.15) else (6.0 if rs_day > 0 else 0.0))
                sc += (8.0 if rvol >= 1.4 else (4.0 if rvol >= 1.0 else 0.0)) + (7.0 if (ltp > orb_h or ltp >= float(td["High"].max()) * 0.993) else 0.0)
                sc += 15.0 if rsi_now >= 54.0 else (8.0 if rsi_now >= 48.0 else 0.0)
                if sc >= 60.0:
                    sniper_map[ft] = {"side": "BUY", "score": int(min(99, round(sc)))}
            elif ltp < vwap_now and e9_now <= e21_now and ltp <= e21_now:
                sc = 12.0 if ltp < e9_now < e21_now < vwap_now else 7.0
                pct_blw = float((td["Close"] < vwap_s).mean())
                sc += 13.0 if pct_blw >= 0.75 else (8.0 if pct_blw >= 0.60 else 0.0)
                sr = 1.0 - buy_ratio
                sc += 25.0 if sr >= 0.62 else (16.0 if sr >= 0.54 else (8.0 if sr >= 0.48 else 0.0))
                sc += 20.0 if (rs_day <= -1.0 and rs_30m <= -0.25) else (13.0 if (rs_day <= -0.4 or rs_30m <= -0.15) else (6.0 if rs_day < 0 else 0.0))
                sc += (8.0 if rvol >= 1.4 else (4.0 if rvol >= 1.0 else 0.0)) + (7.0 if (ltp < orb_l or ltp <= float(td["Low"].min()) * 1.007) else 0.0)
                sc += 15.0 if rsi_now <= 46.0 else (8.0 if rsi_now <= 52.0 else 0.0)
                if sc >= 60.0:
                    sniper_map[ft] = {"side": "SELL", "score": int(min(99, round(sc)))}
        except Exception:
            continue
    return sniper_map


def calc_live_levels(td, ltp, side):
    """Exact live entry price with clean 1:2.2 RR (no morning-spike hi_till/lo_till distortion)."""
    vw = float(td["VWAP"].iloc[-1]) if "VWAP" in td.columns else ltp
    em = float(td["EMA_10"].iloc[-1]) if "EMA_10" in td.columns else vw
    atr = max(float(td["ATR_13"].iloc[-1]) if "ATR_13" in td.columns else ltp * 0.003, ltp * 0.003)
    entry_p = round(ltp, 2)

    if side == "BUY":
        z_low = min(vw, em) - (0.20 * atr)
        risk = float(np.clip(entry_p - (z_low - 0.55 * atr), entry_p * 0.004, entry_p * 0.014))
        sl_p = round(entry_p - risk, 2)
        tg_p = round(entry_p + (risk * 2.2), 2)
    else:
        z_high = max(vw, em) + (0.20 * atr)
        risk = float(np.clip((z_high + 0.55 * atr) - entry_p, entry_p * 0.004, entry_p * 0.014))
        sl_p = round(entry_p + risk, 2)
        tg_p = round(entry_p - (risk * 2.2), 2)
    return entry_p, sl_p, tg_p


def find_5m_hit_time(df_5m, today_str, sig_time_str, is_buy, sl, tg):
    """Checks strictly subsequent 5m candles (> Signal_Time up to 3:15 PM IST) for TGT/SL hit."""
    try:
        if df_5m is None or df_5m.empty:
            return None, None
        d5 = df_5m[df_5m.index.strftime("%Y-%m-%d") == today_str]
        if d5.empty:
            return None, None
        try:
            lt_dt = pd.to_datetime(sig_time_str, format="%I:%M %p")
            lt_m = lt_dt.hour * 60 + lt_dt.minute
            bm = d5.index.hour * 60 + d5.index.minute
            d5 = d5[(bm > lt_m) & (bm <= 915)]
        except Exception:
            return None, None
        if d5.empty:
            return None, None
        t_bars = d5[d5["High"] >= tg] if is_buy else d5[d5["Low"] <= tg]
        s_bars = d5[d5["Low"] <= sl] if is_buy else d5[d5["High"] >= sl]
        t_ts = t_bars.index[0] if not t_bars.empty else None
        s_ts = s_bars.index[0] if not s_bars.empty else None
        if t_ts is not None and (s_ts is None or t_ts <= s_ts):
            return "TGT", t_ts.strftime("%I:%M %p")
        if s_ts is not None:
            return "SL", s_ts.strftime("%I:%M %p")
    except Exception:
        pass
    return None, None


# =========================================================
# 5. MAIN BOT EXECUTION
# =========================================================
def run_ai_strategy_bot():
    now_dt = now_ist()
    force_run = os.environ.get("FORCE_RUN", "false").lower() == "true"
    mkt_open_now = is_market_open(now_dt)
    if (not mkt_open_now) and (not force_run):
        print(f"[{now_dt.strftime('%Y-%m-%d %H:%M IST')}] Market closed. Skipping AI Strategy Bot.")
        return

    today_str = now_dt.strftime("%Y-%m-%d")
    now_t = now_dt.time()
    now_tm_str = now_dt.strftime("%I:%M %p")
    is_eod_now = (now_t >= dt_time(15, 15)) or (not mkt_open_now)

    ws = connect_ai_sheet()
    vals = ws.get_all_values()
    other_rows, today_map = [], {}

    if vals and len(vals) > 1:
        hdr = vals[0]
        for r in vals[1:]:
            if not r or not r[0]:
                continue
            rd = {hdr[i]: (r[i] if i < len(r) else "") for i in range(len(hdr))}
            dt_s = str(rd.get("Date", "")).strip()[:10]
            st_s = str(rd.get("Strategy", "")).strip()
            sy_s = str(rd.get("Symbol", "")).strip().upper()
            if not dt_s or not st_s or not sy_s:
                continue
            if dt_s == today_str:
                today_map[(st_s, sy_s)] = {c: rd.get(c, "") for c in SHEET_COLS}
            else:
                other_rows.append([rd.get(c, "") for c in SHEET_COLS])

    universe = sorted((set(NIFTY_50) | set(FNO_STOCKS)) - SKIP_BAD)
    tv_quotes = fetch_tv_live_quotes(set(universe))
    daily_ctx = fetch_daily_context(universe)
    charts = fetch_5m_batch(["^NSEI"] + [f"{s}.NS" for s in universe])

    # Nifty benchmark
    nifty_day_c = nifty_30m_c = 0.0
    ndf = charts.get("^NSEI")
    if ndf is not None and len(ndf) >= 2:
        ns = (ndf.index.to_series().diff() > pd.Timedelta(minutes=120)).cumsum()
        ntd = ndf[ns == ns.iloc[-1]]
        if not ntd.empty and float(ntd["Open"].iloc[0]) > 0:
            nifty_day_c = ((float(ntd["Close"].iloc[-1]) - float(ntd["Open"].iloc[0])) / float(ntd["Open"].iloc[0])) * 100.0
            lb = max(0, len(ntd) - 7)
            nifty_30m_c = ((float(ntd["Close"].iloc[-1]) - float(ntd["Close"].iloc[lb])) / float(ntd["Close"].iloc[lb])) * 100.0

    # A. UPDATE EXISTING TODAY'S SIGNALS (TGT / SL / EOD) — Keeps original Entry/SL/TGT/Time locked
    for (st_k, sym_k), rec in today_map.items():
        if str(rec.get("Outcome", "")).upper().strip() in ("TGT", "SL", "EOD"):
            continue
        df5 = charts.get(f"{sym_k}.NS")
        cur_p = float(tv_quotes.get(sym_k, {}).get("P") or (float(df5["Close"].iloc[-1]) if df5 is not None and not df5.empty else 0.0))
        if cur_p <= 0:
            continue

        ent = float(rec.get("Entry", 0) or 0)
        sl = float(rec.get("SL", 0) or 0)
        tg = float(rec.get("Target", 0) or 0)
        if ent <= 0 or sl <= 0 or tg <= 0:
            continue
        is_b = str(rec.get("Side", "BUY")).upper() == "BUY"

        c_out, c_tm = find_5m_hit_time(df5, today_str, str(rec.get("Signal_Time", "10:00 AM")), is_b, sl, tg)

        eod_p = cur_p
        if df5 is not None and not df5.empty:
            d_td = df5[df5.index.strftime("%Y-%m-%d") == today_str]
            d_eod = d_td[(d_td.index.hour * 60 + d_td.index.minute) <= 915] if not d_td.empty else pd.DataFrame()
            if not d_eod.empty:
                eod_p = float(d_eod["Close"].iloc[-1])

        if c_out == "TGT":
            rec["Outcome"], rec["Exit_Price"], rec["Status"] = "TGT", tg, f"🎯 TGT HIT ({c_tm})"
        elif c_out == "SL":
            rec["Outcome"], rec["Exit_Price"], rec["Status"] = "SL", sl, f"🛑 SL HIT ({c_tm})"
        elif (not is_eod_now) and ((is_b and cur_p >= tg) or ((not is_b) and cur_p <= tg)):
            rec["Outcome"], rec["Exit_Price"], rec["Status"] = "TGT", tg, f"🎯 TGT HIT ({now_tm_str})"
        elif (not is_eod_now) and ((is_b and cur_p <= sl) or ((not is_b) and cur_p >= sl)):
            rec["Outcome"], rec["Exit_Price"], rec["Status"] = "SL", sl, f"🛑 SL HIT ({now_tm_str})"
        elif is_eod_now:
            rec["Outcome"], rec["Exit_Price"], rec["Status"] = "EOD", round(eod_p, 2), "🔒 EOD CLOSE"
        else:
            rec["Outcome"], rec["Exit_Price"], rec["Status"] = "LIVE", round(cur_p, 2), ("🟢 LIVE" if is_b else "🔴 LIVE")

        exit_v = float(rec["Exit_Price"])
        pnl_pct = (((exit_v - ent) / ent) * 100.0) if is_b else (((ent - exit_v) / ent) * 100.0)
        rec["PnL_Pct"] = round(pnl_pct, 2)

    # B. SCAN & LOCK NEW LIVE SIGNALS (Strictly 10:00 AM - 2:00 PM IST on Open Market Days Only)
    new_cnt = 0
    if mkt_open_now and dt_time(10, 0) <= now_t <= dt_time(14, 0):
        sniper_map = calc_sniper_scores(charts, nifty_day_c, nifty_30m_c)
        oi_map = fetch_nse_oi_spurts()
        strat_buckets = {}  # (strat, side) -> list of (pwr, sym, td, ltp)
        news_candidates = []

        for sym in universe:
            ft = f"{sym}.NS"
            df5 = charts.get(ft)
            if df5 is None or len(df5) < 6:
                continue
            sess = (df5.index.to_series().diff() > pd.Timedelta(minutes=120)).cumsum()
            td = df5[sess == sess.iloc[-1]]
            if len(td) < 3 or str(td.index[-1].date()) != today_str:
                continue

            tv = tv_quotes.get(sym, {})
            ltp = float(tv.get("P") or td["Close"].iloc[-1])
            op = float(tv.get("O") or td["Open"].iloc[0])
            hi = max(float(tv.get("H") or td["High"].max()), ltp)
            lo = min(float(tv.get("L") or td["Low"].min()), ltp)

            # Sync 5m relative volume (matches new.py so live 5m volume spurts aren't missed)
            tv_vx = float(tv.get("VolX") or 1.0)
            vx_5m = tv_vx
            if "Volume" in df5.columns and len(df5) >= 15:
                v_all = df5["Volume"].fillna(0.0).astype(float)
                pv = v_all[sess < sess.iloc[-1]]
                tv_s = v_all[sess == sess.iloc[-1]]
                bv = float(pv.mean()) if (len(pv) >= 10 and float(pv.mean()) > 0) else float(v_all.mean())
                if bv > 0 and not tv_s.empty:
                    vx_5m = round(max(float(tv_s.mean()) / bv, float(tv_s.tail(6).max()) / (bv * 1.35)), 1)
            vol_x = round(float(np.clip(max(min(tv_vx, 12.0), vx_5m), 0.5, 12.0)), 1)

            day_c = ((ltp - op) / op * 100.0) if op > 0 else 0.0
            if abs(day_c) < 0.65:
                continue

            vwap = float(td["VWAP"].iloc[-1])
            ema10 = float(td["EMA_10"].iloc[-1])

            # Chase / Exhaustion Guard: skip stocks already stretched > 1.8% away from VWAP
            vwap_dist_pct = (abs(ltp - vwap) / max(vwap, 1.0)) * 100.0
            if vwap_dist_pct > MAX_VWAP_CHASE_PCT:
                continue

            is_b = (ltp > ema10) and (ltp > vwap) and (day_c >= 0.65)
            is_s = (ltp < ema10) and (ltp < vwap) and (day_c <= -0.65)
            if not (is_b or is_s):
                continue

            side = "BUY" if is_b else "SELL"
            rng_day = max(hi - lo, 0.001)
            bull_p = ((ltp - lo) / rng_day) * 100.0
            bear_p = ((hi - ltp) / rng_day) * 100.0
            pwr = abs(day_c) * 3.0 + min(vol_x, 5.0) * 2.5

            dc = daily_ctx.get(sym, {})
            prev_h = float(dc.get("Prev_H", hi))
            prev_l = float(dc.get("Prev_L", lo))
            narrow_cpr = bool(dc.get("Narrow_CPR", False))
            sma50 = float(dc.get("SMA50", 0.0))
            ud_r = float(dc.get("UD_Vol_Ratio", 1.0))
            acc_d = int(dc.get("Inst_Acc_Days", 0))
            ppiv = bool(dc.get("Pocket_Pivot", False))
            rs20 = float(dc.get("RS_20D", 0.0))

            def _push(st_name):
                strat_buckets.setdefault((st_name, side), []).append((pwr, sym, td, ltp))

            # 1. Order-Flow Sniper
            sn = sniper_map.get(ft)
            if sn and sn["side"] == side:
                _push("🎯 Order-Flow Sniper")

            # 2. Inst-Backed Trend
            if is_b and ud_r >= 1.30 and rs20 > 0 and (sma50 <= 0 or ltp > sma50) and (acc_d >= 2 or ppiv) and vol_x >= 1.15 and day_c >= 0.80 and bull_p >= 60.0:
                _push("🏦 Inst-Backed Trend")
            elif is_s and ud_r <= 0.78 and rs20 < -1.0 and (sma50 <= 0 or ltp < sma50) and vol_x >= 1.15 and day_c <= -0.80 and bear_p >= 60.0:
                _push("🏦 Inst-Backed Trend")

            # 3. CVD Flip Reversal (Recent flip within last 6 candles / 30 mins only)
            if abs(day_c) >= 0.70 and vol_x >= 1.05 and len(td) >= 4:
                bf, sf = detect_5m_cvd_flips(td)
                if (is_b and bf and (len(td) - bf[-1]) <= 6) or (is_s and sf and (len(td) - sf[-1]) <= 6):
                    _push("🔬 CVD Flip Reversal")

            # 4. 1-Hr ORB Breakout
            if abs(day_c) >= 1.0 and vol_x >= 1.15:
                if (is_b and ltp > op and (op - lo) <= ltp * 0.006) or (is_s and ltp < op and (hi - op) <= ltp * 0.006):
                    _push("🔥 1-Hr ORB Breakout")

            # 5. NR7 Breakout
            if vol_x >= 1.1 and (((prev_h - prev_l) / max(prev_l, 1.0)) <= 0.025 or narrow_cpr):
                if (is_b and ltp > op and (ltp > prev_h or day_c >= 0.85)) or (is_s and ltp < op and (ltp < prev_l or day_c <= -0.85)):
                    _push("💥 NR7 Breakout")

            # 6. Dip / Support Bounce
            if vol_x >= 1.05:
                pb = ((hi - ltp) / max(hi, 1.0)) * 100.0
                rl = ((ltp - lo) / max(lo, 1.0)) * 100.0
                if is_b and 0.6 <= pb <= 3.5 and (lo <= vwap * 1.005 or lo <= ema10 * 1.005):
                    _push("🧲 Dip / Support Bounce")
                elif is_s and 0.6 <= rl <= 3.5 and (hi >= vwap * 0.995 or hi >= ema10 * 0.995):
                    _push("🧲 Dip / Support Bounce")

            # 7. Sudden VWAP Cross
            if vol_x >= 1.1 and len(td) >= 6:
                r6 = td.tail(6)
                if is_b and (r6["Low"].iloc[:-1] <= r6["VWAP"].iloc[:-1]).any():
                    _push("⚡ Sudden VWAP Cross")
                elif is_s and (r6["High"].iloc[:-1] >= r6["VWAP"].iloc[:-1]).any():
                    _push("⚡ Sudden VWAP Cross")

            # 8. Gap & Go
            if vol_x >= 1.15 and abs(day_c) >= 1.0:
                if (is_b and (op - lo) <= ltp * 0.003) or (is_s and (hi - op) <= ltp * 0.003):
                    _push("🚀 Gap & Go")

            # 9. PDH / PDL Breakout
            if vol_x >= 1.15:
                if (is_b and ltp > prev_h) or (is_s and ltp < prev_l):
                    _push("💥 PDH / PDL Breakout")

            # 10. All Moves (AI 70%+)
            prob = 25 + (20 if vol_x >= 1.2 else 0) + (30 if (bull_p if is_b else bear_p) >= 75 else 0) + (25 if ((abs(op - lo) if is_b else abs(op - hi)) < ltp * 0.003) else 0)
            if prob >= 70:
                _push("🤖 All Moves (AI 70%+)")

            # 11. NSE Live OI (+8% Buildup)
            oi_pct = float(oi_map.get(sym, 0.0))
            if oi_pct >= 8.0 and vol_x >= 1.1:
                if (is_b and bull_p >= 55.0) or (is_s and bear_p >= 55.0):
                    _push("🔥 NSE Live OI (+8%)")

            # Collect News candidates
            if vol_x >= 1.2 and abs(day_c) >= 0.75:
                news_candidates.append((pwr, sym, side, td, ltp))

        # 12. News + Vol Breakout (check top 20 active movers)
        news_candidates.sort(key=lambda x: x[0], reverse=True)
        news_hits = fetch_news_syms_24h([x[1] for x in news_candidates[:20]])
        for pwr, sym, side, td, ltp in news_candidates[:20]:
            if sym in news_hits:
                strat_buckets.setdefault(("📰 News + Vol Breakout", side), []).append((pwr, sym, td, ltp))

        # Lock top picks per strategy into today_map (existing locked signals stay untouched)
        for (st_name, side), items in strat_buckets.items():
            items.sort(key=lambda x: x[0], reverse=True)
            for _, sym, td, ltp in items[:PER_STRAT_CAP]:
                if (st_name, sym) in today_map:
                    continue
                ent, sl, tg = calc_live_levels(td, ltp, side)
                today_map[(st_name, sym)] = {
                    "Date": today_str,
                    "Signal_Time": now_tm_str,
                    "Strategy": st_name,
                    "Symbol": sym,
                    "Side": side,
                    "Entry": ent,
                    "SL": sl,
                    "Target": tg,
                    "Exit_Price": round(ltp, 2),
                    "Status": "🟢 LIVE" if side == "BUY" else "🔴 LIVE",
                    "Outcome": "LIVE",
                    "PnL_Pct": 0.0,
                }
                new_cnt += 1

    # C. SAVE BACK TO GOOGLE SHEET
    if today_map:
        final_rows = [SHEET_COLS] + other_rows + [[today_map[k].get(c, "") for c in SHEET_COLS] for k in today_map]
        try:
            ws.update(range_name="A1", values=final_rows, value_input_option="USER_ENTERED")
        except TypeError:
            ws.update("A1", final_rows, value_input_option="USER_ENTERED")
        if vals and len(vals) > len(final_rows):
            ws.batch_clear([f"A{len(final_rows) + 1}:L{len(vals)}"])

    print(f"[{now_dt.strftime('%Y-%m-%d %H:%M IST')}] AI Strategy Bot Done. Today Total: {len(today_map)}, New Locked: {new_cnt}")


if __name__ == "__main__":
    run_ai_strategy_bot()
