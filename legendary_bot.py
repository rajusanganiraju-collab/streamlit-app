import os
import json
from io import StringIO
from datetime import datetime
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import requests
import yfinance as yf
import gspread
from google.oauth2.service_account import Credentials

# =========================================================
# 🏆 LEGENDARY SWING EOD BOT (GitHub Actions -> Google Sheets)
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
            if len(df) < 20:
                continue
            df.index = pd.to_datetime(df.index).tz_localize(None)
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

            if "Volume" in df.columns and len(df) >= 6:
                avg5 = float(df["Volume"].iloc[-6:-1].mean())
                vol_x = round(float(df["Volume"].iloc[-1]) / avg5, 1) if avg5 > 0 else 0.0
            else:
                vol_x = 0.0

            ema20 = float(df["Close"].ewm(span=20, adjust=False).mean().iloc[-1])
            sma20 = float(df["Close"].rolling(20).mean().iloc[-1])
            sma50 = float(df["Close"].rolling(50).mean().iloc[-1]) if len(df) >= 50 else 0.0
            sma150 = float(df["Close"].rolling(150).mean().iloc[-1]) if len(df) >= 150 else 0.0
            sma200 = float(df["Close"].rolling(200).mean().iloc[-1]) if len(df) >= 200 else 0.0
            sma150_20d = float(df["Close"].rolling(150).mean().iloc[-21]) if len(df) >= 170 else 0.0
            sma200_20d = float(df["Close"].rolling(200).mean().iloc[-21]) if len(df) >= 220 else 0.0
            high_52w = float(df["High"].rolling(252).max().iloc[-1]) if len(df) >= 252 else float(df["High"].max())
            low_52w = float(df["Low"].rolling(252).min().iloc[-1]) if len(df) >= 252 else float(df["Low"].min())

            delta_d = df["Close"].diff()
            gain_2 = delta_d.clip(lower=0).ewm(alpha=1 / 2, adjust=False).mean()
            loss_2 = -delta_d.clip(upper=0).ewm(alpha=1 / 2, adjust=False).mean()
            rsi2 = float((100 - (100 / (1 + gain_2 / loss_2.replace(0, np.nan)))).fillna(50).iloc[-1])

            box_top_20 = float(df["High"].iloc[-21:-1].max()) if len(df) >= 25 else high_52w
            box_bot_20 = float(df["Low"].iloc[-21:-1].min()) if len(df) >= 25 else low_52w
            pb_52w = ((high_52w - ltp) / high_52w * 100.0) if high_52w > 0 else 0.0

            vcp_contract, vcp_vol_dry = False, False
            if len(df) >= 60:
                min60 = float(df["Low"].iloc[-60:].min())
                r60 = (float(df["High"].iloc[-60:].max()) - min60) / min60 if min60 > 0 else 0.0
                min10 = float(df["Low"].iloc[-10:].min())
                r10 = (float(df["High"].iloc[-10:].max()) - min10) / min10 if min10 > 0 else 0.0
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
                "ATR": atr, "EMA20": ema20, "SMA20": sma20, "SMA50": sma50, "SMA150": sma150,
                "SMA200": sma200, "SMA150_20D": sma150_20d, "SMA200_20D": sma200_20d,
                "High52W": high_52w, "Low52W": low_52w, "Box_Top20": box_top_20, "Box_Bot20": box_bot_20,
                "Pullback_52W": pb_52w, "VCP_Contract": vcp_contract, "VCP_Vol_Dry": vcp_vol_dry,
                "RSI2": rsi2, "UD_Vol_Ratio": ud_ratio, "Inst_Acc_Days": acc_days,
                "Pocket_Pivot": is_pp, "RS_20D": rs20, "RS_60D": rs60
            })
        except Exception:
            continue

    return pd.DataFrame(rows), daily_ohlc_map, latest_mkt_date


