import os
import json
import time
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
# 1. UNIVERSE & UNIFIED 15-SECTOR MAP (SYNCED WITH APP)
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

MIDCAP_150 = [
    "AJANTPHARM", "APARINDS", "BANKINDIA", "CGPOWER", "DELHIVERY", "FORTIS", "INDIANB", "INDIGOPNTS",
    "IREDA", "KALYANKJIL", "KPITTECH", "LTF", "LODHA", "MAXHEALTH", "MAZDOCK", "NHPC",
    "NLCINDIA", "OIL", "PAYTM", "PBFINTECH", "PHOENIXLTD", "POONAWALLA", "RVNL", "SJVN",
    "SONACOMS", "SUNDARMFIN", "SUPREMEIND", "SUZLON", "TATAELXSI", "TORNTPOWER", "UCOBANK",
    "UNIONBANK", "VIJAYA", "YESBANK"
]

SKIP_BAD_SYMS = {
    "PBFINTECH", "GUJGASLTD", "TVSHLDGS", "PEL", "LTIM", "JCHAC", "TIDEWATER",
    "SEQUENT", "SEAMEC", "TATAMOTORS", "INFIBEAM", "AKZOINDIA"
}

UNIFIED_15_SECTORS = {
    "AEROSPACE & DEF": ["HAL", "BEL", "BDL", "MAZDOCK", "COCHINSHIP", "DATAPATTNS", "MTARTECH", "ZENTEC", "BEML", "MIDHANI"],
    "CAPITAL MKTS": ["BSE", "MCX", "CDSL", "ANGELONE", "CAMS", "HDFCAMC", "UTIAMC", "ANANDRATHI", "IEX"],
    "RAILWAYS": ["RVNL", "IRCON", "IRFC", "RITES", "CONCOR", "IRCTC", "RAILTEL"],
    "EMS & CABLES": ["DIXON", "SYRMA", "AMBER", "POLYCAB", "KEI", "HAVELLS", "VOLTAS", "CROMPTON", "ABB", "SIEMENS", "CGPOWER", "CUMMINSIND", "APARINDS", "BHEL"],
    "CHEMICALS": ["COROMANDEL", "PIIND", "SRF", "NAVINFLUOR", "DEEPAKNTR", "CLEAN", "VINATIORGA", "ATUL", "AARTIIND", "CHAMBLFERT", "DEEPAKFERT", "GNFC", "TATACHEM", "PIDILITIND", "UPL"],
    "PHARMA & HEALTH": ["SUNPHARMA", "CIPLA", "DRREDDY", "APOLLOHOSP", "DIVISLAB", "LUPIN", "AUROPHARMA", "TORNTPHARM", "LAURUSLABS", "ZYDUSLIFE", "BIOCON", "SYNGENE", "ALKEM", "GLENMARK", "GRANULES", "LALPATHLAB", "METROPOLIS", "FORTIS", "MAXHEALTH", "ABBOTINDIA", "AJANTPHARM", "IPCALAB", "VIJAYA"],
    "IT & TECH": ["TCS", "INFY", "HCLTECH", "WIPRO", "TECHM", "COFORGE", "PERSISTENT", "LTIM", "LTTS", "MPHASIS", "OFSS", "KPITTECH", "TATAELXSI", "NAUKRI", "TATACOMM", "TEJASNET", "INDIAMART"],
    "BANKING": ["HDFCBANK", "ICICIBANK", "SBIN", "AXISBANK", "KOTAKBANK", "INDUSINDBK", "BANKBARODA", "PNB", "CANBK", "UNIONBANK", "INDIANB", "FEDERALBNK", "IDFCFIRSTB", "AUBANK", "BANDHANBNK", "RBLBANK", "KARURVYSYA", "BANKINDIA", "UCOBANK", "CUB", "YESBANK"],
    "FINANCE & NBFC": ["BAJFINANCE", "BAJAJFINSV", "HDFCLIFE", "SBILIFE", "ICICILIFE", "ICICIGI", "SHRIRAMFIN", "CHOLAFIN", "PFC", "RECLTD", "IREDA", "HUDCO", "MUTHOOTFIN", "MANAPPURAM", "LICHSGFIN", "M&MFIN", "SBICARD", "ABCAPITAL", "POONAWALLA", "CANFINHOME", "LTF", "MFSL", "PAYTM", "SUNDARMFIN"],
    "POWER & ENERGY": ["RELIANCE", "ONGC", "NTPC", "POWERGRID", "COALINDIA", "BPCL", "IOC", "HINDPETRO", "GAIL", "OIL", "PETRONET", "IGL", "MGL", "TATAPOWER", "NHPC", "SJVN", "SUZLON", "INOXWIND", "TORNTPOWER", "ADANIENSOL", "NLCINDIA"],
    "AUTO & EV": ["M&M", "MARUTI", "BAJAJ-AUTO", "EICHERMOT", "HEROMOTOCO", "TVSMOTOR", "ASHOKLEY", "ESCORTS", "BHARATFORG", "MOTHERSON", "SONACOMS", "BOSCHLTD", "EXIDEIND", "ARE&M", "APOLLOTYRE", "BALKRISIND", "MRF", "CEATLTD", "OLECTRA"],
    "METALS & MINING": ["TATASTEEL", "JSWSTEEL", "HINDALCO", "VEDL", "NMDC", "SAIL", "JINDALSTEL", "HINDCOPPER", "HINDZINC", "NATIONALUM"],
    "FMCG & RETAIL": ["ITC", "HINDUNILVR", "NESTLEIND", "BRITANNIA", "TATACONSUM", "DABUR", "GODREJCP", "MARICO", "COLPAL", "UBL", "TRENT", "TITAN", "KALYANKJIL", "PAGEIND", "JUBLFOOD", "INDHOTEL", "BATAINDIA", "ABFRL", "ETERNAL", "ASIANPAINT", "BERGEPAINT", "INDIGOPNTS", "BALRAMCHIN"],
    "INFRA, CEMENT & REALTY": ["LT", "ULTRACEMCO", "GRASIM", "AMBUJACEM", "ACC", "SHREECEM", "DALBHARAT", "ASTRAL", "SUPREMEIND", "DLF", "GODREJPROP", "OBEROIRLTY", "PRESTIGE", "LODHA", "PHOENIXLTD", "ADANIPORTS", "ADANIENT", "INDIGO", "NCC", "DELHIVERY", "GMRAIRPORT", "INDIACEM", "RAMCOCEM"],
    "TELECOM & MEDIA": ["BHARTIARTL", "INDUSTOWER", "IDEA", "SUNTV", "ZEEL", "PVRINOX"]
}

SYM_TO_UNIFIED_SEC = {s: sec for sec, slist in UNIFIED_15_SECTORS.items() for s in slist}
FNO_STRICT_SET = set(NIFTY_50).union(set(FNO_STOCKS))
SCAN_UNIVERSE = sorted(list((FNO_STRICT_SET | set(MIDCAP_150)) - SKIP_BAD_SYMS))

SHEET_COLS = [
    "Date", "Lock_Time", "Symbol", "Side", "Strategies",
    "Entry", "SL", "Target", "Live_LTP", "Status", "Outcome", "PnL_Pct"
]
MAX_DAILY_ALERTS = 8