def calc_leg_entry_sl_tgt(row_dict, strat_name):
    strat_u = str(strat_name or "").upper()
    is_sell = any(k in strat_u for k in ("🔴", "52WL", "SELL", "DOWN", "STAGE 4"))
    is_b = not is_sell

    ltp = float(row_dict.get("P", 0) or 0)
    if ltp <= 0:
        return None
    atr = float(row_dict.get("ATR", 0) or 0)
    if atr <= 0:
        atr = max(ltp * 0.025, 1.0)

    ema20 = float(row_dict.get("EMA20", 0) or 0)
    sma20 = float(row_dict.get("SMA20", 0) or 0)
    sma50 = float(row_dict.get("SMA50", 0) or 0)
    sma150 = float(row_dict.get("SMA150", 0) or 0)
    box_top = float(row_dict.get("Box_Top20", 0) or 0)
    box_bot = float(row_dict.get("Box_Bot20", 0) or 0)
    h52 = float(row_dict.get("High52W", 0) or 0)
    l52 = float(row_dict.get("Low52W", 0) or 0)

    entry_p = round(ltp, 2)
    if is_b:
        if "DARVAS" in strat_u and box_top > 0 and box_bot > 0:
            entry_p = round(max(ltp, box_top) if "BREAKOUT" in strat_u else ltp, 2)
            raw_sl, rr_mult = box_bot, 2.5
        elif "VCP" in strat_u:
            raw_sl = max(box_bot, entry_p - 1.5 * atr) if box_bot > 0 else (entry_p - 1.5 * atr)
            rr_mult = 2.5
        elif "HOLY GRAIL" in strat_u and ema20 > 0:
            raw_sl, rr_mult = ema20 - (0.5 * atr), 2.5
        elif "RSI(2)" in strat_u:
            raw_sl, rr_mult = entry_p - (1.5 * atr), 1.8
        elif "STAGE 2" in strat_u:
            raw_sl = (sma50 - 0.5 * atr) if (sma50 > 0 and sma50 < entry_p) else (entry_p - 2.0 * atr)
            rr_mult = 3.0
        elif "ZANGER" in strat_u:
            raw_sl, rr_mult = entry_p - (1.5 * atr), 3.0
        elif "KING" in strat_u or "SMA BASE" in strat_u:
            sup_ma = sma50 if (sma50 > 0 and sma50 <= entry_p * 1.02) else (sma150 if sma150 > 0 else entry_p - 1.5 * atr)
            raw_sl, rr_mult = sup_ma - (0.5 * atr), 2.5
        else:
            raw_sl, rr_mult = entry_p - (1.5 * atr), 2.5

        risk = float(np.clip(entry_p - raw_sl, entry_p * 0.02, entry_p * 0.08))
        sl_p = round(entry_p - risk, 2)
        tgt_p = round(entry_p + (risk * rr_mult), 2)
        if "RSI(2)" in strat_u and sma20 > entry_p * 1.02:
            tgt_p = round(sma20, 2)
        elif ("HOLY GRAIL" in strat_u or "52WH" in strat_u) and h52 > entry_p * 1.04:
            tgt_p = round(max(tgt_p, h52), 2)
    else:
        risk = float(np.clip(1.5 * atr, entry_p * 0.02, entry_p * 0.08))
        sl_p = round(entry_p + risk, 2)
        tgt_p = round(entry_p - (risk * 2.5), 2)
        if l52 > 0 and l52 < entry_p * 0.96:
            tgt_p = round(min(tgt_p, l52), 2)

    return {"Side": "BUY" if is_b else "SELL", "Entry": entry_p, "SL": sl_p, "Target": tgt_p}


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
            lv = calc_leg_entry_sl_tgt(rr.to_dict(), strat_lbl)
            if lv:
                picks.append({"Strategy": strat_lbl, "Symbol": str(rr["T"]).upper().strip(), **lv})

    del_s = df_f["T"].map(lambda s: float(del_map.get(str(s).strip().upper(), 0.0))).astype(float)
    s1 = df_f[has_h & (df_f["P"] > df_f["SMA50"]) & (df_f["P"] > df_f["SMA200"]) & (df_f["Pullback_52W"] <= 22.0) & (df_f["RS_20D"] > 0) & (df_f["UD_Vol_Ratio"] >= 1.30) & ((df_f["Inst_Acc_Days"] >= 2) | df_f["Pocket_Pivot"] | (del_s >= 55.0))].copy()
    if not s1.empty:
        s1["_lsc"] = s1["UD_Vol_Ratio"] * 5 + s1["Inst_Acc_Days"] * 2 + s1["RS_20D"] * 0.5
        _push(s1, "🏦 Inst Accumulation")

    s2 = df_f[vcp_base].copy()
    if not s2.empty:
        s2["_lsc"] = (25.0 - s2["Pullback_52W"]) + np.where(s2["VCP_Contract"], 5, 0) + np.where(s2["VCP_Vol_Dry"], 4, 0)
        _push(s2, "📈 Minervini VCP")

    s3 = df_f[vcp_base & df_f["VCP_Contract"] & df_f["VCP_Vol_Dry"]].copy()
    if not s3.empty:
        s3["_lsc"] = 20.0 - ((s3["Box_Top20"] - s3["Box_Bot20"]) / (s3["Box_Bot20"] + 0.01) * 100)
        _push(s3, "📉 Strict VCP")

    s4 = df_f[has_h & (df_f["P"] > df_f["SMA50"]) & (df_f["SMA50"] > df_f["SMA150"]) & (df_f["L"] <= df_f["EMA20"] * 1.015) & (df_f["P"] >= df_f["EMA20"] * 0.995) & (df_f["Day_C"] > 0)].copy()
    if not s4.empty:
        s4["_lsc"] = s4["VolX"] * 2 + s4["Day_C"]
        _push(s4, "🧲 20-EMA Holy Grail")

    s5 = df_f[has_h & (df_f["P"] > df_f["SMA200"]) & (df_f["P"] < df_f["SMA20"]) & ((df_f["RSI2"] <= 10.0) | ((df_f["RSI2"] <= 25.0) & (df_f["P"] > df_f["O"])))].copy()
    if not s5.empty:
        s5["_lsc"] = 30.0 - s5["RSI2"]
        _push(s5, "📉 RSI(2) Connors")

    box_w = ((df_f["Box_Top20"] - df_f["Box_Bot20"]) / (df_f["Box_Bot20"] + 0.001)) <= 0.22
    d_tr = has_h & min_c1 & min_c2 & min_c3 & (df_f["P"] >= df_f["High52W"] * 0.85) & box_w
    s6a = df_f[d_tr & (df_f["P"] >= df_f["Box_Top20"] * 0.998) & (df_f["VolX"] >= 1.2)].copy()
    if not s6a.empty:
        s6a["_lsc"] = s6a["VolX"] * 3 + s6a["Day_C"]
        _push(s6a, "📦 Darvas Breakout")
    s6b = df_f[d_tr & (df_f["P"] >= df_f["Box_Top20"] * 0.975) & (df_f["P"] <= df_f["Box_Top20"] * 1.01)].copy()
    if not s6b.empty:
        s6b["_lsc"] = s6b["VolX"] * 2 + (25.0 - s6b["Pullback_52W"])
        _push(s6b, "📦 Darvas Modified")

    s7 = df_f[has_h & (df_f["P"] > df_f["SMA150"]) & (df_f["SMA50"] > df_f["SMA150"]) & (df_f["SMA150"] > df_f["SMA150_20D"]) & (df_f["P"] <= df_f["SMA150"] * 1.20) & (df_f["P"] >= df_f["High52W"] * 0.75)].copy()
    if not s7.empty:
        s7["_lsc"] = ((s7["SMA150"] - s7["SMA150_20D"]) / (s7["SMA150_20D"] + 0.01)) * 200 + s7["VolX"]
        _push(s7, "📈 Weinstein Stage 2")

    c_pos = (df_f["P"] - df_f["L"]) / ((df_f["H"] - df_f["L"]) + 0.001)
    s8 = df_f[has_h & (df_f["VolX"] >= 1.8) & min_c1 & min_c2 & (df_f["P"] >= df_f["High52W"] * 0.80) & (c_pos >= 0.70) & (df_f["P"] >= df_f["Box_Top20"] * 0.99)].copy()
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

    d52l = ((df_f["P"] - df_f["Low52W"]) / (df_f["Low52W"] + 0.01)) * 100.0
    s10s = df_f[has_h & (df_f["P"] < df_f["SMA200"]) & (d52l <= 15.0)].copy()
    if not s10s.empty:
        s10s["_lsc"] = 15.0 - d52l.loc[s10s.index]
        _push(s10s, "🔴 52WL Breakdown")

    return picks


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
    today_dt = now_ist().date()
    today_str = today_dt.strftime("%Y-%m-%d")
    is_manual = (os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch") or (os.environ.get("FORCE_SCAN") == "1")

    ws = connect_sheet()
    vals = ws.get_all_values()
    records = []
    active_pairs = set()
    active_syms = set()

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
            if oc == "ACTIVE":
                active_pairs.add((st_n, sy_n))
                active_syms.add(sy_n)

    df_univ, daily_map, latest_mkt_date = fetch_universe_daily_data(extra_syms=active_syms)
    if df_univ.empty:
        print("No market data fetched. Exiting.")
        return

    entry_date_to_use = latest_mkt_date or today_str
    is_trading_day = (latest_mkt_date == today_str)

    # 1. Update all existing ACTIVE swing trades using Daily OHLC
    tgt_hits_today, sl_hits_today = [], []
    eval_ref_dt = pd.to_datetime(entry_date_to_use).date()

    for rec in records:
        if rec["Outcome"] != "ACTIVE":
            continue
        sym = rec["Symbol"]
        is_b = (rec["Side"] == "BUY")
        ent, sl, tg = rec["Entry"], rec["SL"], rec["Target"]
        ed_ts = pd.to_datetime(rec["Entry_Date"], errors="coerce")
        if pd.isna(ed_ts) or ent <= 0:
            continue

        d_df = daily_map.get(sym)
        if d_df is None or d_df.empty:
            continue

        d_post = d_df[d_df.index.date > ed_ts.date()]
        hit_oc, hit_dt = None, None
        for dt_i, bar in d_post.iterrows():
            hi_v, lo_v = float(bar["High"]), float(bar["Low"])
            hit_s = (lo_v <= sl) if is_b else (hi_v >= sl)
            hit_t = (hi_v >= tg) if is_b else (lo_v <= tg)
            if hit_s:
                hit_oc, hit_dt = "SL", dt_i.date()
                break
            if hit_t:
                hit_oc, hit_dt = "TGT", dt_i.date()
                break

        if hit_oc == "TGT":
            days_h = max(1, (hit_dt - ed_ts.date()).days)
            pnl_p = round(((tg - ent) / ent * 100.0) if is_b else ((ent - tg) / ent * 100.0), 2)
            rec.update({
                "Live_LTP": round(tg, 2), "Exit_Date": hit_dt.strftime("%Y-%m-%d"),
                "Days_Held": days_h, "Status": f"🎯 TGT HIT ({hit_dt.strftime('%d-%b')})",
                "Outcome": "TGT", "PnL_Pct": pnl_p
            })
            tgt_hits_today.append(f"{sym} ({rec['Strategy']}, {pnl_p:+.1f}%)")
        elif hit_oc == "SL":
            days_h = max(1, (hit_dt - ed_ts.date()).days)
            pnl_p = round(((sl - ent) / ent * 100.0) if is_b else ((ent - sl) / ent * 100.0), 2)
            rec.update({
                "Live_LTP": round(sl, 2), "Exit_Date": hit_dt.strftime("%Y-%m-%d"),
                "Days_Held": days_h, "Status": f"🛑 SL HIT ({hit_dt.strftime('%d-%b')})",
                "Outcome": "SL", "PnL_Pct": pnl_p
            })
            sl_hits_today.append(f"{sym} ({rec['Strategy']}, {pnl_p:+.1f}%)")
        else:
            cur_p = float(d_df["Close"].iloc[-1])
            days_h = max(0, (eval_ref_dt - ed_ts.date()).days)
            pnl_p = round(((cur_p - ent) / ent * 100.0) if is_b else ((ent - cur_p) / ent * 100.0), 2)
            rec.update({
                "Live_LTP": round(cur_p, 2), "Days_Held": days_h,
                "Status": f"{'🟢' if is_b else '🔴'} ACTIVE ({days_h}d)",
                "PnL_Pct": pnl_p
            })

    # 2. Scan & Lock New Legendary Swing Setups (On trading days or manual runs)
    new_added = []
    if is_trading_day or is_manual:
        del_map = fetch_nse_delivery_pct()
        picks = scan_legendary_picks(df_univ, del_map, cap_per_strat=8)
        existing_on_date = {(r["Entry_Date"], r["Strategy"], r["Symbol"]) for r in records}
        for pk in picks:
            pair = (pk["Strategy"], pk["Symbol"])
            if pair in active_pairs or (entry_date_to_use, pk["Strategy"], pk["Symbol"]) in existing_on_date:
                continue
            records.append({
                "Entry_Date": entry_date_to_use, "Strategy": pk["Strategy"], "Symbol": pk["Symbol"],
                "Side": pk["Side"], "Entry": pk["Entry"], "SL": pk["SL"], "Target": pk["Target"],
                "Live_LTP": pk["Entry"], "Exit_Date": "-", "Days_Held": 0,
                "Status": "🟢 ACTIVE (0d)" if pk["Side"] == "BUY" else "🔴 ACTIVE (0d)",
                "Outcome": "ACTIVE", "PnL_Pct": 0.0
            })
            active_pairs.add(pair)
            new_added.append(pk)
    else:
        print(f"Holiday / Weekend detected (today={today_str}, latest_mkt={latest_mkt_date}). Skipped new entries.")

    # 3. Save back to Google Sheets
    out_rows = [LEG_COLS] + [[r.get(c, "") for c in LEG_COLS] for r in records]
    ws.clear()
    try:
        ws.update(range_name="A1", values=out_rows, value_input_option="RAW")
    except TypeError:
        ws.update("A1", out_rows, value_input_option="RAW")

    print(f"Done [{entry_date_to_use}]: New={len(new_added)}, TGT={len(tgt_hits_today)}, SL={len(sl_hits_today)}, Total={len(records)}")

    # 4. Optional Telegram EOD Summary
    if new_added or tgt_hits_today or sl_hits_today:
        lines = [f"🏆 <b>LEGENDARY SWING EOD ({entry_date_to_use})</b>"]
        if tgt_hits_today:
            lines.append("🎯 <b>TGT Hits:</b> " + ", ".join(tgt_hits_today[:8]))
        if sl_hits_today:
            lines.append("🛑 <b>SL Hits:</b> " + ", ".join(sl_hits_today[:8]))
        if new_added:
            uniq_new = list(dict.fromkeys([f"{p['Symbol']} ({p['Side']})" for p in new_added]))
            lines.append(f"🆕 <b>New Setups Locked ({len(new_added)}):</b> " + ", ".join(uniq_new[:12]))
        send_telegram_summary("\n".join(lines))


if __name__ == "__main__":
    main()