# =========================================================
# 2. TIME, TELEGRAM & GOOGLE SHEETS HELPERS
# =========================================================
def now_ist():
    return datetime.now(ZoneInfo("Asia/Kolkata")).replace(tzinfo=None)


def is_market_hours():
    n = now_ist()
    return n.weekday() < 5 and dt_time(9, 15) <= n.time() <= dt_time(15, 35)


def get_minutes_passed():
    n = now_ist()
    if n.weekday() >= 5 or n.time() < dt_time(9, 15) or n.time() > dt_time(15, 30):
        return 375
    op_t = n.replace(hour=9, minute=15, second=0)
    return min(375, max(1, int((n - op_t).total_seconds() / 60)))


def send_telegram(msg_html):
    tok = str(os.environ.get("TELEGRAM_BOT_TOKEN", "")).strip()
    cid = str(os.environ.get("TELEGRAM_CHAT_ID", "")).strip()
    if not tok or not cid:
        return
    try:
        requests.post(
            f"https://api.telegram.org/bot{tok}/sendMessage",
            json={"chat_id": cid, "text": msg_html, "parse_mode": "HTML"},
            timeout=8,
        )
    except Exception as e:
        print(f"[Telegram] Error: {e}")


def get_alerts_worksheet():
    raw_sa = (
        os.environ.get("GCP_SERVICE_ACCOUNT")
        or os.environ.get("GCP_SA_KEY")
        or os.environ.get("GOOGLE_CREDENTIALS")
        or os.environ.get("GOOGLE_SHEETS_CREDENTIALS")
        or ""
    ).strip()
    if not raw_sa:
        raise RuntimeError("Missing GCP_SERVICE_ACCOUNT environment variable!")
    creds_dict = json.loads(raw_sa)
    scopes = [
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive",
    ]
    creds = Credentials.from_service_account_info(creds_dict, scopes=scopes)
    client = gspread.authorize(creds)
    sh = client.open("Trading_DB")
    try:
        ws = sh.worksheet("5m_Alerts_History")
    except Exception:
        ws = sh.add_worksheet(title="5m_Alerts_History", rows=1000, cols=14)
        ws.update([SHEET_COLS])
    return ws


def read_sheet_rows(ws):
    vals = ws.get_all_values()
    if not vals or len(vals) <= 1:
        return []
    hdr = vals[0]
    out = []
    for r in vals[1:]:
        if not r or not str(r[0]).strip():
            continue
        rd = {hdr[i]: (r[i] if i < len(r) else "") for i in range(len(hdr))}
        out.append({c: rd.get(c, "") for c in SHEET_COLS})
    return out


def write_sheet_rows(ws, rows_dicts):
    final_rows = [SHEET_COLS] + [[r.get(c, "") for c in SHEET_COLS] for r in rows_dicts]
    try:
        ws.update(range_name="A1", values=final_rows, value_input_option="USER_ENTERED")
    except TypeError:
        ws.update("A1", final_rows, value_input_option="USER_ENTERED")
    old_vals = ws.get_all_values()
    if old_vals and len(old_vals) > len(final_rows):
        ws.batch_clear([f"A{len(final_rows) + 1}:L{len(old_vals)}"])


# =========================================================
# 3. MARKET DATA FETCHERS (DAILY + TV LIVE + 5M + NSE DELIVERY)
# =========================================================
def fetch_nse_delivery_pct():
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept": "text/csv,text/plain,*/*",
        "Referer": "https://www.nseindia.com/",
    }
    base_d = now_ist().date()
    for back in range(0, 7):
        d_chk = base_d - pd.Timedelta(days=back)
        if d_chk.weekday() >= 5:
            continue
        url = f"https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_{d_chk.strftime('%d%m%Y')}.csv"
        try:
            r = requests.get(url, headers=headers, timeout=6)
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

def fetch_nse_oi_spurts():
    """NSE live OI spurts fetch chestundi (cloud IP block aithe safe ga {} return chestundi)."""
    oi_map = {}
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "Referer": "https://www.nseindia.com/market-data/oi-spurts",
        "X-Requested-With": "XMLHttpRequest",
    }
    try:
        sess = requests.Session()
        sess.get("https://www.nseindia.com/market-data/oi-spurts", headers=headers, timeout=5)
        r = sess.get("https://www.nseindia.com/api/live-analysis-oi-spurts-underlyings", headers=headers, timeout=6)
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
                oi_map[sym] = {"pct_oi": round(pct_oi, 2), "cur_oi": int(cur_oi), "prev_oi": int(prev_oi)}
    except Exception:
        pass
    return oi_map
def fetch_tv_live_quotes(symbols):
    out = {}
    minutes = get_minutes_passed()
    headers = {"User-Agent": "Mozilla/5.0", "Content-Type": "application/json"}
    norm_to_sym = {}
    for s in symbols:
        su = s.upper().strip()
        norm_to_sym[su] = su
        norm_to_sym[su.replace("&", "_").replace("-", "_")] = su
    try:
        payload = {
            "filter": [{"left": "exchange", "operation": "equal", "right": "NSE"}],
            "options": {"lang": "en"},
            "markets": ["india"],
            "symbols": {"query": {"types": []}},
            "columns": ["name", "close", "open", "high", "low", "change", "change_abs", "volume", "average_volume_10d_calc"],
            "sort": {"sortBy": "volume", "sortOrder": "desc"},
            "range": [0, 2500],
        }
        r = requests.post("https://scanner.tradingview.com/india/scan", json=payload, headers=headers, timeout=8)
        if r.status_code == 200:
            for item in r.json().get("data", []):
                d = item.get("d", [])
                if len(d) >= 7 and d[0] and d[1] is not None:
                    sym = norm_to_sym.get(str(d[0]).upper().strip())
                    if not sym:
                        continue
                    ltp = float(d[1])
                    op = float(d[2]) if d[2] is not None else ltp
                    hi = float(d[3]) if d[3] is not None else ltp
                    lo = float(d[4]) if d[4] is not None else ltp
                    chg_pct = float(d[5]) if d[5] is not None else 0.0
                    chg_abs = float(d[6]) if d[6] is not None else 0.0
                    pc = round(ltp - chg_abs, 2) if chg_abs != 0 else (
                        round(ltp / (1.0 + chg_pct / 100.0), 2) if chg_pct not in (0, -100) else op
                    )
                    vx = None
                    if len(d) >= 9 and d[8] and float(d[8]) > 0 and d[7] and float(d[7]) > 0:
                        vx = round(float(d[7]) / ((float(d[8]) / 375.0) * minutes), 1)
                    out[sym] = (ltp, op, hi, lo, pc, vx)
    except Exception as e:
        print(f"[TV Quotes] Error: {e}")
    return out


def fetch_daily_universe(symbols):
    tkrs = ["^NSEI"] + [f"{s}.NS" for s in symbols]
    frames = []
    for i in range(0, len(tkrs), 150):
        ch = tkrs[i : i + 150]
        raw = yf.download(ch, period="1y", interval="1d", progress=False, group_by="ticker", threads=10, timeout=20)
        if raw is not None and not raw.empty:
            if len(ch) == 1 and not isinstance(raw.columns, pd.MultiIndex):
                raw.columns = pd.MultiIndex.from_product([ch, raw.columns])
            elif isinstance(raw.columns, pd.MultiIndex) and ("Close" in raw.columns.levels[0] or "Open" in raw.columns.levels[0]):
                raw = raw.swaplevel(axis=1)
            frames.append(raw)
    if not frames:
        return pd.DataFrame()
    data = pd.concat(frames, axis=1)
    fetched = set(data.columns.levels[0]) if isinstance(data.columns, pd.MultiIndex) else set()

    nifty_ret_20d = 0.0
    if "^NSEI" in fetched:
        try:
            nd = data["^NSEI"].dropna(subset=["Close"])
            if len(nd) >= 22:
                c20 = float(nd["Close"].iloc[-21])
                if c20 > 0:
                    nifty_ret_20d = ((float(nd["Close"].iloc[-1]) - c20) / c20) * 100.0
        except Exception:
            pass

    tv_quotes = fetch_tv_live_quotes(symbols)
    minutes = get_minutes_passed()
    rows = []

    for sym in symbols:
        ft = f"{sym}.NS"
        if ft not in fetched:
            continue
        try:
            df = data[ft].dropna(subset=["Close"])
            if len(df) < 5:
                continue

            ltp = float(df["Close"].iloc[-1])
            op = float(df["Open"].iloc[-1])
            hi = float(df["High"].iloc[-1])
            lo = float(df["Low"].iloc[-1])
            prev_c = float(df["Close"].iloc[-2])
            prev_h = float(df["High"].iloc[-2])
            prev_l = float(df["Low"].iloc[-2])

            tr = pd.concat([
                df["High"] - df["Low"],
                (df["High"] - df["Close"].shift(1)).abs(),
                (df["Low"] - df["Close"].shift(1)).abs(),
            ], axis=1).max(axis=1)
            atr = float(tr.ewm(span=14, adjust=False).mean().iloc[-1])

            vol_x = 0.0
            if "Volume" in df.columns and len(df) >= 6:
                avg5 = float(df["Volume"].iloc[-6:-1].mean())
                if avg5 > 0:
                    vol_x = round(float(df["Volume"].iloc[-1]) / ((avg5 / 375.0) * minutes), 1)

            if sym in tv_quotes:
                ltp, op, hi, lo, prev_c, tv_vx = tv_quotes[sym]
                if tv_vx is not None and tv_vx > 0:
                    vol_x = tv_vx

            day_c = ((ltp - op) / op * 100.0) if op > 0 else 0.0
            net_c = ((ltp - prev_c) / prev_c * 100.0) if prev_c > 0 else 0.0
            vwap = (hi + lo + ltp) / 3.0
            rng = hi - lo
            bull_p = ((ltp - lo) / rng * 100.0) if rng > 0 else 50.0
            bear_p = ((hi - ltp) / rng * 100.0) if rng > 0 else 50.0

            p_piv = (prev_h + prev_l + prev_c) / 3.0
            p_bc = (prev_h + prev_l) / 2.0
            p_tc = (p_piv - p_bc) + p_piv
            narrow_cpr = bool((abs(p_tc - p_bc) / p_piv * 100.0) <= 0.30) if p_piv > 0 else False

            sma50 = float(df["Close"].rolling(50).mean().iloc[-1]) if len(df) >= 50 else 0.0
            sma200 = float(df["Close"].rolling(200).mean().iloc[-1]) if len(df) >= 200 else 0.0
            h52 = float(df["High"].rolling(252).max().iloc[-1]) if len(df) >= 252 else float(df["High"].max())
            l52 = float(df["Low"].rolling(252).min().iloc[-1]) if len(df) >= 252 else float(df["Low"].min())

            ud_vol_ratio, inst_acc_days, is_pp, rs_20d = 1.0, 0, False, 0.0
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
                    ud_vol_ratio = round(float(d20.loc[up_m, "Volume"].sum()) / max(float(d20.loc[dn_m, "Volume"].sum()), 1.0), 2)
                    avg20 = float(d20["Volume"].mean())
                    cpos20 = ((d20["Close"] - d20["Low"]) / (d20["High"] - d20["Low"]).replace(0, np.nan)).fillna(0.5)
                    if avg20 > 0:
                        inst_acc_days = int((up_m & (d20["Volume"] >= avg20 * 1.35) & (cpos20 >= 0.50)).sum())
                    if len(d20) >= 12:
                        for off in (-1, -2):
                            bar = d20.iloc[off]
                            p10 = d20.iloc[off - 10 : off]
                            dn_v = p10.loc[p10["Close"] < p10["_pc"], "Volume"]
                            max_dn = float(dn_v.max()) if not dn_v.empty else 0.0
                            if (bar["Close"] > bar["_pc"]) and (bar["Close"] >= bar["Open"]) and (max_dn > 0) and (float(bar["Volume"]) > max_dn):
                                is_pp = True
                                break

            rows.append({
                "Fetch_T": ft, "T": sym, "Sector": SYM_TO_UNIFIED_SEC.get(sym, "OTHER"),
                "P": ltp, "O": op, "H": hi, "L": lo, "Prev_C": prev_c,
                "Prev_H": prev_h, "Prev_L": prev_l, "Day_C": day_c, "C": net_c,
                "VolX": vol_x, "VWAP": vwap, "Intra_EMA10": vwap, "ATR": atr,
                "Narrow_CPR": narrow_cpr, "Bull_P": bull_p, "Bear_P": bear_p,
                "SMA50": sma50, "SMA200": sma200, "High52W": h52, "Low52W": l52,
                "UD_Vol_Ratio": ud_vol_ratio, "Inst_Acc_Days": inst_acc_days,
                "Pocket_Pivot": is_pp, "RS_20D": rs_20d,
            })
        except Exception:
            continue

    return pd.DataFrame(rows)


def _process_5m(df_raw):
    if df_raw is None or df_raw.empty or "Close" not in df_raw.columns:
        return pd.DataFrame()
    d = df_raw.dropna(subset=["Close"]).copy()
    if d.empty:
        return pd.DataFrame()
    for c in ("Open", "High", "Low"):
        d[c] = d[c].fillna(d["Close"]) if c in d.columns else d["Close"]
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
    d = d.tail(375).copy()
    tp = (d["High"] + d["Low"] + d["Close"]) / 3.0
    sdate = d.index.date
    if "Volume" in d.columns and d["Volume"].sum() > 0:
        d["_tpv"] = tp * d["Volume"]
        vcum = d.groupby(sdate)["Volume"].cumsum().replace(0, np.nan)
        d["VWAP"] = (d.groupby(sdate)["_tpv"].cumsum() / vcum).fillna(tp)
        d = d.drop(columns=["_tpv"], errors="ignore")
    else:
        d["VWAP"] = tp.groupby(sdate).transform(lambda x: x.expanding().mean())
    return d.bfill().ffill()


def fetch_5m_batch(tkrs):
    tkrs = list(dict.fromkeys(tkrs))
    out = {}
    if not tkrs:
        return out, pd.DataFrame()
    raw = yf.download(tkrs, period="5d", interval="5m", progress=False, group_by="ticker", threads=10, timeout=20)
    if raw is None or raw.empty:
        return out, pd.DataFrame()
    if len(tkrs) == 1:
        p = _process_5m(raw)
        if not p.empty:
            out[tkrs[0]] = p
        raw.columns = pd.MultiIndex.from_product([tkrs, raw.columns]) if not isinstance(raw.columns, pd.MultiIndex) else raw.columns
    elif isinstance(raw.columns, pd.MultiIndex):
        lvl0 = set(raw.columns.get_level_values(0))
        for t in tkrs:
            if t in lvl0:
                p = _process_5m(raw[t])
                if not p.empty:
                    out[t] = p
    return out, raw


# =========================================================
# 4. QUANT ENGINES (ORDER-FLOW SNIPER & 5M CVD FLIP)
# =========================================================
def _detect_5m_cvd_flips(df_5m):
    bull_flips, bear_flips = [], []
    if df_5m is None or df_5m.empty or len(df_5m) < 2:
        return bull_flips, bear_flips
    running_cvd = prev_cvd = prev_delta = 0.0
    prev_day = prev_vwap_state = None
    last_bull_idx = last_bear_idx = -10
    abs_deltas = []

    for idx_i, (dt_idx, r) in enumerate(df_5m.iterrows()):
        o, h, l, c = float(r["Open"]), float(r["High"]), float(r["Low"]), float(r["Close"])
        v = float(r.get("Volume", 0) or 0)
        vw = float(r.get("VWAP", c) or c)
        cur_day = pd.Timestamp(dt_idx).date()
        above = bool(c >= vw)
        is_reset = (prev_day != cur_day) or (prev_vwap_state != above)
        if is_reset:
            running_cvd = 0.0
            prev_day, prev_vwap_state = cur_day, above

        rng = max(h - l, 0.001)
        clv = max(0.05, min(0.95, 0.50 + 0.50 * (0.60 * ((c - o) / rng) + 0.40 * (((c - l) - (h - c)) / rng))))
        buy_v = round(v * clv)
        delta_v = buy_v - round(v - buy_v)
        avg_abs = float(np.mean(abs_deltas[-10:])) if len(abs_deltas) >= 3 else max(abs(delta_v), 1.0)
        abs_deltas.append(abs(delta_v))

        prev_cvd = running_cvd
        running_cvd += delta_v
        if idx_i > 0:
            g_flip = (not is_reset and prev_cvd < 0 and running_cvd > 0) or (prev_delta < 0 and delta_v > 0 and running_cvd > 0 and c > o and prev_cvd <= 0)
            r_flip = (not is_reset and prev_cvd > 0 and running_cvd < 0) or (prev_delta > 0 and delta_v < 0 and running_cvd < 0 and c < o and prev_cvd >= 0)
            b_surge = (not is_reset and above and c > o and prev_cvd > 0 and running_cvd >= prev_cvd * 1.65 and delta_v >= avg_abs * 2.2)
            s_surge = (not is_reset and (not above) and c < o and prev_cvd < 0 and abs(running_cvd) >= abs(prev_cvd) * 1.65 and abs(delta_v) >= avg_abs * 2.2)
            if (g_flip or b_surge) and running_cvd >= 0 and (idx_i - last_bull_idx) >= 3:
                bull_flips.append(idx_i)
                last_bull_idx = idx_i
            elif (r_flip or s_surge) and running_cvd < 0 and (idx_i - last_bear_idx) >= 3:
                bear_flips.append(idx_i)
                last_bear_idx = idx_i
        prev_delta = delta_v
    return bull_flips, bear_flips


def run_orderflow_sniper(processed_5m, top_n=12, min_score=60):
    sniper_map = {}
    n_day_ret = n_30m_ret = 0.0
    nd = processed_5m.get("^NSEI")
    if nd is not None and not nd.empty:
        nd_td = nd[nd.index.date == nd.index.date[-1]]
        if len(nd_td) >= 2 and float(nd_td["Open"].iloc[0]) > 0:
            n_day_ret = (float(nd_td["Close"].iloc[-1]) / float(nd_td["Open"].iloc[0]) - 1.0) * 100.0
            n_30m_ret = (float(nd_td["Close"].iloc[-1]) / float(nd_td["Close"].iloc[max(0, len(nd_td) - 7)]) - 1.0) * 100.0

    buys, sells = [], []
    for ft, d in processed_5m.items():
        if "^" in ft or "=" in ft or len(d) < 25:
            continue
        try:
            c = d["Close"].astype(float)
            vol = d["Volume"].fillna(0.0).astype(float) if "Volume" in d.columns else pd.Series(0.0, index=d.index)
            ema9, ema21 = c.ewm(span=9, adjust=False).mean(), c.ewm(span=21, adjust=False).mean()
            delta = c.diff()
            gain = delta.clip(lower=0).ewm(alpha=1/14, adjust=False).mean()
            loss = (-delta.clip(upper=0)).ewm(alpha=1/14, adjust=False).mean()
            rsi14 = (100.0 - (100.0 / (1.0 + gain / loss.replace(0, np.nan)))).fillna(50.0)

            td = d[d.index.date == d.index.date[-1]]
            if len(td) < 3:
                continue
            ltp, op = float(td["Close"].iloc[-1]), float(td["Open"].iloc[0])
            hi, lo = float(td["High"].max()), float(td["Low"].min())
            vw = float(td["VWAP"].iloc[-1])
            e9, e21, rsi_now = float(ema9.iloc[-1]), float(ema21.iloc[-1]), float(rsi14.iloc[-1])

            pct_abv = float((td["Close"] > td["VWAP"]).mean())
            pct_blw = float((td["Close"] < td["VWAP"]).mean())
            rng = (td["High"] - td["Low"]).replace(0, np.nan)
            clv = ((td["Close"] - td["Low"]) / rng).fillna(0.5)
            rec_v, rec_c = td["Volume"].iloc[-min(len(td), 12):], clv.iloc[-min(len(td), 12):]
            b_ratio = float((rec_v * rec_c).sum() / rec_v.sum()) if rec_v.sum() > 0 else 0.5

            rs_day = ((ltp / op - 1.0) * 100.0 if op > 0 else 0.0) - n_day_ret
            rs_30m = ((ltp / float(td["Close"].iloc[max(0, len(td) - 7)]) - 1.0) * 100.0) - n_30m_ret
            v_base = float(vol.iloc[-25:-3].mean()) if len(vol) >= 25 else float(vol.mean())
            rvol = (float(td["Volume"].iloc[-3:].mean()) / v_base) if v_base > 0 else 1.0
            orb_h, orb_l = float(td["High"].iloc[:3].max()), float(td["Low"].iloc[:3].min())

            if ltp > vw and e9 >= e21 and ltp >= e21:
                sc = (12 if (ltp > e9 > e21 > vw) else 7) + (13 if pct_abv >= 0.75 else (8 if pct_abv >= 0.60 else 0))
                sc += (25 if b_ratio >= 0.62 else (16 if b_ratio >= 0.54 else (8 if b_ratio >= 0.48 else 0)))
                sc += (20 if (rs_day >= 1.0 and rs_30m >= 0.25) else (13 if (rs_day >= 0.4 or rs_30m >= 0.15) else (6 if rs_day > 0 else 0)))
                sc += (8 if rvol >= 1.4 else (4 if rvol >= 1.0 else 0)) + (7 if (ltp > orb_h or ltp >= hi * 0.993) else 0)
                sc += (15 if rsi_now >= 54 else (8 if rsi_now >= 48 else 0))
                if sc >= min_score:
                    buys.append({"sym": ft, "side": "buy", "score": int(min(99, sc))})
            elif ltp < vw and e9 <= e21 and ltp <= e21:
                s_ratio = 1.0 - b_ratio
                sc = (12 if (ltp < e9 < e21 < vw) else 7) + (13 if pct_blw >= 0.75 else (8 if pct_blw >= 0.60 else 0))
                sc += (25 if s_ratio >= 0.62 else (16 if s_ratio >= 0.54 else (8 if s_ratio >= 0.48 else 0)))
                sc += (20 if (rs_day <= -1.0 and rs_30m <= -0.25) else (13 if (rs_day <= -0.4 or rs_30m <= -0.15) else (6 if rs_day < 0 else 0)))
                sc += (8 if rvol >= 1.4 else (4 if rvol >= 1.0 else 0)) + (7 if (ltp < orb_l or ltp <= lo * 1.007) else 0)
                sc += (15 if rsi_now <= 46 else (8 if rsi_now <= 52 else 0))
                if sc >= min_score:
                    sells.append({"sym": ft, "side": "sell", "score": int(min(99, sc))})
        except Exception:
            continue

    for x in sorted(buys, key=lambda z: -z["score"])[:top_n]:
        sniper_map[x["sym"]] = x
    for x in sorted(sells, key=lambda z: -z["score"])[:top_n]:
        sniper_map[x["sym"]] = x
    return sniper_map


def find_exact_5m_hit(df_5m, today_str, lock_time_str, is_buy, sl, tg):
    if df_5m is None or df_5m.empty:
        return None, None
    d5 = df_5m[df_5m.index.strftime("%Y-%m-%d") == today_str]
    if d5.empty:
        return None, None
    try:
        lt_dt = pd.to_datetime(lock_time_str, format="%I:%M %p")
        lt_mins = lt_dt.hour * 60 + lt_dt.minute
        bm = d5.index.hour * 60 + d5.index.minute
        d5 = d5[(bm >= lt_mins) & (bm <= 930)]
    except Exception:
        pass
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
    return None, None


# =========================================================
# 5. MAIN BOT EXECUTION (TRACK EXISTING + SCAN NEW WITH 5 FILTERS)
# =========================================================
def run_bot():
    now_dt = now_ist()
    now_t = now_dt.time()
    today_str = now_dt.strftime("%Y-%m-%d")
    force_run = str(os.environ.get("FORCE_RUN", "0")).strip() == "1"

    if (not force_run) and (not is_market_hours()):
        print(f"[{now_dt.strftime('%Y-%m-%d %H:%M IST')}] Market closed. Skipping scan.")
        return

    ws = get_alerts_worksheet()
    all_sheet_rows = read_sheet_rows(ws)
    other_rows = [r for r in all_sheet_rows if str(r.get("Date", "")).strip()[:10] != today_str]
    today_rows = [r for r in all_sheet_rows if str(r.get("Date", "")).strip()[:10] == today_str]
    today_by_sym = {str(r["Symbol"]).upper().strip(): r for r in today_rows if str(r.get("Symbol", "")).strip()}

    print(f"[{now_dt.strftime('%H:%M IST')}] Fetching daily & live data for {len(SCAN_UNIVERSE)} symbols...")
    df_u_all = fetch_daily_universe(SCAN_UNIVERSE)
    if df_u_all.empty:
        print("Daily universe fetch returned empty. Exiting.")
        return

    live_lu = {str(r["T"]).strip(): r for _, r in df_u_all.iterrows()}

    # Select tickers for 5m download: Nifty + today's locked stocks + active movers
    active_cands = df_u_all[(df_u_all["Day_C"].abs() >= 0.8) | (df_u_all["VolX"] >= 1.2)]["Fetch_T"].tolist()
    locked_fts = [f"{s}.NS" for s in today_by_sym.keys()]
    req_5m = list(dict.fromkeys(["^NSEI"] + locked_fts + active_cands))
    processed_5m, _ = fetch_5m_batch(req_5m)

    # Sync true 5m VWAP & EMA10 into df_u_all
    for idx_r, r in df_u_all.iterrows():
        d5 = processed_5m.get(r["Fetch_T"])
        if d5 is not None and not d5.empty:
            if "VWAP" in d5.columns and float(d5["VWAP"].iloc[-1]) > 0:
                df_u_all.at[idx_r, "VWAP"] = float(d5["VWAP"].iloc[-1])
            if "EMA_10" in d5.columns and float(d5["EMA_10"].iloc[-1]) > 0:
                df_u_all.at[idx_r, "Intra_EMA10"] = float(d5["EMA_10"].iloc[-1])

    sheet_changed = False
    is_eod_now = now_t >= dt_time(15, 15)
    now_tm_str = now_dt.strftime("%I:%M %p")

    # ---------------------------------------------------------
    # STEP 1: UPDATE TODAY'S EXISTING LOCKED ALERTS (TGT / SL / EOD)
    # ---------------------------------------------------------
    for sym, rec in today_by_sym.items():
        old_oc = str(rec.get("Outcome", "")).upper().strip()
        old_st = str(rec.get("Status", "")).upper().strip()
        if old_oc in ("TGT", "SL", "EOD", "EXP") or ("TGT HIT" in old_st) or ("SL HIT" in old_st):
            continue

        r_now = live_lu.get(sym)
        if r_now is None:
            continue
        cur_p = round(float(r_now["P"]), 2)
        ent = float(rec.get("Entry", 0) or 0)
        sl = float(rec.get("SL", 0) or 0)
        tg = float(rec.get("Target", 0) or 0)
        is_buy = str(rec.get("Side", "BUY")).upper() == "BUY"
        was_wait = (old_oc == "WAIT") or ("WAITING" in old_st)

        triggered = not was_wait
        if was_wait and (not is_eod_now):
            if (is_buy and cur_p <= ent) or ((not is_buy) and cur_p >= ent):
                triggered = True

        new_st, new_oc, exit_p = rec.get("Status", "ACTIVE"), old_oc or "ACTIVE", cur_p
        notify_hit = False

        if triggered:
            c_out, c_tm = find_exact_5m_hit(processed_5m.get(f"{sym}.NS"), today_str, str(rec.get("Lock_Time", "09:15 AM")), is_buy, sl, tg)
            hit_tm = c_tm or now_tm_str
            if c_out == "TGT" or (is_buy and cur_p >= tg) or ((not is_buy) and cur_p <= tg):
                new_st, new_oc, exit_p, notify_hit = f"🎯 TGT HIT ({hit_tm})", "TGT", tg, True
            elif c_out == "SL" or (is_buy and cur_p <= sl) or ((not is_buy) and cur_p >= sl):
                new_st, new_oc, exit_p, notify_hit = f"🛑 SL HIT ({hit_tm})", "SL", sl, True
            elif is_eod_now:
                new_st, new_oc, exit_p = "🔒 EOD CLOSE (03:15 PM)", "EOD", cur_p
            else:
                new_st, new_oc, exit_p = ("🟢 ACTIVE" if is_buy else "🔴 ACTIVE"), "ACTIVE", cur_p
        else:
            if is_eod_now:
                new_st, new_oc, exit_p = "🚫 NO ENTRY", "EXP", ent
            else:
                new_st, new_oc, exit_p = "⏳ WAITING ENTRY", "WAIT", ent

        pnl_pct = round((((exit_p - ent) / ent * 100.0) if is_buy else ((ent - exit_p) / ent * 100.0)), 2) if (triggered and ent > 0) else 0.0
        rec["Live_LTP"] = cur_p
        rec["Status"] = new_st
        rec["Outcome"] = new_oc
        rec["PnL_Pct"] = pnl_pct
        sheet_changed = True

        if notify_hit:
            send_telegram(
                f"{new_st} — <b>{sym} ({rec['Side']})</b>\n"
                f"Entry: ₹{ent:.2f} | Exit: ₹{exit_p:.2f} | P&L: <b>{pnl_pct:+.2f}%</b>"
            )

    # ---------------------------------------------------------
    # STEP 2: SCAN NEW ALERTS (10:00 AM - 2:00 PM IST, MAX 8/DAY)
    # ---------------------------------------------------------
    in_scan_window = (dt_time(10, 0) <= now_t <= dt_time(14, 0)) or force_run
    slots_left = max(0, MAX_DAILY_ALERTS - len(today_by_sym))

    if in_scan_window and slots_left > 0:
        nifty_day_c = 0.0
        nd = processed_5m.get("^NSEI")
        if nd is not None and not nd.empty:
            nd_td = nd[nd.index.date == nd.index.date[-1]]
            if not nd_td.empty and float(nd_td["Open"].iloc[0]) > 0:
                nifty_day_c = ((float(nd_td["Close"].iloc[-1]) - float(nd_td["Open"].iloc[0])) / float(nd_td["Open"].iloc[0])) * 100.0

        df_m = df_u_all[df_u_all["T"].isin(FNO_STRICT_SET)]
        buy_ratio = float((df_m["P"] > df_m["VWAP"]).sum()) / max(len(df_m), 1)
        allow_buy = not (buy_ratio <= 0.42)
        allow_sell = not (buy_ratio >= 0.58)
        strong_trend_day = (buy_ratio >= 0.65) or (buy_ratio <= 0.35)

        # Unified 15-Sector Live Strength & Locked Sectors Today
        sec_grp = df_u_all[df_u_all["Sector"] != "OTHER"].groupby("Sector")["Day_C"].agg(["mean", "count"])
        sec_valid = sec_grp[sec_grp["count"] >= 3]["mean"]
        sec_mean_map = sec_valid.to_dict()
        top_bull_secs = set(sec_valid[sec_valid > 0.15].sort_values(ascending=False).head(4).index)
        top_bear_secs = set(sec_valid[sec_valid < -0.15].sort_values(ascending=True).head(4).index)

        locked_sectors = {SYM_TO_UNIFIED_SEC.get(s, "OTHER") for s in today_by_sym.keys()}
        locked_sectors.discard("OTHER")

        min_buy_move = max(1.0, nifty_day_c * 1.25) if nifty_day_c > 0 else 1.0
        min_sell_move = min(-1.0, nifty_day_c * 1.25) if nifty_day_c < 0 else -1.0
        min_vol_x = 1.4 if now_t <= dt_time(10, 45) else 1.25
        is_morning = now_t <= dt_time(11, 30)
        is_lunch = dt_time(11, 30) <= now_t <= dt_time(13, 15)

        sniper_map = run_orderflow_sniper(processed_5m)
        del_map = fetch_nse_delivery_pct()
        oi_map = fetch_nse_oi_spurts()

        df_u = df_u_all[(df_u_all["Day_C"].abs() >= 1.0) & (df_u_all["VolX"] >= min_vol_x)].copy()
        all_ranked = []

        for _, row in df_u.iterrows():
            sym = str(row["T"]).strip()
            if sym in today_by_sym:
                continue
            ft = row["Fetch_T"]
            ltp, op, hi, lo = float(row["P"]), float(row["O"]), float(row["H"]), float(row["L"])
            vwap = float(row["VWAP"])
            ema10 = float(row["Intra_EMA10"] or vwap)
            day_c, vol_x = float(row["Day_C"]), float(row["VolX"])
            prev_h, prev_l = float(row["Prev_H"]), float(row["Prev_L"])
            bull_p, bear_p = float(row["Bull_P"]), float(row["Bear_P"])

            is_b = allow_buy and (ltp > ema10) and (ltp > vwap) and (day_c >= min_buy_move)
            is_s = allow_sell and (ltp < ema10) and (ltp < vwap) and (day_c <= min_sell_move)
            if not (is_b or is_s):
                continue

            # FILTER 1: Pure F&O SELL + Daily ATR >= 1.8%
            if is_s and sym not in FNO_STRICT_SET:
                continue
            daily_atr = float(row["ATR"] or (ltp * 0.02))
            if (daily_atr / max(ltp, 1.0) * 100.0) < 1.8:
                continue

            d5 = processed_5m.get(ft)
            if d5 is None or d5.empty:
                continue
            td = d5[d5.index.date == d5.index.date[-1]]
            if len(td) < 3:
                continue

            # CLEAN VWAP IGNITION DETECTOR (0.8%–1.8% Body + 2.5x+ Vol + Strong Close)
            is_clean_ign = False
            ign_vol_x = 0.0
            if "Volume" in d5.columns and len(d5) >= 8:
                v_base_ign = float(d5["Volume"].iloc[:-2].tail(20).mean())
                if v_base_ign > 0:
                    for k_off in (-1, -2):
                        ib = td.iloc[k_off]
                        ip = td.iloc[k_off - 1]
                        io, ih, il, ic = float(ib["Open"]), float(ib["High"]), float(ib["Low"]), float(ib["Close"])
                        iv = float(ib["Volume"])
                        ivw = float(ib["VWAP"]) if ("VWAP" in td.columns and pd.notna(ib["VWAP"])) else vwap
                        irng = max(ih - il, 0.001)
                        if iv < (v_base_ign * 2.5) or ((irng / max(io, 1.0)) * 100.0) > 2.3:
                            continue
                        if is_b:
                            b_pct = ((ic - io) / max(io, 1.0)) * 100.0
                            c_pos = (ic - il) / irng
                            from_vw = (il <= ivw * 1.004) or (io <= ivw * 1.004) or (float(ip["Low"]) <= ivw * 1.004)
                            if (0.8 <= b_pct <= 1.8) and (c_pos >= 0.75) and (ic > ivw) and from_vw and (ltp >= ic * 0.996):
                                is_clean_ign = True
                                ign_vol_x = round(iv / v_base_ign, 1)
                                break
                        else:
                            b_pct = ((io - ic) / max(io, 1.0)) * 100.0
                            c_pos = (ih - ic) / irng
                            from_vw = (ih >= ivw * 0.996) or (io >= ivw * 0.996) or (float(ip["High"]) >= ivw * 0.996)
                            if (0.8 <= b_pct <= 1.8) and (c_pos >= 0.75) and (ic < ivw) and from_vw and (ltp <= ic * 1.004):
                                is_clean_ign = True
                                ign_vol_x = round(iv / v_base_ign, 1)
                                break

            # FILTER 2: ATR Fuel & VWAP Extension (Clean VWAP Ignition gets 75% / 2.0% room)
            atr_used_pct = (max(hi - lo, abs(ltp - op)) / max(daily_atr, 0.01)) * 100.0
            vwap_dist_pct = (abs(ltp - vwap) / max(vwap, 1.0)) * 100.0
            max_atr_cap = 75.0 if is_clean_ign else 65.0
            max_vwap_cap = 2.0 if is_clean_ign else 1.5
            if atr_used_pct > max_atr_cap or vwap_dist_pct > max_vwap_cap:
                continue

            # FILTER 3: Unified Sector Alignment + Max 1 Per Sector
            sec = str(row["Sector"])
            if sec != "OTHER" and sec in locked_sectors:
                continue
            sec_avg = sec_mean_map.get(sec, 0.0)
            if (is_b and sec_avg < -0.15) or (is_s and sec_avg > 0.15):
                continue
            sec_bonus = 4.0 if ((is_b and sec in top_bull_secs) or (is_s and sec in top_bear_secs)) else 0.0
            if "Volume" in d5.columns and len(d5) >= 5:
                v_med = float(d5["Volume"].iloc[:-1].tail(20).median())
                recent_v = float(td["Volume"].iloc[-2:].max()) if len(td) >= 2 else float(td["Volume"].iloc[-1])
                if v_med <= 0 or recent_v < (v_med * 1.10):
                    continue

            ema_s = td["EMA_10"]
            e_prev3 = float(ema_s.iloc[-4]) if len(ema_s) >= 4 else float(ema_s.iloc[0])
            e_slope = ((float(ema_s.iloc[-1]) - e_prev3) / e_prev3 * 100.0) if e_prev3 > 0 else 0.0
            if (is_b and e_slope < 0.06) or (is_s and e_slope > -0.06):
                continue

            atr_5m = max(float(td["ATR_13"].iloc[-1]), ltp * 0.0025)
            side = "BUY" if is_b else "SELL"
            matched, buckets = [], set()
            bonus_prob = 0
            has_bo = False

            # Bucket: TREND
            rec10 = td.tail(10)
            is_10ema = (
                (float((rec10["Close"] > rec10["VWAP"]).mean()) >= 0.80 and bool((rec10["Close"].tail(3) > ema_s.tail(3)).all()) and e_slope >= 0.08 and ((ltp <= ema10 * 1.006) or (ltp >= hi * 0.996)))
                if is_b else
                (float((rec10["Close"] < rec10["VWAP"]).mean()) >= 0.80 and bool((rec10["Close"].tail(3) < ema_s.tail(3)).all()) and e_slope <= -0.08 and ((ltp >= ema10 * 0.994) or (ltp <= lo * 1.004)))
            )
            if is_10ema:
                matched.append("🌊10EMA-Trend"); buckets.add("TREND"); bonus_prob += 7; has_bo = True

            if is_clean_ign:
                matched.append(f"🔥VWAP-Ign({ign_vol_x:.1f}x)"); buckets.add("BREAKOUT"); bonus_prob += 9; has_bo = True
            else:
                rec6 = td.tail(6)
                if len(rec6) >= 3:
                    if (is_b and (rec6["Low"].iloc[:-1] <= rec6["VWAP"].iloc[:-1]).any()) or (is_s and (rec6["High"].iloc[:-1] >= rec6["VWAP"].iloc[:-1]).any()):
                        matched.append("⚡VWAP-Cross"); buckets.add("TREND"); bonus_prob += 5

            # Bucket: FLOW
            sn = sniper_map.get(ft)
            if sn and ((sn["side"] == "buy" and is_b) or (sn["side"] == "sell" and is_s)):
                matched.append(f"🎯Sniper({sn['score']}%)"); buckets.add("FLOW"); bonus_prob += 8

            bf, sf = _detect_5m_cvd_flips(td)
            if is_b and bf and (len(td) - bf[-1]) <= 3:
                matched.append("🔬CVD-Flip BUY"); buckets.add("FLOW"); bonus_prob += 7
            elif is_s and sf and (len(td) - sf[-1]) <= 3:
                matched.append("🔬CVD-Flip SELL"); buckets.add("FLOW"); bonus_prob += 7

            # Bucket: BREAKOUT
            if is_morning and abs(day_c) >= 1.2:
                if (is_b and ltp > op and (op - lo) <= ltp * 0.006) or (is_s and ltp < op and (hi - op) <= ltp * 0.006):
                    matched.append("🔥1Hr-ORB"); buckets.add("BREAKOUT"); bonus_prob += 6; has_bo = True
                if is_s and (hi - op) <= ltp * 0.003:
                    matched.append("🩸Gap&Go"); buckets.add("BREAKOUT"); bonus_prob += 7; has_bo = True

            if (not is_lunch) or strong_trend_day:
                if (((prev_h - prev_l) / max(prev_l, 1.0)) <= 0.025 or bool(row["Narrow_CPR"])) and ((is_b and ltp > op) or (is_s and ltp < op)):
                    matched.append("💥NR7-BO"); buckets.add("BREAKOUT"); bonus_prob += 5; has_bo = True
                if is_b and ltp > prev_h:
                    matched.append("💥PDH-BO"); buckets.add("BREAKOUT"); bonus_prob += 6; has_bo = True
                elif is_s and ltp < prev_l:
                    lb = td.iloc[-1]
                    lb_r = max(0.01, float(lb["High"] - lb["Low"]))
                    if ltp <= vwap * 0.997 and float(lb["High"]) <= vwap * 1.001 and ((float(lb["High"]) - float(lb["Close"])) / lb_r) >= 0.58:
                        matched.append("🩸PDL-BO"); buckets.add("BREAKOUT"); bonus_prob += 6; has_bo = True

            open_drv = (abs(op - lo) < ltp * 0.003) if is_b else (abs(op - hi) < ltp * 0.003)
            if (25 + (20 if vol_x >= 1.2 else 0) + (30 if (bull_p if is_b else bear_p) >= 75 else 0) + (25 if open_drv else 0)) >= 70:
                matched.append("🤖All-Moves"); buckets.add("BREAKOUT"); bonus_prob += 5

            # Bucket: CATALYST
            del_v = float(del_map.get(sym, 0.0) or 0.0)
            if is_b and float(row["UD_Vol_Ratio"]) >= 1.30 and float(row["RS_20D"]) > 0 and (row["SMA50"] <= 0 or ltp > row["SMA50"]) and (int(row["Inst_Acc_Days"]) >= 2 or bool(row["Pocket_Pivot"]) or del_v >= 50.0) and bull_p >= 60.0:
                matched.append("🏦Inst-Trend"); buckets.add("CATALYST"); bonus_prob += 7; has_bo = True
            elif is_s and float(row["UD_Vol_Ratio"]) <= 0.78 and float(row["RS_20D"]) < -1.0 and (row["SMA50"] <= 0 or ltp < row["SMA50"]) and (del_v == 0.0 or del_v >= 40.0) and bear_p >= 60.0:
                matched.append("🏦Inst-Dump"); buckets.add("CATALYST"); bonus_prob += 7; has_bo = True

            oi_info = oi_map.get(sym)
            if oi_info:
                oi_pct = float(oi_info.get("pct_oi", 0.0) or 0.0)
                if oi_pct >= 8.0 and vol_x >= 1.1:
                    if is_b and bull_p >= 58.0:
                        matched.append(f"🔥OI-Long(+{oi_pct:.0f}%)"); buckets.add("CATALYST"); bonus_prob += 8; has_bo = True
                    elif is_s and bear_p >= 58.0:
                        matched.append(f"🩸OI-Short(+{oi_pct:.0f}%)"); buckets.add("CATALYST"); bonus_prob += 8; has_bo = True
            # FILTER 4: True Multi-Bucket Confluence
            if len(buckets) < 2 or len(matched) < 2:
                continue

            fresh_pts = 4.0 if vwap_dist_pct <= 0.75 else (2.0 if vwap_dist_pct <= 1.15 else 0.0)
            pwr_score = 15.0 + (min(abs(day_c), 2.2) * 3.0) + (min(vol_x, 5.0) * 2.2) + fresh_pts + sec_bonus
            raw_prob = int(min(99, round(56 + (pwr_score * 0.58) + bonus_prob + (4 if len(buckets) >= 3 else 0) + (4 if (bull_p if is_b else bear_p) >= 75 else 0))))
            if raw_prob < 85:
                continue

            # Optimal Entry, SL & Target
            rec_bars = td.iloc[-6:-1] if len(td) >= 6 else td.iloc[:-1]
            sw_lo = float(rec_bars["Low"].min()) if not rec_bars.empty else float(td["Low"].iloc[-1])
            sw_hi = float(rec_bars["High"].max()) if not rec_bars.empty else float(td["High"].iloc[-1])
            direct_e = has_bo or is_10ema

            if is_b:
                if direct_e:
                    ent_p, is_trig = round(ltp, 2), True
                else:
                    pb_s = max(ema10, vwap)
                    if (ltp - pb_s) > (0.6 * atr_5m):
                        ent_p, is_trig = round(max(pb_s, ltp - 0.5 * atr_5m), 2), False
                    else:
                        ent_p, is_trig = round(ltp, 2), True
                raw_sl = min(sw_lo - 0.25 * atr_5m, ent_p - 1.1 * atr_5m)
                if is_10ema:
                    raw_sl = min(raw_sl, ema10 - 0.5 * atr_5m)
                risk = float(np.clip(ent_p - raw_sl, max(0.8 * atr_5m, ent_p * 0.004), min(2.4 * atr_5m, ent_p * 0.014)))
                sl_p, tg_p = round(ent_p - risk, 2), round(max(ent_p + risk * 2.2, hi if (hi - ent_p) >= risk * 1.4 else 0), 2)
            else:
                if direct_e:
                    ent_p, is_trig = round(ltp, 2), True
                else:
                    pb_r = min(ema10, vwap)
                    if (pb_r - ltp) > (0.6 * atr_5m):
                        ent_p, is_trig = round(min(pb_r, ltp + 0.5 * atr_5m), 2), False
                    else:
                        ent_p, is_trig = round(ltp, 2), True
                raw_sl = max(sw_hi + 0.25 * atr_5m, ent_p + 1.1 * atr_5m)
                if is_10ema:
                    raw_sl = max(raw_sl, ema10 + 0.5 * atr_5m)
                risk = float(np.clip(raw_sl - ent_p, max(0.8 * atr_5m, ent_p * 0.004), min(2.4 * atr_5m, ent_p * 0.014)))
                sl_p, tg_p = round(ent_p + risk, 2), round(min(ent_p - risk * 2.2, lo if (ent_p - lo) >= risk * 1.4 else 999999), 2)

            # FILTER 5: Daily Clean-Room Hurdle Check (>= 1.5x Risk)
            min_room = risk * 1.5
            if is_b:
                hurdles = [lv for lv in (float(row["SMA50"]), float(row["SMA200"]), float(row["High52W"])) if lv > ent_p]
                if any((lv - ent_p) < min_room for lv in hurdles):
                    continue
            else:
                hurdles = [lv for lv in (float(row["SMA50"]), float(row["SMA200"]), float(row["Low52W"])) if 0 < lv < ent_p]
                if any((ent_p - lv) < min_room for lv in hurdles):
                    continue

            init_st = ("🟢 ACTIVE" if is_b else "🔴 ACTIVE") if is_trig else "⏳ WAITING ENTRY"
            all_ranked.append({
                "sym": sym, "sector": sec, "side": side, "prob": raw_prob,
                "n_buckets": len(buckets), "n_strats": len(matched), "score": int(min(39, round(pwr_score))),
                "vol_x": round(vol_x, 1), "strats": " + ".join(matched[:3]),
                "entry": ent_p, "sl": sl_p, "tg": tg_p, "ltp": round(ltp, 2),
                "status": init_st, "outcome": "ACTIVE" if is_trig else "WAIT",
                "lock_time": now_tm_str,
            })

        all_ranked.sort(key=lambda x: (-x["n_buckets"], -x["prob"], -x["n_strats"], -x["score"], -x["vol_x"]))
        used_secs = set(locked_sectors)
        picked = []
        for cand in all_ranked:
            if len(picked) >= min(2, slots_left):
                break
            if cand["sector"] != "OTHER" and cand["sector"] in used_secs:
                continue
            picked.append(cand)
            if cand["sector"] != "OTHER":
                used_secs.add(cand["sector"])

        for nc in picked:
            today_by_sym[nc["sym"]] = {
                "Date": today_str,
                "Lock_Time": nc["lock_time"],
                "Symbol": nc["sym"],
                "Side": nc["side"],
                "Strategies": nc["strats"],
                "Entry": nc["entry"],
                "SL": nc["sl"],
                "Target": nc["tg"],
                "Live_LTP": nc["ltp"],
                "Status": nc["status"],
                "Outcome": nc["outcome"],
                "PnL_Pct": 0.0,
            }
            sheet_changed = True
            send_telegram(
                f"🔔 <b>5m ALERT: {nc['sym']} ({nc['side']})</b>\n"
                f"🏭 Sector: {nc['sector']} | ⏰ {nc['lock_time']} | {nc['status']}\n"
                f"💰 Entry: <b>₹{nc['entry']}</b>\n"
                f"🛑 SL: <b>₹{nc['sl']}</b> | 🎯 TGT: <b>₹{nc['tg']}</b>\n"
                f"⚡ Setups ({nc['n_buckets']} Buckets): {nc['strats']}"
            )
            print(f"[NEW ALERT] {nc['sym']} ({nc['side']}) | {nc['sector']} | Entry: {nc['entry']} SL: {nc['sl']} TGT: {nc['tg']}")

    if sheet_changed:
        merged_rows = other_rows + list(today_by_sym.values())
        write_sheet_rows(ws, merged_rows)
        print(f"[{now_dt.strftime('%H:%M IST')}] Synced {len(today_by_sym)} today alerts to Google Sheet.")
    else:
        print(f"[{now_dt.strftime('%H:%M IST')}] No sheet updates needed (Today locked: {len(today_by_sym)}).")


if __name__ == "__main__":
    run_bot()
