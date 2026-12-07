import streamlit as st
import yfinance as yf
import pandas as pd
import gspread
from google.oauth2.service_account import Credentials
import json
import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import requests
import time
import threading
import concurrent.futures
from datetime import datetime, time as dt_time
from zoneinfo import ZoneInfo
import html as _html

# =========================================================
# 🧠 GEMINI AI ANALYST & SMART DOMINO ENGINE (ZERO-PIP REST API)
# =========================================================
def _get_gemini_api_key():
    try:
        return str(st.secrets["gemini"]["api_key"]).strip().strip('"').strip("'")
    except Exception:
        return ""

@st.cache_data(ttl=86400, show_spinner=False)
def _get_working_gemini_models(api_key):
    """మీ API Key లో ఉన్న అత్యంత వేగవంతమైన (Flash-Lite & Flash) మోడల్స్ లిస్ట్ తెస్తుంది"""
    fast_models = []
    try:
        r = requests.get(f"https://generativelanguage.googleapis.com/v1beta/models?key={api_key}", timeout=10)
        if r.status_code == 200:
            models = r.json().get("models", [])
            valid = [
                m["name"].replace("models/", "") for m in models
                if "generateContent" in m.get("supportedGenerationMethods", [])
                and "gemini" in m.get("name", "").lower()
                and not any(x in m.get("name", "").lower() for x in ("vision", "embedding", "imagen", "tts", "audio", "robotics", "computer-use"))
            ]
            for pref in ("gemini-2.5-flash-lite", "gemini-flash-lite-latest", "gemini-2.0-flash-lite", "gemini-2.0-flash", "gemini-flash-latest", "gemini-3-flash"):
                for v in valid:
                    if pref in v and v not in fast_models:
                        fast_models.append(v)
            for v in valid:
                if "flash" in v and v not in fast_models:
                    fast_models.append(v)
            for v in valid:
                if v not in fast_models:
                    fast_models.append(v)
    except Exception:
        pass
    return fast_models if fast_models else ["gemini-flash-lite-latest", "gemini-flash-latest"]

def _call_gemini_api(prompt, json_mode=False):
    api_key = _get_gemini_api_key()
    if not api_key:
        return False, "⚠️ .streamlit/secrets.toml లో [gemini] api_key కనిపించలేదు!"

    candidate_models = _get_working_gemini_models(api_key)
    gen_cfg = {
        "temperature": 0.1 if json_mode else 0.2,
        "maxOutputTokens": 2500 if json_mode else 600
    }
    if json_mode:
        gen_cfg["responseMimeType"] = "application/json"

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": gen_cfg
    }

    last_err = ""
    for model_name in candidate_models[:3]:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}"
        try:
            r = requests.post(url, json=payload, timeout=45)
            if r.status_code == 200:
                j = r.json()
                candidates = j.get("candidates", [])
                if candidates and "content" in candidates[0]:
                    parts = candidates[0]["content"].get("parts", [])
                    txt = "".join(p.get("text", "") for p in parts if "text" in p)
                    if txt.strip():
                        return True, txt.strip()
            last_err = f"HTTP {r.status_code}: {r.text[:100]}"
        except Exception as e:
            last_err = f"{type(e).__name__}: {str(e)[:80]}"
            continue

    _get_working_gemini_models.clear()
    return False, f"⚠️ AI Error: {last_err}"

@st.cache_data(ttl=300, show_spinner=False)
def gemini_stock_sniper_verdict(sym, ltp, day_c, vwap, ema10, rvol, bull_p, atr, strat_tag, news_hl=""):
    """స్టాక్ యొక్క 5m VWAP, Volume, Order-Flow మరియు News విశ్లేషించి తెలుగులో ట్రేడ్ ప్లాన్ ఇస్తుంది"""
    prompt = (
        f"You are an elite NSE Intraday & Swing Quant Trader. Analyze this live stock setup and reply in crisp Telugu (3 short bullet points only):\n"
        f"Stock: {sym} | LTP: ₹{ltp:.2f} ({day_c:+.2f}%) | 5m VWAP: ₹{vwap:.2f} | 5m EMA10: ₹{ema10:.2f}\n"
        f"Relative Volume (RVOL): {rvol:.1f}x | Buyer Power: {bull_p:.0f}% | ATR: ₹{atr:.2f}\n"
        f"Scanner Signal: {strat_tag} | Latest News: {news_hl or 'No major news'}\n\n"
        f"Give exact Telugu output in 3 points:\n"
        f"1. 🎯 ట్రెండ్ క్వాలిటీ: (ఇది నిజమైన ఇన్‌స్టిట్యూషనల్ మూవ్ ఆ లేక ట్రాప్ ఆ?)\n"
        f"2. ⚡ ట్రేడ్ లెవెల్స్: (ఎంట్రీ, స్టాప్-లాస్ SL మరియు టార్గెట్ T1/T2)\n"
        f"3. ⚠️ రిస్క్ అలర్ట్: (ఏ ధర కంటే కింద/పైన ట్రేడ్ అవాయిడ్ చేయాలి?)"
    )
    ok, res = _call_gemini_api(prompt, json_mode=False)
    return res.replace("\n", "<br>") if ok else res

@st.cache_data(ttl=600, show_spinner=False)
def gemini_batch_domino_news(headlines_tuple):
    """బ్రేకింగ్ న్యూస్ హెడ్‌లైన్స్ చదివి ఏ స్టాక్ పెరుగుతుందో (Winner), ఏది పడుతుందో (Victim) JSON లో ఇస్తుంది"""
    if not headlines_tuple:
        return []
    joined_news = "\n".join([f"{i}. {h}" for i, h in enumerate(headlines_tuple[:10])])
    prompt = (
        "You are an Indian Stock Market (NSE) Domino-Effect & Supply-Chain Analyst.\n"
        "Read these news headlines and return ONLY a valid JSON array of objects for headlines that impact NSE stocks.\n"
        "Each object must have:\n"
        '- "idx": integer index of the headline (0 to 9)\n'
        '- "winners": array of uppercase NSE stock symbols (e.g. ["HAL", "BEL"]) that benefit\n'
        '- "victims": array of uppercase NSE stock symbols (e.g. ["INDIGO", "ASIANPAINT"]) that get hurt\n'
        '- "te_rule": 1-sentence Telugu explanation of why Winner rises and Victim falls.\n\n'
        f"Headlines:\n{joined_news}"
    )
    ok, res = _call_gemini_api(prompt, json_mode=True)
    if ok:
        try:
            return json.loads(res)
        except Exception:
            pass
    return []

try:
    from dhanhq import marketfeed
except Exception:
    marketfeed = None

try:
    from dhanhq import DhanContext
except Exception:
    DhanContext = None

# =========================================================
# 🔥 GLOBAL LIVE PRICES (Thread Safe)
# =========================================================

# --- 1. PAGE CONFIGURATION ---
st.set_page_config(page_title="Market Heatmap", page_icon="📊", layout="wide")
st.markdown("""
    <style>
    div[data-testid="stNotification"] { display: none !important; }
    iframe[title="streamlit_autorefresh.st_autorefresh"] { display: none !important; }
    *[data-stale="true"] { 
        opacity: 1 !important; 
        filter: none !important; 
        transition: none !important; 
    }
    div[data-testid="stElementContainer"] { opacity: 1 !important; }
    </style>
""", unsafe_allow_html=True)

# =========================================================
# 🔒 SHARED STATE — Streamlit prati rerun ki script re-execute chestundi, kabatti module-level dict reset ayyi
# websocket thread rasina prices UI ki raavu. Anduke cache_resource lo pettali.
# =========================================================
@st.cache_resource
def _shared_state(cache_ver=5):
    return {'prices': {}, 'lock': threading.Lock(), 'diag_lock': threading.Lock(),
            'diag': {'errors': {}, 'last_error': '', 'last_fetch': {}},
            'ws': {'status': 'not started', 'ticks': 0, 'last_tick': 0.0, 'error': '', 'symbols': 0, 'lib': ''},
            'rl_lock': threading.Lock(), 'rl_last': [0.0], 'deadline': [0.0]}


_SS = _shared_state()
LIVE_PRICES_GLOBAL = _SS['prices']
LIVE_PRICES_LOCK = _SS['lock']

# --- 2. GOOGLE SHEETS CONNECTION ---
@st.cache_resource(show_spinner=False)
def init_connection():
    try:
        creds_json = st.secrets["gcp_service_account"]
    except KeyError:
        st.error("❌ Missing 'gcp_service_account' in secrets.toml")
        st.stop()
    # 🔧 FIX: Streamlit Cloud TOML table (dict) / JSON string రెండింటికీ support
    creds_dict = json.loads(creds_json) if isinstance(creds_json, str) else dict(creds_json)
    scopes = ["https://www.googleapis.com/auth/spreadsheets", "https://www.googleapis.com/auth/drive"]
    creds = Credentials.from_service_account_info(creds_dict, scopes=scopes)
    client = gspread.authorize(creds)
    db_sheet = client.open("Trading_DB")
    p_ws = db_sheet.worksheet("Portfolio")
    t_ws = db_sheet.worksheet("TradeBook")
    exp_ws = db_sheet.worksheet("Expenses")
    dues_ws = db_sheet.worksheet("Fixed_Dues")
    return p_ws, t_ws, exp_ws, dues_ws

try:
    port_ws, trade_ws, exp_ws, dues_ws = init_connection()
except Exception as e:
    st.error(f"గూగుల్ షీట్ కనెక్ట్ అవ్వలేదు బాస్! Error: {e}")
    st.stop()

# --- 3. DATA LOAD & SAVE FUNCTIONS ---
@st.cache_data(ttl=180, show_spinner=False)
def load_portfolio():
    try:
        records = port_ws.get_all_records()
        df = pd.DataFrame(records) if records else pd.DataFrame(columns=['Symbol', 'Buy_Price', 'Quantity', 'Date', 'SL', 'T1', 'T2'])
        if not df.empty and 'Stock Name' in df.columns:
            df.rename(columns={'Stock Name': 'Symbol', 'Buy Price': 'Buy_Price', 'Buy Date': 'Date'}, inplace=True)
            for col in ['SL', 'T1', 'T2']:
                if col not in df.columns: df[col] = 0.0
        return df
    except:
        return pd.DataFrame(columns=['Symbol', 'Buy_Price', 'Quantity', 'Date', 'SL', 'T1', 'T2'])

@st.cache_data(ttl=30, show_spinner=False)
def load_closed_trades():
    try:
        records = trade_ws.get_all_records()
        df = pd.DataFrame(records) if records else pd.DataFrame(columns=['Buy_Date', 'Sell_Date', 'Symbol', 'Quantity', 'Buy_Price', 'Sell_Price', 'PnL_Rs', 'PnL_Pct'])
        if not df.empty and 'Stock Name' in df.columns:
            df.rename(columns={'Stock Name': 'Symbol', 'Buy Price': 'Buy_Price', 'Sell Price': 'Sell_Price', 'Buy Date': 'Buy_Date', 'Sell Date': 'Sell_Date', 'Profit/Loss': 'PnL_Rs'}, inplace=True)
        if 'Buy_Date' not in df.columns:
            df.insert(0, 'Buy_Date', '-')
        if 'PnL_Pct' not in df.columns:
            df['PnL_Pct'] = 0.0
        return df
    except:
        return pd.DataFrame(columns=['Buy_Date', 'Sell_Date', 'Symbol', 'Quantity', 'Buy_Price', 'Sell_Price', 'PnL_Rs', 'PnL_Pct'])

def save_portfolio(df):
    port_ws.clear()
    df = df.fillna("")
    port_ws.update([df.columns.values.tolist()] + df.values.tolist())
    load_portfolio.clear()

def save_closed_trades(df):
    df = df.dropna(how='all').reset_index(drop=True)
    trade_ws.clear()
    df = df.fillna("")
    trade_ws.update([df.columns.values.tolist()] + df.values.tolist())
    load_closed_trades.clear()

# --- 4. AUTO RUN & STATE MANAGEMENT ---
if 'pause_refresh' not in st.session_state:
    st.session_state.pause_refresh = False
if 'pinned_stocks' not in st.session_state:
    st.session_state.pinned_stocks = []
if 'custom_alerts' not in st.session_state:
    st.session_state.custom_alerts = {}
if 'active_sec' not in st.session_state:
    st.session_state.active_sec = None
if 'alert_triggered' not in st.session_state:
    st.session_state.alert_triggered = set()

TOP_SECTOR_STOCKS = {
    "NIFTY IT": ["TCS", "INFY", "HCLTECH", "WIPRO", "TECHM", "COFORGE", "PERSISTENT", "LTIM", "KPITTECH", "TATAELXSI"],
    "NIFTY AUTO": ["M&M", "MARUTI", "BAJAJ-AUTO", "EICHERMOT", "HEROMOTOCO", "TVSMOTOR", "ASHOKLEY", "BHARATFORG", "SONACOMS", "MOTHERSON"],
    "NIFTY METAL": ["TATASTEEL", "JSWSTEEL", "HINDALCO", "VEDL", "NMDC", "SAIL", "JINDALSTEL", "HINDCOPPER", "HINDZINC", "NATIONALUM"],
    "NIFTY PHARMA": ["SUNPHARMA", "CIPLA", "DRREDDY", "DIVISLAB", "LUPIN", "AUROPHARMA", "TORNTPHARM", "LAURUSLABS", "ZYDUSLIFE", "GRANULES"],
    "NIFTY FMCG": ["ITC", "HINDUNILVR", "NESTLEIND", "BRITANNIA", "TATACONSUM", "DABUR", "GODREJCP", "MARICO", "COLPAL", "VBL"],
    "NIFTY ENERGY": ["RELIANCE", "ONGC", "NTPC", "POWERGRID", "COALINDIA", "BPCL", "TATAPOWER", "IOC", "OIL", "GAIL"],
    "NIFTY REALTY": ["DLF", "GODREJPROP", "OBEROIRLTY", "PRESTIGE", "LODHA", "PHOENIXLTD", "BRIGADE", "SOBHA"],
    "🛡️ AEROSPACE & DEFENSE": ["HAL", "BEL", "BDL", "MAZDOCK", "COCHINSHIP", "DATAPATTNS", "MTARTECH", "ZENTEC", "BEML", "MIDHANI", "PARAS", "ASTRAMICRO"],
    "📈 CAPITAL MARKETS": ["BSE", "MCX", "CDSL", "ANGELONE", "CAMS", "HDFCAMC", "NAM-INDIA", "UTIAMC", "ANANDRATHI", "MOTILALOFS", "IEX", "KFINTECH"],
    "🚆 RAILWAYS & INFRA": ["RVNL", "IRCON", "IRFC", "RITES", "CONCOR", "IRCTC", "RAILTEL", "TITAGARH", "JWL", "BEML", "LT", "NCC"],
    "⚡ POWER & GREEN ENERGY": ["TATAPOWER", "NTPC", "POWERGRID", "PFC", "RECLTD", "IREDA", "SJVN", "NHPC", "SUZLON", "INOXWIND", "CESC", "TORNTPOWER"],
    "🧪 CHEMICALS & FERTILIZERS": ["COROMANDEL", "PIIND", "SRF", "NAVINFLUOR", "DEEPAKNTR", "CLEAN", "VINATIORGA", "ATUL", "AARTIIND", "CHAMBLFERT", "FACT", "EPIGRAL"],
    "🔌 EMS & SEMICONDUCTORS": ["DIXON", "KAYNES", "SYRMA", "AMBER", "PGEL", "CYIENT", "MOSCHIP", "TEJASNET", "POLYCAB", "KEI", "HAVELLS", "ABB"],
    "🏦 PSU & PVT BANKS": ["SBIN", "BANKBARODA", "PNB", "CANBK", "UNIONBANK", "INDIANB", "HDFCBANK", "ICICIBANK", "AXISBANK", "KOTAKBANK", "FEDERALBNK", "KARURVYSYA"]
}


st.markdown("""
    <style>
    .stApp { background-color: #0e1117; color: #ffffff; }
    .block-container { padding-top: 3.5rem !important; padding-bottom: 1rem !important; }
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .sticky-header) { position: sticky !important; top: 0 !important; z-index: 9999 !important; background-color: #0e1117 !important; padding-top: 15px !important; padding-bottom: 5px !important; border-bottom: 1px solid #30363d !important; }
    .stRadio label, .stRadio p, div[role="radiogroup"] p { color: #ffffff !important; font-weight: normal !important; }
    div.stButton > button p, div.stButton > button span { color: #ffffff !important; font-weight: normal !important; font-size: 14px !important; }
    .t-name { font-size: 13px; font-weight: normal !important; margin-bottom: 2px; }
    .t-price { font-size: 17px; font-weight: normal !important; margin-bottom: 2px; }
    .t-pct { font-size: 12px; font-weight: normal !important; }
    .t-score { position: absolute; top: 3px; left: 3px; font-size: 10px; background: rgba(0,0,0,0.4); padding: 1px 4px; border-radius: 3px; color: #ffd700; font-weight: normal !important; }
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .filter-marker) { display: flex !important; flex-direction: row !important; flex-wrap: nowrap !important; justify-content: space-between !important; align-items: center !important; gap: 6px !important; width: 100% !important; }
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .filter-marker) > div[data-testid="stElementContainer"]:has(.filter-marker) { display: none !important; }
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .filter-marker) > div[data-testid="stElementContainer"] { flex: 1 1 0px !important; min-width: 0 !important; width: 100% !important; }
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .filter-marker) div.stButton > button { width: 100% !important; height: 38px !important; padding: 0px !important; }
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .filter-marker) div.stButton > button p { font-size: clamp(9px, 2.5vw, 13px) !important; white-space: nowrap !important; margin: 0 !important; }
    div[data-testid="stVerticalBlock"]:has(> div:nth-child(1) .fluid-board) { display: grid !important; gap: 12px !important; align-items: start !important; }
    div[data-testid="stVerticalBlock"]:has(> div:nth-child(1) .fluid-board) > div:nth-child(1) { display: none !important; }
    @media screen and (min-width: 1700px) { div[data-testid="stVerticalBlock"]:has(> div:nth-child(1) .fluid-board) { grid-template-columns: repeat(8, 1fr) !important; } }
    @media screen and (min-width: 1400px) and (max-width: 1699px) { div[data-testid="stVerticalBlock"]:has(> div:nth-child(1) .fluid-board) { grid-template-columns: repeat(6, 1fr) !important; } }
    @media screen and (min-width: 1100px) and (max-width: 1399px) { div[data-testid="stVerticalBlock"]:has(> div:nth-child(1) .fluid-board) { grid-template-columns: repeat(5, 1fr) !important; } }
    @media screen and (min-width: 850px) and (max-width: 1099px) { div[data-testid="stVerticalBlock"]:has(> div:nth-child(1) .fluid-board) { grid-template-columns: repeat(4, 1fr) !important; } }
    @media screen and (min-width: 651px) and (max-width: 849px) { div[data-testid="stVerticalBlock"]:has(> div:nth-child(1) .fluid-board) { grid-template-columns: repeat(3, 1fr) !important; } }
    @media screen and (max-width: 650px) { div[data-testid="stVerticalBlock"]:has(> div:nth-child(1) .fluid-board) { grid-template-columns: repeat(2, 1fr) !important; gap: 6px !important; } }
    div[data-testid="stVerticalBlock"]:has(> div:nth-child(1) .fluid-board) > div[data-testid="stVerticalBlock"] { background-color: #161b22 !important; border: 1px solid #30363d !important; border-radius: 8px !important; padding: 5px !important; position: relative !important; width: 100% !important; }
    div[data-testid="stVerticalBlock"]:has(> div:nth-child(1) .fluid-board) > div[data-testid="stVerticalBlock"] div[data-testid="stCheckbox"] { position: absolute !important; top: 10px !important; left: 10px !important; z-index: 100 !important; }
    div[data-testid="stVerticalBlock"]:has(> div:nth-child(1) .fluid-board) > div[data-testid="stVerticalBlock"] > div[data-testid="stElementContainer"]:has(div[data-testid="stCheckbox"]),
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .pro-mini-board) > div[data-testid="stVerticalBlock"] > div[data-testid="stElementContainer"]:has(div[data-testid="stCheckbox"]) { margin-bottom: -45px !important; position: relative !important; z-index: 50 !important; }
    div[data-testid="stPopoverBody"] div[data-testid="stElementContainer"]:has(div[data-testid="stCheckbox"]) { margin-bottom: 6px !important; position: static !important; }
    div[data-testid="stPopoverBody"] div[data-testid="stCheckbox"] label { padding: 4px 2px !important; min-height: 24px !important; }
    div[data-testid="stCheckbox"] label { padding: 0 !important; min-height: 0 !important; }
    div.stButton > button { border-radius: 8px !important; border: 1px solid #30363d !important; background-color: #161b22 !important; height: 45px !important; }
    .heatmap-grid { display: grid; grid-template-columns: repeat(10, 1fr); gap: 8px; padding: 5px 0; }
    .stock-card { border-radius: 4px; padding: 8px 4px; text-align: center; text-decoration: none !important; color: white !important; display: flex; flex-direction: column; justify-content: center; height: 90px; position: relative; box-shadow: 0 1px 3px rgba(0,0,0,0.3); transition: transform 0.2s; }
    .stock-card:hover { transform: scale(1.05); z-index: 10; box-shadow: 0 4px 8px rgba(0,0,0,0.5); }
    .bull-card { background-color: #1e5f29 !important; } .bear-card { background-color: #b52524 !important; } .neut-card { background-color: #30363d !important; } 
    .bull-card-2 { background-color: #238636 !important; } .bull-card-3 { background-color: #2ea043 !important; box-shadow: 0 0 10px rgba(46,160,67,0.55); }
    .bear-card-2 { background-color: #d63633 !important; } .bear-card-3 { background-color: #ff4d4d !important; box-shadow: 0 0 10px rgba(248,81,73,0.55); }
    .idx-card { background-color: #0d47a1 !important; border: 1px solid #1976d2; } 
    @media screen and (max-width: 1400px) { .heatmap-grid { grid-template-columns: repeat(8, 1fr); } }
    @media screen and (max-width: 1100px) { .heatmap-grid { grid-template-columns: repeat(6, 1fr); } }
    @media screen and (max-width: 800px) { .heatmap-grid { grid-template-columns: repeat(4, 1fr); } }
    @media screen and (max-width: 600px) { .heatmap-grid { grid-template-columns: repeat(3, 1fr); gap: 6px; } .stock-card { height: 95px; } .t-name { font-size: 12px; } .t-price { font-size: 16px; } .t-pct { font-size: 11px; } }
    .custom-hr { border: 0; height: 1px; background: #30363d; margin: 15px 0; }
    .term-table { width: 100%; border-collapse: collapse; margin-bottom: 15px; font-family: monospace; font-size: 11.5px; color: #e6edf3; background-color: #0e1117; table-layout: fixed; }
    .term-table th { padding: 6px 4px; text-align: center; border: 1px solid #30363d; font-weight: bold; overflow: hidden; }
    .term-table td { padding: 6px 4px; text-align: center; border: 1px solid #30363d; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .term-table a { color: inherit; text-decoration: none; border-bottom: 1px dashed rgba(255,255,255,0.4); } 
    .term-table a:hover { color: #58a6ff !important; text-decoration: none; border-bottom: 1px solid #58a6ff; } 
    .term-head-buy { background-color: #1e5f29; color: white; text-align: left !important; padding-left: 10px !important; font-size:13px; }
    .term-head-sell { background-color: #b52524; color: white; text-align: left !important; padding-left: 10px !important; font-size:13px; }
    .term-head-ind { background-color: #9e6a03; color: white; text-align: left !important; padding-left: 10px !important; font-size:13px; }
    .term-head-brd { background-color: #0d47a1; color: white; text-align: left !important; padding-left: 10px !important; font-size:13px; }
    .term-head-port { background-color: #4a148c; color: white; text-align: left !important; padding-left: 10px !important; font-size:14px; }
    .term-head-swing { background-color: #005a9e; color: white; text-align: left !important; padding-left: 10px !important; font-size:14px; }
    .term-head-high { background-color: #b71c1c; color: white; text-align: left !important; padding-left: 10px !important; font-size:14px; }
    .term-head-levels { background-color: #004d40; color: white; text-align: left !important; padding-left: 10px !important; font-size:14px; }
    .term-head-fund { background-color: #d29922; color: #161b22; text-align: left !important; padding-left: 10px !important; font-size:14px; }
    .row-dark { background-color: #161b22; } .row-light { background-color: #0e1117; }
    .text-green { color: #3fb950; font-weight: bold; } .text-red { color: #f85149; font-weight: bold; }
    .t-symbol { text-align: left !important; font-weight: bold; }
    .port-total { background-color: #21262d; font-weight: bold; font-size: 13px; }
    </style>
""", unsafe_allow_html=True)

# --- 5. DATA SETUP & SECTOR MAPPING ---
INDICES_MAP = {"^NSEI": "NIFTY", "^NSEBANK": "BANKNIFTY", "^INDIAVIX": "INDIA VIX", "^GSPC": "SPX", "^GDAXI": "DAX", "INR=X": "USD/INR"}
TV_INDICES_URL = {"^NSEI": "NSE:NIFTY", "^NSEBANK": "NSE:BANKNIFTY", "^INDIAVIX": "NSE:INDIAVIX", "^GSPC": "SP:SPX", "^GDAXI": "XETR:DAX", "INR=X": "FX_IDC:USDINR"}

SECTOR_INDICES_MAP = {
    "^CNXIT": "NIFTY IT", "^CNXAUTO": "NIFTY AUTO", "^CNXMETAL": "NIFTY METAL",
    "^CNXPHARMA": "NIFTY PHARMA", "^CNXFMCG": "NIFTY FMCG", "^CNXENERGY": "NIFTY ENERGY", "^CNXREALTY": "NIFTY REALTY"
}
TV_SECTOR_URL = {
    "^CNXIT": "NSE:CNXIT", "^CNXAUTO": "NSE:CNXAUTO", "^CNXMETAL": "NSE:CNXMETAL",
    "^CNXPHARMA": "NSE:CNXPHARMA", "^CNXFMCG": "NSE:CNXFMCG", "^CNXENERGY": "NSE:CNXENERGY", "^CNXREALTY": "NSE:CNXREALTY"
}
COMMODITY_MAP = { "GC=F": "GOLD", "SI=F": "SILVER", "CL=F": "CRUDE OIL", "NG=F": "NATURAL GAS", "HG=F": "COPPER" }

MUTUAL_FUNDS = {
    "🏆 2026 MORNINGSTAR AWARD WINNERS": [
        "Nippon India Large Cap Fund Direct Growth", "Parag Parikh Flexi Cap Fund Direct Growth",
        "HDFC Mid-Cap Opportunities Fund Direct Growth", "ICICI Prudential Short Term Fund Direct Growth",
        "Kotak Corporate Bond Fund Direct Growth", "ICICI Prudential All Seasons Bond Fund Direct Growth"
    ],
    "⭐ MORNINGSTAR BEST OF BREED (Top Picks)": [
        "Nippon India Large Cap Fund Direct Growth", "Mirae Asset Large & Midcap Fund Direct Growth",
        "Kotak Equity Opportunities Fund Direct Growth", "Franklin India Flexi Cap Fund Direct Growth",
        "Nippon India Multi Cap Fund Direct Growth"
    ],
    "🔥 AGGRESSIVE SMALL CAP (Highest CAGR)": [
        "Quant Small Cap Fund Direct Growth", "Nippon India Small Cap Fund Direct Growth",
        "SBI Small Cap Fund Direct Growth", "Axis Small Cap Fund Direct Growth",
        "Tata Small Cap Fund Direct Growth", "Kotak Small Cap Fund Direct Growth",
        "HDFC Small Cap Fund Direct Growth", "DSP Small Cap Fund Direct Plan Growth",
        "Bandhan Emerging Businesses Fund Direct Growth", "Edelweiss Small Cap Fund Direct Growth"
    ],
    "🚀 HIGH GROWTH MID CAP": [
        "Motilal Oswal Midcap Fund Direct Growth", "Quant Mid Cap Fund Direct Growth",
        "Nippon India Growth Fund Direct Growth", "HDFC Mid-Cap Opportunities Fund Direct Growth",
        "Kotak Emerging Equity Fund Direct Growth", "SBI Magnum Midcap Fund Direct Growth",
        "DSP Midcap Fund Direct Plan Growth", "Axis Midcap Fund Direct Growth",
        "Tata Mid Cap Growth Fund Direct Growth", "Edelweiss Mid Cap Fund Direct Growth"
    ],
    "🌟 CONSISTENT FLEXI & MULTI CAP": [
        "Parag Parikh Flexi Cap Fund Direct Growth", "Quant Active Fund Direct Growth",
        "Quant Flexi Cap Fund Direct Growth", "HDFC Flexi Cap Fund Direct Growth",
        "SBI Flexicap Fund Direct Growth", "Kotak Flexicap Fund Direct Growth",
        "UTI Flexi Cap Fund Direct Growth", "DSP Flexi Cap Fund Direct Plan Growth",
        "Axis Flexi Cap Fund Direct Growth"
    ],
    "🏭 THEMATIC & SECTORAL (Alpha Generators)": [
        "Quant Infrastructure Fund Direct Growth", "SBI PSU Fund Direct Growth",
        "ICICI Prudential Technology Fund Direct Growth", "Tata Digital India Fund Direct Growth",
        "Nippon India Pharma Fund Direct Growth", "ICICI Prudential Infrastructure Fund Direct Growth",
        "SBI Healthcare Opportunities Fund Direct Growth", "Aditya Birla Sun Life PSU Equity Fund Direct Growth",
        "HDFC Defence Fund Direct Growth", "CPSE ETF"
    ],
    "🏛️ STABLE LARGE CAP & VALUE FUNDS": [
        "SBI Contra Fund Direct Growth", "ICICI Prudential Bluechip Fund Direct Growth",
        "SBI Bluechip Fund Direct Growth", "HDFC Top 100 Fund Direct Growth",
        "Mirae Asset Large Cap Fund Direct Growth", "Axis Bluechip Fund Direct Growth",
        "Kotak Bluechip Fund Direct Growth", "Bandhan Sterling Value Fund Direct Growth",
        "Tata Large Cap Fund Direct Growth"
    ]
}

@st.cache_data(ttl=86400, show_spinner=False)
def fetch_mf_performance():
    tasks = []
    for cat, funds_list in MUTUAL_FUNDS.items():
        for name in funds_list:
            tasks.append((name, cat))
            
    def fetch_single(name, cat):
        short_name = name.replace(" Direct Plan Growth", "").replace(" Direct Growth", "")
        try:
            search_url = f"https://api.mfapi.in/mf/search?q={name}"
            search_res = requests.get(search_url, timeout=10).json()
            if not search_res: raise ValueError("Not Found")
            
            direct_results = [r for r in search_res if 'direct' in r['schemeName'].lower() and 'growth' in r['schemeName'].lower()]
            code = direct_results[0]['schemeCode'] if direct_results else search_res[0]['schemeCode']
            
            url = f"https://api.mfapi.in/mf/{code}"
            res = requests.get(url, timeout=12)
            if res.status_code == 200:
                data = res.json()
                nav_data = data.get("data", [])
                if not nav_data: raise ValueError("No Data")
                
                df = pd.DataFrame(nav_data)
                df['date'] = pd.to_datetime(df['date'], dayfirst=True, errors='coerce')
                df['nav'] = pd.to_numeric(df['nav'], errors='coerce')
                df = df.dropna(subset=['nav', 'date'])
                df = df[df['nav'] > 0]
                if df.empty: raise ValueError("Empty")
                
                df = df.sort_values('date').set_index('date')
                last_price = float(df['nav'].iloc[-1])
                
                def get_cagr(years):
                    try:
                        target_date = df.index[-1] - pd.DateOffset(years=years)
                        closest_date = df.index[df.index <= target_date].max()
                        if pd.isna(closest_date): return "N/A"
                        past_price = float(df.loc[closest_date, 'nav'])
                        cagr = ((last_price / past_price) ** (1 / years)) - 1
                        return round(cagr * 100, 2)
                    except: return "N/A"
                
                return {"Category": cat, "Fund Name": short_name, "NAV (₹)": round(last_price, 2),
                    "1Y (%)": get_cagr(1), "3Y CAGR (%)": get_cagr(3), "5Y CAGR (%)": get_cagr(5)}
        except Exception:
            pass
        return {"Category": cat, "Fund Name": short_name, "NAV (₹)": "N/A",
            "1Y (%)": "N/A", "3Y CAGR (%)": "N/A", "5Y CAGR (%)": "N/A"}

    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
        futures = [executor.submit(fetch_single, name, cat) for name, cat in tasks]
        for future in concurrent.futures.as_completed(futures):
            res = future.result()
            if res: results.append(res)
    return pd.DataFrame(results)

NIFTY_50_SECTORS = {
    "AEROSPACE & DEF": ["HAL", "BEL", "BDL", "MAZDOCK", "COCHINSHIP", "DATAPATTNS", "MTARTECH", "ZENTEC", "BEML", "MIDHANI"],
    "CAPITAL MKTS": ["BSE", "MCX", "CDSL", "ANGELONE", "CAMS", "HDFCAMC", "UTIAMC", "ANANDRATHI", "IEX"],
    "RAILWAYS": ["RVNL", "IRCON", "IRFC", "RITES", "CONCOR", "IRCTC", "RAILTEL"],
    "EMS & CABLES": ["DIXON", "SYRMA", "AMBER", "POLYCAB", "KEI", "HAVELLS", "VOLTAS", "CROMPTON", "ABB", "SIEMENS", "CGPOWER", "CUMMINSIND"],
    "CHEMICALS": ["COROMANDEL", "PIIND", "SRF", "NAVINFLUOR", "DEEPAKNTR", "CLEAN", "VINATIORGA", "ATUL", "AARTIIND", "CHAMBLFERT", "DEEPAKFERT", "GNFC", "TATACHEM", "PIDILITIND", "UPL"],
    "PHARMA & HEALTH": ["SUNPHARMA", "CIPLA", "DRREDDY", "APOLLOHOSP", "DIVISLAB", "LUPIN", "AUROPHARMA", "TORNTPHARM", "LAURUSLABS", "ZYDUSLIFE", "BIOCON", "SYNGENE", "ALKEM", "GLENMARK", "GRANULES", "LALPATHLAB", "METROPOLIS", "FORTIS", "MAXHEALTH"],
    "IT & TECH": ["TCS", "INFY", "HCLTECH", "WIPRO", "TECHM", "COFORGE", "PERSISTENT", "LTIM", "LTTS", "MPHASIS", "OFSS", "KPITTECH", "TATAELXSI", "NAUKRI", "TATACOMM", "TEJASNET"],
    "BANKING": ["HDFCBANK", "ICICIBANK", "SBIN", "AXISBANK", "KOTAKBANK", "INDUSINDBK", "BANKBARODA", "PNB", "CANBK", "UNIONBANK", "INDIANB", "FEDERALBNK", "IDFCFIRSTB", "AUBANK", "BANDHANBNK", "RBLBANK", "KARURVYSYA"],
    "FINANCE & NBFC": ["BAJFINANCE", "BAJAJFINSV", "HDFCLIFE", "SBILIFE", "ICICILIFE", "ICICIGI", "SHRIRAMFIN", "CHOLAFIN", "PFC", "RECLTD", "IREDA", "HUDCO", "MUTHOOTFIN", "MANAPPURAM", "LICHSGFIN", "M&MFIN", "SBICARD", "ABCAPITAL", "POONAWALLA"],
    "POWER & ENERGY": ["RELIANCE", "ONGC", "NTPC", "POWERGRID", "COALINDIA", "BPCL", "IOC", "HINDPETRO", "GAIL", "OIL", "PETRONET", "IGL", "MGL", "TATAPOWER", "NHPC", "SJVN", "SUZLON", "INOXWIND", "TORNTPOWER", "ADANIENSOL"],
    "AUTO & EV": ["M&M", "MARUTI", "BAJAJ-AUTO", "EICHERMOT", "HEROMOTOCO", "TVSMOTOR", "ASHOKLEY", "ESCORTS", "BHARATFORG", "MOTHERSON", "SONACOMS", "BOSCHLTD", "EXIDEIND", "ARE&M", "APOLLOTYRE", "BALKRISIND", "MRF", "CEATLTD", "OLECTRA"],
    "METALS & MINING": ["TATASTEEL", "JSWSTEEL", "HINDALCO", "VEDL", "NMDC", "SAIL", "JINDALSTEL", "HINDCOPPER", "HINDZINC", "NATIONALUM"],
    "FMCG & RETAIL": ["ITC", "HINDUNILVR", "NESTLEIND", "BRITANNIA", "TATACONSUM", "DABUR", "GODREJCP", "MARICO", "COLPAL", "UBL", "TRENT", "TITAN", "KALYANKJIL", "PAGEIND", "JUBLFOOD", "INDHOTEL", "BATAINDIA", "ABFRL", "ETERNAL"],
    "INFRA, CEMENT & REALTY": ["LT", "ULTRACEMCO", "GRASIM", "AMBUJACEM", "ACC", "SHREECEM", "DALBHARAT", "ASTRAL", "SUPREMEIND", "DLF", "GODREJPROP", "OBEROIRLTY", "PRESTIGE", "LODHA", "PHOENIXLTD", "ADANIPORTS", "ADANIENT", "INDIGO", "HAL", "BHEL", "NCC"],
    "TELECOM & MEDIA": ["BHARTIARTL", "INDUSTOWER", "IDEA", "SUNTV", "ZEEL", "PVRINOX"]
}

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

SMALLCAP_250 = [
    "AARTIDRUGS", "AAVAS", "AEGISLOG", "AFFLE", "AJMERA", "AKZOINDIA", "ALEMBICLTD", "ALKYLAMINE", 
    "ALLCARGO", "ARE&M", "AMBER", "ANANDRATHI", "ANURAS", "APLLTD", "APTUS", "ASAHIINDIA", 
    "ASTERDM", "ASTRAZEN", "BAJAJELEC", "BALAMINES", "BALMLAWRIE", "BANARISUG", "BASF", "BDL", 
    "BEML", "BFINVEST", "BHARATRAS", "BIRLACORPN", "BLS", "BOMDYEING", "BRIGADE", "BSOFT", 
    "CAMLINFINE", "CAMS", "CAPLIPOINT", "CARBORUNIV", "CASTROLIND", "CCL", "CEATLTD", "CENTRALBK", 
    "CENTURYPLY", "ABREL", "CERA", "CESC", "CHALET", "CHEMPLASTS", "CHENNPETRO", "CIGNITITEC", 
    "CUB", "CLEAN", "CRAFTSMAN", "CREDITACC", "CSBBANK", "CYIENT", 
    "DATAPATTNS", "DCBBANK", "DCMSHRIRAM", "DEEPAKFERT", "DELTACORP", "DHANUKA", "DBL", "DODLA", 
    "ECLERX", "EIDPARRY", "EIHOTEL", "EQUITASBNK", "ERIS", "ESABINDIA", "EVEREADY", "FACT", 
    "FDC", "FILATEX", "FINCABLES", "FINEORG", "FINPIPE", "FSL", "GABRIEL", 
    "GAEL", "GALAXYSURF", "GARFIBRES", "GATEWAY", "GICRE", "GILLETTE", "GLAXO", "GMDCLTD", 
    "GMMPFAUDLR", "GODREJAGRO", "GODREJIND", "GOKEX", "GRAPHITE", "GREAVESCOT", "GREENLAM", "GREENPANEL", 
    "GRINDWELL", "GSFC", "GSPL", "GUJALKALI", "HAPPSTMNDS", "HATHWAY", "HCG", "HEG", 
    "HEIDELBERG", "HERITGFOOD", "HFCL", "HGS", "HIKAL", "BIRLANU", "HIMATSEIDE", 
    "HINDZINC", "HOMEFIRST", "HONAUT", "HSCL", "EMBDL", "ICIL", "IDBI", 
    "IFBIND", "IIFL", "INDOCO", "INDORAMA", "INFIBEAM", "INGERRAND", 
    "INOXWIND", "INTELLECT", "IOB", "IONEXCHANG", "IRCON", "ISGEC", "ITI", 
    "J&KBANK", "JAGRAN", "JAICORPLTD", "JAMNAAUTO", "JBCHEPHARM", "JCHAC", "JINDALPOLY", "JINDWORLD", 
    "JKCEMENT", "JKLAKSHMI", "JKPAPER", "JKTYRE", "JMFINANCIL", "JPPOWER", 
    "JTEKTINDIA", "JUBLINGREA", "JUBLPHARMA", "JUSTDIAL", "JYOTHYLAB", "KAJARIACER", "KPIL", 
    "KANSAINER", "KARURVYSYA", "KEC", "KEI", "KNRCON", "KOLTEPATIL", "KOPRAN", "KPRMILL", 
    "KRBL", "KSB", "KTKBANK", "LAOPALA", "LATENTVIEW", "LMW", "LEMONTREE", "LINDEINDIA", 
    "LUXIND", "MAHABANK", "CIEINDIA", "MAHLIFE", "MAHLOG", "MAHSCOOTER", "MAITHANALL", "MANALIPETC", 
    "MANINFRA", "MARKSANS", "MASFIN", "MASTEK", "MATRIMONY", "MAYURUNIQ", "MAZDA", "EPIGRAL", 
    "MHRIL", "MIDHANI", "MINDACORP", "UNOMINDA", "MOLDTKPAC", "MONTECARLO", "MOREPENLAB", "MRPL", 
    "MSTCLTD", "MTARTECH", "MUKANDLTD", "NATCOPHARM", "NAVA", "NAVKARCORP", "NAVNETEDUL", "NEOGEN", 
    "NESCO", "NETWORK18", "NEULANDLAB", "NEWGEN", "NFL", "NILKAMAL", "NIPPOBATRY", "NIRAJ", 
    "NOCIL", "NRBBEARING", "NUCLEUS", "OLECTRA", "OMAXE", "ORIENTCEM", "ORIENTELEC", "PCBL", 
    "PCJEWELLER", "PNCINFRA", "POLYMED", "POLYPLEX", "PRAKASH", "PRAXIS", "PRECAM", "PRINCEPIPE", 
    "PRSMJOHNSN", "PSPPROJECT", "PTC", "PUNJABCHEM", "PURVA", "QUESS", "RADICO", "RAILTEL", 
    "RAIN", "RALLIS", "RAMASTEEL", "RAMCOIND", "RAMCOSYS", "RATNAMANI", "RAYMOND", "RBA", 
    "RCF", "REDINGTON", "RELAXO", "REPCOHOME", "RITES", "RKFORGE", "ROLEXRINGS", "ROSSARI", 
    "ROUTE", "RSYSTEMS", "RUCHIRA", "RUPA", "SAFARI", "SAGCEM", "SANGHVIMOV", 
    "SANSERA", "SAPPHIRE", "SARDAEN", "SAREGAMA", "SCHAEFFLER", "SCHAND", "SEAMEC", "SEQUENT", 
    "SFL", "SHALBY", "SHALPAINTS", "SHANKARA", "SHARDACROP", "SHARDAMOTR", "SHILPAMED", "SHOPERSTOP", 
    "SHREYANIND", "SJS", "SKFINDIA", "SNOWMAN", "SOBHA", "SOLARA", "SOMANYCERA", "SONATSOFTW", 
    "SOUTHBANK", "SPANDANA", "SPARC", "STAR", "STARCEMENT", "STCINDIA", "STLTECH", "STOVEKRAFT", 
    "SUBROS", "SUDARSCHEM", "SUMICHEM", "TVSHLDGS", "SUNFLAG", "SUNTECK", "SUPRAJIT", 
    "SURYAROSNI", "COHANCE", "SYMPHONY", "SYRMA", "TASTYBITE", "TCI", "TCIEXP", 
    "TCPLPACK", "TEJASNET", "THANGAMAYL", "THERMAX", "THOMASCOOK", "TIDEWATER", "TIIL", "TIMETECHNO", 
    "TIMKEN", "TIPSMUSIC", "TNPL", "TOKYOPLAST", "TRITURBINE", "TRIVENI", "TTKPRESTIG", 
    "UFO", "UJJIVANSFB", "UNIENTER", "UNIPARTS", "UTIAMC", "VAIBHAVGBL", "VAKRANGEE", "VARROC", 
    "VENKEYS", "VESUVIUS", "VGUARD", "VIDHIING", "VINATIORGA", "VIPIND", "VISAKAIND", "VISHNU", 
    "VTL", "WABAG", "WELCORP", "WELENT", "WELSPUNLIV", "WSTCSTPAPR", 
    "YATHARTH", "ZENSARTECH", "ZENTEC", "ZYDUSWELL"
]

# =========================================================
# 📡 DHAN LAYER (v4) — REST based, real connection check, diagnostics
# ---------------------------------------------------------
#  • "Connected ✅" toast ippudu nijanga token + Data API check chesaake matrame
#  • 5-min candles: /v2/charts/intraday (columnar response: open/high/low/close/volume/timestamp)
#  • Rate limit (≈5 req/sec) respect + 20 sec time budget (migata stocks yfinance nundi)
#  • WebSocket: library version tho sambandham lekunda connect (MarketFeed/DhanFeed), correct keys
#  • Anni errors UI lo kanipistayi (silent `except: pass` ledu)
# =========================================================
DHAN_REST = "https://api.dhan.co/v2"
DHAN_BUDGET_SEC = 20     # Dhan 5-min fetch ki max time per refresh — migata stocks yfinance nundi
DHAN_MIN_GAP = 0.22      # Data API limit ~5 req/sec

if 'shown_dhan_status' not in st.session_state:
    st.session_state.shown_dhan_status = False


def _dhan_creds():
    try:
        s = st.secrets["dhan"]
        cid = str(s["client_id"]).strip().strip('"').strip("'")
        tok = str(s["access_token"]).strip().strip('"').strip("'")
        return cid, tok
    except Exception:
        return "", ""


def _dhan_headers(cid, tok):
    return {"access-token": tok, "client-id": cid, "Content-Type": "application/json", "Accept": "application/json"}


def _dhan_classify(status, body_text, j=None):
    """Dhan error ni artham ayye hint tho cheppadam"""
    code, msg = "", ""
    if isinstance(j, dict):
        code = str(j.get('errorCode') or j.get('error_code') or '')
        msg = str(j.get('errorMessage') or j.get('error_message') or j.get('remarks') or j.get('message') or '')
        data = j.get('data')
        if not msg and isinstance(data, dict):
            msg = "; ".join(f"{k}: {v}" for k, v in data.items())
    blob = f"{code} {msg} {str(body_text)[:120]}".lower()
    if any(x in blob for x in ('dh-902', '806', 'not subscribed', 'data api')):          # mundu check — idi kuda 401 tho vastundi
        hint = "Data API subscription ledu — historical/live data kosam Dhan lo 'Data APIs' plan activate cheyyali"
    elif status in (401, 403) or any(x in blob for x in ('dh-901', 'invalid_authentication', 'expired', 'invalid token')):
        hint = "TOKEN expired/invalid — Dhan lo kotha access token generate chesi secrets lo update cheyyandi (token 24 gantalu matrame)"
    elif status == 429 or any(x in blob for x in ('dh-904', '805', 'too many', 'rate limit')):
        hint = "Rate limit (5 req/sec) cross ayyindi"
    else:
        hint = ""
    return (f"HTTP {status} {code} {msg}".strip() + (f" → {hint}" if hint else ""))[:260]


def _diag_add(kind, msg=""):
    with _SS['diag_lock']:
        d = _SS['diag']
        k = str(kind)[:70]
        d['errors'][k] = d['errors'].get(k, 0) + 1
        if msg:
            d['last_error'] = str(msg)[:260]


def _dhan_rate_wait():
    with _SS['rl_lock']:
        wait = _SS['rl_last'][0] + DHAN_MIN_GAP - time.time()
        if wait > 0:
            time.sleep(wait)
        _SS['rl_last'][0] = time.time()


@st.cache_data(ttl=300, show_spinner=False)
def dhan_health_check(cid, tok):
    out = {'ok': False, 'msg': '', 'expiry': '', 'data_plan': '', 'data_valid': '',
           'checked': datetime.now(ZoneInfo("Asia/Kolkata")).strftime('%H:%M:%S')}
    if not cid or not tok:
        out['msg'] = "secrets.toml lo [dhan] client_id / access_token ledu"
        return out
    last = ""
    for path in ("/profile", "/fundlimit"):
        try:
            r = requests.get(DHAN_REST + path, headers=_dhan_headers(cid, tok), timeout=8)
        except requests.RequestException as e:
            out['msg'] = f"Network error: {type(e).__name__}"
            return out
        if r.status_code == 200:
            out['ok'] = True
            out['msg'] = "Token valid ✅"
            if path == "/profile":
                try:
                    j = r.json()
                    out['expiry'] = str(j.get('tokenValidity', ''))
                    out['data_plan'] = str(j.get('dataPlan', ''))
                    out['data_valid'] = str(j.get('dataValidity', ''))
                except Exception:
                    pass
            return out
        try:
            j = r.json()
        except Exception:
            j = None
        last = _dhan_classify(r.status_code, r.text, j)
        if r.status_code in (401, 403):
            break
    out['msg'] = last or "Unknown error"
    return out


def _dhan_parse_candles(data):
    """Dhan v2 columnar response -> OHLCV DataFrame (naive IST index)"""
    try:
        if isinstance(data, dict) and 'open' in data:
            n = len(data['open'])
            df_ = pd.DataFrame({'Open': data['open'], 'High': data['high'], 'Low': data['low'], 'Close': data['close'],
                                'Volume': data.get('volume') or [0] * n})
            ts_raw = data.get('timestamp') or data.get('start_Time') or data.get('start_time')
            ts = pd.to_numeric(pd.Series(ts_raw if ts_raw is not None else []), errors='coerce')
        elif isinstance(data, list) and data and isinstance(data[0], dict):
            raw = pd.DataFrame(data)
            raw.columns = [str(c).lower() for c in raw.columns]
            tcol = next((c for c in ('timestamp', 'start_time') if c in raw.columns), None)
            if tcol is None:
                return None, "Timestamp column ledu"
            df_ = raw.rename(columns={'open': 'Open', 'high': 'High', 'low': 'Low', 'close': 'Close', 'volume': 'Volume'})[
                ['Open', 'High', 'Low', 'Close', 'Volume']]
            ts = pd.to_numeric(raw[tcol], errors='coerce')
        else:
            return None, "Candles ledu (empty response)"
        if len(df_) == 0 or len(ts) != len(df_):
            return None, "Candles ledu / timestamp mismatch"
        base = pd.to_datetime(ts, unit='s', errors='coerce')
        if base.dt.year.min() < 2010:                                    # legacy 1980-epoch (IST) format
            base = pd.to_datetime(ts + 315513000, unit='s', errors='coerce')
        best = None
        for shift in (pd.Timedelta(hours=5, minutes=30), pd.Timedelta(0)):   # NSE candles 09:15 tho start avvali
            cand = base + shift
            mod = cand.dt.hour * 60 + cand.dt.minute
            if 540 <= mod.min() <= 570 and mod.max() <= 935:
                best = cand
                break
        if best is None:
            best = base + pd.Timedelta(hours=5, minutes=30)
        df_.index = pd.DatetimeIndex(best, name='Date')
        for c in ['Open', 'High', 'Low', 'Close', 'Volume']:
            df_[c] = pd.to_numeric(df_[c], errors='coerce')
        df_ = df_.dropna(subset=['Open', 'High', 'Low', 'Close'])
        df_ = df_[~df_.index.isna()].sort_index()
        df_ = df_[~df_.index.duplicated(keep='last')]
        if df_.empty:
            return None, "Valid candles ledu"
        return df_, ""
    except Exception as e:
        return None, f"Parse error: {type(e).__name__}: {str(e)[:80]}"


def _dhan_intraday_df(cid, tok, sec_id, days=7):
    now = datetime.now(ZoneInfo("Asia/Kolkata")).replace(tzinfo=None)
    payload = {"securityId": str(sec_id), "exchangeSegment": "NSE_EQ", "instrument": "EQUITY", "interval": "5", "oi": False,
               "fromDate": (now - pd.Timedelta(days=days)).strftime("%Y-%m-%d 09:15:00"),
               "toDate": now.strftime("%Y-%m-%d %H:%M:%S")}
    r = None
    for attempt in (1, 2):
        _dhan_rate_wait()
        try:
            r = requests.post(f"{DHAN_REST}/charts/intraday", json=payload, headers=_dhan_headers(cid, tok), timeout=12)
        except requests.RequestException as e:
            return None, f"Network error: {type(e).__name__}"
        if r.status_code == 200:
            break
        if attempt == 1 and r.status_code == 429:
            time.sleep(1.0)
            continue
        try:
            j = r.json()
        except Exception:
            j = None
        return None, _dhan_classify(r.status_code, r.text, j)
    try:
        j = r.json()
    except Exception:
        return None, "Response JSON kaadu"
    if isinstance(j, dict) and str(j.get('status', '')).lower() == 'failure':
        return None, _dhan_classify(200, r.text, j)
    data = j.get('data', j) if isinstance(j, dict) else j
    return _dhan_parse_candles(data)


@st.cache_data(ttl=86400, show_spinner=False)
def _load_dhan_sec_map():
    # NOTE: failure ayithe exception raise avvali — appudu cache avvadu (ikkada {} cache ayithe 24 gantalu Dhan vadadu)
    df_ = pd.read_csv("https://images.dhan.co/api-data/api-scrip-master.csv", low_memory=False)
    nse_eq = df_[(df_['SEM_EXM_EXCH_ID'] == 'NSE') & (df_['SEM_INSTRUMENT_NAME'] == 'EQUITY')]
    if 'SEM_SERIES' in nse_eq.columns:
        nse_eq = nse_eq.assign(_p=(nse_eq['SEM_SERIES'] == 'EQ').astype(int)).sort_values('_p')   # duplicates unte EQ series win avvali
    m = dict(zip(nse_eq['SEM_TRADING_SYMBOL'], nse_eq['SEM_SMST_SECURITY_ID'].astype(str)))
    if len(m) < 100:
        raise ValueError(f"Scrip master chala takkuva ({len(m)})")
    return m


def get_dhan_security_map():
    try:
        return _load_dhan_sec_map()
    except Exception as e:
        _diag_add("scrip-master load fail", f"Scrip master: {type(e).__name__}: {str(e)[:100]}")
        return {}


@st.cache_data(ttl=300, show_spinner=False)
def dhan_data_probe(cid, tok, sec_id):
    """Real test: RELIANCE 5-min candles Dhan nundi vastunnaya?"""
    out = {'ok': False, 'msg': '', 'n': 0, 'first': '', 'last': ''}
    df_, err = _dhan_intraday_df(cid, tok, sec_id, days=5)
    if df_ is None:
        out['msg'] = err
        return out
    out.update({'ok': True, 'msg': 'Data API OK ✅', 'n': int(len(df_)),
                'first': df_.index.min().strftime('%d-%b %H:%M'), 'last': df_.index.max().strftime('%d-%b %H:%M')})
    return out


DHAN_USABLE = False     # ⚡ False ఉన్నప్పుడు అసలు Dhan API / 20MB CSV డౌన్‌లోడ్ అవ్వదు
dhan = False
if DHAN_USABLE:
    _DH_CID, _DH_TOK = _dhan_creds()
    _DH_HEALTH = dhan_health_check(_DH_CID, _DH_TOK)
    sec_map = get_dhan_security_map()
    rev_sec_map = {str(v): k for k, v in sec_map.items()}
    _DH_PROBE = dhan_data_probe(_DH_CID, _DH_TOK, sec_map.get("RELIANCE", "2885")) if _DH_HEALTH['ok'] else {'ok': False, 'msg': 'skipped', 'n': 0, 'first': '', 'last': ''}
else:
    _DH_CID, _DH_TOK = "", ""
    _DH_HEALTH = {'ok': False, 'msg': 'Disabled'}
    _DH_PROBE = {'ok': False, 'msg': 'Disabled', 'n': 0, 'first': '', 'last': ''}
    sec_map, rev_sec_map = {}, {}

# if not st.session_state.shown_dhan_status:
#     if DHAN_USABLE:
#         st.toast("Dhan LIVE ✅ (token + Data API verified)", icon="🟢")
#     else:
#         st.toast(f"Dhan ❌ → yfinance vadutunnam: {(_DH_HEALTH['msg'] if not _DH_HEALTH['ok'] else _DH_PROBE['msg'])[:90]}", icon="🔴")
#     st.session_state.shown_dhan_status = True


# --- WEBSOCKET LIVE TICKER (BACKGROUND THREAD) ---
def _ws_handle(msg):
    if not isinstance(msg, dict):
        return
    sid = msg.get('security_id', msg.get('SecurityId', msg.get('securityId')))
    ltp = msg.get('LTP', msg.get('ltp', msg.get('last_price')))
    if sid is None or ltp in (None, ''):
        return
    sym = rev_sec_map.get(str(sid).split('.')[0])
    if not sym:
        return
    try:
        price = float(ltp)
    except Exception:
        return
    if price <= 0:
        return
    with LIVE_PRICES_LOCK:
        LIVE_PRICES_GLOBAL[sym] = price
        n_sym = len(LIVE_PRICES_GLOBAL)
    ws = _SS['ws']
    ws['ticks'] += 1
    ws['last_tick'] = time.time()
    ws['symbols'] = n_sym


def _make_feed(cid, tok, instruments):
    """Library version edaina sare — MarketFeed/DhanFeed, context/legacy rendu try chestundi"""
    if marketfeed is None:
        raise RuntimeError("dhanhq library import avvaledu (requirements.txt lo dhanhq undali)")
    classes = [getattr(marketfeed, n) for n in ('MarketFeed', 'DhanFeed') if hasattr(marketfeed, n)]
    if not classes:
        raise RuntimeError("marketfeed lo MarketFeed/DhanFeed ledu")
    errs = []
    if DhanContext is not None:
        for cls in classes:
            try:
                return cls(DhanContext(cid, tok), instruments, "v2")
            except TypeError as e:
                errs.append(str(e)[:60])
    for cls in classes:
        try:
            return cls(cid, tok, instruments, "v2")
        except TypeError as e:
            errs.append(str(e)[:60])
    raise RuntimeError("Feed create avvaledu: " + " | ".join(errs))


@st.cache_resource(show_spinner=False)
def start_live_ticker(usable, cid, tok, n_sec):
    ws = _SS['ws']
    try:
        import importlib.metadata as _im
        ws['lib'] = _im.version('dhanhq')
    except Exception:
        ws['lib'] = '?'
    if not usable:
        ws['status'] = 'skipped (Dhan token / Data API OK kaadu)'
        return False
    if not sec_map:
        ws['status'] = 'skipped (security map ledu)'
        return False
    nse = getattr(marketfeed, 'NSE', 1) if marketfeed else 1
    tick = getattr(marketfeed, 'Ticker', 15) if marketfeed else 15
    _ws_universe = list(dict.fromkeys(NIFTY_50 + FNO_STOCKS + MIDCAP_150))
    instruments = [(nse, str(sec_map[s]), tick) for s in _ws_universe if s in sec_map][:500]
    chunks = [instruments[i:i + 100] for i in range(0, len(instruments), 100)]
    if not chunks:
        ws['status'] = 'skipped (instruments ledu)'
        return False

    def _worker():
        import asyncio
        backoff = 5
        while True:
            try:
                try:
                    asyncio.set_event_loop(asyncio.new_event_loop())
                except Exception:
                    pass
                ws['status'] = 'connecting…'
                feed = _make_feed(cid, tok, chunks[0])
                feed.run_forever()
                for ch in chunks[1:]:
                    try:
                        feed.subscribe_symbols(ch)
                    except Exception as e:
                        ws['error'] = f"subscribe: {type(e).__name__}: {str(e)[:80]}"
                        break
                ws['status'] = 'connected ✅'
                backoff = 5
                while True:
                    feed.run_forever()
                    _ws_handle(feed.get_data())
            except Exception as e:
                ws['status'] = 'reconnecting…'
                ws['error'] = f"{type(e).__name__}: {str(e)[:120]}"
                time.sleep(backoff)
                backoff = min(backoff * 2, 60)

    threading.Thread(target=_worker, daemon=True).start()
    ws['status'] = 'starting…'
    return True


start_live_ticker(DHAN_USABLE, _DH_CID, _DH_TOK, len(sec_map))


def render_dhan_status():
    """Top status line + diagnostics expander"""
    h, p, ws, dg = _DH_HEALTH, _DH_PROBE, _SS['ws'], _SS['diag']
    lf = dg.get('last_fetch', {})
    if DHAN_USABLE:
        col, icon, head = "#238636", "🟢", "DHAN LIVE"
        why = f"token valid{(' till ' + h['expiry']) if h.get('expiry') else ''}"
    elif h['ok']:
        col, icon, head = "#d29922", "🟡", "DHAN login OK, Data API fail → yfinance"
        why = p['msg']
    else:
        col, icon, head = "#f85149", "🔴", "DHAN not connected → yfinance"
        why = h['msg']
    src = f"5-min: Dhan {lf.get('dhan', 0)} • yfinance {lf.get('yf', 0)}" if lf else "5-min: (fetch inka avvaledu)"
    age = (time.time() - ws['last_tick']) if ws.get('last_tick') else None
    tick = f"Live ticks: {ws.get('symbols', 0)} sym" + (f" ({age:.0f}s ago)" if age is not None else " (market closed / no tick)")
    st.markdown(
        f"<div style='display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:6px;background:#161b22;border:1px solid {col};"
        f"border-radius:8px;padding:6px 12px;margin-bottom:8px;font-size:12.5px;'>"
        f"<span>{icon} <b>{head}</b> <span style='color:#8b949e;'>— {why[:150]}</span></span>"
        f"<span style='color:#8b949e;'>📡 {src} &nbsp;•&nbsp; {tick}</span></div>", unsafe_allow_html=True)
    with st.expander("🔧 Dhan Diagnostics (connection debug)", expanded=not DHAN_USABLE):
        rows = [
            ("1. Credentials (secrets.toml [dhan])", "✅" if (_DH_CID and _DH_TOK) else "❌", f"client_id: {_DH_CID[:3]}…{_DH_CID[-2:]} | token len: {len(_DH_TOK)}" if _DH_CID else "ledu"),
            ("2. Login / token valid", "✅" if h['ok'] else "❌", f"{h['msg']} {('| expiry: ' + h['expiry']) if h.get('expiry') else ''} {('| dataPlan: ' + h['data_plan'] + ' (' + h['data_valid'] + ')') if h.get('data_plan') else ''}"),
            ("3. Scrip master (symbol→ID)", "✅" if sec_map else "❌", f"{len(sec_map)} NSE equity symbols"),
            ("4. 5-min candles (RELIANCE test)", "✅" if p['ok'] else "❌", f"{p['msg']} {('| ' + str(p['n']) + ' candles ' + p['first'] + ' → ' + p['last']) if p['ok'] else ''}"),
            ("5. WebSocket live ticks", "✅" if str(ws.get('status', '')).startswith('connected') else "⚠️", f"{ws.get('status', '-')} | ticks: {ws.get('ticks', 0)} | lib: {ws.get('lib', '?')} {('| err: ' + ws['error']) if ws.get('error') else ''}"),
            ("6. Last 5-min fetch", "ℹ️", f"Dhan {lf.get('dhan', 0)} / yfinance {lf.get('yf', 0)} of {lf.get('total', 0)} in {lf.get('sec', 0)}s @ {lf.get('when', '-')}" if lf else "-"),
        ]
        _wrap = "white-space:normal;word-break:break-word;"
        html_rows = "".join(f"<tr><td style='text-align:left;{_wrap}'>{a}</td><td>{b}</td><td style='text-align:left;color:#c9d1d9;{_wrap}'>{_html.escape(str(c))}</td></tr>" for a, b, c in rows)
        st.markdown(f"<table class='term-table'><thead><tr><th style='text-align:left;width:26%;'>CHECK</th><th style='width:6%;'>OK?</th><th style='text-align:left;'>DETAIL</th></tr></thead><tbody>{html_rows}</tbody></table>", unsafe_allow_html=True)
        if dg.get('errors'):
            st.caption("Errors (ee session lo): " + " • ".join(f"{k} ×{v}" for k, v in list(dg['errors'].items())[:6]))
        st.caption("💡 Dhan access token 24 gantalu matrame valid. Prati roju kotha token generate chesi Streamlit secrets lo update cheyyandi. "
                   "Historical/live data kosam Dhan lo 'Data APIs' plan kuda activate undali. Edi fail ayina app yfinance tho pani chestundi.")
        if st.button("🔄 Re-test Dhan now", key="dhan_retest"):
            dhan_health_check.clear()
            dhan_data_probe.clear()
            fetch_cached_5m_data.clear()
            st.rerun()

def now_ist():
    # 🔧 FIX: Streamlit Cloud server UTC లో run అవుతుంది — అన్ని time checks IST లోనే చేయాలి
    return datetime.now(ZoneInfo("Asia/Kolkata")).replace(tzinfo=None)

def is_market_open():
    n = now_ist()
    return n.weekday() < 5 and dt_time(9, 15) <= n.time() <= dt_time(15, 30)

def get_minutes_passed():
    now = now_ist()
    if now.weekday() >= 5: return 375
    if now.time() < dt_time(9, 15): return 375
    if now.time() > dt_time(15, 30): return 375
    open_time = now.replace(hour=9, minute=15, second=0)
    return min(375, max(1, int((now - open_time).total_seconds() / 60)))

# --- DHAN 5-MIN FETCH ---
def fetch_single_dhan_5m(symbol, sec_id, cid, tok):
    if time.time() > _SS['deadline'][0]:
        return symbol, pd.DataFrame()          # time budget aipoyindi -> yfinance fallback
    df_, err = _dhan_intraday_df(cid, tok, sec_id, days=7)
    if df_ is None:
        _diag_add(err[:60] or "unknown", f"{symbol}: {err}")
        return symbol, pd.DataFrame()
    return symbol, df_


def _sanitize_5m_df(df_in, tkr=None):
    if df_in is None or not isinstance(df_in, pd.DataFrame) or df_in.empty:
        return pd.DataFrame()
    d = df_in.copy()
    if isinstance(d.columns, pd.MultiIndex):
        if tkr and tkr in d.columns.get_level_values(0):
            d = d[tkr].copy()
        elif tkr and tkr in d.columns.get_level_values(-1):
            d = d.xs(tkr, axis=1, level=-1).copy()
        else:
            d.columns = d.columns.get_level_values(-1)
    d = d.loc[:, ~d.columns.duplicated()]
    if 'Close' not in d.columns:
        return pd.DataFrame()
    d = d.dropna(subset=['Close'])
    if d.empty:
        return pd.DataFrame()
    d.index = pd.to_datetime(d.index)
    if d.index.tz is not None:
        d.index = d.index.tz_convert('Asia/Kolkata').tz_localize(None)
    d = d[~d.index.duplicated(keep='last')].sort_index()
    return d

def fetch_cached_5m_data(tkrs_list):
    import os, tempfile
    t0 = time.time()
    _m_open = is_market_open()
    # ⚡ LOCALHOST SPEED FIX: 5m candles 120s cache (LTP matram prati 30s ki TradingView nundi live update avutundi)
    _ttl = 120 if _m_open else 3600
    _cache_5m_file = os.path.join(tempfile.gettempdir(), "intraday_5m_cache_v3.pkl")
    _bad_syms = globals().get('_SKIP_BAD_SYMS', {"PBFINTECH", "GUJGASLTD", "TVSHLDGS", "PEL", "LTIM", "JCHAC", "TIDEWATER"})

    _today_close_ts = datetime.now(ZoneInfo("Asia/Kolkata")).replace(hour=15, minute=32, second=0, microsecond=0).timestamp()
    if '5m_store' in _SS and _SS.get('5m_ts'):
        _latest_mem_ts = max(_SS['5m_ts'].values()) if _SS['5m_ts'] else 0
        if (time.time() >= _today_close_ts) and (_latest_mem_ts < _today_close_ts):
            _SS.pop('5m_store', None)
            _SS.pop('5m_ts', None)

    if '5m_store' not in _SS:
        _SS['5m_store'] = {}
        _SS['5m_ts'] = {}
        if os.path.exists(_cache_5m_file):
            try:
                _mtime_5m = os.path.getmtime(_cache_5m_file)
                _now_t = time.time()
                _stale_after_close = (_now_t >= _today_close_ts) and (_mtime_5m < _today_close_ts)
                if ((_now_t - _mtime_5m) < _ttl) and (not _stale_after_close):
                    _saved = pd.read_pickle(_cache_5m_file)
                    if isinstance(_saved, dict) and _saved:
                        _SS['5m_store'] = {k: _sanitize_5m_df(v, k) for k, v in _saved.items()}
                        _SS['5m_ts'] = {k: _mtime_5m for k in _SS['5m_store'] if not _SS['5m_store'][k].empty}
            except Exception:
                pass

    store = _SS['5m_store']
    ts_map = _SS['5m_ts']
    now_t = time.time()

    clean_req = [t for t in dict.fromkeys(tkrs_list) if str(t).replace(".NS", "") not in _bad_syms]
    _global_24h = {"^GSPC", "^GDAXI", "INR=X", "GC=F", "SI=F", "CL=F", "NG=F", "HG=F"}
    missing_tkrs = [
        t for t in clean_req
        if (t not in store) or store[t].empty or ((now_t - ts_map.get(t, 0)) > (25 if (t in _global_24h and now_ist().weekday() < 5) else _ttl))
    ]

    n_yf = 0
    if missing_tkrs:
        yf_data = yf.download(missing_tkrs, period="5d", interval="5m", progress=False, group_by='ticker', threads=10, timeout=10)
        if not yf_data.empty:
            if len(missing_tkrs) == 1:
                df_clean = _sanitize_5m_df(yf_data, missing_tkrs[0])
                if not df_clean.empty:
                    store[missing_tkrs[0]] = df_clean
                    ts_map[missing_tkrs[0]] = now_t
                    n_yf = 1
            elif isinstance(yf_data.columns, pd.MultiIndex):
                lvl0 = yf_data.columns.get_level_values(0).unique()
                for tkr in missing_tkrs:
                    if tkr in lvl0:
                        df_clean = _sanitize_5m_df(yf_data[tkr], tkr)
                        if not df_clean.empty:
                            store[tkr] = df_clean
                            ts_map[tkr] = now_t
                            n_yf += 1

        for tkr in missing_tkrs:
            if tkr not in ts_map:
                ts_map[tkr] = now_t

        if n_yf > 0:
            try:
                pd.to_pickle(store, _cache_5m_file)
            except Exception:
                pass

    with _SS['diag_lock']:
        _SS['diag']['last_fetch'] = {
            'dhan': 0, 'yf': n_yf, 'total': len(clean_req),
            'sec': round(time.time() - t0, 2),
            'when': datetime.now(ZoneInfo("Asia/Kolkata")).strftime('%H:%M:%S')
        }

    valid_results = {}
    for t in clean_req:
        if t in store and not store[t].empty:
            df_c = _sanitize_5m_df(store[t], t)
            if not df_c.empty:
                store[t] = df_c
                valid_results[t] = df_c

    if valid_results:
        return pd.concat(valid_results.values(), axis=1, keys=valid_results.keys(), sort=False)
    return pd.DataFrame()

fetch_cached_5m_data.clear = lambda: _SS.pop('5m_store', None)

# --- చార్ట్స్ కోసం డేటా (YFINANCE - FAST METHOD) ---
@st.cache_data(ttl=3600, show_spinner=False)
def fetch_historical_charts_data(tkrs, timeframe):
    idx_list = [t for t in tkrs if "^" in t or "=" in t]
    stk_list = [t for t in tkrs if t not in idx_list]
    
    p, i = ("5y", "1wk") if timeframe == "Weekly Chart" else ("2y", "1d")
    
    res = []
    if idx_list: res.append(yf.download(idx_list, period=p, interval=i, progress=False, group_by='ticker', threads=5))
    if stk_list: res.append(yf.download(stk_list, period=p, interval=i, progress=False, group_by='ticker', threads=5))
    
    if not res: return pd.DataFrame()
    
    if len(res) == 2:
        df = pd.concat(res, axis=1)
    else:
        df = res[0]
    
    if df.empty: return df
    
    if len(tkrs) == 1 and not isinstance(df.columns, pd.MultiIndex):
        df.columns = pd.MultiIndex.from_product([tkrs, df.columns])
    return df

# --- DAILY DATA FETCH (YFINANCE - SUPER FAST METHOD) ---
import os

# CMD lo HTTP Error 404 istunna symbols ni automatic ga skip chese list
_SKIP_BAD_SYMS = {
    "PBFINTECH", "GUJGASLTD", "TVSHLDGS", "PEL", "LTIM", "JCHAC", "TIDEWATER",
    "SEQUENT", "SEAMEC", "TATAMOTORS", "INFIBEAM", "AKZOINDIA"
}

@st.cache_data(ttl=3600, show_spinner=False)
def fetch_nse_delivery_pct():
    """NSE full bhavcopy nundi anni EQ stocks yokka latest Delivery % (DELIV_PER) + Date label techukuntundi (1h cache)."""
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Accept": "text/csv,text/plain,*/*",
        "Referer": "https://www.nseindia.com/"
    }
    base_d = now_ist().date()
    for back in range(0, 7):
        d_chk = base_d - pd.Timedelta(days=back)
        if d_chk.weekday() >= 5:
            continue
        dt_str = d_chk.strftime("%d%m%Y")
        url = f"https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_{dt_str}.csv"
        try:
            r = requests.get(url, headers=headers, timeout=5)
            if r.status_code == 200 and "DELIV_PER" in r.text[:400]:
                from io import StringIO
                df_b = pd.read_csv(StringIO(r.text))
                df_b.columns = [str(c).strip().upper() for c in df_b.columns]
                if "SYMBOL" in df_b.columns and "DELIV_PER" in df_b.columns:
                    if "SERIES" in df_b.columns:
                        df_b = df_b[df_b["SERIES"].astype(str).str.strip().str.upper() == "EQ"]
                    df_b["SYMBOL"] = df_b["SYMBOL"].astype(str).str.strip().str.upper()
                    df_b["DELIV_PER"] = pd.to_numeric(df_b["DELIV_PER"], errors="coerce").fillna(0.0)
                    out_m = dict(zip(df_b["SYMBOL"], df_b["DELIV_PER"]))
                    if len(out_m) > 100:
                        return out_m, d_chk.strftime("%d%b")
        except Exception:
            continue
    return {}, ""
@st.cache_data(ttl=900, show_spinner=False)
def fetch_all_data(_v=6):
    import tempfile
    _cache_file = os.path.join(tempfile.gettempdir(), "daily_base_cache_v6.pkl")
    if os.path.exists(_cache_file):
        try:
            # ఫైల్ 6 గంటల లోపుదైతే మళ్ళీ 550 స్టాక్స్ డౌన్‌లోడ్ చేయకుండా డైరెక్ట్‌గా తీసుకుంటుంది
            if (time.time() - os.path.getmtime(_cache_file)) < 21600:
                _cached_df = pd.read_pickle(_cache_file)
                if isinstance(_cached_df, pd.DataFrame) and not _cached_df.empty:
                    return _cached_df
        except Exception:
            pass
    port_df = load_portfolio()
    port_stocks = [str(sym).upper().strip() for sym in port_df['Symbol'].tolist() if str(sym).strip() != ""]
    base_stocks = NIFTY_50.copy() + FNO_STOCKS + MIDCAP_150 + SMALLCAP_250
    all_stocks = set(base_stocks + port_stocks) - _SKIP_BAD_SYMS
    tkrs = list(INDICES_MAP.keys()) + list(SECTOR_INDICES_MAP.keys()) + list(COMMODITY_MAP.keys()) + [f"{t}.NS" for t in all_stocks if t]
    
    chunk_size = 200
    data_frames = []
    for i in range(0, len(tkrs), chunk_size):
        chunk = tkrs[i : i + chunk_size]
        temp_data = yf.download(chunk, period="1y", interval="1d", progress=False, group_by='ticker', threads=10, timeout=15)
        if not temp_data.empty:
            if len(chunk) == 1 and not isinstance(temp_data.columns, pd.MultiIndex):
                temp_data.columns = pd.MultiIndex.from_product([chunk, temp_data.columns])
            elif isinstance(temp_data.columns, pd.MultiIndex) and ('Close' in temp_data.columns.levels[0] or 'Open' in temp_data.columns.levels[0]):
                temp_data = temp_data.swaplevel(axis=1)
            data_frames.append(temp_data)
            
    if not data_frames: return pd.DataFrame()
    data = pd.concat(data_frames, axis=1)
    if data.empty: return pd.DataFrame()

    results = []
    minutes = get_minutes_passed()
    fetched_symbols = data.columns.levels[0] if isinstance(data.columns, pd.MultiIndex) else data.columns

    nifty_dist = 0.1
    nifty_ret_20d = 0.0
    nifty_ret_60d = 0.0
    if "^NSEI" in fetched_symbols:
        try:
            n_df = data["^NSEI"].dropna(subset=['Close'])
            if not n_df.empty:
                n_ltp = float(n_df['Close'].iloc[-1])
                n_vwap = (float(n_df['High'].iloc[-1]) + float(n_df['Low'].iloc[-1]) + n_ltp) / 3
                if n_vwap > 0: nifty_dist = abs(n_ltp - n_vwap) / n_vwap * 100
                if len(n_df) >= 22:
                    n_c20 = float(n_df['Close'].iloc[-21])
                    if n_c20 > 0: nifty_ret_20d = ((n_ltp - n_c20) / n_c20) * 100.0
                if len(n_df) >= 62:
                    n_c60 = float(n_df['Close'].iloc[-61])
                    if n_c60 > 0: nifty_ret_60d = ((n_ltp - n_c60) / n_c60) * 100.0
        except: pass

    for symbol in fetched_symbols:  # 🔧 FIX: MultiIndex లేకపోయినా crash అవ్వకూడదు
        try:
            df = data[symbol].dropna(subset=['Close'])
            if len(df) < 2: continue
            
            ltp = float(df['Close'].iloc[-1])
            open_p = float(df['Open'].iloc[-1])
            prev_c = float(df['Close'].iloc[-2])
            prev_h = float(df['High'].iloc[-2])
            prev_l = float(df['Low'].iloc[-2])
            low = float(df['Low'].iloc[-1])
            high = float(df['High'].iloc[-1])
            
            day_chg = ((ltp - open_p) / open_p) * 100 if open_p > 0 else 0
            net_chg = ((ltp - prev_c) / prev_c) * 100 if prev_c > 0 else 0
            
            p_pivot = (prev_h + prev_l + prev_c) / 3
            p_bc = (prev_h + prev_l) / 2
            p_tc = (p_pivot - p_bc) + p_pivot
            cpr_width_pct = abs(p_tc - p_bc) / p_pivot * 100 if p_pivot > 0 else 0
            is_narrow_cpr = bool(cpr_width_pct <= 0.30) 
            
            high_low = df['High'] - df['Low']
            high_prev_close = (df['High'] - df['Close'].shift(1)).abs()
            low_prev_close = (df['Low'] - df['Close'].shift(1)).abs()
            tr = pd.concat([high_low, high_prev_close, low_prev_close], axis=1).max(axis=1)
            atr = tr.ewm(span=14, adjust=False).mean().iloc[-1]

            if 'Volume' in df.columns and not df['Volume'].isna().all() and len(df) >= 6:
                avg_vol_5d = df['Volume'].iloc[-6:-1].mean()
                curr_vol = float(df['Volume'].iloc[-1])
                vol_x = round(curr_vol / ((avg_vol_5d/375) * minutes), 1) if avg_vol_5d > 0 else 0.0
            else: 
                vol_x = 0.0; curr_vol = 0.0
                
            vwap = (high + low + ltp) / 3
            high_low_range = high - low
            bull_power = 0; bear_power = 0
            if high_low_range > 0:
                bull_power = ((ltp - low) / high_low_range) * 100
                bear_power = ((high - ltp) / high_low_range) * 100

            ema50_d = float(df['Close'].ewm(span=50, adjust=False).mean().iloc[-1]) if len(df) >= 50 else 0.0
            sma20_d = float(df['Close'].rolling(window=20).mean().iloc[-1]) if len(df) >= 20 else 0.0
            sma50_d = float(df['Close'].rolling(window=50).mean().iloc[-1]) if len(df) >= 50 else 0.0
            sma150_d = float(df['Close'].rolling(window=150).mean().iloc[-1]) if len(df) >= 150 else 0.0
            sma200_d = float(df['Close'].rolling(window=200).mean().iloc[-1]) if len(df) >= 200 else 0.0
            high_52w = float(df['High'].rolling(window=252).max().iloc[-1]) if len(df) >= 252 else float(df['High'].max())
            low_52w = float(df['Low'].rolling(window=252).min().iloc[-1]) if len(df) >= 252 else float(df['Low'].min())
            sma200_20d = float(df['Close'].rolling(window=200).mean().iloc[-21]) if len(df) >= 220 else 0.0
            sma150_20d = float(df['Close'].rolling(window=150).mean().iloc[-21]) if len(df) >= 170 else 0.0
            
            # 🔥 NEW: EMA 20 and Larry Connors RSI(2) & RSI(14) Calculations
            ema20_d = float(df['Close'].ewm(span=20, adjust=False).mean().iloc[-1]) if len(df) >= 20 else 0.0
            
            if len(df) >= 14:
                delta_d = df['Close'].diff()
                # 14-period RSI
                gain_14 = delta_d.clip(lower=0).ewm(alpha=1/14, adjust=False).mean()
                loss_14 = -delta_d.clip(upper=0).ewm(alpha=1/14, adjust=False).mean()
                rs_14 = gain_14 / loss_14.replace(0, np.nan)
                current_rsi14 = float((100 - (100 / (1 + rs_14))).fillna(50).iloc[-1])
                
                # 2-period RSI (For Larry Connors)
                gain_2 = delta_d.clip(lower=0).ewm(alpha=1/2, adjust=False).mean()
                loss_2 = -delta_d.clip(upper=0).ewm(alpha=1/2, adjust=False).mean()
                rs_2 = gain_2 / loss_2.replace(0, np.nan)
                current_rsi2 = float((100 - (100 / (1 + rs_2))).fillna(50).iloc[-1])
            else:
                current_rsi14 = 50.0
                current_rsi2 = 50.0
            # 🔥 END OF NEW CALCULATIONS
            
            if len(df) >= 25:
                # 20 trading days (4 weeks) base for Darvas & Zanger
                box_top_20 = float(df['High'].iloc[-21:-1].max())
                box_bot_20 = float(df['Low'].iloc[-21:-1].min())
            else:
                box_top_20 = high_52w
                box_bot_20 = low_52w
            pullback_52w_pct = ((high_52w - ltp) / high_52w) * 100 if high_52w > 0 else 0

            vcp_price_contraction = False
            vcp_vol_dry = False
            if len(df) >= 60:
                max_60 = float(df['High'].iloc[-60:].max()); min_60 = float(df['Low'].iloc[-60:].min())
                range_60 = (max_60 - min_60) / min_60 if min_60 > 0 else 0
                max_10 = float(df['High'].iloc[-10:].max()); min_10 = float(df['Low'].iloc[-10:].min())
                range_10 = (max_10 - min_10) / min_10 if min_10 > 0 else 0
                if (range_60 > 0) and (range_10 <= (range_60 * 0.75)) and (range_10 <= 0.15):
                    vcp_price_contraction = True
                if 'Volume' in df.columns and len(df) >= 50:
                    vol_avg_5 = float(df['Volume'].iloc[-6:-1].mean())
                    vol_avg_50 = float(df['Volume'].iloc[-50:].mean())
                    if vol_avg_5 <= (vol_avg_50 * 1.05):
                        vcp_vol_dry = True
            
            is_swing = False; is_w_pullback = False
            latest_w_ema10 = 0; latest_w_ema50 = 0
            
            df_w = df.resample('W-FRI').agg({'Open': 'first', 'High': 'max', 'Low': 'min', 'Close': 'last', 'Volume': 'sum'}).dropna()
            weekly_net_chg = net_chg
            if len(df_w) >= 2: 
                prev_w_c = float(df_w['Close'].iloc[-2])
                if prev_w_c > 0: weekly_net_chg = ((ltp - prev_w_c) / prev_w_c) * 100
                    
            if len(df_w) >= 40:
                df_w['EMA_10'] = df_w['Close'].ewm(span=10, adjust=False).mean()
                df_w['EMA_50'] = df_w['Close'].ewm(span=50, adjust=False).mean()
                latest_w_ema10 = float(df_w['EMA_10'].iloc[-1])
                latest_w_ema50 = float(df_w['EMA_50'].iloc[-1])
                df_w['Trend_Up'] = np.where(df_w['EMA_10'] > df_w['EMA_50'], 1, 0)
                continuous_4w = df_w['Trend_Up'].rolling(window=4).min().iloc[-1] == 1
                w_tr = pd.concat([df_w['High'] - df_w['Low'], (df_w['High'] - df_w['Close'].shift(1)).abs(), (df_w['Low'] - df_w['Close'].shift(1)).abs()], axis=1).max(axis=1)
                w_atr14 = w_tr.ewm(alpha=1/14, adjust=False).mean()
                w_plus_dm = df_w['High'].diff()
                w_minus_dm = df_w['Low'].shift(1) - df_w['Low']
                w_plus_dm = w_plus_dm.where((w_plus_dm > w_minus_dm) & (w_plus_dm > 0), 0.0)
                w_minus_dm = w_minus_dm.where((w_minus_dm > w_plus_dm) & (w_minus_dm > 0), 0.0)
                w_plus_di = 100 * (w_plus_dm.ewm(alpha=1/14, adjust=False).mean() / w_atr14)
                w_minus_di = 100 * (w_minus_dm.ewm(alpha=1/14, adjust=False).mean() / w_atr14)
                w_dx = (w_plus_di - w_minus_di).abs() / (w_plus_di + w_minus_di) * 100
                w_adx = w_dx.ewm(alpha=1/14, adjust=False).mean().iloc[-1]
                recent_w_low = df_w['Low'].iloc[-2:].min()
                touch_ema = recent_w_low <= (latest_w_ema10 * 1.002) 
                bounce = ltp > latest_w_ema10 
                catch_early = ltp <= (latest_w_ema10 * 1.02)
                if continuous_4w and touch_ema and bounce and catch_early and (w_adx >= 15):
                    is_w_pullback = True

            if len(df) >= 100:
                ema20_w = latest_w_ema10 if latest_w_ema10 > 0 else 0
                delta = df['Close'].diff()
                gain = delta.clip(lower=0).ewm(alpha=1/14, adjust=False).mean()
                loss = -delta.clip(upper=0).ewm(alpha=1/14, adjust=False).mean()
                loss = loss.replace(0, np.nan)
                rs = gain / loss
                rsi = 100 - (100 / (1 + rs))
                current_rsi = rsi.fillna(100).iloc[-1]
                if (ltp > ema50_d) and (ltp > ema20_w) and (current_rsi >= 55) and (net_chg > 0):
                    is_swing = True

            score = 0
            stock_dist = abs(ltp - vwap) / vwap * 100 if vwap > 0 else 0
            effective_nifty = max(nifty_dist, 0.25) 
            
            if stock_dist > (effective_nifty * 3): score += 5
            elif stock_dist > (effective_nifty * 2): score += 3
            if abs(open_p - low) <= (ltp * 0.003) or abs(open_p - high) <= (ltp * 0.003): score += 3 
            if vol_x > 1.0: score += 3 
            if (ltp >= high * 0.998 and day_chg > 0.5) or (ltp <= low * 1.002 and day_chg < -0.5): score += 1
            if (ltp > (low * 1.01) and ltp > vwap) or (ltp < (high * 0.99) and ltp < vwap): score += 1
            if bull_power >= 85 and day_chg > 1.0: score += 3 
            if bear_power >= 85 and day_chg < -1.0: score += 3
            
            is_index = symbol in INDICES_MAP
            is_sector = symbol in SECTOR_INDICES_MAP
            is_commodity = symbol in COMMODITY_MAP
            disp_name = INDICES_MAP.get(symbol, SECTOR_INDICES_MAP.get(symbol, COMMODITY_MAP.get(symbol, symbol.replace(".NS", ""))))
            
            stock_sector = "OTHER"
            if not is_index and not is_sector and not is_commodity:
                for sec, stocks in NIFTY_50_SECTORS.items():
                    if disp_name in stocks:
                        stock_sector = sec
                        break
            ud_vol_ratio = 1.0
            inst_acc_days = 0
            is_pocket_pivot = False
            rs_20d = 0.0
            rs_60d = 0.0
            if len(df) >= 22:
                _c20 = float(df['Close'].iloc[-21])
                if _c20 > 0:
                    rs_20d = round((((ltp - _c20) / _c20) * 100.0) - nifty_ret_20d, 2)
                if len(df) >= 62:
                    _c60 = float(df['Close'].iloc[-61])
                    if _c60 > 0:
                        rs_60d = round((((ltp - _c60) / _c60) * 100.0) - nifty_ret_60d, 2)
                if 'Volume' in df.columns and not df['Volume'].isna().all():
                    _d20 = df.iloc[-21:].copy()
                    _d20['_pc'] = _d20['Close'].shift(1)
                    _d20 = _d20.iloc[1:]
                    _up_m = _d20['Close'] > _d20['_pc']
                    _dn_m = _d20['Close'] < _d20['_pc']
                    _up_v = float(_d20.loc[_up_m, 'Volume'].sum())
                    _dn_v = float(_d20.loc[_dn_m, 'Volume'].sum())
                    ud_vol_ratio = round(_up_v / max(_dn_v, 1.0), 2)
                    _avg20_v = float(_d20['Volume'].mean())
                    _rng20 = (_d20['High'] - _d20['Low']).replace(0, np.nan)
                    _cpos20 = ((_d20['Close'] - _d20['Low']) / _rng20).fillna(0.5)
                    if _avg20_v > 0:
                        inst_acc_days = int((_up_m & (_d20['Volume'] >= _avg20_v * 1.35) & (_cpos20 >= 0.50)).sum())
                    if len(_d20) >= 12:
                        for _off in (-1, -2):
                            _bar = _d20.iloc[_off]
                            _p10 = _d20.iloc[_off - 10 : _off]
                            _dn_p10 = _p10.loc[_p10['Close'] < _p10['_pc'], 'Volume']
                            _max_dn_v = float(_dn_p10.max()) if not _dn_p10.empty else 0.0
                            if (_bar['Close'] > _bar['_pc']) and (_bar['Close'] >= _bar['Open']) and (_max_dn_v > 0) and (float(_bar['Volume']) > _max_dn_v):
                                is_pocket_pivot = True
                                break
            results.append({
                "VCP_Contract": vcp_price_contraction, "VCP_Vol_Dry": vcp_vol_dry,
                "Fetch_T": symbol, "T": disp_name, "P": ltp, "O": open_p, "H": high, "L": low, "Prev_C": prev_c,
                "Prev_H": prev_h, "Prev_L": prev_l, "W_EMA10": latest_w_ema10, "W_EMA50": latest_w_ema50, 
                "D_EMA50": ema50_d, "EMA20": ema20_d,
                "SMA20": sma20_d, "SMA50": sma50_d, "SMA150": sma150_d, "SMA200": sma200_d, 
                "High52W": high_52w, "Low52W": low_52w, "SMA200_20D": sma200_20d,
                "Day_C": day_chg, "C": net_chg, "W_C": float(weekly_net_chg), "S": score, "VolX": vol_x, 
                "Is_Swing": is_swing, "Is_W_Pullback": is_w_pullback, "VWAP": vwap,
                "ATR": atr, "Narrow_CPR": is_narrow_cpr, 
                "Bull_P": bull_power, "Bear_P": bear_power,
                "Is_Index": is_index, "Is_Sector": is_sector, "Sector": stock_sector, "Is_Commodity": is_commodity,
                "SMA150_20D": sma150_20d, "Box_Top20": box_top_20, "Box_Bot20": box_bot_20,
                "Pullback_52W": pullback_52w_pct,
                "RSI2": current_rsi2, "RSI14": current_rsi14,
                "UD_Vol_Ratio": ud_vol_ratio, "Inst_Acc_Days": inst_acc_days,
                "Pocket_Pivot": is_pocket_pivot, "RS_20D": rs_20d, "RS_60D": rs_60d
            })
        except: continue
    _final_df = pd.DataFrame(results)
    if not _final_df.empty:
        try: _final_df.to_pickle(_cache_file)
        except Exception: pass
    return _final_df

def process_5m_data(df_raw):
    try:
        df_s = df_raw.dropna(subset=['Close']).copy()
        if df_s.empty:
            return pd.DataFrame()
        for _c in ['Open', 'High', 'Low']:
            if _c not in df_s.columns:
                df_s[_c] = df_s['Close']
            else:
                df_s[_c] = df_s[_c].fillna(df_s['Close'])

        df_s.index = pd.to_datetime(df_s.index)
        if df_s.index.tz is not None:
            df_s.index = df_s.index.tz_convert('Asia/Kolkata').tz_localize(None)
        df_s = df_s[~df_s.index.duplicated(keep='last')].sort_index()

        # 🔧 FIX: USD/INR & Commodities లో O=H=L=C ఉన్నప్పుడు క్యాండిల్ బాడీ & విక్స్ కనిపించేలా చేయడం
        prev_c = df_s['Close'].shift(1).fillna(df_s['Open'])
        zero_body = (df_s['Open'] == df_s['Close'])
        df_s.loc[zero_body, 'Open'] = prev_c[zero_body]
        df_s['High'] = df_s[['Open', 'High', 'Close']].max(axis=1)
        df_s['Low'] = df_s[['Open', 'Low', 'Close']].min(axis=1)

        flat_wick = (df_s['High'] == df_s['Low'])
        if flat_wick.any():
            eps = (df_s['Close'] * 0.00015).clip(lower=0.0025)
            df_s.loc[flat_wick, 'High'] = df_s.loc[flat_wick, 'High'] + eps[flat_wick]
            df_s.loc[flat_wick, 'Low'] = (df_s.loc[flat_wick, 'Low'] - eps[flat_wick]).clip(lower=0.0001)

        df_s['EMA_10'] = df_s['Close'].ewm(span=10, adjust=False).mean()
        df_s['EMA_20'] = df_s['Close'].ewm(span=20, adjust=False).mean()
        df_s['EMA_50'] = df_s['Close'].ewm(span=50, adjust=False).mean()
        df_s['EMA_100'] = df_s['Close'].ewm(span=100, adjust=False).mean()
        df_s['EMA_200'] = df_s['Close'].ewm(span=200, adjust=False).mean()

        if 'Volume' in df_s.columns:
            df_s['Vol_SMA_75'] = df_s['Volume'].rolling(window=75, min_periods=1).mean()
        else:
            df_s['Vol_SMA_75'] = 0

        df_s['TR'] = pd.concat([
            df_s['High'] - df_s['Low'],
            (df_s['High'] - df_s['Close'].shift(1)).abs(),
            (df_s['Low'] - df_s['Close'].shift(1)).abs()
        ], axis=1).max(axis=1)
        df_s['ATR_13'] = df_s['TR'].ewm(span=13, adjust=False).mean()

        df_5d = df_s.tail(375).copy()
        if not df_5d.empty:
            df_5d['Typical_Price'] = (df_5d['High'] + df_5d['Low'] + df_5d['Close']) / 3.0
            df_5d['_sess_date'] = df_5d.index.date
            if 'Volume' in df_5d.columns and df_5d['Volume'].sum() > 0:
                df_5d['_tp_vol'] = df_5d['Typical_Price'] * df_5d['Volume']
                vol_cum = df_5d.groupby('_sess_date')['Volume'].cumsum().replace(0, np.nan)
                tpv_cum = df_5d.groupby('_sess_date')['_tp_vol'].cumsum()
                df_5d['VWAP'] = (tpv_cum / vol_cum).fillna(df_5d['Typical_Price'])
                df_5d = df_5d.drop(columns=['_tp_vol', '_sess_date'], errors='ignore')
            else:
                df_5d['VWAP'] = df_5d.groupby('_sess_date')['Typical_Price'].transform(lambda x: x.expanding().mean())
                df_5d = df_5d.drop(columns=['_sess_date'], errors='ignore')
            df_5d = df_5d.bfill().ffill()
            return df_5d
        return pd.DataFrame()
    except Exception:
        return pd.DataFrame()

# =========================================================
# 🧠 ADAPTIVE LIVE ENGINE v3 (Self-Learning, Cost-Aware)
# ---------------------------------------------------------
# Fixed rules ledu. Prathi refresh lo (market open lo 30s):
#  1. QUALITY FILTER : illiquid / bid-ask-bounce noisy stocks ni universe nundi teesestundi
#  2. FEATURES       : 17 stock features (momentum, VWAP, EMA, RSI, ORB, volume, range, Nifty-RS ...)
#                      + Nifty trend-strength / volatility + interactions (regime ki taggattu)
#  3. LEARNING       : last 5 days 5-min data nundi "next 30 min move" ni weighted ridge regression tho
#                      nerchukuntundi (ee time-of-day ki daggara + recent data ki ekkuva weight)
#  4. WALK-FORWARD   : prathi roju ni "chudani" test day ga pettukuni (train: appati varaku data) ->
#                      IC, top-signals hit-rate, COST taruvata net expectancy lekkistundi.
#                      Edge/profit ledu ante -> recommend cheyyadu
#  5. TREND GUARD    : confirmed strong trend ki ethirega signal ivvadu
#                      (ex: VWAP & EMA pai + volume surge unna stock ni SELL cheyyadu)
#  6. TIME GUARD     : market open lo 9:30–15:00 madhya matrame signals
# =========================================================
# =========================================================
# 🎯 INSTITUTIONAL ORDER-FLOW & ALPHA SNIPER ENGINE (PRO)
# ---------------------------------------------------------
# 5-Pillar Intraday Quant Scoring (0 to 100):
#  1. Institutional VWAP Control & EMA Ribbon (9 > 21 > VWAP) [25 pts]
#  2. Order-Flow / Cumulative Volume Delta (CVD Buying/Selling Pressure) [25 pts]
#  3. Relative Strength (Alpha) vs Nifty (Full Day + Last 30m) [20 pts]
#  4. Relative Volume (RVOL) & Intraday Breakout Structure [15 pts]
#  5. Non-Exhaustion RSI & Extension Guard (No Top-Buying) [15 pts]
# =========================================================
# =========================================================
# 📰 NEWS + VOLUME + PRICE CATALYST ENGINE (MULTI-PURPOSE v7)
# ---------------------------------------------------------
#  • Default '🎯 Strategy' Mode: Shows currently selected strategy stocks with Left 30% Mini-Chart + Right 70% News, Q-Results & SL/Targets
#  • 5 Global 24h Filters: All High-Impact, Most Important, Q-Results, Latest Time-Wise, Order Wins
#  • Priority Sorting: Most Important News at Top & Scrolling Ticker -> Remaining in Strict Time-Wise Order
# =========================================================
from email.utils import parsedate_to_datetime
import inspect as _inspect
import re as _re
import textwrap as _textwrap
import urllib.parse
import xml.etree.ElementTree as ET

NEWS_STRAT = "📰 News + Vol + Price Breakout (Only News)"
DOMINO_STRAT = "🌍 Domino Effect & Crisis Matrix (Victim vs Winner)"
OI_STRAT = "🔥 NSE Live OI Spurts (+8% Buildup)"

# =========================================================
# 🌍 DOMINO EFFECT, LIVE MACRO SPIKES & CRISIS MATRIX (v2 PRO)
# =========================================================
DOMINO_CRISIS_MATRIX = [
    # 1. GLOBAL DEFENCE & MICRO-PARTS SUPPLY CHAIN
    {
        "id": "DEF_APACHE",
        "name": "🚁 Apache & Global Aerospace Supply",
        "keywords": ["apache", "boeing", "lockheed", "aerospace", "fighter jet", "missile", "drone order", "pentagon", "israel war", "nato", "airbus", "ge aerospace", "tejas"],
        "beneficiaries": ["MTARTECH", "DATAPATTNS", "ZENTEC", "HAL", "BEL", "BDL"],
        "victims": [],
        "tag_buy": "🚁Aero-Supply BUY",
        "tag_sell": "",
        "te_desc": "అమెరికా/ఇజ్రాయెల్/యూరప్ ఏరోస్పేస్ & డిఫెన్స్ మైక్రో-పార్ట్స్ డిమాండ్ వల్ల ఈ కంపెనీలకు డైరెక్ట్ ఆర్డర్ల లాభం."
    },
    {
        "id": "DEF_AMMO",
        "name": "💣 Global Ammunition & Artillery Shortage",
        "keywords": ["ammunition", "artillery", "shells shortage", "howitzer", "warship", "frigate", "defence export", "middle east war", "ukraine war", "arms supply", "pinaka"],
        "beneficiaries": ["BHARATFORG", "MAZDOCK", "BEML", "BDL", "HAL"],
        "victims": [],
        "tag_buy": "💣Ammo-Shortage BUY",
        "tag_sell": "",
        "te_desc": "గ్లోబల్ యుద్ధాల వల్ల షెల్స్ & గన్స్ కొరత ఏర్పడి యూరప్/మిడిల్-ఈస్ట్ ఎగుమతుల ఆర్డర్లు పెరుగుతాయి."
    },
    {
        "id": "DEF_TITANIUM",
        "name": "🛡️ Russia Titanium & Super-Alloys Cut",
        "keywords": ["titanium", "super alloy", "special metal", "russia sanctions", "russian metal", "forging demand", "aerospace metal"],
        "beneficiaries": ["MIDHANI", "RKFORGE", "BHARATFORG"],
        "victims": [],
        "tag_buy": "🛡️Titanium-Gain BUY",
        "tag_sell": "",
        "te_desc": "రష్యా నుండి టైటానియం/సూపర్-అల్లాయ్స్ సరఫరా ఆగిపోతే దేశీయ డిఫెన్స్ మెటల్ కంపెనీలకు భారీ డిమాండ్."
    },

    # 2. FACTORY FIRE, BLAST, STRIKE & GLOBAL MINE SHUTDOWNS
    {
        "id": "CHEM_FIRE_CRISIS",
        "name": "🔥 Chemical/Pharma Plant Fire or Blast",
        "keywords": ["fire at plant", "factory fire", "boiler blast", "explosion at", "gas leak", "plant shutdown", "workers strike", "closure notice", "pollution board", "production halt"],
        "beneficiaries": ["CLEAN", "VINATIORGA", "FINEORG", "NAVINFLUOR", "ATUL", "PIIND"],
        "victims": ["DEEPAKNTR", "AARTIIND", "SRF", "DIVISLAB"],
        "tag_buy": "🏆Sympathy-Jackpot BUY",
        "tag_sell": "🩸Plant-Crisis SELL",
        "te_desc": "ఫ్యాక్టరీలో ప్రమాదం/స్ట్రైక్ జరిగితే ఆ స్టాక్ పడుతుంది (SELL), కానీ సప్లై తగ్గిపోవడం వల్ల దాని డైరెక్ట్ కాంపిటీటర్స్ (BUY) లాభపడతాయి."
    },
    {
        "id": "GLOBAL_MINE_SHUT",
        "name": "⛏️ Global Copper/Zinc/Coal Mine Shutdown",
        "keywords": ["mine strike", "mine shutdown", "peru copper", "chile copper", "zinc mine", "coal mine accident", "smelter shut", "lme copper", "lme zinc", "mining ban", "aluminium ban"],
        "beneficiaries": ["HINDCOPPER", "HINDZINC", "COALINDIA", "NMDC", "VEDL", "NATIONALUM", "HINDALCO"],
        "victims": [],
        "tag_buy": "⛏️Mine-Shortage BUY",
        "tag_sell": "",
        "te_desc": "విదేశీ గనుల్లో సమ్మె లేదా ప్రమాదం వల్ల గ్లోబల్ మెటల్ ధరలు పెరిగి ఇండియా మైనింగ్ కంపెనీలకు లాభం."
    },

    # 3. NATURAL DISASTERS (EARTHQUAKE, CYCLONE, HEATWAVE)
    {
        "id": "REBUILD_DISASTER",
        "name": "🌪️ Earthquake / Cyclone / Flood Rebuild",
        "keywords": ["cyclone", "flood", "reconstruction", "housing rebuild", "infrastructure damage", "bridge collapse", "landslide"],
        "beneficiaries": ["ULTRACEMCO", "AMBUJACEM", "TATASTEEL", "POLYCAB", "KEI", "ACC", "JSWSTEEL", "ASTRAL", "SUPREMEIND"],
        "victims": [],
        "tag_buy": "🏗️Rebuild-Demand BUY",
        "tag_sell": "",
        "te_desc": "తుఫాను/భూకంపం తర్వాత పునర్నిర్మాణం కోసం సిమెంట్, స్టీల్, పైపులు మరియు కేబుల్స్ కి భారీ డిమాండ్."
    },
    {
        "id": "TAIWAN_CHIP_SHOCK",
        "name": "🌏 Taiwan / Japan Earthquake (Chip Shortage)",
        "keywords": ["taiwan earthquake", "japan earthquake", "tsmc", "semiconductor shortage", "chip shortage", "wafer plant", "fab halt", "supply chain disruption"],
        "beneficiaries": [],
        "victims": ["TATAMOTORS", "MARUTI", "DIXON", "SYRMA", "M&M", "EICHERMOT"],
        "tag_buy": "",
        "tag_sell": "📉Chip-Shock SELL",
        "te_desc": "తైవాన్/జపాన్ భూకంపం వల్ల సెమీకండక్టర్ చిప్ సప్లై ఆగిపోయి ఆటో & EMS కంపెనీలకు ప్రొడక్షన్ సమస్య."
    },
    {
        "id": "EXTREME_HEATWAVE",
        "name": "☀️ Extreme Heatwave & El Nino Power Surge",
        "keywords": ["heatwave", "el nino", "record temperature", "summer demand", "peak power demand", "ac sales", "cooling demand", "power shortage", "warmest"],
        "beneficiaries": ["VOLTAS", "AMBER", "SYMPHONY", "HAVELLS", "IEX", "TATAPOWER", "NTPC", "CROMPTON"],
        "victims": [],
        "tag_buy": "☀️Heatwave-Rally BUY",
        "tag_sell": "",
        "te_desc": "ఎండలు విపరీతంగా పెరిగితే AC/కూలర్ కంపెనీలు మరియు పవర్ ఎక్స్చేంజ్/జనరేషన్ స్టాక్స్ లో ర్యాలీ."
    },

    # 4. FOOD CRISIS, CROP DISEASE & AGRI EXPORT BANS
    {
        "id": "FOOD_SHORTAGE",
        "name": "🌾 Global Food Shortage & Drought",
        "keywords": ["food shortage", "global drought", "sugar shortage", "coffee price", "rice shortage", "brazil drought", "vietnam coffee", "wheat crisis", "famine"],
        "beneficiaries": ["KRBL", "BALRAMCHIN", "EIDPARRY", "CCL", "GAEL", "BANARISUG"],
        "victims": [],
        "tag_buy": "🌾Food-Crisis BUY",
        "tag_sell": "",
        "te_desc": "ప్రపంచ ఆహార కొరత లేదా కరువు వల్ల రైస్, షుగర్, కాఫీ మరియు ఆగ్రో కంపెనీలకు అధిక ధరల లాభం."
    },
    {
        "id": "AGRI_EXPORT_BAN",
        "name": "🚫 Govt Agri Export Ban / Duty Hike",
        "keywords": ["rice export ban", "sugar export ban", "export duty hike", "minimum export price", "mep on rice", "bans export of", "curbs export", "ethanol restriction"],
        "beneficiaries": [],
        "victims": ["KRBL", "BALRAMCHIN", "EIDPARRY", "BANARISUG", "GAEL"],
        "tag_buy": "",
        "tag_sell": "🚫Export-Ban SELL",
        "te_desc": "ప్రభుత్వం రైస్ లేదా షుగర్ ఎగుమతులపై నిషేధం/డ్యూటీ విధిస్తే ఆ స్టాక్స్ పై తక్షణ నెగటివ్ ప్రభావం."
    },
    {
        "id": "AGRI_DUTY_CUT",
        "name": "✅ Agri Export Duty Cut / Ethanol Boost",
        "keywords": ["lifts export ban", "cuts export duty", "removes minimum export", "allows sugar export", "ethanol price hike", "rice export quota", "scraps export duty", "ethanol blending"],
        "beneficiaries": ["KRBL", "BALRAMCHIN", "BANARISUG", "EIDPARRY", "GAEL"],
        "victims": [],
        "tag_buy": "✅Duty-Cut Breakout BUY",
        "tag_sell": "",
        "te_desc": "ఎగుమతి సుంకం తగ్గింపు లేదా ఇథనాల్ ధర పెంపు వల్ల రైస్ & షుగర్ స్టాక్స్ లో తక్షణ బ్రేక్అవుట్."
    },
    {
        "id": "CROP_PEST_FERT",
        "name": "🐛 Crop Disease / Locusts / Fertilizer Subsidy",
        "keywords": ["crop disease", "pest attack", "locust", "unseasonal rain", "fertilizer subsidy", "agrochemical demand", "kharif", "rabi", "dap shortage", "urea"],
        "beneficiaries": ["PIIND", "COROMANDEL", "CHAMBLFERT", "DHANUKA", "RALLIS", "DEEPAKFERT", "FACT", "RCF", "GSFC", "NFL"],
        "victims": [],
        "tag_buy": "🧪Agro-Chem BUY",
        "tag_sell": "",
        "te_desc": "పంట తెగుళ్లు లేదా ఫెర్టిలైజర్ సబ్సిడీ పెంపు వల్ల ఆగ్రో-కెమికల్స్ మరియు ఫెర్టిలైజర్ కంపెనీలకు డిమాండ్."
    },

    # 5. SHIPPING, VIRUS, ANTI-DUMPING, CYBER & POWER GRID
    {
        "id": "RED_SEA_CHOKE",
        "name": "🚢 Red Sea Attack & Maritime Freight Surge",
        "keywords": ["red sea", "houthi", "suez canal", "container shortage", "freight rate", "shipping crisis", "maritime choke", "vessel attack", "baltic dry"],
        "beneficiaries": ["CONCOR", "ALLCARGO", "SEAMEC", "GATEWAY", "AEGISLOG"],
        "victims": ["BALKRISIND", "GOKEX", "KPRMILL", "WELSPUNLIV"],
        "tag_buy": "🚢Freight-Boom BUY",
        "tag_sell": "📉Freight-Hit SELL",
        "te_desc": "సముద్ర మార్గాల్లో (Red Sea) దాడుల వల్ల షిప్పింగ్/లాజిస్టిక్స్ స్టాక్స్ పెరుగుతాయి, ఎగుమతిదారుల మార్జిన్లు తగ్గుతాయి."
    },
    {
        "id": "VIRUS_OUTBREAK",
        "name": "🦠 Virus Outbreak & Epidemic Scare",
        "keywords": ["new virus", "outbreak", "epidemic", "pandemic", "covid", "nipah", "bird flu", "mpox", "h1n1", "surge in cases", "testing kit", "who alert", "paracetamol"],
        "beneficiaries": ["LALPATHLAB", "METROPOLIS", "VIJAYA", "APOLLOHOSP", "MAXHEALTH", "GRANULES", "FORTIS"],
        "victims": ["INDIGO", "INDHOTEL", "PVRINOX", "EIHOTEL", "LEMONTREE", "CHALET"],
        "tag_buy": "🦠Health-Scare BUY",
        "tag_sell": "📉Travel-Hit SELL",
        "te_desc": "కొత్త వైరస్/ఎపిడెమిక్ వార్త రాగానే డయాగ్నస్టిక్స్, హాస్పిటల్స్ మరియు పారాసెటమాల్ (GRANULES) స్టాక్స్ రన్ అవుతాయి."
    },
    {
        "id": "ANTI_DUMPING_SHIELD",
        "name": "🛡️ India Anti-Dumping Duty on China",
        "keywords": ["anti-dumping", "anti dumping duty", "dgtr", "safeguard duty", "chinese import", "import duty on steel", "chemical import duty", "caustic soda", "pvc duty", "solar glass duty"],
        "beneficiaries": ["EPIGRAL", "GUJALKALI", "NOCIL", "GNFC", "JSWSTEEL", "TATASTEEL", "ATUL", "DEEPAKNTR"],
        "victims": [],
        "tag_buy": "🛡️ADD-Shield BUY",
        "tag_sell": "",
        "te_desc": "చైనా చౌక కెమికల్స్/స్టీల్ పై యాంటీ-డంపింగ్ డ్యూటీ వేయగానే దేశీయ ఉత్పత్తిదారుల్లో తక్షణ బయింగ్ వస్తుంది."
    },
    {
        "id": "CYBER_OUTAGE",
        "name": "💻 Cyber Attack & Banking/Infra Tech Outage",
        "keywords": ["cyber attack", "ransomware", "data breach", "server outage", "tech outage", "network security", "cloud security", "ddos", "it outage"],
        "beneficiaries": ["TATACOMM", "TEJASNET", "NEWGEN", "RAILTEL", "AFFLE"],
        "victims": [],
        "tag_buy": "🔒Cyber-Shield BUY",
        "tag_sell": "🩸Cyber-Victim SELL",
        "te_desc": "బ్యాంకింగ్/ఇన్‌ఫ్రాపై సైబర్ దాడి జరిగితే ఆ స్టాక్ పడుతుంది, నెట్‌వర్క్ సెక్యూరిటీ & క్లౌడ్ ఇన్‌ఫ్రా స్టాక్స్ లాభపడతాయి."
    },
    {
        "id": "POWER_GRID_SHORTAGE",
        "name": "⚡ Coal Crisis & Industrial Power Grid Shortage",
        "keywords": ["coal shortage", "power crisis", "grid failure", "blackout", "industrial power cut", "transformer shortage", "genset demand", "captive power", "turbine order", "hvdc"],
        "beneficiaries": ["CUMMINSIND", "THERMAX", "ABB", "SIEMENS", "CGPOWER", "TRITURBINE", "APARINDS", "BHEL"],
        "victims": [],
        "tag_buy": "⚡Grid-Infra BUY",
        "tag_sell": "",
        "te_desc": "బొగ్గు కొరత లేదా పవర్ గ్రిడ్ డిమాండ్ పెరిగితే జెన్‌సెట్స్, టర్బైన్స్ మరియు ట్రాన్స్‌ఫార్మర్ కంపెనీలకు భారీ ఆర్డర్లు."
    },

    # 6. NEW HIGH-IMPACT SECTORS (SOLAR, RAILWAYS, EV, TELECOM, CDMO, RBI/SEBI)
    {
        "id": "SOLAR_GREEN_BOOM",
        "name": "☀️ Solar, PM-KUSUM, Wind & Green Energy Orders",
        "keywords": ["pm kusum", "rooftop solar", "surya ghar", "almm", "solar module", "wind turbine order", "green hydrogen", "bess", "battery storage", "mnre", "renewable energy order"],
        "beneficiaries": ["SUZLON", "INOXWIND", "TATAPOWER", "IREDA", "SJVN", "NHPC", "KPIL", "NTPC"],
        "victims": [],
        "tag_buy": "☀️Green-Energy BUY",
        "tag_sell": "",
        "te_desc": "సోలార్ (PM-KUSUM / ALMM), విండ్ ఎనర్జీ లేదా గ్రీన్ హైడ్రోజన్ ఆర్డర్ల వల్ల రెన్యూవబుల్ ఎనర్జీ & ఫైనాన్సింగ్ స్టాక్స్ కి డైరెక్ట్ లాభం."
    },
    {
        "id": "RAILWAY_KAVACH_BOOM",
        "name": "🚆 Indian Railways, Kavach & Vande Bharat Orders",
        "keywords": ["kavach", "vande bharat", "railway order", "wagon order", "metro rail", "railway capex", "locomotive order", "railways ministry", "signalling contract"],
        "beneficiaries": ["RVNL", "IRCON", "RITES", "IRFC", "BEML", "KEC", "SIEMENS", "CGPOWER", "CONCOR"],
        "victims": [],
        "tag_buy": "🚆Railway-Order BUY",
        "tag_sell": "",
        "te_desc": "రైల్వే కవచ్ (Kavach), వందే భారత్ లేదా కొత్త వ్యాగన్/సిగ్నలింగ్ ఆర్డర్ల వల్ల రైల్వే PSU & EPC కంపెనీలకు భారీ ఆదాయం."
    },
    {
        "id": "EV_LITHIUM_BATTERY",
        "name": "🔋 EV Subsidy (PM E-DRIVE), Lithium & Battery Boom",
        "keywords": ["pm e-drive", "fame subsidy", "electric bus", "e-bus order", "ev battery", "lithium cell", "charging station", "ev policy", "auto pli"],
        "beneficiaries": ["OLECTRA", "EXIDEIND", "ARE&M", "TATAMOTORS", "M&M", "SONACOMS", "MOTHERSON", "KPITTECH", "UNOMINDA"],
        "victims": [],
        "tag_buy": "🔋EV-Battery BUY",
        "tag_sell": "",
        "te_desc": "ఎలక్ట్రిక్ బస్సులు, EV సబ్సిడీ లేదా లిథియం బ్యాటరీ పాలసీ వల్ల EV OEMs, బ్యాటరీ మరియు ఆటో యాన్సిలరీ స్టాక్స్ లో ర్యాలీ."
    },
    {
        "id": "TELECOM_5G_DATACENTER",
        "name": "📡 Telecom Tariff Hike, BharatNet & Data Centers",
        "keywords": ["tariff hike", "arpu hike", "bharatnet", "optical fibre", "5g rollout", "data center", "agr relief", "spectrum auction", "telecom package"],
        "beneficiaries": ["BHARTIARTL", "INDUSTOWER", "IDEA", "TEJASNET", "HFCL", "STLTECH", "TATACOMM", "RAILTEL"],
        "victims": [],
        "tag_buy": "📡Telecom-Infra BUY",
        "tag_sell": "",
        "te_desc": "టెలికాం టారిఫ్ పెంపు, భారత్‌నెట్ (BharatNet) ఆర్డర్లు లేదా డేటా సెంటర్ల విస్తరణ వల్ల టెలికాం & ఫైబర్ ఇన్‌ఫ్రా స్టాక్స్ కి లాభం."
    },
    {
        "id": "US_BIOSECURE_CDMO",
        "name": "🧬 US Biosecure Act & China+1 Pharma CDMO Shift",
        "keywords": ["biosecure act", "wuxi", "cdmo", "contract manufacturing", "glp-1", "peptide", "china plus one pharma", "usfda zero observations", "eir from usfda"],
        "beneficiaries": ["DIVISLAB", "SYNGENE", "LAURUSLABS", "NEULANDLAB", "JUBLPHARMA", "GRANULES", "SUNPHARMA"],
        "victims": [],
        "tag_buy": "🧬CDMO-Biosecure BUY",
        "tag_sell": "",
        "te_desc": "అమెరికా Biosecure Act (చైనా కంపెనీలపై నిషేధం) వల్ల భారత CDMO & API ఫార్మా కంపెనీలకు భారీ కాంట్రాక్టులు లభిస్తాయి."
    },
    {
        "id": "RBI_SEBI_CRACKDOWN",
        "name": "🏦 RBI NBFC Curb / SEBI F&O Tightening",
        "keywords": ["rbi bars", "rbi ban", "gold loan curb", "nbfc penalty", "sebi f&o", "stt hike", "weekly expiry curb", "microfinance stress", "mfi delinquency", "rbi audit"],
        "beneficiaries": [],
        "victims": ["MANAPPURAM", "MUTHOOTFIN", "IIFL", "BAJFINANCE", "POONAWALLA", "CREDITACC", "SPANDANA", "BSE", "ANGELONE", "MCX"],
        "tag_buy": "",
        "tag_sell": "🏦Reg-Curb SELL",
        "te_desc": "RBI లేదా SEBI కఠిన నిబంధనలు (NBFC/గోల్డ్ లోన్ ఆంక్షలు లేదా F&O రూల్స్) వల్ల సంబంధిత ఫైనాన్స్ & బ్రోకింగ్ స్టాక్స్ పై ఒత్తిడి."
    },
    {
        "id": "CRUDE_OIL_WAR_SPIKE",
        "name": "🛢️ Middle-East War & Crude Oil Surge",
        "keywords": ["strait of hormuz", "iran attack", "opec cut", "brent crude surges", "oil jumps", "crude crosses", "israel strikes iran", "refinery hit"],
        "beneficiaries": ["ONGC", "OIL", "HAL", "BDL", "BEL"],
        "victims": ["INDIGO", "ASIANPAINT", "BERGEPAINT", "KANSAINER", "BPCL", "HINDPETRO", "IOC", "APOLLOTYRE", "CEATLTD", "MRF", "JKTYRE"],
        "tag_buy": "🛢️Oil-Upstream BUY",
        "tag_sell": "🩸Crude-Victim SELL",
        "te_desc": "క్రూడ్ ఆయిల్ ధర ఎగబాకితే ఆయిల్ ఉత్పత్తి చేసే ONGC, OIL పెరుగుతాయి; ఏవియేషన్, పెయింట్స్, టైర్లు & OMC స్టాక్స్ పడతాయి."
    },
    {
        "id": "TRUMP_TARIFF_VISA",
        "name": "🏛️ Trump Speech, Tariffs, H-1B Visa & China+1",
        "keywords": ["trump", "reciprocal tariff", "us tariff", "import duty", "h-1b", "h1b visa", "outsourcing", "trade war", "china tariff", "china plus one"],
        "beneficiaries": ["DIXON", "SYRMA", "AMBER", "SRF", "NAVINFLUOR", "PIIND", "ATUL", "CLEAN"],
        "victims": ["TCS", "INFY", "WIPRO", "TECHM", "MPHASIS", "LTIM", "SONACOMS", "WELSPUNLIV", "GOKEX", "VAIBHAVGBL"],
        "tag_buy": "🏛️Trump-China+1 BUY",
        "tag_sell": "🩸Trump-Tariff SELL",
        "te_desc": "Trump Tariff / H-1B Visa hecharikala valla IT & US Exporters pai selling pressure; China pai tariff valla India EMS & Chemical stocks ki labham."
    },
]

# 🔄 VICTIM-TO-WINNER AUTO SWITCH MAP (Direct Competitor Mapping)
COMPETITOR_SYMPATHY_MAP = {
    # Chemicals & Specialty Chemicals
    "DEEPAKNTR": ["CLEAN", "VINATIORGA", "ATUL", "AARTIIND"],
    "AARTIIND": ["VINATIORGA", "CLEAN", "DEEPAKNTR", "ATUL"],
    "SRF": ["NAVINFLUOR", "GUJALKALI", "EPIGRAL", "CLEAN"],
    "NAVINFLUOR": ["SRF", "CLEAN", "EPIGRAL"],
    "ATUL": ["DEEPAKNTR", "VINATIORGA", "CLEAN", "NOCIL"],
    "CLEAN": ["VINATIORGA", "FINEORG", "DEEPAKNTR"],
    "VINATIORGA": ["CLEAN", "FINEORG", "AARTIIND"],
    "FINEORG": ["CLEAN", "VINATIORGA", "GALAXYSURF"],
    "TATACHEM": ["GUJALKALI", "EPIGRAL", "GNFC", "DCMSHRIRAM"],
    "UPL": ["PIIND", "SUMICHEM", "RALLIS", "DHANUKA"],
    "PIIND": ["COROMANDEL", "SUMICHEM", "DHANUKA"],
    # Pharma APIs & Formulations
    "DIVISLAB": ["LAURUSLABS", "SYNGENE", "NEULANDLAB", "GRANULES"],
    "LAURUSLABS": ["DIVISLAB", "GRANULES", "NEULANDLAB"],
    "GRANULES": ["DIVISLAB", "LAURUSLABS", "AARTIDRUGS"],
    "DRREDDY": ["SUNPHARMA", "CIPLA", "LUPIN"],
    "SUNPHARMA": ["CIPLA", "DRREDDY", "TORNTPHARM"],
    "CIPLA": ["SUNPHARMA", "DRREDDY", "ALKEM"],
    "LUPIN": ["AUROPHARMA", "DRREDDY", "GLENMARK"],
    "AUROPHARMA": ["LUPIN", "BIOCON", "GRANULES"],
    "BIOCON": ["SYNGENE", "LAURUSLABS", "LUPIN"],
    # Auto, EV & Tyres
    "TATAMOTORS": ["M&M", "MARUTI", "ASHOKLEY"],
    "MARUTI": ["M&M", "TATAMOTORS", "EICHERMOT"],
    "M&M": ["TATAMOTORS", "MARUTI", "ESCORTS"],
    "BAJAJ-AUTO": ["TVSMOTOR", "HEROMOTOCO", "EICHERMOT"],
    "TVSMOTOR": ["BAJAJ-AUTO", "HEROMOTOCO"],
    "OLECTRA": ["ASHOKLEY", "TATAMOTORS"],
    "EXIDEIND": ["ARE&M"],
    "ARE&M": ["EXIDEIND"],
    "APOLLOTYRE": ["CEATLTD", "JKTYRE", "MRF", "BALKRISIND"],
    "CEATLTD": ["APOLLOTYRE", "JKTYRE", "MRF"],
    # EMS, Cables, Pipes & Paints
    "DIXON": ["AMBER", "SYRMA"],
    "SYRMA": ["DIXON", "AMBER"],
    "AMBER": ["VOLTAS", "DIXON", "SYRMA"],
    "POLYCAB": ["KEI", "FINCABLES", "HAVELLS"],
    "KEI": ["POLYCAB", "FINCABLES", "APARINDS"],
    "ASIANPAINT": ["BERGEPAINT", "INDIGOPNTS", "KANSAINER", "AKZOINDIA"],
    "BERGEPAINT": ["ASIANPAINT", "INDIGOPNTS", "KANSAINER"],
    "ASTRAL": ["SUPREMEIND", "PRINCEPIPE", "FINPIPE"],
    "SUPREMEIND": ["ASTRAL", "PRINCEPIPE", "FINPIPE"],
    # Metals, Cement & Power
    "TATASTEEL": ["JSWSTEEL", "JINDALSTEL", "SAIL"],
    "JSWSTEEL": ["TATASTEEL", "JINDALSTEL"],
    "HINDALCO": ["NATIONALUM", "VEDL", "HINDCOPPER"],
    "ULTRACEMCO": ["AMBUJACEM", "SHREECEM", "DALBHARAT", "ACC"],
    "AMBUJACEM": ["ULTRACEMCO", "ACC", "SHREECEM"],
    "SUZLON": ["INOXWIND", "TATAPOWER", "KPIL"],
    "INOXWIND": ["SUZLON", "TATAPOWER"],
    "RVNL": ["IRCON", "RITES", "BEML"],
    "IRCON": ["RVNL", "RITES", "NCC"],
    # Banking, NBFCs & Gold Loans
    "HDFCBANK": ["ICICIBANK", "SBIN", "AXISBANK", "TATACOMM"],
    "ICICIBANK": ["HDFCBANK", "SBIN", "AXISBANK"],
    "INDUSINDBK": ["AXISBANK", "KOTAKBANK", "FEDERALBNK"],
    "KOTAKBANK": ["HDFCBANK", "ICICIBANK", "AXISBANK"],
    "MANAPPURAM": ["MUTHOOTFIN", "CHOLAFIN", "SBICARD"],
    "MUTHOOTFIN": ["MANAPPURAM", "CHOLAFIN", "BAJFINANCE"],
    "IIFL": ["MUTHOOTFIN", "MANAPPURAM", "CHOLAFIN"],
    "BAJFINANCE": ["CHOLAFIN", "SHRIRAMFIN", "M&MFIN"],
    # Telecom, Aviation & Diagnostics
    "INDIGO": ["IRCTC", "CONCOR"],
    "BHARTIARTL": ["INDUSTOWER", "TATACOMM"],
    "IDEA": ["BHARTIARTL", "INDUSTOWER"],
    "LALPATHLAB": ["METROPOLIS", "VIJAYA"],
    "METROPOLIS": ["LALPATHLAB", "VIJAYA"],
}

_SEVERE_VICTIM_KW = (
    "fire", "blast", "explosion", "gas leak", "strike", "shutdown", "closure",
    "import alert", "warning letter", "form 483", "oai", "ed raid", "it raid",
    "cbi", "ban", "rbi bars", "cyber attack", "ransomware", "outage", "default",
    "fraud", "penalty", "sebi ban", "plant halt", "recall", "show cause", "blacklisted"
)


@st.cache_data(ttl=180, show_spinner=False)
def fetch_domino_crisis_rss():
    """Scans 24h Global & Indian Crisis/Supply-Chain/Disaster/Plant-Fire/Sectoral RSS feeds"""
    now_utc = datetime.now(ZoneInfo("UTC"))
    q_list = [
        '("factory fire" OR "boiler blast" OR "gas leak" OR "plant shutdown" OR "workers strike" OR "USFDA" OR "import alert" OR "form 483") NSE OR India when:1d',
        '("Apache" OR "Boeing" OR "ammunition" OR "titanium" OR "anti-dumping duty" OR "DGTR" OR "Red Sea" OR "Biosecure") India OR stock when:1d',
        '("earthquake" OR "cyclone" OR "heatwave" OR "El Nino" OR "mine strike" OR "copper mine" OR "chip shortage" OR "coal shortage" OR "Brent crude") when:1d',
        '("export ban" OR "export duty" OR "rice export" OR "sugar export" OR "crop disease" OR "virus outbreak" OR "cyber attack" OR "RBI bars") India when:1d',
        '("Kavach" OR "Vande Bharat" OR "PM KUSUM" OR "ALMM" OR "rooftop solar" OR "electric bus" OR "BharatNet" OR "tariff hike") India OR stock when:1d'
    ]
    raw_items = []
    seen_titles = set()

    def _pull_q(q_str):
        local_list = []
        try:
            q = urllib.parse.quote(q_str)
            url = f"https://news.google.com/rss/search?q={q}&hl=en-IN&gl=IN&ceid=IN:en"
            r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=3.8)
            if r.status_code == 200 and r.content:
                root = ET.fromstring(r.content)
                for it in root.findall("./channel/item")[:12]:
                    t_clean = _clean_en_headline(it.findtext("title") or "")
                    if not t_clean or len(t_clean) < 15:
                        continue
                    link = (it.findtext("link") or "").strip()
                    pub_s = (it.findtext("pubDate") or "").strip()
                    age_h = 4.0
                    if pub_s:
                        try:
                            dt_p = parsedate_to_datetime(pub_s)
                            if dt_p.tzinfo is None:
                                dt_p = dt_p.replace(tzinfo=ZoneInfo("UTC"))
                            age_h = max(0.1, (now_utc - dt_p.astimezone(ZoneInfo("UTC"))).total_seconds() / 3600.0)
                        except Exception:
                            age_h = 4.0
                    if age_h <= 24.0:
                        local_list.append({"title_en": t_clean, "link": link, "age_h": round(age_h, 1)})
        except Exception:
            pass
        return local_list

    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as ex:
        for res in ex.map(_pull_q, q_list):
            for item in res:
                k = item["title_en"][:40].lower()
                if k not in seen_titles:
                    seen_titles.add(k)
                    raw_items.append(item)

    raw_items.sort(key=lambda x: x["age_h"])
    return raw_items


@st.cache_data(ttl=120, show_spinner=False)
def fetch_nse_oi_spurts():
    """NSE India (oi-spurts) నుండి లైవ్ % Change in Open Interest డేటాని తెస్తుంది"""
    oi_map = {}
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": "https://www.nseindia.com/market-data/oi-spurts",
        "X-Requested-With": "XMLHttpRequest"
    }
    try:
        sess = requests.Session()
        sess.get("https://www.nseindia.com/market-data/oi-spurts", headers=headers, timeout=5)
        r = sess.get("https://www.nseindia.com/api/live-analysis-oi-spurts-underlyings", headers=headers, timeout=6)
        if r.status_code == 200:
            data = r.json().get("data", [])
            for item in data:
                sym = str(item.get("symbol", "")).upper().strip()
                if not sym or sym in ("NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY"):
                    continue
                cur_oi = float(item.get("latestOI") or item.get("currentOI") or 0)
                prev_oi = float(item.get("prevOI") or 0)
                chg_oi = float(item.get("changeInOI") or (cur_oi - prev_oi))
                if item.get("avgInOI") is not None:
                    pct_oi = float(item.get("avgInOI"))
                elif prev_oi > 0:
                    pct_oi = ((cur_oi - prev_oi) / prev_oi) * 100.0
                else:
                    pct_oi = 0.0
                fut_vol = int(float(item.get("volume") or 0))
                oi_map[sym] = {
                    "pct_oi": round(pct_oi, 2),
                    "chg_oi": int(chg_oi),
                    "cur_oi": int(cur_oi),
                    "prev_oi": int(prev_oi),
                    "fut_vol": fut_vol
                }
    except Exception:
        pass
    return oi_map


def run_domino_crisis_engine(df_universe, processed_charts, panic_vol_thresh=2.5, panic_drop_thresh=-1.8, min_volx=1.0, min_move_pct=0.55):
    """
    Executes Complete Domino Intelligence Engine (Both Positive BUY & Negative SELL):
      1. Separate Top 20 BUY & Top 20 SELL queues so BUY stocks never block SELL stocks
      2. Dynamic Market Reaction: If a Domino stock has Selling Pressure below VWAP (LTP < VWAP & Day_C <= -0.55%),
         it automatically registers as 🔴 SELL (even if it was in beneficiaries list)
      3. Institutional Selling / Distribution Detector: Captures high seller-volume stocks below VWAP
    """
    if df_universe is None or df_universe.empty:
        return pd.DataFrame(), []

    df_clean = df_universe.drop_duplicates(subset=["T"], keep="first").copy()
    stk_lookup = {str(r["T"]).strip(): r.to_dict() for _, r in df_clean.iterrows()}

    crisis_rss = fetch_domino_crisis_rss()

    volatile_mask = (df_clean["VolX"] >= 1.5) & (df_clean["Day_C"].abs() >= 1.2)
    vol_fts = df_clean[volatile_mask].sort_values("VolX", ascending=False)["Fetch_T"].head(15).tolist()
    stk_news_map = fetch_live_stock_news_batch(tuple(vol_fts), max_age_hours=24) if vol_fts else {}

    domino_signals = {}  # sym -> dict of signal metadata

    def _get_live_vwap_ema_and_pressure(sym):
        s_row = stk_lookup[sym]
        ltp_v = float(s_row.get("P", 0.0))
        vwap_v = float(s_row.get("VWAP", ltp_v))
        ema10_v = float(s_row.get("Intra_EMA10", vwap_v))
        bp_g = float(s_row.get("Bull_P", 50.0))
        brp_g = float(s_row.get("Bear_P", 50.0))
        real_buyer_pct = int(round(bp_g))

        ft_code = s_row.get("Fetch_T", f"{sym}.NS")
        df_5 = processed_charts.get(ft_code, pd.DataFrame())
        if df_5 is not None and not df_5.empty:
            if "VWAP" in df_5.columns and pd.notna(df_5["VWAP"].iloc[-1]) and float(df_5["VWAP"].iloc[-1]) > 0:
                vwap_v = float(df_5["VWAP"].iloc[-1])
            if "EMA_10" in df_5.columns and pd.notna(df_5["EMA_10"].iloc[-1]) and float(df_5["EMA_10"].iloc[-1]) > 0:
                ema10_v = float(df_5["EMA_10"].iloc[-1])
            if "Volume" in df_5.columns:
                sess_g = (df_5.index.to_series().diff() > pd.Timedelta(minutes=120)).cumsum()
                td_5m = df_5[sess_g == sess_g.iloc[-1]]
                tot_v = float(td_5m["Volume"].sum())
                if tot_v > 0:
                    rng_5m = (td_5m["High"] - td_5m["Low"]).replace(0, np.nan)
                    clv_5m = ((td_5m["Close"] - td_5m["Low"]) / rng_5m).fillna(0.5)
                    real_buyer_pct = int(round(float((td_5m["Volume"] * clv_5m).sum() / tot_v) * 100))

        return ltp_v, vwap_v, ema10_v, real_buyer_pct, bp_g, brp_g

    def _register_signal(sym, side, tag, reason_en, te_rule, link_url, age_h, base_score, priority_rank):
        if sym not in stk_lookup:
            return
        s_row = stk_lookup[sym]
        day_c = float(s_row.get("Day_C", 0.0))
        net_c = float(s_row.get("C", 0.0))
        vol_x = float(s_row.get("VolX", 0.0))

        # 1. VOLUME FILTER: Active market participation check
        if vol_x < min_volx and abs(day_c) < 1.2:
            return

        ltp_v, vwap_v, ema10_v, buyer_pct, bull_p, bear_p = _get_live_vwap_ema_and_pressure(sym)
        seller_pct = 100 - buyer_pct

        # 2. BUY / SELL DIRECTION, VWAP & BUYING/SELLING PRESSURE CHECK
        # (Fixes EMA_10 bottom-bounce trap so stocks below VWAP with negative Day_C always enter SELL)
        if side == "BUY":
            has_up_move = (day_c >= min_move_pct) or (day_c >= 0.35 and net_c >= 0.85)
            above_vwap = (ltp_v >= vwap_v) or (ltp_v >= ema10_v and day_c >= 1.2)
            high_buy_pressure = (buyer_pct >= 52) or (bull_p >= 55.0) or (day_c >= 1.5)
            if not (has_up_move and above_vwap and high_buy_pressure):
                return
        else:
            has_down_move = (day_c <= -min_move_pct) or (day_c <= -0.35 and net_c <= -0.85)
            below_vwap = (ltp_v <= vwap_v) or (ltp_v <= ema10_v and day_c <= -1.2)
            high_sell_pressure = (seller_pct >= 52) or (bear_p >= 55.0) or (day_c <= -1.2)
            if not (has_down_move and below_vwap and high_sell_pressure):
                return

        # 3. Score Boost with Volume, Price Momentum & Order-Flow Pressure
        score = base_score
        if side == "BUY":
            score += min(10, int(vol_x * 2 + max(0.0, day_c) + max(0, (buyer_pct - 52) // 4)))
        else:
            score += min(10, int(vol_x * 2 + max(0.0, -day_c) + max(0, (seller_pct - 52) // 4)))

        if sym not in domino_signals or (priority_rank, -score) < (domino_signals[sym]["priority_rank"], -domino_signals[sym]["score"]):
            domino_signals[sym] = {
                "sym": sym,
                "side": side,
                "tag": tag,
                "reason_en": reason_en,
                "te_rule": te_rule,
                "link": link_url or f"https://www.google.com/search?q={sym}+share+news&tbm=nws",
                "age_h": age_h,
                "score": min(99, max(75, int(score))),
                "priority_rank": priority_rank
            }

    # ---------------------------------------------------------
    # STEP A0: 🧠 GEMINI AI SMART DOMINO SCANNER (TRUE CONTEXT)
    # ---------------------------------------------------------
    if crisis_rss:
        _top_hls = tuple([it["title_en"] for it in crisis_rss[:10]])
        _ai_dom_list = gemini_batch_domino_news(_top_hls)
        if isinstance(_ai_dom_list, list):
            for _ai_it in _ai_dom_list:
                try:
                    _idx = int(_ai_it.get("idx", -1))
                    if 0 <= _idx < len(crisis_rss):
                        _src = crisis_rss[_idx]
                        _te_r = str(_ai_it.get("te_rule", "AI Domino Analysis"))
                        for _w_sym in (_ai_it.get("winners") or []):
                            _w_clean = str(_w_sym).upper().strip()
                            _register_signal(
                                _w_clean, "BUY", "🧠AI-Domino BUY", _src["title_en"],
                                f"🧠 <b>Gemini AI Domino Winner:</b> {_te_r}",
                                _src["link"], _src["age_h"], base_score=94, priority_rank=0
                            )
                        for _v_sym in (_ai_it.get("victims") or []):
                            _v_clean = str(_v_sym).upper().strip()
                            _register_signal(
                                _v_clean, "SELL", "🧠AI-Domino SELL", _src["title_en"],
                                f"🧠 <b>Gemini AI Domino Victim:</b> {_te_r}",
                                _src["link"], _src["age_h"], base_score=94, priority_rank=0
                            )
                except Exception:
                    pass

    # ---------------------------------------------------------
    # STEP A: SCAN GLOBAL & DOMESTIC CRISIS RSS (23 SECTOR RULES)
    # ---------------------------------------------------------
    for item in crisis_rss:
        t_en = item["title_en"]
        t_low = t_en.lower()
        age_h = item["age_h"]
        lnk = item["link"]

        ext_sym, is_nse = _extract_stock_from_headline(t_en)
        if is_nse and ext_sym in stk_lookup and any(vk in t_low for vk in _SEVERE_VICTIM_KW):
            _register_signal(
                ext_sym, "SELL", "🩸Direct-Victim SELL", t_en,
                f"🚨 <b>Direct Victim (Instant Short):</b> {ext_sym} లో ఊహించని సంక్షోభం/ప్రమాదం వార్త కారణంగా తక్షణ SELL ఒత్తిడి.",
                lnk, age_h, base_score=96, priority_rank=1
            )
            for comp_sym in COMPETITOR_SYMPATHY_MAP.get(ext_sym, []):
                _register_signal(
                    comp_sym, "BUY", f"🏆Sympathy-Winner (#1 vs {ext_sym})",
                    f"Competitor Gain: {ext_sym} crisis shifts market share & pricing power to {comp_sym} | Ref: {t_en}",
                    f"🏆 <b>Victim-to-Winner Auto Switch (#1 BUY):</b> ప్రత్యర్థి కంపెనీ ({ext_sym}) లో సమస్య వల్ల సప్లై తగ్గి <b>{comp_sym}</b> కి డైరెక్ట్ ఆర్డర్లు & ధరల లాభం!",
                    lnk, age_h, base_score=98, priority_rank=0
                )

        for rule in DOMINO_CRISIS_MATRIX:
            if any(kw in t_low for kw in rule["keywords"]):
                for b_sym in rule["beneficiaries"]:
                    if b_sym in stk_lookup:
                        b_day_c = float(stk_lookup[b_sym].get("Day_C", 0.0))
                        # If stock is rising -> BUY; if stock is falling below VWAP on that news -> SELL (Sell-the-news / Bearish reaction)
                        if b_day_c >= 0:
                            _register_signal(
                                b_sym, "BUY", rule["tag_buy"], t_en,
                                f"🌍 <b>{rule['name']}:</b> {rule['te_desc']}",
                                lnk, age_h, base_score=87, priority_rank=2
                            )
                        else:
                            sell_tag = rule["tag_sell"] or rule["tag_buy"].replace("BUY", "SELL")
                            _register_signal(
                                b_sym, "SELL", sell_tag, t_en,
                                f"🩸 <b>{rule['name']} (Selling Pressure):</b> వార్త ఉన్నప్పటికీ మార్కెట్‌లో సెల్లర్స్ ఆధిపత్యం వల్ల VWAP కింద బలహీనంగా ట్రేడ్ అవుతోంది.",
                                lnk, age_h, base_score=86, priority_rank=2
                            )
                for v_sym in rule["victims"]:
                    if v_sym in stk_lookup and v_sym != ext_sym:
                        _register_signal(
                            v_sym, "SELL", rule["tag_sell"] or "🩸Domino-Victim SELL", t_en,
                            f"⚠️ <b>{rule['name']} (Victim):</b> {rule['te_desc']}",
                            lnk, age_h, base_score=88, priority_rank=1
                        )

    # ---------------------------------------------------------
    # STEP B: CHECK DIRECT STOCK NEWS FOR VICTIM-TO-WINNER SWITCH
    # ---------------------------------------------------------
    for ft, n_info in stk_news_map.items():
        if not n_info:
            continue
        s_name = ft.replace(".NS", "")
        t_en = n_info.get("title_en", "")
        t_low = t_en.lower()
        age_h = float(n_info.get("age_h", 6.0))
        lnk = n_info.get("link", "")
        bias = int(n_info.get("bias", 0))

        if any(vk in t_low for vk in _SEVERE_VICTIM_KW) or (bias < 0 and float(stk_lookup.get(s_name, {}).get("Day_C", 0)) <= -0.75):
            _register_signal(
                s_name, "SELL", "🩸Direct-Victim SELL", t_en,
                f"🚨 <b>Direct Victim (Instant Short):</b> {s_name} లో నెగటివ్ బ్రేకింగ్ న్యూస్ & సెల్లింగ్ ప్రెషర్ వల్ల తక్షణ SELL.",
                lnk, age_h, base_score=96, priority_rank=1
            )
            for comp_sym in COMPETITOR_SYMPATHY_MAP.get(s_name, []):
                _register_signal(
                    comp_sym, "BUY", f"🏆Sympathy-Winner (#1 vs {s_name})",
                    f"Sympathy Buy: {s_name} trouble benefits direct rival {comp_sym} | {t_en}",
                    f"🏆 <b>Victim-to-Winner Auto Switch (#1 BUY):</b> {s_name} లో ఏర్పడిన సమస్య వల్ల దాని డైరెక్ట్ కాంపిటీటర్ <b>{comp_sym}</b> కి తక్షణ లాభం!",
                    lnk, age_h, base_score=99, priority_rank=0
                )

    # ---------------------------------------------------------
    # STEP C: 🛢️💵🥇 LIVE MACRO SPIKE AUTO-TRIGGER (CRUDE, USD/INR, GOLD, COPPER, NATGAS)
    # ---------------------------------------------------------
    def _macro_chg(sym_code):
        df_m = processed_charts.get(sym_code, pd.DataFrame())
        if df_m is None or df_m.empty:
            store_m = _SS.get("5m_store", {})
            if sym_code in store_m and not store_m[sym_code].empty:
                df_m = _fix_ist_df(process_5m_data(store_m[sym_code]))
        if df_m is not None and not df_m.empty and len(df_m) >= 3:
            sess_id = (df_m.index.to_series().diff() > pd.Timedelta(minutes=120)).cumsum()
            d_today = df_m[sess_id == sess_id.iloc[-1]]
            if len(d_today) >= 2:
                op_v = float(d_today["Open"].iloc[0])
                cl_v = float(d_today["Close"].iloc[-1])
                if op_v > 0:
                    return ((cl_v - op_v) / op_v) * 100.0, cl_v
        return 0.0, 0.0

    crude_chg, crude_p = _macro_chg("CL=F")
    usdinr_chg, usdinr_p = _macro_chg("INR=X")
    gold_chg, _ = _macro_chg("GC=F")
    copper_chg, _ = _macro_chg("HG=F")
    natgas_chg, _ = _macro_chg("NG=F")

    if crude_chg >= 1.8:
        for b_s in ["ONGC", "OIL"]:
            _register_signal(
                b_s, "BUY", f"🛢️Crude +{crude_chg:.1f}% BUY",
                f"Live Crude Oil Spike ({crude_chg:+.2f}% at ${crude_p:.2f}) boosts upstream realizations for {b_s}",
                f"🛢️ <b>Crude Oil Live Spike ({crude_chg:+.2f}%):</b> గ్లోబల్ క్రూడ్ ఆయిల్ వేగంగా పెరగడం వల్ల ఆయిల్ ఉత్పత్తి చేసే <b>{b_s}</b> కి లాభం.",
                "https://in.tradingview.com/chart/?symbol=NYMEX:CL1!", 0.2, base_score=90, priority_rank=1
            )
        for v_s in ["INDIGO", "ASIANPAINT", "BERGEPAINT", "BPCL", "HINDPETRO", "IOC", "APOLLOTYRE", "CEATLTD", "MRF"]:
            _register_signal(
                v_s, "SELL", f"🩸Crude +{crude_chg:.1f}% Hit",
                f"Live Crude Oil Spike ({crude_chg:+.2f}%) increases raw material/ATF cost for {v_s}",
                f"🩸 <b>Crude Oil Spike Victim ({crude_chg:+.2f}%):</b> క్రూడ్ ఆయిల్ పెరుగుదల వల్ల ముడిసరుకు/ఇంధన ఖర్చు పెరిగి <b>{v_s}</b> మార్జిన్లపై ఒత్తిడి.",
                "https://in.tradingview.com/chart/?symbol=NYMEX:CL1!", 0.2, base_score=89, priority_rank=1
            )
    elif crude_chg <= -1.8:
        for b_s in ["INDIGO", "ASIANPAINT", "BERGEPAINT", "BPCL", "HINDPETRO", "IOC", "APOLLOTYRE", "CEATLTD"]:
            _register_signal(
                b_s, "BUY", f"🛢️Crude {crude_chg:.1f}% Gain",
                f"Live Crude Oil Drop ({crude_chg:+.2f}%) expands operating margins for {b_s}",
                f"🟢 <b>Crude Oil Crash Beneficiary ({crude_chg:+.2f}%):</b> క్రూడ్ ఆయిల్ పతనం వల్ల ముడిసరుకు ఖర్చు తగ్గి <b>{b_s}</b> కి భారీ మార్జిన్ లాభం!",
                "https://in.tradingview.com/chart/?symbol=NYMEX:CL1!", 0.2, base_score=90, priority_rank=1
            )

    if usdinr_chg >= 0.30:
        for b_s in ["TCS", "INFY", "HCLTECH", "TECHM", "PERSISTENT", "COFORGE", "SUNPHARMA", "DRREDDY", "DIVISLAB"]:
            _register_signal(
                b_s, "BUY", f"💵USD/INR +{usdinr_chg:.2f}% BUY",
                f"Rupee Weakening (USD/INR {usdinr_chg:+.2f}% at ₹{usdinr_p:.2f}) boosts dollar export revenue for {b_s}",
                f"💵 <b>USD/INR Live Breakout (₹{usdinr_p:.2f}):</b> డాలర్ బలపడటం వల్ల ఐటీ & ఫార్మా ఎగుమతి ఆదాయం పెరిగి <b>{b_s}</b> లో ఇన్‌స్టిట్యూషనల్ బయింగ్.",
                "https://in.tradingview.com/chart/?symbol=FX_IDC:USDINR", 0.2, base_score=88, priority_rank=1
            )

    if gold_chg >= 1.2:
        for b_s in ["MUTHOOTFIN", "MANAPPURAM", "TITAN", "KALYANKJIL"]:
            _register_signal(
                b_s, "BUY", f"🥇Gold +{gold_chg:.1f}% BUY",
                f"Live Gold Surge ({gold_chg:+.2f}%) boosts collateral & inventory value for {b_s}",
                f"🥇 <b>Gold Live Surge ({gold_chg:+.2f}%):</b> బంగారం ధర పెరుగుదల వల్ల గోల్డ్ లోన్ & జ్యువెలరీ కంపెనీ <b>{b_s}</b> కి లాభం.",
                "https://in.tradingview.com/chart/?symbol=COMEX:GC1!", 0.2, base_score=88, priority_rank=2
            )

    if copper_chg >= 1.5:
        for b_s in ["HINDCOPPER", "HINDALCO", "VEDL", "NATIONALUM"]:
            _register_signal(
                b_s, "BUY", f"⛏️Copper +{copper_chg:.1f}% BUY",
                f"Global Copper Surge ({copper_chg:+.2f}%) lifts metal realization for {b_s}",
                f"⛏️ <b>Global Copper Surge ({copper_chg:+.2f}%):</b> కాపర్/మెటల్ ధరల పెరుగుదల వల్ల <b>{b_s}</b> లో బయింగ్ మొమెంటం.",
                "https://in.tradingview.com/chart/?symbol=COMEX:HG1!", 0.2, base_score=89, priority_rank=1
            )

    if natgas_chg >= 2.5:
        for v_s in ["IGL", "MGL", "GUJGASLTD", "PETRONET"]:
            _register_signal(
                v_s, "SELL", f"🔥NatGas +{natgas_chg:.1f}% Hit",
                f"Natural Gas Surge ({natgas_chg:+.2f}%) squeezes city gas distribution margins for {v_s}",
                f"🔥 <b>Natural Gas Spike ({natgas_chg:+.2f}%):</b> గ్యాస్ ధర పెరగడం వల్ల సిటీ గ్యాస్ కంపెనీ <b>{v_s}</b> మార్జిన్లపై నెగటివ్ ప్రభావం.",
                "https://in.tradingview.com/chart/?symbol=NYMEX:NG1!", 0.2, base_score=87, priority_rank=2
            )

    # ---------------------------------------------------------
    # STEP C2: 🌍 USA (SPX), EUROPE (DAX) & SILVER LIVE AUTO-TRIGGERS
    # ---------------------------------------------------------
    spx_chg, _ = _macro_chg("^GSPC")
    dax_chg, _ = _macro_chg("^GDAXI")
    silver_chg, _ = _macro_chg("SI=F")

    if spx_chg >= 0.65:
        for b_s in ["TCS", "INFY", "HCLTECH", "WIPRO", "TECHM", "PERSISTENT", "COFORGE", "LTIM"]:
            _register_signal(
                b_s, "BUY", f"🇺🇸US-Mkt +{spx_chg:.1f}% BUY",
                f"US S&P 500 Rally ({spx_chg:+.2f}%) triggers global risk-on buying in Indian IT stock {b_s}",
                f"🇺🇸 <b>US Market Rally ({spx_chg:+.2f}%):</b> America market peragadam tho IT orders mariyu FII buying valla <b>{b_s}</b> ki bullish trigger.",
                "https://in.tradingview.com/chart/?symbol=SP:SPX", 0.2, base_score=89, priority_rank=1
            )
    elif spx_chg <= -0.65:
        for v_s in ["TCS", "INFY", "HCLTECH", "WIPRO", "TECHM", "MPHASIS", "LTIM"]:
            _register_signal(
                v_s, "SELL", f"🩸US-Mkt {spx_chg:.1f}% Hit",
                f"US S&P 500 Fall ({spx_chg:+.2f}%) creates selling pressure on US-dependent IT stock {v_s}",
                f"🇺🇸 <b>US Market Fall ({spx_chg:+.2f}%):</b> America market patanam valla Indian IT stock <b>{v_s}</b> pai direct selling pressure.",
                "https://in.tradingview.com/chart/?symbol=SP:SPX", 0.2, base_score=89, priority_rank=1
            )
        for safe_s in ["BEL", "HAL", "NTPC", "POWERGRID", "TRENT"]:
            _register_signal(
                safe_s, "BUY", "🛡️Domestic-Shield BUY",
                f"Global market fall shifts institutional money into domestic safe-haven {safe_s}",
                f"🛡️ <b>Global Fall Safe-Haven:</b> US market padinappudu global impact leni domestic defence/power stock <b>{safe_s}</b> loki smart money shift.",
                "https://in.tradingview.com/chart/?symbol=NSE:NIFTY", 0.2, base_score=86, priority_rank=2
            )

    if dax_chg >= 0.65:
        for b_s in ["TATAMOTORS", "MOTHERSON", "BHARATFORG", "SONACOMS", "APOLLOTYRE", "BALKRISIND"]:
            _register_signal(
                b_s, "BUY", f"🇪🇺Europe-DAX +{dax_chg:.1f}% BUY",
                f"Europe DAX Rally ({dax_chg:+.2f}%) boosts European auto & forging supplier {b_s}",
                f"🇪🇺 <b>Europe DAX Rally ({dax_chg:+.2f}%):</b> Europe market peragadam tho akkada auto/forging supply chese <b>{b_s}</b> ki direct labham.",
                "https://in.tradingview.com/chart/?symbol=XETR:DAX", 0.2, base_score=88, priority_rank=1
            )
    elif dax_chg <= -0.65:
        for v_s in ["TATAMOTORS", "MOTHERSON", "BHARATFORG", "SONACOMS", "TATASTEEL"]:
            _register_signal(
                v_s, "SELL", f"🩸Europe-DAX {dax_chg:.1f}% Hit",
                f"Europe DAX Drop ({dax_chg:+.2f}%) weighs on Europe-exposed stock {v_s}",
                f"🇪🇺 <b>Europe DAX Drop ({dax_chg:+.2f}%):</b> Europe market balaheenata valla Europe exposure unna <b>{v_s}</b> pai selling pressure.",
                "https://in.tradingview.com/chart/?symbol=XETR:DAX", 0.2, base_score=88, priority_rank=1
            )

    if silver_chg >= 1.5:
        for b_s in ["HINDZINC", "VEDL"]:
            _register_signal(
                b_s, "BUY", f"🥈Silver +{silver_chg:.1f}% BUY",
                f"Global Silver Surge ({silver_chg:+.2f}%) directly boosts earnings for silver producer {b_s}",
                f"🥈 <b>Silver Live Surge ({silver_chg:+.2f}%):</b> Vendi dhara perugudala valla India's largest silver producer <b>{b_s}</b> ki direct labham.",
                "https://in.tradingview.com/chart/?symbol=COMEX:SI1!", 0.2, base_score=90, priority_rank=1
            )

    # ---------------------------------------------------------
    # STEP C3: 🕵️ HARSHAD MEHTA ACCUMULATION, TWIN GLITCH & INSTITUTIONAL DUMP
    # ---------------------------------------------------------
    _TWIN_PAIRS = [
        ("PFC", "RECLTD"), ("BALRAMCHIN", "EIDPARRY"), ("HINDALCO", "NATIONALUM"),
        ("MUTHOOTFIN", "MANAPPURAM"), ("CHAMBLFERT", "COROMANDEL"), ("BPCL", "HINDPETRO"),
        ("TATASTEEL", "JSWSTEEL"), ("HAL", "BEL"), ("MTARTECH", "DATAPATTNS"),
        ("DEEPAKNTR", "CLEAN"), ("VOLTAS", "AMBER"), ("POLYCAB", "KEI")
    ]
    for s1, s2 in _TWIN_PAIRS:
        if s1 in stk_lookup and s2 in stk_lookup:
            r1, r2 = stk_lookup[s1], stk_lookup[s2]
            c1, c2 = float(r1.get("Day_C", 0)), float(r2.get("Day_C", 0))
            v1, v2 = float(r1.get("VolX", 1)), float(r2.get("VolX", 1))
            if c1 >= 2.0 and v1 >= 1.4 and (0.55 <= c2 <= 1.5):
                _register_signal(
                    s2, "BUY", f"👯Twin-Lag Glitch (vs {s1})",
                    f"Twin Sister Lag Glitch: {s1} surged +{c1:.2f}% ({v1:.1f}x Vol) while twin stock {s2} is breaking out at {c2:+.2f}%",
                    f"👯 <b>Twin Sister Lag Glitch (#1 Catch-Up BUY):</b> జత స్టాక్ <b>{s1}</b> ఇప్పటికే +{c1:.2f}% పెరిగింది, ఇప్పుడు <b>{s2}</b> ({c2:+.2f}%) లో కూడా బయింగ్ మొదలైంది!",
                    f"https://in.tradingview.com/chart/?symbol=NSE:{s2}", 0.1, base_score=96, priority_rank=0
                )
            elif c2 >= 2.0 and v2 >= 1.4 and (0.55 <= c1 <= 1.5):
                _register_signal(
                    s1, "BUY", f"👯Twin-Lag Glitch (vs {s2})",
                    f"Twin Sister Lag Glitch: {s2} surged +{c2:.2f}% ({v2:.1f}x Vol) while twin stock {s1} is breaking out at {c1:+.2f}%",
                    f"👯 <b>Twin Sister Lag Glitch (#1 Catch-Up BUY):</b> జత స్టాక్ <b>{s2}</b> ఇప్పటికే +{c2:.2f}% పెరిగింది, ఇప్పుడు <b>{s1}</b> ({c1:+.2f}%) లో కూడా బయింగ్ మొదలైంది!",
                    f"https://in.tradingview.com/chart/?symbol=NSE:{s1}", 0.1, base_score=96, priority_rank=0
                )

    for sym_g, row_g in stk_lookup.items():
        vx_g = float(row_g.get("VolX", 0))
        dc_g = float(row_g.get("Day_C", 0))
        ltp_g = float(row_g.get("P", 0))
        pc_g = float(row_g.get("Prev_C", ltp_g))
        prev_c_chg = ((ltp_g - pc_g) / pc_g * 100.0) if pc_g > 0 else dc_g

        ltp_v, vwap_v, _, real_buyer_pct, _, bear_p_g = _get_live_vwap_ema_and_pressure(sym_g)
        real_seller_pct = 100 - real_buyer_pct

        # CASE 1: 🕵️ Harshad Mehta Silent Accumulation (BUY)
        if vx_g >= 2.2 and (0.60 <= dc_g <= 2.2) and (prev_c_chg >= 0.0) and (ltp_v >= vwap_v) and real_buyer_pct >= 62:
            _register_signal(
                sym_g, "BUY", f"🕵️Insider-Stealth ({real_buyer_pct}% Buyers | {vx_g:.1f}x)",
                f"Silent Accumulation: {sym_g} has {real_buyer_pct}% 5m buying volume on {vx_g:.1f}x RVOL (Open Chg: {dc_g:+.2f}%, Net Chg: {prev_c_chg:+.2f}%)",
                f"🕵️ <b>Harshad Mehta Silent Accumulation:</b> 5-నిమిషాల చార్ట్‌లో నిజమైన బయ్యర్ వాల్యూమ్ <b>{real_buyer_pct}%</b> ఉంది (RVOL: {vx_g:.1f}x, నిన్నటి క్లోజ్ నుండి: {prev_c_chg:+.2f}%).",
                f"https://in.tradingview.com/chart/?symbol=NSE:{sym_g}", 0.1, base_score=real_buyer_pct, priority_rank=0
            )

        # CASE 2: 🚨 Active Institutional Selling / Dump Below VWAP (SELL)
        elif (dc_g <= -1.0 or prev_c_chg <= -1.5) and (ltp_v < vwap_v) and vx_g >= 1.2 and (real_seller_pct >= 55 or bear_p_g >= 60):
            _register_signal(
                sym_g, "SELL", f"🚨Inst-Dump ({dc_g:+.1f}% | {real_seller_pct}% Sellers)",
                f"Institutional Selling Pressure: {sym_g} down {dc_g:+.2f}% (Net {prev_c_chg:+.2f}%) below VWAP with {real_seller_pct}% seller volume ({vx_g:.1f}x RVOL)",
                f"🚨 <b>Institutional Selling Pressure (SELL):</b> ఈరోజు ఓపెన్ నుండి <b>{dc_g:+.2f}%</b> పడిపోయి, VWAP కింద <b>{real_seller_pct}%</b> సెల్లింగ్ వాల్యూమ్‌తో ({vx_g:.1f}x RVOL) బలహీనంగా ఉంది.",
                f"https://in.tradingview.com/chart/?symbol=NSE:{sym_g}", 0.1, base_score=max(82, real_seller_pct), priority_rank=1
            )

    # ---------------------------------------------------------
    # STEP C4: 🔥 LIVE NSE OPEN INTEREST (OI SPURTS) + VWAP + VOLUME RADAR
    # ---------------------------------------------------------
    oi_spurts_map = fetch_nse_oi_spurts()
    for oi_sym, oi_info in oi_spurts_map.items():
        if oi_sym not in stk_lookup:
            continue
        pct_oi = float(oi_info.get("pct_oi", 0.0))
        if pct_oi < 20.0:  # కనీసం 20% కంటే ఎక్కువ OI పెరిగి ఉండాలి (60%+ అయితే #1 Mega Priority)
            continue

        s_row_oi = stk_lookup[oi_sym]
        vx_oi = float(s_row_oi.get("VolX", 0.0))
        dc_oi = float(s_row_oi.get("Day_C", 0.0))
        nc_oi = float(s_row_oi.get("C", 0.0))
        cur_oi_v = oi_info.get("cur_oi", 0)
        prev_oi_v = oi_info.get("prev_oi", 0)

        ltp_v, vwap_v, ema10_v, real_buyer_pct, bull_p_oi, bear_p_oi = _get_live_vwap_ema_and_pressure(oi_sym)
        real_seller_pct = 100 - real_buyer_pct

        is_mega_oi = (pct_oi >= 50.0)  # COROMANDEL (+235%), COCHINSHIP (+71%) లాంటివి
        p_rank = 0 if is_mega_oi else 1
        b_score = 98 if pct_oi >= 60.0 else (95 if pct_oi >= 40.0 else 91)

        # 🟢 CASE 1: LONG BUILDUP (High OI Spurt + Price Above VWAP + High Buyer Volume)
        if (ltp_v >= vwap_v) and (dc_oi >= 0.40 or nc_oi >= 0.75) and (vx_oi >= 1.1 or pct_oi >= 50.0) and (real_buyer_pct >= 52 or bull_p_oi >= 55):
            oi_tag = f"🔥OI-Explosion +{pct_oi:.0f}% BUY" if is_mega_oi else f"⚡OI-Buildup +{pct_oi:.0f}% BUY"
            _register_signal(
                oi_sym, "BUY", oi_tag,
                f"NSE OI Spurt Long Buildup: {oi_sym} Open Interest surged +{pct_oi:.1f}% ({prev_oi_v:,} -> {cur_oi_v:,} contracts) above VWAP with {real_buyer_pct}% buyer volume ({vx_oi:.1f}x RVOL)",
                f"🔥 <b>NSE Open Interest (OI) Long Buildup (+{pct_oi:.1f}% OI):</b> ఫ్యూచర్స్ & ఆప్షన్స్‌లో ఓపెన్ ఇంట్రెస్ట్ <b>+{pct_oi:.1f}%</b> ({prev_oi_v:,} నుండి {cur_oi_v:,} కాంట్రాక్టులకు) పెరిగి, VWAP పైన <b>{real_buyer_pct}%</b> బయ్యర్ వాల్యూమ్‌తో ({vx_oi:.1f}x RVOL) భారీ ఇన్‌స్టిట్యూషనల్ బయింగ్ జరుగుతోంది!",
                "https://www.nseindia.com/market-data/oi-spurts", 0.1, base_score=b_score, priority_rank=p_rank
            )

        # 🔴 CASE 2: SHORT BUILDUP (High OI Spurt + Price Below VWAP + High Seller Volume)
        elif (ltp_v < vwap_v) and (dc_oi <= -0.40 or nc_oi <= -0.75) and (vx_oi >= 1.1 or pct_oi >= 50.0) and (real_seller_pct >= 52 or bear_p_oi >= 55):
            oi_tag = f"🩸OI-Short +{pct_oi:.0f}% SELL" if is_mega_oi else f"📉OI-Short +{pct_oi:.0f}% SELL"
            _register_signal(
                oi_sym, "SELL", oi_tag,
                f"NSE OI Spurt Short Buildup: {oi_sym} Open Interest surged +{pct_oi:.1f}% ({prev_oi_v:,} -> {cur_oi_v:,} contracts) below VWAP with {real_seller_pct}% seller volume ({vx_oi:.1f}x RVOL)",
                f"🩸 <b>NSE Open Interest (OI) Short Buildup (+{pct_oi:.1f}% OI):</b> ఓపెన్ ఇంట్రెస్ట్ <b>+{pct_oi:.1f}%</b> పెరిగి, స్టాక్ VWAP కింద <b>{real_seller_pct}%</b> సెల్లింగ్ వాల్యూమ్‌తో ({vx_oi:.1f}x RVOL) బలమైన షార్ట్ బిల్డప్ (Short Buildup) లో ఉంది!",
                "https://www.nseindia.com/market-data/oi-spurts", 0.1, base_score=b_score, priority_rank=p_rank
            )

    # ---------------------------------------------------------
    # STEP D: POINT 6 — ZERO-LAG PRE-GUESSING (Insider Panic Detector)
    # ---------------------------------------------------------
    for sym, s_row in stk_lookup.items():
        ft = s_row["Fetch_T"]
        vol_x = float(s_row.get("VolX", 0.0))
        day_c = float(s_row.get("Day_C", 0.0))
        ltp_v, vwap_v, _, _, _, _ = _get_live_vwap_ema_and_pressure(sym)

        df_5m = processed_charts.get(ft, pd.DataFrame())
        sudden_5m_dump = False
        if not df_5m.empty and len(df_5m) >= 6 and "Volume" in df_5m.columns:
            v_avg = float(df_5m["Volume"].iloc[-20:-2].mean()) if len(df_5m) >= 20 else float(df_5m["Volume"].mean())
            v_last2 = float(df_5m["Volume"].iloc[-2:].max())
            p_drop_15m = ((float(df_5m["Close"].iloc[-1]) - float(df_5m["Open"].iloc[-3])) / max(float(df_5m["Open"].iloc[-3]), 1.0)) * 100.0
            if v_avg > 0 and (v_last2 >= v_avg * panic_vol_thresh) and p_drop_15m <= -1.2 and ltp_v < vwap_v:
                sudden_5m_dump = True

        is_insider_panic = ((vol_x >= panic_vol_thresh and day_c <= panic_drop_thresh and ltp_v < vwap_v) or sudden_5m_dump) and (ft not in stk_news_map)
        if is_insider_panic and sym not in domino_signals:
            _register_signal(
                sym, "SELL", "🚨Hidden-Trouble (Vol Dump)",
                f"Zero-Lag Pre-Guess: {sym} crashing ({day_c:+.2f}%) on {vol_x:.1f}x Volume below VWAP without public news",
                f"🚨 <b>Zero-Lag Insider Panic Detector:</b> మీడియాలో వార్త రాకముందే <b>{sym}</b> లో <b>{vol_x:.1f}x</b> వాల్యూమ్‌తో సడెన్ క్రాష్ ({day_c:+.2f}%) కనిపిస్తోంది!",
                f"https://www.google.com/search?q={sym}+share+news&tbm=nws",
                0.1, base_score=95, priority_rank=0
            )
            for comp_sym in COMPETITOR_SYMPATHY_MAP.get(sym, []):
                if comp_sym in stk_lookup:
                    _register_signal(
                        comp_sym, "BUY", f"⚡Pre-Guess Winner (vs {sym})",
                        f"Pre-Guess Sympathy Buy: Rival {sym} showing {vol_x:.1f}x volume panic dump while {comp_sym} holds strong above VWAP",
                        f"⚡ <b>Zero-Lag Sympathy Switch:</b> ప్రత్యర్థి స్టాక్ ({sym}) లో సడెన్ వాల్యూమ్ క్రాష్ జరుగుతుండగా, <b>{comp_sym}</b> VWAP పైన స్ట్రాంగ్‌గా పెరుగుతోంది!",
                        f"https://www.google.com/search?q={comp_sym}+share+news&tbm=nws",
                        0.1, base_score=93, priority_rank=1
                    )

    if not domino_signals:
        return pd.DataFrame(), []

    dom_fts = [
        stk_lookup[s]["Fetch_T"] for s in domino_signals
        if stk_lookup[s]["Fetch_T"] not in processed_charts or processed_charts[stk_lookup[s]["Fetch_T"]].empty
    ]
    if dom_fts:
        extra_5m = fetch_cached_5m_data(dom_fts)
        if not extra_5m.empty:
            for m_ft in dom_fts:
                try:
                    raw_m = extra_5m[m_ft] if isinstance(extra_5m.columns, pd.MultiIndex) else extra_5m
                    processed_charts[m_ft] = _fix_ist_df(process_5m_data(raw_m))
                except Exception:
                    pass

    out_rows = []
    feed_records = []

    # ✅ SEPARATE TOP 20 BUY & TOP 20 SELL QUEUES (So BUY signals never crowd out SELL signals!)
    buy_sigs = sorted(
        [s for s in domino_signals.values() if s["side"] == "BUY"],
        key=lambda x: (x["priority_rank"], -x["score"], x["age_h"])
    )[:20]
    sell_sigs = sorted(
        [s for s in domino_signals.values() if s["side"] == "SELL"],
        key=lambda x: (x["priority_rank"], -x["score"], x["age_h"])
    )[:20]
    sorted_sigs = buy_sigs + sell_sigs

    _dom_tr_map = _translate_batch_to_telugu([s["reason_en"] for s in sorted_sigs])

    for sig in sorted_sigs:
        sym = sig["sym"]
        s_row = stk_lookup[sym].copy()
        s_row["T"] = sym
        ft = s_row["Fetch_T"]
        ltp = float(s_row["P"])
        day_c = float(s_row.get("Day_C", 0.0))
        vol_x = float(s_row.get("VolX", 1.0))
        atr_val = float(s_row.get("ATR", ltp * 0.02))
        is_buy = (sig["side"] == "BUY")

        sl_v = round((ltp - 1.5 * atr_val) if is_buy else (ltp + 1.5 * atr_val), 2)
        t1_v = round((ltp + 1.5 * atr_val) if is_buy else (ltp - 1.5 * atr_val), 2)
        t2_v = round((ltp + 3.0 * atr_val) if is_buy else (ltp - 3.0 * atr_val), 2)

        te_hl = _dom_tr_map.get(sig["reason_en"], sig["reason_en"])

        s_row["Strategy_Icon"] = f"🟢 {sig['tag']}" if is_buy else f"🔴 {sig['tag']}"
        s_row["AI_Prob"] = sig["score"]
        s_row["S"] = 40 if sig["priority_rank"] == 0 else (38 if sig["priority_rank"] == 1 else max(int(s_row.get("S", 12)), int(sig["score"] // 3)))
        s_row["SL"], s_row["T1"], s_row["T2"] = sl_v, t1_v, t2_v
        s_row["AlphaTag"] = f"{sig['tag']} ({sig['age_h']:.1f}h)"
        s_row["News_Headline"] = f"{te_hl} || {sig['te_rule']}"
        s_row["News_Cat"] = sig["tag"]
        s_row["News_Age"] = f"{sig['age_h']:.1f}గం. క్రితం"
        s_row["News_Link"] = sig["link"]
        out_rows.append(s_row)

        df_5m = processed_charts.get(ft, pd.DataFrame())
        inline_chart = _build_inline_mini_chart_html(sym, s_row, df_5m, sig["tag"])
        sw_sl = round((ltp - 2.8 * atr_val) if is_buy else (ltp + 2.8 * atr_val), 2)
        sw_t1 = round((ltp + 5.5 * atr_val) if is_buy else (ltp - 5.5 * atr_val), 2)
        sw_t2 = round((ltp + 9.0 * atr_val) if is_buy else (ltp - 9.0 * atr_val), 2)
        mkt_te = (
            f"⚡ Intraday: LTP ₹{ltp:.2f} ({day_c:+.2f}%) | Vol: {vol_x:.1f}x | 🛑 SL: ₹{sl_v:.2f} | 🎯 T1: ₹{t1_v:.2f} | 🎯 T2: ₹{t2_v:.2f}   ||   "
            f"🌊 Swing (1-4 Wks): 🛑 Swing SL: ₹{sw_sl:.2f} | 🎯 Swing T1: ₹{sw_t1:.2f} | 🎯 T2: ₹{sw_t2:.2f}"
        )

        feed_records.append({
            "Stock": sym,
            "Inline_Chart": inline_chart,
            "Signal": "🟢 BUY" if is_buy else "🔴 SELL",
            "Catalyst": sig["tag"],
            "Is_Imp": sig["priority_rank"] <= 1,
            "LTP": ltp,
            "Day%": day_c,
            "VolX": vol_x,
            "Score": sig["score"],
            "Age_H": sig["age_h"],
            "Age": f"{sig['age_h']:.1f}గం. క్రితం",
            "Headline_TE": te_hl,
            "Details_TE": _re.sub(r"<[^>]+>", "", sig["te_rule"]),
            "QRes_HTML": "",
            "Mkt_TE": mkt_te,
            "Headline_EN": sig["reason_en"],
            "Link": sig["link"],
        })

    return pd.DataFrame(out_rows), feed_records

# Professional News Tables + Default Open Mini-Chart CSS
st.markdown(
    """
<style>
.pro-news-wrap {
    background: #0d1117;
    border: 1px solid #262c36;
    border-radius: 10px;
    overflow: hidden;
    margin-bottom: 18px;
    box-shadow: 0 6px 20px rgba(0, 0, 0, 0.45);
    font-family: 'Inter', 'Noto Sans Telugu', 'Segoe UI', Roboto, sans-serif;
}
.pro-news-hdr {
    padding: 10px 16px;
    font-size: 14.5px;
    font-weight: 700;
    color: #ffffff;
    display: flex;
    justify-content: space-between;
    align-items: center;
    border-bottom: 1px solid #262c36;
    letter-spacing: 0.2px;
}
.pro-news-table {
    width: 100%;
    border-collapse: collapse;
    table-layout: fixed;
    background: #0d1117;
    color: #e6edf3;
    font-family: 'Inter', 'Noto Sans Telugu', 'Segoe UI', Roboto, sans-serif;
}
.pro-news-table th {
    background: #161b22;
    color: #8b949e;
    font-size: 11.5px;
    font-weight: 700;
    text-transform: uppercase;
    padding: 9px 12px;
    border-bottom: 1px solid #262c36;
    text-align: left;
    letter-spacing: 0.4px;
}
.pro-news-table td {
    padding: 12px 12px;
    border-bottom: 1px solid #21262d;
    vertical-align: middle;
    white-space: normal !important;
    overflow: visible !important;
    text-overflow: clip !important;
    line-height: 1.55;
}
.pro-news-table tr:hover td {
    background: rgba(56, 139, 253, 0.05);
}
.mc-inline-card {
    width: 100%;
    background: #0b0e14;
    border: 1.5px solid #30363d;
    border-radius: 8px;
    padding: 7px 8px;
    box-sizing: border-box;
    box-shadow: 0 4px 14px rgba(0, 0, 0, 0.65);
    transition: border-color 0.2s;
}
.mc-inline-card:hover {
    border-color: #38bdf8;
}
.mc-inline-top {
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    margin-bottom: 4px;
    padding-bottom: 4px;
    border-bottom: 1px solid #161b22;
}
.mc-grid-btn {
    background: #161b22;
    border: 1px solid #30363d;
    color: #38bdf8 !important;
    font-size: 10.5px;
    font-weight: 700;
    padding: 2px 7px;
    border-radius: 4px;
    text-decoration: none !important;
    font-family: monospace;
    white-space: nowrap;
}
.mc-grid-btn:hover {
    background: #1f6feb;
    color: #ffffff !important;
    border-color: #58a6ff;
}
.pro-matter-box {
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    min-height: 210px;
    background: rgba(22, 27, 34, 0.45);
    border: 1px solid #21262d;
    border-radius: 8px;
    padding: 10px 14px;
    box-sizing: border-box;
}
.pro-meta-strip {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
    padding-bottom: 8px;
    margin-bottom: 8px;
    border-bottom: 1px dashed #262c36;
}
.pro-meta-chip {
    background: #161b22;
    border: 1px solid #30363d;
    padding: 2px 8px;
    border-radius: 5px;
    font-size: 12px;
    font-weight: 700;
    color: #e6edf3;
}
.pro-pill-imp {
    display: inline-block;
    background: linear-gradient(90deg, #b91c1c 0%, #d97706 100%);
    border: 1px solid #ffd700;
    color: #ffffff;
    font-weight: 800;
    font-size: 11px;
    padding: 2px 9px;
    border-radius: 20px;
    box-shadow: 0 0 8px rgba(255, 215, 0, 0.4);
}
.pro-pill-buy {
    display: inline-block;
    background: rgba(46, 160, 67, 0.18);
    border: 1px solid #2ea043;
    color: #3fb950;
    font-weight: 700;
    font-size: 11.5px;
    padding: 2px 9px;
    border-radius: 20px;
}
.pro-pill-sell {
    display: inline-block;
    background: rgba(248, 81, 73, 0.18);
    border: 1px solid #f85149;
    color: #ff7b72;
    font-weight: 700;
    font-size: 11.5px;
    padding: 2px 9px;
    border-radius: 20px;
}
.pro-pill-neut {
    display: inline-block;
    background: rgba(210, 153, 34, 0.16);
    border: 1px solid #d29922;
    color: #e3b341;
    font-weight: 700;
    font-size: 11.5px;
    padding: 2px 9px;
    border-radius: 20px;
}
.pro-cat-tag {
    display: inline-block;
    background: #21262d;
    color: #ffd700;
    font-size: 11px;
    font-weight: 600;
    padding: 2px 7px;
    border-radius: 4px;
}
.pro-time-badge {
    background: rgba(56, 189, 248, 0.12);
    border: 1px solid #38bdf8;
    color: #79c0ff;
    font-size: 11.5px;
    font-weight: 700;
    padding: 2px 8px;
    border-radius: 12px;
    margin-left: auto;
}
.pro-news-hl {
    font-size: 15px;
    font-weight: 700;
    color: #f0f6fc;
    margin-bottom: 6px;
    line-height: 1.45;
}
.pro-news-dtl {
    font-size: 13px;
    color: #c9d1d9;
    line-height: 1.6;
    margin-top: 5px;
    background: rgba(13, 17, 23, 0.85);
    border-left: 3px solid #38bdf8;
    padding: 8px 12px;
    border-radius: 0 6px 6px 0;
}
.pro-qres-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(155px, 1fr));
    gap: 6px;
    margin-top: 6px;
    margin-bottom: 6px;
    background: #0b0e14;
    border: 1px solid #30363d;
    border-radius: 6px;
    padding: 7px 10px;
}
.pro-qres-cell {
    font-size: 12px;
    color: #c9d1d9;
    line-height: 1.4;
}
.pro-news-mkt {
    font-size: 12.5px;
    color: #79c0ff;
    margin-top: 6px;
    font-weight: 600;
    background: rgba(56, 189, 248, 0.07);
    border-left: 3px solid #eab308;
    padding: 6px 10px;
    border-radius: 0 5px 5px 0;
}
.pro-stk-badge {
    display: inline-block;
    background: #1f2937;
    border: 1px solid #374151;
    color: #58a6ff !important;
    font-weight: 800;
    font-size: 12.5px;
    padding: 3px 8px;
    border-radius: 6px;
    text-decoration: none !important;
    font-family: 'Consolas', monospace;
}
</style>
""",
    unsafe_allow_html=True,
)

_BULL_CATALYSTS = [
    (
        "📰Order-Win",
        [
            "order", "bagged", "contract", "letter of award", "loa",
            "lowest bidder", "l1 bidder", "tender", "deal win", "work order",
            "secures order", "wins order", "mega order", "project win",
        ],
    ),
    (
        "📊Q-Results (Beat)",
        [
            "net profit rises", "profit jumps", "profit surges", "profit up",
            "profit grows", "profit doubles", "pat rises", "pat jumps",
            "ebitda rises", "ebitda jumps", "revenue grows", "revenue rises",
            "margin expands", "beats estimates", "beats street", "strong q1",
            "strong q2", "strong q3", "strong q4", "turnaround", "posts profit",
            "q1 results", "q2 results", "q3 results", "q4 results",
        ],
    ),
    (
        "🚀Broker-Upgrade",
        [
            "buy", "upgrades to buy", "initiates coverage", "overweight", "outperform",
            "raises target", "target price", "hikes target", "top pick",
            "conviction buy", "bullish",
        ],
    ),
    (
        "✅Regulatory-Nod",
        [
            "usfda", "approval", "final approval", "tentative approval", "eir",
            "zero observations", "clean chit", "patent", "dcgi", "nod",
            "clearance", "license", "pli", "subsidy",
        ],
    ),
    (
        "🏭Expansion/M&A",
        [
            "acquisition", "acquires", "joint venture", "mou", "partner",
            "commissioning", "commercial production", "capacity", "launch",
            "new plant", "demerger", "tie-up",
        ],
    ),
    (
        "💰Corp-Action",
        [
            "dividend", "buyback", "bonus", "stock split", "qip",
            "preferential", "rights issue", "fundraise", "record date",
        ],
    ),
    (
        "🤝Institutional-Buy",
        [
            "block deal", "bulk deal", "stake buy", "promoter buys",
            "promoter increases", "fii", "mutual fund buys", "stake",
        ],
    ),
]

_BEAR_CATALYSTS = [
    (
        "📉Q-Results (Miss)",
        [
            "profit falls", "profit drops", "profit declines", "profit plunges",
            "profit slumps", "pat falls", "pat drops", "net loss", "loss widens",
            "misses estimates", "misses street", "weak results", "margin shrinks",
            "margin contracts", "ebitda falls", "revenue falls", "disappointing",
            "q2 loss", "q1 loss", "q3 loss", "q4 loss", "falls %", "slumps",
        ],
    ),
    (
        "🩸Broker-Downgrade",
        [
            "downgrade", "sell call", "underperform", "underweight",
            "cuts target", "target cut", "slashes target", "reduce",
        ],
    ),
    (
        "⚠️Regulatory/Tax",
        [
            "sebi", "penalty", "show cause", "tax demand", "notice",
            "gst", "ed raid", "it raid", "cbi", "probe", "fraud",
            "default", "insolvency", "nclt", "ban",
        ],
    ),
    (
        "🏥USFDA-Alert",
        [
            "form 483", "observations", "warning letter", "import alert",
            "oai status", "recall",
        ],
    ),
    (
        "🚪Stake-Sale/Exit",
        [
            "resigns", "steps down", "auditor resigns", "stake sale",
            "offloads", "sells stake", "promoter sells", "pledge", "ofs",
        ],
    ),
]

_MACRO_BULL_KW = [
    "rate cut", "fii buying", "fii inflow", "gdp grows", "inflation cools",
    "inflation eases", "gst collection rises", "record high", "rbi liquidity",
    "us fed cut", "tariff relief", "trade deal", "crude falls", "crude drops",
    "stimulus", "manufacturing pmi rises", "upgrades india",
]
_MACRO_BEAR_KW = [
    "rate hike", "fii selling", "fii outflow", "inflation rises", "inflation spikes",
    "gdp slows", "crude surges", "crude jumps", "war", "geopolitical", "tariff",
    "sanctions", "recession", "yield spikes", "rupee hits record low", "rupee falls",
    "sebi tightens", "stt hike", "tax hike", "dow plunges", "nasdaq falls",
]
_MACRO_CORE_KW = [
    "rbi", "sebi", "fii", "dii", "inflation", "cpi", "wpi", "gdp", "gst",
    "fiscal deficit", "repo rate", "mpc", "fed ", "federal reserve", "powell",
    "wall street", "nasdaq", "dow jones", "s&p 500", "brent crude", "opec",
    "us treasury", "bond yield", "dollar index", "rupee", "tariff", "exports",
    "imports", "pmi", "iip", "sensex", "nifty",
]

_COMPANY_TO_NSE = {
    "pidilite": "PIDILITIND", "reliance": "RELIANCE", "tcs": "TCS",
    "tata consultancy": "TCS", "infosys": "INFY", "hdfc bank": "HDFCBANK",
    "icici bank": "ICICIBANK", "state bank": "SBIN", "sbi ": "SBIN",
    "bharti airtel": "BHARTIARTL", "airtel": "BHARTIARTL", "larsen": "LT",
    "l&t": "LT", "itc ": "ITC", "hindustan unilever": "HINDUNILVR",
    "hul": "HINDUNILVR", "bajaj finance": "BAJFINANCE", "axis bank": "AXISBANK",
    "kotak mahindra": "KOTAKBANK", "maruti": "MARUTI", "mahindra & mahindra": "M&M",
    "m&m": "M&M", "sun pharma": "SUNPHARMA", "ultratech": "ULTRACEMCO",
    "titan": "TITAN", "ntpc": "NTPC", "tata motors": "TATAMOTORS",
    "tata steel": "TATASTEEL", "power grid": "POWERGRID", "adani enterprises": "ADANIENT",
    "adani ports": "ADANIPORTS", "coal india": "COALINDIA", "asian paints": "ASIANPAINT",
    "hcl tech": "HCLTECH", "wipro": "WIPRO", "bajaj auto": "BAJAJ-AUTO",
    "ongc": "ONGC", "jsw steel": "JSWSTEEL", "hindalco": "HINDALCO",
    "grasim": "GRASIM", "tech mahindra": "TECHM", "cipla": "CIPLA",
    "dr reddy": "DRREDDY", "eicher": "EICHERMOT", "nestle": "NESTLEIND",
    "britannia": "BRITANNIA", "apollo hosp": "APOLLOHOSP", "divi's": "DIVISLAB",
    "divis": "DIVISLAB", "hero motocorp": "HEROMOTOCO", "indusind": "INDUSINDBK",
    "bharat electronics": "BEL", "trent": "TRENT", "shriram finance": "SHRIRAMFIN",
    "vedanta": "VEDL", "hindustan aeronautics": "HAL", "hal ": "HAL",
    "dlf": "DLF", "siemens": "SIEMENS", "polycab": "POLYCAB", "dixon": "DIXON",
    "zomato": "ETERNAL", "eternal": "ETERNAL", "paytm": "PAYTM",
    "suzlon": "SUZLON", "rvnl": "RVNL", "ireda": "IREDA", "mazagon": "MAZDOCK",
    "bhel": "BHEL", "punjab national": "PNB", "bank of baroda": "BANKBARODA",
    "canara bank": "CANBK", "lupin": "LUPIN", "aurobindo": "AUROPHARMA",
    "torrent pharma": "TORNTPHARM", "zydus": "ZYDUSLIFE", "biocon": "BIOCON",
    "gail": "GAIL", "indian oil": "IOC", "bpcl": "BPCL", "hpcl": "HINDPETRO",
    "mrf": "MRF", "ashok leyland": "ASHOKLEY", "tvs motor": "TVSMOTOR",
    "cholamandalam": "CHOLAFIN", "muthoot": "MUTHOOTFIN", "manappuram": "MANAPPURAM",
    "srf ": "SRF", "pi industries": "PIIND", "deepak nitrite": "DEEPAKNTR",
    "aarti ind": "AARTIIND", "astral": "ASTRAL", "supreme ind": "SUPREMEIND",
    "cummins": "CUMMINSIND", "abb ": "ABB", "abb india": "ABB",
    "bharat forge": "BHARATFORG", "coforge": "COFORGE", "persistent": "PERSISTENT",
    "mphasis": "MPHASIS", "ltimindtree": "LTIM", "l&t tech": "LTTS",
    "naukri": "NAUKRI", "info edge": "NAUKRI", "jubilant food": "JUBLFOOD",
    "indian hotels": "INDHOTEL", "indigo": "INDIGO", "interglobe": "INDIGO",
    "irctc": "IRCTC", "irfc": "IRFC", "rec ltd": "RECLTD", "pfc": "PFC",
    "hudco": "HUDCO", "nhpc": "NHPC", "sjvn": "SJVN", "cg power": "CGPOWER",
    "kpit": "KPITTECH", "tata elxsi": "TATAELXSI", "kalyan jewellers": "KALYANKJIL",
    "fortis": "FORTIS", "max health": "MAXHEALTH", "oberoi realty": "OBEROIRLTY",
    "godrej prop": "GODREJPROP", "prestige estates": "PRESTIGE", "lodha": "LODHA",
    "macrotech": "LODHA", "phoenix mills": "PHOENIXLTD", "yes bank": "YESBANK",
    "idfc first": "IDFCFIRSTB", "federal bank": "FEDERALBNK", "bandhan bank": "BANDHANBNK",
    "rbl bank": "RBLBANK", "au small": "AUBANK", "bse ": "BSE", "mcx": "MCX",
    "cdsl": "CDSL", "angel one": "ANGELONE", "cams": "CAMS", "ambuja": "AMBUJACEM",
    "acc ": "ACC", "shree cement": "SHREECEM", "dalmia": "DALBHARAT",
    "tata power": "TATAPOWER", "tata consumer": "TATACONSUM", "tata chem": "TATACHEM",
    "tata comm": "TATACOMM", "dabur": "DABUR", "marico": "MARICO",
    "godrej consumer": "GODREJCP", "colgate": "COLPAL", "united breweries": "UBL",
    "havells": "HAVELLS", "voltas": "VOLTAS", "crompton": "CROMPTON",
    "bata": "BATAINDIA", "page ind": "PAGEIND", "zee ": "ZEEL",
    "sun tv": "SUNTV", "pvr inox": "PVRINOX", "delhivery": "DELHIVERY",
    "rolex rings": "ROLEXRINGS", "industower": "INDUSTOWER", "indus towers": "INDUSTOWER",
    "birlasoft": "BSOFT", "karnataka bank": "KTKBANK", "eclerx": "ECLERX",
    "syrma": "SYRMA", "mas financial": "MASFIN", "dodla": "DODLA",
    "vaibhav global": "VAIBHAVGBL", "heg ": "HEG", "nocil": "NOCIL",
    # 🔥 DOMINO MATRIX COMPANY NAME MAPPINGS (Add inside _COMPANY_TO_NSE)
    "mtar": "MTARTECH", "data patterns": "DATAPATTNS", "zen tech": "ZENTEC",
    "bharat dynamics": "BDL", "bdl ": "BDL", "beml": "BEML", "midhani": "MIDHANI",
    "mishra dhatu": "MIDHANI", "ramkrishna forg": "RKFORGE", "rk forge": "RKFORGE",
    "clean science": "CLEAN", "vinati": "VINATIORGA", "fine organic": "FINEORG",
    "navin fluor": "NAVINFLUOR", "hindustan copper": "HINDCOPPER", "hind copper": "HINDCOPPER",
    "hindustan zinc": "HINDZINC", "hind zinc": "HINDZINC", "nmdc": "NMDC",
    "kei ind": "KEI", "amber ent": "AMBER", "symphony": "SYMPHONY", "iex ": "IEX",
    "indian energy ex": "IEX", "krbl": "KRBL", "india gate": "KRBL",
    "balrampur": "BALRAMCHIN", "eid parry": "EIDPARRY", "bannari": "BANARISUG",
    "ccl prod": "CCL", "gujarat ambuja": "GAEL", "coromandel": "COROMANDEL",
    "chambal": "CHAMBLFERT", "dhanuka": "DHANUKA", "rallis": "RALLIS",
    "concor": "CONCOR", "container corp": "CONCOR", "allcargo": "ALLCARGO",
    "seamec": "SEAMEC", "lal path": "LALPATHLAB", "metropolis": "METROPOLIS",
    "vijaya diag": "VIJAYA", "granules": "GRANULES", "epigral": "EPIGRAL",
    "meghmani": "EPIGRAL", "gujarat alkali": "GUJALKALI", "gnfc": "GNFC",
    "tejas net": "TEJASNET", "newgen": "NEWGEN", "thermax": "THERMAX",
    "triveni turbine": "TRITURBINE", "syrma": "SYRMA",
}


def _detect_5m_cvd_flips(df_5m):
    """5m డేటాలో Bull/Bear CVD Flip (Reversal) + Same-Direction CVD Multiplier (2x-3x Surge) ఇండెక్స్‌లను ఇస్తుంది"""
    bull_flips, bear_flips = [], []
    if df_5m is None or df_5m.empty or len(df_5m) < 2:
        return bull_flips, bear_flips

    running_cvd = 0.0
    prev_cvd = 0.0
    prev_delta = 0.0
    prev_day = None
    prev_vwap_state = None
    last_bull_idx = -10
    last_bear_idx = -10
    abs_deltas = []

    for idx_i, (dt_idx, r) in enumerate(df_5m.iterrows()):
        o = round(float(r.get('Open', 0) or 0), 2)
        h = round(float(r.get('High', 0) or 0), 2)
        l = round(float(r.get('Low', 0) or 0), 2)
        c = round(float(r.get('Close', 0) or 0), 2)
        v = float(r.get('Volume', 0) or 0)
        vwap_v = float(r.get('VWAP', c) or c)

        cur_day = pd.Timestamp(dt_idx).date()
        is_above_vwap = bool(c >= vwap_v)
        is_reset = (prev_day != cur_day) or (prev_vwap_state != is_above_vwap)

        if is_reset:
            running_cvd = 0.0
            prev_day = cur_day
            prev_vwap_state = is_above_vwap

        rng_hl = max(h - l, 0.001)
        body_loc = (c - o) / rng_hl
        wick_loc = ((c - l) - (h - c)) / rng_hl
        clv_ratio = max(0.05, min(0.95, 0.50 + 0.50 * (0.60 * body_loc + 0.40 * wick_loc)))
        buy_v = round(v * clv_ratio)
        sell_v = round(v - buy_v)
        delta_v = buy_v - sell_v

        avg_abs_delta = float(np.mean(abs_deltas[-10:])) if len(abs_deltas) >= 3 else max(abs(delta_v), 1.0)
        abs_deltas.append(abs(delta_v))

        prev_cvd = running_cvd
        running_cvd += delta_v
        cvd_up = bool(running_cvd >= 0)

        if idx_i > 0:
            # 1. Reversal Flip (-ve to +ve OR +ve to -ve)
            is_green_flip = (not is_reset and prev_cvd < 0 and running_cvd > 0) or (prev_delta < 0 and delta_v > 0 and running_cvd > 0 and c > o and prev_cvd <= 0)
            is_red_flip = (not is_reset and prev_cvd > 0 and running_cvd < 0) or (prev_delta > 0 and delta_v < 0 and running_cvd < 0 and c < o and prev_cvd >= 0)

            # 2. Same-Direction CVD Multiplier / Surge (VWAP పైన/కింద ఉన్నప్పుడు CVD సడెన్‌గా 1.6x+ పెరగడం)
            is_bull_surge = (
                not is_reset and is_above_vwap and c > o
                and prev_cvd > 0 and running_cvd >= (prev_cvd * 1.65)
                and delta_v >= (avg_abs_delta * 2.2)
            )
            is_bear_surge = (
                not is_reset and (not is_above_vwap) and c < o
                and prev_cvd < 0 and abs(running_cvd) >= (abs(prev_cvd) * 1.65)
                and abs(delta_v) >= (avg_abs_delta * 2.2)
            )

            if (is_green_flip or is_bull_surge) and cvd_up and (idx_i - last_bull_idx) >= 3:
                bull_flips.append(idx_i)
                last_bull_idx = idx_i
            elif (is_red_flip or is_bear_surge) and (not cvd_up) and (idx_i - last_bear_idx) >= 3:
                bear_flips.append(idx_i)
                last_bear_idx = idx_i

        prev_delta = delta_v

    return bull_flips, bear_flips

def _build_inline_mini_chart_html(
    stk_sym, stock_row=None, df_5m=None, cat_label=""
):
    """Renders the 5m Mini-Chart (Candles + VWAP V: + EMA10 E: + CVD Flip Emojis + Vol) ALWAYS OPEN inline inside the table cell!"""
    clean_sym = str(stk_sym).replace(".NS", "").strip()
    ft = f"{clean_sym}.NS"

    if df_5m is None or df_5m.empty:
        store_5m = _SS.get("5m_store", {})
        if ft in store_5m and not store_5m[ft].empty:
            df_5m = process_5m_data(store_5m[ft])

    if df_5m is None or df_5m.empty or "Close" not in df_5m.columns:
        return (
            "<div class='mc-inline-card'"
            " style='min-height:190px;display:flex;flex-direction:column;justify-content:center;align-items:center;'>"
            f"<a class='pro-stk-badge' href='?grid_sym={ft}'"
            f" target='_self'>{clean_sym} 📌 Grid Chart</a><span"
            " style='color:#8b949e;font-size:11px;margin-top:6px;'>5m Intraday"
            " Chart</span></div>"
        )

    d = df_5m.dropna(subset=["Open", "High", "Low", "Close"]).copy()
    if d.empty:
        return (
            f"<a class='pro-stk-badge' href='?grid_sym={ft}'"
            f" target='_self'>{clean_sym} 📊</a>"
        )

    sess_id = (d.index.to_series().diff() > pd.Timedelta(minutes=120)).cumsum()
    d = d[sess_id == sess_id.iloc[-1]].tail(75).copy()
    if d.empty:
        return (
            f"<a class='pro-stk-badge' href='?grid_sym={ft}'"
            f" target='_self'>{clean_sym} 📊</a>"
        )

    ltp = (
        float(stock_row["P"])
        if (stock_row is not None and "P" in stock_row)
        else float(d["Close"].iloc[-1])
    )
    day_c = (
        float(stock_row["Day_C"])
        if (stock_row is not None and "Day_C" in stock_row)
        else ((ltp / float(d["Open"].iloc[0]) - 1.0) * 100.0)
    )
    day_h = (
        float(stock_row["H"])
        if (stock_row is not None and "H" in stock_row)
        else float(d["High"].max())
    )
    day_l = (
        float(stock_row["L"])
        if (stock_row is not None and "L" in stock_row)
        else float(d["Low"].min())
    )

    last_i = d.index[-1]
    d.at[last_i, "Close"] = ltp
    if ltp > float(d.at[last_i, "High"]):
        d.at[last_i, "High"] = ltp
    if ltp < float(d.at[last_i, "Low"]) or float(d.at[last_i, "Low"]) <= 0:
        d.at[last_i, "Low"] = ltp

    if "VWAP" not in d.columns:
        tp = (d["High"] + d["Low"] + d["Close"]) / 3.0
        d["VWAP"] = tp.expanding().mean()
    if "EMA_10" not in d.columns:
        d["EMA_10"] = d["Close"].ewm(span=10, adjust=False).mean()

    y_min = min(
        float(d["Low"].min()), float(d["VWAP"].min()), float(d["EMA_10"].min())
    )
    y_max = max(
        float(d["High"].max()), float(d["VWAP"].max()), float(d["EMA_10"].max())
    )
    y_rng = max(y_max - y_min, ltp * 0.002)
    y_low = y_min - y_rng * 0.14
    y_high = y_max + y_rng * 0.14

    W, H_svg = 345, 165
    p_top, p_bot = 6, 126
    v_top, v_bot = 130, 152
    n_bars = len(d)
    step_x = (W - 44) / max(n_bars, 1)
    bar_w = max(2.0, min(5.5, step_x * 0.68))

    def py(val):
        return round(
            p_bot - ((float(val) - y_low) / (y_high - y_low)) * (p_bot - p_top), 1
        )

    vol_s = (
        d["Volume"].fillna(0.0)
        if "Volume" in d.columns
        else pd.Series(0.0, index=d.index)
    )
    vol_max = max(float(vol_s.max()), 1.0)
    vol_sma = vol_s.rolling(20, min_periods=1).mean()

    bull_flips_svg, bear_flips_svg = _detect_5m_cvd_flips(d)
    bull_flip_set, bear_flip_set = set(bull_flips_svg), set(bear_flips_svg)

    svg_elems = []
    vwap_pts, ema_pts = [], []

    for idx in range(n_bars):
        cx = round(6 + idx * step_x + step_x * 0.5, 1)
        o_v = float(d["Open"].iloc[idx])
        h_v = float(d["High"].iloc[idx])
        l_v = float(d["Low"].iloc[idx])
        c_v = float(d["Close"].iloc[idx])
        vw_v = float(d["VWAP"].iloc[idx])
        em_v = float(d["EMA_10"].iloc[idx])
        vl_v = float(vol_s.iloc[idx])
        vsma_v = float(vol_sma.iloc[idx])

        is_bull = c_v >= o_v
        is_hv = vl_v > (vsma_v * 1.618) and vsma_v > 0
        if is_hv and is_bull and c_v > vw_v and c_v > em_v:
            c_col = "#00FF00"
        elif is_hv and (not is_bull) and c_v < vw_v and c_v < em_v:
            c_col = "#FF0000"
        else:
            c_col = "#2ea043" if is_bull else "#da3633"

        yh, yl = py(h_v), py(l_v)
        yo, yc = py(o_v), py(c_v)
        b_top = min(yo, yc)
        b_h = max(1.5, abs(yc - yo))

        svg_elems.append(
            f"<line x1='{cx}' y1='{yh}' x2='{cx}' y2='{yl}' stroke='{c_col}'"
            " stroke-width='1.1'/>"
        )
        svg_elems.append(
            f"<rect x='{round(cx - bar_w/2, 1)}' y='{b_top}'"
            f" width='{round(bar_w, 1)}' height='{b_h}' fill='{c_col}'/>"
        )

        # 🎯 Mini-Chart CVD Flip Arrows (▲ Candle కింద / 🔻 Candle పైన)
        if idx in bull_flip_set:
            svg_elems.append(
                f"<text x='{cx}' y='{min(p_bot + 3, yl + 10)}' fill='#00e676' font-size='9.5' text-anchor='middle'>▲</text>"
            )
        elif idx in bear_flip_set:
            svg_elems.append(
                f"<text x='{cx}' y='{max(p_top + 7, yh - 3)}' font-size='8.5' text-anchor='middle'>🔻</text>"
            )

        if vl_v > 0:
            vh = max(1.0, (vl_v / vol_max) * (v_bot - v_top))
            vy = round(v_bot - vh, 1)
            v_col = (
                "#00FF00"
                if c_col == "#00FF00"
                else (
                    "#FF0000"
                    if c_col == "#FF0000"
                    else (
                        "rgba(46,160,67,0.45)" if is_bull else "rgba(218,54,51,0.45)"
                    )
                )
            )
            svg_elems.append(
                f"<rect x='{round(cx - bar_w/2, 1)}' y='{vy}'"
                f" width='{round(bar_w, 1)}' height='{round(vh, 1)}' fill='{v_col}'/>"
            )

        vwap_pts.append(f"{cx},{py(vw_v)}")
        ema_pts.append(f"{cx},{py(em_v)}")

    svg_elems.append(
        f"<polyline fill='none' stroke='#FFD700' stroke-width='1.5'"
        f" stroke-dasharray='3,3' points='{' '.join(vwap_pts)}'/>"
    )
    svg_elems.append(
        f"<polyline fill='none' stroke='#00BFFF' stroke-width='1.4'"
        f" stroke-dasharray='5,3' points='{' '.join(ema_pts)}'/>"
    )

    last_vw = float(d["VWAP"].iloc[-1])
    last_em = float(d["EMA_10"].iloc[-1])
    tag_pos = max(0, int(n_bars * 0.56))
    tag_x = round(6 + tag_pos * step_x, 1)
    vy_tag = py(float(d["VWAP"].iloc[tag_pos]))
    ey_tag = py(float(d["EMA_10"].iloc[tag_pos]))
    if abs(vy_tag - ey_tag) < 13:
        vy_tag -= 6.5
        ey_tag += 6.5

    svg_elems.append(
        f"<rect x='{tag_x}' y='{vy_tag - 7}' width='46' height='12.5' rx='2'"
        " fill='#FFD700'/><text x='{0}' y='{1}' fill='#161b22' font-size='8.5'"
        " font-family='monospace'"
        f" font-weight='bold'>V:{last_vw:.1f}</text>".format(
            tag_x + 3, vy_tag + 2.5
        )
    )
    svg_elems.append(
        f"<rect x='{tag_x}' y='{ey_tag - 7}' width='46' height='12.5' rx='2'"
        " fill='#00BFFF'/><text x='{0}' y='{1}' fill='#161b22' font-size='8.5'"
        " font-family='monospace'"
        f" font-weight='bold'>E:{last_em:.1f}</text>".format(
            tag_x + 3, ey_tag + 2.5
        )
    )

    svg_elems.append(
        f"<text x='{W - 2}' y='{p_top + 8}' fill='#8b949e' font-size='8.5'"
        f" font-family='monospace' text-anchor='end'>{y_max:.1f}</text>"
    )
    svg_elems.append(
        f"<text x='{W - 2}' y='{p_bot}' fill='#8b949e' font-size='8.5'"
        f" font-family='monospace' text-anchor='end'>{y_min:.1f}</text>"
    )
    t_start = pd.to_datetime(d.index[0]).strftime("%I:%M %p")
    t_end = pd.to_datetime(d.index[-1]).strftime("%I:%M %p")
    svg_elems.append(
        f"<text x='6' y='{H_svg - 2}' fill='#8b949e' font-size='8'"
        f" font-family='monospace'>{t_start}</text>"
    )
    svg_elems.append(
        f"<text x='{W - 40}' y='{H_svg - 2}' fill='#8b949e' font-size='8'"
        f" font-family='monospace' text-anchor='end'>{t_end}</text>"
    )

    pct_col = "#2ea043" if day_c >= 0 else "#da3633"
    sign = "+" if day_c > 0 else ""
    if day_c >= 0:
        pb = ((day_h - ltp) / day_h * 100.0) if day_h > 0 else 0.0
        pb_html = (
            f" <span style='color:#FF8C00;font-size:10px;'>📉-{pb:.1f}% DH</span>"
            if pb >= 0.1
            else ""
        )
    else:
        bnc = ((ltp - day_l) / day_l * 100.0) if day_l > 0 else 0.0
        pb_html = (
            f" <span style='color:#00BFFF;font-size:10px;'>📈+{bnc:.1f}% DL</span>"
            if bnc >= 0.1
            else ""
        )

    strat_span = (
        " <span"
        " style='font-size:9px;background:rgba(0,191,255,0.2);border:1px solid"
        " #00BFFF;padding:0px"
        f" 4px;border-radius:3px;color:#00BFFF;'>{_html.escape(cat_label)}</span>"
        if cat_label
        else ""
    )

    return (
        "<div class='mc-inline-card'>"
        "<div class='mc-inline-top'>"
        "<div style='line-height:1.2;'>"
        f"<b style='color:#fff;font-size:12.5px;'>{clean_sym}</b>{strat_span}<br>"
        f"<span style='font-size:11px;color:#ccc;'>₹{ltp:.2f} "
        f"<span style='color:{pct_col};font-weight:bold;'>({sign}{day_c:.2f}%)</span>{pb_html}</span>"
        "</div>"
        "<div style='display:flex;gap:4px;align-items:center;'>"
        f"<span class='mc-grid-btn mc-svg-png-btn' data-sym='{clean_sym}' style='cursor:pointer;padding:2px 5px;' title='Download plot as a png'>📷</span>"
        f"<span class='mc-grid-btn mc-svg-fs-btn' data-sym='{clean_sym}' style='cursor:pointer;padding:2px 6px;' title='Fullscreen'>⛶</span>"
        f"<a class='mc-grid-btn' href='?grid_sym={ft}' target='_self' title='Open in Pro Multi-Chart Grid'>📌 Grid</a>"
        "</div>"
        "</div>"
        f"<svg width='100%' height='{H_svg}' viewBox='0 0 {W} {H_svg}' preserveAspectRatio='none' style='background:#0b0e14;display:block;border-radius:4px;'>"
        + "".join(svg_elems)
        + "</svg></div>"
    )


def _classify_headline(title_str, is_macro=False):
    t_low = str(title_str).lower()
    for tag, kw_list in _BEAR_CATALYSTS:
        if any(k in t_low for k in kw_list):
            return tag, -1
    for tag, kw_list in _BULL_CATALYSTS:
        if any(k in t_low for k in kw_list):
            return tag, 1
    if is_macro:
        if any(k in t_low for k in _MACRO_BEAR_KW):
            return "🔴Macro-Negative", -1
        if any(k in t_low for k in _MACRO_BULL_KW):
            return "🟢Macro-Positive", 1
        if any(k in t_low for k in _MACRO_CORE_KW):
            return "🏛️Policy/Macro", 1 if any(w in t_low for w in ("rises", "gains", "jumps", "boost", "inflow", "cut")) else (-1 if any(w in t_low for w in ("falls", "drops", "slumps", "outflow", "deficit", "hike")) else 0)
    if any(q in t_low for q in ("q1", "q2", "q3", "q4", "quarter", "net profit", "pat ", "results")):
        if any(w in t_low for w in ("down ", "falls", "drops", "declines", "lower", "loss", "misses", "slumps")):
            return "📉Q-Results (Miss)", -1
        return "📊Q-Results (Beat)", 1
    return "📰News-Catalyst", 0


def _is_most_important_catalyst(cat_tag, title_en="", vol_x=1.0, day_c=0.0, age_h=12.0, is_macro=False):
    if age_h > 24.0:
        return False
    t_low = str(title_en).lower()
    if is_macro:
        hi_macro = ("rbi", "repo rate", "us fed", "federal reserve", "powell", "cpi", "inflation", "gdp", "fii", "sebi", "tariff", "crude", "dow ", "nasdaq")
        return any(k in t_low for k in hi_macro)

    major_cats = ("Q-Results", "Order-Win", "Regulatory", "USFDA", "Expansion/M&A", "Sell-The-News", "Short-Squeeze")
    is_major_cat = any(mc.lower() in str(cat_tag).lower() for mc in major_cats)
    if is_major_cat and vol_x >= 1.8 and abs(day_c) >= 1.5:
        return True
    if vol_x >= 2.8 and abs(day_c) >= 2.5:
        return True
    return False


_JUNK_NEWS_WORDS = (
    "stocks to watch", "stocks in news", "live updates", "live blog",
    "share price live", "share price - live", "stock price live", "stock market live",
    "check details", "know why", "here's why", "here is why", "here's what",
    "top gainers", "top losers", "market wrap", "closing bell", "opening bell",
    "buy or sell", "stocks to buy", "should you buy", "buzzing stocks",
    "trade setup", "what should investors do", "share price today",
    "stock split history", "dividend history", "how to trade", "picks for today",
    "intraday picks", "key metrics", "valuation and sector", "all you need to know",
    "things to know", "stock in focus", "stocks to track", "multibagger",
    "physical share", "re-lodgement", "relodgement", "postal ballot",
    "trading window", "board meeting intimation", "analyst meet", "investor meet",
    "schedule of analyst", "duplicate share", "loss of share", "compliance certificate",
    "reconciliation of share", "newspaper publication", "voting results", "agm notice",
    "egm notice", "scrutinizer", "intimation under regulation", "change in rta",
    "corporate presentation", "transcript of earnings", "audio recording"
)


def _clean_en_headline(title_str):
    t = str(title_str or "").strip()
    if " - " in t:
        parts = t.split(" - ")
        if len(parts[-1]) < 42:
            t = " - ".join(parts[:-1]).strip()
    if " | " in t:
        parts = t.split(" | ")
        if len(parts[-1]) < 32:
            t = " | ".join(parts[:-1]).strip()
    return t.strip()


def _strip_html_tags(raw_html, main_title=""):
    if not raw_html:
        return ""
    txt = _re.sub(r"<[^>]+>", " | ", str(raw_html))
    txt = _html.unescape(txt)
    main_low = _clean_en_headline(main_title).lower()[:35]
    parts = []
    for seg in txt.split("|"):
        s = _clean_en_headline(seg.strip())
        s_low = s.lower()
        if len(s) >= 22 and not s_low.startswith("view full"):
            if main_low and (main_low in s_low or s_low[:35] in main_low):
                continue
            if not _is_clear_factual_news(s):
                continue
            if s not in parts:
                parts.append(s)
    return " • ".join(parts[:2])


_QUOTE_PAGE_REGEX = _re.compile(
    r"(share\s+price\s*(live|today|nse|bse|chart|quote|target\s*202|forecast)|"
    r"stock\s+price\s*(live|today|nse|bse|chart|quote|&)|"
    r"live\s+(share|stock)\s+price|price\s*&\s*chart|nse\s*:\s*[a-z0-9&\-]+\s*(stock|share)\s*price|"
    r"physical\s+share|re-?lodgement|postal\s+ballot|trading\s+window|board\s+meeting\s+intimation|"
    r"key\s+metrics|valuation\s+and\s+sector|52[\-\s]week\s+high\s+low\s+today)",
    _re.I
)


def _is_clear_factual_news(title_str):
    t_clean = str(title_str or "").strip()
    t_norm = _re.sub(r"[\u2013\u2014\-]+", " ", t_clean.lower())
    t_norm = _re.sub(r"\s+", " ", t_norm).strip()
    if len(t_clean) < 22:
        return False
    if _QUOTE_PAGE_REGEX.search(t_norm):
        return False
    if any(jw in t_norm for jw in _JUNK_NEWS_WORDS):
        return False
    # Kevalam company name + "share price" matrame unna quote pages block (real verbs unte allow)
    if ("share price" in t_norm or "stock price" in t_norm) and not any(
        w in t_norm for w in (
            "rises", "jumps", "surges", "soars", "gains", "falls", "drops", "slumps", "plunges",
            "tumbles", "crashes", "profit", "loss", "q1", "q2", "q3", "q4", "result", "order",
            "deal", "contract", "dividend", "buyback", "usfda", "sebi", "rbi", "acquir", "stake",
            "upgrade", "downgrade", "target", "crore", "billion", "million", "why ", "after "
        )
    ):
        return False
    return True


def _has_real_market_impact(title_str, is_macro=False):
    if not _is_clear_factual_news(title_str):
        return False
    tag, bias = _classify_headline(title_str, is_macro=is_macro)
    if bias != 0:
        return True
    if is_macro:
        t_low = str(title_str).lower()
        return any(k in t_low for k in _MACRO_CORE_KW)
    return False


def _extract_stock_from_headline(title_en):
    t_clean = _clean_en_headline(title_en)
    t_low = f" {t_clean.lower()} "

    m_nse = _re.search(r"NSE\s*:\s*([A-Z0-9&\-]{2,15})", t_clean.upper())
    if m_nse:
        return m_nse.group(1).strip(), True

    for comp_kw, nse_sym in _COMPANY_TO_NSE.items():
        if comp_kw in t_low:
            return nse_sym, True

    all_known = set(NIFTY_50 + FNO_STOCKS + MIDCAP_150 + SMALLCAP_250)
    words_up = _re.findall(r"[A-Z&]{3,15}", t_clean.upper())
    for w in words_up:
        if w in all_known and w not in (
            "NSE", "BSE", "RBI", "SEBI", "USD", "INR", "CEO", "CFO", "IPO", "ETF", "PSU"
        ):
            return w, True

    for sym in all_known:
        if len(sym) >= 6 and sym[:6].lower() in t_low:
            return sym, True

    m = _re.match(
        r"^([A-Z][A-Za-z0-9&\.\-\s]{2,28}?)\s+(?:Q[1-4]|FY\d{2}|net"
        r" profit|profit|revenue|results|shares|stock|bags|wins|gets|announces|declares|reports|posts|board|acquires|signs|receives)",
        t_clean,
    )
    if m:
        comp_name = m.group(1).strip()
        if len(comp_name) >= 3 and comp_name.upper() not in (
            "INDIA", "INDIAN", "MARKET", "SENSEX", "NIFTY", "STOCK", "SHARES"
        ):
            return comp_name.upper()[:16], False

    return "NSE CORP", False


@st.cache_data(ttl=3600, show_spinner=False)
def fetch_pro_qresults_summary(sym, headline_en="", bias=0, day_c=0.0, vol_x=1.0):
    """
    Fetches actual quarterly financial metrics (Revenue, Net Profit, EBITDA, OPM%,
    YoY%, QoQ%, EPS Estimate vs Reported Beat/Miss) for professional traders.
    """
    clean_s = str(sym).replace(".NS", "").strip()
    if not clean_s or clean_s in ("NSE CORP", "🇮🇳 INDIA MKT", "🌍 GLOBAL", "MARKET"):
        return ""

    rev_cr, rev_yoy, rev_qoq = None, None, None
    pat_cr, pat_yoy, pat_qoq = None, None, None
    ebitda_cr, opm_pct, opm_yoy_bps = None, None, None
    eps_est, eps_act, eps_surp = None, None, None
    q_label = "Latest Qtr"

    try:
        tkr = yf.Ticker(f"{clean_s}.NS")
        q_inc = tkr.quarterly_income_stmt
        if q_inc is None or q_inc.empty:
            q_inc = tkr.quarterly_financials

        if q_inc is not None and not q_inc.empty and len(q_inc.columns) >= 1:
            cols = list(q_inc.columns)
            try:
                q_label = pd.to_datetime(cols[0]).strftime("%b-%Y")
            except Exception:
                q_label = "Latest Qtr"

            def _get_row_series(keys_list):
                for k in keys_list:
                    for idx_name in q_inc.index:
                        if k.lower() == str(idx_name).lower() or k.lower() in str(idx_name).lower():
                            return pd.to_numeric(q_inc.loc[idx_name], errors="coerce")
                return None

            s_rev = _get_row_series(["Total Revenue", "Operating Revenue", "Revenue"])
            s_pat = _get_row_series(["Net Income", "Net Income Common Stockholders", "Profit After Tax"])
            s_ebitda = _get_row_series(["EBITDA", "Normalized EBITDA", "Operating Income", "EBIT"])

            if s_rev is not None and pd.notna(s_rev.iloc[0]) and float(s_rev.iloc[0]) != 0:
                r0 = float(s_rev.iloc[0])
                rev_cr = r0 / 1e7
                if len(s_rev) >= 2 and pd.notna(s_rev.iloc[1]) and float(s_rev.iloc[1]) != 0:
                    r1 = float(s_rev.iloc[1])
                    rev_qoq = ((r0 - r1) / abs(r1)) * 100.0
                if len(s_rev) >= 5 and pd.notna(s_rev.iloc[4]) and float(s_rev.iloc[4]) != 0:
                    r4 = float(s_rev.iloc[4])
                    rev_yoy = ((r0 - r4) / abs(r4)) * 100.0

            if s_pat is not None and pd.notna(s_pat.iloc[0]):
                p0 = float(s_pat.iloc[0])
                pat_cr = p0 / 1e7
                if len(s_pat) >= 2 and pd.notna(s_pat.iloc[1]) and float(s_pat.iloc[1]) != 0:
                    p1 = float(s_pat.iloc[1])
                    pat_qoq = ((p0 - p1) / abs(p1)) * 100.0
                if len(s_pat) >= 5 and pd.notna(s_pat.iloc[4]) and float(s_pat.iloc[4]) != 0:
                    p4 = float(s_pat.iloc[4])
                    pat_yoy = ((p0 - p4) / abs(p4)) * 100.0

            if s_ebitda is not None and pd.notna(s_ebitda.iloc[0]):
                eb0 = float(s_ebitda.iloc[0])
                ebitda_cr = eb0 / 1e7
                if rev_cr and rev_cr > 0:
                    opm_pct = (ebitda_cr / rev_cr) * 100.0
                    if len(s_ebitda) >= 5 and len(s_rev) >= 5 and pd.notna(s_ebitda.iloc[4]) and pd.notna(s_rev.iloc[4]) and float(s_rev.iloc[4]) > 0:
                        opm_prev = (float(s_ebitda.iloc[4]) / float(s_rev.iloc[4])) * 100.0
                        opm_yoy_bps = int(round((opm_pct - opm_prev) * 100))

        try:
            ed = tkr.earnings_dates
            if ed is not None and not ed.empty:
                ed_valid = ed.dropna(subset=["Reported EPS", "EPS Estimate"], how="any")
                if not ed_valid.empty:
                    latest_e = ed_valid.iloc[0]
                    eps_est = float(latest_e.get("EPS Estimate", 0))
                    eps_act = float(latest_e.get("Reported EPS", 0))
                    if "Surprise(%)" in latest_e and pd.notna(latest_e["Surprise(%)"]):
                        eps_surp = float(latest_e["Surprise(%)"]) * (100.0 if abs(float(latest_e["Surprise(%)"])) <= 1.5 else 1.0)
                    elif eps_est != 0:
                        eps_surp = ((eps_act - eps_est) / abs(eps_est)) * 100.0
        except Exception:
            pass
    except Exception:
        pass

    if rev_cr is None and pat_cr is None and eps_surp is None:
        return ""

    if rev_cr is not None:
        r_yoy_s = f"<span style='color:{'#3fb950' if (rev_yoy or 0)>=0 else '#f85149'};font-weight:bold;'>{rev_yoy:+.1f}% YoY</span>" if rev_yoy is not None else ""
        r_qoq_s = f" | <span style='color:{'#3fb950' if (rev_qoq or 0)>=0 else '#f85149'};'>{rev_qoq:+.1f}% QoQ</span>" if rev_qoq is not None else ""
        rev_html = f"<div class='pro-qres-cell'>💰 <b>ఆదాయం (Revenue):</b><br>₹{rev_cr:,.0f} Cr ({r_yoy_s}{r_qoq_s})</div>"
    else:
        rev_html = ""

    if pat_cr is not None:
        p_col = "#3fb950" if pat_cr >= 0 else "#f85149"
        p_yoy_s = f"<span style='color:{'#3fb950' if (pat_yoy or 0)>=0 else '#f85149'};font-weight:bold;'>{pat_yoy:+.1f}% YoY</span>" if pat_yoy is not None else ""
        p_qoq_s = f" | <span style='color:{'#3fb950' if (pat_qoq or 0)>=0 else '#f85149'};'>{pat_qoq:+.1f}% QoQ</span>" if pat_qoq is not None else ""
        pat_html = f"<div class='pro-qres-cell'>📈 <b>నికర లాభం (Net PAT):</b><br><span style='color:{p_col};font-weight:bold;'>₹{pat_cr:,.0f} Cr</span> ({p_yoy_s}{p_qoq_s})</div>"
    else:
        pat_html = ""

    if ebitda_cr is not None:
        opm_s = f" | OPM: <b>{opm_pct:.1f}%</b>" if opm_pct is not None else ""
        bps_s = f" (<span style='color:{'#3fb950' if opm_yoy_bps>=0 else '#f85149'};'>{opm_yoy_bps:+d} bps YoY</span>)" if opm_yoy_bps is not None else ""
        eb_html = f"<div class='pro-qres-cell'>⚙️ <b>EBITDA & మార్జిన్:</b><br>₹{ebitda_cr:,.0f} Cr{opm_s}{bps_s}</div>"
    else:
        eb_html = ""

    if eps_surp is not None and eps_est is not None and eps_act is not None:
        if eps_surp >= 2.0:
            exp_badge = f"<span style='color:#00FF00;font-weight:bold;'>✅ BEAT (+{eps_surp:.1f}%)</span>"
            exp_desc = f"మార్కెట్ అంచనా (EPS ₹{eps_est:.1f}) కంటే వాస్తవ ఫలితం (EPS ₹{eps_act:.1f}) మెరుగ్గా వచ్చింది."
        elif eps_surp <= -2.0:
            exp_badge = f"<span style='color:#ff5252;font-weight:bold;'>❌ MISS ({eps_surp:.1f}%)</span>"
            exp_desc = f"మార్కెట్ అంచనా (EPS ₹{eps_est:.1f}) కంటే వాస్తవ ఫలితం (EPS ₹{eps_act:.1f}) తక్కువగా వచ్చింది."
        else:
            exp_badge = f"<span style='color:#ffd700;font-weight:bold;'>⚖️ IN-LINE ({eps_surp:+.1f}%)</span>"
            exp_desc = f"మార్కెట్ అంచనాలకు (EPS ₹{eps_est:.1f}) తగ్గట్టుగానే ఫలితం (EPS ₹{eps_act:.1f}) ఉంది."
    else:
        yoy_p = pat_yoy if pat_yoy is not None else 0.0
        if (yoy_p >= 15.0 or bias > 0) and day_c >= 0.5:
            exp_badge = "<span style='color:#00FF00;font-weight:bold;'>✅ BEAT (అంచనాలను మించింది)</span>"
            exp_desc = f"బలమైన లాభాల వృద్ధి + {vol_x:.1f}x వాల్యూమ్‌తో ఇన్‌స్టిట్యూషనల్ బయింగ్ జరుగుతోంది."
        elif (yoy_p >= 10.0 or bias > 0) and day_c <= -1.0:
            exp_badge = "<span style='color:#ffd700;font-weight:bold;'>⚠️ SELL-ON-NEWS (మార్జిన్/గైడెన్స్ ఒత్తిడి)</span>"
            exp_desc = "లాభం పెరిగినప్పటికీ మార్కెట్ ఆశించిన స్థాయిలో లేకపోవడంతో ప్రాఫిట్ బుకింగ్ కనిపిస్తోంది."
        elif yoy_p < -5.0 or bias < 0:
            exp_badge = "<span style='color:#ff5252;font-weight:bold;'>❌ BELOW EXPECTATIONS (నిరాశపరిచిన ఫలితం)</span>"
            exp_desc = "మార్కెట్ అంచనాల కంటే ఫలితాలు బలహీనంగా ఉండటంతో సెల్లింగ్ ప్రెషర్ ఉంది."
        else:
            exp_badge = "<span style='color:#79c0ff;font-weight:bold;'>⚖️ IN-LINE (అంచనాలకు అనుగుణంగా)</span>"
            exp_desc = "మార్కెట్ ఊహించిన స్థాయిలోనే క్వార్టర్లీ ఫలితాలు నమోదయ్యాయి."

    exp_html = f"<div class='pro-qres-cell'>🎯 <b>మార్కెట్ అంచనా (Street View):</b><br>{exp_badge}<br><span style='font-size:11px;color:#8b949e;'>{exp_desc}</span></div>"

    return (
        f"<div style='margin-top:6px;'><span style='color:#ffd700;font-size:12px;font-weight:bold;'>"
        f"📊 ప్రొఫెషనల్ Q-Results విశ్లేషణ ({q_label}):</span>"
        f"<div class='pro-qres-grid'>{rev_html}{pat_html}{eb_html}{exp_html}</div></div>"
    )


@st.cache_data(ttl=3600, show_spinner=False)
def _translate_to_telugu(text_en):
    clean_en = str(text_en or "").strip()
    if not clean_en:
        return ""
    try:
        q_tr = urllib.parse.quote(clean_en[:900])
        tr_url = f"https://translate.googleapis.com/translate_a/single?client=gtx&sl=en&tl=te&dt=t&q={q_tr}"
        r_tr = requests.get(
            tr_url, headers={"User-Agent": "Mozilla/5.0"}, timeout=3.0
        )
        if r_tr.status_code == 200:
            j_tr = r_tr.json()
            te_out = "".join(seg[0] for seg in j_tr[0] if seg and seg[0])
            return te_out.strip() if te_out else clean_en
    except Exception:
        pass
    return clean_en


def _translate_batch_to_telugu(texts_list):
    if not texts_list:
        return {}
    unique_texts = list(dict.fromkeys([t for t in texts_list if t]))
    out_map = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
        futs = {ex.submit(_translate_to_telugu, t): t for t in unique_texts}
        for f in concurrent.futures.as_completed(futs):
            orig_t = futs[f]
            try:
                out_map[orig_t] = f.result()
            except Exception:
                out_map[orig_t] = _clean_en_headline(orig_t)
    return out_map


def _wrap_hover_text(txt, width=32):
    """Wraps Telugu/English headline into short lines so Mini-Chart hover popup never gets clipped!"""
    clean_t = str(txt or "").strip()
    if not clean_t:
        return ""
    lines = _textwrap.wrap(clean_t, width=width)
    return "\n".join(lines[:4])


@st.cache_data(ttl=300, show_spinner=False)
def fetch_live_stock_news_batch(symbols_tuple, max_age_hours=24, _v=2):
    """
    Fetches stock news within `max_age_hours` (default 24h), translates to Telugu,
    and wraps `title` cleanly so Mini-Chart hover tooltips never get cut off.
    """
    now_utc = datetime.now(ZoneInfo("UTC"))
    unique_syms = tuple(dict.fromkeys(symbols_tuple))

    def _fetch_one(fetch_sym):
        clean_sym = str(fetch_sym).replace(".NS", "").strip()
        headlines = []
        when_str = "1d" if max_age_hours <= 24 else "7d"

        try:
            q = urllib.parse.quote(
                f'"{clean_sym}" (profit OR loss OR results OR order OR contract OR deal OR dividend OR buyback OR USFDA OR SEBI OR RBI OR acquires OR stake OR upgrade OR downgrade OR launch) '
                f'-"share price" -"stock price" -"live chart" -"quote" when:{when_str}'
            )
            rss_url = (
                f"https://news.google.com/rss/search?q={q}&hl=en-IN&gl=IN&ceid=IN:en"
            )
            resp = requests.get(
                rss_url, headers={"User-Agent": "Mozilla/5.0"}, timeout=3.5
            )
            if resp.status_code == 200 and resp.content:
                root = ET.fromstring(resp.content)
                for item in root.findall("./channel/item")[:6]:
                    title = _clean_en_headline(item.findtext("title") or "")
                    if not _is_clear_factual_news(title):
                        continue
                    desc_raw = item.findtext("description") or ""
                    desc_clean = _strip_html_tags(desc_raw, title)
                    link = (item.findtext("link") or "").strip()
                    pub_str = (item.findtext("pubDate") or "").strip()
                    age_hr = 6.0
                    if pub_str:
                        try:
                            dt_pub = parsedate_to_datetime(pub_str)
                            if dt_pub.tzinfo is None:
                                dt_pub = dt_pub.replace(tzinfo=ZoneInfo("UTC"))
                            age_hr = (
                                now_utc - dt_pub.astimezone(ZoneInfo("UTC"))
                            ).total_seconds() / 3600.0
                        except Exception:
                            age_hr = 6.0
                    if 0 <= age_hr <= max_age_hours:
                        headlines.append((age_hr, title, desc_clean, link))
        except Exception:
            pass

        if not headlines:
            try:
                yf_news = yf.Ticker(fetch_sym).news or []
                for n_item in yf_news[:5]:
                    if isinstance(n_item, dict) and isinstance(
                        n_item.get("content"), dict
                    ):
                        c_obj = n_item["content"]
                        title = _clean_en_headline(c_obj.get("title", ""))
                        summary = _strip_html_tags(
                            c_obj.get("summary") or c_obj.get("description") or "", title
                        )
                        link = str((c_obj.get("canonicalUrl") or {}).get("url", "")).strip()
                        pub_iso = c_obj.get("pubDate", "")
                        age_hr = 6.0
                        if pub_iso:
                            try:
                                dt_pub = pd.to_datetime(pub_iso, utc=True).to_pydatetime()
                                age_hr = (now_utc - dt_pub).total_seconds() / 3600.0
                            except Exception:
                                age_hr = 6.0
                    else:
                        title = _clean_en_headline(n_item.get("title", ""))
                        summary = _strip_html_tags(n_item.get("summary", ""), title)
                        link = str(n_item.get("link", "")).strip()
                        ts = n_item.get("providerPublishTime", 0)
                        age_hr = (
                            ((now_utc.timestamp() - float(ts)) / 3600.0) if ts else 6.0
                        )
                    if title and (0 <= age_hr <= max_age_hours) and _is_clear_factual_news(title):
                        headlines.append((age_hr, title, summary, link))
            except Exception:
                pass

        if not headlines:
            return fetch_sym, None

        headlines.sort(key=lambda x: x[0])
        best_age, best_title, best_desc, best_link = headlines[0]
        cat_tag, sentiment_bias = _classify_headline(best_title, is_macro=False)

        if sentiment_bias == 0 and len(headlines) > 1:
            for age_h, t_str, d_str, l_str in headlines[1:]:
                c_tag, s_bias = _classify_headline(t_str, is_macro=False)
                if s_bias != 0:
                    best_age, best_title, best_desc, best_link = age_h, t_str, d_str, l_str
                    cat_tag, sentiment_bias = c_tag, s_bias
                    break

        extra_points = []
        if best_desc:
            for seg in best_desc.split(" • "):
                if (
                    seg.lower()[:30] not in best_title.lower()
                    and seg not in extra_points
                ):
                    extra_points.append(seg)
        for _, t_other, _, _ in headlines[1:4]:
            if (
                t_other.lower()[:30] not in best_title.lower()
                and t_other not in extra_points
                and _is_clear_factual_news(t_other)
            ):
                extra_points.append(t_other)

        details_en = ". ".join(extra_points[:2]).strip()
        te_title = _translate_to_telugu(best_title)
        te_dtl = _translate_to_telugu(details_en) if details_en else ""
        combined_hover_te = te_title + (f" || {te_dtl}" if te_dtl else "")

        return fetch_sym, {
            "title": combined_hover_te,
            "title_te_full": te_title,
            "title_en": best_title,
            "details_en": details_en,
            "link": (
                best_link
                or f"https://www.google.com/search?q={clean_sym}+share+news&tbm=nws"
            ),
            "age_h": round(max(0.1, best_age), 1),
            "tag": cat_tag,
            "bias": sentiment_bias,
            "count": len(headlines),
        }

    out = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
        futs = [ex.submit(_fetch_one, s) for s in unique_syms]
        for f in concurrent.futures.as_completed(futs):
            try:
                k, val = f.result()
                if val is not None:
                    out[k] = val
            except Exception:
                continue
    return out


def run_news_vol_price_strategy(
    df_candidates,
    processed_charts,
    min_volx=1.2,
    min_move_pct=0.75,
    cat_filter="ALL",
):
    if df_candidates is None or df_candidates.empty:
        return pd.DataFrame(), []

    df_clean_cand = df_candidates.drop_duplicates(
        subset=["T"], keep="first"
    ).copy()

    active_mask = (df_clean_cand["VolX"] >= min_volx) & (
        (df_clean_cand["Day_C"].abs() >= min_move_pct)
        | (df_clean_cand["C"].abs() >= 1.0)
    )
    df_pre = df_clean_cand[active_mask].copy()
    if df_pre.empty:
        return pd.DataFrame(), []

    df_pre["_intensity"] = df_pre["VolX"] * (
        df_pre["Day_C"].abs() + df_pre["C"].abs()
    )
    df_pre = (
        df_pre.sort_values("_intensity", ascending=False)
        .drop_duplicates(subset=["T"], keep="first")
        .head(45)
    )

    news_map = fetch_live_stock_news_batch(
        tuple(df_pre["Fetch_T"].tolist()), max_age_hours=24
    )
    if not news_map:
        return pd.DataFrame(), []

    matched_fts = [
        ft
        for ft in news_map.keys()
        if ft not in processed_charts or processed_charts[ft].empty
    ]
    if matched_fts:
        extra_5m = fetch_cached_5m_data(matched_fts)
        if not extra_5m.empty:
            for m_ft in matched_fts:
                try:
                    raw_m = (
                        extra_5m[m_ft]
                        if isinstance(extra_5m.columns, pd.MultiIndex)
                        else extra_5m
                    )
                    processed_charts[m_ft] = process_5m_data(raw_m)
                except Exception:
                    pass

    texts_to_tr = []
    for v in news_map.values():
        if v and v.get("details_en"):
            texts_to_tr.append(v["details_en"])
    te_map = _translate_batch_to_telugu(texts_to_tr)

    matched_rows = []
    feed_records = []
    important_flash_list = []
    seen_stocks = set()

    for _, row in df_pre.iterrows():
        stk_name = str(row["T"]).strip()
        ft = row["Fetch_T"]
        if stk_name in seen_stocks or ft not in news_map:
            continue

        n_info = news_map[ft]
        age_h_val = float(n_info.get("age_h", 12.0))
        if age_h_val > 24.0:
            continue

        ltp = float(row["P"])
        vwap = float(row["VWAP"])
        open_p = float(row["O"])
        prev_c = float(row["Prev_C"])
        day_c = float(row["Day_C"])
        net_c = float(row["C"])
        vol_x = float(row["VolX"])
        w_ema10 = float(row["W_EMA10"])
        high_52w = float(row.get("High52W", ltp))

        df_5m = processed_charts.get(ft, pd.DataFrame())
        intra_ema10 = (
            float(df_5m["EMA_10"].iloc[-1])
            if (not df_5m.empty and "EMA_10" in df_5m.columns)
            else vwap
        )
        vwap_live = (
            float(df_5m["VWAP"].iloc[-1])
            if (not df_5m.empty and "VWAP" in df_5m.columns)
            else vwap
        )

        is_bull_price = (
            (ltp > vwap_live)
            and (ltp >= intra_ema10)
            and (day_c >= min_move_pct or net_c >= 1.2)
        )
        is_bear_price = (
            (ltp < vwap_live)
            and (ltp <= intra_ema10)
            and (day_c <= -min_move_pct or net_c <= -1.2)
        )

        if not (is_bull_price or is_bear_price):
            continue

        cat_tag = n_info["tag"]
        bias = n_info["bias"]
        raw_en_title = n_info.get("title_en", n_info["title"])

        if bias == 0:
            if vol_x >= 1.8 and abs(day_c) >= 1.5:
                cat_tag = "📰High-Vol Breakout🔥" if is_bull_price else "📰High-Vol Breakdown🩸"
            elif cat_filter != "ALL":
                continue

        if is_bull_price:
            side_icon = "📰 News BUY"
            if bias == -1:
                cat_tag = "📰Short-Squeeze🔥"
        else:
            side_icon = "📰 News SELL"
            if bias == 1 and open_p > prev_c * 1.005:
                cat_tag = "📰Sell-The-News🩸"

        is_most_imp = _is_most_important_catalyst(
            cat_tag, raw_en_title, vol_x, day_c, age_h_val, is_macro=False
        )
        is_qres = "Q-Results" in cat_tag or any(
            w in raw_en_title.lower()
            for w in ("q1", "q2", "q3", "q4", "profit", "revenue", "ebitda", "results")
        )

        if cat_filter == "IMP" and not is_most_imp:
            continue
        if cat_filter == "QRES" and not is_qres:
            continue
        if cat_filter == "ORDER" and not any(
            k in cat_tag for k in ("Order-Win", "Regulatory", "Expansion", "Corp-Action", "Institutional")
        ):
            continue

        seen_stocks.add(stk_name)

        score = 58
        if vol_x >= 2.5:
            score += 18
        elif vol_x >= 1.8:
            score += 13
        elif vol_x >= 1.3:
            score += 8

        if abs(day_c) >= 2.5:
            score += 12
        elif abs(day_c) >= 1.5:
            score += 8
        else:
            score += 4

        if age_h_val <= 3.0:
            score += 9
        elif age_h_val <= 12.0:
            score += 5

        if is_bull_price and bias == 1:
            score += 8
        elif is_bear_price and bias == -1:
            score += 8

        final_prob = min(99, int(score))
        te_headline = n_info.get("title_te_full") or _translate_to_telugu(raw_en_title)
        te_details = (
            te_map.get(n_info["details_en"], "") if n_info.get("details_en") else ""
        )

        qres_html = ""
        if is_qres:
            qres_html = fetch_pro_qresults_summary(
                stk_name, raw_en_title, bias, day_c, vol_x
            )

        vwap_status = (
            f"VWAP (₹{vwap_live:.1f}) & 10-EMA (₹{intra_ema10:.1f}) పైన బుల్లిష్‌గా"
            if ltp >= vwap_live
            else f"VWAP (₹{vwap_live:.1f}) & 10-EMA (₹{intra_ema10:.1f}) కింద బేరిష్‌గా"
        )
        pb_52 = ((high_52w - ltp) / high_52w * 100.0) if high_52w > 0 else 0.0
        mkt_summary_te = (
            f"📊 చార్ట్ & టెక్నికల్ విశ్లేషణ: ప్రస్తుతం ₹{ltp:.2f} వద్ద"
            f" ({day_c:+.2f}%), సాధారణం కంటే {vol_x:.1f}x రెట్ల వాల్యూమ్‌తో"
            f" {vwap_status} ట్రేడ్ అవుతోంది (52W గరిష్టం ₹{high_52w:.1f} నుండి"
            f" {pb_52:.1f}% దూరం)."
        )

        row_copy = row.copy()
        row_copy["Strategy_Icon"] = side_icon
        row_copy["AI_Prob"] = final_prob
        row_copy["S"] = max(int(row_copy.get("S", 10)), int(final_prob // 3))
        row_copy["AlphaTag"] = (
            f"{'🔥IMP ' if is_most_imp else ''}{cat_tag} ({age_h_val:.1f}h)"
        )
        row_copy["News_Headline"] = te_headline
        row_copy["News_Cat"] = cat_tag
        row_copy["News_Age"] = f"{age_h_val:.1f}గం. క్రితం"
        row_copy["News_Link"] = n_info["link"]
        row_copy["_imp_rank"] = 0 if (is_most_imp and cat_filter != "LATEST") else 1
        row_copy["_age_h"] = age_h_val
        matched_rows.append(row_copy)

        sig_txt = "🟢 BUY" if is_bull_price else "🔴 SELL"
        inline_chart_html = _build_inline_mini_chart_html(
            stk_name, row, df_5m, cat_tag
        )

        feed_records.append({
            "Stock": stk_name,
            "Inline_Chart": inline_chart_html,
            "Signal": sig_txt,
            "Catalyst": cat_tag,
            "Is_Imp": is_most_imp,
            "Is_QRes": is_qres,
            "LTP": ltp,
            "Day%": day_c,
            "VolX": vol_x,
            "Score": final_prob,
            "Age_H": age_h_val,
            "Age": f"{age_h_val:.1f}గం. క్రితం",
            "Headline_TE": te_headline,
            "Details_TE": te_details,
            "QRes_HTML": qres_html,
            "Mkt_TE": mkt_summary_te,
            "Headline_EN": _clean_en_headline(raw_en_title),
            "Link": n_info["link"],
        })

        if is_most_imp and bias != 0:
            sig_col_hex = "#3fb950" if is_bull_price else "#ff5252"
            important_flash_list.append((
                age_h_val,
                f"🔥 <b style='color:#00BFFF;'>{stk_name}</b> <span"
                f" style='color:{sig_col_hex};font-weight:bold;'>({day_c:+.1f}%, Vol"
                f" {vol_x:.1f}x | {sig_txt})</span>: <b"
                f" style='color:#ffd700;'>{_html.escape(te_headline)}</b> <span"
                f" style='color:#79c0ff;font-size:12px;'>({age_h_val:.1f}గం. క్రితం)</span>"
            ))

    if important_flash_list:
        important_flash_list.sort(key=lambda x: x[0])
        _SS["latest_stock_flash_te"] = [x[1] for x in important_flash_list[:6]]

    if not matched_rows:
        return pd.DataFrame(), []

    df_out = (
        pd.DataFrame(matched_rows)
        .drop_duplicates(subset=["T"], keep="first")
        .sort_values(by=["_imp_rank", "_age_h"], ascending=[True, True])
        .drop(columns=["_imp_rank", "_age_h"], errors="ignore")
    )
    if cat_filter == "LATEST":
        feed_records.sort(key=lambda x: x.get("Age_H", 99.0))
    else:
        feed_records.sort(key=lambda x: (0 if x.get("Is_Imp") else 1, x.get("Age_H", 99.0)))
    return df_out, feed_records


def _build_strategy_news_feed_records(df_strat_stocks, processed_charts):
    """
    Takes the exact stocks from the user's currently selected strategy (`df_stocks_display`)
    and builds the split view (Left 30% Mini-Chart + Right 70% News, Pro Q-Results, SL/Targets & Technicals).
    """
    if df_strat_stocks is None or df_strat_stocks.empty:
        return []

    df_sub = df_strat_stocks.drop_duplicates(subset=["T"], keep="first").head(36).copy()
    fts = df_sub["Fetch_T"].tolist()

    missing_5m = [
        ft for ft in fts if ft not in processed_charts or processed_charts[ft].empty
    ]
    if missing_5m:
        extra_5m = fetch_cached_5m_data(missing_5m)
        if not extra_5m.empty:
            for m_ft in missing_5m:
                try:
                    raw_m = (
                        extra_5m[m_ft]
                        if isinstance(extra_5m.columns, pd.MultiIndex)
                        else extra_5m
                    )
                    processed_charts[m_ft] = process_5m_data(raw_m)
                except Exception:
                    pass

    # Search up to 7 days of news for the selected strategy stocks so any recent catalyst appears
    news_map = fetch_live_stock_news_batch(tuple(fts), max_age_hours=168)
    texts_to_tr = []
    for v in news_map.values():
        if v and v.get("details_en"):
            texts_to_tr.append(v["details_en"])
    te_map = _translate_batch_to_telugu(texts_to_tr)

    records = []
    for _, row in df_sub.iterrows():
        stk_name = str(row["T"]).strip()
        ft = row["Fetch_T"]
        ltp = float(row["P"])
        day_c = float(row.get("Day_C", 0.0))
        vol_x = float(row.get("VolX", 1.0))
        vwap = float(row.get("VWAP", ltp))
        high_52w = float(row.get("High52W", ltp))
        strat_icon = str(row.get("Strategy_Icon", "") or "").strip()
        alpha_tag = str(row.get("AlphaTag", "") or "").strip()
        score_val = int(row.get("AI_Prob", row.get("S", 75)))

        df_5m = processed_charts.get(ft, pd.DataFrame())
        intra_ema10 = (
            float(df_5m["EMA_10"].iloc[-1])
            if (not df_5m.empty and "EMA_10" in df_5m.columns)
            else vwap
        )
        vwap_live = (
            float(df_5m["VWAP"].iloc[-1])
            if (not df_5m.empty and "VWAP" in df_5m.columns)
            else vwap
        )

        is_sell = any(
            k in strat_icon
            for k in ("🔴", "SELL", "DOWN", "Stage 4", "🩸", "52WL")
        ) or (not strat_icon and day_c < 0)
        sig_txt = "🔴 SELL" if is_sell else "🟢 BUY"

        atr_val = float(row.get("ATR", ltp * 0.02))
        default_sl = (ltp + 1.5 * atr_val) if is_sell else (ltp - 1.5 * atr_val)
        default_t1 = (ltp - 1.5 * atr_val) if is_sell else (ltp + 1.5 * atr_val)
        default_t2 = (ltp - 3.0 * atr_val) if is_sell else (ltp + 3.0 * atr_val)
        sl_v = float(row.get("SL", default_sl))
        t1_v = float(row.get("T1", default_t1))
        t2_v = float(row.get("T2", default_t2))

        existing_dom_hl = str(row.get("News_Headline", "") or "").strip()
        n_info = news_map.get(ft)

        if " || " in existing_dom_hl:
            dom_hl_part, dom_rule_part = existing_dom_hl.split(" || ", 1)
            age_h_val = 1.0
            age_str = str(row.get("News_Age", "Live Domino") or "Live Domino")
            cat_tag = str(row.get("News_Cat", strat_icon) or strat_icon)
            raw_en_title = dom_hl_part
            te_headline = dom_hl_part
            te_details = _re.sub(r"<[^>]+>", "", dom_rule_part)
            link_url = str(row.get("News_Link", f"https://www.google.com/search?q={stk_name}+share+news&tbm=nws"))
            bias = -1 if is_sell else 1
            is_most_imp = True
        elif n_info:
            age_h_val = float(n_info.get("age_h", 12.0))
            age_str = (
                f"{age_h_val:.1f}గం. క్రితం"
                if age_h_val <= 24.0
                else f"{age_h_val / 24.0:.1f} రోజుల క్రితం"
            )
            cat_tag = f"{strat_icon} • {n_info['tag']}" if strat_icon else n_info["tag"]
            raw_en_title = n_info.get("title_en", n_info["title"])
            te_headline = n_info.get("title_te_full") or _translate_to_telugu(raw_en_title)
            te_details = (
                te_map.get(n_info["details_en"], "") if n_info.get("details_en") else ""
            )
            link_url = n_info["link"]
            bias = n_info.get("bias", 0)
            is_most_imp = _is_most_important_catalyst(
                n_info["tag"], raw_en_title, vol_x, day_c, age_h_val, is_macro=False
            )
        else:
            age_h_val = 99.0
            age_str = "Live Setup"
            cat_tag = strat_icon if strat_icon else "🎯 Strategy Setup"
            raw_en_title = f"{stk_name} Technical Breakout Setup ({cat_tag})"
            te_headline = (
                f"🎯 {stk_name} — సెలెక్ట్ చేసిన స్ట్రాటజీ ({cat_tag}) కండిషన్స్‌తో"
                f" లైవ్‌లో యాక్టివ్‌గా ఉంది (Vol: {vol_x:.1f}x)."
            )
            te_details = (
                f"ట్రేడింగ్ లెవెల్స్: 🛑 స్టాప్ లాస్ (SL): ₹{sl_v:.2f}  |  🎯 టార్గెట్ 1 (T1): ₹{t1_v:.2f}  |  🎯 టార్గెట్ 2 (T2): ₹{t2_v:.2f}"
                + (f"  |  సిగ్నల్ ట్యాగ్స్: {alpha_tag}" if alpha_tag else "")
            )
            link_url = f"https://www.google.com/search?q={stk_name}+share+news&tbm=nws"
            bias = -1 if is_sell else 1
            is_most_imp = (vol_x >= 2.5 and abs(day_c) >= 2.0)

        # Fetch Pro Q-Results Table for the strategy stock
        qres_html = fetch_pro_qresults_summary(
            stk_name, raw_en_title, bias, day_c, vol_x
        )

        vwap_status = (
            f"VWAP (₹{vwap_live:.1f}) & 10-EMA (₹{intra_ema10:.1f}) పైన బుల్లిష్‌గా"
            if ltp >= vwap_live
            else f"VWAP (₹{vwap_live:.1f}) & 10-EMA (₹{intra_ema10:.1f}) కింద బేరిష్‌గా"
        )
        pb_52 = ((high_52w - ltp) / high_52w * 100.0) if high_52w > 0 else 0.0
        mkt_summary_te = (
            f"📊 చార్ట్ & ట్రేడ్ లెవెల్స్: ప్రస్తుతం ₹{ltp:.2f} ({day_c:+.2f}%) వద్ద,"
            f" వాల్యూమ్ {vol_x:.1f}x తో {vwap_status} ట్రేడ్ అవుతోంది. "
            f"[🛑 SL: ₹{sl_v:.2f} | 🎯 T1: ₹{t1_v:.2f} | 🎯 T2: ₹{t2_v:.2f} | 52W High నుండి {pb_52:.1f}% దూరం]"
        )

        inline_chart_html = _build_inline_mini_chart_html(
            stk_name, row, df_5m, strat_icon or cat_tag
        )

        records.append({
            "Stock": stk_name,
            "Inline_Chart": inline_chart_html,
            "Signal": sig_txt,
            "Catalyst": cat_tag,
            "Is_Imp": is_most_imp,
            "LTP": ltp,
            "Day%": day_c,
            "VolX": vol_x,
            "Score": score_val,
            "Age_H": age_h_val,
            "Age": age_str,
            "Headline_TE": te_headline,
            "Details_TE": te_details,
            "QRes_HTML": qres_html,
            "Mkt_TE": mkt_summary_te,
            "Headline_EN": _clean_en_headline(raw_en_title),
            "Link": link_url,
        })

    return records


@st.cache_data(ttl=600, show_spinner=False)
def gemini_batch_news_card_verdicts(items_tuple):
    """Per-stock cache (10 min). Kotha / expire ayina stocks ki matrame Gemini call veltundi."""
    if not items_tuple:
        return {}
    cache = _SS.setdefault('ai_card_cache', {})
    now = time.time()
    out_map, missing = {}, []

    for it in items_tuple:
        stk, sig, cat = it[0], it[1], it[2]
        hit = cache.get((stk, sig, cat))
        if hit and (now - hit[0]) < 600:
            out_map[str(stk).upper().strip()] = hit[1]
        else:
            missing.append(it)

    # API fail ayithe 60s varaku malli kottaku (rate limit protect)
    if not missing or now < _SS.get('ai_card_fail_until', 0):
        return out_map

    chunk = missing[:10]          # oka refresh ki max 10 stocks, migatavi next refresh lo
    lines = []
    for idx, (stk, sig, cat, ltp, day_c, vol_x, hl_te, qres_txt, mkt_te) in enumerate(chunk):
        lines.append(
            f"{idx}. Stock: {stk} | Signal: {sig} ({cat}) | LTP: ₹{ltp:.2f} ({day_c:+.2f}%) | Vol: {vol_x:.1f}x\n"
            f"   News: {hl_te[:140]}\n"
            f"   Q-Results: {qres_txt[:180] if qres_txt else 'N/A'}\n"
            f"   Levels: {mkt_te[:180]}"
        )
    prompt = (
        "You are an elite NSE Intraday & Swing Quant Analyst. Analyze each stock below by combining its "
        "5m VWAP/EMA position, Volume (RVOL), Q-Results (Beat/Miss), and News.\n"
        "Return ONLY a valid JSON object where the key is the exact Stock symbol (e.g. \"RECLTD\") and the value is a "
        "crisp 2-line Telugu trade verdict covering:\n"
        "1) 🎯 ట్రెండ్ & రిజల్ట్ ఇంపాక్ట్ (నిజమైన ఇన్‌స్టిట్యూషనల్ మూవ్ ఆ లేక ట్రాప్ ఆ? Q-Results/News కి ప్రైస్ ఎలా రియాక్ట్ అవుతోంది?)\n"
        "2) ⚡ యాక్షన్ ప్లాన్ (ఏ ధర వద్ద ఎంట్రీ/హోల్డ్ చేయాలి & ఏ లెవెల్ కింద/పైన అవాయిడ్ చేయాలి?)\n\n"
        + "\n".join(lines)
    )
    ok, res = _call_gemini_api(prompt, json_mode=True)
    parsed = {}
    if ok:
        try:
            p = json.loads(res)
            if isinstance(p, dict):
                parsed = {str(k).upper().strip(): str(v).strip().replace("\n", "<br>") for k, v in p.items()}
        except Exception:
            parsed = {}
    if not parsed:
        _SS['ai_card_fail_until'] = now + 60
        return out_map

    for it in chunk:
        k = str(it[0]).upper().strip()
        if k in parsed:
            cache[(it[0], it[1], it[2])] = (now, parsed[k])
            out_map[k] = parsed[k]
    return out_map


def _fallback_quant_verdict_te(r, qres_plain):
    """ఒకవేళ API బిజీగా ఉన్నా లేదా 20వ స్టాక్ దాటినా ఖాళీగా రాకుండా ఇన్‌స్టంట్ క్వాంట్ సలహా ఇస్తుంది"""
    is_buy = "BUY" in str(r.get("Signal", ""))
    vol_x = float(r.get("VolX", 1.0))
    day_c = float(r.get("Day%", 0.0))
    has_miss = "MISS" in qres_plain or "BELOW" in qres_plain
    has_beat = "BEAT" in qres_plain

    if is_buy:
        if has_miss:
            t_msg = f"Q-Results అంచనాలను మిస్ అయినప్పటికీ, మార్కెట్ దాన్ని పట్టించుకోకుండా {vol_x:.1f}x భారీ వాల్యూమ్‌తో VWAP పైన బుల్లిష్‌గా ట్రేడ్ అవుతోంది (Strong Absorption)."
        elif has_beat:
            t_msg = f"బలమైన Q-Results (BEAT) + {vol_x:.1f}x ఇన్‌స్టిట్యూషనల్ వాల్యూమ్‌తో స్టాక్ VWAP & 10-EMA పైన పక్కా బ్రేక్అవుట్ మూవ్‌లో ఉంది."
        else:
            t_msg = f"సాధారణం కంటే {vol_x:.1f}x రెట్ల వాల్యూమ్‌తో ({day_c:+.2f}%) బయ్యర్ల ఆధిపత్యంలో VWAP పైన స్ట్రాంగ్‌గా ట్రేడ్ అవుతోంది."
        act_msg = "పైన ఇచ్చిన SL (స్టాప్-లాస్) ఖచ్చితంగా మెయింటైన్ చేస్తూ VWAP పైన ఉన్నంతవరకు BUY / HOLD కొనసాగించవచ్చు."
    else:
        if has_beat:
            t_msg = f"Q-Results బాగున్నప్పటికీ పై లెవెల్స్‌లో ప్రాఫిట్ బుకింగ్ (Sell-on-News) వల్ల {vol_x:.1f}x వాల్యూమ్‌తో VWAP కింద బలహీనంగా ఉంది."
        else:
            t_msg = f"సెల్లర్స్ ఆధిపత్యం ({day_c:+.2f}%, Vol: {vol_x:.1f}x) వల్ల స్టాక్ VWAP మరియు 10-EMA కింద బేరిష్ ప్రెషర్‌లో ఉంది."
        act_msg = "ధర తిరిగి VWAP పైన నిలబడే వరకు కొత్తగా BUY చేయవద్దు; పైన ఇచ్చిన SL తో మాత్రమే షార్ట్/సెల్ ప్లాన్ చేయండి."

    return f"🎯 <b>ట్రెండ్ క్వాలిటీ:</b> {t_msg}<br>⚡ <b>వ్యూహం:</b> {act_msg}"


def render_news_catalyst_banner(feed_records, banner_title=None):
    """Renders Left 30% Default-Open Mini-Chart + Right 70% Full Telugu News, Q-Results, Technical Levels & Gemini AI Advice"""
    if not feed_records:
        return ""

    # 1. Prepare batch input for Gemini AI
    dedup_records = []
    seen_prep = set()
    batch_items = []
    for r in feed_records:
        stk = r["Stock"]
        if stk in seen_prep:
            continue
        seen_prep.add(stk)
        dedup_records.append(r)
        qres_plain = _re.sub(r"<[^>]+>", " ", str(r.get("QRes_HTML", "") or "")).strip()
        qres_plain = _re.sub(r"\s+", " ", qres_plain)
        batch_items.append((
            stk,
            str(r.get("Signal", "")),
            str(r.get("Catalyst", "")),
            float(r.get("LTP", 0.0)),
            float(r.get("Day%", 0.0)),
            float(r.get("VolX", 1.0)),
            str(r.get("Headline_TE", "")),
            qres_plain,
            str(r.get("Mkt_TE", ""))
        ))

    ai_batch_map = gemini_batch_news_card_verdicts(tuple(batch_items))
    manual_ai_store = st.session_state.get("ai_verdict_store", {})

    rows_html = ""
    for r in dedup_records:
        stk = r["Stock"]
        imp_badge_html = (
            "<span class='pro-pill-imp'>🔥 MOST IMPORTANT</span>"
            if r.get("Is_Imp")
            else ""
        )
        pill_cls = "pro-pill-buy" if "BUY" in r["Signal"] else "pro-pill-sell"
        day_col = "#3fb950" if r["Day%"] >= 0 else "#f85149"
        safe_te = _html.escape(r.get("Headline_TE", ""))
        safe_dtl = _html.escape(r.get("Details_TE", ""))
        safe_mkt = _html.escape(r.get("Mkt_TE", ""))
        safe_en = _html.escape(r.get("Headline_EN", ""))
        qres_block = r.get("QRes_HTML", "")
        qres_plain = _re.sub(r"<[^>]+>", " ", str(qres_block or ""))

        dtl_block = (
            f"<div class='pro-news-dtl'>🔹 <b>ముఖ్యాంశాలు:</b> {safe_dtl}</div>"
            if safe_dtl
            else ""
        )
        mkt_block = f"<div class='pro-news-mkt'>{safe_mkt}</div>"

        # 🧠 Gemini AI Advice Block (Uses Manual Store -> Batch Gemini AI -> Quant Fallback)
        ai_verdict_html = (
            manual_ai_store.get(stk)
            or ai_batch_map.get(stk.upper())
            or _fallback_quant_verdict_te(r, qres_plain)
        )
        ai_block = (
            f"<div style='font-size:12.5px; color:#f1f5f9; margin-top:6px; "
            f"background:linear-gradient(90deg, rgba(30,27,75,0.85) 0%, rgba(15,23,42,0.9) 100%); "
            f"border:1px solid #4c1d95; border-left:3px solid #a855f7; "
            f"padding:7px 10px; border-radius:0 6px 6px 0; line-height:1.55;'>"
            f"<span style='color:#c084fc; font-weight:800; font-size:12.5px;'>🧠 Gemini AI ట్రేడ్ సలహా ({stk}):</span><br>"
            f"{ai_verdict_html}</div>"
        )

        chart_box = r.get("Inline_Chart") or _build_inline_mini_chart_html(stk)

        rows_html += (
            f"<tr><td style='width:30%;'>{chart_box}</td><td style='width:70%;'"
            f" title='{safe_en}'><div class='pro-matter-box'><div><div"
            f" class='pro-meta-strip'>{imp_badge_html}<span class='{pill_cls}'>{r['Signal']}</span>"
            f"<span class='pro-cat-tag'>{r['Catalyst']}</span>"
            f"<span class='pro-meta-chip'>ధర: ₹{r['LTP']:,.2f} <span"
            f" style='color:{day_col};'>({r['Day%']:+.2f}%)</span></span>"
            "<span class='pro-meta-chip' style='color:#38bdf8;'>VOL:"
            f" {r['VolX']:.1f}x</span>"
            f"<span class='pro-meta-chip' style='color:#ffd700;'>Score: {r['Score']}</span>"
            f"<span class='pro-time-badge'>🕒 {r['Age']}</span></div><div class='pro-news-hl'>📰"
            f" {safe_te}</div>{qres_block}{dtl_block}{mkt_block}{ai_block}</div><div"
            f" style='margin-top:8px;text-align:right;'><a href='{r['Link']}'"
            " target='_blank'"
            " style='color:#58a6ff;font-size:12px;text-decoration:none;font-weight:700;'>🔗"
            " పూర్తి వార్త చదవండి ↗</a></div></div></td></tr>"
        )

    hdr_text = (
        banner_title
        or "📰 24h హై-ఇంపాక్ట్ స్టాక్ బ్రేకింగ్ న్యూస్ + వాల్యూమ్ + ప్రైస్ స్కానర్ (🔥 Most Important First • 🕒 24h Time-Wise Order)"
    )
    return (
        "<div class='pro-news-wrap'><div class='pro-news-hdr'"
        " style='background:linear-gradient(90deg, #0f2942 0%, #0d1117"
        f" 100%);border-left:4px solid #38bdf8;'><span>{hdr_text}</span><span"
        " style='font-size:12px;color:#79c0ff;background:#161b22;padding:2px"
        " 9px;border-radius:12px;border:1px solid"
        f" #30363d;'>{len(dedup_records)} స్టాక్స్</span></div><table"
        " class='pro-news-table'><thead><tr><th style='width:30%;'>📈 లైవ్ మినీ"
        " చార్ట్ (5m INTRADAY + VWAP + EMA)</th><th style='width:70%;'>📢"
        " సిగ్నల్, Q-Results డేటా, ట్రేడ్ లెవెల్స్ & 🧠 GEMINI AI తెలుగు సలహా"
        "</th></tr></thead><tbody>"
        + rows_html
        + "</tbody></table></div>"
    )


_VV_IMP_RULES = [
    ("🏛️ RBI / Repo Rate", ("repo rate", "rbi policy", "rbi mpc", "monetary policy", "rbi governor", "crr cut", "crr hike", "rbi rate", "rbi cuts", "rbi hikes", "rbi keeps")),
    ("📜 Union Budget / Tax", ("union budget", "budget 202", "finance minister", "nirmala sitharaman", "stt hike", "ltcg", "stcg", "capital gains tax", "income tax slab", "gst council", "fiscal deficit")),
    ("⚔️ War / Geopolitical", ("war ", "airstrike", "missile", "ceasefire", "iran attack", "israel strikes", "middle east conflict", "strait of hormuz", "nuclear", "military strike", "border tension", "sanctions on")),
    ("🇺🇸 US Fed / Global Shock", ("us fed", "federal reserve", "fomc", "jerome powell", "fed rate cut", "fed rate hike", "us recession", "dow plunges", "nasdaq plunges", "wall street crash", "reciprocal tariff", "trump tariff")),
    ("🛢️ Crude / Rupee Shock", ("brent crude surges", "brent crude plunges", "crude crosses", "oil jumps", "oil crashes", "opec cuts", "rupee hits record low", "rupee crashes")),
    ("⚖️ SEBI / Macro Shock", ("sebi tightens", "sebi bans", "sebi f&o", "india gdp", "india cpi", "retail inflation", "fii outflow", "fii selling", "circuit breaker", "market crash", "sensex crashes", "nifty crashes")),
]


def _detect_vv_imp_category(title_en):
    t_low = f" {str(title_en or '').lower()} "
    for cat_lbl, kw_list in _VV_IMP_RULES:
        if any(k in t_low for k in kw_list):
            return True, cat_lbl
    return False, ""


def _default_market_impact_te(item):
    bias = int(item.get("bias", 0))
    cat = str(item.get("vv_cat") or item.get("tag") or "")
    t_low = str(item.get("title_en", "")).lower()
    if "rbi" in t_low or "repo" in t_low:
        return "🏦 బ్యాంకింగ్ (BankNifty), NBFC & రియల్టీ స్టాక్స్‌పై నేరుగా ప్రభావం ఉంటుంది."
    if "war" in t_low or "missile" in t_low or "iran" in t_low or "israel" in t_low:
        return "🛡️ డిఫెన్స్ (HAL, BEL) & ఆయిల్ అప్‌స్ట్రీమ్ స్టాక్స్‌కు మద్దతు; ఏవియేషన్, పెయింట్స్ & మార్కెట్ సెంటిమెంట్‌పై ఒత్తిడి."
    if "crude" in t_low or "oil" in t_low or "opec" in t_low:
        return "🛢️ క్రూడ్ పెరిగితే ONGC/OIL కి లాభం — పెయింట్స్, టైర్లు, OMC & INDIGO పై ఒత్తిడి (పడితే రివర్స్)."
    if "fed" in t_low or "tariff" in t_low or "trump" in t_low:
        return "💻 ఐటీ (TCS, INFY), ఫార్మా ఎగుమతిదారులు & FII ఫ్లోస్‌పై తక్షణ ప్రభావం."
    if "budget" in t_low or "tax" in t_low or "sebi" in t_low:
        return "📊 బ్రోకింగ్, క్యాపిటల్ మార్కెట్స్ & ఇన్‌ఫ్రా/PSU సెక్టార్లలో భారీ వోలటిలిటీ ఉండే అవకాశం."
    if bias > 0:
        return f"🟢 పాజిటివ్ సంకేతం ({cat}) — సంబంధిత స్టాక్/సెక్టార్‌లో బయింగ్ ఆసక్తి పెరగొచ్చు."
    if bias < 0:
        return f"🔴 నెగటివ్ సంకేతం ({cat}) — సంబంధిత స్టాక్/సెక్టార్‌లో సెల్లింగ్ ప్రెషర్ వచ్చే అవకాశం."
    return "⚖️ మార్కెట్ సెంటిమెంట్‌పై గమనించాల్సిన ముఖ్య అప్‌డేట్."


@st.cache_data(ttl=600, show_spinner=False)
def _gemini_polish_news_batch(items_tuple):
    """Raw RSS headlines + snippets ni complete, clear Telugu lo (ticker + detail + market impact) rewrite chestundi (10m cache)."""
    if not items_tuple:
        return {}
    lines = []
    for idx, (stk, title_en, extra_en, is_vv) in enumerate(items_tuple[:22]):
        extra_part = f" | Details: {extra_en[:160]}" if extra_en else ""
        lines.append(f"{idx}. [{stk}] {title_en}{extra_part}")

    prompt = (
        "You are a senior Indian Stock Market (NSE) Telugu financial news editor.\n"
        "Convert each English news item below into clear, COMPLETE, natural Telugu with zero half-sentences.\n"
        "Drop meaningless clickbait, generic share-price pages, or minor admin filings (physical share transfer, postal ballot, board meeting notice) by setting \"keep\": false.\n"
        "Return ONLY a valid JSON array of objects with these exact keys:\n"
        '- "idx": integer index\n'
        '- "keep": boolean (true only if meaningful actionable stock/market news)\n'
        '- "vv_imp": boolean (true ONLY for high-impact Indian market movers: RBI/Repo Rate, Union Budget/Tax, War/Geopolitical crisis, US Fed/Tariffs, Crude Oil/Rupee shock, SEBI major rule, India GDP/Inflation, or huge market crash/rally)\n'
        '- "ticker_te": 1 complete crisp Telugu sentence (max 110 chars, must clearly state WHAT happened & numbers if any — never end with "...")\n'
        '- "detail_te": 2-3 clear sentences in Telugu explaining the full news clearly for an Indian trader\n'
        '- "impact_te": 1 crisp Telugu sentence on Indian market / Nifty / sector / stock impact (Bullish or Bearish)\n\n'
        "News items:\n" + "\n".join(lines)
    )
    ok, res = _call_gemini_api(prompt, json_mode=True)
    if not ok or not res:
        return {}
    try:
        clean_res = res.strip()
        if clean_res.startswith("```"):
            clean_res = _re.sub(r"^```(?:json)?\s*|\s*```$", "", clean_res, flags=_re.S).strip()
        arr = json.loads(clean_res)
        if isinstance(arr, list):
            return {int(x["idx"]): x for x in arr if isinstance(x, dict) and "idx" in x}
    except Exception:
        pass
    return {}


@st.cache_data(ttl=240, show_spinner=False)
def _fetch_market_news_raw(_v=3):
    """Fetches Complete High-Impact Corporate, Indian Macro, Global & V.V. Important News (Weekend-Safe)"""
    now_utc = datetime.now(ZoneInfo("UTC"))
    ist_now = now_ist()
    # Sat / Sun / Mon morning lo 3 days window; migata weekdays lo 2 days window (epudu empty avvakunda)
    is_weekend_like = (ist_now.weekday() >= 5) or (ist_now.weekday() == 0 and ist_now.time() < dt_time(10, 0))
    when_win = "3d" if is_weekend_like else "2d"
    max_age_h = 72.0 if is_weekend_like else 36.0

    queries = {
        "vv_imp": (
            f'("RBI" OR "repo rate" OR "Union Budget" OR "war" OR "missile" OR "airstrike"'
            f' OR "US Fed" OR "Federal Reserve" OR "Trump tariff" OR "Brent crude"'
            f' OR "SEBI" OR "India GDP" OR "India inflation") India OR market when:{when_win}'
        ),
        "india": (
            f'("RBI" OR "SEBI" OR "FII" OR "inflation" OR "GDP" OR "GST"'
            f' OR "Nifty" OR "Sensex" OR "Indian stock market" OR "rupee") when:{when_win}'
        ),
        "global": (
            f'("US Fed" OR "Federal Reserve" OR "Wall Street" OR "Dow Jones" OR "Nasdaq"'
            f' OR "Brent crude" OR "OPEC" OR "US inflation" OR "tariff" OR "gold price") when:{when_win}'
        ),
        "stocks": (
            f'("profit" OR "results" OR "order" OR "contract" OR "USFDA" OR "acquires"'
            f' OR "dividend" OR "buyback" OR "stake" OR "Q1" OR "Q2" OR "Q3" OR "Q4") (NSE OR Sensex OR Nifty) when:{when_win}'
        ),
    }
    out = {"india": [], "global": [], "stocks": [], "vv_imp": []}

    def _parse_feed_xml(xml_bytes, key, limit_n=14, relaxed=False):
        items_by_key = {}
        is_macro_feed = key in ("india", "global", "vv_imp")
        try:
            root = ET.fromstring(xml_bytes)
            for it in root.findall("./channel/item"):
                raw_title = (it.findtext("title") or "").strip()
                clean_t = _clean_en_headline(raw_title).rstrip(" .…")
                if not _is_clear_factual_news(clean_t):
                    continue
                if (not relaxed) and (not _has_real_market_impact(clean_t, is_macro=is_macro_feed)):
                    continue

                tag, bias = _classify_headline(clean_t, is_macro=is_macro_feed)
                stk_sym, is_nse = _extract_stock_from_headline(clean_t)
                is_vv, vv_cat = _detect_vv_imp_category(clean_t)

                if key == "vv_imp" and not is_vv:
                    continue
                if key == "stocks" and (not relaxed) and (not is_nse):
                    continue
                if key == "india" and not is_nse:
                    stk_sym = "🇮🇳 INDIA MKT"
                elif key == "global" and not is_nse:
                    stk_sym = "🌍 GLOBAL"
                elif key == "vv_imp" and not is_nse:
                    stk_sym = vv_cat or "🚨 BREAKING"

                desc_clean = _strip_html_tags(it.findtext("description") or "", clean_t)
                link = (it.findtext("link") or "").strip()
                pub_s = (it.findtext("pubDate") or "").strip()
                age_h = 4.0
                if pub_s:
                    try:
                        dt_p = parsedate_to_datetime(pub_s)
                        if dt_p.tzinfo is None:
                            dt_p = dt_p.replace(tzinfo=ZoneInfo("UTC"))
                        age_h = max(0.1, (now_utc - dt_p.astimezone(ZoneInfo("UTC"))).total_seconds() / 3600.0)
                    except Exception:
                        age_h = 4.0

                if age_h <= max_age_h:
                    is_imp_m = is_vv or _is_most_important_catalyst(
                        tag, clean_t, vol_x=2.5, day_c=2.5, age_h=min(age_h, 12.0), is_macro=is_macro_feed
                    )
                    dedup_k = stk_sym if (key == "stocks" and is_nse) else clean_t[:38].lower()
                    if dedup_k in items_by_key:
                        if age_h < items_by_key[dedup_k]["age_h"]:
                            items_by_key[dedup_k]["age_h"] = round(age_h, 1)
                        continue

                    extra_pts = []
                    if desc_clean:
                        for seg in desc_clean.split(" • "):
                            if seg.lower()[:30] not in clean_t.lower():
                                extra_pts.append(seg)

                    items_by_key[dedup_k] = {
                        "stock": stk_sym,
                        "is_nse": is_nse,
                        "title_en": clean_t,
                        "extra_en": extra_pts[:2],
                        "details_en_str": ". ".join(extra_pts[:2]),
                        "link": link,
                        "age_h": round(age_h, 1),
                        "tag": vv_cat if is_vv else tag,
                        "bias": bias,
                        "is_imp": is_imp_m,
                        "vv_imp": is_vv,
                        "vv_cat": vv_cat,
                    }
                    if len(items_by_key) >= limit_n:
                        break
        except Exception:
            pass
        items_list = list(items_by_key.values())
        items_list.sort(key=lambda x: (0 if x.get("vv_imp") else (1 if x.get("is_imp") else 2), x["age_h"]))
        return items_list

    def _pull_rss(key, q_str, limit_n=14):
        try:
            q = urllib.parse.quote(q_str)
            url = f"https://news.google.com/rss/search?q={q}&hl=en-IN&gl=IN&ceid=IN:en"
            r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=6.0)
            if r.status_code == 200 and r.content:
                return key, _parse_feed_xml(r.content, key, limit_n=limit_n, relaxed=False)
        except Exception:
            pass
        return key, []

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        futs = [ex.submit(_pull_rss, k, q, 14) for k, q in queries.items()]
        for f in concurrent.futures.as_completed(futs):
            try:
                k, lst = f.result()
                out[k] = lst
            except Exception:
                pass

    # Fallback Direct RSS Feeds (Google News slow ayina leda weekend lo empty vachina direct ET / Mint feeds)
    total_found = sum(len(out[k]) for k in ("vv_imp", "india", "global", "stocks"))
    if total_found < 5:
        fb_urls = [
            ("india", "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms"),
            ("stocks", "https://economictimes.indiatimes.com/markets/stocks/rssfeeds/2146842.cms"),
            ("india", "https://www.livemint.com/rss/markets"),
        ]
        for fb_k, fb_u in fb_urls:
            try:
                rf = requests.get(fb_u, headers={"User-Agent": "Mozilla/5.0"}, timeout=5.5)
                if rf.status_code == 200 and rf.content:
                    fb_items = _parse_feed_xml(rf.content, fb_k, limit_n=10, relaxed=True)
                    if fb_items:
                        out[fb_k].extend(fb_items)
            except Exception:
                continue

    # Polish Top Priority items via Gemini for complete, crisp Telugu
    polish_pool = []
    seen_en = set()
    for k in ("vv_imp", "stocks", "india", "global"):
        cap_k = 8 if k in ("vv_imp", "stocks") else 6
        for it in out[k][:cap_k]:
            ek = it["title_en"][:45].lower()
            if ek not in seen_en:
                seen_en.add(ek)
                polish_pool.append(it)

    ai_tuple = tuple(
        (it["stock"], it["title_en"], it.get("details_en_str", ""), bool(it.get("vv_imp")))
        for it in polish_pool[:20]
    )
    ai_map = _gemini_polish_news_batch(ai_tuple)
    ai_by_en = {}
    for idx_p, it in enumerate(polish_pool[:20]):
        if idx_p in ai_map:
            ai_by_en[it["title_en"]] = ai_map[idx_p]

    fallback_en = []
    for k in ("vv_imp", "india", "global", "stocks"):
        for it in out[k]:
            if it["title_en"] not in ai_by_en:
                fallback_en.append(it["title_en"])
                if it.get("details_en_str"):
                    fallback_en.append(it["details_en_str"])
    te_dict = _translate_batch_to_telugu(fallback_en) if fallback_en else {}

    for k in ("vv_imp", "india", "global", "stocks"):
        cleaned_list = []
        for it in out[k]:
            ai_obj = ai_by_en.get(it["title_en"])
            if ai_obj is not None:
                if ai_obj.get("keep") is False and len(out[k]) > 3:
                    continue
                t_te = str(ai_obj.get("ticker_te") or "").strip()
                d_te = str(ai_obj.get("detail_te") or "").strip()
                imp_te = str(ai_obj.get("impact_te") or "").strip()
                if ai_obj.get("vv_imp") is True:
                    it["vv_imp"] = True
                    it["is_imp"] = True
                    if not it.get("vv_cat"):
                        it["vv_cat"] = "🚨 V.V. IMPORTANT"
                it["title"] = t_te or te_dict.get(it["title_en"], it["title_en"])
                it["ticker_te"] = it["title"]
                it["details_te"] = d_te or it["title"]
                it["impact_te"] = imp_te or _default_market_impact_te(it)
            else:
                t_te = str(te_dict.get(it["title_en"], it["title_en"])).rstrip(" .…")
                d_te = te_dict.get(it.get("details_en_str", ""), "") if it.get("details_en_str") else ""
                it["title"] = t_te
                it["ticker_te"] = t_te
                it["details_te"] = d_te or t_te
                it["impact_te"] = _default_market_impact_te(it)
            cleaned_list.append(it)
        out[k] = cleaned_list

    return out


def fetch_indian_and_global_market_news():
    """Builds Clean, Complete-Meaning Scrolling Flash Ticker + V.V. Important & Top 5 News Lists"""
    base_news = _fetch_market_news_raw()
    out = dict(base_news)

    flash_parts = []
    seen_txt = set()

    def _add_flash(badge_html, te_line, age_h):
        clean_l = str(te_line or "").strip()
        if len(clean_l) < 12 or clean_l.endswith(("...", "…")):
            return
        k = clean_l[:32].lower()
        if k in seen_txt:
            return
        seen_txt.add(k)
        flash_parts.append(
            f"{badge_html} <b style='color:#ffd700;'>{_html.escape(clean_l)}</b> "
            f"<span style='color:#79c0ff;font-size:12px;'>({float(age_h):.1f}గం. క్రితం)</span>"
        )

    # 1. V.V. Important Breaking Macro News First
    for vp in out.get("vv_imp", [])[:4]:
        v_cat = vp.get("vv_cat") or "🚨 V.V.IMP"
        v_col = "#3fb950" if vp.get("bias", 0) > 0 else ("#ff5252" if vp.get("bias", 0) < 0 else "#ffd700")
        _add_flash(f"<span style='color:{v_col};font-weight:bold;'>[{_html.escape(v_cat)}]</span>", vp.get("ticker_te") or vp.get("title"), vp.get("age_h", 1.0))

    # 2. Live Stock Catalyst Flashes (Block any share-price / chart / truncated junk)
    _te_junk = ("షేర్ ధర", "స్టాక్ ధర", "ప్రత్యక్షప్రసార", "ధర & చార్ట్", "కీలక గణాంకాలు", "ఫిజికల్ షేర్", "...")
    for sf in _SS.get("latest_stock_flash_te", [])[:4]:
        if not any(tj in str(sf) for tj in _te_junk):
            flash_parts.append(sf)

    # 3. Clean Corporate Stock News (Q-Results, Orders, Approvals — Complete Sentences Only)
    for sp in out.get("stocks", [])[:6]:
        stk_lbl = sp.get("stock", "NSE")
        if sp.get("bias", 0) > 0:
            b_html = f"<span style='color:#3fb950;font-weight:bold;'>[📈 {stk_lbl} • 🟢 పాజిటివ్]</span>"
        elif sp.get("bias", 0) < 0:
            b_html = f"<span style='color:#ff5252;font-weight:bold;'>[📉 {stk_lbl} • 🔴 నెగటివ్]</span>"
        else:
            b_html = f"<span style='color:#00BFFF;font-weight:bold;'>[🏢 {stk_lbl}]</span>"
        _add_flash(b_html, sp.get("ticker_te") or sp.get("title"), sp.get("age_h", 1.0))

    # 4. Indian & Global Macro News
    all_macro = [it for it in (out.get("india", []) + out.get("global", [])) if it.get("age_h", 99) <= 24.0]
    all_macro.sort(key=lambda x: (0 if x.get("vv_imp") else (1 if x.get("is_imp") else 2), x.get("age_h", 99.0)))
    for mp in all_macro[:5]:
        if mp.get("bias", 0) > 0:
            b_html = "<span style='color:#3fb950;font-weight:bold;'>[🌍 మార్కెట్ • 🟢 పాజిటివ్]</span>"
        elif mp.get("bias", 0) < 0:
            b_html = "<span style='color:#ff5252;font-weight:bold;'>[🌍 మార్కెట్ • 🔴 నెగటివ్]</span>"
        else:
            b_html = "<span style='color:#00BFFF;font-weight:bold;'>[🇮🇳 మార్కెట్ అప్‌డేట్]</span>"
        _add_flash(b_html, mp.get("ticker_te") or mp.get("title"), mp.get("age_h", 1.0))

    out["flash_ticker"] = " &nbsp;&nbsp;&nbsp;✦&nbsp;&nbsp;&nbsp; ".join(flash_parts)
    return out


def render_news_alert_popup_overlay():
    """
    Top-Right Detailed Telugu News Popup Engine:
    1. Every day 8:00 AM – 9:15 AM IST: Auto-pops up EVERY 10 MINUTES with Top 5 Most Important Pre-Market News in detailed Telugu.
    2. Indian Market Time (9:15 AM – 3:30 PM IST, Mon–Fri): Auto-pops up whenever V.V. Important News (RBI Repo Rate, Budget, War, US Fed, Crude, SEBI, Tariffs) breaks.
    3. Adds a persistent toggle button on the Top Status Bar so you can minimize/reopen anytime.
    """
    import streamlit.components.v1 as _comp
    now_dt = now_ist()
    now_t = now_dt.time()
    m_news = fetch_indian_and_global_market_news()

    # Combine & deduplicate all important news items
    all_pool = []
    seen_k = set()
    for bucket_k in ("vv_imp", "india", "global", "stocks"):
        for it in m_news.get(bucket_k, []):
            k = str(it.get("title_en", ""))[:40].lower()
            if k and k not in seen_k:
                seen_k.add(k)
                all_pool.append(it)

    all_pool.sort(key=lambda x: (0 if x.get("vv_imp") else (1 if x.get("is_imp") else 2), float(x.get("age_h", 24.0))))

    vv_live_list = [x for x in all_pool if x.get("vv_imp") and float(x.get("age_h", 24.0)) <= 6.0][:5]
    top5_morning_list = all_pool[:5]

    is_morning_window = (dt_time(8, 0) <= now_t < dt_time(9, 15))
    is_mkt_window = is_market_open()

    auto_popup = False
    popup_slot = ""
    popup_title = "📰 ముఖ్య మార్కెట్ వార్తలు (Top 5)"
    accent_border = "#ffd700"
    btn_label = f"📰 Top 5 News"
    btn_grad = "linear-gradient(90deg,#1d4ed8,#0369a1)"
    display_items = top5_morning_list

    if is_morning_window and top5_morning_list:
        auto_popup = True
        slot_min = (now_dt.minute // 10) * 10
        popup_slot = f"MORN_{now_dt.strftime('%Y-%m-%d_%H')}_{slot_min:02d}"
        popup_title = f"🌅 Pre-Market Top 5 ముఖ్య వార్తలు ({now_dt.strftime('%I:%M %p')} • ప్రతి 10 ని.లకు)"
        accent_border = "#38bdf8"
        btn_label = "🌅 Top 5 News"
        btn_grad = "linear-gradient(90deg,#0284c7,#2563eb)"
        display_items = top5_morning_list
    elif is_mkt_window and vv_live_list:
        auto_popup = True
        vv_sig = "|".join(x.get("title_en", "")[:24] for x in vv_live_list[:3])
        popup_slot = f"VVIMP_{now_dt.strftime('%Y-%m-%d')}_{abs(hash(vv_sig)) % 100000}"
        popup_title = f"🚨 V.V. IMPORTANT BREAKING NEWS ({len(vv_live_list)}) — ఇండియన్ మార్కెట్ అలర్ట్"
        accent_border = "#ef4444"
        btn_label = f"🚨 V.V.IMP ({len(vv_live_list)})"
        btn_grad = "linear-gradient(90deg,#dc2626,#b91c1c)"
        display_items = vv_live_list
    elif vv_live_list:
        popup_slot = f"IDLE_VV_{now_dt.strftime('%Y-%m-%d')}"
        popup_title = f"🚨 V.V. Important & Top 5 మార్కెట్ వార్తలు"
        accent_border = "#ffd700"
        btn_label = f"🚨 News ({len(top5_morning_list)})"
        btn_grad = "linear-gradient(90deg,#7c3aed,#1d4ed8)"
        display_items = top5_morning_list

    if not display_items:
        return

    cards_html = ""
    for idx_n, it in enumerate(display_items, start=1):
        bias = int(it.get("bias", 0))
        b_col = "#22c55e" if bias > 0 else ("#ef4444" if bias < 0 else "#38bdf8")
        b_txt = "🟢 పాజిటివ్" if bias > 0 else ("🔴 నెగటివ్" if bias < 0 else "🟡 న్యూట్రల్")
        cat_tag = it.get("vv_cat") or it.get("tag") or "📰 Market"
        stk_tag = it.get("stock", "")
        hl_te = _html.escape(str(it.get("title", "")))
        dtl_te = _html.escape(str(it.get("details_te", "")))
        imp_te = _html.escape(str(it.get("impact_te") or _default_market_impact_te(it)))
        age_s = f"{float(it.get('age_h', 1.0)):.1f}గం. క్రితం"
        lnk = str(it.get("link") or "#")
        vv_pill = "<span style='background:#dc2626;color:#fff;padding:1px 6px;border-radius:10px;font-size:9.5px;font-weight:800;'>🚨 V.V.IMP</span> " if it.get("vv_imp") else ""
        stk_pill = f"<span style='background:#1e293b;color:#38bdf8;padding:1px 6px;border-radius:4px;font-size:10px;font-weight:800;font-family:monospace;'>{_html.escape(stk_tag)}</span> " if stk_tag and stk_tag not in cat_tag else ""
        dtl_block = f"<div style='font-size:11.5px;color:#cbd5e1;margin-top:4px;line-height:1.5;'>{dtl_te}</div>" if (dtl_te and dtl_te[:28] != hl_te[:28]) else ""

        cards_html += (
            f"<div style='background:#161b22;border:1.5px solid {b_col};border-radius:8px;padding:9px 11px;margin-top:8px;'>"
            f"<div style='display:flex;justify-content:space-between;align-items:center;gap:4px;flex-wrap:wrap;'>"
            f"<span><b style='color:#ffd700;font-size:11.5px;'>#{idx_n}</b> {vv_pill}{stk_pill}"
            f"<span style='background:#21262d;color:#ffd700;padding:1px 6px;border-radius:4px;font-size:10px;font-weight:700;'>{_html.escape(cat_tag)}</span></span>"
            f"<span style='font-size:10px;font-weight:800;color:{b_col};'>{b_txt} &nbsp;•&nbsp; <span style='color:#79c0ff;'>🕒 {age_s}</span></span>"
            f"</div>"
            f"<div style='font-size:13px;font-weight:800;color:#ffffff;margin-top:5px;line-height:1.45;'>📰 {hl_te}</div>"
            f"{dtl_block}"
            f"<div style='font-size:11px;color:#79c0ff;background:rgba(56,189,248,0.08);border-left:3px solid {b_col};padding:4px 8px;border-radius:0 4px 4px 0;margin-top:5px;line-height:1.45;'>"
            f"<b>📊 మార్కెట్ ప్రభావం:</b> {imp_te}</div>"
            f"<div style='text-align:right;margin-top:4px;'><a href='{lnk}' target='_blank' style='color:#58a6ff;font-size:11px;font-weight:700;text-decoration:none;'>🔗 పూర్తి వార్త చదవండి ↗</a></div>"
            f"</div>"
        )

    popup_inner_html = (
        f"<div style='display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid #30363d;padding-bottom:7px;gap:6px;'>"
        f"<span style='color:#ffd700;font-weight:900;font-size:12.5px;'>{popup_title}</span>"
        f"<button type='button' id='vv-news-x-btn' style='cursor:pointer;background:#dc2626;color:#fff;padding:2px 9px;border-radius:6px;font-size:12.5px;font-weight:900;border:1px solid #ef4444;touch-action:manipulation;' title='Close'>✖</button>"
        f"</div>"
        f"<div id='vv-news-scroll' style='max-height:66vh;overflow-y:auto;padding-right:3px;'>{cards_html}</div>"
    )

    run_ver = str(int(time.time() * 1000))
    _comp.html(
        f"""<!-- vv_news_{run_ver} -->
        <script>
        (function() {{
            const parentWin = window.parent;
            const parentDoc = parentWin.document;
            const curSlot = {json.dumps(popup_slot)};
            const autoOpen = {json.dumps(auto_popup)};
            const runVer = {json.dumps(run_ver)};
            const innerHtml = {json.dumps(popup_inner_html)};
            const borderCol = {json.dumps(accent_border)};
            const btnLabel = {json.dumps(btn_label)};
            const btnGrad = {json.dumps(btn_grad)};

            function isNewsDismissed() {{
                try {{
                    return (parentWin._dismissedNewsSlot === curSlot) || (parentWin.sessionStorage.getItem('dismissed_news_slot') === curSlot);
                }} catch (e) {{
                    return parentWin._dismissedNewsSlot === curSlot;
                }}
            }}

            function setNewsDismissed(val) {{
                parentWin._dismissedNewsSlot = val ? curSlot : '';
                try {{
                    if (val) parentWin.sessionStorage.setItem('dismissed_news_slot', curSlot);
                    else parentWin.sessionStorage.removeItem('dismissed_news_slot');
                }} catch (e) {{}}
            }}

            function ensureNewsUI() {{
                const leftGrp = parentDoc.getElementById('live-left-group');
                let btn = parentDoc.getElementById('vv-imp-news-btn');
                if (!btn && leftGrp) {{
                    btn = parentDoc.createElement('button');
                    btn.type = 'button';
                    btn.id = 'vv-imp-news-btn';
                    btn.style.cssText = 'cursor:pointer;border:1.5px solid #ffd700;color:#ffffff;padding:2px 9px;border-radius:5px;font-weight:800;font-size:12px;white-space:nowrap;box-shadow:0 0 8px rgba(56,189,248,0.45);user-select:none;touch-action:manipulation;display:inline-flex;align-items:center;';
                    leftGrp.appendChild(btn);
                }}

                let pop = parentDoc.getElementById('vv-imp-news-popup');
                if (!pop) {{
                    pop = parentDoc.createElement('div');
                    pop.id = 'vv-imp-news-popup';
                    pop.style.cssText = 'position:fixed;top:44px;right:18px;width:430px;max-width:94vw;background:rgba(11,14,20,0.98);border:2px solid #ffd700;border-radius:12px;padding:11px 13px;z-index:999998;box-shadow:0 12px 32px rgba(0,0,0,0.88);font-family:Inter,"Noto Sans Telugu",sans-serif;display:none;';
                    parentDoc.body.appendChild(pop);
                }}

                const showManual = !!parentWin._vvNewsManualOpen;
                const showAuto = !showManual && autoOpen && curSlot && !isNewsDismissed();
                const shouldShow = showManual || showAuto;

                if (btn) {{
                    btn.style.background = btnGrad;
                    btn.innerHTML = shouldShow ? (btnLabel + ' ▾') : (btnLabel + ' ▴');
                    const toggleFn = function(e) {{
                        if (e) {{ e.preventDefault(); e.stopPropagation(); }}
                        if (shouldShow) {{
                            parentWin._vvNewsManualOpen = false;
                            setNewsDismissed(true);
                        }} else {{
                            parentWin._vvNewsManualOpen = true;
                        }}
                        ensureNewsUI();
                    }};
                    btn.onclick = toggleFn;
                    btn.ontouchend = toggleFn;
                }}

                if (pop) {{
                    pop.style.borderColor = borderCol;
                    if (!shouldShow) {{
                        pop.style.setProperty('display', 'none', 'important');
                    }} else {{
                        if (pop.getAttribute('data-ver') !== runVer) {{
                            const oldSc = pop.querySelector('#vv-news-scroll');
                            const oldTop = oldSc ? oldSc.scrollTop : 0;
                            pop.innerHTML = innerHtml;
                            pop.setAttribute('data-ver', runVer);
                            const newSc = pop.querySelector('#vv-news-scroll');
                            if (newSc && oldTop > 0) newSc.scrollTop = oldTop;
                        }}
                        const xBtn = pop.querySelector('#vv-news-x-btn');
                        if (xBtn) {{
                            const closeFn = function(e) {{
                                if (e) {{ e.preventDefault(); e.stopPropagation(); }}
                                parentWin._vvNewsManualOpen = false;
                                setNewsDismissed(true);
                                ensureNewsUI();
                            }};
                            xBtn.onclick = closeFn;
                            xBtn.ontouchend = closeFn;
                        }}
                        pop.style.setProperty('display', 'block', 'important');
                    }}
                }}
            }}

            ensureNewsUI();
            setTimeout(ensureNewsUI, 250);
            setTimeout(ensureNewsUI, 700);
        }})();
        </script>
        """,
        height=0,
    )


def render_market_news_hub(df_all_stocks, processed_charts, df_strategy_stocks=None, watchlist_mode_name=""):
    """
    Multi-Purpose News & Strategy Hub:
      • Default '🎯 Strategy' Option (index=5): Displays the exact stocks from the user's currently selected strategy
        with Left 30% Mini-Chart + Right 70% Full News, Q-Results & Technical Levels!
      • Other 5 Options: Scans the full market across 24 Hours (All High-Impact, Most Important, Q-Results, Latest Time-Wise, Order Wins).
    """
    # Automatically grab `df_stocks_display` & `watchlist_mode` from caller (`render_live_ui`) if not passed explicitly
    if df_strategy_stocks is None:
        try:
            caller_locals = _inspect.currentframe().f_back.f_locals
            df_strategy_stocks = caller_locals.get("df_stocks_display")
            if not watchlist_mode_name:
                watchlist_mode_name = str(caller_locals.get("watchlist_mode", ""))
        except Exception:
            df_strategy_stocks = df_all_stocks

    filter_options = [
        "🔥 All High-Impact (24h)",
        "🚨 Most Important Only (24h)",
        "🌍 Domino & Crisis Matrix (24h)",
        "📊 Q-Results Only (24h)",
        "⚡ Latest Time-Wise (24h)",
        "📰 Order Wins & Approvals (24h)",
        "🎯 Strategy",
    ]
    news_cat_pick = st.radio(
        "🔎 24-Hour News & Strategy Filter:",
        filter_options,
        index=6,  # 🎯 Strategy remains Default
        horizontal=True,
        key="pro_news_cat_filter_v7",
    )

    # 🔥 Add this block right below `news_cat_pick = st.radio(...)`:
    if news_cat_pick == "🌍 Domino & Crisis Matrix (24h)":
        _, dom_feed = run_domino_crisis_engine(df_all_stocks, processed_charts)
        if dom_feed:
            dom_buy = [r for r in dom_feed if "BUY" in r["Signal"]]
            dom_sell = [r for r in dom_feed if "SELL" in r["Signal"]]
            if dom_buy:
                st.markdown(render_news_catalyst_banner(dom_buy, banner_title="🟢 DOMINO BENEFICIARIES & SYMPATHY WINNERS (#1 BUY RADAR)"), unsafe_allow_html=True)
            if dom_sell:
                st.markdown(render_news_catalyst_banner(dom_sell, banner_title="🔴 DOMINO VICTIMS & 3x VOL INSIDER PANIC (INSTANT SHORT RADAR)"), unsafe_allow_html=True)
        else:
            st.info("ℹ️ ప్రస్తుతం 24 గంటల్లో Domino Crisis లేదా 3x VolX Insider Panic సిగ్నల్స్ ఏవీ లేవు.")
        return

    # =========================================================
    # 🎯 MODE 1: STRATEGY VIEW (DEFAULT) — Shows Selected Strategy Stocks with Charts + Full Details
    # =========================================================
    if news_cat_pick == "🎯 Strategy":
        strat_records = _build_strategy_news_feed_records(
            df_strategy_stocks, processed_charts
        )
        if strat_records:
            buy_recs = [r for r in strat_records if "BUY" in r["Signal"]]
            sell_recs = [r for r in strat_records if "SELL" in r["Signal"]]
            wl_lbl = f" ({watchlist_mode_name})" if watchlist_mode_name else ""

            if buy_recs:
                st.markdown(
                    render_news_catalyst_banner(
                        buy_recs,
                        banner_title=f"🟢 POSITIVE / BUY — 🎯 సెలెక్ట్ చేసిన స్ట్రాటజీ స్టాక్స్ పూర్తి విశ్లేషణ{wl_lbl}",
                    ),
                    unsafe_allow_html=True,
                )
            if sell_recs:
                st.markdown(
                    render_news_catalyst_banner(
                        sell_recs,
                        banner_title=f"🔴 NEGATIVE / SELL — 🎯 సెలెక్ట్ చేసిన స్ట్రాటజీ స్టాక్స్ పూర్తి విశ్లేషణ{wl_lbl}",
                    ),
                    unsafe_allow_html=True,
                )
        else:
            st.info(
                "ℹ️ ప్రస్తుతం మీరు సెలెక్ట్ చేసిన స్ట్రాటజీలో స్టాక్స్ ఏవీ లేవు. కుడివైపు మరో స్ట్రాటజీ టిక్ చేయండి లేదా పైన ఉన్న 24h న్యూస్ ఫిల్టర్లను క్లిక్ చేయండి."
            )
        return

    # =========================================================
    # 🌍 MODE 2: 24-HOUR MARKET-WIDE NEWS FILTERS (5 OPTIONS)
    # =========================================================
    cat_code = "ALL"
    if "Most Important" in news_cat_pick:
        cat_code = "IMP"
    elif "Q-Results" in news_cat_pick:
        cat_code = "QRES"
    elif "Latest Time-Wise" in news_cat_pick:
        cat_code = "LATEST"
    elif "Order Wins" in news_cat_pick:
        cat_code = "ORDER"

    m_news = fetch_indian_and_global_market_news()
    _, stock_feed = run_news_vol_price_strategy(
        df_all_stocks,
        processed_charts,
        min_volx=1.3,
        min_move_pct=0.75,
        cat_filter=cat_code,
    )

    stk_lu = {}
    if df_all_stocks is not None and not df_all_stocks.empty:
        stk_lu = (
            df_all_stocks.drop_duplicates(subset=["T"])
            .set_index("T")
            .to_dict("index")
        )

    if stock_feed:
        st.markdown(render_news_catalyst_banner(stock_feed), unsafe_allow_html=True)

    raw_stocks_list = m_news.get("stocks", [])
    filtered_corp_stocks = []
    for it in raw_stocks_list:
        s_n = str(it.get("stock", "")).strip()
        s_d = stk_lu.get(s_n)
        s_vx = float(s_d.get("VolX", 1.5)) if s_d is not None else 1.5
        s_dc = float(s_d.get("Day_C", 1.0)) if s_d is not None else 1.0

        if s_d is not None and s_vx < 1.2 and abs(s_dc) < 0.75:
            continue

        age_v = float(it.get("age_h", 12.0))
        if age_v > 24.0:
            continue
        tag_v = str(it.get("tag", ""))
        is_imp_v = _is_most_important_catalyst(
            tag_v, it.get("title_en", ""), s_vx, s_dc, age_v, is_macro=False
        )
        is_q_v = "Q-Results" in tag_v or any(
            w in str(it.get("title_en", "")).lower()
            for w in ("q1", "q2", "q3", "q4", "profit", "revenue", "ebitda", "results")
        )
        if cat_code == "IMP" and not is_imp_v:
            continue
        if cat_code == "QRES" and not is_q_v:
            continue
        if cat_code == "ORDER" and not any(
            k in tag_v for k in ("Order-Win", "Regulatory", "Expansion", "Corp-Action", "Institutional")
        ):
            continue

        it_copy = dict(it)
        it_copy["is_imp"] = is_imp_v
        filtered_corp_stocks.append(it_copy)

    if cat_code == "LATEST":
        filtered_corp_stocks.sort(key=lambda x: x.get("age_h", 99.0))
    else:
        filtered_corp_stocks.sort(
            key=lambda x: (0 if x.get("is_imp") else 1, x.get("age_h", 99.0))
        )

    q_nse_fts = [
        f"{it['stock']}.NS"
        for it in filtered_corp_stocks
        if f"{it['stock']}.NS" not in processed_charts
    ]
    if q_nse_fts:
        extra_q_5m = fetch_cached_5m_data(q_nse_fts)
        if not extra_q_5m.empty:
            for q_ft in q_nse_fts:
                try:
                    raw_q = (
                        extra_q_5m[q_ft]
                        if isinstance(extra_q_5m.columns, pd.MultiIndex)
                        else extra_q_5m
                    )
                    processed_charts[q_ft] = process_5m_data(raw_q)
                except Exception:
                    pass

    def _build_pro_news_table(
        items, box_title, accent_col, hdr_grad, with_mini_chart=True
    ):
        if not items:
            return ""
        rows = ""
        seen_keys = set()
        for it in items:
            stk_name = str(it.get("stock", "MARKET")).strip()
            t_en_raw = str(it.get("title_en", ""))
            dedup_id = (
                stk_name
                if (
                    stk_name not in ("NSE CORP", "🇮🇳 INDIA MKT", "🌍 GLOBAL", "MARKET")
                )
                else t_en_raw[:40].lower()
            )
            if dedup_id in seen_keys:
                continue
            seen_keys.add(dedup_id)

            imp_Top_pill = (
                "<span class='pro-pill-imp'>🔥 MOST IMPORTANT</span> "
                if it.get("is_imp")
                else ""
            )
            if it["bias"] > 0:
                imp_pill = "<span class='pro-pill-buy'>🟢 పాజిటివ్ ఇంపాక్ట్ (Bullish)</span>"
            elif it["bias"] < 0:
                imp_pill = "<span class='pro-pill-sell'>🔴 నెగటివ్ ఇంపాక్ట్ (Bearish)</span>"
            else:
                imp_pill = "<span class='pro-pill-neut'>🟡 మార్కెట్ ఇంపాక్ట్</span>"

            t_te = _html.escape(it.get("title", ""))
            dtl_te = _html.escape(it.get("details_te", ""))
            t_en = _html.escape(t_en_raw)

            s_d = stk_lu.get(stk_name)
            df_5m_stk = processed_charts.get(f"{stk_name}.NS", pd.DataFrame())
            has_chart = (it.get("is_nse") or s_d is not None) and (
                not df_5m_stk.empty
            )

            price_chip = ""
            mkt_ctx_html = ""
            s_dc, s_vx = 0.0, 1.0
            if s_d is not None:
                s_p, s_dc, s_vx = (
                    float(s_d["P"]),
                    float(s_d["Day_C"]),
                    float(s_d["VolX"]),
                )
                s_vw = float(s_d.get("VWAP", s_p))
                s_h52 = float(s_d.get("High52W", s_p))
                dc_col = "#3fb950" if s_dc >= 0 else "#f85149"
                vw_txt = "VWAP పైన బుల్లిష్‌గా" if s_p >= s_vw else "VWAP కింద బేరిష్‌గా"
                price_chip = (
                    f"<span class='pro-meta-chip'>₹{s_p:,.2f} <span"
                    f" style='color:{dc_col};'>({s_dc:+.2f}%)</span> | Vol:"
                    f" {s_vx:.1f}x</span>"
                )
                mkt_ctx_html = (
                    f"<div class='pro-news-mkt'>📊 <b>{stk_name}</b> లైవ్ టెక్నికల్ రియాక్షన్:"
                    f" ప్రస్తుతం ₹{s_p:,.2f} ({s_dc:+.2f}%) వద్ద, వాల్యూమ్"
                    f" <b>{s_vx:.1f}x</b> తో {vw_txt} (VWAP: ₹{s_vw:.1f}, 52W High:"
                    f" ₹{s_h52:.1f}) ట్రేడ్ అవుతోంది.</div>"
                )

            qres_html = ""
            if with_mini_chart and (it.get("is_nse") or s_d is not None):
                if "Q-Results" in str(it.get("tag", "")) or any(w in t_en_raw.lower() for w in ("q1", "q2", "q3", "q4", "profit", "revenue", "ebitda", "results", "quarter")):
                    qres_html = fetch_pro_qresults_summary(stk_name, t_en_raw, it["bias"], s_dc, s_vx)

            dtl_html = (
                f"<div class='pro-news-dtl'>🔹 <b>ముఖ్యాంశాలు:</b> {dtl_te}</div>"
                if (dtl_te and dtl_te[:25] not in t_te)
                else ""
            )

            if with_mini_chart:
                if has_chart or it.get("is_nse") or s_d is not None:
                    left_cell = _build_inline_mini_chart_html(
                        stk_name, s_d, df_5m_stk, it.get("tag", "")
                    )
                else:
                    left_cell = (
                        "<div class='mc-inline-card'"
                        " style='min-height:185px;display:flex;flex-direction:column;justify-content:center;align-items:center;'>"
                        "<span class='pro-stk-badge'"
                        f" style='color:#e6edf3 !important;'>{_html.escape(stk_name)}</span>"
                        "<span style='color:#8b949e;font-size:11px;margin-top:6px;'>కార్పొరేట్"
                        " ప్రకటన</span></div>"
                    )
                rows += (
                    f"<tr><td style='width:30%;'>{left_cell}</td><td style='width:70%;'"
                    f" title='{t_en}'><div class='pro-matter-box'><div><div"
                    " class='pro-meta-strip'><span"
                    f" class='pro-stk-badge'>{_html.escape(stk_name)}</span>{imp_Top_pill}{imp_pill}<span"
                    f" class='pro-cat-tag'>{it.get('tag', '')}</span>{price_chip}"
                    f"<span class='pro-time-badge'>🕒 {it['age_h']}గం. క్రితం</span></div><div class='pro-news-hl'>📰"
                    f" {t_te}</div>{qres_html}{dtl_html}{mkt_ctx_html}</div><div"
                    f" style='margin-top:8px;text-align:right;'><a href='{it['link']}'"
                    " target='_blank'"
                    " style='color:#58a6ff;font-size:12px;text-decoration:none;font-weight:700;'>🔗"
                    f" పూర్తి వార్త లింక్ ({t_en[:60]}...) ↗</a></div></div></td></tr>"
                )
            else:
                rows += (
                    "<tr><td style='width:20%;'>"
                    f"{imp_Top_pill}{imp_pill}<br><span class='pro-cat-tag'"
                    f" style='margin-top:6px;'>{it.get('tag', '')}</span>"
                    "<div style='color:#79c0ff;font-weight:bold;font-size:11.5px;margin-top:6px;'>🕒"
                    f" {it['age_h']}గం. క్రితం</div>"
                    "</td>"
                    f"<td style='width:80%;' title='{t_en}'>"
                    f"<div class='pro-news-hl'>📰 {t_te}</div>"
                    f"{dtl_html}{mkt_ctx_html}"
                    f"<div style='margin-top:5px;'><a href='{it['link']}'"
                    " target='_blank'"
                    " style='color:#58a6ff;font-size:11.5px;text-decoration:none;font-weight:600;'>🔗"
                    f" పూర్తి వార్త లింక్ ({t_en[:65]}...) ↗</a></div>"
                    "</td></tr>"
                )

        if with_mini_chart:
            thead_html = (
                "<tr><th style='width:30%;'>📈 లైవ్ మినీ చార్ట్ (5m INTRADAY)</th><th"
                " style='width:70%;'>📢 కంపెనీ క్వార్టర్లీ రిజల్ట్స్ (🔥 Most Important First • 🕒 24h Time-Wise Order)</th></tr>"
            )
        else:
            thead_html = (
                "<tr><th style='width:20%;'>ఇంపార్టెన్స్ & సమయం</th><th"
                " style='width:80%;'>📢 హై-ఇంపాక్ట్ వార్త & మార్కెట్ విశ్లేషణ"
                " (🔥 Most Important First • 🕒 24h Time-Wise)</th></tr>"
            )

        return (
            "<div class='pro-news-wrap'><div class='pro-news-hdr'"
            f" style='background:{hdr_grad};border-left:4px solid"
            f" {accent_col};'><span>{box_title}</span><span"
            " style='font-size:12px;color:#c9d1d9;background:#161b22;padding:2px"
            " 9px;border-radius:12px;border:1px solid"
            f" #30363d;'>{len(seen_keys)} వార్తలు</span></div><table"
            f" class='pro-news-table'><thead>{thead_html}</thead><tbody>{rows}</tbody></table></div>"
        )

    if filtered_corp_stocks:
        st.markdown(
            _build_pro_news_table(
                filtered_corp_stocks,
                "🏢 24h క్వార్టర్లీ రిజల్ట్స్ (Q-Results) & ముఖ్య కార్పొరేట్ ప్రకటనలు (🔥 Most Important First • 🕒 Time-Wise)",
                "#2ea043",
                "linear-gradient(90deg, #112a1c 0%, #0d1117 100%)",
                with_mini_chart=True,
            ),
            unsafe_allow_html=True,
        )

    if cat_code in ("ALL", "IMP", "LATEST"):
        india_list = list(m_news.get("india", []))
        global_list = list(m_news.get("global", []))
        if cat_code == "IMP":
            india_list = [x for x in india_list if x.get("is_imp")]
            global_list = [x for x in global_list if x.get("is_imp")]
        elif cat_code == "LATEST":
            india_list.sort(key=lambda x: x.get("age_h", 99.0))
            global_list.sort(key=lambda x: x.get("age_h", 99.0))

        if india_list:
            st.markdown(
                _build_pro_news_table(
                    india_list,
                    "🇮🇳 ఇండియన్ స్టాక్ మార్కెట్‌పై ప్రభావం చూపే ముఖ్య వార్తలు (24h • 🔥 Most Important First • 🕒 Time-Wise)",
                    "#38bdf8",
                    "linear-gradient(90deg, #0f2942 0%, #0d1117 100%)",
                    with_mini_chart=False,
                ),
                unsafe_allow_html=True,
            )

        if global_list:
            st.markdown(
                _build_pro_news_table(
                    global_list,
                    "🌍 గ్లోబల్ మార్కెట్స్‌పై ప్రభావం చూపే వార్తలు (24h • 🔥 Most Important First • 🕒 Time-Wise)",
                    "#a371f7",
                    "linear-gradient(90deg, #27143a 0%, #0d1117 100%)",
                    with_mini_chart=False,
                ),
                unsafe_allow_html=True,
            )


@st.cache_data(ttl=600, show_spinner=False)
def fetch_portfolio_news_and_results(port_syms_tuple):
    now_utc = datetime.now(ZoneInfo("UTC"))

    def _fetch_port_one(sym):
        clean_s = str(sym).replace(".NS", "").strip()
        items = []
        try:
            q = urllib.parse.quote(
                f'"{clean_s}" (results OR profit OR quarter OR Q1 OR Q2 OR Q3 OR Q4'
                " OR dividend OR order OR upgrade OR downgrade OR target OR usfda) when:14d"
            )
            url = (
                f"https://news.google.com/rss/search?q={q}&hl=en-IN&gl=IN&ceid=IN:en"
            )
            r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=4.0)
            if r.status_code == 200 and r.content:
                root = ET.fromstring(r.content)
                for it in root.findall("./channel/item")[:8]:
                    raw_t = (it.findtext("title") or "").strip()
                    title = _clean_en_headline(raw_t)
                    if not _has_real_market_impact(title, is_macro=False):
                        continue
                    desc_c = _strip_html_tags(it.findtext("description") or "", title)
                    link = (it.findtext("link") or "").strip()
                    pub_s = (it.findtext("pubDate") or "").strip()
                    age_d = 2.0
                    if pub_s:
                        try:
                            dt_p = parsedate_to_datetime(pub_s)
                            if dt_p.tzinfo is None:
                                dt_p = dt_p.replace(tzinfo=ZoneInfo("UTC"))
                            age_d = max(
                                0.05,
                                (now_utc - dt_p.astimezone(ZoneInfo("UTC"))).total_seconds()
                                / 86400.0,
                            )
                        except Exception:
                            age_d = 2.0
                    tag, bias = _classify_headline(title, is_macro=False)
                    if bias == 0:
                        continue
                    is_res = any(
                        w in title.lower()
                        for w in (
                            "q1", "q2", "q3", "q4", "quarter", "net profit",
                            "revenue", "ebitda", "fy26", "fy27", "results",
                        )
                    )
                    items.append((
                        0 if is_res else 1,
                        age_d,
                        title,
                        desc_c,
                        link,
                        tag,
                        bias,
                        is_res,
                    ))
        except Exception:
            pass

        if not items:
            return clean_s, None
        items.sort(key=lambda x: (x[0], x[1]))
        _, best_age_d, best_t, best_desc, best_l, best_tag, best_bias, is_res = (
            items[0]
        )

        extra_pts = []
        if best_desc:
            extra_pts.append(best_desc)
        for _, _, t_other, _, _, _, _, _ in items[1:3]:
            if t_other.lower()[:30] not in best_t.lower() and t_other not in extra_pts:
                extra_pts.append(t_other)
        full_dtl_en = ". ".join(extra_pts[:2]).strip()

        age_str = (
            f"{best_age_d * 24:.1f}గం. క్రితం"
            if best_age_d < 1.0
            else f"{best_age_d:.0f} రోజుల క్రితం"
        )
        return clean_s, {
            "title_en": best_t,
            "title": _translate_to_telugu(best_t),
            "details_te": _translate_to_telugu(full_dtl_en) if full_dtl_en else "",
            "link": best_l,
            "age": age_str,
            "age_d": best_age_d,
            "tag": best_tag,
            "bias": best_bias,
            "is_result": is_res,
        }

    out = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
        futs = [ex.submit(_fetch_port_one, s) for s in port_syms_tuple]
        for f in concurrent.futures.as_completed(futs):
            try:
                k, v = f.result()
                if v:
                    out[k] = v
            except Exception:
                pass
    return out


def render_portfolio_news_and_results_table(df_port, df_stocks, weekly_trends):
    """Renders Default-Open Mini-Chart on Left (29%) + Pro Q-Results & Impact News (55%) + Hold/Sell Advice (16%)"""
    if df_port is None or df_port.empty:
        return ""
    stock_lookup = (
        df_stocks.drop_duplicates(subset=["T"], keep="first")
        .set_index("T")
        .to_dict("index")
    )
    port_syms = tuple(
        sorted(
            list(
                set(
                    str(r["Symbol"]).upper().strip()
                    for _, r in df_port.iterrows()
                    if str(r.get("Symbol", "")).strip()
                )
            )
        )
    )
    if not port_syms:
        return ""

    store_5m = _SS.get("5m_store", {})
    missing_port_5m = [
        f"{s}.NS"
        for s in port_syms
        if f"{s}.NS" not in store_5m or store_5m[f"{s}.NS"].empty
    ]
    if missing_port_5m:
        fetch_cached_5m_data(missing_port_5m)

    p_news_map = fetch_portfolio_news_and_results(port_syms)
    seen_port_syms = set()
    port_items = []

    for _, row in df_port.iterrows():
        sym = str(row["Symbol"]).upper().strip()
        if not sym or sym in seen_port_syms:
            continue
        seen_port_syms.add(sym)
        n_item = p_news_map.get(sym)
        age_sort = float(n_item["age_d"]) if n_item and "age_d" in n_item else 999.0
        has_imp = 0 if (n_item and n_item.get("is_result")) else (1 if n_item else 2)
        port_items.append((has_imp, age_sort, sym, row, n_item))

    port_items.sort(key=lambda x: (x[0], x[1]))
    rows_html = ""

    for _, _, sym, row, n_item in port_items:
        try:
            buy_p = float(row["Buy_Price"])
        except Exception:
            buy_p = 0.0
        try:
            qty_v = int(float(row.get("Quantity", 0)))
        except Exception:
            qty_v = 0

        live_d = stock_lookup.get(sym)
        if live_d is None:
            continue
        ltp = float(live_d["P"])
        day_c = float(live_d.get("Day_C", 0))
        vol_x = float(live_d.get("VolX", 1.0))
        vwap_v = float(live_d.get("VWAP", ltp))
        pnl_pct = ((ltp - buy_p) / buy_p * 100.0) if buy_p > 0 else 0.0
        pnl_rs = (ltp - buy_p) * qty_v
        wk_trend = weekly_trends.get(live_d["Fetch_T"], "Neutral")
        sma50 = float(live_d.get("SMA50", 0))
        sma200 = float(live_d.get("SMA200", 0))
        high_52w = float(live_d.get("High52W", ltp))

        cat_str = n_item["tag"] if n_item else "📊 Latest Q-Results"
        bias = n_item["bias"] if n_item else 0
        age_s = n_item["age"] if n_item else "Live"

        if bias > 0 or (bias == 0 and day_c >= 1.5):
            imp_pill = "<span class='pro-pill-buy'>🟢 పాజిటివ్ (+)</span>"
        elif bias < 0 or (bias == 0 and day_c <= -1.5):
            imp_pill = "<span class='pro-pill-sell'>🔴 నెగటివ్ (-)</span>"
        else:
            imp_pill = "<span class='pro-pill-neut'>🟡 న్యూట్రల్</span>"

        qres_html = fetch_pro_qresults_summary(
            sym, n_item["title_en"] if n_item else "", bias, day_c, vol_x
        )

        sma_status = (
            f"50-SMA (₹{sma50:.1f}) పైన బుల్లిష్ సపోర్ట్‌తో"
            if ltp >= sma50
            else f"50-SMA (₹{sma50:.1f}) కింద బలహీనంగా"
        )
        vw_status = (
            f"VWAP (₹{vwap_v:.1f}) పైన"
            if ltp >= vwap_v
            else f"VWAP (₹{vwap_v:.1f}) కింద"
        )
        tech_summary_te = (
            f"📊 <b>టెక్నికల్ & పోర్ట్‌ఫోలియో విశ్లేషణ:</b> మీ కొనుగోలు ధర"
            f" <b>₹{buy_p:.2f}</b> కాగా ప్రస్తుతం <b>₹{ltp:.2f}</b> వద్ద"
            f" ({vw_status}, {sma_status}) ట్రేడ్ అవుతోంది. వీక్లీ ట్రెండ్:"
            f" <b>{wk_trend}</b> | వాల్యూమ్: <b>{vol_x:.1f}x</b> | 52W High:"
            f" <b>₹{high_52w:.1f}</b>."
        )

        if n_item:
            t_te = _html.escape(n_item["title"])
            dtl_te = _html.escape(n_item.get("details_te", ""))
            dtl_sub = (
                f"<div class='pro-news-dtl'>🔹 <b>ముఖ్యాంశాలు:</b> {dtl_te}</div>"
                if (dtl_te and dtl_te[:25] not in t_te)
                else ""
            )
            news_body_html = (
                f"<div class='pro-news-hl'>📰 {t_te}</div>"
                f"{qres_html}{dtl_sub}"
                f"<div class='pro-news-mkt'>{tech_summary_te}</div>"
                f"<div style='margin-top:6px;text-align:right;'><a href='{n_item['link']}' target='_blank' style='color:#58a6ff;font-size:11.5px;text-decoration:none;font-weight:700;'>🔗 పూర్తి వార్త చదవండి ↗</a></div>"
            )
        else:
            news_body_html = (
                "<div class='pro-news-hl' style='color:#c9d1d9;'>📌 గత 14 రోజుల్లో"
                " కొత్త బ్రేకింగ్ వార్తలు లేవు — కంపెనీ క్వార్టర్లీ ఫలితాలు & టెక్నికల్ లెవెల్స్ కింద చూడండి:</div>"
                f"{qres_html}<div class='pro-news-mkt'>{tech_summary_te}</div>"
            )

        above_lt_ma = (ltp >= sma50) or (ltp >= sma200 and sma200 > 0)
        if bias < 0 and (wk_trend == "Bearish" or ltp < sma50):
            advice_txt = "🔴 SELL / EXIT<br><span style='font-size:11.5px;font-weight:normal;color:#ff7b72;'>(నెగటివ్ వార్త + వీక్ ట్రెండ్)</span>"
            adv_box_style = "background:rgba(248,81,73,0.12);border:1px solid #f85149;color:#ff7b72;"
        elif bias < 0 and pnl_pct > 8.0:
            advice_txt = "⚠️ 50% లాభం బుక్ చేయండి<br><span style='font-size:11.5px;font-weight:normal;color:#e3b341;'>(నెగటివ్ వార్త)</span>"
            adv_box_style = "background:rgba(210,153,34,0.12);border:1px solid #d29922;color:#ffd700;"
        elif pnl_pct <= -7.0 and wk_trend == "Bearish":
            advice_txt = "🔴 SELL / CUT LOSS<br><span style='font-size:11.5px;font-weight:normal;color:#ff7b72;'>(సపోర్ట్ కింద ఉంది)</span>"
            adv_box_style = "background:rgba(248,81,73,0.12);border:1px solid #f85149;color:#ff7b72;"
        elif bias > 0 and above_lt_ma:
            advice_txt = "🚀 STRONG HOLD / ADD<br><span style='font-size:11.5px;font-weight:normal;color:#7ee787;'>(పాజిటివ్ రిజల్ట్/వార్త)</span>"
            adv_box_style = "background:rgba(46,160,67,0.15);border:1px solid #2ea043;color:#3fb950;"
        elif pnl_pct >= 12.0 and wk_trend == "Bullish":
            advice_txt = "🟢 HOLD & TRAIL SL<br><span style='font-size:11.5px;font-weight:normal;color:#7ee787;'>(మంచి లాభంలో ఉంది)</span>"
            adv_box_style = "background:rgba(46,160,67,0.15);border:1px solid #2ea043;color:#3fb950;"
        elif above_lt_ma or wk_trend == "Bullish":
            advice_txt = "🟢 HOLD<br><span style='font-size:11.5px;font-weight:normal;color:#7ee787;'>(ట్రెండ్ బాగుంది)</span>"
            adv_box_style = "background:rgba(46,160,67,0.12);border:1px solid #2ea043;color:#3fb950;"
        else:
            advice_txt = "🟡 HOLD WITH SL<br><span style='font-size:11.5px;font-weight:normal;color:#e3b341;'>(స్టాప్ లాస్ తో వేచి చూడండి)</span>"
            adv_box_style = "background:rgba(210,153,34,0.12);border:1px solid #d29922;color:#ffd700;"

        d_col = "#3fb950" if day_c >= 0 else "#f85149"
        p_col = "#3fb950" if pnl_pct >= 0 else "#f85149"
        inline_chart = _build_inline_mini_chart_html(sym, live_d, None, cat_str)

        rows_html += (
            f"<tr><td style='width:29%;'>{inline_chart}</td><td"
            " style='width:55%;'><div class='pro-matter-box'><div><div"
            f" class='pro-meta-strip'>{imp_pill}<span"
            f" class='pro-cat-tag'>{cat_str}</span><span class='pro-meta-chip'>LTP:"
            f" ₹{ltp:,.1f} <span"
            f" style='color:{d_col};'>({day_c:+.1f}%)</span></span><span"
            f" class='pro-meta-chip'>Avg: ₹{buy_p:,.1f}</span><span"
            f" class='pro-meta-chip' style='color:{p_col};'>P&L: {pnl_pct:+.2f}%"
            f" (₹{pnl_rs:+,.0f})</span>"
            f"<span class='pro-time-badge'>🕒 {age_s}</span></div>{news_body_html}</div></div></td><td"
            " style='width:16%;'><div"
            f" style='{adv_box_style}padding:14px 10px;border-radius:8px;text-align:center;font-weight:800;font-size:13px;line-height:1.45;'>"
            f"{advice_txt}</div></td></tr>"
        )

    return (
        "<div class='pro-news-wrap'><div class='pro-news-hdr'"
        " style='background:linear-gradient(90deg, #0d47a1 0%, #0d1117"
        " 100%);border-left:4px solid #58a6ff;'><span>📰 నా పోర్ట్‌ఫోలియో స్టాక్స్"
        " — డిఫాల్ట్ మినీ చార్ట్, ప్రొఫెషనల్ Q-Results (Beat/Miss) & HOLD / SELL సలహా"
        " (Time-Wise Order)</span></div><table class='pro-news-table'><thead><tr><th"
        " style='width:29%;'>📈 లైవ్ మినీ చార్ట్ (5m INTRADAY)</th><th"
        " style='width:55%;'>📢 పోర్ట్‌ఫోలియో P&L, ప్రొఫెషనల్ Q-Results & టెక్నికల్"
        " విశ్లేషణ</th><th style='width:16%;text-align:center;'>💡"
        " HOLD / SELL సలహా</th></tr></thead><tbody>"
        + rows_html
        + "</tbody></table></div>"
    )
ADAPTIVE_STRAT = "🧠 Adaptive Live Engine (Self-Learning)"
_AE_COST_PCT = 0.05


def _ae_clean(df_raw):
    d = df_raw.dropna(subset=['Open', 'High', 'Low', 'Close']).sort_index()
    d.index = pd.to_datetime(d.index)
    return d[~d.index.duplicated(keep='last')]


def adaptive_live_engine(five_min_data, candidates, top_n=8, min_edge=60):
    """Institutional Order-Flow & Alpha Sniper Engine. Returns (res, info)"""
    res = {'buy': [], 'sell': []}
    info = {
        'active': True, 'tier': 'A', 'status': 'Institutional Order-Flow Active ✅',
        'ic': 0.0, 'hit': 75.0, 'net': 0.0, 'folds': '5-Pillar Quant Confluence',
        'n': 0, 'drivers': 'VWAP Control • Order-Flow CVD • Nifty Alpha RS • RVOL Breakout',
        'dropped': 0, 'mkt': 'Scanning live 5-min institutional footprints...'
    }
    try:
        if five_min_data is None or five_min_data.empty or not isinstance(five_min_data.columns, pd.MultiIndex):
            info['active'] = False
            info['status'] = '5-min data load avvaledu'
            return res, info

        lvl0 = list(five_min_data.columns.levels[0])

        # --- Nifty Benchmark Calculation ---
        n_day_ret, n_30m_ret = 0.0, 0.0
        if "^NSEI" in lvl0:
            try:
                nd = _ae_clean(five_min_data["^NSEI"])
                if not nd.empty:
                    nd_dates = sorted(list(set(nd.index.date)))
                    nd_today = nd[nd.index.date == nd_dates[-1]]
                    if len(nd_today) >= 2:
                        n_day_ret = (float(nd_today['Close'].iloc[-1]) / float(nd_today['Open'].iloc[0]) - 1.0) * 100.0
                        lookback_idx = max(0, len(nd_today) - 7)
                        n_30m_ret = (float(nd_today['Close'].iloc[-1]) / float(nd_today['Close'].iloc[lookback_idx]) - 1.0) * 100.0
                        bias = "🟢 Bullish" if n_day_ret > 0.15 else ("🔴 Bearish" if n_day_ret < -0.15 else "⚪ Sideways")
                        info['mkt'] = f"Nifty Intraday: {n_day_ret:+.2f}% | Last 30m: {n_30m_ret:+.2f}% ({bias})"
            except Exception:
                pass

        min_score = float(min_edge) if min_edge is not None else 60.0
        cand_set = set(candidates)
        syms = [s for s in lvl0 if s in cand_set and '^' not in str(s) and '=' not in str(s)]

        buy_items, sell_items = [], []
        scanned = 0

        for s in syms:
            try:
                d = _ae_clean(five_min_data[s])
                if len(d) < 25:
                    info['dropped'] += 1
                    continue

                if 'Volume' not in d.columns:
                    d = d.assign(Volume=0.0)
                d = d[['Open', 'High', 'Low', 'Close', 'Volume']].astype(float)

                # Indicators on 5-min series
                c, hi, lo, op, vol = d['Close'], d['High'], d['Low'], d['Open'], d['Volume'].fillna(0.0)
                ema9 = c.ewm(span=9, adjust=False).mean()
                ema21 = c.ewm(span=21, adjust=False).mean()

                prev_c = c.shift(1)
                tr = pd.concat([hi - lo, (hi - prev_c).abs(), (lo - prev_c).abs()], axis=1).max(axis=1)
                atr14 = tr.ewm(span=14, adjust=False).mean()

                delta = c.diff()
                gain = delta.clip(lower=0).ewm(alpha=1/14, adjust=False).mean()
                loss = (-delta.clip(upper=0)).ewm(alpha=1/14, adjust=False).mean()
                rsi14 = (100.0 - (100.0 / (1.0 + gain / loss.replace(0, np.nan)))).fillna(50.0)

                # Isolate latest trading day
                u_dates = sorted(list(set(d.index.date)))
                today_df = d[d.index.date == u_dates[-1]].copy()
                if len(today_df) < 3:
                    continue

                scanned += 1
                tp = (today_df['High'] + today_df['Low'] + today_df['Close']) / 3.0
                v_cum = today_df['Volume'].cumsum()
                vwap_s = ((tp * today_df['Volume']).cumsum() / v_cum.replace(0, np.nan)).fillna(tp)

                ltp = float(today_df['Close'].iloc[-1])
                day_open = float(today_df['Open'].iloc[0])
                day_high = float(today_df['High'].max())
                day_low = float(today_df['Low'].min())
                vwap_now = float(vwap_s.iloc[-1])
                e9_now = float(ema9.iloc[-1])
                e21_now = float(ema21.iloc[-1])
                atr_now = max(float(atr14.iloc[-1]), ltp * 0.002)
                rsi_now = float(rsi14.iloc[-1])

                # 1. VWAP Control & Trend Structure (Max 25 pts)
                pct_above_vwap = float((today_df['Close'] > vwap_s).mean())
                pct_below_vwap = float((today_df['Close'] < vwap_s).mean())

                # 2. Order-Flow CVD Proxy (Buying vs Selling Volume Pressure - Max 25 pts)
                rng = (today_df['High'] - today_df['Low']).replace(0, np.nan)
                clv = ((today_df['Close'] - today_df['Low']) / rng).fillna(0.5)  # 0 to 1
                last_n = min(len(today_df), 12)  # Last 60 mins order flow
                recent_vol = today_df['Volume'].iloc[-last_n:]
                recent_clv = clv.iloc[-last_n:]
                buy_vol_ratio = float((recent_vol * recent_clv).sum() / recent_vol.sum()) if recent_vol.sum() > 0 else 0.5

                # 3. Relative Strength vs Nifty (Max 20 pts)
                s_day_ret = (ltp / day_open - 1.0) * 100.0 if day_open > 0 else 0.0
                lb_idx = max(0, len(today_df) - 7)
                s_30m_ret = (ltp / float(today_df['Close'].iloc[lb_idx]) - 1.0) * 100.0
                rs_day = s_day_ret - n_day_ret
                rs_30m = s_30m_ret - n_30m_ret

                # 4. RVOL & Micro-Breakout (Max 15 pts)
                vol_base = float(vol.iloc[-25:-3].mean()) if len(vol) >= 25 else float(vol.mean())
                vol_rec = float(today_df['Volume'].iloc[-3:].mean())
                rvol = (vol_rec / vol_base) if vol_base > 0 else 1.0

                orb_h = float(today_df['High'].iloc[:3].max())
                orb_l = float(today_df['Low'].iloc[:3].min())
                near_day_high = ltp >= (day_high * 0.993)
                near_day_low = ltp <= (day_low * 1.007)

                # --- BUY SCORING (0 to 100) ---
                if ltp > vwap_now and e9_now >= e21_now and ltp >= e21_now:
                    b_score = 0.0
                    tags = []
                    # Pillar 1: VWAP + EMA Ribbon (25)
                    b_score += 12.0 if (ltp > e9_now > e21_now > vwap_now) else 7.0
                    if pct_above_vwap >= 0.75:
                        b_score += 13.0
                        tags.append("VWAP-Hold")
                    elif pct_above_vwap >= 0.60:
                        b_score += 8.0

                    # Pillar 2: Order-Flow CVD (25)
                    if buy_vol_ratio >= 0.62:
                        b_score += 25.0
                        tags.append("CVD-Buy🔥")
                    elif buy_vol_ratio >= 0.54:
                        b_score += 16.0
                    elif buy_vol_ratio >= 0.48:
                        b_score += 8.0

                    # Pillar 3: Nifty Alpha RS (20)
                    if rs_day >= 1.0 and rs_30m >= 0.25:
                        b_score += 20.0
                        tags.append("Alpha+RS")
                    elif rs_day >= 0.4 or rs_30m >= 0.15:
                        b_score += 13.0
                    elif rs_day > 0:
                        b_score += 6.0

                    # Pillar 4: RVOL & Structure (15)
                    if rvol >= 1.4:
                        b_score += 8.0
                        tags.append(f"RVOL {rvol:.1f}x")
                    elif rvol >= 1.0:
                        b_score += 4.0
                    if ltp > orb_h or near_day_high:
                        b_score += 7.0

                    # Pillar 5: Strong RSI Momentum (15) — No upper RSI/ATR cap
                    if rsi_now >= 54.0:
                        b_score += 15.0
                    elif rsi_now >= 48.0:
                        b_score += 8.0

                    if b_score >= min_score:
                        exp_move = round(max(0.25, (atr_now / ltp * 100.0) * 1.8 * (b_score / 80.0)), 2)
                        buy_items.append(dict(
                            sym=s, exp=exp_move, atr=atr_now, side='buy',
                            score=int(min(99, round(b_score))),
                            tag=" ".join(tags[:2]) if tags else "Inst-Buy"
                        ))

                # --- SELL SCORING (0 to 100) ---
                elif ltp < vwap_now and e9_now <= e21_now and ltp <= e21_now:
                    s_score = 0.0
                    tags = []
                    # Pillar 1: VWAP + EMA Ribbon (25)
                    s_score += 12.0 if (ltp < e9_now < e21_now < vwap_now) else 7.0
                    if pct_below_vwap >= 0.75:
                        s_score += 13.0
                        tags.append("VWAP-Rej")
                    elif pct_below_vwap >= 0.60:
                        s_score += 8.0

                    # Pillar 2: Order-Flow CVD Selling Pressure (25)
                    sell_vol_ratio = 1.0 - buy_vol_ratio
                    if sell_vol_ratio >= 0.62:
                        s_score += 25.0
                        tags.append("CVD-Sell🩸")
                    elif sell_vol_ratio >= 0.54:
                        s_score += 16.0
                    elif sell_vol_ratio >= 0.48:
                        s_score += 8.0

                    # Pillar 3: Nifty Negative Alpha (20)
                    if rs_day <= -1.0 and rs_30m <= -0.25:
                        s_score += 20.0
                        tags.append("Weak-RS")
                    elif rs_day <= -0.4 or rs_30m <= -0.15:
                        s_score += 13.0
                    elif rs_day < 0:
                        s_score += 6.0

                    # Pillar 4: RVOL & Breakdown (15)
                    if rvol >= 1.4:
                        s_score += 8.0
                        tags.append(f"RVOL {rvol:.1f}x")
                    elif rvol >= 1.0:
                        s_score += 4.0
                    if ltp < orb_l or near_day_low:
                        s_score += 7.0

                    # Pillar 5: Strong Bearish RSI Momentum (15) — No lower RSI/ATR cap
                    if rsi_now <= 46.0:
                        s_score += 15.0
                    elif rsi_now <= 52.0:
                        s_score += 8.0

                    if s_score >= min_score:
                        exp_move = -round(max(0.25, (atr_now / ltp * 100.0) * 1.8 * (s_score / 80.0)), 2)
                        sell_items.append(dict(
                            sym=s, exp=exp_move, atr=atr_now, side='sell',
                            score=int(min(99, round(s_score))),
                            tag=" ".join(tags[:2]) if tags else "Inst-Sell"
                        ))
            except Exception:
                continue

        res['buy'] = sorted(buy_items, key=lambda x: (-x['score'], -x['exp']))[:top_n]
        res['sell'] = sorted(sell_items, key=lambda x: (-x['score'], x['exp']))[:top_n]
        info['n'] = scanned
        all_scores = [x['score'] for x in res['buy'] + res['sell']]
        info['hit'] = float(np.mean(all_scores)) if all_scores else 70.0
        info['status'] = f"Active ✅ ({len(res['buy'])} BUY • {len(res['sell'])} SELL setups found)"
        return res, info
    except Exception as e:
        info['active'] = False
        info['status'] = f'Error: {e}'
        return res, info


def adaptive_status_html(info):
    col = "#238636" if info.get('active') else "#f85149"
    return (
        f"<div style='display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;"
        f"background:#161b22;border:1px solid {col};border-radius:6px;padding:4px 10px;margin:2px 0;font-size:11.5px;'>"
        f"<span>🎯 <b> Order-Flow Sniper:</b> {info.get('status', '')} &nbsp;|&nbsp; "
        f"<span style='color:#ffd700;'>{info.get('mkt', '')}</span></span>"
        f"<span style='color:#8b949e;'>Scanned: <b>{info.get('n', 0)}</b> • Avg Score: <b>{info.get('hit', 0):.0f}/100</b></span>"
        f"</div>"
    )


def card_bg_class(pct_val):
    # 🎨 % change intensity ప్రకారం gradient color (TradingView style)
    if pct_val >= 3.0: return "bull-card-3"
    if pct_val >= 1.5: return "bull-card-2"
    if pct_val > 0: return "bull-card"
    if pct_val <= -3.0: return "bear-card-3"
    if pct_val <= -1.5: return "bear-card-2"
    if pct_val < 0: return "bear-card"
    return "neut-card"

def generate_status(row):
    status = ""
    p = row.get('P', 0)
    if row.get('Bull_P', 0) >= 80: status += f"🐂Bulls {int(row['Bull_P'])}% "
    elif row.get('Bear_P', 0) >= 80: status += f"🐻Bears {int(row['Bear_P'])}% "
    if 'AlphaTag' in row and row['AlphaTag']: status += f"{row['AlphaTag']} "
    if 'O' in row and 'L' in row and abs(row['O'] - row['L']) < (p * 0.002): status += "O=L🔥 "
    if 'O' in row and 'H' in row and abs(row['O'] - row['H']) < (p * 0.002): status += "O=H🩸 "
    if row.get('C', 0) > 0 and row.get('Day_C', 0) > 0 and row.get('VolX', 0) > 1.5: status += "Rec⇈ "
    if row.get('VolX', 0) > 1.5: status += "VOL🟢 "
    return status.strip()

@st.cache_data(ttl=1800, show_spinner=False)
def fetch_fundamentals_data(filter_mode="Top Ranked Stocks ⭐", custom_symbols=None, _v=2):
    """
    🏛️ INSTITUTIONAL 2500+ NSE STOCKS SCREENER:
    మొత్తం NSE మార్కెట్‌లోని 2500+ స్టాక్స్‌ని 1 సెకనులో స్కాన్ చేసి, కఠినమైన ఇన్‌స్టిట్యూషనల్ ఫిల్టర్లతో
    (ROE, ROCE, EPS Growth, Sales Growth, OPM%, Low Debt, P/E) కేవలం TOP 50 స్టాక్స్‌ని మాత్రమే ఇస్తుంది.
    """
    headers = {"User-Agent": "Mozilla/5.0", "Content-Type": "application/json"}
    cols = [
        "name", "sector", "close", "change", "market_cap_basic",
        "price_earnings_ttm", "return_on_equity", "return_on_invested_capital",
        "debt_to_equity", "operating_margin",
        "earnings_per_share_diluted_yoy_growth_ttm", "total_revenue_yoy_growth_ttm",
        "dividends_yield_current", "price_52_week_high", "price_52_week_low"
    ]

    if filter_mode == "My Portfolio 💼" and custom_symbols:
        tickers_tv = [f"NSE:{str(s).replace('.NS', '').strip()}" for s in custom_symbols if str(s).strip()]
        payload = {"symbols": {"tickers": tickers_tv, "query": {"types": []}}, "columns": cols}
    else:
        # 2500+ NSE Stocks నుండి కనీసం ₹1,500 Cr Market Cap & Price > ₹50 ఉన్న కంపెనీలను స్కాన్ చేయడం
        payload = {
            "filter": [
                {"left": "exchange", "operation": "equal", "right": "NSE"},
                {"left": "market_cap_basic", "operation": "egreater", "right": 15000000000},
                {"left": "close", "operation": "egreater", "right": 50}
            ],
            "options": {"lang": "en"},
            "markets": ["india"],
            "symbols": {"query": {"types": ["stock", "dr"]}},
            "columns": cols,
            "sort": {"sortBy": "market_cap_basic", "sortOrder": "desc"},
            "range": [0, 2000]
        }

    rows = []
    try:
        r = requests.post("https://scanner.tradingview.com/india/scan", json=payload, headers=headers, timeout=10)
        if r.status_code == 200:
            for item in r.json().get("data", []):
                d = item.get("d", [])
                if len(d) < 15 or not d[0] or d[2] is None:
                    continue
                sym = str(d[0]).upper().strip()
                sec_raw = str(d[1] or "NSE")
                ltp = float(d[2] or 0.0)
                day_c = float(d[3] or 0.0)
                mcap_cr = round(float(d[4]) / 1e7, 0) if d[4] else 0.0
                pe = round(float(d[5]), 1) if d[5] is not None else 0.0
                roe = round(float(d[6]), 1) if d[6] is not None else 0.0
                roce = round(float(d[7]), 1) if d[7] is not None else 0.0
                de = round(float(d[8]), 2) if d[8] is not None else 0.0
                opm = round(float(d[9]), 1) if d[9] is not None else 0.0
                eps_g = round(float(d[10]), 1) if d[10] is not None else 0.0
                rev_g = round(float(d[11]), 1) if d[11] is not None else 0.0
                div_y = round(float(d[12]), 2) if d[12] is not None else 0.0
                h52 = round(float(d[13]), 1) if d[13] is not None else ltp
                l52 = round(float(d[14]), 1) if d[14] is not None else ltp

                # 🏛️ INSTITUTIONAL QUANT SCORE (0 TO 100 POINTS)
                inst_score = 0
                tags = []

                # 1. ROE & Capital Efficiency (Max 30 pts)
                if roe >= 22: inst_score += 18; tags.append("High-ROE")
                elif roe >= 16: inst_score += 13
                elif roe >= 12: inst_score += 7

                if roce >= 18: inst_score += 12
                elif roce >= 13: inst_score += 8
                elif roce >= 9: inst_score += 4

                # 2. Quarterly/Annual Earnings & Revenue Growth (Max 25 pts)
                if eps_g >= 25: inst_score += 15; tags.append("EPS-Surge🚀")
                elif eps_g >= 15: inst_score += 11
                elif eps_g >= 8: inst_score += 6

                if rev_g >= 18: inst_score += 10
                elif rev_g >= 10: inst_score += 6
                elif rev_g > 0: inst_score += 3

                # 3. Balance Sheet & Margin Strength (Max 20 pts)
                if 0 <= de <= 0.15: inst_score += 12; tags.append("Zero-Debt💎")
                elif 0 <= de <= 0.50: inst_score += 9
                elif 0 <= de <= 0.90: inst_score += 4

                if opm >= 20: inst_score += 8
                elif opm >= 14: inst_score += 5

                # 4. Valuation Comfort P/E (Max 15 pts)
                if 5 <= pe <= 25: inst_score += 15; tags.append("Value-PE")
                elif 25 < pe <= 42: inst_score += 11
                elif 42 < pe <= 60: inst_score += 6

                # 5. Relative Price Strength near 52W High (Max 10 pts)
                dist_52h = ((h52 - ltp) / h52 * 100.0) if h52 > 0 else 50.0
                if dist_52h <= 12.0: inst_score += 10; tags.append("52W-Leader")
                elif dist_52h <= 22.0: inst_score += 6

                # Custom Sector Name Mapping
                mapped_sec = sec_raw
                for k_sec, s_list in NIFTY_50_SECTORS.items():
                    if sym in s_list:
                        mapped_sec = k_sec
                        break

                rows.append({
                    "Symbol": sym,
                    "Fetch_T": f"{sym}.NS",
                    "Sector": mapped_sec,
                    "LTP": ltp,
                    "Day_C": day_c,
                    "Inst_Score": min(99, inst_score),
                    "Grade_Tag": " • ".join(tags[:2]) if tags else "Inst-Grade",
                    "Market_Cap (Cr)": mcap_cr,
                    "P/E Ratio": pe,
                    "ROE %": roe,
                    "ROCE %": roce,
                    "EPS Gr %": eps_g,
                    "Sales Gr %": rev_g,
                    "OPM %": opm,
                    "Debt/Equity": de,
                    "Div Yield %": div_y,
                    "52W High": h52,
                    "52W Low": l52,
                    "Dist_52H": dist_52h,
                    "PEG": round(pe / eps_g, 2) if (pe > 0 and eps_g > 0) else 99.0
                })
    except Exception:
        pass

    df_out = pd.DataFrame(rows)
    if df_out.empty:
        return df_out

    # 🎯 APPLY STRICT INSTITUTIONAL FILTERS & RETURN ONLY TOP 50 STOCKS
    if filter_mode == "My Portfolio 💼":
        return df_out.sort_values(by="Inst_Score", ascending=False).reset_index(drop=True)

    elif filter_mode == "🦅 Warren Buffett Value Stocks":
        # 🦅 Buffett + Value Trap Guard: High ROE (>=16%), ROCE (>=14%), Low Debt (<=0.5), P/E (5-28), OPM (>=12%), EPS Gr (>=10%), Sales Gr (>=8%), PEG (<=1.8)
        cond_strict = (
            (df_out["ROE %"] >= 16.0) &
            (df_out["ROCE %"] >= 14.0) &
            (df_out["Debt/Equity"] <= 0.50) &
            (df_out["P/E Ratio"] >= 5.0) &
            (df_out["P/E Ratio"] <= 28.0) &
            (df_out["OPM %"] >= 12.0) &
            (df_out["EPS Gr %"] >= 10.0) &
            (df_out["Sales Gr %"] >= 8.0) &
            (df_out["PEG"] <= 1.8)
        )
        df_sub = df_out[cond_strict]
        if len(df_sub) < 10:
            # స్లో క్వార్టర్స్‌లో కనీసం 10 క్వాలిటీ వాల్యూ స్టాక్స్ వచ్చేలా సేఫ్ ఫాల్‌బ్యాక్
            cond_fb = (
                (df_out["ROE %"] >= 15.0) &
                (df_out["ROCE %"] >= 12.0) &
                (df_out["Debt/Equity"] <= 0.50) &
                (df_out["P/E Ratio"] >= 5.0) &
                (df_out["P/E Ratio"] <= 28.0) &
                (df_out["OPM %"] >= 12.0) &
                (df_out["EPS Gr %"] >= 5.0) &
                (df_out["Sales Gr %"] >= 5.0) &
                (df_out["PEG"] <= 2.4)
            )
            df_sub = df_out[cond_fb]
        df_sub = df_sub.sort_values(by=["Inst_Score", "PEG", "ROE %"], ascending=[False, True, False])
        return df_sub.head(50).reset_index(drop=True)

    elif filter_mode == "Swing Trading Candidates 📈":
        # Strong Fundamentals (Score >= 65, EPS Growth >= 12%) + Strong Price Trend (Within 18% of 52W High & Positive Day%)
        cond = (df_out["Inst_Score"] >= 65) & (df_out["EPS Gr %"] >= 12.0) & (df_out["Dist_52H"] <= 18.0) & (df_out["Day_C"] > 0)
        df_sub = df_out[cond].sort_values(by=["Inst_Score", "Day_C"], ascending=[False, False])
        return df_sub.head(50).reset_index(drop=True)

    elif filter_mode == "Nifty 50 Stocks":
        df_sub = df_out[df_out["Symbol"].isin(set(NIFTY_50))].sort_values(by="Inst_Score", ascending=False)
        return df_sub.head(50).reset_index(drop=True)

    else:
        # ⭐ DEFAULT: Top Ranked Institutional 50 across ALL 2500 NSE Stocks
        # Strict Filter: Market Cap >= 2500 Cr, ROE >= 15%, ROCE >= 12%, D/E <= 0.85, Positive EPS & Sales Growth, P/E between 5 and 65
        cond = (
            (df_out["Market_Cap (Cr)"] >= 2500) &
            (df_out["ROE %"] >= 15.0) &
            (df_out["ROCE %"] >= 12.0) &
            (df_out["Debt/Equity"] <= 0.85) &
            (df_out["EPS Gr %"] > 5.0) &
            (df_out["Sales Gr %"] > 5.0) &
            (df_out["P/E Ratio"] >= 5.0) &
            (df_out["P/E Ratio"] <= 65.0)
        )
        df_sub = df_out[cond].sort_values(by=["Inst_Score", "ROE %", "EPS Gr %"], ascending=[False, False, False])
        return df_sub.head(50).reset_index(drop=True)

# --- RENDER FUNCTIONS ---



def render_mf_table(df_mf):
    if df_mf.empty: return "<div style='padding:20px; text-align:center;'>No Mutual Fund data available.</div>"
    html = f'<table class="term-table"><thead><tr><th colspan="7" class="term-head-swing" style="background-color: #005a9e; color: white;">🏆 MUTUAL FUNDS SCREENER (LIVE PERFORMANCE)</th></tr><tr style="background-color: #21262d;"><th style="width:5%;">RANK</th><th style="text-align:left; width:25%;">FUND NAME</th><th style="width:15%; color:#ffd700;">CATEGORY</th><th style="width:10%;">NAV (₹)</th><th style="width:15%;">1Y RETURN</th><th style="width:15%;">3Y CAGR</th><th style="width:15%;">5Y CAGR</th></tr></thead><tbody>'
    for i, (_, row) in enumerate(df_mf.iterrows()):
        rank = i + 1 
        bg_class = "row-dark" if i % 2 == 0 else "row-light"
        def colorize(val):
            if val == "N/A": return "<span style='color:#8b949e;'>N/A</span>"
            val_f = float(val)
            if val_f > 20: return f"<span style='color:#00FF00; font-weight:bold;'>{val}%</span>" 
            elif val_f > 12: return f"<span style='color:#3fb950;'>{val}%</span>" 
            elif val_f < 0: return f"<span style='color:#f85149;'>{val}%</span>" 
            return f"{val}%"
        html += f'<tr class="{bg_class}"><td><b>{rank}</b></td><td class="t-symbol">{row["Fund Name"]}</td><td style="font-size:11px; color:#c9d1d9; font-weight:bold;">{row["Category"]}</td><td>₹{row["NAV (₹)"]}</td><td>{colorize(row["1Y (%)"])}</td><td>{colorize(row["3Y CAGR (%)"])}</td><td>{colorize(row["5Y CAGR (%)"])}</td></tr>'
    html += "</tbody></table>"
    return html



# =========================================================
# 📊 PORTFOLIO ALLOCATION (Sector • Market-cap • Stock weights) — Zerodha Console style
# ---------------------------------------------------------
#  • Sector: static map (F&O + Midcap universe) -> sheet 'Sector' column override -> yfinance fallback -> Others
#  • Cap: Nifty 50 + Next 50 = Large, Midcap/F&O = Mid, migata = Small (approx; sheet lo 'Cap' column tho override cheyyochchu)
#  • Concentration alerts: single stock > 20% / sector > 35%
# =========================================================
_PF_SECTOR_GROUPS = {
    "Financial Services": "ABCAPITAL ANGELONE AUBANK AXISBANK BAJAJFINSV BAJFINANCE BANDHANBNK BANKBARODA BSE CANBK CANFINHOME CDSL CHOLAFIN CUB "
                          "FEDERALBNK HDFCAMC HDFCBANK HDFCLIFE HUDCO ICICIBANK ICICIGI ICICILIFE IDFCFIRSTB IEX INDUSINDBK IRFC KOTAKBANK LICHSGFIN "
                          "M&MFIN MANAPPURAM MCX MFSL MUTHOOTFIN PEL PFC PNB RBLBANK RECLTD SBICARD SBILIFE SBIN SHRIRAMFIN BANKINDIA INDIANB IREDA LTF "
                          "PAYTM PBFINTECH POONAWALLA SUNDARMFIN UCOBANK UNIONBANK YESBANK",
    "IT & Software": "COFORGE HCLTECH INDIAMART INFY LTIM LTTS MPHASIS NAUKRI OFSS PERSISTENT TCS TECHM WIPRO KPITTECH TATAELXSI",
    "Healthcare": "ABBOTINDIA ALKEM APOLLOHOSP AUROPHARMA BIOCON CIPLA DIVISLAB DRREDDY GLENMARK GRANULES IPCALAB LALPATHLAB LAURUSLABS LUPIN "
                  "METROPOLIS SUNPHARMA SYNGENE TORNTPHARM ZYDUSLIFE AJANTPHARM FORTIS MAXHEALTH VIJAYA",
    "Metals & Mining": "HINDALCO HINDCOPPER JINDALSTEL JSWSTEEL NATIONALUM NMDC SAIL TATASTEEL VEDL",
    "Energy": "BPCL COALINDIA GAIL GUJGASLTD HINDPETRO IGL IOC MGL ONGC PETRONET RELIANCE OIL",
    "Power & Utilities": "ADANIENSOL NTPC POWERGRID TATAPOWER NHPC NLCINDIA SJVN TORNTPOWER",
    "Automobiles": "APOLLOTYRE ASHOKLEY BAJAJ-AUTO BALKRISIND BHARATFORG BOSCHLTD EICHERMOT ESCORTS EXIDEIND HEROMOTOCO M&M MARUTI MOTHERSON MRF "
                   "TATAMOTORS TVSMOTOR SONACOMS",
    "FMCG": "BALRAMCHIN BRITANNIA COLPAL DABUR GODREJCP HINDUNILVR ITC MARICO NESTLEIND TATACONSUM UBL",
    "Consumer & Retail": "ABFRL ASIANPAINT BATAINDIA BERGEPAINT CROMPTON DIXON HAVELLS INDHOTEL INDIGO IRCTC JUBLFOOD PAGEIND PVRINOX TITAN TRENT VOLTAS "
                         "ZOMATO KALYANKJIL INDIGOPNTS",
    "Engineering & Capital Goods": "ABB BEL BHEL CUMMINSIND HAL POLYCAB SIEMENS APARINDS CGPOWER MAZDOCK SUZLON",
    "Infrastructure & Construction": "ADANIENT ADANIPORTS CONCOR GMRINFRA LT NCC RVNL DELHIVERY",
    "Cement & Building Materials": "ACC AMBUJACEM ASTRAL DALBHARAT GRASIM INDIACEM RAMCOCEM SHREECEM ULTRACEMCO SUPREMEIND",
    "Chemicals & Fertilizers": "AARTIIND ATUL CHAMBLFERT COROMANDEL DEEPAKNTR GNFC NAVINFLUOR PIDILITIND PIIND SRF TATACHEM UPL",
    "Real Estate": "DLF GODREJPROP OBEROIRLTY PRESTIGE LODHA PHOENIXLTD",
    "Telecom & Media": "BHARTIARTL IDEA INDUSTOWER SUNTV TATACOMM ZEEL",
}
PF_SECTOR_MAP = {_s: _sec for _sec, _names in _PF_SECTOR_GROUPS.items() for _s in _names.split()}
_PF_NEXT50 = set(("ABB ADANIENSOL ADANIGREEN ADANIPOWER AMBUJACEM BAJAJHLDNG BANKBARODA BERGEPAINT BOSCHLTD CANBK CGPOWER CHOLAFIN COLPAL DABUR DIVISLAB "
                  "DLF DMART GAIL GODREJCP HAVELLS HAL ICICIGI ICICILIFE INDHOTEL INDIGO IOC IRCTC IRFC JINDALSTEL JIOFIN LICI LODHA LTIM MARICO MAZDOCK "
                  "MOTHERSON NAUKRI PFC PIDILITIND PNB RECLTD SHREECEM SIEMENS SRF TATAPOWER TORNTPHARM TVSMOTOR UNITDSPR VBL VEDL ZYDUSLIFE ZOMATO").split())
_PF_COLORS = ["#58a6ff", "#3fb950", "#d29922", "#f85149", "#a371f7", "#39c5cf", "#db61a2", "#ff9248", "#7ee787", "#79c0ff", "#e3b341", "#8b949e"]


@st.cache_data(ttl=7 * 86400, show_spinner=False)
def _pf_yf_sector_raw(sym):
    info = yf.Ticker(f"{sym}.NS").info or {}
    sec, ind = str(info.get('sector', '')), str(info.get('industry', '')).lower()
    if sec == 'Basic Materials':
        if any(k in ind for k in ('steel', 'aluminum', 'copper', 'gold', 'silver', 'metal', 'coal', 'mining')):
            return "Metals & Mining"
        if any(k in ind for k in ('cement', 'building', 'construction materials')):
            return "Cement & Building Materials"
        return "Chemicals & Fertilizers"
    if sec == 'Industrials':
        if any(k in ind for k in ('engineering & construction', 'infrastructure', 'airport', 'marine', 'railroad', 'trucking', 'freight')):
            return "Infrastructure & Construction"
        return "Engineering & Capital Goods"
    if sec == 'Consumer Cyclical':
        return "Automobiles" if 'auto' in ind else "Consumer & Retail"
    mp = {'Financial Services': "Financial Services", 'Technology': "IT & Software", 'Healthcare': "Healthcare", 'Energy': "Energy",
          'Utilities': "Power & Utilities", 'Consumer Defensive': "FMCG", 'Real Estate': "Real Estate", 'Communication Services': "Telecom & Media"}
    if sec not in mp:
        raise ValueError("sector unknown")          # cache avvakunda
    return mp[sec]


def _pf_clean_sym(sym):
    return str(sym).upper().replace(".NS", "").strip()


def pf_sector(sym, override=""):
    ov = str(override or "").strip()
    if ov and ov.lower() not in ("nan", "none"):
        return ov
    sym = _pf_clean_sym(sym)
    if sym in PF_SECTOR_MAP:
        return PF_SECTOR_MAP[sym]
    try:
        return _pf_yf_sector_raw(sym)
    except Exception:
        return "Others"


def pf_cap(sym, override=""):
    ov = str(override or "").strip()
    if ov and ov.lower() not in ("nan", "none"):
        return ov
    sym = _pf_clean_sym(sym)
    if sym in NIFTY_50 or sym in _PF_NEXT50:
        return "Large Cap"
    if sym in MIDCAP_150 or sym in FNO_STOCKS:
        return "Mid Cap"
    return "Small Cap"


def build_portfolio_alloc_df(df_port, df_all_stocks):
    if df_port is None or df_port.empty:
        return pd.DataFrame()
    lu = {}
    if df_all_stocks is not None and not df_all_stocks.empty:
        lu = df_all_stocks.drop_duplicates(subset=['T']).set_index('T')[['P', 'Prev_C']].to_dict('index')
    rows = []
    for _, r in df_port.iterrows():
        sym = _pf_clean_sym(r.get('Symbol', ''))
        try:
            qty, bp = float(r['Quantity']), float(r['Buy_Price'])
        except Exception:
            continue
        if not sym or qty <= 0:
            continue
        ltp = float(lu.get(sym, {}).get('P', bp) or bp)
        pc = float(lu.get(sym, {}).get('Prev_C', ltp) or ltp)
        rows.append({'Symbol': sym, 'Qty': qty, 'Invested': bp * qty, 'Current': ltp * qty, 'Day': (ltp - pc) * qty,
                     'Sector': pf_sector(sym, r.get('Sector', '')), 'Cap': pf_cap(sym, r.get('Cap', ''))})
    out = pd.DataFrame(rows)
    if out.empty:
        return out
    return out.groupby(['Symbol', 'Sector', 'Cap'], as_index=False)[['Qty', 'Invested', 'Current', 'Day']].sum()


def _pf_donut(labels, values, center_text):
    fig = go.Figure(go.Pie(
        labels=list(labels), values=list(values), hole=0.64, sort=False, direction='clockwise',
        marker=dict(colors=[_PF_COLORS[i % len(_PF_COLORS)] for i in range(len(labels))], line=dict(color='#0e1117', width=2)),
        textinfo='none', hovertemplate='<b>%{label}</b><br>₹%{value:,.0f}<br>%{percent}<extra></extra>'))
    fig.update_layout(height=230, margin=dict(l=0, r=0, t=4, b=4), showlegend=False,
                      paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)',
                      annotations=[dict(text=center_text, x=0.5, y=0.5, showarrow=False, font=dict(size=13, color='#c9d1d9'))])
    return fig


def _pf_legend_html(labels, values):
    tot = float(sum(values)) or 1.0
    out = "<div style='font-size:12.5px;line-height:1.85;'>"
    for i, (l, v) in enumerate(zip(labels, values)):
        c = _PF_COLORS[i % len(_PF_COLORS)]
        out += (f"<div style='display:flex;justify-content:space-between;border-bottom:1px solid #21262d;'>"
                f"<span><span style='color:{c};'>●</span> {_html.escape(str(l))}</span>"
                f"<span style='color:#c9d1d9;'><b>{v / tot * 100:.2f}%</b></span></div>")
    return out + "</div>"


def render_portfolio_allocation(df_port, df_all_stocks):
    adf = build_portfolio_alloc_df(df_port, df_all_stocks)
    if adf.empty:
        st.info("Portfolio lo stocks add cheste allocation kanipistundi.")
        return
    basis = st.radio("Allocation basis", ["Current value", "Invested"], horizontal=True, key="pf_alloc_basis", label_visibility="collapsed")
    col = "Current" if basis == "Current value" else "Invested"
    total = float(adf[col].sum()) or 1.0

    sec = adf.groupby('Sector')[col].sum().sort_values(ascending=False)
    cap = adf.groupby('Cap')[col].sum().reindex(['Large Cap', 'Mid Cap', 'Small Cap']).dropna()
    stk = adf.set_index('Symbol')[col].sort_values(ascending=False)
    top = stk.head(8)
    if len(stk) > 8:
        top = pd.concat([top, pd.Series({'Others': float(stk.iloc[8:].sum())})])

    c1, c2, c3 = st.columns(3)
    with c1:
        st.markdown("**🏭 Sectors**")
        st.plotly_chart(_pf_donut(sec.index, sec.values, f"{len(sec)}<br>Sectors"), use_container_width=True, key="pf_don_sec", config={'displayModeBar': False})
        st.markdown(_pf_legend_html(sec.index, sec.values), unsafe_allow_html=True)
    with c2:
        st.markdown("**📏 Market Cap**")
        st.plotly_chart(_pf_donut(cap.index, cap.values, f"₹{total / 1e5:,.2f}L<br>{basis}"), use_container_width=True, key="pf_don_cap", config={'displayModeBar': False})
        st.markdown(_pf_legend_html(cap.index, cap.values), unsafe_allow_html=True)
        st.caption("Cap classification approx (Nifty100 = Large, Midcap/F&O = Mid, migata Small). Sheet lo 'Cap' column pedithe adi vadutundi.")
    with c3:
        st.markdown("**📦 Top Holdings**")
        st.plotly_chart(_pf_donut(top.index, top.values, f"{len(stk)}<br>Stocks"), use_container_width=True, key="pf_don_stk", config={'displayModeBar': False})
        st.markdown(_pf_legend_html(top.index, top.values), unsafe_allow_html=True)

    # ⚠️ Concentration alerts
    alerts = []
    for s, v in stk.head(3).items():
        if v / total > 0.20:
            alerts.append(f"⚠️ <b>{_html.escape(s)}</b> = {v / total * 100:.1f}% of portfolio (single-stock risk, 20% kante ekkuva)")
    for s, v in sec.items():
        if s not in ("Others",) and v / total > 0.35:
            alerts.append(f"⚠️ <b>{_html.escape(s)}</b> sector = {v / total * 100:.1f}% (35% kante ekkuva — diversification chudandi)")
    if alerts:
        st.markdown("<div style='background:#2d1f0e;border:1px solid #d29922;border-radius:8px;padding:8px 12px;margin:8px 0;font-size:13px;'>"
                    + "<br>".join(alerts) + "</div>", unsafe_allow_html=True)

    # 📋 Sector table
    g = adf.groupby('Sector').agg(Stocks=('Symbol', 'nunique'), Invested=('Invested', 'sum'), Current=('Current', 'sum'), Day=('Day', 'sum'))
    g['Weight'] = g[col] / total * 100
    g = g.sort_values('Weight', ascending=False)
    rows = ""
    for s, r in g.iterrows():
        pnl = r['Current'] - r['Invested']
        pct = (pnl / r['Invested'] * 100) if r['Invested'] > 0 else 0
        cc = "text-green" if pnl >= 0 else "text-red"
        dc = "text-green" if r['Day'] >= 0 else "text-red"
        rows += (f"<tr><td style='text-align:left;'>{_html.escape(str(s))}</td><td>{int(r['Stocks'])}</td><td><b>{r['Weight']:.2f}%</b></td>"
                 f"<td>₹{r['Invested']:,.0f}</td><td>₹{r['Current']:,.0f}</td><td class='{cc}'>₹{pnl:,.0f} ({pct:+.2f}%)</td><td class='{dc}'>₹{r['Day']:,.0f}</td></tr>")
    st.markdown("<table class='term-table'><thead><tr><th colspan='7' class='term-head-port'>🏭 SECTOR-WISE ALLOCATION</th></tr>"
                "<tr style='background-color:#21262d;'><th style='text-align:left;'>SECTOR</th><th>STOCKS</th><th>WEIGHT</th><th>INVESTED</th><th>CURRENT</th><th>P&L</th><th>DAY P&L</th></tr></thead>"
                f"<tbody>{rows}</tbody></table>", unsafe_allow_html=True)


@st.cache_data(ttl=1800, show_spinner=False)
def fetch_portfolio_benchmark_history(port_syms_tuple):
    """Fetches 1Y daily Close prices for NIFTY, BANKNIFTY and all portfolio stocks in one fast batch."""
    syms = [str(s).upper().replace(".NS", "").strip() for s in port_syms_tuple if str(s).strip()]
    tkrs = ["^NSEI", "^NSEBANK"] + [f"{s}.NS" for s in syms]
    close_dict = {}
    try:
        raw = yf.download(tkrs, period="1y", interval="1d", progress=False, group_by='ticker', threads=8, timeout=15)
        if raw is not None and not raw.empty:
            if isinstance(raw.columns, pd.MultiIndex):
                if 'Close' in raw.columns.levels[0]:
                    raw = raw.swaplevel(axis=1)
                lvl0 = set(raw.columns.get_level_values(0))
                for t in tkrs:
                    if t in lvl0 and 'Close' in raw[t].columns:
                        s = pd.to_numeric(raw[t]['Close'], errors='coerce').dropna()
                        if not s.empty:
                            s.index = pd.to_datetime(s.index).tz_localize(None).normalize()
                            close_dict[t] = s[~s.index.duplicated(keep='last')]
    except Exception:
        pass

    # Fallback to .BO for any portfolio stock missing on .NS
    for s in syms:
        if f"{s}.NS" not in close_dict:
            try:
                rb = yf.download(f"{s}.BO", period="1y", interval="1d", progress=False, timeout=8)
                if isinstance(rb.columns, pd.MultiIndex):
                    rb.columns = rb.columns.get_level_values(0)
                if not rb.empty and 'Close' in rb.columns:
                    sb = pd.to_numeric(rb['Close'], errors='coerce').dropna()
                    if not sb.empty:
                        sb.index = pd.to_datetime(sb.index).tz_localize(None).normalize()
                        close_dict[f"{s}.NS"] = sb[~sb.index.duplicated(keep='last')]
            except Exception:
                pass

    if not close_dict:
        return pd.DataFrame()
    df_c = pd.DataFrame(close_dict).sort_index()
    df_c.index = pd.to_datetime(df_c.index).tz_localize(None)
    return df_c.ffill()


def render_portfolio_vs_benchmark_section(df_port):
    """Renders (1) Weighted My Portfolio vs NIFTY vs BANKNIFTY chart and (2) Individual Portfolio Stocks vs Benchmark chart & Alpha table."""
    if df_port is None or df_port.empty:
        st.info("Portfolio lo stocks unte NIFTY & BANKNIFTY comparison charts kanipistayi.")
        return

    # Aggregate quantities per symbol
    qty_map = {}
    for _, r in df_port.iterrows():
        sym = _pf_clean_sym(r.get('Symbol', ''))
        try:
            q = float(r.get('Quantity', 0))
        except Exception:
            q = 0.0
        if sym and q > 0:
            qty_map[sym] = qty_map.get(sym, 0.0) + q

    if not qty_map:
        return

    port_syms = tuple(sorted(qty_map.keys()))
    df_hist = fetch_portfolio_benchmark_history(port_syms)
    if df_hist.empty or len(df_hist) < 2:
        st.warning("Historical benchmark data load avvaledu.")
        return

    tf_map = {
        "7 Days": pd.DateOffset(days=7),
        "15 Days": pd.DateOffset(days=15),
        "30 Days": pd.DateOffset(days=30),
        "2 Months": pd.DateOffset(months=2),
        "3 Months": pd.DateOffset(months=3),
        "6 Months": pd.DateOffset(months=6),
        "1 Year": pd.DateOffset(years=1),
    }

    c_tf, c_bm = st.columns([2.2, 1.0])
    with c_tf:
        sel_tf = st.radio(
            "⏱️ Growth Period:",
            list(tf_map.keys()),
            index=1,  # Default: 15 Days
            horizontal=True,
            key="pf_bm_tf_radio"
        )
    with c_bm:
        sel_bm = st.radio(
            "📊 Stock Benchmark:",
            ["NIFTY 50", "BANKNIFTY"],
            index=0,
            horizontal=True,
            key="pf_bm_idx_radio"
        )

    end_dt = df_hist.index.max()
    start_dt = end_dt - tf_map[sel_tf]
    df_win = df_hist[df_hist.index >= start_dt].copy()
    if len(df_win) < 2:
        df_win = df_hist.tail(5).copy()
    df_win = df_win.ffill().bfill()

    # 1. Compute Weighted Portfolio Value Series & % Growth
    valid_syms = [s for s in port_syms if f"{s}.NS" in df_win.columns and pd.notna(df_win[f"{s}.NS"].iloc[0]) and float(df_win[f"{s}.NS"].iloc[0]) > 0]
    if not valid_syms:
        st.info("Portfolio stocks history dorkaledu.")
        return

    port_val_series = sum(df_win[f"{s}.NS"] * qty_map[s] for s in valid_syms)
    port_pct = ((port_val_series / float(port_val_series.iloc[0])) - 1.0) * 100.0

    nifty_pct = ((df_win["^NSEI"] / float(df_win["^NSEI"].iloc[0])) - 1.0) * 100.0 if "^NSEI" in df_win.columns else pd.Series(0.0, index=df_win.index)
    bnk_pct = ((df_win["^NSEBANK"] / float(df_win["^NSEBANK"].iloc[0])) - 1.0) * 100.0 if "^NSEBANK" in df_win.columns else pd.Series(0.0, index=df_win.index)

    p_ret = float(port_pct.iloc[-1])
    n_ret = float(nifty_pct.iloc[-1])
    b_ret = float(bnk_pct.iloc[-1])
    alpha_n = p_ret - n_ret

    m1, m2, m3, m4 = st.columns(4)
    m1.metric(f"💼 My Portfolio ({sel_tf})", f"{p_ret:+.2f}%")
    m2.metric(f"📈 NIFTY 50 ({sel_tf})", f"{n_ret:+.2f}%")
    m3.metric(f"🏦 BANKNIFTY ({sel_tf})", f"{b_ret:+.2f}%")
    m4.metric("⚡ Alpha vs NIFTY", f"{alpha_n:+.2f}%", delta="Outperforming 🚀" if alpha_n >= 0 else "Underperforming ⚠️")

    # CHART 1: My Portfolio vs NIFTY vs BANKNIFTY
    fig1 = go.Figure()
    fig1.add_hline(y=0, line_dash="dot", line_color="#475569", line_width=1)
    fig1.add_trace(go.Scatter(
        x=df_win.index, y=port_pct, mode='lines', name=f'💼 My Portfolio ({p_ret:+.2f}%)',
        line=dict(color='#38bdf8', width=3),
        hovertemplate='<b>My Portfolio</b>: %{y:+.2f}%<extra></extra>'
    ))
    fig1.add_trace(go.Scatter(
        x=df_win.index, y=nifty_pct, mode='lines', name=f'📈 NIFTY 50 ({n_ret:+.2f}%)',
        line=dict(color='#22c55e', width=2, dash='dash'),
        hovertemplate='<b>NIFTY 50</b>: %{y:+.2f}%<extra></extra>'
    ))
    fig1.add_trace(go.Scatter(
        x=df_win.index, y=bnk_pct, mode='lines', name=f'🏦 BANKNIFTY ({b_ret:+.2f}%)',
        line=dict(color='#f59e0b', width=2, dash='dot'),
        hovertemplate='<b>BANKNIFTY</b>: %{y:+.2f}%<extra></extra>'
    ))
    fig1.update_layout(
        title=dict(text=f"💼 My Portfolio vs NIFTY 50 vs BANKNIFTY — {sel_tf} Growth (%)", font=dict(size=14, color='#e6edf3')),
        height=310, margin=dict(l=10, r=15, t=38, b=20),
        paper_bgcolor='#0d1117', plot_bgcolor='#0b0e14',
        hovermode='x unified',
        legend=dict(orientation='h', y=1.02, x=0, font=dict(color='#e6edf3', size=11)),
        xaxis=dict(showgrid=False, tickfont=dict(color='#9ca3af', size=10)),
        yaxis=dict(showgrid=True, gridcolor='#1e293b', ticksuffix='%', tickfont=dict(color='#9ca3af', size=10))
    )
    st.plotly_chart(fig1, use_container_width=True, key=f"pf_vs_idx_chart_{sel_tf}", config={'displayModeBar': False})

    # 2. Individual Portfolio Stocks Growth vs Selected Benchmark
    bm_series = nifty_pct if sel_bm == "NIFTY 50" else bnk_pct
    bm_ret_val = n_ret if sel_bm == "NIFTY 50" else b_ret

    stk_perf = []
    stk_pct_map = {}
    for s in valid_syms:
        ser = df_win[f"{s}.NS"]
        p0, p1 = float(ser.iloc[0]), float(ser.iloc[-1])
        spct = ((ser / p0) - 1.0) * 100.0
        s_ret = float(spct.iloc[-1])
        stk_pct_map[s] = spct
        stk_perf.append({
            "Symbol": s, "Start": p0, "Current": p1,
            "Growth": s_ret, "Alpha": s_ret - bm_ret_val
        })

    stk_perf.sort(key=lambda x: x["Growth"], reverse=True)
    all_sorted_syms = [x["Symbol"] for x in stk_perf]
    default_pick = all_sorted_syms if len(all_sorted_syms) <= 10 else (all_sorted_syms[:5] + all_sorted_syms[-5:])

    chosen_syms = st.multiselect(
        f"📌 Select Portfolio Stocks to Compare vs {sel_bm} ({sel_tf}):",
        options=all_sorted_syms,
        default=default_pick,
        key="pf_bm_stk_msel"
    )

    # CHART 2: Individual Portfolio Stocks vs Selected Benchmark
    fig2 = go.Figure()
    fig2.add_hline(y=0, line_dash="dot", line_color="#475569", line_width=1)
    fig2.add_trace(go.Scatter(
        x=df_win.index, y=bm_series, mode='lines', name=f'⭐ {sel_bm} ({bm_ret_val:+.2f}%)',
        line=dict(color='#ffd700', width=3, dash='dash'),
        hovertemplate=f'<b>{sel_bm}</b>: %{{y:+.2f}}%<extra></extra>'
    ))
    for i_c, sym_c in enumerate(chosen_syms):
        if sym_c in stk_pct_map:
            s_final = float(stk_pct_map[sym_c].iloc[-1])
            fig2.add_trace(go.Scatter(
                x=df_win.index, y=stk_pct_map[sym_c], mode='lines',
                name=f"{sym_c} ({s_final:+.1f}%)",
                line=dict(color=_PF_COLORS[i_c % len(_PF_COLORS)], width=1.8),
                hovertemplate=f'<b>{sym_c}</b>: %{{y:+.2f}}%<extra></extra>'
            ))

    fig2.update_layout(
        title=dict(text=f"📊 Individual Portfolio Stocks vs {sel_bm} — {sel_tf} Growth (%)", font=dict(size=14, color='#e6edf3')),
        height=350, margin=dict(l=10, r=15, t=38, b=20),
        paper_bgcolor='#0d1117', plot_bgcolor='#0b0e14',
        hovermode='x unified',
        legend=dict(font=dict(color='#e6edf3', size=10.5)),
        xaxis=dict(showgrid=False, tickfont=dict(color='#9ca3af', size=10)),
        yaxis=dict(showgrid=True, gridcolor='#1e293b', ticksuffix='%', tickfont=dict(color='#9ca3af', size=10))
    )
    st.plotly_chart(fig2, use_container_width=True, key=f"pf_stks_vs_bm_{sel_tf}_{sel_bm}", config={'displayModeBar': False})

    # TABLE: Outperformers vs Laggards Breakdown
    t_rows = ""
    for rk, item in enumerate(stk_perf, start=1):
        bg = "row-dark" if rk % 2 == 1 else "row-light"
        g_col = "text-green" if item["Growth"] >= 0 else "text-red"
        a_col = "text-green" if item["Alpha"] >= 0 else "text-red"
        if item["Alpha"] >= 2.0:
            verdict = "🚀 Leader (Beating Index)"
            v_col = "#3fb950"
        elif item["Alpha"] >= -1.5:
            verdict = "⚖️ Inline with Index"
            v_col = "#ffd700"
        else:
            verdict = "🩸 Laggard (Underperforming)"
            v_col = "#f85149"

        t_rows += (
            f"<tr class='{bg}'>"
            f"<td><b>{rk}</b></td>"
            f"<td class='t-symbol'><a href='?grid_sym={item['Symbol']}.NS' target='_self'>{item['Symbol']} 📌</a></td>"
            f"<td>₹{item['Start']:,.1f}</td>"
            f"<td>₹{item['Current']:,.1f}</td>"
            f"<td class='{g_col}'>{item['Growth']:+.2f}%</td>"
            f"<td style='color:#ffd700;'>{bm_ret_val:+.2f}%</td>"
            f"<td class='{a_col}'>{item['Alpha']:+.2f}%</td>"
            f"<td style='color:{v_col};font-weight:bold;font-size:10.5px;'>{verdict}</td>"
            f"</tr>"
        )

    st.markdown(
        f"<table class='term-table'><thead>"
        f"<tr><th colspan='8' class='term-head-port' style='background:#0f2942;'>🏆 PORTFOLIO STOCKS RELATIVE STRENGTH vs {sel_bm} ({sel_tf})</th></tr>"
        f"<tr style='background:#21262d;'>"
        f"<th style='width:5%;'>#</th><th style='text-align:left;width:14%;'>STOCK</th>"
        f"<th style='width:12%;'>START PRICE</th><th style='width:12%;'>CURRENT</th>"
        f"<th style='width:12%;'>STOCK %</th><th style='width:11%;'>{sel_bm} %</th>"
        f"<th style='width:12%;'>ALPHA</th><th style='width:22%;'>STRENGTH STATUS</th>"
        f"</tr></thead><tbody>{t_rows}</tbody></table>",
        unsafe_allow_html=True
    )
def render_portfolio_table(df_port, df_stocks, weekly_trends, port_sort="Default"):
    if df_port.empty: return "<div style='padding:20px; text-align:center; color:#8b949e; border: 1px dashed #30363d; border-radius:8px;'>Portfolio is empty. Add a stock using the option below!</div>"
    
    stock_lookup = df_stocks.drop_duplicates(subset=['T'], keep='first').set_index('T').to_dict('index')
    
    rows_data = []
    total_invested, total_current, total_day_pnl = 0, 0, 0
    today_dt = now_ist().date()
    
    for i, (_, row) in enumerate(df_port.iterrows()):
        sym = str(row['Symbol']).upper().strip()
        try: qty = float(row['Quantity'])
        except: qty = 0
        try: buy_p = float(row['Buy_Price'])
        except: buy_p = 0
        
        date_val = str(row.get('Date', '-')).strip()
        if date_val in ['nan', 'NaN', '']: date_val = '-'
        
        # Purchase nundi enni rojulu ayyindo calculate cheyadam (No. of Days)
        parsed_dt = pd.to_datetime(date_val, errors='coerce')
        if pd.notna(parsed_dt):
            days_held = max(0, (today_dt - parsed_dt.date()).days)
            sort_dt = parsed_dt.toordinal()
        else:
            days_held = 0
            sort_dt = 0
        
        live_row = stock_lookup.get(sym, None)
        trend_html = "➖"
        
        if live_row is not None:
            ltp = float(live_row['P'])
            prev_c = float(live_row['Prev_C'])
            fetch_t = live_row['Fetch_T']
            trend_state = weekly_trends.get(fetch_t, "Neutral")
            if trend_state == 'Bullish': trend_html = "🟢 Bullish"
            elif trend_state == 'Bearish': trend_html = "🔴 Bearish"
            else: trend_html = "⚪ Neutral"
        else:
            ltp, prev_c = buy_p, buy_p
            
        invested = buy_p * qty
        current = ltp * qty
        overall_pnl = current - invested
        pnl_pct = (overall_pnl / invested * 100) if invested > 0 else 0
        day_pnl = (ltp - prev_c) * qty
        
        total_invested += invested
        total_current += current
        total_day_pnl += day_pnl
        
        rows_data.append({
            'sym': sym, 'date': date_val, 'days_held': days_held, 'sort_dt': sort_dt,
            'qty': qty, 'buy_p': buy_p, 'ltp': ltp, 'trend_html': trend_html,
            'invested': invested, 'overall_pnl': overall_pnl, 'pnl_pct': pnl_pct, 'day_pnl': day_pnl
        })
        
    if port_sort == "Day P&L ⬆️": rows_data.sort(key=lambda x: x['day_pnl'], reverse=True)
    elif port_sort == "Day P&L ⬇️": rows_data.sort(key=lambda x: x['day_pnl'], reverse=False)
    elif port_sort == "Total P&L ⬆️": rows_data.sort(key=lambda x: x['overall_pnl'], reverse=True)
    elif port_sort == "Total P&L ⬇️": rows_data.sort(key=lambda x: x['overall_pnl'], reverse=False)
    elif port_sort == "P&L % ⬆️": rows_data.sort(key=lambda x: x['pnl_pct'], reverse=True)
    elif port_sort == "P&L % ⬇️": rows_data.sort(key=lambda x: x['pnl_pct'], reverse=False)
    elif port_sort == "Date (Newest) ⬇️": rows_data.sort(key=lambda x: x['sort_dt'], reverse=True)
    elif port_sort == "Date (Oldest) ⬆️": rows_data.sort(key=lambda x: x['sort_dt'], reverse=False)
    elif port_sort == "Days Held ⬆️": rows_data.sort(key=lambda x: x['days_held'], reverse=True)
    elif port_sort == "Days Held ⬇️": rows_data.sort(key=lambda x: x['days_held'], reverse=False)

    html = f'<table class="term-table"><thead><tr><th colspan="11" class="term-head-port">💼 LIVE PORTFOLIO TERMINAL</th></tr><tr style="background-color: #21262d;"><th style="text-align:left; width:11%;">STOCK</th><th style="width:9%;">BUY DATE</th><th style="width:6%; color:#ffd700;">DAYS</th><th style="width:5%;">QTY</th><th style="width:8%;">AVG</th><th style="width:8%;">LTP</th><th style="width:10%;">WK TREND</th><th style="width:12%;">INVESTED (₹)</th><th style="width:10%;">DAY P&L</th><th style="width:11%;">TOT P&L</th><th style="width:10%;">P&L %</th></tr></thead><tbody>'
    
    for i, rd in enumerate(rows_data):
        bg_class = "row-dark" if i % 2 == 0 else "row-light"
        tpnl_color = "text-green" if rd['overall_pnl'] >= 0 else "text-red"
        dpnl_color = "text-green" if rd['day_pnl'] >= 0 else "text-red"
        t_sign = "+" if rd['overall_pnl'] > 0 else ""
        d_sign = "+" if rd['day_pnl'] > 0 else ""
        days_str = f"{rd['days_held']}d" if rd['date'] != '-' else "-"
        html += f'<tr class="{bg_class}"><td class="t-symbol {tpnl_color}"><a href="https://in.tradingview.com/chart/?symbol=NSE:{rd["sym"]}" target="_blank">{rd["sym"]}</a></td><td>{rd["date"]}</td><td style="color:#ffd700; font-weight:bold;">{days_str}</td><td>{int(rd["qty"])}</td><td>{rd["buy_p"]:.2f}</td><td>{rd["ltp"]:.2f}</td><td style="font-size:10px;">{rd["trend_html"]}</td><td>{rd["invested"]:,.0f}</td><td class="{dpnl_color}">{d_sign}{rd["day_pnl"]:,.0f}</td><td class="{tpnl_color}">{t_sign}{rd["overall_pnl"]:,.0f}</td><td class="{tpnl_color}">{t_sign}{rd["pnl_pct"]:.2f}%</td></tr>'
    
    overall_total_pnl = total_current - total_invested
    overall_total_pct = (overall_total_pnl / total_invested * 100) if total_invested > 0 else 0
    o_color = "text-green" if overall_total_pnl >= 0 else "text-red"
    o_sign = "+" if overall_total_pnl > 0 else ""
    d_color = "text-green" if total_day_pnl >= 0 else "text-red"
    d_sign = "+" if total_day_pnl > 0 else ""
    
    try:
        df_closed = load_closed_trades()
        total_realized_pnl = pd.to_numeric(df_closed['PnL_Rs'], errors='coerce').sum() if not df_closed.empty else 0
    except:
        total_realized_pnl = 0
        
    actual_pnl_value = overall_total_pnl + total_realized_pnl
    ap_color = "text-green" if actual_pnl_value >= 0 else "text-red"
    ap_sign = "+" if actual_pnl_value > 0 else ""

    html += f'<tr class="port-total"><td colspan="8" style="text-align:right; padding-right:15px; font-size:12px;">TOTAL INVESTED: ₹{total_invested:,.0f} &nbsp;|&nbsp; CURRENT: ₹{total_current:,.0f} &nbsp;|&nbsp; ACTUAL P&L: <span class="{ap_color}">{ap_sign}₹{actual_pnl_value:,.0f}</span> &nbsp;|&nbsp; OVERALL P&L:</td><td class="{d_color}">{d_sign}₹{total_day_pnl:,.0f}</td><td class="{o_color}">{o_sign}₹{overall_total_pnl:,.0f}</td><td class="{o_color}">{o_sign}{overall_total_pct:.2f}%</td></tr>'
    html += "</tbody></table>"
    return html

def render_portfolio_swing_advice_table(df_port, df_stocks, weekly_trends):
    if df_port.empty: return ""
    
    stock_lookup = df_stocks.drop_duplicates(subset=['T'], keep='first').set_index('T').to_dict('index')
    
    html = f'<table class="term-table"><thead><tr><th colspan="8" class="term-head-swing">🤖 PORTFOLIO SWING ADVISOR (ACTION & LEVELS)</th></tr><tr style="background-color: #21262d;"><th style="text-align:left; width:15%;">STOCK</th><th style="width:10%;">AVG PRICE</th><th style="width:10%;">LTP</th><th style="width:10%;">P&L %</th><th style="width:12%;">WK TREND</th><th style="width:13%; color:#f85149;">🛑 TRAILING SL</th><th style="width:13%; color:#3fb950;">🎯 NEXT TARGET</th><th style="width:17%;">💡 ACTION ADVICE</th></tr></thead><tbody>'
    
    for i, (_, row) in enumerate(df_port.iterrows()):
        bg_class = "row-dark" if i % 2 == 0 else "row-light"
        sym = str(row['Symbol']).upper().strip()
        try: buy_p = float(row['Buy_Price'])
        except: buy_p = 0
        
        live_data = stock_lookup.get(sym, None)
        if live_data is None: continue
        ltp = float(live_data['P'])
        
        pnl_pct = ((ltp - buy_p) / buy_p * 100) if buy_p > 0 else 0
        pnl_color = "text-green" if pnl_pct >= 0 else "text-red"
        t_sign = "+" if pnl_pct > 0 else ""
        trend_state = weekly_trends.get(live_data['Fetch_T'], "Neutral")
        
        if pnl_pct >= 15:
            sl_val = buy_p * 1.10
            t1_val = buy_p * 1.25
            advice = "🔥 FREE RIDE (Hold)"; adv_color = "color:#00BFFF; font-weight:bold;"
        elif pnl_pct >= 10:
            sl_val = buy_p * 1.02
            t1_val = buy_p * 1.15
            advice = "🚀 BOOK 50% & TRAIL"; adv_color = "color:#3fb950; font-weight:bold;"
        elif pnl_pct >= 5:
            sl_val = buy_p * 0.98
            t1_val = buy_p * 1.10
            advice = "🟢 HOLD STRONG"; adv_color = "color:#2ea043;"
        elif pnl_pct <= -5:
            sl_val = buy_p * 0.95
            t1_val = buy_p * 1.10
            advice = "🔴 CUT LOSSES NOW!"; adv_color = "color:#f85149; font-weight:bold;"
        else:
            sl_val = buy_p * 0.95
            t1_val = buy_p * 1.10
            advice = "🟡 WATCH (In Zone)"; adv_color = "color:#ffd700;"

        if trend_state == 'Bearish' and pnl_pct < 0:
            advice = "🩸 BEARISH (Exit on Bounce)"; adv_color = "color:#f85149;"

        if trend_state == 'Bullish': trend_html = "🟢 Bull"
        elif trend_state == 'Bearish': trend_html = "🔴 Bear"
        else: trend_html = "⚪ Neut"
        
        row_str = f'<tr class="{bg_class}"><td class="t-symbol"><a href="https://in.tradingview.com/chart/?symbol=NSE:{sym}" target="_blank">{sym}</a></td>'
        row_str += f'<td>{buy_p:.2f}</td><td>{ltp:.2f}</td><td class="{pnl_color}">{t_sign}{pnl_pct:.2f}%</td><td style="font-size:10px;">{trend_html}</td>'
        row_str += f'<td style="color:#f85149; font-weight:bold;">{sl_val:.2f}</td><td style="color:#3fb950; font-weight:bold;">{t1_val:.2f}</td><td style="{adv_color}">{advice}</td></tr>'
        html += row_str
        
    html += "</tbody></table>"
    return html

def render_swing_terminal_table(df_subset):
    if df_subset.empty: return "<div style='padding:20px; text-align:center; color:#8b949e; border: 1px dashed #30363d; border-radius:8px;'>No Swing Trading Setups found right now.</div>"
    df_sorted = df_subset.reset_index(drop=True)
    _nw = "width:1%; white-space:nowrap; padding:6px 10px;"
    html = (
        f'<table class="term-table" style="table-layout:auto; width:100%;"><thead>'
        f'<tr><th colspan="10" class="term-head-swing">🌊 SWING TRADING RADAR (RANKED ALGORITHM)</th></tr>'
        f'<tr style="background-color: #21262d;">'
        f'<th style="{_nw}">RANK</th>'
        f'<th style="text-align:left; {_nw}">STOCK</th>'
        f'<th style="{_nw}">LTP</th>'
        f'<th style="{_nw}">DAY%</th>'
        f'<th style="{_nw}">VOL</th>'
        f'<th style="text-align:left; padding:6px 10px; min-width:340px;">STATUS</th>'
        f'<th style="{_nw} color:#f85149;">🛑 SL</th>'
        f'<th style="{_nw} color:#3fb950;">🎯 T1</th>'
        f'<th style="{_nw} color:#3fb950;">🎯 T2</th>'
        f'<th style="{_nw}">SCR</th>'
        f'</tr></thead><tbody>'
    )
    for i, row in df_sorted.iterrows():
        bg_class = "row-dark" if i % 2 == 0 else "row-light"
        day_color = "text-green" if row['Day_C'] >= 0 else "text-red"
        strat_icon = str(row.get('Strategy_Icon', ''))
        base_status = generate_status(row)
        custom_status = f"{strat_icon} | {base_status}".strip() if strat_icon else base_status
        w_ema10 = float(row['W_EMA10'])
        w_ema50 = float(row['W_EMA50'])
        ltp = float(row['P'])
        if ltp > w_ema10 and w_ema10 >= w_ema50: trend_state = 'Bullish'
        elif ltp < w_ema10 and w_ema10 <= w_ema50: trend_state = 'Bearish'
        else: trend_state = 'Neutral'
        is_down = trend_state == 'Bearish' or (trend_state == 'Neutral' and row['C'] < 0)
        if trend_state == 'Bullish': custom_status += " 🟢Trend"
        elif trend_state == 'Bearish': custom_status += " 🔴Trend"
        atr_val = row.get("ATR", row["P"] * 0.02)
        default_sl = (row["P"] + (1.5 * atr_val)) if is_down else (row["P"] - (1.5 * atr_val))
        default_t1 = (row["P"] - (1.5 * atr_val)) if is_down else (row["P"] + (1.5 * atr_val))
        default_t2 = (row["P"] - (3.0 * atr_val)) if is_down else (row["P"] + (3.0 * atr_val))
        sl_val = row.get('SL', default_sl)
        t1_val = row.get('T1', default_t1)
        t2_val = row.get('T2', default_t2)
        rank_badge = f"🏆 1" if i == 0 else f"{i+1}"
        row_str = f'<tr class="{bg_class}"><td style="{_nw}"><b>{rank_badge}</b></td><td class="t-symbol" style="{_nw}"><a href="https://in.tradingview.com/chart/?symbol=NSE:{row["T"]}" target="_blank">{row["T"]}</a></td>'
        row_str += f'<td style="{_nw}">{row["P"]:.2f}</td><td class="{day_color}" style="{_nw}">{row["Day_C"]:.2f}%</td><td style="{_nw}">{row["VolX"]:.1f}x</td><td style="font-size:11px; text-align:left; white-space:normal; line-height:1.35; padding:6px 10px; cursor:help;" title="{custom_status}">{custom_status}</td>'
        row_str += f'<td style="{_nw} color:#f85149; font-weight:bold;">{sl_val:.2f}</td><td style="{_nw} color:#3fb950; font-weight:bold;">{t1_val:.2f}</td>'
        row_str += f'<td style="{_nw} color:#3fb950; font-weight:bold;">{t2_val:.2f}</td><td style="{_nw} color:#ffd700;">{int(row["S"])}</td></tr>'
        html += row_str
    html += "</tbody></table>"
    return html

def render_highscore_terminal_table(df_subset):
    if df_subset is None or df_subset.empty:
        return "<div style='padding:20px; text-align:center; color:#8b949e; border: 1px dashed #30363d; border-radius:8px;'>No High Score Stocks (Score >= 10) found right now.</div>"
    
    df_valid = df_subset.copy()
    if df_valid.empty:
        return "<div style='padding:20px; text-align:center; color:#8b949e; border: 1px dashed #30363d; border-radius:8px;'>Prastutam Score >= 10 unna stocks levu.</div>"
    
    is_ai = 'AI_Prob' in df_valid.columns
    if is_ai:
        col_span = 12
        headers = '<th style="width:6%; color:#00BFFF;">🤖 AI</th><th style="width:6%;">SCORE</th>'
    else:
        col_span = 11
        headers = '<th style="width:7%;">SCORE</th>'

    if 'Strategy_Icon' in df_valid.columns and df_valid['Strategy_Icon'].astype(str).str.contains('🔴|SELL|DOWN|Stage 4|🩸|52WL', na=False).any():
        sell_mask = df_valid['Strategy_Icon'].astype(str).str.contains('🔴|SELL|DOWN|Stage 4|🩸|52WL', na=False)
    else:
        sell_mask = df_valid['Day_C'] < 0

    df_buy = df_valid[~sell_mask].reset_index(drop=True)
    df_sell = df_valid[sell_mask].reset_index(drop=True)

    def _build_hs_subtable(df_part, title_text, head_bg):
        if df_part.empty:
            return ""
        sub_html = f'<table class="term-table"><thead><tr><th colspan="{col_span}" class="term-head-high" style="background-color:{head_bg};">{title_text}</th></tr><tr style="background-color: #21262d;"><th style="width:4%;">RANK</th><th style="text-align:left; width:12%;">STOCK</th><th style="width:9%; color:#ffd700;">SECTOR</th><th style="width:8%;">LTP</th><th style="width:7%;">DAY%</th><th style="width:6%;">VOL</th><th style="width:17%;">STATUS</th><th style="width:10%; color:#f85149;">🛑 SL</th><th style="width:10%; color:#3fb950;">🎯 T1</th><th style="width:10%; color:#3fb950;">🎯 T2</th>{headers}</tr></thead><tbody>'
        for i, row in df_part.iterrows():
            bg_class = "row-dark" if i % 2 == 0 else "row-light"
            day_color = "text-green" if row['Day_C'] >= 0 else "text-red"
            strat_icon = str(row.get('Strategy_Icon', ''))
            base_status = generate_status(row)
            custom_status = f"{strat_icon} | {base_status}".strip() if strat_icon else base_status
            is_down = row['Day_C'] < 0
            atr_val = row.get("ATR", row["P"] * 0.02)
            default_sl = (row["P"] + (1.5 * atr_val)) if is_down else (row["P"] - (1.5 * atr_val))
            default_t1 = (row["P"] - (1.5 * atr_val)) if is_down else (row["P"] + (1.5 * atr_val))
            default_t2 = (row["P"] - (3.0 * atr_val)) if is_down else (row["P"] + (3.0 * atr_val))
            sl_val = row.get('SL', default_sl)
            t1_val = row.get('T1', default_t1)
            t2_val = row.get('T2', default_t2)
            rank_badge = f"🏆 1" if i == 0 else f"{i+1}"
            row_str = f'<tr class="{bg_class}"><td><b>{rank_badge}</b></td><td class="t-symbol"><a href="https://in.tradingview.com/chart/?symbol=NSE:{row["T"]}" target="_blank">{row["T"]}</a></td>'
            sec_name = row.get("Sector", "OTHER")
            sec_pts = int(row.get("Sector_Bonus", 0))
            if sec_pts > 0: sec_display = f"{sec_name}<br><span style='color:#00BFFF;'>({sec_pts} Pts)</span>"
            else: sec_display = f"{sec_name}"
            row_str += f'<td style="font-size:10px; color:#c9d1d9; font-weight:bold;">{sec_display}</td>'
            row_str += f'<td>{row["P"]:.2f}</td><td class="{day_color}">{row["Day_C"]:.2f}%</td><td>{row["VolX"]:.1f}x</td><td style="font-size:10px; cursor:help;" title="{custom_status}">{custom_status}</td>'
            row_str += f'<td style="color:#f85149; font-weight:bold;">{sl_val:.2f}</td><td style="color:#3fb950; font-weight:bold;">{t1_val:.2f}</td><td style="color:#3fb950; font-weight:bold;">{t2_val:.2f}</td>'
            if is_ai: row_str += f'<td style="color:#00BFFF; font-weight:bold; font-size:13px;">{int(row["AI_Prob"])}%</td><td style="color:#ffd700;">{int(row["S"])}</td></tr>'
            else: row_str += f'<td style="color:#ffd700;">{int(row["S"])}</td></tr>'
            sub_html += row_str
        sub_html += "</tbody></table>"
        return sub_html

    html_out = _build_hs_subtable(df_buy, "🟢 POSITIVE / BUY — HIGH SCORE RADAR (SCORE >= 10)", "#1e5f29")
    html_out += _build_hs_subtable(df_sell, "🔴 NEGATIVE / SELL — HIGH SCORE RADAR (SCORE >= 10)", "#b52524")
    return html_out

def render_levels_table(df_subset):
    if df_subset is None or df_subset.empty:
        return "<div style='padding:20px; text-align:center; color:#8b949e; border: 1px dashed #30363d; border-radius:8px;'>No Stocks found right now.</div>"
    
    df_valid = df_subset.copy()
    if df_valid.empty:
        return "<div style='padding:20px; text-align:center; color:#8b949e; border: 1px dashed #30363d; border-radius:8px;'>Prastutam Score >= 10 unna stocks levu.</div>"

    sell_mask = df_valid['Day_C'] < 0
    df_buy = df_valid[~sell_mask].reset_index(drop=True)
    df_sell = df_valid[sell_mask].reset_index(drop=True)

    def _build_lvl_subtable(df_part, title_text, head_bg):
        if df_part.empty:
            return ""
        sub_html = f'<table class="term-table"><thead><tr><th colspan="10" class="term-head-levels" style="background-color:{head_bg};">{title_text}</th></tr><tr style="background-color: #21262d;"><th style="width:4%;">RANK</th><th style="text-align:left; width:13%;">STOCK</th><th style="width:9%;">LTP</th><th style="width:9%;">DAY%</th><th style="width:8%;">VOL</th><th style="width:17%;">STATUS</th><th style="width:11%; color:#f85149;">🛑 STOP LOSS</th><th style="width:11%; color:#3fb950;">🎯 TARGET 1</th><th style="width:11%; color:#3fb950;">🎯 TARGET 2</th><th style="width:7%;">SCORE</th></tr></thead><tbody>'
        for i, row in df_part.iterrows():
            bg_class = "row-dark" if i % 2 == 0 else "row-light"
            day_color = "text-green" if row['Day_C'] >= 0 else "text-red"
            strat_icon = str(row.get('Strategy_Icon', ''))
            base_status = generate_status(row)
            custom_status = f"{strat_icon} | {base_status}".strip() if strat_icon else base_status
            is_down = row['Day_C'] < 0
            atr_val = row.get("ATR", row["P"] * 0.02)
            default_sl = (row["P"] + (1.5 * atr_val)) if is_down else (row["P"] - (1.5 * atr_val))
            default_t1 = (row["P"] - (1.5 * atr_val)) if is_down else (row["P"] + (1.5 * atr_val))
            default_t2 = (row["P"] - (3.0 * atr_val)) if is_down else (row["P"] + (3.0 * atr_val))
            sl_val = row.get('SL', default_sl)
            t1_val = row.get('T1', default_t1)
            t2_val = row.get('T2', default_t2)
            rank_badge = f"🏆 1" if i == 0 else f"{i+1}"
            row_str = f'<tr class="{bg_class}"><td><b>{rank_badge}</b></td><td class="t-symbol"><a href="https://in.tradingview.com/chart/?symbol=NSE:{row["T"]}" target="_blank">{row["T"]}</a></td>'
            row_str += f'<td>{row["P"]:.2f}</td><td class="{day_color}">{row["Day_C"]:.2f}%</td><td>{row["VolX"]:.1f}x</td><td style="font-size:10px; cursor:help;" title="{custom_status}">{custom_status}</td>'
            row_str += f'<td style="color:#f85149; font-weight:bold;">{sl_val:.2f}</td><td style="color:#3fb950; font-weight:bold;">{t1_val:.2f}</td>'
            row_str += f'<td style="color:#3fb950; font-weight:bold;">{t2_val:.2f}</td><td style="color:#ffd700;">{int(row["S"])}</td></tr>'
            sub_html += row_str
        sub_html += "</tbody></table>"
        return sub_html

    html_out = _build_lvl_subtable(df_buy, "🟢 POSITIVE / BUY — INTRADAY TRADING LEVELS", "#004d40")
    html_out += _build_lvl_subtable(df_sell, "🔴 NEGATIVE / SELL — INTRADAY TRADING LEVELS", "#7f1d1d")
    return html_out

@st.cache_data(ttl=1800, show_spinner=False)
def _fetch_closed_trades_chart_data(syms_tuple):
    """Closed trades stocks kosam 1Y daily OHLC batch download chesi 30 mins cache chestundi."""
    out = {}
    syms = [str(s).upper().strip() for s in dict.fromkeys(syms_tuple) if str(s).strip()]
    if not syms:
        return out

    tkrs = [f"{s}.NS" for s in syms]
    try:
        raw = yf.download(tkrs, period="1y", interval="1d", progress=False, group_by="ticker", threads=8, timeout=15)
        if raw is not None and not raw.empty:
            if len(tkrs) == 1:
                d = raw.copy()
                if isinstance(d.columns, pd.MultiIndex):
                    d.columns = d.columns.get_level_values(-1)
                d = d.dropna(subset=["Open", "High", "Low", "Close"])
                if not d.empty:
                    d.index = pd.to_datetime(d.index).tz_localize(None)
                    out[syms[0]] = d
            elif isinstance(raw.columns, pd.MultiIndex):
                if "Close" in raw.columns.levels[0] and tkrs[0] not in raw.columns.levels[0]:
                    raw = raw.swaplevel(axis=1)
                lvl0 = set(raw.columns.get_level_values(0))
                for s, t in zip(syms, tkrs):
                    if t in lvl0:
                        d = raw[t].dropna(subset=["Open", "High", "Low", "Close"]).copy()
                        if not d.empty:
                            d.index = pd.to_datetime(d.index).tz_localize(None)
                            out[s] = d
    except Exception:
        pass

    # .NS lo dorkani stocks ki .BO fallback
    for s in syms:
        if s not in out:
            try:
                rb = yf.download(f"{s}.BO", period="1y", interval="1d", progress=False, timeout=8)
                if isinstance(rb.columns, pd.MultiIndex):
                    rb.columns = rb.columns.get_level_values(0)
                rb = rb.dropna(subset=["Open", "High", "Low", "Close"])
                if not rb.empty:
                    rb.index = pd.to_datetime(rb.index).tz_localize(None)
                    out[s] = rb
            except Exception:
                pass
    return out


def _build_closed_trade_hover_svg(sym, df_d, buy_p, sell_p, buy_date_str, sell_date_str, pnl_rs, pnl_pct, qty=1):
    """Hover popup kosam Buy/Sell price lines & date markers tho Daily Candlestick SVG build chestundi."""
    safe_sym = _html.escape(sym)
    p_col = "#3fb950" if pnl_rs >= 0 else "#f85149"
    p_sign = "+" if pnl_rs > 0 else ""

    if df_d is None or df_d.empty or len(df_d) < 2:
        return (
            f"<div class='ct-mini-card'>"
            f"<div class='ct-mini-hdr'><b>{safe_sym}</b>"
            f"<span style='color:{p_col};font-weight:bold;'>{p_sign}₹{pnl_rs:,.0f} ({p_sign}{pnl_pct:.1f}%)</span></div>"
            f"<div style='padding:26px 10px;text-align:center;color:#8b949e;font-size:11px;'>"
            f"Chart data unavailable for {safe_sym}</div></div>"
        )

    d = df_d.sort_index().copy()
    d["EMA20"] = d["Close"].ewm(span=20, adjust=False).mean()
    cur_ltp = float(d["Close"].iloc[-1])

    b_dt = pd.to_datetime(buy_date_str, errors="coerce") if buy_date_str not in ("-", "", "nan", "NaN") else pd.NaT
    s_dt = pd.to_datetime(sell_date_str, errors="coerce") if sell_date_str not in ("-", "", "nan", "NaN") else pd.NaT

    # Buy/Sell dates ki daggara unna crisp window slice cheyadam (max ~75 candles)
    if pd.notna(b_dt) and pd.notna(s_dt):
        win_start = b_dt - pd.Timedelta(days=15)
        win_end = s_dt + pd.Timedelta(days=25)
        d_win = d[(d.index >= win_start) & (d.index <= win_end)]
        if len(d_win) < 15:
            d_win = d.tail(65)
        elif len(d_win) > 85:
            d_win = d_win.tail(85)
    elif pd.notna(s_dt):
        win_start = s_dt - pd.Timedelta(days=75)
        win_end = s_dt + pd.Timedelta(days=25)
        d_win = d[(d.index >= win_start) & (d.index <= win_end)]
        if len(d_win) < 15:
            d_win = d.tail(65)
    else:
        d_win = d.tail(65)

    d_win = d_win.copy()
    n_bars = len(d_win)
    if n_bars < 2:
        d_win = d.tail(30).copy()
        n_bars = len(d_win)

    y_vals = [float(d_win["Low"].min()), float(d_win["High"].max())]
    if buy_p > 0:
        y_vals.append(buy_p)
    if sell_p > 0:
        y_vals.append(sell_p)
    y_min, y_max = min(y_vals), max(y_vals)
    y_rng = max(y_max - y_min, max(buy_p, sell_p, cur_ltp, 1.0) * 0.015)
    y_lo = y_min - y_rng * 0.14
    y_hi = y_max + y_rng * 0.14

    W, H_svg = 360, 170
    p_top, p_bot = 10, 146
    step_x = (W - 62) / max(n_bars, 1)
    bar_w = max(2.2, min(6.0, step_x * 0.68))

    def py(val):
        return round(p_bot - ((float(val) - y_lo) / (y_hi - y_lo)) * (p_bot - p_top), 1)

    # Buy & Sell date nearest bar indices
    b_idx, s_idx = None, None
    if pd.notna(b_dt) and d_win.index[0] <= b_dt + pd.Timedelta(days=4) and d_win.index[-1] >= b_dt - pd.Timedelta(days=4):
        b_idx = int(np.argmin(np.abs((d_win.index - b_dt).days)))
    if pd.notna(s_dt) and d_win.index[0] <= s_dt + pd.Timedelta(days=4) and d_win.index[-1] >= s_dt - pd.Timedelta(days=4):
        s_idx = int(np.argmin(np.abs((d_win.index - s_dt).days)))

    elems = []
    ema_pts = []
    for idx in range(n_bars):
        cx = round(6 + idx * step_x + step_x * 0.5, 1)
        o_v = float(d_win["Open"].iloc[idx])
        h_v = float(d_win["High"].iloc[idx])
        l_v = float(d_win["Low"].iloc[idx])
        c_v = float(d_win["Close"].iloc[idx])
        em_v = float(d_win["EMA20"].iloc[idx])

        col = "#2ea043" if c_v >= o_v else "#da3633"
        yh, yl, yo, yc = py(h_v), py(l_v), py(o_v), py(c_v)
        elems.append(f"<line x1='{cx}' y1='{yh}' x2='{cx}' y2='{yl}' stroke='{col}' stroke-width='1.1'/>")
        elems.append(f"<rect x='{round(cx - bar_w/2, 1)}' y='{min(yo, yc)}' width='{round(bar_w, 1)}' height='{max(1.5, abs(yc - yo))}' fill='{col}'/>")
        ema_pts.append(f"{cx},{py(em_v)}")

        if idx == b_idx:
            elems.append(f"<text x='{cx}' y='{min(p_bot + 9, yl + 10)}' fill='#38bdf8' font-size='8.5' font-family='monospace' font-weight='bold' text-anchor='middle'>▲B</text>")
        if idx == s_idx:
            elems.append(f"<text x='{cx}' y='{max(p_top + 6, yh - 3)}' fill='{p_col}' font-size='8.5' font-family='monospace' font-weight='bold' text-anchor='middle'>▼S</text>")

    elems.append(f"<polyline fill='none' stroke='#00BFFF' stroke-width='1.2' stroke-dasharray='4,3' opacity='0.85' points='{' '.join(ema_pts)}'/>")

    # Buy & Sell Horizontal Lines + Non-overlapping Price Labels
    by = py(buy_p) if buy_p > 0 else None
    sy = py(sell_p) if sell_p > 0 else None
    by_lbl, sy_lbl = by, sy
    if by_lbl is not None and sy_lbl is not None and abs(by_lbl - sy_lbl) < 13:
        if by_lbl >= sy_lbl:
            by_lbl = min(p_bot - 4, by_lbl + 6.5)
            sy_lbl = max(p_top + 7, sy_lbl - 6.5)
        else:
            by_lbl = max(p_top + 7, by_lbl - 6.5)
            sy_lbl = min(p_bot - 4, sy_lbl + 6.5)

    if by is not None:
        elems.append(f"<line x1='6' y1='{by}' x2='{W - 56}' y2='{by}' stroke='#38bdf8' stroke-width='1.2' stroke-dasharray='4,3'/>")
        elems.append(f"<rect x='{W - 55}' y='{by_lbl - 6.5}' width='53' height='12.5' rx='2' fill='#38bdf8'/>")
        elems.append(f"<text x='{W - 28.5}' y='{by_lbl + 2.5}' fill='#0b0e14' font-size='8' font-family='monospace' font-weight='bold' text-anchor='middle'>B:{buy_p:.1f}</text>")

    if sy is not None:
        elems.append(f"<line x1='6' y1='{sy}' x2='{W - 56}' y2='{sy}' stroke='{p_col}' stroke-width='1.2' stroke-dasharray='4,3'/>")
        elems.append(f"<rect x='{W - 55}' y='{sy_lbl - 6.5}' width='53' height='12.5' rx='2' fill='{p_col}'/>")
        elems.append(f"<text x='{W - 28.5}' y='{sy_lbl + 2.5}' fill='#0b0e14' font-size='8' font-family='monospace' font-weight='bold' text-anchor='middle'>S:{sell_p:.1f}</text>")

    dt_start = d_win.index[0].strftime("%d-%b")
    dt_end = d_win.index[-1].strftime("%d-%b")
    elems.append(f"<text x='6' y='{H_svg - 3}' fill='#8b949e' font-size='8.5' font-family='monospace'>{dt_start}</text>")
    elems.append(f"<text x='{W - 58}' y='{H_svg - 3}' fill='#8b949e' font-size='8.5' font-family='monospace' text-anchor='end'>{dt_end}</text>")

    post_sell_pct = ((cur_ltp - sell_p) / sell_p * 100.0) if sell_p > 0 else 0.0
    post_sell_amt = (cur_ltp - sell_p) * qty if (sell_p > 0 and qty > 0) else 0.0
    ps_col = "#3fb950" if post_sell_pct >= 0 else "#f85149"
    ps_amt_sign = "+" if post_sell_amt > 0 else ""

    return (
        f"<div class='ct-mini-card'>"
        f"<div class='ct-mini-hdr'>"
        f"<span><b style='color:#fff;font-size:12.5px;'>{safe_sym}</b> "
        f"<span style='color:#8b949e;font-size:10px;'>(1D Chart)</span></span>"
        f"<span style='color:{p_col};font-weight:bold;font-size:11px;'>{p_sign}₹{pnl_rs:,.0f} ({p_sign}{pnl_pct:.1f}%)</span>"
        f"</div>"
        f"<div class='ct-mini-sub'>"
        f"<span style='color:#38bdf8;'>Buy: ₹{buy_p:.1f}</span> &nbsp;→&nbsp; "
        f"<span style='color:{p_col};'>Sell: ₹{sell_p:.1f}</span> &nbsp;|&nbsp; "
        f"<span style='color:#ffd700;'>Now: ₹{cur_ltp:.1f} "
        f"<span style='color:{ps_col};font-weight:bold;'>({post_sell_pct:+.1f}%, {ps_amt_sign}₹{post_sell_amt:,.0f})</span></span>"
        f"</div>"
        f"<svg width='100%' height='{H_svg}' viewBox='0 0 {W} {H_svg}' preserveAspectRatio='none' "
        f"style='background:#0b0e14;display:block;border-radius:4px;border:1px solid #21262d;'>"
        + "".join(elems)
        + "</svg></div>"
    )


def render_closed_trades_table(df_closed):
    if df_closed.empty:
        return "<div style='padding:20px; text-align:center; color:#8b949e; border:1px dashed #30363d; border-radius:8px;'>No closed trades yet. Sell a stock to book P&L!</div>"

    # Unique symbols annitiki okesari 1Y daily chart data fetch (cached 30 min)
    valid_syms = tuple(sorted({
        str(s).upper().strip()
        for s in df_closed.get("Symbol", []).tolist()
        if pd.notna(s) and str(s).strip() != ""
    }))
    chart_map = _fetch_closed_trades_chart_data(valid_syms)

    css = """
    <style>
    div[data-testid="stExpanderDetails"]:has(.ct-table),
    div[data-testid="stMarkdownContainer"]:has(.ct-table),
    .ct-table, .ct-table tbody, .ct-table tr {
        overflow: visible !important;
    }
    .ct-table td.ct-sym-cell {
        overflow: visible !important;
        position: relative !important;
    }
    .ct-table td.ct-sym-cell:hover {
        z-index: 99999 !important;
    }
    .ct-hover-wrap {
        position: relative;
        display: inline-block;
        cursor: pointer;
    }
    .ct-sym-label {
        border-bottom: 1px dashed rgba(88, 166, 255, 0.7);
        padding-bottom: 1px;
        transition: color 0.15s;
    }
    .ct-hover-wrap:hover .ct-sym-label {
        color: #58a6ff !important;
        border-bottom: 1px solid #58a6ff;
    }
    .ct-mini-pop {
        display: none;
        position: absolute;
        left: calc(100% + 10px);
        width: 378px;
        z-index: 999999;
        pointer-events: auto;
    }
    /* Mouse stock name nundi popup meedaki velletappudu flicker avvakunda bridge */
    .ct-mini-pop::before {
        content: "";
        position: absolute;
        top: 0;
        left: -14px;
        width: 14px;
        height: 100%;
    }
    .ct-pop-top { top: -8px; }
    .ct-pop-mid { top: 50%; transform: translateY(-50%); }
    .ct-pop-bot { bottom: -8px; }
    .ct-hover-wrap:hover .ct-mini-pop,
    .ct-mini-pop:hover {
        display: block !important;
    }
    .ct-mini-card {
        background: #0d1117;
        border: 1.5px solid #38bdf8;
        border-radius: 8px;
        padding: 8px 9px;
        box-shadow: 0 10px 28px rgba(0, 0, 0, 0.92);
        text-align: left;
        white-space: normal;
    }
    .ct-mini-hdr {
        display: flex;
        justify-content: space-between;
        align-items: center;
        margin-bottom: 3px;
        padding-bottom: 3px;
        border-bottom: 1px solid #21262d;
    }
    .ct-mini-sub {
        font-size: 10px;
        font-family: monospace;
        margin-bottom: 5px;
        color: #c9d1d9;
    }
    </style>
    """

    html = css + (
        '<table class="term-table ct-table"><thead>'
        '<tr><th colspan="8" style="background-color:#4a148c; color:white; text-align:left; padding-left:10px;">'
        '📜 CLOSED TRADES (TRADE BOOK & P&L) — Hover on Stock Name for Mini Chart</th></tr>'
        '<tr style="background-color: #21262d;">'
        '<th style="width:12%; text-align:left;">BUY DATE</th>'
        '<th style="width:12%; text-align:left;">SELL DATE</th>'
        '<th style="width:14%; text-align:left;">STOCK</th>'
        '<th style="width:8%;">QTY</th>'
        '<th style="width:13%;">BUY AVG</th>'
        '<th style="width:13%;">SELL AVG</th>'
        '<th style="width:15%;">REALIZED P&L (₹)</th>'
        '<th style="width:13%;">P&L %</th>'
        '</tr></thead><tbody>'
    )

    total_realized_pnl = 0.0
    n_rows = len(df_closed)

    for i, (_, row) in enumerate(df_closed.iterrows()):
        bg_class = "row-dark" if i % 2 == 0 else "row-light"
        sym_raw = row.get("Symbol", "")
        sym = "" if pd.isna(sym_raw) else str(sym_raw).upper().strip()

        try: qty = int(float(row.get("Quantity", 0)))
        except: qty = 0
        try: buy_p = float(row.get("Buy_Price", 0))
        except: buy_p = 0.0
        try: sell_p = float(row.get("Sell_Price", 0))
        except: sell_p = 0.0
        try: pnl_rs = float(row.get("PnL_Rs", 0))
        except: pnl_rs = 0.0
        try: pnl_pct = float(row.get("PnL_Pct", 0))
        except: pnl_pct = 0.0

        total_realized_pnl += pnl_rs
        p_color = "text-green" if pnl_rs >= 0 else "text-red"
        p_sign = "+" if pnl_rs > 0 else ""

        buy_date_val = str(row.get("Buy_Date", "-")).strip()
        if buy_date_val in ["nan", "NaN", ""]:
            buy_date_val = "-"
        sell_date_val = str(row.get("Sell_Date", "-")).strip()
        if sell_date_val in ["nan", "NaN", ""]:
            sell_date_val = "-"

        # Top rows ki kinda, bottom rows ki paina open ayyela position adjust
        if n_rows <= 3 or i < 2:
            pop_pos_cls = "ct-pop-top"
        elif i >= n_rows - 3:
            pop_pos_cls = "ct-pop-bot"
        else:
            pop_pos_cls = "ct-pop-mid"

        mini_svg = _build_closed_trade_hover_svg(
            sym, chart_map.get(sym), buy_p, sell_p, buy_date_val, sell_date_val, pnl_rs, pnl_pct, qty
        )
        
        html += (
            f'<tr class="{bg_class}">'
            f'<td style="text-align:left;">{buy_date_val}</td>'
            f'<td style="text-align:left;">{sell_date_val}</td>'
            f'<td class="t-symbol ct-sym-cell {p_color}" style="text-align:left;">'
            f'<div class="ct-hover-wrap">'
            f'<span class="ct-sym-label">{_html.escape(sym)}</span>'
            f'<div class="ct-mini-pop {pop_pos_cls}">{mini_svg}</div>'
            f'</div></td>'
            f'<td>{qty}</td>'
            f'<td>{buy_p:.2f}</td>'
            f'<td>{sell_p:.2f}</td>'
            f'<td class="{p_color}">{p_sign}{pnl_rs:,.2f}</td>'
            f'<td class="{p_color}">{p_sign}{pnl_pct:.2f}%</td>'
            f'</tr>'
        )

    tot_color = "text-green" if total_realized_pnl >= 0 else "text-red"
    tot_sign = "+" if total_realized_pnl > 0 else ""
    html += (
        f'<tr class="port-total">'
        f'<td colspan="6" style="text-align:right; padding-right:15px; font-size:13px;">NET REALIZED P&L:</td>'
        f'<td colspan="2" class="{tot_color}" style="font-size:14px; text-align:center;">{tot_sign}₹{total_realized_pnl:,.2f}</td>'
        f'</tr></tbody></table>'
    )
    return html
# --- 6. FETCH DATA ---

df = fetch_all_data()

if not df.empty:
    with LIVE_PRICES_LOCK:
        live_prices_snapshot = dict(LIVE_PRICES_GLOBAL)
    for i, row in df.iterrows():
        clean_sym = str(row['Fetch_T']).replace(".NS", "")
        if clean_sym in live_prices_snapshot:
            new_ltp = live_prices_snapshot[clean_sym]
            df.at[i, 'P'] = new_ltp
            open_p = df.at[i, 'O']
            prev_c = df.at[i, 'Prev_C']
            if open_p > 0: df.at[i, 'Day_C'] = ((new_ltp - open_p) / open_p) * 100
            if prev_c > 0: df.at[i, 'C'] = ((new_ltp - prev_c) / prev_c) * 100

all_names = []
if not df.empty:
    all_names = sorted(df[(~df['Is_Sector']) & (~df['Is_Index']) & (~df['Is_Commodity'])]['T'].unique().tolist())

# =========================================================
# --- 7. UI SETTINGS & TRADINGVIEW PRO GRID ENGINE (COMPLETE) ---
# =========================================================
import streamlit.components.v1 as components
import calendar

if 'grid_layout_mode' not in st.session_state:
    st.session_state.grid_layout_mode = "Off"  # "Off", "1", "2", "4", "6"
if 'pro_grid_theme' not in st.session_state:
    st.session_state.pro_grid_theme = "Light (White)"
if 'pro_grid_inds' not in st.session_state:
    st.session_state.pro_grid_inds = ["VWAP", "EMAs", "Pivots(R1,S1)", "S&R"]
if 'inspected_stock' not in st.session_state:
    st.session_state.inspected_stock = "NIFTY"
if 'wl_sort_col' not in st.session_state:
    st.session_state.wl_sort_col = None
if 'wl_sort_asc' not in st.session_state:
    st.session_state.wl_sort_asc = False
if 'selected_ai_strats' not in st.session_state:
    st.session_state.selected_ai_strats = [
        ADAPTIVE_STRAT,
        "All Day Trading Moves 🚀"
    ]
if 'selected_sw_strats' not in st.session_state:
    st.session_state.selected_sw_strats = ["📈 Minervini Trend Template (VCP)"]

# --- CSS: ZERO SIDE MARGINS + EXCEL WATCHLIST + COMPACT MULTI-CHART GRID ---
st.markdown("""
    <style>
    /* 1. Zero-Gap Top Header (2nd Screenshot లాగా న్యూస్ బార్ కింద అస్సలు గ్యాప్ లేకుండా) */
    header[data-testid="stHeader"] {
        height: 30px !important;
        min-height: 30px !important;
        background: transparent !important;
        border: none !important;
        z-index: 999990 !important;
    }
    div[data-testid="stAppViewBlockContainer"],
    section.main > div {
        padding-top: 0px !important;
        padding-bottom: 0px !important;
        padding-left: 0.15rem !important;
        padding-right: 0.15rem !important;
        max-width: 100% !important;
        width: 100% !important;
    }
    .block-container,
    div[data-testid="stMainBlockContainer"] {
        padding-top: 32px !important; /* కేవలం ఒకేసారి 32px ప్యాడింగ్ */
        padding-bottom: 0.1rem !important;
        padding-left: 0.15rem !important;
        padding-right: 0.15rem !important;
        max-width: 100% !important;
        width: 100% !important;
    }
    /* పైన ఉన్న <style> బ్లాక్స్ మరియు దాగి ఉన్న Mini-Chart కంటైనర్ల వల్ల వచ్చే ఖాళీ లైన్స్ తొలగింపు */
    div[data-testid="stElementContainer"]:has(> div > style),
    div[data-testid="stElementContainer"]:has(> div > div > style),
    div[data-testid="stElementContainer"]:has(.sniper-5m-mini-container[style*="display:none"]),
    div[data-testid="stElementContainer"]:has(.sniper-5m-mini-container[style*="display: none"]) {
        display: none !important;
        margin: 0px !important;
        padding: 0px !important;
        height: 0px !important;
    }
    /* NEGATIVE / SELL మరియు POSITIVE / BUY హెడ్డింగ్స్ కట్ అవ్వకుండా పూర్తిగా కనిపించేలా */
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .left-main-scroll-marker) {
        gap: 6px !important;
    }
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .left-main-scroll-marker) div[data-testid="stMarkdownContainer"] {
        margin-bottom: 0px !important;
    }
    div[data-testid="stExpander"] {
        margin-top: 0px !important;
        margin-bottom: 0px !important;
    }
    .block-container > div > div > div > hr { display: none !important; }

    /* 2. Fix Select Strategies Popover Checkbox Overlap */
    div[data-testid="stVerticalBlock"] > div[data-testid="stElementContainer"]:has(div[data-testid="stCheckbox"]) {
        margin-bottom: 0px !important;
        position: static !important;
    }
    div[data-testid="stPopoverBody"] div[data-testid="stElementContainer"]:has(div[data-testid="stCheckbox"]) {
        margin-bottom: 6px !important;
        position: static !important;
    }
    div[data-testid="stPopoverBody"] div[data-testid="stCheckbox"] label {
        padding: 4px 2px !important;
        min-height: 24px !important;
    }
    div[data-testid="stVerticalBlock"]:has(> div:nth-child(1) .fluid-board) > div:nth-child(1) {
        display: block !important;
    }

    /* 3. Deep Black Mini-Chart Grid (Auto-Adjusts up to 8 Charts on Hide/Zoom & 3 Charts on Mobile) */
    .stApp { background-color: #0b0e14 !important; }
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .pro-mini-board) {
        display: grid !important;
        gap: 6px !important;
        align-items: start !important;
        width: 100% !important;
    }
    div[data-testid="stElementContainer"]:has(.pro-mini-board) { display: none !important; }

    /* Desktop & Laptop: 5 charts in 80% view -> 6-7 charts when 20% hidden -> up to 8 charts on Zoom Out */
    @media screen and (min-width: 769px) {
        div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .pro-mini-board) {
            grid-template-columns: repeat(auto-fill, minmax(max(190px, calc((100% - 48px) / 8)), 1fr)) !important;
            gap: 6px !important;
        }
    }

    /* Mobile: Default & Hide renditilo 2 Charts per row (Hide chesaka aa 2 charts full width ki expand avtayi) */
    @media screen and (max-width: 768px) {
        /* 1. Default Mobile View (64:36 Split): 2 Charts per row */
        div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .pro-mini-board) {
            grid-template-columns: repeat(2, minmax(0, 1fr)) !important;
            gap: 4px !important;
        }

        /* 2. Full-Screen Mobile View (After clicking ▶ HIDE): Same 2 Charts wide & clear ga expand avtayi */
        div[data-testid="stColumn"][style*="100%"] div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .pro-mini-board),
        body.hide-right-20 div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .pro-mini-board) {
            grid-template-columns: repeat(2, minmax(0, 1fr)) !important;
            gap: 6px !important;
        }

        div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .pro-mini-board) > div div[data-testid="stElementContainer"]:has(div[data-testid="stCheckbox"]) {
            transform: scale(0.82);
            transform-origin: top left;
            top: 4px !important;
            left: 3px !important;
        }
    }

        
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .pro-mini-board) > div {
        background-color: #0b0e14 !important;
        border: 1px solid #161b22 !important;
        border-radius: 6px !important;
        padding: 2px !important;
        position: relative !important;
        width: 100% !important;
        min-width: 0 !important;
        max-width: 100% !important;
        overflow: hidden !important;
        box-sizing: border-box !important;
    }
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .pro-mini-board) div[data-testid="stPlotlyChart"],
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .pro-mini-board) .js-plotly-plot,
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .pro-mini-board) .plot-container,
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .pro-mini-board) .svg-container {
        width: 100% !important;
        max-width: 100% !important;
        min-width: 0 !important;
        overflow: hidden !important;
    }

    /* 🔥 FIX: Bring Pin Checkbox & Stock Name on the exact same top line inside Mini-Charts */
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .pro-mini-board) > div div[data-testid="stElementContainer"]:has(div[data-testid="stCheckbox"]) {
        margin-bottom: -42px !important;
        position: relative !important;
        top: 6px !important;
        left: 6px !important;
        z-index: 100 !important;
        width: 24px !important;
    }
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .pro-mini-board) > div:hover button[title="View fullscreen"] {
        background: rgba(22, 27, 34, 0.94) !important;
        border: 1px solid #4b5563 !important;
        border-radius: 4px !important;
    }
    /* Auto-Fit Height (100vh) for Both 15-inch Laptop & 22-inch Desktop */
    div[data-testid="stVerticalBlockBorderWrapper"]:has(.right-panel-marker) {
        height: calc(100vh - 14px) !important;
        max-height: calc(100vh - 14px) !important;
    }
    div[data-testid="stVerticalBlockBorderWrapper"]:has(.left-main-scroll-marker) {
        height: calc(100vh - 46px) !important;
        max-height: calc(100vh - 46px) !important;
    }
    div[data-testid="stExpanderDetails"]:has(.tv-sort-hdr-marker) div[data-testid="stVerticalBlockBorderWrapper"] {
        height: calc(100vh - 360px) !important;
        max-height: calc(100vh - 360px) !important;
        min-height: 220px !important;
    }

    /* Pro Grid Charts Auto-Scale Height on 22-inch & 15-inch Monitors */
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .pro-grid-1row) iframe:not([height="0"]) {
        height: calc(92vh - 42px) !important;
        min-height: 550px !important;
    }
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .pro-grid-2row) iframe:not([height="0"]) {
        height: calc(46vh - 24px) !important;
        min-height: 310px !important;
    }
    iframe[height="0"],
    div[data-testid="stElementContainer"]:has(iframe[height="0"]) {
        opacity: 0 !important;
        height: 0px !important;
        min-height: 0px !important;
        max-height: 0px !important;
        margin: 0px !important;
        padding: 0px !important;
        border: none !important;
        overflow: hidden !important;
        position: absolute !important;
        pointer-events: none !important;
    }
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .pro-mini-board) > div:has(.pro-mini-board),
    div[data-testid="stElementContainer"]:has(.pro-mini-board) {
        display: none !important;
        height: 0px !important;
        margin: 0px !important;
        padding: 0px !important;
        border: none !important;
    }

    /* 4. Right 20% Panel Compact Spacing & Single-Line Pro Grid */
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .right-panel-marker) {
        gap: 4px !important;
    }
    div[data-testid="stElementContainer"]:has(.right-panel-marker),
    div[data-testid="stElementContainer"]:has(.left-main-scroll-marker),
    div[data-testid="stElementContainer"]:has(.pro-grid-1row),
    div[data-testid="stElementContainer"]:has(.pro-grid-2row) { display: none !important; }

    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .right-panel-marker) div[data-testid="stRadio"] {
        display: flex !important;
        flex-direction: row !important;
        align-items: center !important;
        justify-content: space-between !important;
        background: #161b22 !important;
        border: 1px solid #30363d !important;
        border-radius: 6px !important;
        padding: 3px 8px !important;
        margin: 0px !important;
        min-height: 30px !important;
    }
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .right-panel-marker) div[data-testid="stRadio"] > label {
        margin-bottom: 0px !important;
        white-space: nowrap !important;
        font-size: 11.5px !important;
        color: #58a6ff !important;
        font-weight: bold !important;
    }
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .right-panel-marker) div[data-testid="stRadio"] div[role="radiogroup"] {
        gap: 6px !important;
        flex-wrap: nowrap !important;
    }
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .right-panel-marker) div[data-testid="stExpander"] summary {
        padding: 4px 8px !important;
        min-height: 30px !important;
    }
    div[data-testid="stExpanderDetails"]:has(.tv-sort-hdr-marker) {
        padding: 2px 2px 4px 2px !important;
    }

    /* 5. Excel-Style Sortable Table Header (Symbol | Last | Chg | Chg%) — Fixed for Mobile & Desktop */
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .tv-sort-hdr-marker) div[data-testid="stHorizontalBlock"] {
        display: flex !important;
        flex-direction: row !important;
        flex-wrap: nowrap !important;
        align-items: center !important;
        gap: 0px !important;
        border-top: 1px solid #30363d !important;
        border-bottom: 1px solid #30363d !important;
        background-color: #161b22 !important;
        padding: 4px 0px !important;
        width: 100% !important;
    }
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .tv-sort-hdr-marker) div[data-testid="stColumn"]:nth-child(1) {
        width: 36% !important; flex: 0 0 36% !important; min-width: 0 !important; padding: 0px 0px 0px 6px !important;
    }
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .tv-sort-hdr-marker) div[data-testid="stColumn"]:nth-child(2) {
        width: 22% !important; flex: 0 0 22% !important; min-width: 0 !important; padding: 0px 6px 0px 0px !important;
    }
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .tv-sort-hdr-marker) div[data-testid="stColumn"]:nth-child(3) {
        width: 20% !important; flex: 0 0 20% !important; min-width: 0 !important; padding: 0px 6px 0px 0px !important;
    }
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .tv-sort-hdr-marker) div[data-testid="stColumn"]:nth-child(4) {
        width: 22% !important; flex: 0 0 22% !important; min-width: 0 !important; padding: 0px 6px 0px 0px !important;
    }
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .tv-sort-hdr-marker) div.stButton > button {
        background-color: transparent !important;
        border: none !important;
        height: 20px !important;
        min-height: 20px !important;
        padding: 0px !important;
        margin: 0px !important;
        width: 100% !important;
    }
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .tv-sort-hdr-marker) div[data-testid="stColumn"]:nth-child(1) div.stButton > button p {
        text-align: left !important; width: 100% !important;
    }
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .tv-sort-hdr-marker) div[data-testid="stColumn"]:nth-child(n+2) div.stButton > button p {
        text-align: right !important; width: 100% !important;
    }
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .tv-sort-hdr-marker) div.stButton > button p {
        font-family: 'Consolas', monospace !important;
        font-size: 11px !important;
        font-weight: 700 !important;
        color: #58a6ff !important;
        margin: 0px !important;
        white-space: nowrap !important;
    }
    div[data-testid="stElementContainer"]:has(.tv-sort-hdr-marker) { display: none !important; }

    /* 7. Hidden Close Trigger & Single-Line Unified Top Toolbar */
    div[data-testid="stElementContainer"]:has(.hidden-close-trigger),
    div[data-testid="stElementContainer"]:has(.hidden-close-trigger) + div[data-testid="stElementContainer"] {
        height: 0px !important;
        min-height: 0px !important;
        max-height: 0px !important;
        margin: 0px !important;
        padding: 0px !important;
        overflow: hidden !important;
        opacity: 0 !important;
        position: absolute !important;
        pointer-events: none !important;
    }
    div[data-testid="stColumn"]:has(.pro-ActionBar) div.stButton > button {
        background-color: #21262d !important;
        border: 1px solid #30363d !important;
        color: #e6edf3 !important;
        height: 28px !important;
        min-height: 28px !important;
        padding: 0px 6px !important;
        margin: 0px !important;
        border-radius: 5px !important;
        font-size: 11.5px !important;
    }
    div[data-testid="stColumn"]:has(.pro-ActionBar) div.stButton > button:hover {
        background-color: #30363d !important;
        border-color: #58a6ff !important;
    }
    div[data-testid="stColumn"]:has(.pro-ActionBar) div[data-testid="stSelectbox"] {
        margin: 0px !important;
    }
    div[data-testid="stColumn"]:has(.pro-ActionBar) div[data-testid="stSelectbox"] > div > div {
        min-height: 28px !important;
        height: 28px !important;
        font-size: 11.5px !important;
        padding-top: 0px !important;
        padding-bottom: 0px !important;
        background-color: #161b22 !important;
        border: 1px solid #30363d !important;
        border-radius: 5px !important;
    }
    div[data-testid="stElementContainer"]:has(.pro-ActionBar) { display: none !important; }

    /* Mobile Responsive Fix: 65:35 Split + Ultra-Compact Right 35% Panel + Full X-Axis Time Visibility */
    @media screen and (max-width: 768px) {
        div[data-testid="stHorizontalBlock"]:has(.right-panel-marker) {
            display: flex !important;
            flex-direction: row !important;
            flex-wrap: nowrap !important;
            align-items: flex-start !important;
            gap: 3px !important;
            width: 100% !important;
        }
        div[data-testid="stHorizontalBlock"]:has(.right-panel-marker) > div[data-testid="stColumn"]:nth-child(1) {
            width: 64% !important;
            flex: 0 0 64% !important;
            max-width: 64% !important;
            min-width: 0 !important;
        }
        div[data-testid="stHorizontalBlock"]:has(.right-panel-marker) > div[data-testid="stColumn"]:nth-child(2) {
            width: 36% !important;
            flex: 0 0 36% !important;
            max-width: 36% !important;
            min-width: 0 !important;
        }

        /* Fix Chart Container & Iframe Height on Mobile so Bottom Date & Time Fits Default Without Scrolling */
        div[data-testid="stVerticalBlockBorderWrapper"]:has(.left-main-scroll-marker) {
            height: calc(100dvh - 165px) !important;
            max-height: calc(100dvh - 165px) !important;
            overflow: hidden !important;
        }
        div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .pro-grid-1row) iframe:not([height="0"]) {
            height: calc(100dvh - 180px) !important;
            min-height: 340px !important;
            max-height: calc(100dvh - 180px) !important;
        }
        div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .pro-grid-2row) iframe:not([height="0"]) {
            height: calc(42dvh - 30px) !important;
            min-height: 210px !important;
        }
        div[data-testid="stVerticalBlockBorderWrapper"]:has(.right-panel-marker) {
            padding: 3px !important;
            height: calc(100dvh - 95px) !important;
            max-height: calc(100dvh - 95px) !important;
        }
        /* Ultra-Compact Right 35% Panel Controls (Fixes H-e-a-t-M-a-p vertical text wrapping) */
        div[data-testid="stVerticalBlockBorderWrapper"]:has(.right-panel-marker) {
            padding: 3px !important;
            height: calc(100vh - 10px) !important;
        }
        div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .right-panel-marker) div[data-testid="stSelectbox"] > div > div,
        div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .right-panel-marker) div[data-testid="stPopover"] button {
            min-height: 26px !important;
            height: auto !important;
            padding: 2px 4px !important;
            font-size: 9.5px !important;
        }
        div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .right-panel-marker) div[data-testid="stPopover"] button p {
            font-size: 9.5px !important;
            white-space: nowrap !important;
            overflow: hidden !important;
            text-overflow: ellipsis !important;
        }
        div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .right-panel-marker) div[data-testid="stRadio"] {
            flex-direction: column !important;
            align-items: flex-start !important;
            padding: 2px 4px !important;
            gap: 2px !important;
        }
        div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .right-panel-marker) div[data-testid="stRadio"] > label {
            display: none !important;
        }
        div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .right-panel-marker) div[data-testid="stRadio"] div[role="radiogroup"] {
            display: flex !important;
            flex-direction: row !important;
            flex-wrap: wrap !important;
            gap: 4px !important;
            width: 100% !important;
        }
        div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .right-panel-marker) div[data-testid="stRadio"] label {
            margin: 0px !important;
            padding: 0px !important;
        }
        div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .right-panel-marker) div[data-testid="stRadio"] p {
            font-size: 9.5px !important;
            white-space: nowrap !important;
            word-break: keep-all !important;
        }
        div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .right-panel-marker) div[data-testid="stExpander"] summary p {
            font-size: 9.5px !important;
            white-space: nowrap !important;
            overflow: hidden !important;
            text-overflow: ellipsis !important;
        }

        /* Compact Watchlist Table inside 35% Mobile Panel (Hide Chg pts column on mobile so Symbol, Last & Chg% fit cleanly!) */
        div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .tv-sort-hdr-marker) div[data-testid="stHorizontalBlock"] {
            flex-direction: row !important;
            flex-wrap: nowrap !important;
            padding: 2px 0px !important;
        }
        div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .tv-sort-hdr-marker) div[data-testid="stColumn"]:nth-child(1) {
            width: 44% !important; flex: 0 0 44% !important; padding-left: 2px !important;
        }
        div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .tv-sort-hdr-marker) div[data-testid="stColumn"]:nth-child(2) {
            width: 28% !important; flex: 0 0 28% !important; padding-right: 2px !important;
        }
        div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .tv-sort-hdr-marker) div[data-testid="stColumn"]:nth-child(3) {
            display: none !important;
        }
        div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .tv-sort-hdr-marker) div[data-testid="stColumn"]:nth-child(4) {
            width: 28% !important; flex: 0 0 28% !important; padding-right: 2px !important;
        }
        div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .tv-sort-hdr-marker) div.stButton > button p {
            font-size: 9px !important;
        }

        /* Watchlist HTML Table Rows on Mobile */
        div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .right-panel-marker) .term-table {
            font-size: 9px !important;
        }
        div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .right-panel-marker) .term-table td {
            padding: 4px 1px !important;
            font-size: 9px !important;
            text-overflow: clip !important;
        }
        div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .right-panel-marker) .term-table td:nth-child(1) {
            width: 44% !important; padding-left: 2px !important;
        }
        div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .right-panel-marker) .term-table td:nth-child(2) {
            width: 28% !important; padding-right: 2px !important;
        }
        div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .right-panel-marker) .term-table td:nth-child(3) {
            display: none !important;
        }
        div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .right-panel-marker) .term-table td:nth-child(4) {
            width: 28% !important; padding-right: 2px !important;
        }

        /* Top Action Bar (Paper, Qty, Mini, Theme, Clear) Compact Grid on Mobile */
        div[data-testid="stHorizontalBlock"]:has(> div[data-testid="stColumn"] .pro-ActionBar) {
            display: flex !important;
            flex-direction: row !important;
            flex-wrap: wrap !important;
            gap: 2px !important;
        }
        div[data-testid="stHorizontalBlock"]:has(> div[data-testid="stColumn"] .pro-ActionBar) > div[data-testid="stColumn"] {
            flex: 1 1 30% !important;
            min-width: 65px !important;
            width: auto !important;
        }
    }

    /* 🔥 HIDE 20% RIGHT PANEL -> EXPAND 80% CHARTS TO 100% FULL WIDTH (DESKTOP & MOBILE) */
    body.hide-right-20 div[data-testid="stHorizontalBlock"]:has(.right-panel-marker) > div[data-testid="stColumn"]:nth-child(2) {
        display: none !important;
        width: 0px !important;
        flex: 0 0 0px !important;
        max-width: 0px !important;
        min-width: 0px !important;
        overflow: hidden !important;
        padding: 0px !important;
        margin: 0px !important;
    }
    body.hide-right-20 div[data-testid="stHorizontalBlock"]:has(.right-panel-marker) > div[data-testid="stColumn"]:nth-child(1) {
        width: 100% !important;
        flex: 0 0 100% !important;
        max-width: 100% !important;
        min-width: 100% !important;
    }

    /* Floating Right-Edge Handle (Works on Desktop & Mobile to Hide/Show 20% Panel Anytime) */
    #rp-edge-toggle {
        position: fixed;
        right: 0px;
        top: 50%;
        transform: translateY(-50%);
        z-index: 999999;
        background: #1f6feb;
        color: #ffffff;
        border: 1px solid #58a6ff;
        border-right: none;
        border-radius: 6px 0 0 6px;
        padding: 8px 4px;
        font-size: 11px;
        font-weight: bold;
         font-family: monospace;
        cursor: pointer;
        box-shadow: -2px 0 8px rgba(0,0,0,0.6);
        user-select: none;
        writing-mode: vertical-rl;
        text-orientation: mixed;
        letter-spacing: 1px;
        transition: 0.15s;
    }
    #rp-edge-toggle:hover {
        background: #388bfd;
        padding-right: 7px;
    }
    /* 📰 Mini-Chart Full-Box News Overlay on Hover + 📷 PNG & ⛶ Full-Screen Buttons Fix */
    div[data-testid="stElementContainer"]:has(.mc-card-news-zone),
    div[data-testid="stElementContainer"]:has(.mc-card-news-zone) > div,
    div[data-testid="stElementContainer"]:has(.mc-card-news-zone) div[data-testid="stMarkdown"],
    div[data-testid="stElementContainer"]:has(.mc-card-news-zone) div[data-testid="stMarkdownContainer"] {
        position: static !important;
        margin: -16px 0px 0px 0px !important;
        padding: 0px !important;
        height: 0px !important;
        min-height: 0px !important;
        max-height: 0px !important;
        line-height: 0px !important;
        overflow: visible !important;
        z-index: 95 !important;
    }
    .mc-card-news-zone {
        position: static !important;
        margin: 0px !important;
        padding: 0px !important;
        height: 0px !important;
    }
    /* 🔥 Trigger kevalam stock name paina matrame untundi (Right side PNG & Fullscreen buttons ni block cheyadu) */
    .mc-news-trigger {
        position: absolute !important;
        top: 4px !important;
        left: 28px !important;
        width: 90px !important;
        right: auto !important;
        height: 32px !important;
        z-index: 92 !important;
        cursor: pointer !important;
        background: transparent !important;
    }
    /* ⛶ Fullscreen Icon default ga hide ayyi, mouse hover lo matrame Top-Right Corner lo kanipinchela */
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .pro-mini-board) div[data-testid="stElementToolbar"],
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .pro-mini-board) button[title="View fullscreen"] {
        position: absolute !important;
        top: 2px !important;
        right: 2px !important;
        left: auto !important;
        transform: none !important;
        z-index: 120 !important;
        background: transparent !important;
        border: none !important;
        box-shadow: none !important;
        padding: 0px !important;
        opacity: 0 !important;
        pointer-events: none !important;
        transition: opacity 0.15s ease !important;
    }
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .pro-mini-board) div[data-testid="stElementToolbar"] > div {
        background: transparent !important;
        border: none !important;
        box-shadow: none !important;
    }
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .pro-mini-board) > div:hover div[data-testid="stElementToolbar"],
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .pro-mini-board) > div:hover button[title="View fullscreen"],
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .pro-mini-board) div[data-testid="stElementContainer"]:hover div[data-testid="stElementToolbar"],
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .pro-mini-board) div[data-testid="stFullScreenFrame"]:fullscreen div[data-testid="stElementToolbar"] {
        opacity: 1 !important;
        pointer-events: auto !important;
    }
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .pro-mini-board) .js-plotly-plot .plotly .modebar-container,
    div[data-testid="stFullScreenFrame"] .js-plotly-plot .plotly .modebar-container {
        position: absolute !important;
        top: 0px !important;
        right: 0px !important;
        left: auto !important;
        width: auto !important;
        z-index: 120 !important;
    }
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .pro-mini-board) .js-plotly-plot .plotly .modebar,
    div[data-testid="stFullScreenFrame"] .js-plotly-plot .plotly .modebar {
        display: flex !important;
        position: absolute !important;
        top: 2px !important;
        right: 2px !important;
        left: auto !important;
        z-index: 120 !important;
        background: transparent !important;
        opacity: 0 !important;
        pointer-events: none !important;
        transition: opacity 0.15s ease !important;
    }
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .pro-mini-board) .js-plotly-plot .plotly .modebar-group,
    div[data-testid="stFullScreenFrame"] .js-plotly-plot .plotly .modebar-group {
        background: transparent !important;
        padding: 0px !important;
    }
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .pro-mini-board) > div:hover .js-plotly-plot .plotly .modebar,
    div[data-testid="stElementContainer"]:hover .js-plotly-plot .plotly .modebar,
    div[data-testid="stFullScreenFrame"]:hover .js-plotly-plot .plotly .modebar,
    .js-plotly-plot:hover .plotly .modebar,
    div[data-testid="stFullScreenFrame"]:fullscreen .js-plotly-plot .plotly .modebar {
        opacity: 1 !important;
        pointer-events: auto !important;
    }
    /* 🔥 News Mode Mini-Chart Full Screen Style */
    .mc-inline-card:fullscreen {
        background: #0b0e14 !important;
        padding: 20px !important;
        display: flex !important;
        flex-direction: column !important;
        justify-content: center !important;
        width: 100vw !important;
        height: 100vh !important;
        box-sizing: border-box !important;
    }
    .mc-inline-card:fullscreen svg {
        height: 85vh !important;
        width: 100% !important;
    }
    .mc-full-overlay {
        display: none;
        position: absolute !important;
        top: 0px !important;
        left: 0px !important;
        right: 0px !important;
        bottom: 0px !important;
        width: 100% !important;
        height: 100% !important;
        max-height: 100% !important;
        min-height: 0px !important;
        background: rgba(11, 14, 20, 0.98) !important;
        border: 1.5px solid #38bdf8 !important;
        border-radius: 6px !important;
        padding: 7px 9px !important;
        box-sizing: border-box !important;
        z-index: 98 !important;
        flex-direction: column !important;
        justify-content: space-between !important;
        overflow: hidden !important;
        box-shadow: 0 6px 20px rgba(0, 0, 0, 0.95) !important;
        font-family: 'Inter', 'Noto Sans Telugu', 'Segoe UI', sans-serif !important;
        line-height: 1.45 !important;
        pointer-events: auto !important;
    }
    .mc-overlay-body {
        flex: 1 1 auto !important;
        min-height: 0px !important;
        overflow-y: auto !important;
        overflow-x: hidden !important;
        padding-right: 5px !important;
        margin: 4px 0px !important;
        pointer-events: auto !important;
        overscroll-behavior: contain !important;
    }
    .mc-overlay-body::-webkit-scrollbar {
        width: 5px !important;
    }
    .mc-overlay-body::-webkit-scrollbar-track {
        background: #161b22 !important;
        border-radius: 3px !important;
    }
    .mc-overlay-body::-webkit-scrollbar-thumb {
        background: #38bdf8 !important;
        border-radius: 3px !important;
    }
    .mc-card-news-zone:hover .mc-full-overlay,
    .mc-full-overlay:hover {
        display: flex !important;
    }
    @keyframes flashScroll {
        0% { transform: translateX(0%); }
        100% { transform: translateX(-50%); }
    }
    /* Top Header Bar News Ticker (Left side of Share button) */
    #top-header-news-bar {
        position: fixed !important;
        top: 3px !important;
        left: 12px !important;
        right: 145px !important; /* Share & 3-dots menu ki space vadili */
        height: 28px !important;
        z-index: 999995 !important;
        display: flex !important;
        align-items: center !important;
        overflow: hidden !important;
        white-space: nowrap !important;
        background: rgba(22, 27, 34, 0.95) !important;
        border: 1px solid #30363d !important;
        border-left: 3px solid #ffd700 !important;
        border-right: 3px solid #ffd700 !important;
        border-radius: 5px !important;
        padding: 0 10px !important;
        box-shadow: 0 2px 8px rgba(0,0,0,0.6) !important;
    }
    @media screen and (max-width: 768px) {
        #top-header-news-bar {
            left: 6px !important;
            right: 95px !important;
            height: 26px !important;
        }
    }
    .flash-ticker-move {
        display: inline-block;
        animation: flashScroll 95s linear infinite;
        font-size: 13px !important;
        font-weight: 700 !important;
        color: #ffffff;
        letter-spacing: 0.3px;
        line-height: 26px !important;
    }
    #top-header-news-bar:hover .flash-ticker-move {
        animation-play-state: paused;
    }
    /* Top Action Bar height kuda 38px ki penchadam */
    div[data-testid="stColumn"]:has(.pro-ActionBar) div.stButton > button,
    div[data-testid="stColumn"]:has(.pro-ActionBar) div[data-testid="stSelectbox"] > div > div {
        height: 38px !important;
        min-height: 38px !important;
        font-size: 13px !important;
    }
    /* ⌖ Mini-Chart Crosshair Toggle Button (stFullScreenFrame ni touch cheyakunda) */
    .js-plotly-plot {
        position: relative !important;
    }
    div[data-testid="stElementToolbar"],
    button[title="View fullscreen"],
    button[title="Exit fullscreen"] {
        z-index: 960 !important;
    }
    .mc-xhair-btn {
        position: absolute !important;
        top: 2px !important;
        right: 32px !important;
        z-index: 950 !important;
        width: 24px !important;
        height: 22px !important;
        border-radius: 4px !important;
        border: 1px solid #4b5563 !important;
        background: rgba(22, 27, 34, 0.92) !important;
        color: #e6edf3 !important;
        font-size: 13px !important;
        line-height: 20px !important;
        text-align: center !important;
        cursor: pointer !important;
        padding: 0 !important;
        opacity: 0;
        pointer-events: auto !important;
        transition: opacity 0.15s ease, background 0.15s ease;
        user-select: none;
        touch-action: manipulation;
    }
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .pro-mini-board) > div:hover .mc-xhair-btn,
    div[data-testid="stFullScreenFrame"]:hover .mc-xhair-btn,
    .js-plotly-plot:hover .mc-xhair-btn,
    .mc-xhair-btn.active {
        opacity: 1 !important;
    }
    .mc-xhair-btn.active {
        background: #ffffff !important;
        color: #000000 !important;
        border-color: #ffffff !important;
        font-weight: 900 !important;
    }
    @media screen and (max-width: 768px) {
        .mc-xhair-btn,
        div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .pro-mini-board) div[data-testid="stElementToolbar"],
        div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .pro-mini-board) button[title="View fullscreen"] {
            opacity: 1 !important;
            pointer-events: auto !important;
        }
    }
    .mc-xhair-layer {
        position: absolute !important;
        inset: 0 !important;
        z-index: 900 !important;
        pointer-events: none;
        display: none;
        overflow: hidden;
    }
    .mc-xhair-layer.active {
        display: block !important;
        pointer-events: auto !important;
        cursor: crosshair !important;
        touch-action: none !important;
    }
    .mc-xh-vline {
        position: absolute;
        top: 0;
        bottom: 0;
        width: 0;
        border-left: 1px dashed rgba(255, 255, 255, 0.55);
        pointer-events: none;
    }
    .mc-xh-hline {
        position: absolute;
        left: 0;
        right: 0;
        height: 0;
        border-top: 1px dashed rgba(255, 255, 255, 0.55);
        pointer-events: none;
    }
    .mc-xh-price {
        position: absolute;
        right: 2px;
        transform: translateY(-50%);
        background: #ffffff;
        color: #000000;
        font: 700 10.5px/1.2 monospace;
        padding: 2px 5px;
        border-radius: 2px;
        box-shadow: 0 1px 4px rgba(0, 0, 0, 0.6);
        pointer-events: none;
    }
    .mc-xh-time {
        position: absolute;
        bottom: 2px;
        transform: translateX(-50%);
        background: #ffffff;
        color: #000000;
        font: 700 10px/1.2 monospace;
        padding: 2px 5px;
        border-radius: 2px;
        white-space: nowrap;
        box-shadow: 0 1px 4px rgba(0, 0, 0, 0.6);
        pointer-events: none;
    }
    </style>
""", unsafe_allow_html=True)


# --- IST TIMEZONE CONVERTER FOR 5-MIN CHARTS ---
def _fix_ist_df(df_in):
    if df_in is None or df_in.empty:
        return pd.DataFrame()
    d = df_in.copy()
    d.index = pd.to_datetime(d.index)
    if d.index.tz is not None:
        d.index = d.index.tz_convert('Asia/Kolkata').tz_localize(None)
    else:
        if len(d.index) > 0 and (3 <= d.index.hour.min() <= 4) and (d.index.hour.max() <= 11):
            d.index = d.index + pd.Timedelta(hours=5, minutes=30)
    return d[~d.index.duplicated(keep='last')].sort_index()


# --- CALLBACK HELPERS ---
if 'ui' not in _SS:
    _SS['ui'] = {
        'pinned_stocks': [],
        'grid_layout_mode': 'Off',
        'pro_grid_theme': 'Light (White)',
        'inspected_stock': 'NIFTY',
        'wl_sort_col': None,
        'wl_sort_asc': False,
        'watchlist_mode': '🤖 AI Predictions (F&O)',
        'sort_mode': 'Score Wise Up ⭐',
        'chart_timeframe': 'Intraday (5m)',
        'view_mode': 'Chart 📈',
        'selected_ai_strats': [ADAPTIVE_STRAT, "All Day Trading Moves 🚀"],
        'selected_sw_strats': ["📈 Minervini Trend Template (VCP)"]
    }

_UI = _SS['ui']

for _k, _v in _UI.items():
    if _k not in st.session_state:
        st.session_state[_k] = list(_v) if isinstance(_v, list) else _v

def _calc_grid_mode(cnt):
    if cnt <= 0: return "Off"
    if cnt == 1: return "1"
    if cnt == 2: return "2"
    if cnt <= 4: return "4"
    return "6"

if "close_5m_pop" in st.query_params:
    _SS['popup_dismissed_slot'] = st.query_params["close_5m_pop"]
    st.query_params.clear()

if "grid_sym" in st.query_params:
    _g_sym = st.query_params["grid_sym"]
    _pop_act = st.query_params.get("pop_trade", "")
    _pop_view = st.query_params.get("pop_view", "pro")
    _pop_slot = st.query_params.get("pop_slot", "")
    st.query_params.clear()

    if _pop_slot:
        _SS['popup_dismissed_slot'] = _pop_slot

    if _pop_act:
        try:
            _pside, _pent, _psl, _ptg = _pop_act.split("|")
            _SS.setdefault('chart_trades', {})[_g_sym] = {
                'side': _pside,
                'qty': max(1, int(_UI.get('trade_qty', 10))),
                'prod': _UI.get('trade_prod', 'INTRADAY'),
                'order_type': 'MARKET',
                'entry': round(float(_pent), 2),
                'sl': round(float(_psl), 2),
                'target': round(float(_ptg), 2),
                'time': now_ist().strftime('%d-%b %I:%M:%S %p'),
                'mode': '🎯 90%+ AI Sniper Alert',
                'order_id': '',
                'is_super': False
            }
        except Exception:
            pass

    _p_list = list(_UI.get('pinned_stocks', []))
    if _pop_act:
        if _g_sym in _p_list:
            _p_list.remove(_g_sym)
        _p_list.insert(0, _g_sym)
        _p_list = _p_list[:6]
    else:
        if _g_sym in _p_list:
            _p_list.remove(_g_sym)
        else:
            if len(_p_list) >= 6:
                _p_list.pop(0)
            _p_list.append(_g_sym)

    _UI['pinned_stocks'] = _p_list
    st.session_state.pinned_stocks = list(_p_list)
    _UI['inspected_stock'] = _g_sym.replace(".NS", "")
    st.session_state.inspected_stock = _UI['inspected_stock']

    if _pop_act and _pop_view == "mini":
        _UI['grid_layout_mode'] = "Off"
        st.session_state.grid_layout_mode = "Off"
        st.session_state.pro_grid_radio_key = "Off"
        _UI['view_mode'] = "Chart 📈"
    elif _pop_act and _pop_view == "pro":
        _UI['grid_layout_mode'] = "1"
        st.session_state.grid_layout_mode = "1"
        st.session_state.pro_grid_radio_key = "1"
    else:
        _new_m = _calc_grid_mode(len(_p_list))
        _UI['grid_layout_mode'] = _new_m
        st.session_state.grid_layout_mode = _new_m
        st.session_state.pro_grid_radio_key = _new_m


@st.cache_resource(show_spinner=False)
def init_5m_alerts_sheet():
    """Trading_DB Google Sheet lo 5m_Alerts_History tab auto-create/connect chestundi."""
    cols = ["Date", "Lock_Time", "Symbol", "Side", "Strategies", "Entry", "SL", "Target", "Live_LTP", "Status", "Outcome", "PnL_Pct"]
    try:
        sh = port_ws.spreadsheet
        try:
            ws = sh.worksheet("5m_Alerts_History")
        except Exception:
            ws = sh.add_worksheet(title="5m_Alerts_History", rows=1000, cols=14)
            ws.update([cols])
        return ws
    except Exception:
        return None


@st.cache_data(ttl=120, show_spinner=False)
def load_5m_alerts_history():
    cols = ["Date", "Lock_Time", "Symbol", "Side", "Strategies", "Entry", "SL", "Target", "Live_LTP", "Status", "Outcome", "PnL_Pct"]
    try:
        ws = init_5m_alerts_sheet()
        if ws is None:
            return pd.DataFrame(columns=cols)
        recs = ws.get_all_records()
        df_h = pd.DataFrame(recs) if recs else pd.DataFrame(columns=cols)
        for c in cols:
            if c not in df_h.columns:
                df_h[c] = ""
        return df_h[cols]
    except Exception:
        return pd.DataFrame(columns=cols)


def _sync_today_alerts_to_sheet(today_date, saved_locks, force=False):
    """Safely merges today's locked 5m alerts with live Google Sheet rows so scanner_bot.py updates are not overwritten."""
    if not saved_locks:
        return
    try:
        sig = (
            today_date,
            tuple(sorted(
                (
                    k,
                    str(v.get('status', '')),
                    str(v.get('outcome_code', '')),
                    round(float(v.get('pnl_pct', 0.0)), 1) if (not is_market_open()) else 0.0
                )
                for k, v in saved_locks.items()
            ))
        )
        if (not force) and _SS.get('alerts_sheet_sig') == sig:
            return

        ws = init_5m_alerts_sheet()
        if ws is None:
            return

        cols = ["Date", "Lock_Time", "Symbol", "Side", "Strategies", "Entry", "SL", "Target", "Live_LTP", "Status", "Outcome", "PnL_Pct"]
        vals = ws.get_all_values()
        other_rows = []
        sheet_today_map = {}

        if vals and len(vals) > 1:
            hdr = vals[0]
            for r in vals[1:]:
                if not r or not r[0]:
                    continue
                rd = {hdr[i]: (r[i] if i < len(r) else "") for i in range(len(hdr))}
                dt_s = str(rd.get("Date", "")).strip()[:10]
                sym_s = str(rd.get("Symbol", "")).strip().upper()
                if not dt_s or not sym_s:
                    continue
                if dt_s == str(today_date)[:10]:
                    sheet_today_map[sym_s] = {c: rd.get(c, "") for c in cols}
                else:
                    other_rows.append([rd.get(c, "") for c in cols])

        merged_today = dict(sheet_today_map)
        for sym_k, item in saved_locks.items():
            sym_u = str(sym_k).upper().strip()
            row_obj = {
                "Date": str(today_date)[:10],
                "Lock_Time": str(item.get('lock_time', '-')),
                "Symbol": sym_u,
                "Side": str(item.get('side', 'BUY')),
                "Strategies": str(item.get('strats', '')),
                "Entry": round(float(item.get('opt_entry', item.get('ltp', 0.0))), 2),
                "SL": round(float(item.get('sl', 0.0)), 2),
                "Target": round(float(item.get('tg', 0.0)), 2),
                "Live_LTP": round(float(item.get('ltp', 0.0)), 2),
                "Status": str(item.get('status', 'ACTIVE')),
                "Outcome": str(item.get('outcome_code', 'ACTIVE')),
                "PnL_Pct": round(float(item.get('pnl_pct', 0.0)), 2),
            }
            if sym_u in merged_today:
                old_oc = str(merged_today[sym_u].get("Outcome", ""))
                old_st = str(merged_today[sym_u].get("Status", ""))
                if old_oc not in ("TGT", "SL", "EOD", "EXP") and ("TGT HIT" not in old_st) and ("SL HIT" not in old_st):
                    merged_today[sym_u] = row_obj
            else:
                merged_today[sym_u] = row_obj

        final_rows = [cols] + other_rows + [[merged_today[s].get(c, "") for c in cols] for s in merged_today]
        try:
            ws.update(range_name="A1", values=final_rows, value_input_option="USER_ENTERED")
        except TypeError:
            ws.update("A1", final_rows, value_input_option="USER_ENTERED")
        if vals and len(vals) > len(final_rows):
            ws.batch_clear([f"A{len(final_rows) + 1}:L{len(vals)}"])
        load_5m_alerts_history.clear()
        _SS['alerts_sheet_sig'] = sig
    except Exception:
        pass


def _restore_today_alerts_from_sheet():
    """Restores today's saved live alerts from Google Sheets after app reboot or refresh."""
    if _SS.get('alerts_sheet_loaded'):
        return
    _SS['alerts_sheet_loaded'] = True
    try:
        today_str = now_ist().strftime('%Y-%m-%d')
        df_h = load_5m_alerts_history()
        if df_h.empty:
            return
        df_td = df_h[df_h['Date'].astype(str) == today_str]
        if df_td.empty:
            return

        saved_locks = _SS.setdefault('popup_locked_stocks', {})
        base_ts = time.time() - (len(df_td) * 60)
        for idx_r, (_, r) in enumerate(df_td.iterrows()):
            sym = str(r.get('Symbol', '')).upper().strip()
            if not sym:
                continue
            ent = float(r.get('Entry', 0) or 0)
            sl = float(r.get('SL', 0) or 0)
            tg = float(r.get('Target', 0) or 0)
            ltp = float(r.get('Live_LTP', ent) or ent)
            st_txt = str(r.get('Status', 'ACTIVE'))
            out_c = str(r.get('Outcome', 'ACTIVE'))
            side = str(r.get('Side', 'BUY')).upper()
            ltm = str(r.get('Lock_Time', '-'))
            rr_v = round(abs(tg - ent) / max(abs(ent - sl), 0.01), 1)
            is_final = out_c in ('TGT', 'SL') or ('TGT HIT' in st_txt) or ('SL HIT' in st_txt)

            saved_locks[sym] = {
                "sym": sym, "ft": f"{sym}.NS", "side": side, "ltp": ltp,
                "opt_entry": ent, "base_note": f"{side} @ ₹{ent:.1f}",
                "lock_time": ltm, "lock_ts": base_ts + (idx_r * 60),
                "triggered": (out_c != 'WAIT') and ('WAITING' not in st_txt),
                "final_outcome": st_txt if is_final else "",
                "outcome_code": out_c,
                "exit_price": tg if out_c == 'TGT' else (sl if out_c == 'SL' else ltp),
                "status": st_txt,
                "pnl_pct": round(float(r.get('PnL_Pct', 0.0) or 0.0), 2),
                "entry_note": f"🔒 {ltm} | {st_txt} | {side} @ ₹{ent:.1f}",
                "rr": rr_v, "day_c": 0.0, "vol_x": 0.0,
                "prob": 95, "n_strats": 2, "score": 30,
                "strats": str(r.get('Strategies', '')),
                "sl": sl, "tg": tg, "row": {}
            }
        if saved_locks:
            _SS['popup_lock_date'] = today_str
    except Exception:
        pass


def _find_exact_5m_hit_time(sym, ft, lock_dt_str, lock_time_str, is_buy, sl, tg):
    """5m candles nundi SL leda Target exact ga ye candle time lo hit ayyindo kanukkuntundi."""
    try:
        raw_5m = _SS.get('5m_store', {}).get(ft)
        if raw_5m is None or raw_5m.empty:
            return None, None
        d5 = _fix_ist_df(raw_5m)
        d5 = d5[d5.index.strftime('%Y-%m-%d') == str(lock_dt_str)[:10]]
        if d5.empty:
            return None, None
        try:
            lt_dt = pd.to_datetime(lock_time_str, format='%I:%M %p')
            lt_mins = lt_dt.hour * 60 + lt_dt.minute
            bar_mins = d5.index.hour * 60 + d5.index.minute
            d5 = d5[(bar_mins >= lt_mins) & (bar_mins <= 930)]
        except Exception:
            pass
        if d5.empty:
            return None, None

        tgt_ts, sl_ts = None, None
        if is_buy:
            t_bars = d5[d5['High'] >= tg]
            s_bars = d5[d5['Low'] <= sl]
        else:
            t_bars = d5[d5['Low'] <= tg]
            s_bars = d5[d5['High'] >= sl]

        if not t_bars.empty:
            tgt_ts = t_bars.index[0]
        if not s_bars.empty:
            sl_ts = s_bars.index[0]

        if tgt_ts is not None and (sl_ts is None or tgt_ts <= sl_ts):
            return 'TGT', tgt_ts.strftime('%I:%M %p')
        if sl_ts is not None:
            return 'SL', sl_ts.strftime('%I:%M %p')
    except Exception:
        pass
    return None, None


def _refresh_locked_alerts_live(df_universe):
    """Updates live LTP, status & P&L ONLY for today's alerts during market hours (9:15 AM - 3:30 PM)."""
    _restore_today_alerts_from_sheet()
    saved_locks = _SS.setdefault('popup_locked_stocks', {})
    now_dt = now_ist()
    today_str = now_dt.strftime('%Y-%m-%d')
    mkt_open_now = is_market_open()

    # Clear previous day's in-memory locks immediately on a new calendar day so old dates never re-evaluate
    lock_dt_str = str(_SS.get('popup_lock_date') or today_str)[:10]
    if lock_dt_str != today_str:
        saved_locks.clear()
        _SS['popup_lock_date'] = today_str
        _SS['fresh_5m_picks'] = []
        return []

    if not saved_locks:
        return []

    # After 3:30 PM market close, do NOT overwrite existing statuses with night-time clock
    if not mkt_open_now:
        return sorted(
            saved_locks.values(),
            key=lambda x: (-float(x.get('lock_ts', 0)), -x.get('prob', 0))
        )

    is_eod_now = now_dt.time() >= dt_time(15, 15)

    if df_universe is not None and not df_universe.empty:
        df_u_all = df_universe.drop_duplicates(subset=['Fetch_T'])
        live_lookup = {str(r['T']).strip(): r for _, r in df_u_all.iterrows()}
        now_tm_str = now_dt.strftime('%I:%M %p')

        for sym_k, item in saved_locks.items():
            r_now = live_lookup.get(sym_k)
            if r_now is None:
                continue
            cur_p = round(float(r_now['P']), 2)
            cur_dc = round(float(r_now['Day_C']), 2)
            cur_vx = round(float(r_now['VolX']), 1)
            ent = float(item['opt_entry'])
            sl = float(item['sl'])
            tg = float(item['tg'])
            is_buy_l = (item['side'] == 'BUY')

            if (not is_eod_now) and (not item.get('triggered', False)):
                if (is_buy_l and cur_p <= ent) or ((not is_buy_l) and cur_p >= ent):
                    item['triggered'] = True

            if item.get('final_outcome'):
                status_txt = item['final_outcome']
                exit_p = float(item.get('exit_price', cur_p))
            elif item.get('triggered', False):
                c_out, c_tm = _find_exact_5m_hit_time(
                    sym_k, item.get('ft', f"{sym_k}.NS"), today_str,
                    item.get('lock_time', '09:15 AM'), is_buy_l, sl, tg
                )
                hit_tm = c_tm or now_tm_str

                if c_out == 'TGT' or (is_buy_l and cur_p >= tg) or ((not is_buy_l) and cur_p <= tg):
                    status_txt = f"🎯 TGT HIT ({hit_tm})"
                    item['final_outcome'] = status_txt
                    item['outcome_code'] = 'TGT'
                    item['exit_price'] = tg
                    exit_p = tg
                elif c_out == 'SL' or (is_buy_l and cur_p <= sl) or ((not is_buy_l) and cur_p >= sl):
                    status_txt = f"🛑 SL HIT ({hit_tm})"
                    item['final_outcome'] = status_txt
                    item['outcome_code'] = 'SL'
                    item['exit_price'] = sl
                    exit_p = sl
                elif is_eod_now:
                    status_txt = "🔒 EOD CLOSE (03:15 PM)"
                    item['final_outcome'] = status_txt
                    item['outcome_code'] = 'EOD'
                    item['exit_price'] = cur_p
                    exit_p = cur_p
                else:
                    status_txt = "🟢 ACTIVE" if is_buy_l else "🔴 ACTIVE"
                    item['outcome_code'] = 'ACTIVE'
                    exit_p = cur_p
            else:
                if is_eod_now:
                    status_txt = "🚫 NO ENTRY"
                    item['final_outcome'] = status_txt
                    item['outcome_code'] = 'EXP'
                    exit_p = ent
                else:
                    status_txt = "⏳ WAITING ENTRY"
                    item['outcome_code'] = 'WAIT'
                    exit_p = ent

            if item.get('triggered', False) and ent > 0:
                pnl_pct = ((exit_p - ent) / ent * 100.0) if is_buy_l else ((ent - exit_p) / ent * 100.0)
            else:
                pnl_pct = 0.0

            item['ltp'] = cur_p
            item['day_c'] = cur_dc
            item['vol_x'] = cur_vx
            item['pnl_pct'] = round(pnl_pct, 2)
            item['status'] = status_txt
            item['entry_note'] = f"🔒 {item.get('lock_time', '')} | {status_txt} | {item.get('base_note', '')}"

        _sync_today_alerts_to_sheet(today_str, saved_locks)

    return sorted(
        saved_locks.values(),
        key=lambda x: (-float(x.get('lock_ts', 0)), -x.get('prob', 0))
    )
def apply_locked_zone_to_ai_minichart(fig, df_chart, sym, side="BUY", strat_name="", row=None, rc=None):
    """Locks BUY/SELL, SL & TGT (10:00 AM - 02:00 PM) + SL hit ayyaka 10m cooldown taruvata fresh Re-Entry (#2) lines istundi."""
    try:
        if fig is None or df_chart is None or df_chart.empty:
            return fig, None

        rc_kw = rc if isinstance(rc, dict) else {}
        today_k = now_ist().strftime("%Y-%m-%d") + "_v6_reentry"
        zone_store = _SS.setdefault("ai_pred_locked_zones", {})
        if _SS.get("ai_pred_zone_date") != today_k:
            zone_store.clear()
            _SS["ai_pred_zone_date"] = today_k

        side_u = str(side).upper()
        is_b = any(k in side_u for k in ("BUY", "BULL", "LONG", "POS", "UP"))
        sym_clean = str(sym).strip().upper()
        lock_key = f"{sym_clean}_{'BUY' if is_b else 'SELL'}"

        d = df_chart.copy()
        if len(d) >= 2 and isinstance(d.index, pd.DatetimeIndex):
            _sess = (d.index.to_series().diff() > pd.Timedelta(minutes=120)).cumsum()
            d = d[_sess == _sess.iloc[-1]]
        if d.empty or not isinstance(d.index, pd.DatetimeIndex):
            return fig, None

        # Live market lo running unclosed candle ni skip cheyadam
        d_sig = d.iloc[:-1] if (is_market_open() and len(d) > 2) else d

        # Strict 10:00 AM (600m) to 02:00 PM (840m) signal window
        bar_mins = d_sig.index.hour * 60 + d_sig.index.minute
        win_idxs = [i for i, m in enumerate(bar_mins) if 600 <= m <= 840]
        if not win_idxs:
            return fig, None
        win_start, win_end = win_idxs[0], win_idxs[-1]

        if "VWAP" in d_sig.columns and d_sig["VWAP"].notna().any():
            vwap_s = d_sig["VWAP"].ffill().bfill()
        else:
            tp = (d_sig["High"] + d_sig["Low"] + d_sig["Close"]) / 3.0
            if "Volume" in d_sig.columns and float(d_sig["Volume"].sum()) > 0:
                vwap_s = ((tp * d_sig["Volume"]).cumsum() / d_sig["Volume"].cumsum().replace(0, np.nan)).fillna(tp)
            else:
                vwap_s = tp.expanding().mean()

        ema10_s = (
            d_sig["EMA_10"].ffill().bfill()
            if ("EMA_10" in d_sig.columns and d_sig["EMA_10"].notna().any())
            else d_sig["Close"].ewm(span=10, adjust=False).mean()
        )
        if "ATR_13" in d_sig.columns and d_sig["ATR_13"].notna().any():
            atr_s = d_sig["ATR_13"].ffill().bfill()
        else:
            atr_s = (d_sig["High"] - d_sig["Low"]).rolling(10, min_periods=1).mean()

        vol_s = d_sig["Volume"].fillna(0.0) if "Volume" in d_sig.columns else pd.Series(0.0, index=d_sig.index)
        vol_sma = vol_s.rolling(12, min_periods=1).mean()
        strat_u = str(strat_name).upper()
        vwap_cond = (d_sig["Close"] >= vwap_s) if is_b else (d_sig["Close"] <= vwap_s)

        def _build_zone(sig_idx, attempt_no=1, prev_sl_ts=None):
            sig_ts = d_sig.index[sig_idx]
            sig_time = pd.Timestamp(sig_ts).strftime("%I:%M %p")
            ltp_sig = float(d_sig["Close"].iloc[sig_idx])
            vw = float(vwap_s.iloc[sig_idx]) if float(vwap_s.iloc[sig_idx]) > 0 else ltp_sig
            em = float(ema10_s.iloc[sig_idx]) if float(ema10_s.iloc[sig_idx]) > 0 else vw
            atr = max(float(atr_s.iloc[sig_idx]), ltp_sig * 0.003)
            hi_till = float(d_sig["High"].iloc[:sig_idx + 1].max())
            lo_till = float(d_sig["Low"].iloc[:sig_idx + 1].min())
            is_breakout = any(k in strat_u for k in ("BO", "ORB", "GAP", "DUMP", "BREAK", "10EMA", "TREND", "CVD"))

            if is_b:
                z_low = round(min(vw, em) - (0.20 * atr), 2)
                z_high = round(max(vw, em) + (0.35 * atr), 2)
                entry_p = round(ltp_sig, 2)
                risk = float(np.clip(entry_p - (z_low - 0.55 * atr), entry_p * 0.004, entry_p * 0.014))
                sl_p = round(entry_p - risk, 2)
                tgt_p = round(max(entry_p + (risk * 2.2), hi_till), 2)
            else:
                z_low = round(min(vw, em) - (0.35 * atr), 2)
                z_high = round(max(vw, em) + (0.20 * atr), 2)
                entry_p = round(ltp_sig, 2)
                risk = float(np.clip((z_high + 0.55 * atr) - entry_p, entry_p * 0.004, entry_p * 0.014))
                sl_p = round(entry_p + risk, 2)
                tgt_p = round(min(entry_p - (risk * 2.2), lo_till), 2)

            return {
                "is_b": is_b, "z_low": z_low, "z_high": z_high,
                "entry": entry_p, "sl": sl_p, "tgt": tgt_p,
                "sig_ts": sig_ts, "sig_time": sig_time,
                "attempt": attempt_no, "prev_sl_ts": prev_sl_ts
            }

        def _check_outcome(z_obj):
            d_post = d[d.index > z_obj["sig_ts"]] if z_obj.get("sig_ts") is not None else pd.DataFrame()
            if d_post.empty:
                return "LIVE", None
            if z_obj["is_b"]:
                t_bars = d_post[d_post["High"] >= z_obj["tgt"]]
                s_bars = d_post[d_post["Low"] <= z_obj["sl"]]
            else:
                t_bars = d_post[d_post["Low"] <= z_obj["tgt"]]
                s_bars = d_post[d_post["High"] >= z_obj["sl"]]
            t_ts = t_bars.index[0] if not t_bars.empty else None
            s_ts = s_bars.index[0] if not s_bars.empty else None
            if t_ts is not None and (s_ts is None or t_ts <= s_ts):
                return "TGT", t_ts
            if s_ts is not None:
                return "SL", s_ts
            return "LIVE", None

        def _find_fresh_trigger(start_i, require_vol=False):
            if start_i > win_end:
                return None
            for i in range(start_i, win_end + 1):
                c_i, o_i = float(d_sig["Close"].iloc[i]), float(d_sig["Open"].iloc[i])
                vw_i, em_i = float(vwap_s.iloc[i]), float(ema10_s.iloc[i])
                dir_ok = (c_i > vw_i and c_i > em_i and c_i > o_i) if is_b else (c_i < vw_i and c_i < em_i and c_i < o_i)
                if not dir_ok:
                    continue
                if (not require_vol) or float(vol_s.iloc[i]) >= float(vol_sma.iloc[i]) * 1.05:
                    return i
            return None

        # 1. Attempt #1 Lock
        if lock_key not in zone_store:
            win_valid = [i for i in range(win_start, win_end + 1) if bool(vwap_cond.iloc[i])]
            if not win_valid:
                return fig, None

            vwap_start = win_valid[-1]
            while vwap_start > win_start:
                if bool(vwap_cond.iloc[vwap_start - 1]):
                    vwap_start -= 1
                elif vwap_start > win_start + 1 and bool(vwap_cond.iloc[vwap_start - 2]):
                    vwap_start -= 2
                else:
                    break

            scan_from = max(win_start, vwap_start)
            sig_idx = scan_from

            if "CVD" in strat_u:
                bf, sf = _detect_5m_cvd_flips(d_sig)
                flips = bf if is_b else sf
                valid_f = [
                    i for i in flips
                    if scan_from <= i <= win_end
                    and ((is_b and float(d_sig["Close"].iloc[i]) >= float(vwap_s.iloc[i]))
                         or ((not is_b) and float(d_sig["Close"].iloc[i]) <= float(vwap_s.iloc[i])))
                ]
                if valid_f:
                    sig_idx = valid_f[0]
                else:
                    in_win_f = [i for i in flips if win_start <= i <= win_end]
                    sig_idx = in_win_f[0] if in_win_f else scan_from
            elif ("ORB" in strat_u or "1-HR" in strat_u) and len(d_sig) > 12:
                orb_h = float(d_sig["High"].iloc[:12].max())
                orb_l = float(d_sig["Low"].iloc[:12].min())
                for i in range(max(12, win_start), win_end + 1):
                    c_i = float(d_sig["Close"].iloc[i])
                    if (is_b and c_i > orb_h) or ((not is_b) and c_i < orb_l):
                        sig_idx = i
                        break
            elif any(k in strat_u for k in ("DIP", "BOUNCE", "REJECT")):
                for i in range(scan_from, win_end + 1):
                    vw_i, em_i = float(vwap_s.iloc[i]), float(ema10_s.iloc[i])
                    if is_b and float(d_sig["Low"].iloc[i]) <= max(vw_i, em_i) * 1.004 and float(d_sig["Close"].iloc[i]) > em_i and float(d_sig["Close"].iloc[i]) >= float(d_sig["Open"].iloc[i]):
                        sig_idx = i
                        break
                    elif (not is_b) and float(d_sig["High"].iloc[i]) >= min(vw_i, em_i) * 0.996 and float(d_sig["Close"].iloc[i]) < em_i and float(d_sig["Close"].iloc[i]) <= float(d_sig["Open"].iloc[i]):
                        sig_idx = i
                        break
            else:
                found_i = _find_fresh_trigger(scan_from, require_vol=(vwap_start == win_start))
                if found_i is not None:
                    sig_idx = found_i

            sig_idx = max(win_start, min(win_end, int(sig_idx)))
            zone_store[lock_key] = _build_zone(sig_idx, attempt_no=1)

        # 2. 🔄 SL HIT RE-ENTRY (10m Cooldown taruvata fresh BUY#2 / SELL#2)
        lz = zone_store[lock_key]
        out_code, hit_ts = _check_outcome(lz)

        if out_code == "SL" and lz.get("attempt", 1) < 2 and hit_ts is not None:
            after_sl_idxs = [i for i, ts in enumerate(d_sig.index) if ts > hit_ts]
            if len(after_sl_idxs) >= 2:  # 2 candles = 10 mins cooldown
                re_start = max(win_start, after_sl_idxs[1])
                re_idx = _find_fresh_trigger(re_start, require_vol=True)
                if re_idx is not None:
                    lz = _build_zone(re_idx, attempt_no=2, prev_sl_ts=hit_ts)
                    zone_store[lock_key] = lz
                    out_code, hit_ts = _check_outcome(lz)

        ent_col = "#00e5ff" if lz["is_b"] else "#ff9100"
        cur_ltp = float(d["Close"].iloc[-1])

        if out_code == "TGT":
            st_tag = "🎯TGT"
        elif out_code == "SL":
            st_tag = "🛑SL"
        else:
            moved_pct = ((cur_ltp - lz["entry"]) / lz["entry"]) if lz["is_b"] else ((lz["entry"] - cur_ltp) / lz["entry"])
            st_tag = "⚠️FAR" if moved_pct >= 0.008 else "⚡LIVE"

        att_sfx = f"#{lz['attempt']}" if lz.get("attempt", 1) > 1 else ""
        ent_lbl = f"{'BUY' if lz['is_b'] else 'SELL'}{att_sfx} ₹{lz['entry']:.1f} {st_tag}"

        # Mundu hit ayina SL#1 daggara chinna marker
        if lz.get("prev_sl_ts") is not None:
            _sl1_arr = np.where(df_chart.index == lz["prev_sl_ts"])[0]
            if len(_sl1_arr) > 0:
                _sx1 = int(_sl1_arr[0])
                if 0 <= _sx1 < len(df_chart):
                    fig.add_annotation(
                        x=_sx1,
                        y=float(df_chart["Low"].iloc[_sx1]) if lz["is_b"] else float(df_chart["High"].iloc[_sx1]),
                        text="✖SL1", showarrow=False,
                        yanchor="top" if lz["is_b"] else "bottom",
                        font=dict(size=8, color="#ff6b6b", family="monospace"),
                        **rc_kw
                    )

        _pos_arr = np.where(df_chart.index == lz.get("sig_ts"))[0] if lz.get("sig_ts") is not None else []
        if len(_pos_arr) > 0:
            sig_x = int(_pos_arr[0])
            if 0 <= sig_x < len(df_chart):
                fig.add_vline(
                    x=sig_x, line_dash="dot", line_color="#cbd5e1",
                    line_width=1.0, opacity=0.28, layer="below", **rc_kw
                )

        _c_lo = float(df_chart["Low"].min())
        _c_hi = float(df_chart["High"].max())
        _pad_lo = max((_c_hi - _c_lo) * 0.18, lz["entry"] * 0.002)
        _pad_hi = max((_c_hi - _c_lo) * 0.14, lz["entry"] * 0.002)

        # 1. BUY / SELL Entry Line (Range lo unte dotted line, dooram unte badge)
        if (_c_lo - _pad_lo) <= lz["entry"] <= (_c_hi + _pad_hi):
            fig.add_hline(
                y=lz["entry"], line_dash="dot", line_color=ent_col, line_width=1.1,
                annotation_text=ent_lbl, annotation_position="top left",
                annotation_font=dict(size=8.5, color="#000000", family="monospace", weight="bold"),
                annotation_bgcolor=ent_col, **rc_kw
            )
        else:
            fig.add_annotation(
                text=ent_lbl, xref="paper", yref="paper", x=0.50, y=0.02,
                xanchor="center", yanchor="bottom", showarrow=False,
                font=dict(size=8.5, color="#000000", family="monospace", weight="bold"),
                bgcolor=ent_col, borderpad=2
            )

        # 2. SL Line (BUY -> bottom-left | SELL -> top-left below title)
        if (_c_lo - _pad_lo) <= lz["sl"] <= (_c_hi + _pad_hi):
            fig.add_hline(
                y=lz["sl"], line_dash="dot", line_color="#ff5252", line_width=1.1,
                annotation_text=f"SL{att_sfx} ₹{lz['sl']:.1f}",
                annotation_position="bottom left" if lz["is_b"] else "top left",
                annotation_font=dict(size=8.5, color="#000000", family="monospace", weight="bold"),
                annotation_bgcolor="#ff6b6b", **rc_kw
            )
        else:
            fig.add_annotation(
                text=f"SL{att_sfx} ₹{lz['sl']:.1f}",
                xref="paper", yref="paper", x=0.01, y=(0.02 if lz["is_b"] else 0.79),
                xanchor="left", yanchor=("bottom" if lz["is_b"] else "top"), showarrow=False,
                font=dict(size=8.5, color="#000000", family="monospace", weight="bold"),
                bgcolor="#ff6b6b", borderpad=2
            )

        # 3. TGT Line (BUY -> top-right below title | SELL -> bottom-right)
        if (_c_lo - _pad_lo) <= lz["tgt"] <= (_c_hi + _pad_hi):
            fig.add_hline(
                y=lz["tgt"], line_dash="dot", line_color="#00e676", line_width=1.1,
                annotation_text=f"TGT{att_sfx} ₹{lz['tgt']:.1f}",
                annotation_position="top right" if lz["is_b"] else "bottom right",
                annotation_font=dict(size=8.5, color="#000000", family="monospace", weight="bold"),
                annotation_bgcolor="#00e676", **rc_kw
            )
        else:
            fig.add_annotation(
                text=f"TGT{att_sfx} ₹{lz['tgt']:.1f}",
                xref="paper", yref="paper", x=0.99, y=(0.79 if lz["is_b"] else 0.02),
                xanchor="right", yanchor=("top" if lz["is_b"] else "bottom"), showarrow=False,
                font=dict(size=8.5, color="#000000", family="monospace", weight="bold"),
                bgcolor="#00e676", borderpad=2
            )
        return fig, lz
    except Exception:
        return fig, None

def apply_legendary_levels_to_daily_chart(fig, df_chart, sym, strat_name="", row=None, rc=None, timeframe="Daily Chart"):
    """Legendary & Swing Strategies kosam Daily Swing BUY/SELL, SL & TGT ni lock chesi Daily, Weekly & Intraday (5m) annitlo chupistundi."""
    try:
        if fig is None or df_chart is None or df_chart.empty or row is None:
            return fig, None

        rc_kw = rc if isinstance(rc, dict) else {}
        today_k = now_ist().strftime("%Y-%m-%d") + "_leg_v1"
        leg_store = _SS.setdefault("legendary_locked_zones", {})
        if _SS.get("legendary_zone_date") != today_k:
            leg_store.clear()
            _SS["legendary_zone_date"] = today_k

        strat_u = str(strat_name or "").upper()
        sym_clean = str(sym).strip().upper()
        lock_key = f"{sym_clean}_{strat_u}"

        if lock_key not in leg_store:
            is_sell = any(k in strat_u for k in ("🔴", "52WL", "SELL", "DOWN", "STAGE 4"))
            is_b = not is_sell

            ltp = float(row.get("P", df_chart["Close"].iloc[-1]) or df_chart["Close"].iloc[-1])
            atr = float(row.get("ATR", 0) or 0)
            if atr <= 0:
                atr = max(ltp * 0.025, 1.0)

            ema20 = float(row.get("EMA20", 0) or 0)
            sma20 = float(row.get("SMA20", 0) or 0)
            sma50 = float(row.get("SMA50", 0) or 0)
            sma150 = float(row.get("SMA150", 0) or 0)
            box_top = float(row.get("Box_Top20", 0) or 0)
            box_bot = float(row.get("Box_Bot20", 0) or 0)
            h52 = float(row.get("High52W", 0) or 0)
            l52 = float(row.get("Low52W", 0) or 0)

            entry_p = round(ltp, 2)

            if is_b:
                if "DARVAS" in strat_u and box_top > 0 and box_bot > 0:
                    entry_p = round(max(ltp, box_top) if "BREAKOUT" in strat_u else ltp, 2)
                    raw_sl = box_bot
                    rr_mult = 2.5
                elif "VCP" in strat_u:
                    raw_sl = max(box_bot, entry_p - 1.5 * atr) if box_bot > 0 else (entry_p - 1.5 * atr)
                    rr_mult = 2.5
                elif "HOLY GRAIL" in strat_u and ema20 > 0:
                    raw_sl = ema20 - (0.5 * atr)
                    rr_mult = 2.5
                elif "RSI(2)" in strat_u:
                    raw_sl = entry_p - (1.5 * atr)
                    rr_mult = 1.8
                elif "STAGE 2" in strat_u:
                    raw_sl = (sma50 - 0.5 * atr) if (sma50 > 0 and sma50 < entry_p) else (entry_p - 2.0 * atr)
                    rr_mult = 3.0
                elif "ZANGER" in strat_u:
                    raw_sl = entry_p - (1.5 * atr)
                    rr_mult = 3.0
                elif "KING" in strat_u or "SMA BASE" in strat_u:
                    sup_ma = sma50 if (sma50 > 0 and sma50 <= entry_p * 1.02) else (sma150 if sma150 > 0 else entry_p - 1.5 * atr)
                    raw_sl = sup_ma - (0.5 * atr)
                    rr_mult = 2.5
                else:
                    raw_sl = entry_p - (1.5 * atr)
                    rr_mult = 2.5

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

            leg_store[lock_key] = {"is_b": is_b, "entry": entry_p, "sl": sl_p, "tgt": tgt_p}

        lz = leg_store[lock_key]
        is_b, entry_p, sl_p, tgt_p = lz["is_b"], lz["entry"], lz["sl"], lz["tgt"]
        ent_col = "#00e5ff" if is_b else "#ff9100"
        sl_pct = abs(entry_p - sl_p) / max(entry_p, 1.0) * 100.0
        tg_pct = abs(tgt_p - entry_p) / max(entry_p, 1.0) * 100.0

        is_5m = (timeframe == "Intraday (5m)")
        c_low = float(df_chart["Low"].min())
        c_high = float(df_chart["High"].max())
        c_pad = max((c_high - c_low) * 0.25, entry_p * 0.008)

        # 1. BUY / SELL Line (5m range lo unte dotted line, lekapote badge)
        if (not is_5m) or ((c_low - c_pad) <= entry_p <= (c_high + c_pad)):
            fig.add_hline(
                y=entry_p, line_dash="dot", line_color=ent_col, line_width=1.1,
                annotation_text=f"{'BUY' if is_b else 'SELL'} ₹{entry_p:.1f}",
                annotation_position="top left",
                annotation_font=dict(size=8.5, color="#000000", family="monospace", weight="bold"),
                annotation_bgcolor=ent_col, **rc_kw
            )
        else:
            fig.add_annotation(
                text=f"{'BUY' if is_b else 'SELL'} ₹{entry_p:.1f}",
                xref="paper", yref="paper", x=0.50, y=0.02,
                xanchor="center", yanchor="bottom", showarrow=False,
                font=dict(size=8.5, color="#000000", family="monospace", weight="bold"),
                bgcolor=ent_col, borderpad=2
            )

        # 2. SL Line (BUY -> bottom-left | SELL -> top-left below title)
        if (not is_5m) or ((c_low - c_pad) <= sl_p <= (c_high + c_pad)):
            fig.add_hline(
                y=sl_p, line_dash="dot", line_color="#ff5252", line_width=1.1,
                annotation_text=f"SL ₹{sl_p:.1f} (-{sl_pct:.1f}%)",
                annotation_position="bottom left" if is_b else "top left",
                annotation_font=dict(size=8.5, color="#000000", family="monospace", weight="bold"),
                annotation_bgcolor="#ff6b6b", **rc_kw
            )
        else:
            fig.add_annotation(
                text=f"SL ₹{sl_p:.1f} (-{sl_pct:.1f}%)",
                xref="paper", yref="paper", x=0.01, y=(0.02 if is_b else 0.79),
                xanchor="left", yanchor=("bottom" if is_b else "top"), showarrow=False,
                font=dict(size=8.5, color="#000000", family="monospace", weight="bold"),
                bgcolor="#ff6b6b", borderpad=2
            )

        # 3. TGT Line (BUY -> top-right below title | SELL -> bottom-right)
        if (not is_5m) or ((c_low - c_pad) <= tgt_p <= (c_high + c_pad)):
            fig.add_hline(
                y=tgt_p, line_dash="dot", line_color="#00e676", line_width=1.1,
                annotation_text=f"TGT ₹{tgt_p:.1f} (+{tg_pct:.1f}%)",
                annotation_position="top right" if is_b else "bottom right",
                annotation_font=dict(size=8.5, color="#000000", family="monospace", weight="bold"),
                annotation_bgcolor="#00e676", **rc_kw
            )
        else:
            fig.add_annotation(
                text=f"TGT ₹{tgt_p:.1f} (+{tg_pct:.1f}%)",
                xref="paper", yref="paper", x=0.99, y=(0.79 if is_b else 0.02),
                xanchor="right", yanchor=("top" if is_b else "bottom"), showarrow=False,
                font=dict(size=8.5, color="#000000", family="monospace", weight="bold"),
                bgcolor="#00e676", borderpad=2
            )

        return fig, lz
    except Exception:
        return fig, None
def scan_all_strategies_top2_90pct(df_universe, processed_charts, sniper_cached_res):
    """Calibrated Live Scanner with 5 Stock-Selection Filters + Diagnostic Funnel:
    1. Pure F&O SELL + Daily ATR >= 1.4% Volatility Filter + Gap-Continuation Support
    2. Balanced ATR Fuel (<= 85% / 95% Ign) & VWAP Extension Cap (<= 2.0% / 2.5% Ign)
    3. Sector Leadership Priority + Max 1 Stock Per Unified Sector Per Day
    4. True Multi-Bucket Confluence (>= 2 Distinct Buckets: TREND / FLOW / BREAKOUT / CATALYST)
    5. Daily Clean-Room Hurdle Check (50/200 SMA & 52W High/Low >= 1.0x Risk away)
    """
    if df_universe is None or df_universe.empty:
        return []

    now_dt = now_ist()
    now_t = now_dt.time()
    if not is_market_open():
        return []

    _restore_today_alerts_from_sheet()
    saved_locks = _SS.setdefault('popup_locked_stocks', {})
    today_str = now_dt.strftime('%Y-%m-%d')
    if _SS.get('popup_lock_date') != today_str:
        saved_locks.clear()
        _SS['popup_lock_date'] = today_str
        _SS['fresh_5m_picks'] = []

    MAX_DAILY_ALERTS = 8
    if len(saved_locks) >= MAX_DAILY_ALERTS:
        return []
    if now_t < dt_time(10, 0) or now_t > dt_time(14, 0):
        return []

    df_u_all = df_universe.drop_duplicates(subset=['Fetch_T']).copy()

    # Sync true 5m relative volume so stale/delayed daily VolX never blocks live movers
    _true_vx = {}
    for _ft_v, _df5_v in processed_charts.items():
        if _df5_v is not None and not _df5_v.empty and 'Volume' in _df5_v.columns and len(_df5_v) >= 15:
            _vs = _df5_v['Volume'].fillna(0.0).astype(float)
            _sv = (_df5_v.index.to_series().diff() > pd.Timedelta(minutes=120)).cumsum()
            _tdv, _pv = _vs[_sv == _sv.iloc[-1]], _vs[_sv < _sv.iloc[-1]]
            _bv = float(_pv.mean()) if (len(_pv) >= 10 and float(_pv.mean()) > 0) else float(_vs.mean())
            if _bv > 0 and not _tdv.empty:
                _true_vx[_ft_v] = round(max(float(_tdv.mean()) / _bv, float(_tdv.tail(6).max()) / (_bv * 1.35)), 1)
    if _true_vx:
        _mvx = pd.to_numeric(df_u_all['Fetch_T'].map(_true_vx), errors='coerce').fillna(df_u_all['VolX'])
        df_u_all['VolX'] = np.clip(np.maximum(df_u_all['VolX'].clip(upper=12.0), _mvx), 0.5, 12.0).round(1)

    # Helper: Unify NIFTY_50_SECTORS & PF_SECTOR_MAP into the exact same 15 canonical sectors
    _sym_to_n50_sec = {s: sec for sec, slist in NIFTY_50_SECTORS.items() for s in slist}
    _EXTRA_BANKS = {"BANKINDIA", "UCOBANK", "CUB", "YESBANK", "CSBBANK", "DCBBANK", "EQUITASBNK", "IOB", "J&KBANK", "KTKBANK", "MAHABANK", "SOUTHBANK", "UJJIVANSFB", "CENTRALBK"}
    _PF_TO_UNIFIED_SEC = {
        "Financial Services": "FINANCE & NBFC",
        "IT & Software": "IT & TECH",
        "Healthcare": "PHARMA & HEALTH",
        "Metals & Mining": "METALS & MINING",
        "Energy": "POWER & ENERGY",
        "Power & Utilities": "POWER & ENERGY",
        "Automobiles": "AUTO & EV",
        "FMCG": "FMCG & RETAIL",
        "Consumer & Retail": "FMCG & RETAIL",
        "Engineering & Capital Goods": "EMS & CABLES",
        "Infrastructure & Construction": "INFRA, CEMENT & REALTY",
        "Cement & Building Materials": "INFRA, CEMENT & REALTY",
        "Chemicals & Fertilizers": "CHEMICALS",
        "Real Estate": "INFRA, CEMENT & REALTY",
        "Telecom & Media": "TELECOM & MEDIA",
    }
    def _resolve_sector(sym_s, raw_sec=""):
        su = str(sym_s).upper().strip()
        if su in _sym_to_n50_sec:
            return _sym_to_n50_sec[su]
        if su in _EXTRA_BANKS:
            return "BANKING"
        rs = str(raw_sec or "").strip()
        if rs in NIFTY_50_SECTORS:
            return rs
        if rs in _PF_TO_UNIFIED_SEC:
            return _PF_TO_UNIFIED_SEC[rs]
        pf_s = PF_SECTOR_MAP.get(su, "OTHER")
        return _PF_TO_UNIFIED_SEC.get(pf_s, "OTHER")

    # Filter 3A: Live Sector Strength Ranking + Already-Locked Sectors Today
    df_u_all['_res_sec'] = [
        _resolve_sector(r['T'], r.get('Sector', 'OTHER')) for _, r in df_u_all.iterrows()
    ]
    _sec_grp = df_u_all[df_u_all['_res_sec'] != 'OTHER'].groupby('_res_sec')['Day_C'].agg(['mean', 'count'])
    _sec_valid = _sec_grp[_sec_grp['count'] >= 3]['mean']
    _sec_mean_map = _sec_valid.to_dict()
    _top_bull_secs = set(_sec_valid[_sec_valid > 0.15].sort_values(ascending=False).head(4).index)
    _top_bear_secs = set(_sec_valid[_sec_valid < -0.15].sort_values(ascending=True).head(4).index)

    _locked_sectors = {
        _resolve_sector(s, v.get('sector') or v.get('row', {}).get('Sector', 'OTHER'))
        for s, v in saved_locks.items()
    }
    _locked_sectors.discard("OTHER")

    nifty_day_c = 0.0
    _ndf = processed_charts.get("^NSEI", pd.DataFrame())
    if _ndf is not None and not _ndf.empty and len(_ndf) >= 2:
        _nsess = (_ndf.index.to_series().diff() > pd.Timedelta(minutes=120)).cumsum()
        _ntd = _ndf[_nsess == _nsess.iloc[-1]]
        if not _ntd.empty and float(_ntd['Open'].iloc[0]) > 0:
            nifty_day_c = ((float(_ntd['Close'].iloc[-1]) - float(_ntd['Open'].iloc[0])) / float(_ntd['Open'].iloc[0])) * 100.0

    _fno_strict_set = set(NIFTY_50).union(set(FNO_STOCKS))
    _df_m_chk = df_u_all[df_u_all['T'].isin(_fno_strict_set)]
    _buy_ratio = 0.50
    allow_buy, allow_sell = True, True
    if not _df_m_chk.empty:
        _buy_ratio = float((_df_m_chk['P'] > _df_m_chk['VWAP']).sum()) / float(len(_df_m_chk))
        if _buy_ratio >= 0.58:
            allow_sell = False
        elif _buy_ratio <= 0.42:
            allow_buy = False

    # Cap min_move at 1.25% so big Nifty trend days never conflict with ATR fuel cap
    min_buy_move = max(0.80, min(1.25, nifty_day_c * 1.10)) if nifty_day_c > 0 else 0.80
    min_sell_move = min(-0.80, max(-1.25, nifty_day_c * 1.10)) if nifty_day_c < 0 else -0.80
    min_vol_x = 1.15

    # Allow both strong intraday moves (Day_C >= 0.80%) AND gap-continuation moves (Day_C >= 0.50% + Net C >= 1.25%)
    _move_ok = (
        (df_u_all['Day_C'].abs() >= 0.80)
        | ((df_u_all['Day_C'].abs() >= 0.50) & (df_u_all['C'].abs() >= 1.25) & ((df_u_all['Day_C'] * df_u_all['C']) > 0))
    )
    df_u = df_u_all[_move_ok & (df_u_all['VolX'] >= min_vol_x)].copy()

    diag = {
        "time": now_dt.strftime("%I:%M %p"),
        "breadth": f"{_buy_ratio * 100:.0f}% Bull ({'BUY Only' if not allow_sell else ('SELL Only' if not allow_buy else 'Both')})",
        "univ": len(df_u_all), "movers": len(df_u), "dir_ok": 0, "atr_ok": 0,
        "vol_slope_ok": 0, "buckets_ok": 0, "prob_ok": 0, "hurdle_ok": 0, "picked": 0
    }
    if df_u.empty:
        _SS['scan_5m_diag'] = diag
        return []

    intra_ema = df_u['Intra_EMA10'].where(df_u['Intra_EMA10'] > 0, df_u['VWAP'])
    base_buy = (df_u['P'] > intra_ema) & (df_u['P'] > df_u['VWAP']) & (
        (df_u['Day_C'] >= min_buy_move) | ((df_u['Day_C'] >= 0.50) & (df_u['C'] >= 1.25))
    )
    base_sell = (df_u['P'] < intra_ema) & (df_u['P'] < df_u['VWAP']) & (
        (df_u['Day_C'] <= min_sell_move) | ((df_u['Day_C'] <= -0.50) & (df_u['C'] <= -1.25))
    )

    sniper_map = {}
    for side_k in ('buy', 'sell'):
        for item in sniper_cached_res.get(side_k, []):
            sniper_map[item['sym']] = item

    is_morning_session = (now_t <= dt_time(11, 30))
    is_lunch_chop = (dt_time(11, 30) <= now_t <= dt_time(13, 15))
    strong_trend_day = (_buy_ratio >= 0.65) or (_buy_ratio <= 0.35)

    _del_res_5m = fetch_nse_delivery_pct()
    _del_map_5m = _del_res_5m[0] if isinstance(_del_res_5m, tuple) else _del_res_5m

    _news_side_map = {}
    try:
        _df_nw_5m, _ = run_news_vol_price_strategy(df_u, processed_charts, min_volx=1.2, min_move_pct=0.75)
        if _df_nw_5m is not None and not _df_nw_5m.empty:
            for _, _nr in _df_nw_5m.iterrows():
                _ns_ic = str(_nr.get('Strategy_Icon', ''))
                _news_side_map[str(_nr['T']).strip()] = "SELL" if any(k in _ns_ic for k in ("SELL", "🔴", "🩸")) else "BUY"
    except Exception:
        pass

    _dom_side_map = {}
    try:
        _df_dm_5m, _ = run_domino_crisis_engine(df_u, processed_charts)
        if _df_dm_5m is not None and not _df_dm_5m.empty:
            for _, _dr in _df_dm_5m.iterrows():
                _ds_ic = str(_dr.get('Strategy_Icon', ''))
                _dom_side_map[str(_dr['T']).strip()] = "SELL" if any(k in _ds_ic for k in ("SELL", "🔴", "🩸")) else "BUY"
    except Exception:
        pass

    _oi_map_5m = fetch_nse_oi_spurts()
    all_ranked = []

    for _, row in df_u.iterrows():
        ft = row['Fetch_T']
        sym = str(row['T']).strip()
        ltp, op, hi, lo = float(row['P']), float(row['O']), float(row['H']), float(row['L'])
        vwap = float(row['VWAP'])
        ema10 = float(row.get('Intra_EMA10', vwap) or vwap)
        day_c, vol_x = float(row['Day_C']), float(row['VolX'])
        prev_h, prev_l = float(row.get('Prev_H', hi)), float(row.get('Prev_L', lo))
        bull_p, bear_p = float(row.get('Bull_P', 50.0)), float(row.get('Bear_P', 50.0))

        is_b = bool(base_buy.loc[row.name]) and allow_buy
        is_s = bool(base_sell.loc[row.name]) and allow_sell
        if not (is_b or is_s):
            continue

        # --- FILTER 1: Pure F&O Universe for SELL + Min Volatility (Daily ATR >= 1.4%) ---
        if is_s and sym not in _fno_strict_set:
            continue
        daily_atr = float(row.get('ATR', 0.0) or 0.0)
        if daily_atr <= 0:
            daily_atr = ltp * 0.02
        daily_atr_pct = (daily_atr / max(ltp, 1.0)) * 100.0
        if daily_atr_pct < 1.4:
            continue
        diag["dir_ok"] += 1

        df_5m = processed_charts.get(ft, pd.DataFrame())
        td_5m = pd.DataFrame()
        if df_5m is not None and not df_5m.empty and len(df_5m) >= 3:
            _sess = (df_5m.index.to_series().diff() > pd.Timedelta(minutes=120)).cumsum()
            td_5m = df_5m[_sess == _sess.iloc[-1]]
        if td_5m.empty or len(td_5m) < 3:
            continue

        # --- CLEAN VWAP IGNITION DETECTOR (0.8%–1.8% Body + 2.5x+ Vol + Strong Close) ---
        is_clean_ign = False
        ign_vol_x = 0.0
        if 'Volume' in df_5m.columns and len(df_5m) >= 8:
            _v_base_ign = float(df_5m['Volume'].iloc[:-2].tail(20).median())
            if _v_base_ign > 0:
                for _k_off in (-1, -2):
                    _ib = td_5m.iloc[_k_off]
                    _ip = td_5m.iloc[_k_off - 1]
                    _io, _ih, _il, _ic = float(_ib['Open']), float(_ib['High']), float(_ib['Low']), float(_ib['Close'])
                    _iv = float(_ib['Volume'])
                    _ivw = float(_ib['VWAP']) if ('VWAP' in td_5m.columns and pd.notna(_ib['VWAP'])) else vwap
                    _irng = max(_ih - _il, 0.001)
                    if _iv < (_v_base_ign * 2.5) or ((_irng / max(_io, 1.0)) * 100.0) > 2.3:
                        continue
                    if is_b:
                        _b_pct = ((_ic - _io) / max(_io, 1.0)) * 100.0
                        _c_pos = (_ic - _il) / _irng
                        _from_vw = (_il <= _ivw * 1.004) or (_io <= _ivw * 1.004) or (float(_ip['Low']) <= _ivw * 1.004)
                        if (0.8 <= _b_pct <= 1.8) and (_c_pos >= 0.75) and (_ic > _ivw) and _from_vw and (ltp >= _ic * 0.996):
                            is_clean_ign = True
                            ign_vol_x = round(_iv / _v_base_ign, 1)
                            break
                    else:
                        _b_pct = ((_io - _ic) / max(_io, 1.0)) * 100.0
                        _c_pos = (_ih - _ic) / _irng
                        _from_vw = (_ih >= _ivw * 0.996) or (_io >= _ivw * 0.996) or (float(_ip['High']) >= _ivw * 0.996)
                        if (0.8 <= _b_pct <= 1.8) and (_c_pos >= 0.75) and (_ic < _ivw) and _from_vw and (ltp <= _ic * 1.004):
                            is_clean_ign = True
                            ign_vol_x = round(_iv / _v_base_ign, 1)
                            break

        # --- FILTER 2: Balanced ATR Fuel (<= 85% / 95% Ign) & VWAP Extension (<= 2.0% / 2.5% Ign) ---
        day_move_rs = abs(ltp - op)
        atr_used_pct = (day_move_rs / max(daily_atr, 0.01)) * 100.0
        vwap_dist_pct = (abs(ltp - vwap) / max(vwap, 1.0)) * 100.0
        _max_atr_cap = 95.0 if is_clean_ign else 85.0
        _max_vwap_cap = 2.5 if is_clean_ign else 2.0
        if atr_used_pct > _max_atr_cap or vwap_dist_pct > _max_vwap_cap:
            continue

        # --- FILTER 3B: Sector Alignment + Max 1 Stock Per Sector ---
        stock_sec = str(row.get('_res_sec', 'OTHER'))
        if (sym not in saved_locks) and (stock_sec != "OTHER") and (stock_sec in _locked_sectors):
            continue
        sec_avg = _sec_mean_map.get(stock_sec, 0.0)
        if is_b and sec_avg < -0.25:
            continue
        if is_s and sec_avg > 0.25:
            continue
        sec_bonus = 4.0 if ((is_b and stock_sec in _top_bull_secs) or (is_s and stock_sec in _top_bear_secs)) else 0.0
        diag["atr_ok"] += 1

        # Post-9:30 AM volume baseline (avoids 9:15 AM opening & prev-day 3:15 PM spike distortion)
        if 'Volume' in td_5m.columns and len(td_5m) >= 5:
            _post_open_v = td_5m['Volume'].iloc[3:-1] if len(td_5m) >= 7 else td_5m['Volume'].iloc[:-1]
            _v_med = float(_post_open_v.median()) if not _post_open_v.empty else 0.0
            _recent_v = float(td_5m['Volume'].iloc[-3:].max())
            if _v_med > 0 and _recent_v < (_v_med * 0.85):
                continue

        _ema_s = td_5m['EMA_10'] if 'EMA_10' in td_5m.columns else td_5m['Close'].ewm(span=10, adjust=False).mean()
        _e_now = float(_ema_s.iloc[-1])
        _e_prev3 = float(_ema_s.iloc[-4]) if len(_ema_s) >= 4 else float(_ema_s.iloc[0])
        _e_slope_pct = ((_e_now - _e_prev3) / _e_prev3 * 100.0) if _e_prev3 > 0 else 0.0
        if (is_b and _e_slope_pct < 0.04) or (is_s and _e_slope_pct > -0.04):
            continue
        diag["vol_slope_ok"] += 1

        atr_5m = float(td_5m['ATR_13'].iloc[-1]) if ('ATR_13' in td_5m.columns and pd.notna(td_5m['ATR_13'].iloc[-1])) else float((td_5m['High'] - td_5m['Low']).tail(10).mean())
        atr_5m = max(atr_5m, ltp * 0.0025)

        side = "BUY" if is_b else "SELL"
        matched_strats = []
        matched_buckets = set()
        bonus_prob = 0
        has_breakout = False
        has_pullback = False

        # 1. One-Sided 10-EMA Hug Trend [Bucket: TREND]
        _vw_s = td_5m['VWAP'] if 'VWAP' in td_5m.columns else pd.Series(vwap, index=td_5m.index)
        _rec_b = td_5m.tail(10)
        _rec_vw = _vw_s.tail(10)
        _rec_em = _ema_s.tail(3)
        is_10ema_trend = False
        if is_b:
            if float((_rec_b['Close'] > _rec_vw).mean()) >= 0.75 and bool((_rec_b['Close'].tail(3) > _rec_em).all()) and _e_slope_pct >= 0.05:
                is_10ema_trend = True
        else:
            if float((_rec_b['Close'] < _rec_vw).mean()) >= 0.75 and bool((_rec_b['Close'].tail(3) < _rec_em).all()) and _e_slope_pct <= -0.05:
                is_10ema_trend = True

        if is_10ema_trend:
            matched_strats.append("🌊10EMA-Trend")
            matched_buckets.add("TREND")
            bonus_prob += 7
            has_breakout = True

        # 2. Order-Flow Sniper [Bucket: FLOW]
        if ft in sniper_map:
            sn = sniper_map[ft]
            if (sn['side'] == 'buy' and is_b) or (sn['side'] == 'sell' and is_s):
                matched_strats.append(f"🎯Sniper({sn['score']}%)")
                matched_buckets.add("FLOW")
                bonus_prob += 8

        # 3. 5m CVD Flip [Bucket: FLOW]
        b_flips, s_flips = _detect_5m_cvd_flips(td_5m)
        if is_b and b_flips and (len(td_5m) - b_flips[-1]) <= 4:
            matched_strats.append("🔬CVD-Flip BUY")
            matched_buckets.add("FLOW")
            bonus_prob += 7
            has_pullback = True
        elif is_s and s_flips and (len(td_5m) - s_flips[-1]) <= 4:
            matched_strats.append("🔬CVD-Flip SELL")
            matched_buckets.add("FLOW")
            bonus_prob += 7
            has_pullback = True

        # 4. Clean VWAP Ignition (0.8%–1.8% + 2.5x Vol) OR Standard VWAP Cross
        if is_clean_ign:
            matched_strats.append(f"🔥VWAP-Ign({ign_vol_x:.1f}x)")
            matched_buckets.add("BREAKOUT")
            bonus_prob += 9
            has_breakout = True
        else:
            rec6 = td_5m.tail(6)
            if len(rec6) >= 3 and 'VWAP' in rec6.columns:
                if is_b and (rec6['Low'].iloc[:-1] <= rec6['VWAP'].iloc[:-1]).any():
                    matched_strats.append("⚡VWAP-Cross")
                    matched_buckets.add("TREND")
                    bonus_prob += 5
                    has_pullback = True
                elif is_s and (rec6['High'].iloc[:-1] >= rec6['VWAP'].iloc[:-1]).any():
                    matched_strats.append("⚡VWAP-Cross")
                    matched_buckets.add("TREND")
                    bonus_prob += 5
                    has_pullback = True

        # 5. 1-Hr ORB (Active till 11:30 AM) [Bucket: BREAKOUT]
        if is_morning_session and abs(day_c) >= 0.9:
            if is_b and ltp > op and (op - lo) <= (ltp * 0.007):
                matched_strats.append("🔥1Hr-ORB")
                matched_buckets.add("BREAKOUT")
                bonus_prob += 6
                has_breakout = True
            elif is_s and ltp < op and (hi - op) <= (ltp * 0.007):
                matched_strats.append("🔥1Hr-ORB")
                matched_buckets.add("BREAKOUT")
                bonus_prob += 6
                has_breakout = True

        # 6. NR7 Breakout [Bucket: BREAKOUT]
        if (not is_lunch_chop) or strong_trend_day:
            prev_rng = (prev_h - prev_l) / max(prev_l, 1.0)
            if prev_rng <= 0.025 or bool(row.get('Narrow_CPR', False)):
                if (is_b and ltp > op) or (is_s and ltp < op):
                    matched_strats.append("💥NR7-BO")
                    matched_buckets.add("BREAKOUT")
                    bonus_prob += 5
                    has_breakout = True

        # 7. Gap & Go (SELL-side only) [Bucket: BREAKOUT]
        if is_morning_session and abs(day_c) >= 0.9:
            if is_s and (hi - op) <= (ltp * 0.004):
                matched_strats.append("🩸Gap&Go")
                matched_buckets.add("BREAKOUT")
                bonus_prob += 7
                has_breakout = True

        # 8. PDH / PDL Breakout [Bucket: BREAKOUT]
        if (not is_lunch_chop) or strong_trend_day:
            if is_b and ltp > prev_h:
                matched_strats.append("💥PDH-BO")
                matched_buckets.add("BREAKOUT")
                bonus_prob += 6
                has_breakout = True
            elif is_s and ltp < prev_l:
                _lb = td_5m.iloc[-1]
                _lb_rng = max(0.01, float(_lb['High'] - _lb['Low']))
                if (ltp <= vwap * 0.998) and (float(_lb['High']) <= vwap * 1.002) and (((float(_lb['High']) - float(_lb['Close'])) / _lb_rng) >= 0.50):
                    matched_strats.append("🩸PDL-BO")
                    matched_buckets.add("BREAKOUT")
                    bonus_prob += 6
                    has_breakout = True

        # 9. Dip-Bounce / Rally-Reject [Bucket: TREND]
        if is_b:
            day_pb = ((hi - ltp) / max(hi, 1.0)) * 100.0
            if 0.5 <= day_pb <= 3.5 and (lo <= vwap * 1.005 or lo <= ema10 * 1.005):
                matched_strats.append("🧲Dip-Bounce")
                matched_buckets.add("TREND")
                bonus_prob += 5
                has_pullback = True
        else:
            day_rl = ((ltp - lo) / max(lo, 1.0)) * 100.0
            if 0.5 <= day_rl <= 3.5 and (hi >= vwap * 0.995 or hi >= ema10 * 0.995):
                matched_strats.append("🧲Rally-Reject")
                matched_buckets.add("TREND")
                bonus_prob += 5
                has_pullback = True

        # 10. 🏦 Inst-Backed One-Side Trend [Bucket: CATALYST]
        _ud_v = float(row.get('UD_Vol_Ratio', 1.0) or 1.0)
        _acc_v = int(row.get('Inst_Acc_Days', 0) or 0)
        _pp_v = bool(row.get('Pocket_Pivot', False))
        _rs20_v = float(row.get('RS_20D', 0.0) or 0.0)
        _sma50_v = float(row.get('SMA50', 0.0) or 0.0)
        _del_v = float(_del_map_5m.get(sym, 0.0) or 0.0)
        if is_b and _ud_v >= 1.25 and _rs20_v > 0 and (_sma50_v <= 0 or ltp > _sma50_v) and (_acc_v >= 2 or _pp_v or _del_v >= 50.0) and bull_p >= 58.0:
            matched_strats.append("🏦Inst-Trend")
            matched_buckets.add("CATALYST")
            bonus_prob += 7
            has_breakout = True
        elif is_s and _ud_v <= 0.82 and _rs20_v < -0.5 and (_sma50_v <= 0 or ltp < _sma50_v) and (_del_v == 0.0 or _del_v >= 35.0) and bear_p >= 58.0:
            matched_strats.append("🏦Inst-Dump")
            matched_buckets.add("CATALYST")
            bonus_prob += 7
            has_breakout = True

        # 11. 🤖 All Moves (AI 70%+) [Bucket: BREAKOUT]
        _open_drv = (abs(op - lo) < ltp * 0.003) if is_b else (abs(op - hi) < ltp * 0.003)
        _ai_move_prob = 25 + (20 if vol_x >= 1.15 else 0) + (30 if (bull_p if is_b else bear_p) >= 72 else 0) + (25 if _open_drv else 0)
        if _ai_move_prob >= 70:
            matched_strats.append("🤖All-Moves")
            matched_buckets.add("BREAKOUT")
            bonus_prob += 5

        # 12. 📰 News + Vol + Price Breakout [Bucket: CATALYST]
        if _news_side_map.get(sym) == side:
            matched_strats.append("📰News-BO")
            matched_buckets.add("CATALYST")
            bonus_prob += 7
            has_breakout = True

        # 13. 🌍 Domino Effect & Crisis Matrix [Bucket: CATALYST]
        if _dom_side_map.get(sym) == side:
            matched_strats.append("🌍Domino")
            matched_buckets.add("CATALYST")
            bonus_prob += 7
            has_breakout = True

        # 14. 🔥 NSE Live OI Spurts (Nifty50 >= 5% | Other F&O >= 8%) [Bucket: CATALYST]
        _oi_info = _oi_map_5m.get(sym)
        if _oi_info:
            _oi_pct = float(_oi_info.get("pct_oi", 0.0) or 0.0)
            _oi_min = 5.0 if sym in NIFTY_50 else 8.0
            if _oi_pct >= _oi_min and vol_x >= 1.1:
                if is_b and bull_p >= 55.0:
                    matched_strats.append(f"🔥OI-Long(+{_oi_pct:.0f}%)")
                    matched_buckets.add("CATALYST")
                    bonus_prob += 8
                    has_breakout = True
                elif is_s and bear_p >= 55.0:
                    matched_strats.append(f"🩸OI-Short(+{_oi_pct:.0f}%)")
                    matched_buckets.add("CATALYST")
                    bonus_prob += 8
                    has_breakout = True

        # --- FILTER 4: True Confluence (Must match >= 2 DIFFERENT Buckets) ---
        if len(matched_buckets) < 2 or len(matched_strats) < 2:
            continue
        diag["buckets_ok"] += 1

        # Balanced Power Score (Caps Day_C at 2.2% + rewards VWAP proximity & Top Sector)
        freshness_pts = 4.0 if vwap_dist_pct <= 0.85 else (2.0 if vwap_dist_pct <= 1.35 else 0.0)
        pwr_score = 16.0 + (min(abs(day_c), 2.2) * 3.0) + (min(vol_x, 5.0) * 2.2) + freshness_pts + sec_bonus
        order_flow_p = bull_p if is_b else bear_p
        bucket_bonus = 4 if len(matched_buckets) >= 3 else 0
        raw_prob = int(min(99, round(58 + (pwr_score * 0.58) + bonus_prob + bucket_bonus + (4 if order_flow_p >= 72 else 0))))
        if raw_prob < 80:
            continue
        diag["prob_ok"] += 1

        if sym in saved_locks:
            all_ranked.append({
                "sym": sym, "sector": stock_sec, "already_locked": True,
                "prob": raw_prob, "n_buckets": len(matched_buckets), "n_strats": len(matched_strats),
                "score": int(min(39, round(pwr_score))), "vol_x": round(vol_x, 1),
                "day_c": round(day_c, 2)
            })
            continue

        recent_bars = td_5m.iloc[-6:-1] if len(td_5m) >= 6 else td_5m.iloc[:-1]
        prev_swing_low = float(recent_bars['Low'].min()) if not recent_bars.empty else float(td_5m['Low'].iloc[-1])
        prev_swing_high = float(recent_bars['High'].max()) if not recent_bars.empty else float(td_5m['High'].iloc[-1])

        use_direct_entry = has_breakout or is_10ema_trend
        lock_tm_str = now_dt.strftime('%I:%M %p')
        lock_ts_val = time.time()

        if is_b:
            if use_direct_entry:
                opt_entry = round(ltp, 2)
                base_note = f"{'10-EMA Trend' if is_10ema_trend else 'Breakout'} Buy @ ₹{opt_entry:.1f}"
                is_trig = True
            else:
                pb_sup = max(ema10, vwap)
                if (ltp - pb_sup) > (0.6 * atr_5m):
                    opt_entry = round(max(pb_sup, ltp - 0.5 * atr_5m), 2)
                    base_note = f"Pullback Buy @ ₹{opt_entry:.1f} (10-EMA/VWAP)"
                    is_trig = False
                else:
                    opt_entry = round(ltp, 2)
                    base_note = f"Buy @ ₹{opt_entry:.1f}"
                    is_trig = True

            raw_sl = min(prev_swing_low - (0.25 * atr_5m), opt_entry - (1.1 * atr_5m))
            if is_10ema_trend:
                raw_sl = min(raw_sl, ema10 - (0.5 * atr_5m))
            risk_pts = float(np.clip(opt_entry - raw_sl, max(0.8 * atr_5m, opt_entry * 0.004), min(2.4 * atr_5m, opt_entry * 0.014)))
            sl_p = round(opt_entry - risk_pts, 2)
            tg_p = round(max(opt_entry + (risk_pts * 2.2), hi if (hi - opt_entry) >= risk_pts * 1.4 else 0), 2)
        else:
            if use_direct_entry:
                opt_entry = round(ltp, 2)
                base_note = f"{'10-EMA Trend' if is_10ema_trend else 'Breakdown'} Sell @ ₹{opt_entry:.1f}"
                is_trig = True
            else:
                pb_res = min(ema10, vwap)
                if (pb_res - ltp) > (0.6 * atr_5m):
                    opt_entry = round(min(pb_res, ltp + 0.5 * atr_5m), 2)
                    base_note = f"Bounce Sell @ ₹{opt_entry:.1f} (10-EMA/VWAP)"
                    is_trig = False
                else:
                    opt_entry = round(ltp, 2)
                    base_note = f"Sell @ ₹{opt_entry:.1f}"
                    is_trig = True

            raw_sl = max(prev_swing_high + (0.25 * atr_5m), opt_entry + (1.1 * atr_5m))
            if is_10ema_trend:
                raw_sl = max(raw_sl, ema10 + (0.5 * atr_5m))
            risk_pts = float(np.clip(raw_sl - opt_entry, max(0.8 * atr_5m, opt_entry * 0.004), min(2.4 * atr_5m, opt_entry * 0.014)))
            sl_p = round(opt_entry + risk_pts, 2)
            tg_p = round(min(opt_entry - (risk_pts * 2.2), lo if (opt_entry - lo) >= risk_pts * 1.4 else 999999), 2)

        # --- FILTER 5: Daily Clean-Room Hurdle Check (>= 1.0x Risk space before SMA50/SMA200/52W) ---
        _d_sma50 = float(row.get('SMA50', 0.0) or 0.0)
        _d_sma200 = float(row.get('SMA200', 0.0) or 0.0)
        _d_h52 = float(row.get('High52W', 0.0) or 0.0)
        _d_l52 = float(row.get('Low52W', 0.0) or 0.0)
        min_clean_room = risk_pts * 1.0
        if is_b:
            _hurdles = [lv for lv in (_d_sma50, _d_sma200, _d_h52) if lv > opt_entry]
            if any((lv - opt_entry) < min_clean_room for lv in _hurdles):
                continue
        else:
            _hurdles = [lv for lv in (_d_sma50, _d_sma200, _d_l52) if 0 < lv < opt_entry]
            if any((opt_entry - lv) < min_clean_room for lv in _hurdles):
                continue
        diag["hurdle_ok"] += 1

        strats_disp = " + ".join(matched_strats[:3])
        rr_ratio = round(abs(tg_p - opt_entry) / max(abs(opt_entry - sl_p), 0.01), 1)
        init_status = ("🟢 ACTIVE" if is_b else "🔴 ACTIVE") if is_trig else "⏳ WAITING ENTRY"

        all_ranked.append({
            "sym": sym, "sector": stock_sec, "already_locked": False, "ft": ft, "side": side, "ltp": round(ltp, 2),
            "opt_entry": opt_entry, "base_note": base_note,
            "lock_time": lock_tm_str, "lock_ts": lock_ts_val,
            "triggered": is_trig, "final_outcome": "", "outcome_code": "ACTIVE" if is_trig else "WAIT",
            "status": init_status, "pnl_pct": 0.0,
            "entry_note": f"🔒 {lock_tm_str} | {init_status} | {base_note}",
            "rr": rr_ratio, "day_c": round(day_c, 2), "vol_x": round(vol_x, 1),
            "prob": raw_prob, "n_buckets": len(matched_buckets), "n_strats": len(matched_strats),
            "score": int(min(39, round(pwr_score))),
            "strats": strats_disp,
            "sl": sl_p, "tg": tg_p, "row": row.to_dict()
        })

    # Prioritize multi-bucket confluence, high probability & enforce Max 1 Stock Per Sector
    all_ranked.sort(key=lambda x: (-x["n_buckets"], -x["prob"], -x["n_strats"], -x["score"], -x["vol_x"]))
    slots_left = max(0, MAX_DAILY_ALERTS - len(saved_locks))
    new_top2 = []
    used_secs = set(_locked_sectors)
    for cand in all_ranked:
        if len(new_top2) >= min(2, slots_left):
            break
        if cand.get("already_locked"):
            continue
        c_sec = cand.get("sector", "OTHER")
        if c_sec != "OTHER" and c_sec in used_secs:
            continue
        new_top2.append(cand)
        if c_sec != "OTHER":
            used_secs.add(c_sec)

    diag["picked"] = len(new_top2)
    _SS['scan_5m_diag'] = diag

    if new_top2:
        for idx_n, nc in enumerate(new_top2):
            nc.pop("already_locked", None)
            nc["lock_ts"] = time.time() - (idx_n * 0.001)
            saved_locks[nc["sym"]] = nc
        _sync_today_alerts_to_sheet(today_str, saved_locks, force=True)

        # Instant Mobile Telegram Notification directly from Browser Scanner
        try:
            _tg_tok = str(st.secrets.get("TELEGRAM_BOT_TOKEN", os.environ.get("TELEGRAM_BOT_TOKEN", ""))).strip()
            _tg_cid = str(st.secrets.get("TELEGRAM_CHAT_ID", os.environ.get("TELEGRAM_CHAT_ID", ""))).strip()
            if _tg_tok and _tg_cid:
                for nc in new_top2:
                    _msg = (
                        f"🔔 <b>5m ALERT: {nc['sym']} ({nc['side']})</b>\n"
                        f"🏭 Sector: {nc.get('sector', 'NSE')} | ⏰ {nc['lock_time']} | {nc['status']}\n"
                        f"💰 Entry: <b>₹{nc['opt_entry']}</b>\n"
                        f"🛑 SL: <b>₹{nc['sl']}</b> | 🎯 TGT: <b>₹{nc['tg']}</b>\n"
                        f"⚡ Setups: {nc['strats']}"
                    )
                    requests.post(
                        f"https://api.telegram.org/bot{_tg_tok}/sendMessage",
                        json={"chat_id": _tg_cid, "text": _msg, "parse_mode": "HTML"},
                        timeout=5
                    )
        except Exception:
            pass

    return new_top2


def _delete_5m_alert_from_sheet(target_date, target_sym=None):
    """Deletes either one stock row or an entire date from both RAM memory & Google Sheet (5m_Alerts_History)."""
    cols = ["Date", "Lock_Time", "Symbol", "Side", "Strategies", "Entry", "SL", "Target", "Live_LTP", "Status", "Outcome", "PnL_Pct"]
    t_date = str(target_date).strip()
    t_sym = str(target_sym).upper().strip() if target_sym else None
    today_prefix = now_ist().strftime('%Y-%m-%d')

    # 1. Clear from RAM memory (_SS['popup_locked_stocks']) if matching current lock date or today
    saved_locks = _SS.setdefault('popup_locked_stocks', {})
    cur_lock_date = str(_SS.get('popup_lock_date', ''))
    if cur_lock_date == t_date or t_date.startswith(today_prefix):
        if t_sym:
            saved_locks.pop(t_sym, None)
            _SS['fresh_5m_picks'] = [s for s in _SS.get('fresh_5m_picks', []) if s != t_sym]
        else:
            saved_locks.clear()
            _SS['fresh_5m_picks'] = []
        if not saved_locks:
            _SS['popup_lock_date'] = today_prefix

    # 2. Delete from Google Sheet (Trading_DB -> 5m_Alerts_History)
    try:
        ws = init_5m_alerts_sheet()
        if ws is not None:
            df_h = load_5m_alerts_history()
            if not df_h.empty:
                if t_sym:
                    keep_mask = ~((df_h['Date'].astype(str).str.strip() == t_date) & (df_h['Symbol'].astype(str).str.upper().str.strip() == t_sym))
                else:
                    keep_mask = ~(df_h['Date'].astype(str).str.strip() == t_date)
                df_rem = df_h[keep_mask].fillna("")
                ws.clear()
                ws.update([cols] + df_rem[cols].values.tolist() if not df_rem.empty else [cols])
            load_5m_alerts_history.clear()
            _SS['alerts_sheet_sig'] = None
    except Exception:
        pass


def _calc_intraday_charges(buy_val, sell_val):
    """NSE Equity Intraday exact charges (Dhan / Zerodha standard: Brokerage + STT + NSE Txn + SEBI + Stamp + 18% GST)."""
    if buy_val <= 0 or sell_val <= 0:
        return 0.0
    turnover = buy_val + sell_val
    brokerage = min(20.0, buy_val * 0.0003) + min(20.0, sell_val * 0.0003)
    stt = round(sell_val * 0.00025)
    exch_txn = turnover * 0.0000307
    sebi_fee = turnover * 0.000001
    stamp_duty = round(buy_val * 0.00003)
    gst = 0.18 * (brokerage + exch_txn + sebi_fee)
    return round(brokerage + stt + exch_txn + sebi_fee + stamp_duty + gst, 2)


def render_5m_alert_terminal(all_locked_alerts, df_all_stocks, chart_timeframe, chart_dict_to_use, show_crosshair, show_vol, view_mode="Heat Map"):
    """Dedicated 5m Alert Terminal: Single Day + Last 7D / 15D / 30D / All History + Charts + Net P&L after Trading Charges."""
    # Handle 1-click row delete from table
    if "del_5m_row" in st.query_params:
        _del_raw = str(st.query_params["del_5m_row"])
        st.query_params.clear()
        if "|" in _del_raw:
            _d_dt, _d_sym = _del_raw.split("|", 1)
            _delete_5m_alert_from_sheet(_d_dt, _d_sym)
            st.toast(f"🗑️ Deleted {_d_sym} ({_d_dt}) from 5m Alerts & Google Sheet!", icon="✅")
            st.rerun()

    today_dt = now_ist().date()
    today_str = today_dt.strftime('%Y-%m-%d')
    df_hist = load_5m_alerts_history()
    hist_dates = sorted(
        [str(d).strip() for d in df_hist['Date'].dropna().unique().tolist() if str(d).strip()],
        reverse=True
    ) if not df_hist.empty else []

    avail_dates = [today_str]
    _cur_mem_date = str(_SS.get('popup_lock_date') or today_str)[:10]
    if all_locked_alerts and _cur_mem_date not in avail_dates:
        avail_dates.append(_cur_mem_date)
    for d in hist_dates:
        if d not in avail_dates:
            avail_dates.append(d)

    c_hdr1, c_hdr2, c_hdr3, c_hdr4, c_hdr5 = st.columns([1.85, 0.95, 0.95, 0.85, 0.65])
    with c_hdr1:
        st.markdown("<div style='font-size:14.5px; font-weight:800; color:#ffd700; padding-top:4px;'>🔔 5m ALERT TERMINAL — PERFORMANCE & ANALYTICS</div>", unsafe_allow_html=True)
    with c_hdr2:
        period_mode = st.selectbox(
            "Period",
            ["📅 Single Day", "📆 Last 7 Days", "📆 Last 15 Days", "📆 Last 30 Days", "📊 All History"],
            index=0,
            key="alert_term_period_sel",
            label_visibility="collapsed"
        )
    with c_hdr3:
        sel_date = st.selectbox(
            "Date",
            avail_dates if avail_dates else [today_str],
            index=0,
            format_func=lambda d: f"📅 {d} (Today)" if d == today_str else f"📅 {d}",
            disabled=(period_mode != "📅 Single Day"),
            key="alert_term_date_sel",
            label_visibility="collapsed"
        )
    with c_hdr4:
        cap_per_trade = st.selectbox(
            "Capital/Trade",
            [50000, 100000, 200000, 500000],
            index=1,
            format_func=lambda x: f"₹{x:,} / trade",
            key="alert_term_cap_sel",
            label_visibility="collapsed"
        )
    with c_hdr5:
        if period_mode == "📅 Single Day" and avail_dates:
            if st.button("🗑️ Clear Day", key="btn_del_5m_date", width="stretch", help=f"Delete all alerts for {sel_date}"):
                _delete_5m_alert_from_sheet(sel_date, None)
                st.toast(f"🗑️ Cleared all alerts for {sel_date}!", icon="✅")
                st.rerun()

    # Build unified records pool (Today's live memory + Google Sheets historical rows)
    combined_by_key = {}
    if not df_hist.empty:
        for _, r in df_hist.iterrows():
            dt_s = str(r.get('Date', '')).strip()[:10]
            sym_s = str(r.get('Symbol', '')).upper().strip()
            if not dt_s or not sym_s:
                continue
            combined_by_key[(dt_s, sym_s)] = {
                "date": dt_s,
                "sym": sym_s, "ft": f"{sym_s}.NS",
                "side": str(r.get('Side', 'BUY')).upper(),
                "lock_time": str(r.get('Lock_Time', '-')),
                "strats": str(r.get('Strategies', '')),
                "opt_entry": float(r.get('Entry', 0) or 0),
                "sl": float(r.get('SL', 0) or 0),
                "tg": float(r.get('Target', 0) or 0),
                "ltp": float(r.get('Live_LTP', 0) or 0),
                "status": str(r.get('Status', '')),
                "outcome_code": str(r.get('Outcome', '')),
                "pnl_pct": float(r.get('PnL_Pct', 0.0) or 0.0),
                "row": {}
            }

    if all_locked_alerts:
        for pk in all_locked_alerts:
            sym_s = str(pk.get('sym', '')).upper().strip()
            if not sym_s:
                continue
            item_c = dict(pk)
            item_c['date'] = _cur_mem_date
            combined_by_key[(_cur_mem_date, sym_s)] = item_c

    all_records = list(combined_by_key.values())

    # Filter records based on chosen period
    is_multi_day = (period_mode != "📅 Single Day")
    if period_mode == "📅 Single Day":
        _target_d = str(sel_date).strip()[:10]
        raw_filtered = [x for x in all_records if x.get('date') == _target_d]
        period_label = f"{_target_d} (Single Day)"
    elif period_mode == "📊 All History":
        raw_filtered = list(all_records)
        period_label = "All Saved History"
    else:
        days_back = 7 if "7 Days" in period_mode else (15 if "15 Days" in period_mode else 30)
        cutoff_dt = today_dt - pd.Timedelta(days=days_back)
        raw_filtered = []
        for x in all_records:
            d_parsed = pd.to_datetime(x.get('date', ''), errors='coerce')
            if pd.notna(d_parsed) and d_parsed.date() >= cutoff_dt:
                raw_filtered.append(x)
        period_label = f"Last {days_back} Days ({cutoff_dt.strftime('%d-%b')} to {today_dt.strftime('%d-%b')})"

    _dg = _SS.get('scan_5m_diag')
    if _dg:
        _dg_c1, _dg_c2 = st.columns([4.2, 0.8])
        with _dg_c1:
            st.markdown(
                f"<div style='background:#161b22;border:1px solid #30363d;border-radius:6px;padding:4px 10px;font-size:11.5px;color:#c9d1d9;margin-bottom:6px;'>"
                f"📡 <b>Last 5m Scan ({_dg['time']})</b> | {_dg['breadth']} &nbsp;→&nbsp; "
                f"Movers: <b>{_dg['movers']}</b> → Dir/ATR: <b>{_dg['dir_ok']}</b> → Fuel/Sec: <b>{_dg['atr_ok']}</b> → "
                f"5m Vol/EMA: <b>{_dg['vol_slope_ok']}</b> → 2+ Buckets: <b>{_dg['buckets_ok']}</b> → "
                f"Prob≥80: <b>{_dg['prob_ok']}</b> → Clean-Room: <b>{_dg['hurdle_ok']}</b> → "
                f"<b style='color:#3fb950;'>Picked: {_dg['picked']}</b></div>",
                unsafe_allow_html=True
            )
        with _dg_c2:
            if st.button("🔄 Scan Now", key="btn_force_5m_scan", width="stretch"):
                _SS['last_5m_popup_slot'] = ""
                st.rerun()

    if not raw_filtered:
        st.info("🔔 Ee period lo saved 5m alerts levu. Market open (10:00 AM – 2:00 PM) lo A+ setups dorikite automatic ga Google Sheet (Trading_DB -> 5m_Alerts_History) lo save avtayi.")
        return

    # Normalize EOD statuses, clean after-market timestamps & compute exact Gross P&L, Trading Charges & Net P&L
    _hit_finder = globals().get('_find_exact_5m_hit_time')
    norm_alerts = []
    for pk in raw_filtered:
        d_pk = dict(pk)
        dt_clean = str(d_pk.get('date', today_str))[:10]
        is_day_over = (dt_clean < today_str) or ((dt_clean == today_str) and (now_ist().time() >= dt_time(15, 15)))
        st_raw = str(d_pk.get('status', 'ACTIVE'))
        oc_raw = str(d_pk.get('outcome_code', ''))
        is_tgt = (oc_raw == 'TGT') or ('TGT HIT' in st_raw)
        is_sl = (oc_raw == 'SL') or ('SL HIT' in st_raw)
        is_wait = (oc_raw in ('WAIT', 'EXP')) or ('WAITING' in st_raw) or ('NO ENTRY' in st_raw)

        if (is_tgt or is_sl) and '(' in st_raw and ')' in st_raw and callable(_hit_finder):
            try:
                _t_in = st_raw.split('(', 1)[1].split(')', 1)[0].strip()
                _tp = pd.to_datetime(_t_in, format='%I:%M %p')
                _tm = _tp.hour * 60 + _tp.minute
                if _tm < 555 or _tm > 930:
                    _, _real_tm = _hit_finder(
                        d_pk.get('sym', ''), d_pk.get('ft', ''), dt_clean,
                        d_pk.get('lock_time', '09:15 AM'), (d_pk.get('side', 'BUY') == 'BUY'),
                        float(d_pk.get('sl', 0) or 0), float(d_pk.get('tg', 0) or 0)
                    )
                    if is_tgt:
                        d_pk['status'] = f"🎯 TGT HIT ({_real_tm})" if _real_tm else "🎯 TGT HIT"
                    else:
                        d_pk['status'] = f"🛑 SL HIT ({_real_tm})" if _real_tm else "🛑 SL HIT"
            except Exception:
                pass

        if is_day_over and (not is_tgt) and (not is_sl):
            if is_wait:
                d_pk['status'] = "🚫 NO ENTRY"
                d_pk['outcome_code'] = 'EXP'
            else:
                d_pk['status'] = "🔒 EOD CLOSE"
                d_pk['outcome_code'] = 'EOD'

        side_u = str(d_pk.get('side', 'BUY')).upper()
        ent = float(d_pk.get('opt_entry', d_pk.get('ltp', 0)) or 0)
        pnl_pct = float(d_pk.get('pnl_pct', 0.0) or 0.0)
        qty = max(1, int(cap_per_trade // ent)) if ent > 0 else 0

        is_unfilled = ('NO ENTRY' in str(d_pk.get('status', ''))) or ('WAITING' in str(d_pk.get('status', ''))) or (d_pk.get('outcome_code') in ('WAIT', 'EXP'))
        if is_unfilled or qty <= 0 or ent <= 0:
            gross_rs = 0.0
            charges_rs = 0.0
            net_rs = 0.0
        else:
            entry_val = qty * ent
            gross_rs = entry_val * (pnl_pct / 100.0)
            if side_u == 'BUY':
                buy_val = entry_val
                sell_val = max(0.0, entry_val + gross_rs)
            else:
                sell_val = entry_val
                buy_val = max(0.0, entry_val - gross_rs)
            charges_rs = _calc_intraday_charges(buy_val, sell_val)
            net_rs = gross_rs - charges_rs

        d_pk['_qty'] = qty
        d_pk['_gross_rs'] = gross_rs
        d_pk['_charges_rs'] = charges_rs
        d_pk['_pnl_rs'] = net_rs
        d_pk['_pnl_pct'] = pnl_pct
        norm_alerts.append(d_pk)

    # Sort newest date first, then newest time first
    def _sort_key_alert(x):
        try:
            t_ord = pd.to_datetime(str(x.get('lock_time', '09:15 AM')), format='%I:%M %p').hour * 60 + pd.to_datetime(str(x.get('lock_time', '09:15 AM')), format='%I:%M %p').minute
        except Exception:
            t_ord = 0
        return (str(x.get('date', '')), t_ord)

    norm_alerts.sort(key=_sort_key_alert, reverse=True)

    tot_cnt = len(norm_alerts)
    tgt_cnt = sum(1 for x in norm_alerts if x.get('outcome_code') == 'TGT' or 'TGT HIT' in str(x.get('status', '')))
    sl_cnt = sum(1 for x in norm_alerts if x.get('outcome_code') == 'SL' or 'SL HIT' in str(x.get('status', '')))
    eod_cnt = sum(1 for x in norm_alerts if x.get('outcome_code') == 'EOD' or 'EOD CLOSE' in str(x.get('status', '')))
    exp_cnt = sum(1 for x in norm_alerts if x.get('outcome_code') == 'EXP' or 'NO ENTRY' in str(x.get('status', '')))
    act_cnt = sum(1 for x in norm_alerts if x.get('outcome_code') == 'ACTIVE' or 'ACTIVE' in str(x.get('status', '')))
    wait_cnt = max(0, tot_cnt - tgt_cnt - sl_cnt - eod_cnt - exp_cnt - act_cnt)

    closed_cnt = tgt_cnt + sl_cnt
    win_rate = (tgt_cnt / closed_cnt * 100.0) if closed_cnt > 0 else 0.0
    total_gross_rs = sum(x['_gross_rs'] for x in norm_alerts)
    total_charges_rs = sum(x['_charges_rs'] for x in norm_alerts)
    total_net_rs = sum(x['_pnl_rs'] for x in norm_alerts)
    total_pnl_pct = sum(x['_pnl_pct'] for x in norm_alerts)
    unique_days_cnt = len(set(x.get('date', '') for x in norm_alerts))

    gross_profit = sum(x['_pnl_rs'] for x in norm_alerts if x['_pnl_rs'] > 0)
    gross_loss = abs(sum(x['_pnl_rs'] for x in norm_alerts if x['_pnl_rs'] < 0))
    prof_factor = round(gross_profit / gross_loss, 2) if gross_loss > 0 else (9.99 if gross_profit > 0 else 0.0)

    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("🔔 Total Alerts", f"{tot_cnt}", delta=f"{unique_days_cnt} Trading Days" if is_multi_day else "Today")
    k2.metric("🎯 Target Hit", f"{tgt_cnt}", delta=f"Win Rate: {win_rate:.0f}%" if closed_cnt > 0 else "Running")
    k3.metric("🛑 SL Hit", f"{sl_cnt}", delta=f"PF: {prof_factor:.2f}x" if is_multi_day else None)
    if is_multi_day or ((sel_date[:10] < today_str) or (now_ist().time() >= dt_time(15, 15))):
        k4.metric("🔒 EOD / No Entry", f"{eod_cnt} / {exp_cnt}")
        summary_mid = f"🔒 EOD: {eod_cnt} | 🚫 No Entry: {exp_cnt}"
    else:
        k4.metric("⚡ Active / Wait", f"{act_cnt} / {wait_cnt}")
        summary_mid = f"⚡ Active: {act_cnt} | ⏳ Wait: {wait_cnt}"
    k5.metric(
        "💰 Net P&L (After Charges)",
        f"₹{total_net_rs:+,.0f}",
        delta=f"Gross: ₹{total_gross_rs:+,.0f} | Fees: -₹{total_charges_rs:,.0f}"
    )

    # =========================================================
    # 📈 CHART MODE: SEPARATE LOCKED MINI-CHARTS (TODAY & PREVIOUS DAYS)
    # =========================================================
    if view_mode == "Chart 📈":
        _ch_dates = sorted(list(set(str(x.get("date", today_str))[:10] for x in norm_alerts)), reverse=True)
        if not _ch_dates:
            st.info("Ee period lo charts chupinchadaniki saved 5m alerts levu.")
            return

        if not is_multi_day:
            chart_date = str(sel_date).strip()[:10]
            fc1, fc2 = st.columns([1.0, 1.0], gap="small")
        else:
            _dt_opts = [f"📅 All Dates ({len(norm_alerts)} Alerts)"] + _ch_dates
            fc0, fc1, fc2 = st.columns([1.15, 0.95, 0.90], gap="small")
            with fc0:
                chart_date = st.selectbox("📅 Chart Date", _dt_opts, index=0, key="al5m_ch_dt_v3")

        with fc1:
            ch_out = st.selectbox("Outcome", ["All Outcomes", "🎯 TGT Hit Only", "🛑 SL Hit Only", "🔒 EOD / Active"], key="al5m_ch_out")
        with fc2:
            ch_side = st.selectbox("Side", ["All Sides", "🟢 BUY", "🔴 SELL"], key="al5m_ch_side")

        _dates_to_show = _ch_dates if str(chart_date).startswith("📅 All Dates") else [str(chart_date).strip()[:10]]
        lu_all = df_all_stocks.drop_duplicates(subset=["T"]).set_index("T").to_dict("index") if (df_all_stocks is not None and not df_all_stocks.empty) else {}
        total_rendered = 0

        for _cur_dt in _dates_to_show:
            day_alerts = [x for x in norm_alerts if str(x.get("date", ""))[:10] == _cur_dt]
            if ch_out == "🎯 TGT Hit Only":
                day_alerts = [x for x in day_alerts if x.get("outcome_code") == "TGT" or "TGT HIT" in str(x.get("status", ""))]
            elif ch_out == "🛑 SL Hit Only":
                day_alerts = [x for x in day_alerts if x.get("outcome_code") == "SL" or "SL HIT" in str(x.get("status", ""))]
            elif ch_out == "🔒 EOD / Active":
                day_alerts = [x for x in day_alerts if x.get("outcome_code") in ("EOD", "ACTIVE", "WAIT", "EXP")]
            if ch_side == "🟢 BUY":
                day_alerts = [x for x in day_alerts if str(x.get("side", "BUY")).upper() == "BUY"]
            elif ch_side == "🔴 SELL":
                day_alerts = [x for x in day_alerts if str(x.get("side", "BUY")).upper() == "SELL"]

            if not day_alerts:
                continue

            req_fts = [pk.get("ft", f"{pk['sym']}.NS") for pk in day_alerts]
            al_ch_dict = {}
            missing_dt_fts = []
            for ft in req_fts:
                df_ex = chart_dict_to_use.get(ft)
                if df_ex is not None and not df_ex.empty and isinstance(df_ex.index, pd.DatetimeIndex):
                    if (df_ex.index.strftime("%Y-%m-%d") == _cur_dt).any():
                        al_ch_dict[ft] = df_ex
                        continue
                missing_dt_fts.append(ft)

            if missing_dt_fts:
                fetched_hist = fetch_5m_for_specific_date(tuple(missing_dt_fts), _cur_dt)
                al_ch_dict.update(fetched_hist)

            buy_rows, sell_rows = [], []
            seen_mc = set()

            for pk in day_alerts:
                sym = pk["sym"]
                if sym in seen_mc:
                    continue
                seen_mc.add(sym)
                ft = pk.get("ft", f"{sym}.NS")
                df_d = al_ch_dict.get(ft)
                if df_d is None or df_d.empty:
                    continue
                day_bars = df_d[df_d.index.strftime("%Y-%m-%d") == _cur_dt]
                if day_bars.empty:
                    continue

                base_r = dict(lu_all.get(sym, pk.get("row", {})))
                day_op = float(day_bars["Open"].iloc[0])
                day_cl = float(day_bars["Close"].iloc[-1])
                day_hi = float(day_bars["High"].max())
                day_lo = float(day_bars["Low"].min())
                day_chg_exact = ((day_cl - day_op) / day_op * 100.0) if day_op > 0 else float(pk.get("_pnl_pct", 0.0))

                side_u = str(pk.get("side", "BUY")).upper()
                base_r["T"] = sym
                base_r["Fetch_T"] = ft
                base_r["P"] = day_cl
                base_r["O"] = day_op
                base_r["H"] = day_hi
                base_r["L"] = day_lo
                base_r["Day_C"] = round(day_chg_exact, 2)
                base_r["Strategy_Icon"] = f"{pk.get('lock_time', '')} {side_u}"
                base_r["Alert_Date"] = _cur_dt
                base_r["Alert_Time"] = str(pk.get("lock_time", "")).strip()
                base_r["Alert_Side"] = side_u
                base_r["Alert_Entry"] = float(pk.get("opt_entry", pk.get("ltp", 0)) or 0)
                base_r["Alert_SL"] = float(pk.get("sl", 0) or 0)
                base_r["Alert_TGT"] = float(pk.get("tg", 0) or 0)
                base_r["Alert_Status"] = str(pk.get("status", "")).strip()
                _oc_5m = str(pk.get("outcome_code", "")).upper()
                _st_5m = str(pk.get("status", "")).upper()
                _is_tgt_5m = (_oc_5m == "TGT") or ("TGT HIT" in _st_5m)
                _is_sl_5m = (_oc_5m == "SL") or ("SL HIT" in _st_5m)
                _now_5m = float(lu_all.get(sym, {}).get("P", day_cl) or day_cl) if _cur_dt == today_str else day_cl
                base_r["Alert_Outcome"] = "TGT" if _is_tgt_5m else ("SL" if _is_sl_5m else _oc_5m)
                base_r["Alert_Exit"] = float(pk.get("tg", 0) or 0) if _is_tgt_5m else (float(pk.get("sl", 0) or 0) if _is_sl_5m else day_cl)
                base_r["Alert_Now"] = _now_5m
                base_r["Alert_Qty"] = int(pk.get("_qty", 0) or 0)
                base_r["Alert_PnL_Rs"] = float(pk.get("_pnl_rs", 0.0) or 0.0)
                base_r["Alert_PnL_Pct"] = float(pk.get("_pnl_pct", 0.0) or 0.0)

                if side_u == "BUY":
                    buy_rows.append(base_r)
                else:
                    sell_rows.append(base_r)

            if buy_rows:
                total_rendered += len(buy_rows)
                st.markdown(f"<div style='font-size:15px; font-weight:bold; margin:8px 0 4px 0; color:#3fb950;'>🟢 BUY Locked 5m Alert Charts — {_cur_dt} ({len(buy_rows)})</div>", unsafe_allow_html=True)
                render_chart_grid(pd.DataFrame(buy_rows), True, f"alert_5m_term_b_{_cur_dt}", "Intraday (5m)", al_ch_dict, show_crosshair, show_vol)
            if sell_rows:
                total_rendered += len(sell_rows)
                st.markdown(f"<div style='font-size:15px; font-weight:bold; margin:10px 0 4px 0; color:#f85149;'>🔴 SELL Locked 5m Alert Charts — {_cur_dt} ({len(sell_rows)})</div>", unsafe_allow_html=True)
                render_chart_grid(pd.DataFrame(sell_rows), True, f"alert_5m_term_s_{_cur_dt}", "Intraday (5m)", al_ch_dict, show_crosshair, show_vol)

        if total_rendered == 0:
            st.warning("⚠️ Selected filter / date ki 5m candle data dorkaledu (yfinance 5m history usually last ~55–60 rojulu matrame untundi).")
        return
    # =========================================================
    # 📊 INTERACTIVE CHARTS & GRAPHS (NET P&L + EQUITY CURVE + OUTCOMES + STRATEGIES)
    # =========================================================
    if is_multi_day and len(norm_alerts) > 0:
        day_groups = {}
        for x in norm_alerts:
            dt_k = str(x.get('date', ''))
            g = day_groups.setdefault(dt_k, {'alerts': 0, 'tgt': 0, 'sl': 0, 'eod': 0, 'exp': 0, 'gross_rs': 0.0, 'charges_rs': 0.0, 'pnl_rs': 0.0, 'pnl_pct': 0.0})
            g['alerts'] += 1
            st_u = str(x.get('status', ''))
            if 'TGT HIT' in st_u: g['tgt'] += 1
            elif 'SL HIT' in st_u: g['sl'] += 1
            elif 'EOD CLOSE' in st_u: g['eod'] += 1
            elif 'NO ENTRY' in st_u: g['exp'] += 1
            g['gross_rs'] += x['_gross_rs']
            g['charges_rs'] += x['_charges_rs']
            g['pnl_rs'] += x['_pnl_rs']
            g['pnl_pct'] += x['_pnl_pct']

        sorted_days = sorted(day_groups.keys())
        x_days_lbl = []
        y_day_pnl = []
        y_cum_pnl = []
        bar_colors = []
        run_cum = 0.0
        day_summary_rows = []

        for d_str in sorted_days:
            g = day_groups[d_str]
            run_cum += g['pnl_rs']
            try:
                d_fmt = pd.to_datetime(d_str).strftime('%d-%b')
            except Exception:
                d_fmt = d_str
            x_days_lbl.append(d_fmt)
            y_day_pnl.append(round(g['pnl_rs'], 0))
            y_cum_pnl.append(round(run_cum, 0))
            bar_colors.append('#22c55e' if g['pnl_rs'] >= 0 else '#ef4444')
            d_closed = g['tgt'] + g['sl']
            d_wr = (g['tgt'] / d_closed * 100.0) if d_closed > 0 else 0.0
            day_summary_rows.append({
                'date': d_str, 'alerts': g['alerts'], 'tgt': g['tgt'], 'sl': g['sl'],
                'eod': g['eod'], 'exp': g['exp'], 'wr': d_wr,
                'gross_rs': g['gross_rs'], 'charges_rs': g['charges_rs'],
                'pnl_rs': g['pnl_rs'], 'cum_rs': run_cum
            })

        # Peak Equity series for visual Drawdown tracking
        y_peak_pnl = []
        cur_peak = 0.0
        for v_c in y_cum_pnl:
            cur_peak = max(cur_peak, v_c)
            y_peak_pnl.append(cur_peak)

        g_col1, g_col2, g_col3 = st.columns([1.45, 0.85, 0.95], gap="small")

        # CHART 1: Daily Net P&L Bar + Cumulative Equity Curve + Peak Line
        with g_col1:
            fig_eq = go.Figure()
            fig_eq.add_hline(y=0, line_dash="dot", line_color="#475569", line_width=1)
            fig_eq.add_trace(go.Bar(
                x=x_days_lbl, y=y_day_pnl, name="Net Day P&L (₹)",
                marker_color=bar_colors,
                text=[f"₹{v:+,.0f}" for v in y_day_pnl],
                textposition="outside",
                textfont=dict(size=10, color="#e6edf3"),
                hovertemplate="<b>%{x}</b><br>Net Day P&L: ₹%{y:+,.0f}<extra></extra>"
            ))
            fig_eq.add_trace(go.Scatter(
                x=x_days_lbl, y=y_peak_pnl, name="Equity Peak",
                mode="lines",
                line=dict(color="rgba(255, 215, 0, 0.45)", width=1.2, dash="dash"),
                hoverinfo="skip"
            ))
            fig_eq.add_trace(go.Scatter(
                x=x_days_lbl, y=y_cum_pnl, name="Cumulative Net (₹)",
                mode="lines+markers",
                line=dict(color="#38bdf8", width=2.5),
                marker=dict(size=6, color="#ffd700"),
                hovertemplate="<b>%{x}</b><br>Cumulative Net: ₹%{y:+,.0f}<extra></extra>"
            ))
            fig_eq.update_layout(
                title=dict(text=f"📈 Net P&L & Equity Curve — {period_label}", font=dict(size=12.5, color="#ffd700")),
                height=265, margin=dict(l=8, r=8, t=34, b=20),
                paper_bgcolor="#0d1117", plot_bgcolor="#0b0e14",
                legend=dict(orientation="h", y=1.02, x=0, font=dict(size=9.5, color="#c9d1d9")),
                xaxis=dict(showgrid=False, tickfont=dict(color="#9ca3af", size=10)),
                yaxis=dict(showgrid=True, gridcolor="#1e293b", tickprefix="₹", tickfont=dict(color="#9ca3af", size=9.5))
            )
            st.plotly_chart(fig_eq, use_container_width=True, key=f"al_eq_{period_mode}_{cap_per_trade}", config={'displayModeBar': False})

        # CHART 2: Trade Outcomes Donut
        with g_col2:
            o_labels, o_vals, o_cols = [], [], []
            for lbl, cnt, col in [
                ("🎯 Target Hit", tgt_cnt, "#22c55e"),
                ("🛑 SL Hit", sl_cnt, "#ef4444"),
                ("🔒 EOD Close", eod_cnt, "#a855f7"),
                ("🚫 No Entry", exp_cnt, "#64748b"),
                ("⚡ Active/Wait", act_cnt + wait_cnt, "#38bdf8")
            ]:
                if cnt > 0:
                    o_labels.append(lbl)
                    o_vals.append(cnt)
                    o_cols.append(col)

            fig_out = go.Figure(go.Pie(
                labels=o_labels, values=o_vals, hole=0.60,
                marker=dict(colors=o_cols, line=dict(color="#0d1117", width=2)),
                textinfo="value", textfont=dict(size=11, color="#ffffff"),
                hovertemplate="<b>%{label}</b>: %{value} trades (%{percent})<extra></extra>"
            ))
            fig_out.update_layout(
                title=dict(text="🎯 Trade Outcomes", font=dict(size=12.5, color="#38bdf8")),
                height=265, margin=dict(l=4, r=4, t=34, b=20),
                paper_bgcolor="#0d1117", plot_bgcolor="#0b0e14",
                legend=dict(orientation="h", y=-0.08, x=0, font=dict(size=9.5, color="#c9d1d9")),
                annotations=[dict(text=f"<b>{win_rate:.0f}%</b><br>Win Rate", x=0.5, y=0.5, showarrow=False, font=dict(size=12, color="#e6edf3"))]
            )
           
            st.plotly_chart(fig_out, use_container_width=True, key=f"al_out_{period_mode}_{cap_per_trade}", config={'displayModeBar': False})

        # CHART 3: Strategy-Wise Net P&L (Cleaned Labels + Trade Count & Win Rate)
        # CHART 3: Strategy-Wise Net P&L (Cleaned Labels + Trade Count & Win Rate)
        with g_col3:
            st_stats = {}
            for x in norm_alerts:
                raw_st = str(x.get('strats', '') or '')
                side_tag = "BUY" if str(x.get('side', 'BUY')).upper() == "BUY" else "SELL"
                st_u = str(x.get('status', ''))
                parts = [p.strip() for p in raw_st.split('+') if p.strip()]
                if not parts:
                    parts = ["Other"]
                for p in parts:
                    clean_p = _re.sub(r'^[^\w]+', '', p.split('(')[0]).strip()
                    if clean_p == "Gap&Go":
                        clean_p = f"Gap&Go ({side_tag})"
                    rec_s = st_stats.setdefault(clean_p, {'pnl': 0.0, 'cnt': 0, 'tgt': 0, 'sl': 0})
                    rec_s['pnl'] += x['_pnl_rs']
                    rec_s['cnt'] += 1
                    if 'TGT HIT' in st_u: rec_s['tgt'] += 1
                    elif 'SL HIT' in st_u: rec_s['sl'] += 1

            st_sorted = sorted(st_stats.items(), key=lambda kv: kv[1]['pnl'])
            st_names = [k for k, _ in st_sorted]
            st_vals = [round(v['pnl'], 0) for _, v in st_sorted]
            st_cols = ["#22c55e" if v >= 0 else "#ef4444" for v in st_vals]
            st_hover = [
                f"<b>{k}</b><br>Net P&L: ₹{v['pnl']:+,.0f}<br>Trades: {v['cnt']} (🎯 {v['tgt']} | 🛑 {v['sl']})"
                for k, v in st_sorted
            ]

            fig_st = go.Figure(go.Bar(
                x=st_vals, y=st_names, orientation="h",
                marker_color=st_cols,
                text=[f"₹{v:+,.0f} ({st_stats[n]['cnt']}T)" for n, v in zip(st_names, st_vals)],
                textposition="auto",
                textfont=dict(size=9, color="#ffffff"),
                hovertext=st_hover, hovertemplate="%{hovertext}<extra></extra>"
            ))
            fig_st.update_layout(
                title=dict(text="⚡ Strategy Net P&L (Cleaned)", font=dict(size=12.5, color="#4ade80")),
                height=265, margin=dict(l=6, r=8, t=34, b=20),
                paper_bgcolor="#0d1117", plot_bgcolor="#0b0e14",
                xaxis=dict(showgrid=True, gridcolor="#1e293b", tickprefix="₹", tickfont=dict(color="#9ca3af", size=9)),
                yaxis=dict(showgrid=False, tickfont=dict(color="#e6edf3", size=9.5))
            )
            st.plotly_chart(fig_st, use_container_width=True, key=f"al_st_{period_mode}_{cap_per_trade}", config={'displayModeBar': False})

        # ROW 2 CHARTS: Hourly Time-of-Day Performance + BUY vs SELL Side Comparison
        g2_col1, g2_col2 = st.columns([1.45, 1.0], gap="small")

        # CHART 4: Time-of-Day Entry Window P&L (With Stock Count, Outcomes & Stock List)
        with g2_col1:
            hr_slots = {
                "09:15–10:00": {'pnl': 0.0, 'cnt': 0, 'tgt': 0, 'sl': 0, 'eod': 0, 'exp': 0, 'syms': []},
                "10:00–11:00": {'pnl': 0.0, 'cnt': 0, 'tgt': 0, 'sl': 0, 'eod': 0, 'exp': 0, 'syms': []},
                "11:00–12:00": {'pnl': 0.0, 'cnt': 0, 'tgt': 0, 'sl': 0, 'eod': 0, 'exp': 0, 'syms': []},
                "12:00–13:00": {'pnl': 0.0, 'cnt': 0, 'tgt': 0, 'sl': 0, 'eod': 0, 'exp': 0, 'syms': []},
                "13:00–14:00": {'pnl': 0.0, 'cnt': 0, 'tgt': 0, 'sl': 0, 'eod': 0, 'exp': 0, 'syms': []},
            }
            for x in norm_alerts:
                try:
                    t_p = pd.to_datetime(str(x.get('lock_time', '')).strip(), format='%I:%M %p')
                    hr = t_p.hour
                    slot_k = "09:15–10:00" if hr == 9 else (
                        "10:00–11:00" if hr == 10 else (
                            "11:00–12:00" if hr == 11 else (
                                "12:00–13:00" if hr == 12 else "13:00–14:00"
                            )
                        )
                    )
                    hr_slots[slot_k]['pnl'] += x['_pnl_rs']
                    hr_slots[slot_k]['cnt'] += 1
                    st_u = str(x.get('status', ''))
                    if 'TGT HIT' in st_u:
                        hr_slots[slot_k]['tgt'] += 1
                        s_icon = "🎯"
                    elif 'SL HIT' in st_u:
                        hr_slots[slot_k]['sl'] += 1
                        s_icon = "🛑"
                    elif 'NO ENTRY' in st_u or 'WAITING' in st_u:
                        hr_slots[slot_k]['exp'] += 1
                        s_icon = "🚫"
                    else:
                        hr_slots[slot_k]['eod'] += 1
                        s_icon = "🔒"
                    hr_slots[slot_k]['syms'].append(f"{s_icon}{x.get('sym', '')}")
                except Exception:
                    pass

            h_keys = list(hr_slots.keys())
            h_vals = [round(hr_slots[k]['pnl'], 0) for k in h_keys]
            h_cols = ["#22c55e" if v >= 0 else "#ef4444" for v in h_vals]
            h_txt = [f"₹{v:+,.0f}<br>({hr_slots[k]['cnt']} Stocks)" for k, v in zip(h_keys, h_vals)]

            h_hover = []
            for k in h_keys:
                d_s = hr_slots[k]
                cl_s = d_s['tgt'] + d_s['sl']
                wr_h = (d_s['tgt'] / cl_s * 100.0) if cl_s > 0 else 0.0
                sym_list_str = ", ".join(d_s['syms'][:10]) + (f" +{len(d_s['syms']) - 10} more" if len(d_s['syms']) > 10 else "")
                h_hover.append(
                    f"<b>⏰ {k}</b><br>"
                    f"Total Radar Stocks: <b>{d_s['cnt']}</b> | Net P&L: <b>₹{d_s['pnl']:+,.0f}</b><br>"
                    f"🎯 TGT: {d_s['tgt']} | 🛑 SL: {d_s['sl']} | 🔒 EOD: {d_s['eod']} | 🚫 No Entry: {d_s['exp']} (WR: {wr_h:.0f}%)<br>"
                    f"Stocks: {sym_list_str or 'None'}"
                )

            max_h_val = max(h_vals) if h_vals else 1000
            min_h_val = min(0, min(h_vals)) if h_vals else 0

            fig_hr = go.Figure(go.Bar(
                x=h_keys, y=h_vals, marker_color=h_cols,
                text=h_txt, textposition="outside",
                textfont=dict(size=9.5, color="#e6edf3"),
                hovertext=h_hover, hovertemplate="%{hovertext}<extra></extra>"
            ))
            fig_hr.add_hline(y=0, line_dash="dot", line_color="#475569", line_width=1)
            fig_hr.update_layout(
                title=dict(text="⏰ Entry Time-of-Day Net P&L (Stocks & Outcomes)", font=dict(size=12, color="#38bdf8")),
                height=245, margin=dict(l=8, r=8, t=34, b=20),
                paper_bgcolor="#0d1117", plot_bgcolor="#0b0e14",
                xaxis=dict(showgrid=False, tickfont=dict(color="#c9d1d9", size=10)),
                yaxis=dict(
                    showgrid=True, gridcolor="#1e293b", tickprefix="₹",
                    tickfont=dict(color="#9ca3af", size=9.5),
                    range=[min_h_val * 1.25 if min_h_val < 0 else 0, max(max_h_val * 1.28, 1000)]
                )
            )
            st.plotly_chart(fig_hr, use_container_width=True, key=f"al_hr_{period_mode}_{cap_per_trade}", config={'displayModeBar': False})

        # CHART 5: BUY vs SELL Side Comparison
        with g2_col2:
            side_map = {
                "🟢 BUY Trades": {'pnl': 0.0, 'cnt': 0, 'tgt': 0, 'sl': 0},
                "🔴 SELL Trades": {'pnl': 0.0, 'cnt': 0, 'tgt': 0, 'sl': 0},
            }
            for x in norm_alerts:
                sk = "🟢 BUY Trades" if str(x.get('side', 'BUY')).upper() == "BUY" else "🔴 SELL Trades"
                side_map[sk]['pnl'] += x['_pnl_rs']
                side_map[sk]['cnt'] += 1
                st_u = str(x.get('status', ''))
                if 'TGT HIT' in st_u: side_map[sk]['tgt'] += 1
                elif 'SL HIT' in st_u: side_map[sk]['sl'] += 1

            s_keys = list(side_map.keys())
            s_vals = [round(side_map[k]['pnl'], 0) for k in s_keys]
            s_cols = ["#22c55e" if v >= 0 else "#ef4444" for v in s_vals]
            s_lbls = []
            for k, v in zip(s_keys, s_vals):
                cl = side_map[k]['tgt'] + side_map[k]['sl']
                wr_s = (side_map[k]['tgt'] / cl * 100.0) if cl > 0 else 0.0
                s_lbls.append(f"₹{v:+,.0f} ({side_map[k]['cnt']}T • {wr_s:.0f}% WR)")

            fig_sd = go.Figure(go.Bar(
                x=s_keys, y=s_vals, marker_color=s_cols,
                text=s_lbls, textposition="outside",
                textfont=dict(size=10, color="#ffffff"),
                hovertemplate="<b>%{x}</b><br>Net P&L: ₹%{y:+,.0f}<extra></extra>"
            ))
            fig_sd.add_hline(y=0, line_dash="dot", line_color="#475569", line_width=1)
            fig_sd.update_layout(
                title=dict(text="⚖️ BUY vs SELL Side Net P&L", font=dict(size=12, color="#ffd700")),
                height=230, margin=dict(l=8, r=8, t=32, b=20),
                paper_bgcolor="#0d1117", plot_bgcolor="#0b0e14",
                xaxis=dict(showgrid=False, tickfont=dict(color="#e6edf3", size=10.5)),
                yaxis=dict(showgrid=True, gridcolor="#1e293b", tickprefix="₹", tickfont=dict(color="#9ca3af", size=9.5))
            )
            st.plotly_chart(fig_sd, use_container_width=True, key=f"al_sd_{period_mode}_{cap_per_trade}", config={'displayModeBar': False})

        # DAY-BY-DAY SUMMARY TABLE (WITH GROSS, CHARGES & NET P&L)
        ds_html = ""
        for idx_d, dr in enumerate(reversed(day_summary_rows)):
            bg_d = "row-dark" if idx_d % 2 == 0 else "row-light"
            gp_col = "text-green" if dr['gross_rs'] >= 0 else "text-red"
            np_col = "text-green" if dr['pnl_rs'] >= 0 else "text-red"
            cp_col = "text-green" if dr['cum_rs'] >= 0 else "text-red"
            ds_html += (
                f"<tr class='{bg_d}'>"
                f"<td style='color:#ffd700;font-weight:bold;'>{dr['date']}</td>"
                f"<td><b>{dr['alerts']}</b></td>"
                f"<td style='color:#3fb950;font-weight:bold;'>{dr['tgt']}</td>"
                f"<td style='color:#f85149;font-weight:bold;'>{dr['sl']}</td>"
                f"<td style='color:#a371f7;'>{dr['eod']}</td>"
                f"<td style='color:#8b949e;'>{dr['exp']}</td>"
                f"<td><b>{dr['wr']:.0f}%</b></td>"
                f"<td class='{gp_col}'>₹{dr['gross_rs']:+,.0f}</td>"
                f"<td style='color:#f59e0b;'>-₹{dr['charges_rs']:,.0f}</td>"
                f"<td class='{np_col}'>₹{dr['pnl_rs']:+,.0f}</td>"
                f"<td class='{cp_col}'>₹{dr['cum_rs']:+,.0f}</td>"
                f"</tr>"
            )
        st.markdown(
            "<table class='term-table' style='table-layout:auto;width:100%;'><thead>"
            f"<tr><th colspan='11' class='term-head-swing' style='background:#1e3a5f;'>📅 DAY-WISE PERFORMANCE BREAKDOWN — {period_label}</th></tr>"
            "<tr style='background:#21262d;'>"
            "<th>DATE</th><th>ALERTS</th><th style='color:#3fb950;'>🎯 TGT</th><th style='color:#f85149;'>🛑 SL</th>"
            "<th style='color:#a371f7;'>🔒 EOD</th><th>🚫 NO ENTRY</th><th>WIN RATE</th>"
            "<th>GROSS P&L</th><th style='color:#f59e0b;'>CHARGES</th><th>NET P&L (₹)</th><th>CUMULATIVE (₹)</th>"
            "</tr></thead><tbody>" + ds_html + "</tbody></table>",
            unsafe_allow_html=True
        )

    # =========================================================
    # 📋 DETAILED TRADE LEDGER TABLE (WITH CHARGES & NET P&L)
    # =========================================================
    rows_html = ""
    for i, pk in enumerate(norm_alerts):
        dt_row = str(pk.get('date', today_str))[:10]
        sym = pk['sym']
        ft = pk.get('ft', f"{sym}.NS")
        side = pk.get('side', 'BUY')
        ent = float(pk.get('opt_entry', pk.get('ltp', 0)))
        sl = float(pk.get('sl', 0))
        tg = float(pk.get('tg', 0))
        ltp = float(pk.get('ltp', ent))
        qty = pk['_qty']
        pnl_pct = pk['_pnl_pct']
        charges_rs = pk['_charges_rs']
        net_rs = pk['_pnl_rs']

        bg_c = "row-dark" if i % 2 == 0 else "row-light"
        s_col = "text-green" if side == "BUY" else "text-red"
        p_col = "text-green" if net_rs > 0 else ("text-red" if net_rs < 0 else "")
        p_sign = "+" if net_rs > 0 else ""
        chg_str = f"-₹{charges_rs:,.0f}" if charges_rs > 0 else "₹0"
        st_txt = str(pk.get('status', 'ACTIVE'))
        if "TGT HIT" in st_txt: st_col = "#3fb950"
        elif "SL HIT" in st_txt: st_col = "#f85149"
        elif "EOD CLOSE" in st_txt: st_col = "#a371f7"
        elif "NO ENTRY" in st_txt: st_col = "#8b949e"
        elif "WAITING" in st_txt: st_col = "#ffd700"
        else: st_col = "#38bdf8"

        del_href = f"?del_5m_row={urllib.parse.quote(f'{dt_row}|{sym}')}"
        date_td = f"<td style='color:#79c0ff;font-weight:bold;'>{dt_row}</td>" if is_multi_day else ""

        rows_html += (
            f"<tr class='{bg_c}'>"
            f"{date_td}"
            f"<td style='color:#ffd700;font-weight:bold;'>{pk.get('lock_time', '-')}</td>"
            f"<td class='t-symbol'><a href='?grid_sym={ft}' target='_self'>{sym} 📌</a></td>"
            f"<td class='{s_col}'>{side}</td>"
            f"<td style='color:#38bdf8;font-weight:bold;'>{qty}</td>"
            f"<td style='font-size:10px;color:#c9d1d9;max-width:190px;' title='{_html.escape(str(pk.get('strats', '')))}'>{_html.escape(str(pk.get('strats', '')))}</td>"
            f"<td>₹{ent:.2f}</td>"
            f"<td style='color:#f85149;font-weight:bold;'>₹{sl:.2f}</td>"
            f"<td style='color:#3fb950;font-weight:bold;'>₹{tg:.2f}</td>"
            f"<td style='color:#ffd700;font-weight:bold;'>₹{ltp:.2f}</td>"
            f"<td style='color:{st_col};font-weight:bold;font-size:10.5px;'>{st_txt}</td>"
            f"<td class='{p_col}'>{p_sign}{pnl_pct:.2f}%</td>"
            f"<td style='color:#f59e0b;'>{chg_str}</td>"
            f"<td class='{p_col}'>{p_sign}₹{net_rs:,.0f}</td>"
            f"<td><a href='{del_href}' target='_self' title='Delete {sym}' style='color:#f85149;border:none;font-size:13px;'>🗑️</a></td>"
            f"</tr>"
        )

    tot_col = "text-green" if total_net_rs >= 0 else "text-red"
    tot_sign = "+" if total_net_rs > 0 else ""
    col_span_tot = 15 if is_multi_day else 14
    col_span_lbl = 11 if is_multi_day else 10
    date_th = "<th>DATE</th>" if is_multi_day else ""

    table_html = (
        "<table class='term-table' style='table-layout:auto;width:100%;'><thead>"
        f"<tr><th colspan='{col_span_tot}' class='term-head-port' style='background:#0f2942;'>📊 5m ALERT PERFORMANCE LEDGER — {period_label} (NET AFTER NSE CHARGES)</th></tr>"
        "<tr style='background:#21262d;'>"
        f"{date_th}<th>TIME</th><th style='text-align:left;'>STOCK</th><th>SIDE</th><th style='color:#38bdf8;'>QTY</th>"
        "<th>STRATEGIES</th><th>ENTRY</th><th style='color:#f85149;'>🛑 SL</th>"
        "<th style='color:#3fb950;'>🎯 TGT</th><th>LTP / CLOSE</th>"
        "<th>STATUS</th><th>P&L %</th><th style='color:#f59e0b;'>CHARGES</th><th>NET P&L (₹)</th><th>DEL</th>"
        "</tr></thead><tbody>"
        + rows_html
        + f"<tr class='port-total'><td colspan='{col_span_lbl}' style='text-align:right;padding-right:12px;'>"
          f"{period_label} TOTAL (Gross: ₹{total_gross_rs:+,.0f} | 🎯 TGT: {tgt_cnt} | 🛑 SL: {sl_cnt} | {summary_mid}):</td>"
          f"<td class='{tot_col}'>{tot_sign}{total_pnl_pct:.2f}%</td>"
          f"<td style='color:#f59e0b;'>-₹{total_charges_rs:,.0f}</td>"
          f"<td class='{tot_col}'>{tot_sign}₹{total_net_rs:,.0f}</td><td></td></tr>"
        + "</tbody></table>"
    )
    st.markdown(table_html, unsafe_allow_html=True)

    
# =========================================================
# 📊 AI PREDICTIONS — ALL STRATEGIES SL / TGT & PROFIT ANALYTICS
# =========================================================
@st.cache_resource(show_spinner=False)
def init_ai_strat_sheet():
    """Trading_DB Google Sheet lo AI_Strategy_Tracker tab auto-create/connect chestundi."""
    cols = [
        "Date", "Signal_Time", "Strategy", "Symbol", "Side",
        "Entry", "SL", "Target", "Exit_Price", "Status", "Outcome", "PnL_Pct"
    ]
    try:
        sh = port_ws.spreadsheet
        try:
            ws = sh.worksheet("AI_Strategy_Tracker")
        except Exception:
            ws = sh.add_worksheet(title="AI_Strategy_Tracker", rows=2000, cols=14)
            ws.update([cols])
        return ws
    except Exception:
        return None


@st.cache_data(ttl=120, show_spinner=False)
def load_ai_strat_history():
    cols = [
        "Date", "Signal_Time", "Strategy", "Symbol", "Side",
        "Entry", "SL", "Target", "Exit_Price", "Status", "Outcome", "PnL_Pct"
    ]
    try:
        ws = init_ai_strat_sheet()
        if ws is None:
            return pd.DataFrame(columns=cols)
        recs = ws.get_all_records()
        df_h = pd.DataFrame(recs) if recs else pd.DataFrame(columns=cols)
        for c in cols:
            if c not in df_h.columns:
                df_h[c] = ""
        return df_h[cols]
    except Exception:
        return pd.DataFrame(columns=cols)


def _sync_ai_strat_to_sheet(session_date, records_list, force=False):
    """Evaluated strategy signals ni Google Sheet (AI_Strategy_Tracker) lo merge & save chestundi."""
    if not records_list or not session_date:
        return
    try:
        sig = (
            str(session_date)[:10],
            len(records_list),
            tuple(sorted(
                (r["Strategy"], r["Symbol"], r["Outcome"]) for r in records_list
            ))
        )
        if (not force) and _SS.get("ai_strat_sheet_sig") == sig:
            return

        ws = init_ai_strat_sheet()
        if ws is None:
            return

        cols = [
            "Date", "Signal_Time", "Strategy", "Symbol", "Side",
            "Entry", "SL", "Target", "Exit_Price", "Status", "Outcome", "PnL_Pct"
        ]
        vals = ws.get_all_values()
        other_rows = []
        sheet_day_map = {}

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
                if dt_s == str(session_date)[:10]:
                    sheet_day_map[(st_s, sy_s)] = {c: rd.get(c, "") for c in cols}
                else:
                    other_rows.append([rd.get(c, "") for c in cols])

        merged_day = dict(sheet_day_map)
        for rec in records_list:
            k_pair = (str(rec["Strategy"]).strip(), str(rec["Symbol"]).strip().upper())
            if k_pair in merged_day:
                old_oc = str(merged_day[k_pair].get("Outcome", ""))
                if old_oc not in ("TGT", "SL"):
                    merged_day[k_pair] = {c: rec.get(c, "") for c in cols}
            else:
                merged_day[k_pair] = {c: rec.get(c, "") for c in cols}

        final_rows = [cols] + other_rows + [
            [merged_day[k].get(c, "") for c in cols] for k in merged_day
        ]
        try:
            ws.update(range_name="A1", values=final_rows, value_input_option="USER_ENTERED")
        except TypeError:
            ws.update("A1", final_rows, value_input_option="USER_ENTERED")
        if vals and len(vals) > len(final_rows):
            ws.batch_clear([f"A{len(final_rows) + 1}:L{len(vals)}"])

        load_ai_strat_history.clear()
        _SS["ai_strat_sheet_sig"] = sig
    except Exception:
        pass


def _eval_ai_strat_5m_outcome(df_5m, side, strat_name, prev_h=0.0, prev_l=0.0):
    """Latest trading session 5m candles meeda Entry, SL, TGT mariyu TGT/SL hit outcome lekkistundi."""
    if df_5m is None or df_5m.empty or not isinstance(df_5m.index, pd.DatetimeIndex):
        return None

    d = df_5m.dropna(subset=["Open", "High", "Low", "Close"]).copy()
    if len(d) < 6:
        return None

    sess_id = (d.index.to_series().diff() > pd.Timedelta(minutes=120)).cumsum()
    d = d[sess_id == sess_id.iloc[-1]].copy()
    if len(d) < 4:
        return None

    sess_date = str(d.index[-1].date())
    today_str = now_ist().strftime("%Y-%m-%d")
    mkt_open_today = is_market_open() and (sess_date == today_str)
    d_sig = d.iloc[:-1] if (mkt_open_today and len(d) > 2) else d

    bar_mins = d_sig.index.hour * 60 + d_sig.index.minute
    win_idxs = [i for i, m in enumerate(bar_mins) if 600 <= m <= 840]  # 10:00 AM - 2:00 PM
    if not win_idxs:
        return None
    win_start, win_end = win_idxs[0], win_idxs[-1]

    if "VWAP" in d_sig.columns and d_sig["VWAP"].notna().any():
        vwap_s = d_sig["VWAP"].ffill().bfill()
    else:
        tp = (d_sig["High"] + d_sig["Low"] + d_sig["Close"]) / 3.0
        if "Volume" in d_sig.columns and float(d_sig["Volume"].sum()) > 0:
            vwap_s = ((tp * d_sig["Volume"]).cumsum() / d_sig["Volume"].cumsum().replace(0, np.nan)).fillna(tp)
        else:
            vwap_s = tp.expanding().mean()

    ema10_s = (
        d_sig["EMA_10"].ffill().bfill()
        if ("EMA_10" in d_sig.columns and d_sig["EMA_10"].notna().any())
        else d_sig["Close"].ewm(span=10, adjust=False).mean()
    )
    atr_s = (
        d_sig["ATR_13"].ffill().bfill()
        if ("ATR_13" in d_sig.columns and d_sig["ATR_13"].notna().any())
        else (d_sig["High"] - d_sig["Low"]).rolling(10, min_periods=1).mean()
    )
    vol_s = d_sig["Volume"].fillna(0.0) if "Volume" in d_sig.columns else pd.Series(0.0, index=d_sig.index)
    vol_sma = vol_s.rolling(12, min_periods=1).mean()

    is_b = (str(side).upper() == "BUY")
    vwap_cond = (d_sig["Close"] >= vwap_s) if is_b else (d_sig["Close"] <= vwap_s)
    win_valid = [i for i in range(win_start, win_end + 1) if bool(vwap_cond.iloc[i])]
    if not win_valid:
        return None

    vwap_start = win_valid[-1]
    while vwap_start > win_start:
        if bool(vwap_cond.iloc[vwap_start - 1]):
            vwap_start -= 1
        elif vwap_start > win_start + 1 and bool(vwap_cond.iloc[vwap_start - 2]):
            vwap_start -= 2
        else:
            break

    scan_from = max(win_start, vwap_start)
    sig_idx = scan_from
    strat_u = str(strat_name).upper()

    if "CVD" in strat_u:
        bf, sf = _detect_5m_cvd_flips(d_sig)
        flips = bf if is_b else sf
        valid_f = [
            i for i in flips
            if scan_from <= i <= win_end
            and ((is_b and float(d_sig["Close"].iloc[i]) >= float(vwap_s.iloc[i]))
                 or ((not is_b) and float(d_sig["Close"].iloc[i]) <= float(vwap_s.iloc[i])))
        ]
        if valid_f:
            sig_idx = valid_f[0]
        else:
            in_w = [i for i in flips if win_start <= i <= win_end]
            sig_idx = in_w[0] if in_w else scan_from

    elif ("ORB" in strat_u or "1-HR" in strat_u) and len(d_sig) > 12:
        orb_h = float(d_sig["High"].iloc[:12].max())
        orb_l = float(d_sig["Low"].iloc[:12].min())
        for i in range(max(12, win_start), win_end + 1):
            c_i = float(d_sig["Close"].iloc[i])
            if (is_b and c_i > orb_h) or ((not is_b) and c_i < orb_l):
                sig_idx = i
                break

    elif ("PDH" in strat_u or "PDL" in strat_u) and (prev_h > 0 or prev_l > 0):
        for i in range(scan_from, win_end + 1):
            c_i = float(d_sig["Close"].iloc[i])
            if (is_b and prev_h > 0 and c_i > prev_h) or ((not is_b) and prev_l > 0 and c_i < prev_l):
                sig_idx = i
                break

    elif any(k in strat_u for k in ("DIP", "BOUNCE", "REJECT")):
        for i in range(scan_from, win_end + 1):
            vw_i, em_i = float(vwap_s.iloc[i]), float(ema10_s.iloc[i])
            if is_b and float(d_sig["Low"].iloc[i]) <= max(vw_i, em_i) * 1.004 and float(d_sig["Close"].iloc[i]) > em_i and float(d_sig["Close"].iloc[i]) >= float(d_sig["Open"].iloc[i]):
                sig_idx = i
                break
            elif (not is_b) and float(d_sig["High"].iloc[i]) >= min(vw_i, em_i) * 0.996 and float(d_sig["Close"].iloc[i]) < em_i and float(d_sig["Close"].iloc[i]) <= float(d_sig["Open"].iloc[i]):
                sig_idx = i
                break
    else:
        for i in range(scan_from, win_end + 1):
            c_i, o_i = float(d_sig["Close"].iloc[i]), float(d_sig["Open"].iloc[i])
            vw_i, em_i = float(vwap_s.iloc[i]), float(ema10_s.iloc[i])
            dir_ok = (c_i >= vw_i and c_i >= em_i and c_i >= o_i) if is_b else (c_i <= vw_i and c_i <= em_i and c_i <= o_i)
            vol_ok = (vwap_start > win_start) or (float(vol_s.iloc[i]) >= float(vol_sma.iloc[i]) * 1.15)
            if dir_ok and vol_ok:
                sig_idx = i
                break

    sig_idx = max(win_start, min(win_end, int(sig_idx)))
    sig_ts = d_sig.index[sig_idx]
    sig_time = pd.Timestamp(sig_ts).strftime("%I:%M %p")

    ltp_sig = float(d_sig["Close"].iloc[sig_idx])
    vw = float(vwap_s.iloc[sig_idx]) if float(vwap_s.iloc[sig_idx]) > 0 else ltp_sig
    em = float(ema10_s.iloc[sig_idx]) if float(ema10_s.iloc[sig_idx]) > 0 else vw
    atr = max(float(atr_s.iloc[sig_idx]), ltp_sig * 0.003)
    hi_till = float(d_sig["High"].iloc[:sig_idx + 1].max())
    lo_till = float(d_sig["Low"].iloc[:sig_idx + 1].min())
    if is_b:
        z_low = round(min(vw, em) - (0.20 * atr), 2)
        entry_p = round(ltp_sig, 2)
        risk = float(np.clip(entry_p - (z_low - 0.55 * atr), entry_p * 0.004, entry_p * 0.014))
        sl_p = round(entry_p - risk, 2)
        tgt_p = round(max(entry_p + (risk * 2.2), hi_till), 2)
    else:
        z_high = round(max(vw, em) + (0.20 * atr), 2)
        entry_p = round(ltp_sig, 2)
        risk = float(np.clip((z_high + 0.55 * atr) - entry_p, entry_p * 0.004, entry_p * 0.014))
        sl_p = round(entry_p + risk, 2)
        tgt_p = round(min(entry_p - (risk * 2.2), lo_till), 2)

    # Check subsequent 5m bars up to 3:15 PM for TGT / SL hit
    d_post = d[(d.index > sig_ts) & ((d.index.hour * 60 + d.index.minute) <= 915)]
    if d_post.empty:
        d_post = d[d.index > sig_ts]

    t_ts, s_ts = None, None
    if not d_post.empty:
        if is_b:
            t_bars = d_post[d_post["High"] >= tgt_p]
            s_bars = d_post[d_post["Low"] <= sl_p]
        else:
            t_bars = d_post[d_post["Low"] <= tgt_p]
            s_bars = d_post[d_post["High"] >= sl_p]
        if not t_bars.empty:
            t_ts = t_bars.index[0]
        if not s_bars.empty:
            s_ts = s_bars.index[0]

    is_day_closed = (sess_date < today_str) or (not is_market_open()) or (now_ist().time() >= dt_time(15, 15))
    eod_p = round(float(d_post["Close"].iloc[-1]) if not d_post.empty else float(d["Close"].iloc[-1]), 2)

    if t_ts is not None and (s_ts is None or t_ts <= s_ts):
        outcome, exit_p = "TGT", tgt_p
        status_txt = f"🎯 TGT HIT ({pd.Timestamp(t_ts).strftime('%I:%M %p')})"
    elif s_ts is not None:
        outcome, exit_p = "SL", sl_p
        status_txt = f"🛑 SL HIT ({pd.Timestamp(s_ts).strftime('%I:%M %p')})"
    elif is_day_closed:
        outcome, exit_p = "EOD", eod_p
        status_txt = "🔒 EOD CLOSE"
    else:
        outcome, exit_p = "LIVE", eod_p
        status_txt = "🟢 LIVE" if is_b else "🔴 LIVE"

    pnl_pct = (((exit_p - entry_p) / entry_p) * 100.0) if is_b else (((entry_p - exit_p) / entry_p) * 100.0)
    return {
        "Date": sess_date,
        "Signal_Time": sig_time,
        "Entry": round(entry_p, 2),
        "SL": round(sl_p, 2),
        "Target": round(tgt_p, 2),
        "Exit_Price": round(exit_p, 2),
        "Status": status_txt,
        "Outcome": outcome,
        "PnL_Pct": round(pnl_pct, 2),
    }


def evaluate_all_ai_strategies_session(df_univ, processed_charts, sniper_cached_res):
    """AI Predictions lo unna anni strategies ni separate ga scan chesi SL/TGT outcomes return chestundi."""
    if df_univ is None or df_univ.empty:
        return [], ""

    df_f = df_univ.drop_duplicates(subset=["T"]).copy()
    # Live 5m VolX sync
    vx_map = {}
    for ft_v, df5_v in processed_charts.items():
        if df5_v is not None and not df5_v.empty and "Volume" in df5_v.columns and len(df5_v) >= 15:
            v_s = df5_v["Volume"].fillna(0.0).astype(float)
            sv = (df5_v.index.to_series().diff() > pd.Timedelta(minutes=120)).cumsum()
            td_v, pv = v_s[sv == sv.iloc[-1]], v_s[sv < sv.iloc[-1]]
            bv = float(pv.mean()) if (len(pv) >= 10 and float(pv.mean()) > 0) else float(v_s.mean())
            if bv > 0 and not td_v.empty:
                vx_map[ft_v] = round(max(float(td_v.mean()) / bv, float(td_v.tail(6).max()) / (bv * 1.35)), 1)

    mapped_vx = pd.to_numeric(df_f["Fetch_T"].map(vx_map), errors="coerce").fillna(df_f["VolX"])
    df_f["VolX"] = np.clip(np.maximum(df_f["VolX"].clip(upper=12.0), mapped_vx), 0.5, 12.0).round(1)
    df_f = df_f[df_f["Day_C"].abs() >= 0.65].copy()
    if df_f.empty:
        return [], ""

    intra_ema = df_f["Intra_EMA10"].where(df_f["Intra_EMA10"] > 0, df_f["VWAP"])
    base_buy = (df_f["P"] > intra_ema) & (df_f["P"] > df_f["VWAP"]) & (df_f["Day_C"] >= 0.65)
    base_sell = (df_f["P"] < intra_ema) & (df_f["P"] < df_f["VWAP"]) & (df_f["Day_C"] <= -0.65)

    # Institutional footprint
    del_res = fetch_nse_delivery_pct()
    del_map = del_res[0] if isinstance(del_res, tuple) else del_res
    ud_s = pd.to_numeric(df_f["UD_Vol_Ratio"], errors="coerce").fillna(1.0) if "UD_Vol_Ratio" in df_f.columns else pd.Series(1.0, index=df_f.index)
    acc_s = pd.to_numeric(df_f["Inst_Acc_Days"], errors="coerce").fillna(0).astype(int) if "Inst_Acc_Days" in df_f.columns else pd.Series(0, index=df_f.index)
    pp_s = df_f["Pocket_Pivot"].fillna(False).astype(bool) if "Pocket_Pivot" in df_f.columns else pd.Series(False, index=df_f.index)
    rs20_s = pd.to_numeric(df_f["RS_20D"], errors="coerce").fillna(0.0) if "RS_20D" in df_f.columns else pd.Series(0.0, index=df_f.index)
    del_s = pd.to_numeric(df_f["T"].map(lambda s: float(del_map.get(str(s).strip().upper(), 0.0))), errors="coerce").fillna(0.0)

    is_inst_b = (ud_s >= 1.30) & (rs20_s > 0.0) & ((df_f["SMA50"] <= 0) | (df_f["P"] > df_f["SMA50"])) & ((acc_s >= 2) | pp_s | (del_s >= 50.0))
    is_inst_s = (ud_s <= 0.78) & (rs20_s < -1.0) & ((df_f["SMA50"] <= 0) | (df_f["P"] < df_f["SMA50"])) & ((del_s == 0.0) | (del_s >= 40.0))

    strat_picks = []  # list of (strat_label, side, row_dict)

    def _add_rows(df_sub, strat_lbl, side_lbl, cap=12):
        if df_sub is None or df_sub.empty:
            return
        df_sub = df_sub.copy()
        df_sub["_pwr"] = df_sub["Day_C"].abs() * 3.0 + df_sub["VolX"].clip(upper=5.0) * 2.5
        for _, rr in df_sub.sort_values("_pwr", ascending=False).head(cap).iterrows():
            strat_picks.append((strat_lbl, side_lbl, rr.to_dict()))

    # 1. 🎯 Order-Flow Sniper
    for sk, slbl in (("buy", "BUY"), ("sell", "SELL")):
        s_syms = [x["sym"] for x in sniper_cached_res.get(sk, [])]
        if s_syms:
            smask = base_buy if sk == "buy" else base_sell
            _add_rows(df_f[smask & df_f["Fetch_T"].isin(s_syms)], "🎯 Order-Flow Sniper", slbl)

    # 2. 🏦 Inst-Backed Trend
    _add_rows(df_f[base_buy & is_inst_b & (df_f["VolX"] >= 1.15) & (df_f["Day_C"] >= 0.80) & (df_f["Bull_P"] >= 60.0)], "🏦 Inst-Backed Trend", "BUY")
    _add_rows(df_f[base_sell & is_inst_s & (df_f["VolX"] >= 1.15) & (df_f["Day_C"] <= -0.80) & (df_f["Bear_P"] >= 60.0)], "🏦 Inst-Backed Trend", "SELL")

    # 3. 🔬 CVD Flip Reversal
    cvd_b_idx, cvd_s_idx = [], []
    for idx_c, rc in df_f[(df_f["Day_C"].abs() >= 0.70) & (df_f["VolX"] >= 1.05)].iterrows():
        df5 = processed_charts.get(rc["Fetch_T"], pd.DataFrame())
        if df5 is None or df5.empty or len(df5) < 6 or "VWAP" not in df5.columns:
            continue
        sc = (df5.index.to_series().diff() > pd.Timedelta(minutes=120)).cumsum()
        tdc = df5[sc == sc.iloc[-1]]
        if len(tdc) < 4:
            continue
        bf, sf = _detect_5m_cvd_flips(tdc)
        if bf and bool(base_buy.loc[idx_c]):
            cvd_b_idx.append(idx_c)
        elif sf and bool(base_sell.loc[idx_c]):
            cvd_s_idx.append(idx_c)
    if cvd_b_idx:
        _add_rows(df_f.loc[cvd_b_idx], "🔬 CVD Flip Reversal", "BUY")
    if cvd_s_idx:
        _add_rows(df_f.loc[cvd_s_idx], "🔬 CVD Flip Reversal", "SELL")

    # 4. 🔥 1-Hr ORB Breakout
    _add_rows(df_f[base_buy & (df_f["Day_C"] >= 1.0) & (df_f["VolX"] >= 1.15) & (df_f["P"] > df_f["O"]) & ((df_f["O"] - df_f["L"]) <= df_f["P"] * 0.006)], "🔥 1-Hr ORB Breakout", "BUY")
    _add_rows(df_f[base_sell & (df_f["Day_C"] <= -1.0) & (df_f["VolX"] >= 1.15) & (df_f["P"] < df_f["O"]) & ((df_f["H"] - df_f["O"]) <= df_f["P"] * 0.006)], "🔥 1-Hr ORB Breakout", "SELL")

    # 5. 💥 NR7 Breakout
    prev_rng = (df_f["Prev_H"] - df_f["Prev_L"]) / (df_f["Prev_L"] + 0.001)
    nr7_m = (prev_rng <= 0.025) | (df_f["Narrow_CPR"] == True)
    _add_rows(df_f[base_buy & (df_f["VolX"] >= 1.1) & nr7_m & (df_f["P"] > df_f["O"]) & ((df_f["P"] > df_f["Prev_H"]) | (df_f["Day_C"] >= 0.85))], "💥 NR7 Breakout", "BUY")
    _add_rows(df_f[base_sell & (df_f["VolX"] >= 1.1) & nr7_m & (df_f["P"] < df_f["O"]) & ((df_f["P"] < df_f["Prev_L"]) | (df_f["Day_C"] <= -0.85))], "💥 NR7 Breakout", "SELL")

    # 6. 🧲 Dip & Support Bounce
    day_pb = ((df_f["H"] - df_f["P"]) / (df_f["H"] + 0.001)) * 100.0
    day_rl = ((df_f["P"] - df_f["L"]) / (df_f["L"] + 0.001)) * 100.0
    _add_rows(df_f[base_buy & (day_pb >= 0.6) & (day_pb <= 3.5) & ((df_f["L"] <= df_f["VWAP"] * 1.005) | (df_f["L"] <= intra_ema * 1.005)) & (df_f["VolX"] >= 1.05)], "🧲 Dip / Support Bounce", "BUY")
    _add_rows(df_f[base_sell & (day_rl >= 0.6) & (day_rl <= 3.5) & ((df_f["H"] >= df_f["VWAP"] * 0.995) | (df_f["H"] >= intra_ema * 0.995)) & (df_f["VolX"] >= 1.05)], "🧲 Dip / Support Bounce", "SELL")

    # 7. ⚡ Sudden VWAP Cross
    vc_b, vc_s = [], []
    for idx_v, rv in df_f[df_f["VolX"] >= 1.1].iterrows():
        df5 = processed_charts.get(rv["Fetch_T"], pd.DataFrame())
        if df5 is not None and not df5.empty and len(df5) >= 6 and "VWAP" in df5.columns:
            r6 = df5.tail(6)
            cn, vn = float(r6["Close"].iloc[-1]), float(r6["VWAP"].iloc[-1])
            if bool(base_buy.loc[idx_v]) and (cn > vn) and (r6["Low"].iloc[:-1] <= r6["VWAP"].iloc[:-1]).any():
                vc_b.append(idx_v)
            elif bool(base_sell.loc[idx_v]) and (cn < vn) and (r6["High"].iloc[:-1] >= r6["VWAP"].iloc[:-1]).any():
                vc_s.append(idx_v)
    if vc_b:
        _add_rows(df_f.loc[vc_b], "⚡ Sudden VWAP Cross", "BUY")
    if vc_s:
        _add_rows(df_f.loc[vc_s], "⚡ Sudden VWAP Cross", "SELL")

    # 8. 🚀 Gap & Go
    _add_rows(df_f[base_buy & ((df_f["O"] - df_f["L"]) <= df_f["P"] * 0.003) & (df_f["VolX"] >= 1.15) & (df_f["Day_C"] >= 1.0)], "🚀 Gap & Go", "BUY")
    _add_rows(df_f[base_sell & ((df_f["H"] - df_f["O"]) <= df_f["P"] * 0.003) & (df_f["VolX"] >= 1.15) & (df_f["Day_C"] <= -1.0)], "🚀 Gap & Go", "SELL")

    # 9. 💥 PDH / PDL Breakout
    _add_rows(df_f[base_buy & (df_f["P"] > df_f["Prev_H"]) & (df_f["VolX"] >= 1.15)], "💥 PDH / PDL Breakout", "BUY")
    _add_rows(df_f[base_sell & (df_f["P"] < df_f["Prev_L"]) & (df_f["VolX"] >= 1.15)], "💥 PDH / PDL Breakout", "SELL")

    # 10. 🤖 All Moves (Pure AI Probability >= 70%)
    up_prob = (
        np.where(df_f["P"] > df_f["VWAP"], 25, 0)
        + np.where(df_f["VolX"] >= 1.2, 20, 0)
        + np.where(df_f.get("Bull_P", 0) >= 75, 30, 0)
        + np.where((df_f["O"] - df_f["L"]).abs() < (df_f["P"] * 0.003), 25, 0)
    )
    dn_prob = (
        np.where(df_f["P"] < df_f["VWAP"], 25, 0)
        + np.where(df_f["VolX"] >= 1.2, 20, 0)
        + np.where(df_f.get("Bear_P", 0) >= 75, 30, 0)
        + np.where((df_f["O"] - df_f["H"]).abs() < (df_f["P"] * 0.003), 25, 0)
    )
    _add_rows(df_f[(up_prob >= 70) & base_buy], "🤖 All Moves (AI 70%+)", "BUY")
    _add_rows(df_f[(dn_prob >= 70) & base_sell], "🤖 All Moves (AI 70%+)", "SELL")

    # 11. 📰 News + Vol + Price Breakout
    try:
        df_nw, _ = run_news_vol_price_strategy(df_f, processed_charts, min_volx=1.1, min_move_pct=0.75)
        if df_nw is not None and not df_nw.empty:
            nw_sell = df_nw["Strategy_Icon"].astype(str).str.contains("SELL|🔴|🩸", na=False)
            _add_rows(df_nw[~nw_sell], "📰 News + Vol Breakout", "BUY")
            _add_rows(df_nw[nw_sell], "📰 News + Vol Breakout", "SELL")
    except Exception:
        pass

    # 12. 🌍 Domino Effect & Crisis Matrix
    try:
        df_dm, _ = run_domino_crisis_engine(df_f, processed_charts)
        if df_dm is not None and not df_dm.empty:
            dm_sell = df_dm["Strategy_Icon"].astype(str).str.contains("SELL|🔴|🩸", na=False)
            _add_rows(df_dm[~dm_sell], "🌍 Domino & Crisis Matrix", "BUY")
            _add_rows(df_dm[dm_sell], "🌍 Domino & Crisis Matrix", "SELL")
    except Exception:
        pass
    # 13. 🔥 NSE Live OI Spurts (+8% Buildup)
    try:
        _oi_an = fetch_nse_oi_spurts()
        if _oi_an:
            _oi_pct_s = pd.to_numeric(
                df_f["T"].map(lambda s: float((_oi_an.get(str(s).upper().strip()) or {}).get("pct_oi", 0.0))),
                errors="coerce"
            ).fillna(0.0)
            _add_rows(df_f[base_buy & (_oi_pct_s >= 8.0) & (df_f["VolX"] >= 1.1) & (df_f["Bull_P"] >= 55.0)], "🔥 NSE Live OI (+8%)", "BUY")
            _add_rows(df_f[base_sell & (_oi_pct_s >= 8.0) & (df_f["VolX"] >= 1.1) & (df_f["Bear_P"] >= 55.0)], "🔥 NSE Live OI (+8%)", "SELL")
    except Exception:
        pass
    # Evaluate each (Strategy, Stock) on 5m candles
    evaluated = []
    seen_pairs = set()
    latest_sess_date = ""

    for strat_lbl, side_lbl, r_dict in strat_picks:
        sym = str(r_dict["T"]).strip().upper()
        if (strat_lbl, sym) in seen_pairs:
            continue
        seen_pairs.add((strat_lbl, sym))

        df_5m = processed_charts.get(r_dict["Fetch_T"], pd.DataFrame())
        res = _eval_ai_strat_5m_outcome(
            df_5m, side_lbl, strat_lbl,
            prev_h=float(r_dict.get("Prev_H", 0) or 0),
            prev_l=float(r_dict.get("Prev_L", 0) or 0)
        )
        if not res:
            continue
        latest_sess_date = res["Date"]
        evaluated.append({
            "Date": res["Date"],
            "Signal_Time": res["Signal_Time"],
            "Strategy": strat_lbl,
            "Symbol": sym,
            "Side": side_lbl,
            "Entry": res["Entry"],
            "SL": res["SL"],
            "Target": res["Target"],
            "Exit_Price": res["Exit_Price"],
            "Status": res["Status"],
            "Outcome": res["Outcome"],
            "PnL_Pct": res["PnL_Pct"],
        })

    if evaluated and latest_sess_date and is_market_open():
        _sync_ai_strat_to_sheet(latest_sess_date, evaluated)

    return evaluated, latest_sess_date

def _delete_ai_strat_from_sheet(target_date, target_strat=None, target_sym=None):
    """AI_Strategy_Tracker Google Sheet nundi direct ga live rows delete chestundi (cache bypass)."""
    cols = [
        "Date", "Signal_Time", "Strategy", "Symbol", "Side",
        "Entry", "SL", "Target", "Exit_Price", "Status", "Outcome", "PnL_Pct"
    ]
    t_date = str(target_date).strip()[:10]
    t_strat = str(target_strat).strip() if target_strat else None
    t_sym = str(target_sym).upper().strip() if target_sym else None

    if not t_sym:
        _SS.setdefault("ai_strat_deleted_dates", set()).add(t_date)

    try:
        ws = init_ai_strat_sheet()
        if ws is None:
            st.error("⚠️ AI_Strategy_Tracker sheet connect avvaledu!")
            return

        vals = ws.get_all_values()
        if not vals or len(vals) <= 1:
            load_ai_strat_history.clear()
            return

        hdr = vals[0]
        keep_rows = [cols]
        for r in vals[1:]:
            if not r or not any(str(x).strip() for x in r):
                continue
            rd = {hdr[i]: (r[i] if i < len(r) else "") for i in range(len(hdr))}
            raw_d = str(rd.get("Date", "")).strip()
            dt_norm = raw_d[:10]
            try:
                dt_parsed = pd.to_datetime(raw_d, errors="coerce")
                if pd.notna(dt_parsed):
                    dt_norm = dt_parsed.strftime("%Y-%m-%d")
            except Exception:
                pass

            is_d_match = (dt_norm == t_date) or (raw_d[:10] == t_date)
            if t_sym and t_strat:
                should_del = (
                    is_d_match
                    and (str(rd.get("Strategy", "")).strip() == t_strat)
                    and (str(rd.get("Symbol", "")).upper().strip() == t_sym)
                )
            else:
                should_del = is_d_match

            if not should_del:
                keep_rows.append([rd.get(c, "") for c in cols])

        ws.clear()
        try:
            ws.update(range_name="A1", values=keep_rows, value_input_option="RAW")
        except TypeError:
            ws.update("A1", keep_rows, value_input_option="RAW")

        load_ai_strat_history.clear()
        _SS["ai_strat_sheet_sig"] = None
    except Exception as e:
        st.error(f"⚠️ Delete failed: {e}")
@st.cache_data(ttl=1800, show_spinner=False)
def fetch_5m_for_specific_date(tkrs_tuple, target_date_str):
    """Selected past date (last ~55-60 days) kosam exact 5m candles fetch chesi VWAP/EMA10 tho process chestundi."""
    out = {}
    tkrs = [str(t).strip() for t in dict.fromkeys(tkrs_tuple) if str(t).strip()]
    if not tkrs or not target_date_str:
        return out
    try:
        t_dt = pd.to_datetime(str(target_date_str)[:10], errors="coerce")
        if pd.isna(t_dt):
            return out
        if (now_ist().date() - t_dt.date()).days > 58:
            return out
        start_s = (t_dt - pd.Timedelta(days=1)).strftime("%Y-%m-%d")
        end_s = (t_dt + pd.Timedelta(days=2)).strftime("%Y-%m-%d")
        raw = yf.download(
            tkrs, start=start_s, end=end_s, interval="5m",
            progress=False, group_by="ticker", threads=8, timeout=12
        )
        if raw is None or raw.empty:
            return out
        if len(tkrs) == 1:
            dfc = _sanitize_5m_df(raw, tkrs[0])
            if not dfc.empty:
                out[tkrs[0]] = _fix_ist_df(process_5m_data(dfc))
        elif isinstance(raw.columns, pd.MultiIndex):
            lvl0 = set(raw.columns.get_level_values(0))
            for t in tkrs:
                if t in lvl0:
                    dfc = _sanitize_5m_df(raw[t], t)
                    if not dfc.empty:
                        out[t] = _fix_ist_df(process_5m_data(dfc))
    except Exception:
        pass
    return out


def _reconcile_ai_strat_open_rows(combined_map, processed_charts):
    """Google Sheet lo 'LIVE' ga stuck ayina trades annitini 5m candles (up to 3:15 PM) tho check chesi TGT / SL / EOD ga resolve & sync chestundi."""
    if not combined_map:
        return
    today_str = now_ist().strftime("%Y-%m-%d")
    mkt_open_now = is_market_open()
    past_315 = now_ist().time() >= dt_time(15, 15)

    open_keys = []
    missing_by_date = {}
    for k, rec in combined_map.items():
        oc_u = str(rec.get("Outcome", "") or "").upper().strip()
        st_u = str(rec.get("Status", "") or "").upper().strip()
        if (oc_u in ("TGT", "SL", "EOD")) or ("TGT HIT" in st_u) or ("SL HIT" in st_u) or ("EOD CLOSE" in st_u):
            continue
        open_keys.append(k)
        dt_s = str(rec.get("Date", "")).strip()[:10]
        ft = f"{str(rec.get('Symbol', '')).upper().strip()}.NS"
        df_ex = processed_charts.get(ft)
        has_dt = (
            df_ex is not None and not df_ex.empty
            and isinstance(df_ex.index, pd.DatetimeIndex)
            and (df_ex.index.strftime("%Y-%m-%d") == dt_s).any()
        )
        if not has_dt and dt_s:
            missing_by_date.setdefault(dt_s, set()).add(ft)

    if not open_keys:
        return

    extra_by_date = {}
    for dt_s, fts_set in missing_by_date.items():
        extra_by_date[dt_s] = fetch_5m_for_specific_date(tuple(sorted(fts_set)), dt_s)

    resolved_by_date = {}
    for k in open_keys:
        rec = combined_map[k]
        dt_s = str(rec.get("Date", "")).strip()[:10]
        sym = str(rec.get("Symbol", "")).upper().strip()
        ft = f"{sym}.NS"
        ent = float(rec.get("Entry", 0) or 0)
        sl_p = float(rec.get("SL", 0) or 0)
        tgt_p = float(rec.get("Target", 0) or 0)
        if ent <= 0 or sl_p <= 0 or tgt_p <= 0:
            continue

        df_5m = processed_charts.get(ft)
        if df_5m is None or df_5m.empty or not isinstance(df_5m.index, pd.DatetimeIndex) or not (df_5m.index.strftime("%Y-%m-%d") == dt_s).any():
            df_5m = extra_by_date.get(dt_s, {}).get(ft)
        if df_5m is None or df_5m.empty or not isinstance(df_5m.index, pd.DatetimeIndex):
            continue

        d_day = df_5m[df_5m.index.strftime("%Y-%m-%d") == dt_s]
        if d_day.empty:
            continue

        sig_mins = 600  # default 10:00 AM
        sig_tm_str = str(rec.get("Signal_Time", "") or "").strip()
        if sig_tm_str:
            try:
                tp_s = pd.to_datetime(sig_tm_str, format="%I:%M %p")
                sig_mins = tp_s.hour * 60 + tp_s.minute
            except Exception:
                try:
                    tp_s = pd.to_datetime(sig_tm_str)
                    sig_mins = tp_s.hour * 60 + tp_s.minute
                except Exception:
                    pass

        bar_mins = d_day.index.hour * 60 + d_day.index.minute
        d_post = d_day[(bar_mins > sig_mins) & (bar_mins <= 915)]
        if d_post.empty:
            d_post = d_day[bar_mins >= sig_mins]

        is_b = str(rec.get("Side", "BUY")).upper().strip() == "BUY"
        t_ts, s_ts = None, None
        if not d_post.empty:
            t_bars = d_post[d_post["High"] >= tgt_p] if is_b else d_post[d_post["Low"] <= tgt_p]
            s_bars = d_post[d_post["Low"] <= sl_p] if is_b else d_post[d_post["High"] >= sl_p]
            if not t_bars.empty:
                t_ts = t_bars.index[0]
            if not s_bars.empty:
                s_ts = s_bars.index[0]

        is_day_closed = (dt_s < today_str) or (not mkt_open_now) or past_315
        eod_p = round(float(d_post["Close"].iloc[-1]) if not d_post.empty else float(d_day["Close"].iloc[-1]), 2)

        old_oc = str(rec.get("Outcome", "")).upper().strip()
        if t_ts is not None and (s_ts is None or t_ts <= s_ts):
            new_oc, exit_p = "TGT", tgt_p
            new_st = f"🎯 TGT HIT ({pd.Timestamp(t_ts).strftime('%I:%M %p')})"
        elif s_ts is not None:
            new_oc, exit_p = "SL", sl_p
            new_st = f"🛑 SL HIT ({pd.Timestamp(s_ts).strftime('%I:%M %p')})"
        elif is_day_closed:
            new_oc, exit_p = "EOD", eod_p
            new_st = "🔒 EOD CLOSE"
        else:
            new_oc, exit_p = "LIVE", eod_p
            new_st = "🟢 LIVE" if is_b else "🔴 LIVE"

        pnl_pct = round((((exit_p - ent) / ent) * 100.0) if is_b else (((ent - exit_p) / ent) * 100.0), 2)
        rec["Exit_Price"] = round(exit_p, 2)
        rec["Status"] = new_st
        rec["Outcome"] = new_oc
        rec["PnL_Pct"] = pnl_pct

        if new_oc != old_oc or new_oc in ("TGT", "SL", "EOD"):
            resolved_by_date.setdefault(dt_s, []).append(rec)

    for dt_s, upd_list in resolved_by_date.items():
        if upd_list:
            _sync_ai_strat_to_sheet(dt_s, upd_list)
def render_ai_strategy_analytics_terminal(df_all_stocks, processed_charts, sniper_cached_res, view_mode="Heat Map", show_crosshair=False, show_vol=False):
    """5m Alert Terminal style lo AI Predictions Strategies anni SL/TGT/Profitability Tables & Charts."""
    # 1-click single row delete handler
    if "del_ai_row" in st.query_params:
        _del_raw = str(st.query_params["del_ai_row"])
        st.query_params.clear()
        _parts = _del_raw.split("|", 2)
        if len(_parts) == 3:
            _delete_ai_strat_from_sheet(_parts[0], _parts[1], _parts[2])
            st.toast(f"🗑️ Deleted {_parts[2]} ({_parts[1]}) from AI_Strategy_Tracker!", icon="✅")
            st.rerun()
    c_top1, c_top2, c_top3, c_top4, c_top5 = st.columns([1.85, 0.90, 0.90, 0.90, 0.85])
    with c_top1:
        st.markdown(
            "<div style='font-size:14.5px; font-weight:800; color:#ffd700; padding-top:4px;'>"
            "📊 AI PREDICTIONS — STRATEGY PROFIT & SL/TGT ANALYTICS</div>",
            unsafe_allow_html=True
        )
    with c_top2:
        univ_pick = st.selectbox(
            "Universe",
            ["F&O + Nifty 50", "Mid Cap 150", "Small Cap 250"],
            index=0,
            key="ai_an_univ_sel",
            label_visibility="collapsed"
        )
    with c_top3:
        period_mode = st.selectbox(
            "Period",
            ["📅 Single Day", "📆 Last 7 Days", "📆 Last 15 Days", "📆 Last 30 Days", "📊 All History"],
            index=0,
            key="ai_an_period_sel",
            label_visibility="collapsed"
        )
    with c_top4:
        cap_per_trade = st.selectbox(
            "Capital/Trade",
            [50000, 100000, 200000, 500000],
            index=1,
            format_func=lambda x: f"₹{x:,} / trade",
            key="ai_an_cap_sel",
            label_visibility="collapsed"
        )
    with c_top5:
        force_resave = st.button("🔄 Refresh & Save", key="ai_an_force_btn", width="stretch")
        if force_resave:
            _SS["ai_strat_sheet_sig"] = None
            _SS.pop("ai_strat_deleted_dates", None)
            load_ai_strat_history.clear()

    # Select universe & ensure 5m data is loaded
    if univ_pick == "Mid Cap 150":
        u_set = set(MIDCAP_150)
    elif univ_pick == "Small Cap 250":
        u_set = set(SMALLCAP_250)
    else:
        u_set = set(NIFTY_50 + FNO_STOCKS)

    df_u = df_all_stocks[df_all_stocks["T"].isin(u_set)].copy()
    miss_5m = [ft for ft in df_u["Fetch_T"].tolist() if ft not in processed_charts or processed_charts[ft].empty]
    if miss_5m:
        extra_5m = fetch_cached_5m_data(miss_5m[:120])
        if not extra_5m.empty:
            for mft in miss_5m[:120]:
                try:
                    raw_m = extra_5m[mft] if isinstance(extra_5m.columns, pd.MultiIndex) else extra_5m
                    processed_charts[mft] = _fix_ist_df(process_5m_data(raw_m))
                except Exception:
                    pass

    
    live_eval, latest_sess_dt = evaluate_all_ai_strategies_session(df_u, processed_charts, sniper_cached_res)
    if force_resave and live_eval and latest_sess_dt:
        _sync_ai_strat_to_sheet(latest_sess_dt, live_eval, force=True)
        st.toast("✅ AI Strategy Stats recalculated & saved to Google Sheet!", icon="📊")
    df_hist = load_ai_strat_history()

    # Merge historical Google Sheet records + live evaluated session records
    combined_map = {}
    if not df_hist.empty:
        for _, r in df_hist.iterrows():
            dt_s = str(r.get("Date", "")).strip()[:10]
            st_s = str(r.get("Strategy", "")).strip()
            sy_s = str(r.get("Symbol", "")).strip().upper()
            if not dt_s or not st_s or not sy_s:
                continue
            combined_map[(dt_s, st_s, sy_s)] = {
                "Date": dt_s,
                "Signal_Time": str(r.get("Signal_Time", "-")),
                "Strategy": st_s,
                "Symbol": sy_s,
                "Side": str(r.get("Side", "BUY")).upper(),
                "Entry": float(r.get("Entry", 0) or 0),
                "SL": float(r.get("SL", 0) or 0),
                "Target": float(r.get("Target", 0) or 0),
                "Exit_Price": float(r.get("Exit_Price", 0) or 0),
                "Status": str(r.get("Status", "")),
                "Outcome": str(r.get("Outcome", "")),
                "PnL_Pct": float(r.get("PnL_Pct", 0.0) or 0.0),
            }

    _del_dates = _SS.get("ai_strat_deleted_dates", set())
    for rec in live_eval:
        if rec["Date"] in _del_dates:
            continue
        k_rec = (rec["Date"], rec["Strategy"], rec["Symbol"])
        if k_rec not in combined_map:
            combined_map[k_rec] = rec

    
    _reconcile_ai_strat_open_rows(combined_map, processed_charts)
    all_recs = list(combined_map.values())
    if not all_recs:
        st.info("ℹ️ Prastutam AI Predictions strategies lo evaluate cheyadaniki 5m signals levu (10:00 AM – 2:00 PM window lo signals generate avtayi).")
        return

    avail_dates = sorted(list(set(x["Date"] for x in all_recs)), reverse=True)
    default_date = latest_sess_dt if latest_sess_dt in avail_dates else avail_dates[0]

    sel_date = default_date
    if period_mode == "📅 Single Day":
        d_col1, d_col2 = st.columns([3.2, 0.8], gap="small")
        with d_col1:
            sel_date = st.selectbox(
                "📅 Select Trading Date:",
                avail_dates,
                index=avail_dates.index(default_date) if default_date in avail_dates else 0,
                key="ai_an_date_sel",
                label_visibility="collapsed"
            )
        with d_col2:
            if st.button(f"🗑️ Clear {sel_date}", key="btn_del_ai_date", width="stretch", help=f"Delete all AI Strategy rows for {sel_date}"):
                _delete_ai_strat_from_sheet(sel_date)
                st.toast(f"🗑️ Cleared all rows for {sel_date} from AI_Strategy_Tracker!", icon="✅")
                st.rerun()
        filtered = [x for x in all_recs if x["Date"] == sel_date]
        period_lbl = f"{sel_date} (Single Day)"
    elif period_mode == "📊 All History":
        filtered = list(all_recs)
        period_lbl = "All Saved History"
    else:
        days_back = 7 if "7 Days" in period_mode else (15 if "15 Days" in period_mode else 30)
        cutoff = now_ist().date() - pd.Timedelta(days=days_back)
        filtered = [
            x for x in all_recs
            if pd.notna(pd.to_datetime(x["Date"], errors="coerce"))
            and pd.to_datetime(x["Date"]).date() >= cutoff
        ]
        period_lbl = f"Last {days_back} Days"

    if not filtered:
        st.info("Ee period lo records levu.")
        return

    # Compute exact Gross P&L, NSE Charges & Net P&L per trade
    norm_recs = []
    for r in filtered:
        d_r = dict(r)
        ent = float(d_r["Entry"] or 0)
        pnl_pct = float(d_r["PnL_Pct"] or 0)
        qty = max(1, int(cap_per_trade // ent)) if ent > 0 else 0
        if qty > 0 and ent > 0:
            ent_val = qty * ent
            gross_rs = ent_val * (pnl_pct / 100.0)
            if d_r["Side"] == "BUY":
                buy_v, sell_v = ent_val, max(0.0, ent_val + gross_rs)
            else:
                sell_v, buy_v = ent_val, max(0.0, ent_val - gross_rs)
            chg_rs = _calc_intraday_charges(buy_v, sell_v)
            net_rs = gross_rs - chg_rs
        else:
            gross_rs = chg_rs = net_rs = 0.0

        d_r["_qty"] = qty
        d_r["_gross"] = gross_rs
        d_r["_charges"] = chg_rs
        d_r["_net"] = net_rs
        norm_recs.append(d_r)

    def _render_ai_kpi_strip(recs_list, lbl_title, lbl_sub):
        _tn = len(recs_list)
        _tgt = sum(1 for x in recs_list if x["Outcome"] == "TGT" or "TGT HIT" in x["Status"])
        _sl = sum(1 for x in recs_list if x["Outcome"] == "SL" or "SL HIT" in x["Status"])
        _eod = sum(1 for x in recs_list if x["Outcome"] == "EOD")
        _lv = max(0, _tn - _tgt - _sl - _eod)
        _cl = _tgt + _sl
        _wr = (_tgt / _cl * 100.0) if _cl > 0 else 0.0
        _gr = sum(x["_gross"] for x in recs_list)
        _cg = sum(x["_charges"] for x in recs_list)
        _nt = sum(x["_net"] for x in recs_list)
        _gp = sum(x["_net"] for x in recs_list if x["_net"] > 0)
        _gl = abs(sum(x["_net"] for x in recs_list if x["_net"] < 0))
        _pf = round(_gp / _gl, 2) if _gl > 0 else (9.99 if _gp > 0 else 0.0)

        _k1, _k2, _k3, _k4, _k5 = st.columns(5)
        _k1.metric(lbl_title, f"{_tn}", delta=lbl_sub)
        _k2.metric("🎯 Target Hit", f"{_tgt}", delta=f"Win Rate: {_wr:.0f}%" if _cl > 0 else "Running")
        _k3.metric("🛑 SL Hit", f"{_sl}", delta=f"Profit Factor: {_pf:.2f}x")
        _k4.metric("🔒 EOD / ⚡ Live", f"{_eod} / {_lv}")
        _k5.metric(
            "💰 Net P&L (After Charges)",
            f"₹{_nt:+,.0f}",
            delta=f"Gross: ₹{_gr:+,.0f} | Fees: -₹{_cg:,.0f}"
        )

    # Overall stats (used in Heat Map charts & Leaderboard total row)
    tot_n = len(norm_recs)
    tgt_n = sum(1 for x in norm_recs if x["Outcome"] == "TGT" or "TGT HIT" in x["Status"])
    sl_n = sum(1 for x in norm_recs if x["Outcome"] == "SL" or "SL HIT" in x["Status"])
    eod_n = sum(1 for x in norm_recs if x["Outcome"] == "EOD")
    live_n = max(0, tot_n - tgt_n - sl_n - eod_n)
    cl_n = tgt_n + sl_n
    wr_all = (tgt_n / cl_n * 100.0) if cl_n > 0 else 0.0
    tot_gross = sum(x["_gross"] for x in norm_recs)
    tot_chg = sum(x["_charges"] for x in norm_recs)
    tot_net = sum(x["_net"] for x in norm_recs)
    gp_all = sum(x["_net"] for x in norm_recs if x["_net"] > 0)
    gl_all = abs(sum(x["_net"] for x in norm_recs if x["_net"] < 0))
    pf_all = round(gp_all / gl_all, 2) if gl_all > 0 else (9.99 if gp_all > 0 else 0.0)

    # Aggregate Strategy-Wise Leaderboard
    st_map = {}
    for x in norm_recs:
        s_name = x["Strategy"]
        g = st_map.setdefault(s_name, {
            "Strategy": s_name, "Total": 0, "TGT": 0, "SL": 0, "EOD": 0, "LIVE": 0,
            "Gross": 0.0, "Charges": 0.0, "Net": 0.0, "WinSum": 0.0, "LossSum": 0.0
        })
        g["Total"] += 1
        if x["Outcome"] == "TGT" or "TGT HIT" in x["Status"]:
            g["TGT"] += 1
        elif x["Outcome"] == "SL" or "SL HIT" in x["Status"]:
            g["SL"] += 1
        elif x["Outcome"] == "EOD":
            g["EOD"] += 1
        else:
            g["LIVE"] += 1
        g["Gross"] += x["_gross"]
        g["Charges"] += x["_charges"]
        g["Net"] += x["_net"]
        if x["_net"] > 0:
            g["WinSum"] += x["_net"]
        elif x["_net"] < 0:
            g["LossSum"] += abs(x["_net"])

    strat_rows = []
    for g in st_map.values():
        cl = g["TGT"] + g["SL"]
        g["WinRate"] = round((g["TGT"] / cl) * 100.0, 1) if cl > 0 else 0.0
        g["PF"] = round(g["WinSum"] / g["LossSum"], 2) if g["LossSum"] > 0 else (9.99 if g["WinSum"] > 0 else 0.0)
        strat_rows.append(g)

    strat_rows.sort(key=lambda r: (r["Net"], r["WinRate"], r["TGT"]), reverse=True)

    # =========================================================
    # 📈 MODE 1A: CHART VIEW (SELECTED STRATEGY KPI + LOCKED CHARTS)
    # =========================================================
    if view_mode == "Chart 📈":
        _ch_dates = sorted(list(set(x["Date"] for x in norm_recs)), reverse=True)
        if not _ch_dates:
            st.info("Ee period lo charts chupinchadaniki saved signals levu.")
            return

        if period_mode == "📅 Single Day":
            chart_date = sel_date
            fc1, fc2, fc3, fc4 = st.columns([1.4, 0.9, 0.8, 0.7], gap="small")
        else:
            _ai_dt_opts = [f"📅 All Dates ({len(_ch_dates)} Days)"] + _ch_dates
            fc0, fc1, fc2, fc3, fc4 = st.columns([1.05, 1.20, 0.80, 0.70, 0.65], gap="small")
            with fc0:
                chart_date = st.selectbox("📅 Chart Date", _ai_dt_opts, index=0, key="ai_an_ch_dt_v2")

        _strat_opts_ch = [r["Strategy"] for r in strat_rows] + ["All Strategies (Unique Stocks)"]
        with fc1:
            ch_strat = st.selectbox("🎯 Strategy (Ranked #1 First)", _strat_opts_ch, index=0, key="ai_an_ch_st")
        with fc2:
            ch_out = st.selectbox("Outcome", ["All Outcomes", "🎯 TGT Hit Only", "🛑 SL Hit Only", "🔒 EOD / Live"], key="ai_an_ch_out")
        with fc3:
            ch_side = st.selectbox("Side", ["All Sides", "🟢 BUY", "🔴 SELL"], key="ai_an_ch_side")
        with fc4:
            ch_limit = st.selectbox("Limit", [16, 24, 36, 48, 80], index=1, format_func=lambda n: f"Top {n}", key="ai_an_ch_lim")

        _dates_to_show = _ch_dates if str(chart_date).startswith("📅 All Dates") else [str(chart_date).strip()[:10]]

        # Selected Strategy KPI Strip (Shows exact Stocks, TGT Hit, SL Hit, EOD/Live & Net P&L for chosen Strategy)
        _kpi_pool = [x for x in norm_recs if x["Date"] in _dates_to_show]
        if ch_strat != "All Strategies (Unique Stocks)":
            _kpi_pool = [x for x in _kpi_pool if x["Strategy"] == ch_strat]
            _kpi_title = f"⚡ {ch_strat}"
            _kpi_sub = f"Side: {ch_side}"
        else:
            _kpi_title = "⚡ All Strategies Signals"
            _kpi_sub = f"{len(set(x['Strategy'] for x in _kpi_pool))} Strategies"
        if ch_side == "🟢 BUY":
            _kpi_pool = [x for x in _kpi_pool if x["Side"] == "BUY"]
        elif ch_side == "🔴 SELL":
            _kpi_pool = [x for x in _kpi_pool if x["Side"] == "SELL"]
        _render_ai_kpi_strip(_kpi_pool, _kpi_title, _kpi_sub)
        lu_all = df_all_stocks.drop_duplicates(subset=["T"]).set_index("T").to_dict("index") if (df_all_stocks is not None and not df_all_stocks.empty) else {}
        total_rendered = 0

        for _cur_dt in _dates_to_show:
            rem_slots = ch_limit - total_rendered
            if rem_slots <= 0:
                break

            day_recs = [x for x in norm_recs if x["Date"] == _cur_dt]
            if ch_strat != "All Strategies (Unique Stocks)":
                day_recs = [x for x in day_recs if x["Strategy"] == ch_strat]
            if ch_out == "🎯 TGT Hit Only":
                day_recs = [x for x in day_recs if x["Outcome"] == "TGT" or "TGT HIT" in x["Status"]]
            elif ch_out == "🛑 SL Hit Only":
                day_recs = [x for x in day_recs if x["Outcome"] == "SL" or "SL HIT" in x["Status"]]
            elif ch_out == "🔒 EOD / Live":
                day_recs = [x for x in day_recs if x["Outcome"] in ("EOD", "LIVE")]
            if ch_side == "🟢 BUY":
                day_recs = [x for x in day_recs if x["Side"] == "BUY"]
            elif ch_side == "🔴 SELL":
                day_recs = [x for x in day_recs if x["Side"] == "SELL"]

            if not day_recs:
                continue

            if ch_strat == "All Strategies (Unique Stocks)":
                def _tm_sort(rec):
                    try:
                        tp = pd.to_datetime(str(rec.get("Signal_Time", "10:00 AM")).strip(), format="%I:%M %p")
                        return (tp.hour * 60 + tp.minute, -float(rec.get("_net", 0.0)))
                    except Exception:
                        return (999, -float(rec.get("_net", 0.0)))
                day_recs.sort(key=_tm_sort)
                _uniq_map, _strat_cnt_map = {}, {}
                for rec in day_recs:
                    sy = rec["Symbol"]
                    _strat_cnt_map[sy] = _strat_cnt_map.get(sy, 0) + 1
                    if sy not in _uniq_map:
                        _uniq_map[sy] = rec
                day_recs = list(_uniq_map.values())
            else:
                _strat_cnt_map = {}
                day_recs.sort(key=lambda r: float(r.get("_net", 0.0)), reverse=True)

            day_recs = day_recs[:rem_slots]
            req_fts = [f"{r['Symbol']}.NS" for r in day_recs]

            ai_ch_dict = {}
            missing_dt_fts = []
            for ft in req_fts:
                df_ex = processed_charts.get(ft)
                if df_ex is not None and not df_ex.empty and isinstance(df_ex.index, pd.DatetimeIndex):
                    if (df_ex.index.strftime("%Y-%m-%d") == _cur_dt).any():
                        ai_ch_dict[ft] = df_ex
                        continue
                missing_dt_fts.append(ft)

            if missing_dt_fts:
                fetched_hist = fetch_5m_for_specific_date(tuple(missing_dt_fts), _cur_dt)
                ai_ch_dict.update(fetched_hist)

            buy_chart_rows, sell_chart_rows = [], []
            for r in day_recs:
                sym = r["Symbol"]
                ft = f"{sym}.NS"
                df_d = ai_ch_dict.get(ft)
                if df_d is None or df_d.empty:
                    continue
                day_bars = df_d[df_d.index.strftime("%Y-%m-%d") == _cur_dt]
                if day_bars.empty:
                    continue

                base_r = dict(lu_all.get(sym, {}))
                day_op = float(day_bars["Open"].iloc[0])
                day_cl = float(day_bars["Close"].iloc[-1])
                day_hi = float(day_bars["High"].max())
                day_lo = float(day_bars["Low"].min())
                day_chg_exact = ((day_cl - day_op) / day_op * 100.0) if day_op > 0 else float(r.get("PnL_Pct", 0.0))

                short_st = str(r["Strategy"]).split(" ", 1)[-1][:12]
                cnt_tag = f" ({_strat_cnt_map[sym]}S)" if _strat_cnt_map.get(sym, 1) > 1 else ""

                base_r["T"] = sym
                base_r["Fetch_T"] = ft
                base_r["P"] = day_cl
                base_r["O"] = day_op
                base_r["H"] = day_hi
                base_r["L"] = day_lo
                base_r["Day_C"] = round(day_chg_exact, 2)
                base_r["Strategy_Icon"] = f"{r['Signal_Time']} {short_st}{cnt_tag}"
                base_r["Alert_Date"] = _cur_dt
                base_r["Alert_Time"] = str(r.get("Signal_Time", "")).strip()
                base_r["Alert_Side"] = r["Side"]
                base_r["Alert_Entry"] = float(r.get("Entry", 0) or 0)
                base_r["Alert_SL"] = float(r.get("SL", 0) or 0)
                base_r["Alert_TGT"] = float(r.get("Target", 0) or 0)
                base_r["Alert_Status"] = str(r.get("Status", "")).strip()
                _oc_ai = str(r.get("Outcome", "")).upper()
                _st_ai = str(r.get("Status", "")).upper()
                _is_tgt_ai = (_oc_ai == "TGT") or ("TGT HIT" in _st_ai)
                _is_sl_ai = (_oc_ai == "SL") or ("SL HIT" in _st_ai)
                _now_ai = float(lu_all.get(sym, {}).get("P", day_cl) or day_cl) if _cur_dt == now_ist().strftime("%Y-%m-%d") else day_cl
                base_r["Alert_Outcome"] = "TGT" if _is_tgt_ai else ("SL" if _is_sl_ai else _oc_ai)
                base_r["Alert_Exit"] = float(r.get("Target", 0) or 0) if _is_tgt_ai else (float(r.get("SL", 0) or 0) if _is_sl_ai else float(r.get("Exit_Price", day_cl) or day_cl))
                base_r["Alert_Now"] = _now_ai
                base_r["Alert_Qty"] = int(r.get("_qty", 0) or 0)
                base_r["Alert_PnL_Rs"] = float(r.get("_net", 0.0) or 0.0)
                base_r["Alert_PnL_Pct"] = float(r.get("PnL_Pct", 0.0) or 0.0)

                if r["Side"] == "BUY":
                    buy_chart_rows.append(base_r)
                else:
                    sell_chart_rows.append(base_r)

            if buy_chart_rows:
                total_rendered += len(buy_chart_rows)
                st.markdown(f"<div style='font-size:15px; font-weight:bold; margin:8px 0 4px 0; color:#3fb950;'>🟢 BUY Locked Charts — {_cur_dt} ({ch_strat})</div>", unsafe_allow_html=True)
                render_chart_grid(pd.DataFrame(buy_chart_rows), True, f"ai_an_chart_b_{_cur_dt}", "Intraday (5m)", ai_ch_dict, show_crosshair, show_vol)
            if sell_chart_rows:
                total_rendered += len(sell_chart_rows)
                st.markdown(f"<div style='font-size:15px; font-weight:bold; margin:10px 0 4px 0; color:#f85149;'>🔴 SELL Locked Charts — {_cur_dt} ({ch_strat})</div>", unsafe_allow_html=True)
                render_chart_grid(pd.DataFrame(sell_chart_rows), True, f"ai_an_chart_s_{_cur_dt}", "Intraday (5m)", ai_ch_dict, show_crosshair, show_vol)

        if total_rendered == 0:
            st.warning("⚠️ Selected filter / date ki 5m candle data dorkaledu (yfinance 5m history usually last ~55–60 rojulu matrame untundi).")
        return
    _render_ai_kpi_strip(norm_recs, "⚡ Total Strategy Signals", f"{len(set(x['Strategy'] for x in norm_recs))} Strategies")
    # =========================================================
    # 📊 ROW 1 CHARTS: STRATEGY NET P&L + TGT vs SL + OUTCOMES DONUT
    # =========================================================
    ch1, ch2, ch3 = st.columns([1.35, 1.25, 0.85], gap="small")

    with ch1:
        s_asc = list(reversed(strat_rows))
        fig_pnl = go.Figure(go.Bar(
            x=[round(r["Net"], 0) for r in s_asc],
            y=[r["Strategy"] for r in s_asc],
            orientation="h",
            marker_color=["#22c55e" if r["Net"] >= 0 else "#ef4444" for r in s_asc],
            text=[f"₹{r['Net']:+,.0f} ({r['WinRate']:.0f}% WR)" for r in s_asc],
            textposition="auto",
            textfont=dict(size=9.5, color="#ffffff"),
            hovertemplate="<b>%{y}</b><br>Net P&L: ₹%{x:+,.0f}<extra></extra>"
        ))
        fig_pnl.add_vline(x=0, line_dash="dot", line_color="#475569", line_width=1)
        fig_pnl.update_layout(
            title=dict(text=f"🏆 Strategy-Wise Net P&L — {period_lbl}", font=dict(size=12.5, color="#ffd700")),
            height=290, margin=dict(l=8, r=10, t=34, b=20),
            paper_bgcolor="#0d1117", plot_bgcolor="#0b0e14",
            xaxis=dict(showgrid=True, gridcolor="#1e293b", tickprefix="₹", tickfont=dict(color="#9ca3af", size=9.5)),
            yaxis=dict(showgrid=False, tickfont=dict(color="#e6edf3", size=9.5))
        )
        st.plotly_chart(fig_pnl, use_container_width=True, key=f"ai_st_pnl_{period_mode}_{univ_pick}_{cap_per_trade}", config={"displayModeBar": False})

    with ch2:
        fig_cnt = go.Figure()
        fig_cnt.add_trace(go.Bar(
            name="🎯 TGT Hit",
            x=[r["Strategy"].split(" ", 1)[-1][:14] for r in strat_rows],
            y=[r["TGT"] for r in strat_rows],
            marker_color="#22c55e",
            text=[r["TGT"] for r in strat_rows],
            textposition="outside",
            textfont=dict(size=9.5, color="#4ade80")
        ))
        fig_cnt.add_trace(go.Bar(
            name="🛑 SL Hit",
            x=[r["Strategy"].split(" ", 1)[-1][:14] for r in strat_rows],
            y=[r["SL"] for r in strat_rows],
            marker_color="#ef4444",
            text=[r["SL"] for r in strat_rows],
            textposition="outside",
            textfont=dict(size=9.5, color="#f87171")
        ))
        fig_cnt.update_layout(
            barmode="group",
            title=dict(text="🎯 TGT Hit vs 🛑 SL Hit (Strategy-Wise)", font=dict(size=12.5, color="#38bdf8")),
            height=290, margin=dict(l=6, r=6, t=34, b=42),
            paper_bgcolor="#0d1117", plot_bgcolor="#0b0e14",
            legend=dict(orientation="h", y=1.02, x=0, font=dict(size=9.5, color="#c9d1d9")),
            xaxis=dict(showgrid=False, tickangle=-25, tickfont=dict(color="#c9d1d9", size=9)),
            yaxis=dict(showgrid=True, gridcolor="#1e293b", tickfont=dict(color="#9ca3af", size=9.5))
        )
        st.plotly_chart(fig_cnt, use_container_width=True, key=f"ai_st_cnt_{period_mode}_{univ_pick}_{cap_per_trade}", config={"displayModeBar": False})

    with ch3:
        o_l, o_v, o_c = [], [], []
        for lb, vl, cl_h in [
            ("🎯 TGT Hit", tgt_n, "#22c55e"),
            ("🛑 SL Hit", sl_n, "#ef4444"),
            ("🔒 EOD Close", eod_n, "#a855f7"),
            ("⚡ Live", live_n, "#38bdf8"),
        ]:
            if vl > 0:
                o_l.append(lb); o_v.append(vl); o_c.append(cl_h)
        fig_dn = go.Figure(go.Pie(
            labels=o_l, values=o_v, hole=0.60,
            marker=dict(colors=o_c, line=dict(color="#0d1117", width=2)),
            textinfo="value", textfont=dict(size=11, color="#ffffff"),
            hovertemplate="<b>%{label}</b>: %{value} (%{percent})<extra></extra>"
        ))
        fig_dn.update_layout(
            title=dict(text="📊 Overall Outcomes", font=dict(size=12.5, color="#4ade80")),
            height=290, margin=dict(l=4, r=4, t=34, b=20),
            paper_bgcolor="#0d1117", plot_bgcolor="#0b0e14",
            legend=dict(orientation="h", y=-0.08, x=0, font=dict(size=9.5, color="#c9d1d9")),
            annotations=[dict(text=f"<b>{wr_all:.0f}%</b><br>Win Rate", x=0.5, y=0.5, showarrow=False, font=dict(size=12, color="#e6edf3"))]
        )
        st.plotly_chart(fig_dn, use_container_width=True, key=f"ai_st_dn_{period_mode}_{univ_pick}_{cap_per_trade}", config={"displayModeBar": False})

    # =========================================================
    # 🏆 TABLE 1: STRATEGY RANKING LEADERBOARD (MOST PROFITABLE FIRST)
    # =========================================================
    lb_html = ""
    for rk, r in enumerate(strat_rows, start=1):
        bg = "row-dark" if rk % 2 == 1 else "row-light"
        rk_b = "🏆 1" if rk == 1 else f"{rk}"
        g_col = "text-green" if r["Gross"] >= 0 else "text-red"
        n_col = "text-green" if r["Net"] >= 0 else "text-red"
        wr_col = "#3fb950" if r["WinRate"] >= 55 else ("#ffd700" if r["WinRate"] >= 40 else "#f85149")
        lb_html += (
            f"<tr class='{bg}'>"
            f"<td><b>{rk_b}</b></td>"
            f"<td class='t-symbol' style='text-align:left;color:#ffffff;'>{_html.escape(r['Strategy'])}</td>"
            f"<td><b>{r['Total']}</b></td>"
            f"<td style='color:#3fb950;font-weight:bold;'>{r['TGT']}</td>"
            f"<td style='color:#f85149;font-weight:bold;'>{r['SL']}</td>"
            f"<td style='color:#a371f7;'>{r['EOD'] + r['LIVE']}</td>"
            f"<td style='color:{wr_col};font-weight:bold;'>{r['WinRate']:.1f}%</td>"
            f"<td style='color:#38bdf8;font-weight:bold;'>{r['PF']:.2f}x</td>"
            f"<td class='{g_col}'>₹{r['Gross']:+,.0f}</td>"
            f"<td style='color:#f59e0b;'>-₹{r['Charges']:,.0f}</td>"
            f"<td class='{n_col}' style='font-size:12.5px;'>₹{r['Net']:+,.0f}</td>"
            f"</tr>"
        )

    st.markdown(
        "<table class='term-table' style='table-layout:auto;width:100%;'><thead>"
        f"<tr><th colspan='11' class='term-head-swing' style='background:#1e3a5f;'>🏆 AI PREDICTIONS STRATEGY LEADERBOARD — {period_lbl} (RANKED BY NET PROFIT)</th></tr>"
        "<tr style='background:#21262d;'>"
        "<th>RANK</th><th style='text-align:left;'>STRATEGY</th><th>STOCKS</th>"
        "<th style='color:#3fb950;'>🎯 TGT</th><th style='color:#f85149;'>🛑 SL</th>"
        "<th style='color:#a371f7;'>EOD/LIVE</th><th>WIN RATE</th><th>PROFIT FACTOR</th>"
        "<th>GROSS P&L</th><th style='color:#f59e0b;'>CHARGES</th><th>NET P&L (₹)</th>"
        "</tr></thead><tbody>"
        + lb_html
        + f"<tr class='port-total'><td colspan='2' style='text-align:right;padding-right:10px;'>ALL STRATEGIES TOTAL:</td>"
          f"<td>{tot_n}</td><td style='color:#3fb950;'>{tgt_n}</td><td style='color:#f85149;'>{sl_n}</td>"
          f"<td>{eod_n + live_n}</td><td>{wr_all:.1f}%</td><td>{pf_all:.2f}x</td>"
          f"<td class='{'text-green' if tot_gross >= 0 else 'text-red'}'>₹{tot_gross:+,.0f}</td>"
          f"<td style='color:#f59e0b;'>-₹{tot_chg:,.0f}</td>"
          f"<td class='{'text-green' if tot_net >= 0 else 'text-red'}'>₹{tot_net:+,.0f}</td></tr>"
        + "</tbody></table>",
        unsafe_allow_html=True
    )

    # =========================================================
    # 📋 TABLE 2: FILTERABLE STOCK-WISE SL / TGT LEDGER
    # =========================================================
    f1, f2, f3 = st.columns([1.4, 0.8, 0.8])
    with f1:
        st_filter = st.selectbox("Filter by Strategy:", ["All Strategies"] + [r["Strategy"] for r in strat_rows], key="ai_an_st_flt")
    with f2:
        out_filter = st.selectbox("Filter by Outcome:", ["All Outcomes", "🎯 TGT Hit Only", "🛑 SL Hit Only", "🔒 EOD / Live"], key="ai_an_out_flt")
    with f3:
        side_filter = st.selectbox("Filter by Side:", ["All Sides", "🟢 BUY", "🔴 SELL"], key="ai_an_side_flt")

    ledger = list(norm_recs)
    if st_filter != "All Strategies":
        ledger = [x for x in ledger if x["Strategy"] == st_filter]
    if out_filter == "🎯 TGT Hit Only":
        ledger = [x for x in ledger if x["Outcome"] == "TGT" or "TGT HIT" in x["Status"]]
    elif out_filter == "🛑 SL Hit Only":
        ledger = [x for x in ledger if x["Outcome"] == "SL" or "SL HIT" in x["Status"]]
    elif out_filter == "🔒 EOD / Live":
        ledger = [x for x in ledger if x["Outcome"] in ("EOD", "LIVE")]
    if side_filter == "🟢 BUY":
        ledger = [x for x in ledger if x["Side"] == "BUY"]
    elif side_filter == "🔴 SELL":
        ledger = [x for x in ledger if x["Side"] == "SELL"]

    ledger.sort(key=lambda x: (x["Date"], x["_net"]), reverse=True)
    is_multi = (period_mode != "📅 Single Day")

    led_html = ""
    for i, x in enumerate(ledger):
        bg = "row-dark" if i % 2 == 0 else "row-light"
        s_col = "text-green" if x["Side"] == "BUY" else "text-red"
        p_col = "text-green" if x["_net"] >= 0 else "text-red"
        if x["Outcome"] == "TGT": st_c = "#3fb950"
        elif x["Outcome"] == "SL": st_c = "#f85149"
        elif x["Outcome"] == "EOD": st_c = "#a371f7"
        else: st_c = "#38bdf8"
        dt_td = f"<td style='color:#79c0ff;'>{x['Date']}</td>" if is_multi else ""

        _row_key = f"{x['Date']}|{x['Strategy']}|{x['Symbol']}"
        del_ai_href = f"?del_ai_row={urllib.parse.quote(_row_key)}"
        led_html += (
            f"<tr class='{bg}'>"
            f"{dt_td}"
            f"<td style='color:#ffd700;font-weight:bold;'>{x['Signal_Time']}</td>"
            f"<td style='text-align:left;color:#c9d1d9;'>{_html.escape(x['Strategy'])}</td>"
            f"<td class='t-symbol'><a href='?grid_sym={x['Symbol']}.NS' target='_self'>{x['Symbol']} 📌</a></td>"
            f"<td class='{s_col}'>{x['Side']}</td>"
            f"<td>₹{x['Entry']:.2f}</td>"
            f"<td style='color:#f85149;font-weight:bold;'>₹{x['SL']:.2f}</td>"
            f"<td style='color:#3fb950;font-weight:bold;'>₹{x['Target']:.2f}</td>"
            f"<td style='color:#ffd700;'>₹{x['Exit_Price']:.2f}</td>"
            f"<td style='color:{st_c};font-weight:bold;font-size:10.5px;'>{x['Status']}</td>"
            f"<td class='{p_col}'>{x['PnL_Pct']:+.2f}%</td>"
            f"<td style='color:#f59e0b;'>-₹{x['_charges']:,.0f}</td>"
            f"<td class='{p_col}'>₹{x['_net']:+,.0f}</td>"
            f"<td><a href='{del_ai_href}' target='_self' title='Delete {x['Symbol']}' style='color:#f85149;border:none;font-size:13px;'>🗑️</a></td>"
            f"</tr>"
        )

    dt_th = "<th>DATE</th>" if is_multi else ""
    cspan = 14 if is_multi else 13
    st.markdown(
        "<table class='term-table' style='table-layout:auto;width:100%;'><thead>"
        f"<tr><th colspan='{cspan}' class='term-head-port' style='background:#0f2942;'>📋 STOCK-WISE SL / TGT LEDGER ({len(ledger)} TRADES)</th></tr>"
        "<tr style='background:#21262d;'>"
        f"{dt_th}<th>TIME</th><th style='text-align:left;'>STRATEGY</th><th style='text-align:left;'>STOCK</th>"
        "<th>SIDE</th><th>ENTRY</th><th style='color:#f85149;'>🛑 SL</th><th style='color:#3fb950;'>🎯 TGT</th>"
        "<th>EXIT / LTP</th><th>STATUS</th><th>P&L %</th><th style='color:#f59e0b;'>CHARGES</th><th>NET P&L (₹)</th><th>DEL</th>"
        "</tr></thead><tbody>" + led_html + "</tbody></table>",
        unsafe_allow_html=True
    )
# =========================================================
# 🏆 LEGENDARY STRATEGY — SWING PROFIT, SL/TGT & GOOGLE SHEET ANALYTICS
# =========================================================
_LEG_COLS = [
    "Entry_Date", "Strategy", "Symbol", "Side",
    "Entry", "SL", "Target", "Live_LTP", "Exit_Date",
    "Days_Held", "Status", "Outcome", "PnL_Pct"
]


@st.cache_resource(show_spinner=False)
def init_leg_strat_sheet():
    """Trading_DB Google Sheet lo Legendary_Swing_Tracker tab auto-create/connect chestundi."""
    try:
        sh = port_ws.spreadsheet
        try:
            ws = sh.worksheet("Legendary_Swing_Tracker")
        except Exception:
            ws = sh.add_worksheet(title="Legendary_Swing_Tracker", rows=2000, cols=15)
            ws.update([_LEG_COLS])
        return ws
    except Exception:
        return None


@st.cache_data(ttl=120, show_spinner=False)
def load_leg_strat_history():
    try:
        ws = init_leg_strat_sheet()
        if ws is None:
            return pd.DataFrame(columns=_LEG_COLS)
        recs = ws.get_all_records()
        df_h = pd.DataFrame(recs) if recs else pd.DataFrame(columns=_LEG_COLS)
        for c in _LEG_COLS:
            if c not in df_h.columns:
                df_h[c] = ""
        return df_h[_LEG_COLS]
    except Exception:
        return pd.DataFrame(columns=_LEG_COLS)


def _delete_leg_strat_from_sheet(target_date, target_strat=None, target_sym=None):
    """Legendary_Swing_Tracker Google Sheet nundi direct ga live rows delete chestundi."""
    t_date = str(target_date).strip()[:10]
    t_strat = str(target_strat).strip() if target_strat else None
    t_sym = str(target_sym).upper().strip() if target_sym else None
    try:
        ws = init_leg_strat_sheet()
        if ws is None:
            st.error("⚠️ Legendary_Swing_Tracker sheet connect avvaledu!")
            return
        vals = ws.get_all_values()
        if not vals or len(vals) <= 1:
            load_leg_strat_history.clear()
            return

        hdr = vals[0]
        keep_rows = [_LEG_COLS]
        for r in vals[1:]:
            if not r or not any(str(x).strip() for x in r):
                continue
            rd = {hdr[i]: (r[i] if i < len(r) else "") for i in range(len(hdr))}
            raw_d = str(rd.get("Entry_Date", "")).strip()
            dt_norm = raw_d[:10]
            try:
                dp = pd.to_datetime(raw_d, errors="coerce")
                if pd.notna(dp):
                    dt_norm = dp.strftime("%Y-%m-%d")
            except Exception:
                pass
            is_d = (dt_norm == t_date) or (raw_d[:10] == t_date)
            if t_sym and t_strat:
                should_del = is_d and (str(rd.get("Strategy", "")).strip() == t_strat) and (str(rd.get("Symbol", "")).upper().strip() == t_sym)
            else:
                should_del = is_d
            if not should_del:
                keep_rows.append([rd.get(c, "") for c in _LEG_COLS])

        ws.clear()
        try:
            ws.update(range_name="A1", values=keep_rows, value_input_option="RAW")
        except TypeError:
            ws.update("A1", keep_rows, value_input_option="RAW")
        load_leg_strat_history.clear()
        _SS["leg_sheet_sig"] = None
    except Exception as e:
        st.error(f"⚠️ Delete failed: {e}")


def _calc_delivery_charges(buy_val, sell_val, is_closed=True):
    """Estimated NSE Equity Delivery (CNC) charges (STT 0.1% both sides + NSE txn + SEBI + Stamp + GST + DP fee)."""
    if buy_val <= 0 or sell_val <= 0:
        return 0.0
    turnover = buy_val + sell_val
    stt = round(turnover * 0.001)
    exch_txn = turnover * 0.0000307
    sebi_fee = turnover * 0.000001
    stamp_duty = round(buy_val * 0.00015)
    gst = 0.18 * (exch_txn + sebi_fee)
    dp_fee = 15.93 if is_closed else 0.0
    return round(stt + exch_txn + sebi_fee + stamp_duty + gst + dp_fee, 2)


def _calc_leg_entry_sl_tgt(row_dict, strat_name):
    """apply_legendary_levels_to_daily_chart rules prakaram exact Swing Entry, SL & Target calculate chestundi."""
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
            raw_sl = box_bot
            rr_mult = 2.5
        elif "VCP" in strat_u:
            raw_sl = max(box_bot, entry_p - 1.5 * atr) if box_bot > 0 else (entry_p - 1.5 * atr)
            rr_mult = 2.5
        elif "HOLY GRAIL" in strat_u and ema20 > 0:
            raw_sl = ema20 - (0.5 * atr)
            rr_mult = 2.5
        elif "RSI(2)" in strat_u:
            raw_sl = entry_p - (1.5 * atr)
            rr_mult = 1.8
        elif "STAGE 2" in strat_u:
            raw_sl = (sma50 - 0.5 * atr) if (sma50 > 0 and sma50 < entry_p) else (entry_p - 2.0 * atr)
            rr_mult = 3.0
        elif "ZANGER" in strat_u:
            raw_sl = entry_p - (1.5 * atr)
            rr_mult = 3.0
        elif "KING" in strat_u or "SMA BASE" in strat_u:
            sup_ma = sma50 if (sma50 > 0 and sma50 <= entry_p * 1.02) else (sma150 if sma150 > 0 else entry_p - 1.5 * atr)
            raw_sl = sup_ma - (0.5 * atr)
            rr_mult = 2.5
        else:
            raw_sl = entry_p - (1.5 * atr)
            rr_mult = 2.5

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


def _scan_today_legendary_picks(df_univ, cap_per_strat=8):
    """Anni Legendary Swing strategies ni independent ga scan chesi top picks return chestundi."""
    if df_univ is None or df_univ.empty:
        return []
    df_f = df_univ.drop_duplicates(subset=["T"]).copy()
    has_h = (df_f["SMA200"] > 0) & (df_f["SMA150"] > 0)
    min_c1 = (df_f["P"] > df_f["SMA150"]) & (df_f["P"] > df_f["SMA200"])
    min_c2 = (df_f["SMA50"] > df_f["SMA150"]) & (df_f["SMA150"] > df_f["SMA200"])
    min_c3 = df_f["SMA200"] > df_f["SMA200_20D"]
    min_c4 = df_f["P"] > df_f["SMA50"]
    min_c5 = (df_f["P"] >= df_f["Low52W"] * 1.30) & (df_f["P"] >= df_f["High52W"] * 0.75)
    vcp_base = has_h & min_c1 & min_c2 & min_c3 & min_c4 & min_c5

    picks = []

    def _push(sub_df, strat_lbl, score_col="_lsc"):
        if sub_df is None or sub_df.empty:
            return
        for _, rr in sub_df.sort_values(by=score_col, ascending=False).head(cap_per_strat).iterrows():
            lv = _calc_leg_entry_sl_tgt(rr.to_dict(), strat_lbl)
            if lv:
                picks.append({"Strategy": strat_lbl, "Symbol": str(rr["T"]).upper().strip(), **lv})

    # 1. 🏦 Inst Accumulation
    del_res = fetch_nse_delivery_pct()
    del_map = del_res[0] if isinstance(del_res, tuple) else del_res
    ud_s = pd.to_numeric(df_f.get("UD_Vol_Ratio", 1.0), errors="coerce").fillna(1.0)
    acc_s = pd.to_numeric(df_f.get("Inst_Acc_Days", 0), errors="coerce").fillna(0).astype(int)
    pp_s = df_f["Pocket_Pivot"].fillna(False).astype(bool) if "Pocket_Pivot" in df_f.columns else pd.Series(False, index=df_f.index)
    rs20_s = pd.to_numeric(df_f.get("RS_20D", 0.0), errors="coerce").fillna(0.0)
    del_s = df_f["T"].map(lambda s: float(del_map.get(str(s).strip().upper(), 0.0))).astype(float)
    s1 = df_f[has_h & (df_f["P"] > df_f["SMA50"]) & (df_f["P"] > df_f["SMA200"]) & (df_f["Pullback_52W"] <= 22.0) & (rs20_s > 0) & (ud_s >= 1.30) & ((acc_s >= 2) | pp_s | (del_s >= 55.0))].copy()
    if not s1.empty:
        s1["_lsc"] = ud_s.loc[s1.index] * 5 + acc_s.loc[s1.index] * 2 + rs20_s.loc[s1.index] * 0.5
        _push(s1, "🏦 Inst Accumulation")

    # 2. 📈 Minervini VCP
    s2 = df_f[vcp_base].copy()
    if not s2.empty:
        s2["_lsc"] = (25.0 - s2["Pullback_52W"]) + np.where(s2["VCP_Contract"], 5, 0) + np.where(s2["VCP_Vol_Dry"], 4, 0)
        _push(s2, "📈 Minervini VCP")

    # 3. 📉 Strict VCP
    s3 = df_f[vcp_base & (df_f["VCP_Contract"] == True) & (df_f["VCP_Vol_Dry"] == True)].copy()
    if not s3.empty:
        s3["_lsc"] = 20.0 - ((s3["Box_Top20"] - s3["Box_Bot20"]) / (s3["Box_Bot20"] + 0.01) * 100)
        _push(s3, "📉 Strict VCP")

    # 4. 🧲 20-EMA Holy Grail
    s4 = df_f[has_h & (df_f["P"] > df_f["SMA50"]) & (df_f["SMA50"] > df_f["SMA150"]) & (df_f["L"] <= df_f["EMA20"] * 1.015) & (df_f["P"] >= df_f["EMA20"] * 0.995) & (df_f["Day_C"] > 0)].copy()
    if not s4.empty:
        s4["_lsc"] = s4["VolX"] * 2 + s4["Day_C"]
        _push(s4, "🧲 20-EMA Holy Grail")

    # 5. 📉 RSI(2) Connors
    s5 = df_f[has_h & (df_f["P"] > df_f["SMA200"]) & (df_f["P"] < df_f["SMA20"]) & ((df_f["RSI2"] <= 10.0) | ((df_f["RSI2"] <= 25.0) & (df_f["P"] > df_f["O"])))].copy()
    if not s5.empty:
        s5["_lsc"] = 30.0 - s5["RSI2"]
        _push(s5, "📉 RSI(2) Connors")

    # 6. 📦 Darvas Breakout & Modified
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

    # 7. 📈 Weinstein Stage 2
    s7 = df_f[has_h & (df_f["P"] > df_f["SMA150"]) & (df_f["SMA50"] > df_f["SMA150"]) & (df_f["SMA150"] > df_f["SMA150_20D"]) & (df_f["P"] <= df_f["SMA150"] * 1.20) & (df_f["P"] >= df_f["High52W"] * 0.75)].copy()
    if not s7.empty:
        s7["_lsc"] = ((s7["SMA150"] - s7["SMA150_20D"]) / (s7["SMA150_20D"] + 0.01)) * 200 + s7["VolX"]
        _push(s7, "📈 Weinstein Stage 2")

    # 8. 💥 Dan Zanger Explosion
    c_pos = (df_f["P"] - df_f["L"]) / ((df_f["H"] - df_f["L"]) + 0.001)
    s8 = df_f[has_h & (df_f["VolX"] >= 1.8) & min_c1 & min_c2 & (df_f["P"] >= df_f["High52W"] * 0.80) & (c_pos >= 0.70) & (df_f["P"] >= df_f["Box_Top20"] * 0.99)].copy()
    if not s8.empty:
        s8["_lsc"] = s8["VolX"] * 4
        _push(s8, "💥 Dan Zanger")

    # 9. 👑 King SMA Bounce
    t_50 = (df_f["L"] <= df_f["SMA50"] * 1.02) & (df_f["P"] >= df_f["SMA50"] * 0.99)
    t_150 = (df_f["L"] <= df_f["SMA150"] * 1.02) & (df_f["P"] >= df_f["SMA150"] * 0.99)
    s9 = df_f[has_h & min_c2 & (t_50 | t_150) & (df_f["Day_C"] > 0)].copy()
    if not s9.empty:
        s9["_lsc"] = s9["Day_C"] * 2 + s9["VolX"] * 2
        _push(s9, "👑 King SMA Bounce")

    # 10. 🎯 52WH Pullback & 52WL Breakdown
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


@st.cache_data(ttl=900, show_spinner=False)
def _fetch_leg_daily_ohlc_batch(syms_tuple):
    """Open swing trades ni verify cheyadaniki & Daily charts kosam 6M daily candles fetch chestundi."""
    out = {}
    tkrs = [f"{str(s).upper().strip()}.NS" for s in dict.fromkeys(syms_tuple) if str(s).strip()]
    if not tkrs:
        return out
    try:
        raw = yf.download(tkrs, period="2y", interval="1d", progress=False, group_by="ticker", threads=8, timeout=15)
        if raw is None or raw.empty:
            return out
        if len(tkrs) == 1:
            d = raw.copy()
            if isinstance(d.columns, pd.MultiIndex):
                d.columns = d.columns.get_level_values(-1)
            d = d.dropna(subset=["Open", "High", "Low", "Close"])
            if not d.empty:
                d.index = pd.to_datetime(d.index).tz_localize(None)
                d["SMA_5"] = d["Close"].rolling(5).mean()
                d["SMA_50"] = d["Close"].rolling(50).mean()
                d["SMA_150"] = d["Close"].rolling(150).mean()
                d["SMA_200"] = d["Close"].rolling(200).mean()
                out[tkrs[0]] = d
        elif isinstance(raw.columns, pd.MultiIndex):
            lvl0 = set(raw.columns.get_level_values(0))
            for t in tkrs:
                if t in lvl0:
                    d = raw[t].dropna(subset=["Open", "High", "Low", "Close"]).copy()
                    if not d.empty:
                        d.index = pd.to_datetime(d.index).tz_localize(None)
                        d["SMA_5"] = d["Close"].rolling(5).mean()
                        d["SMA_50"] = d["Close"].rolling(50).mean()
                        d["SMA_150"] = d["Close"].rolling(150).mean()
                        d["SMA_200"] = d["Close"].rolling(200).mean()
                        out[t] = d
    except Exception:
        pass
    return out


def _sync_and_evaluate_legendary_sheet(df_univ, df_all_stocks, save_new=False):
    """Existing ACTIVE swing trades ni Daily OHLC tho update chesi, kavalante today's new picks save chestundi."""
    today_dt = now_ist().date()
    today_str = today_dt.strftime("%Y-%m-%d")
    df_h = load_leg_strat_history()
    records = []
    active_pairs = set()

    if not df_h.empty:
        for _, r in df_h.iterrows():
            ed = str(r.get("Entry_Date", "")).strip()[:10]
            st_n = str(r.get("Strategy", "")).strip()
            sy_n = str(r.get("Symbol", "")).upper().strip()
            if not ed or not st_n or not sy_n:
                continue
            oc = str(r.get("Outcome", "ACTIVE")).upper().strip() or "ACTIVE"
            rec = {
                "Entry_Date": ed, "Strategy": st_n, "Symbol": sy_n,
                "Side": str(r.get("Side", "BUY")).upper().strip(),
                "Entry": float(r.get("Entry", 0) or 0),
                "SL": float(r.get("SL", 0) or 0),
                "Target": float(r.get("Target", 0) or 0),
                "Live_LTP": float(r.get("Live_LTP", 0) or 0),
                "Exit_Date": str(r.get("Exit_Date", "")).strip(),
                "Days_Held": int(float(r.get("Days_Held", 0) or 0)),
                "Status": str(r.get("Status", "🟢 ACTIVE")).strip(),
                "Outcome": oc,
                "PnL_Pct": float(r.get("PnL_Pct", 0.0) or 0.0),
            }
            records.append(rec)
            if oc == "ACTIVE":
                active_pairs.add((st_n, sy_n))

    changed = False
    if save_new:
        new_picks = _scan_today_legendary_picks(df_univ, cap_per_strat=8)
        existing_today = {(r["Entry_Date"], r["Strategy"], r["Symbol"]) for r in records}
        for pk in new_picks:
            pair = (pk["Strategy"], pk["Symbol"])
            if pair in active_pairs or (today_str, pk["Strategy"], pk["Symbol"]) in existing_today:
                continue
            records.append({
                "Entry_Date": today_str, "Strategy": pk["Strategy"], "Symbol": pk["Symbol"],
                "Side": pk["Side"], "Entry": pk["Entry"], "SL": pk["SL"], "Target": pk["Target"],
                "Live_LTP": pk["Entry"], "Exit_Date": "-", "Days_Held": 0,
                "Status": "🟢 ACTIVE (0d)" if pk["Side"] == "BUY" else "🔴 ACTIVE (0d)",
                "Outcome": "ACTIVE", "PnL_Pct": 0.0,
            })
            active_pairs.add(pair)
            changed = True

    # Evaluate all ACTIVE trades against daily OHLC candles after Entry_Date
    open_syms = tuple(sorted(list({r["Symbol"] for r in records if r["Outcome"] == "ACTIVE"})))
    daily_map = _fetch_leg_daily_ohlc_batch(open_syms) if open_syms else {}
    live_lu = df_all_stocks.drop_duplicates(subset=["T"]).set_index("T")["P"].to_dict() if (df_all_stocks is not None and not df_all_stocks.empty) else {}

    for rec in records:
        if rec["Outcome"] != "ACTIVE":
            continue
        sym = rec["Symbol"]
        is_b = (rec["Side"] == "BUY")
        ent, sl, tg = rec["Entry"], rec["SL"], rec["Target"]
        ed_ts = pd.to_datetime(rec["Entry_Date"], errors="coerce")
        if pd.isna(ed_ts) or ent <= 0:
            continue

        d_df = daily_map.get(f"{sym}.NS")
        cur_p = float(live_lu.get(sym, rec["Live_LTP"] or ent) or ent)
        hit_oc, hit_dt = None, None

        if d_df is not None and not d_df.empty:
            d_post = d_df[d_df.index.date > ed_ts.date()]
            if not d_post.empty:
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
            if hit_oc is None and float(d_df["Close"].iloc[-1]) > 0:
                cur_p = float(live_lu.get(sym, d_df["Close"].iloc[-1]) or d_df["Close"].iloc[-1])

        if hit_oc == "TGT":
            days_h = max(1, (hit_dt - ed_ts.date()).days)
            exit_s = hit_dt.strftime("%Y-%m-%d")
            pnl_p = ((tg - ent) / ent * 100.0) if is_b else ((ent - tg) / ent * 100.0)
            rec.update({
                "Live_LTP": round(tg, 2), "Exit_Date": exit_s, "Days_Held": days_h,
                "Status": f"🎯 TGT HIT ({hit_dt.strftime('%d-%b')})", "Outcome": "TGT",
                "PnL_Pct": round(pnl_p, 2)
            })
            changed = True
        elif hit_oc == "SL":
            days_h = max(1, (hit_dt - ed_ts.date()).days)
            exit_s = hit_dt.strftime("%Y-%m-%d")
            pnl_p = ((sl - ent) / ent * 100.0) if is_b else ((ent - sl) / ent * 100.0)
            rec.update({
                "Live_LTP": round(sl, 2), "Exit_Date": exit_s, "Days_Held": days_h,
                "Status": f"🛑 SL HIT ({hit_dt.strftime('%d-%b')})", "Outcome": "SL",
                "PnL_Pct": round(pnl_p, 2)
            })
            changed = True
        else:
            days_h = max(0, (today_dt - ed_ts.date()).days)
            pnl_p = ((cur_p - ent) / ent * 100.0) if is_b else ((ent - cur_p) / ent * 100.0)
            new_st = f"{'🟢' if is_b else '🔴'} ACTIVE ({days_h}d)"
            if abs(rec["Live_LTP"] - cur_p) >= 0.5 or rec["Days_Held"] != days_h:
                changed = True
            rec.update({
                "Live_LTP": round(cur_p, 2), "Days_Held": days_h,
                "Status": new_st, "PnL_Pct": round(pnl_p, 2)
            })

    sig = (len(records), tuple((r["Entry_Date"], r["Strategy"], r["Symbol"], r["Outcome"], r["Days_Held"]) for r in records))
    if changed and _SS.get("leg_sheet_sig") != sig:
        try:
            ws = init_leg_strat_sheet()
            if ws is not None:
                out_rows = [_LEG_COLS] + [[r.get(c, "") for c in _LEG_COLS] for r in records]
                ws.clear()
                try:
                    ws.update(range_name="A1", values=out_rows, value_input_option="RAW")
                except TypeError:
                    ws.update("A1", out_rows, value_input_option="RAW")
                load_leg_strat_history.clear()
                _SS["leg_sheet_sig"] = sig
        except Exception:
            pass

    return records


def render_legendary_analytics_terminal(df_all_stocks, view_mode="Heat Map", show_crosshair=False, show_vol=False, chart_timeframe="Daily Chart", processed_charts=None):
    """Legendary Swing Strategies Analytics: Google Sheet Sync + Leaderboard + Delivery Net P&L + Locked Daily Charts."""
    if "del_leg_row" in st.query_params:
        _raw = str(st.query_params["del_leg_row"])
        st.query_params.clear()
        _pts = _raw.split("|", 2)
        if len(_pts) == 3:
            _delete_leg_strat_from_sheet(_pts[0], _pts[1], _pts[2])
            st.toast(f"🗑️ Deleted {_pts[2]} ({_pts[1]}) from Legendary_Swing_Tracker!", icon="✅")
            st.rerun()

    c1, c2, c3, c4, c5 = st.columns([1.75, 0.90, 0.90, 0.85, 1.00])
    with c1:
        st.markdown(
            "<div style='font-size:14.5px; font-weight:800; color:#ffd700; padding-top:4px;'>"
            "🏆 LEGENDARY SWING — STRATEGY PROFIT & SL/TGT ANALYTICS</div>",
            unsafe_allow_html=True
        )
    with c2:
        univ_pick = st.selectbox(
            "Universe", ["F&O + Nifty 50", "Mid Cap 150", "Small Cap 250", "All NSE (500+)"],
            index=0, key="leg_an_univ_sel", label_visibility="collapsed"
        )
    with c3:
        period_mode = st.selectbox(
            "Period", ["📊 All History", "📆 Last 7 Days", "📆 Last 30 Days", "📆 Last 90 Days", "📅 Single Entry Date"],
            index=0, key="leg_an_period_sel", label_visibility="collapsed"
        )
    with c4:
        cap_per_trade = st.selectbox(
            "Capital/Trade", [50000, 100000, 200000, 500000],
            index=1, format_func=lambda x: f"₹{x:,} / trade",
            key="leg_an_cap_sel", label_visibility="collapsed"
        )
    with c5:
        do_scan_save = st.button("💾 Scan & Save Today", key="leg_an_save_btn", width="stretch", help="Today's Legendary Swing setups ni Google Sheet lo lock chestundi")

    if univ_pick == "Mid Cap 150":
        u_set = set(MIDCAP_150)
    elif univ_pick == "Small Cap 250":
        u_set = set(SMALLCAP_250)
    elif univ_pick == "All NSE (500+)":
        u_set = set(NIFTY_50 + FNO_STOCKS + MIDCAP_150 + SMALLCAP_250)
    else:
        u_set = set(NIFTY_50 + FNO_STOCKS)

    df_u = df_all_stocks[df_all_stocks["T"].isin(u_set)].copy()
    if do_scan_save:
        _SS["leg_sheet_sig"] = None
    all_recs = _sync_and_evaluate_legendary_sheet(df_u, df_all_stocks, save_new=do_scan_save)
    if do_scan_save:
        st.toast("✅ Today's Legendary Swing Setups saved & Active trades updated in Google Sheet!", icon="🏆")

    if not all_recs:
        st.info("🏆 Inka Legendary_Swing_Tracker Google Sheet lo saved trades levu. Paina unna **'💾 Scan & Save Today'** button click cheste today's Legendary setups lock ayyi Google Sheet lo save avtayi.")
        return

    avail_dates = sorted(list(set(x["Entry_Date"] for x in all_recs)), reverse=True)
    sel_date = avail_dates[0]
    if period_mode == "📅 Single Entry Date":
        dc1, dc2 = st.columns([3.2, 0.8], gap="small")
        with dc1:
            sel_date = st.selectbox("Entry Date", avail_dates, index=0, key="leg_an_dt_sel", label_visibility="collapsed")
        with dc2:
            if st.button(f"🗑️ Clear {sel_date}", key="btn_del_leg_dt", width="stretch"):
                _delete_leg_strat_from_sheet(sel_date)
                st.toast(f"🗑️ Cleared {sel_date} from Legendary_Swing_Tracker!", icon="✅")
                st.rerun()
        filtered = [x for x in all_recs if x["Entry_Date"] == sel_date]
        period_lbl = f"{sel_date} (Single Date)"
    elif period_mode == "📊 All History":
        filtered = list(all_recs)
        period_lbl = "All Swing History"
    else:
        d_back = 7 if "7 Days" in period_mode else (30 if "30 Days" in period_mode else 90)
        cut = now_ist().date() - pd.Timedelta(days=d_back)
        filtered = [x for x in all_recs if pd.notna(pd.to_datetime(x["Entry_Date"], errors="coerce")) and pd.to_datetime(x["Entry_Date"]).date() >= cut]
        period_lbl = f"Last {d_back} Days"

    if not filtered:
        st.info("Ee period lo swing trades levu.")
        return

    norm_recs = []
    for r in filtered:
        d_r = dict(r)
        ent = float(d_r["Entry"] or 0)
        pnl_pct = float(d_r["PnL_Pct"] or 0)
        qty = max(1, int(cap_per_trade // ent)) if ent > 0 else 0
        is_cl = d_r["Outcome"] in ("TGT", "SL")
        is_unfilled = d_r["Outcome"] in ("WAIT", "EXP")
        if is_unfilled or qty <= 0 or ent <= 0:
            gross_rs = chg_rs = net_rs = 0.0
        else:
            ent_v = qty * ent
            gross_rs = ent_v * (pnl_pct / 100.0)
            buy_v, sell_v = (ent_v, max(0.0, ent_v + gross_rs)) if d_r["Side"] == "BUY" else (max(0.0, ent_v - gross_rs), ent_v)
            chg_rs = _calc_delivery_charges(buy_v, sell_v, is_closed=is_cl) if is_cl else 0.0
            net_rs = gross_rs - chg_rs
        d_r["_qty"], d_r["_gross"], d_r["_charges"], d_r["_net"] = qty, gross_rs, chg_rs, net_rs
        norm_recs.append(d_r)

    tot_n = len(norm_recs)
    tgt_n = sum(1 for x in norm_recs if x["Outcome"] == "TGT")
    sl_n = sum(1 for x in norm_recs if x["Outcome"] == "SL")
    act_n = sum(1 for x in norm_recs if x["Outcome"] == "ACTIVE")
    wait_n = sum(1 for x in norm_recs if x["Outcome"] == "WAIT")
    exp_n = sum(1 for x in norm_recs if x["Outcome"] == "EXP")
    cl_n = tgt_n + sl_n
    wr_all = (tgt_n / cl_n * 100.0) if cl_n > 0 else 0.0
    tot_gross = sum(x["_gross"] for x in norm_recs)
    tot_chg = sum(x["_charges"] for x in norm_recs)
    tot_net = sum(x["_net"] for x in norm_recs)
    gp = sum(x["_net"] for x in norm_recs if x["_net"] > 0)
    gl = abs(sum(x["_net"] for x in norm_recs if x["_net"] < 0))
    pf_all = round(gp / gl, 2) if gl > 0 else (9.99 if gp > 0 else 0.0)

    if view_mode != "Chart 📈":
        k1, k2, k3, k4, k5 = st.columns(5)
        k1.metric("🏆 Total Swing Trades", f"{tot_n}", delta=f"{len(set(x['Strategy'] for x in norm_recs))} Strategies")
        k2.metric("🎯 Target Hit", f"{tgt_n}", delta=f"Win Rate: {wr_all:.0f}%" if cl_n > 0 else "Running")
        k3.metric("🛑 SL Hit", f"{sl_n}", delta=f"Profit Factor: {pf_all:.2f}x")
        k4.metric("⚡ Active / ⏳ Wait", f"{act_n} / {wait_n}", delta=f"🚫 No Entry: {exp_n}" if exp_n > 0 else None)
        k5.metric("💰 Est. Net P&L (CNC)", f"₹{tot_net:+,.0f}", delta=f"Gross: ₹{tot_gross:+,.0f} | Fees: -₹{tot_chg:,.0f}")

    # Strategy-wise aggregation
    st_map = {}
    for x in norm_recs:
        sn = x["Strategy"]
        g = st_map.setdefault(sn, {"Strategy": sn, "Total": 0, "TGT": 0, "SL": 0, "ACT": 0, "Gross": 0.0, "Charges": 0.0, "Net": 0.0, "W": 0.0, "L": 0.0})
        g["Total"] += 1
        if x["Outcome"] == "TGT": g["TGT"] += 1
        elif x["Outcome"] == "SL": g["SL"] += 1
        else: g["ACT"] += 1
        g["Gross"] += x["_gross"]; g["Charges"] += x["_charges"]; g["Net"] += x["_net"]
        if x["_net"] > 0: g["W"] += x["_net"]
        elif x["_net"] < 0: g["L"] += abs(x["_net"])

    strat_rows = []
    for g in st_map.values():
        cl = g["TGT"] + g["SL"]
        g["WinRate"] = round(g["TGT"] / cl * 100.0, 1) if cl > 0 else 0.0
        g["PF"] = round(g["W"] / g["L"], 2) if g["L"] > 0 else (9.99 if g["W"] > 0 else 0.0)
        strat_rows.append(g)
    strat_rows.sort(key=lambda r: (r["Net"], r["WinRate"], r["TGT"]), reverse=True)

    # =========================================================
    # 📈 CHART MODE: LOCKED DAILY CHARTS (ENTRY DATE + BUY/SL/TGT)
    # =========================================================
    if view_mode == "Chart 📈":
        _ch_dates = sorted(list(set(x["Entry_Date"] for x in norm_recs)), reverse=True)
        _dt_opts = [f"📅 All Dates ({len(_ch_dates)} Days)"] + _ch_dates if period_mode != "📅 Single Entry Date" else [sel_date]
        fc0, fc1, fc2, fc3, fc4 = st.columns([1.05, 1.25, 0.85, 0.70, 0.65], gap="small")
        with fc0:
            ch_dt = st.selectbox("📅 Entry Date", _dt_opts, index=0, key="leg_ch_dt", label_visibility="collapsed")
        with fc1:
            ch_st = st.selectbox("🏆 Strategy", ["All Strategies (Unique)"] + [r["Strategy"] for r in strat_rows], index=0, key="leg_ch_st_v2", label_visibility="collapsed")
        with fc2:
            ch_out = st.selectbox("Outcome", ["All Outcomes", "⚡ Active Only", "🎯 TGT Hit Only", "🛑 SL Hit Only"], key="leg_ch_out", label_visibility="collapsed")
        with fc3:
            ch_sd = st.selectbox("Side", ["All Sides", "🟢 BUY", "🔴 SELL"], key="leg_ch_sd", label_visibility="collapsed")
        with fc4:
            ch_lim = st.selectbox("Limit", [24, 48, 80, 150], index=1, format_func=lambda n: "All" if n == 150 else f"Top {n}", key="leg_ch_lim_v2", label_visibility="collapsed")

        _dts = _ch_dates if str(ch_dt).startswith("📅 All Dates") else [str(ch_dt)[:10]]
        sel_recs = [x for x in norm_recs if x["Entry_Date"] in _dts]
        if ch_st != "All Strategies (Unique)":
            sel_recs = [x for x in sel_recs if x["Strategy"] == ch_st]
        if ch_out == "⚡ Active Only":
            sel_recs = [x for x in sel_recs if x["Outcome"] == "ACTIVE"]
        elif ch_out == "🎯 TGT Hit Only":
            sel_recs = [x for x in sel_recs if x["Outcome"] == "TGT"]
        elif ch_out == "🛑 SL Hit Only":
            sel_recs = [x for x in sel_recs if x["Outcome"] == "SL"]
        if ch_sd == "🟢 BUY":
            sel_recs = [x for x in sel_recs if x["Side"] == "BUY"]
        elif ch_sd == "🔴 SELL":
            sel_recs = [x for x in sel_recs if x["Side"] == "SELL"]

        if not sel_recs:
            st.info("Ee filter ki matching swing charts levu.")
            return

        sel_recs.sort(key=lambda x: (x["Entry_Date"], x["_net"]), reverse=True)
        if ch_st == "All Strategies (Unique)":
            _u_m = {}
            for r in sel_recs:
                if r["Symbol"] not in _u_m:
                    _u_m[r["Symbol"]] = r
            sel_recs = list(_u_m.values())
        sel_recs = sel_recs[:ch_lim]

        req_fts = [f"{r['Symbol']}.NS" for r in sel_recs]
        chart_dict_leg = {}

        if chart_timeframe == "Intraday (5m)":
            _p_ch = processed_charts if isinstance(processed_charts, dict) else {}
            miss_5m = [ft for ft in req_fts if ft not in _p_ch or _p_ch[ft] is None or _p_ch[ft].empty]
            if miss_5m:
                ex_5m = fetch_cached_5m_data(miss_5m)
                if not ex_5m.empty:
                    for m_ft in miss_5m:
                        try:
                            raw_m = ex_5m[m_ft] if isinstance(ex_5m.columns, pd.MultiIndex) else ex_5m
                            _p_ch[m_ft] = _fix_ist_df(process_5m_data(raw_m))
                        except Exception:
                            pass
            for ft in req_fts:
                d5 = _p_ch.get(ft)
                if d5 is not None and not d5.empty:
                    chart_dict_leg[ft] = d5
            tf_lbl = "5m Intraday"
        elif chart_timeframe == "Weekly Chart":
            w_raw = fetch_historical_charts_data(req_fts, "Weekly Chart")
            if not w_raw.empty:
                for ft_w in req_fts:
                    try:
                        df_w = w_raw[ft_w] if isinstance(w_raw.columns, pd.MultiIndex) else w_raw
                        df_w = df_w.dropna(subset=["Open", "High", "Low", "Close"]).copy()
                        if not df_w.empty:
                            df_w["SMA_10"] = df_w["Close"].rolling(10).mean()
                            df_w["SMA_40"] = df_w["Close"].rolling(40).mean()
                            chart_dict_leg[ft_w] = df_w
                    except Exception:
                        pass
            tf_lbl = "Weekly"
        else:
            daily_dict = _fetch_leg_daily_ohlc_batch(tuple(r["Symbol"] for r in sel_recs))
            chart_dict_leg = {k: v.copy() for k, v in daily_dict.items() if v is not None and not v.empty}
            tf_lbl = "Daily"

        lu_all = df_all_stocks.drop_duplicates(subset=["T"]).set_index("T").to_dict("index") if (df_all_stocks is not None and not df_all_stocks.empty) else {}

        buy_rows, sell_rows = [], []
        for r in sel_recs:
            sym = r["Symbol"]
            ft = f"{sym}.NS"
            if ft not in chart_dict_leg or chart_dict_leg[ft].empty:
                continue
            br = dict(lu_all.get(sym, {}))
            br["T"], br["Fetch_T"] = sym, ft
            br["P"] = float(r["Live_LTP"] or br.get("P", r["Entry"]))
            br["Day_C"] = float(r["PnL_Pct"])
            short_s = str(r["Strategy"]).split(" ", 1)[-1][:12]
            br["Strategy_Icon"] = f"{r['Entry_Date'][5:]} {short_s}"
            br["Alert_Date"] = r["Entry_Date"]
            br["Alert_Time"] = ""
            br["Alert_Side"] = r["Side"]
            br["Alert_Entry"] = r["Entry"]
            br["Alert_SL"] = r["SL"]
            br["Alert_TGT"] = r["Target"]
            br["Alert_Status"] = r["Status"]
            _oc_lg = str(r.get("Outcome", "")).upper()
            _st_lg = str(r.get("Status", "")).upper()
            _is_tgt_lg = (_oc_lg == "TGT") or ("TGT HIT" in _st_lg)
            _is_sl_lg = (_oc_lg == "SL") or ("SL HIT" in _st_lg)
            _cur_bar_cl = float(chart_dict_leg[ft]["Close"].iloc[-1])
            _now_lg = float(lu_all.get(sym, {}).get("P", _cur_bar_cl) or _cur_bar_cl)
            br["Alert_Outcome"] = "TGT" if _is_tgt_lg else ("SL" if _is_sl_lg else _oc_lg)
            br["Alert_Exit"] = float(r.get("Target", 0) or 0) if _is_tgt_lg else (float(r.get("SL", 0) or 0) if _is_sl_lg else _now_lg)
            br["Alert_Now"] = _now_lg
            br["Alert_Qty"] = int(r.get("_qty", 0) or 0)
            br["Alert_PnL_Rs"] = float(r.get("_net", 0.0) or 0.0)
            br["Alert_PnL_Pct"] = float(r.get("PnL_Pct", 0.0) or 0.0)
            (buy_rows if r["Side"] == "BUY" else sell_rows).append(br)

        if buy_rows:
            st.markdown(f"<div style='font-size:15px; font-weight:bold; margin:8px 0 4px 0; color:#3fb950;'>🟢 BUY Locked Swing {tf_lbl} Charts ({len(buy_rows)})</div>", unsafe_allow_html=True)
            render_chart_grid(pd.DataFrame(buy_rows), True, f"leg_an_chart_b_{ch_dt}", chart_timeframe, chart_dict_leg, show_crosshair, show_vol)
        if sell_rows:
            st.markdown(f"<div style='font-size:15px; font-weight:bold; margin:10px 0 4px 0; color:#f85149;'>🔴 SELL Locked Swing {tf_lbl} Charts ({len(sell_rows)})</div>", unsafe_allow_html=True)
            render_chart_grid(pd.DataFrame(sell_rows), True, f"leg_an_chart_s_{ch_dt}", chart_timeframe, chart_dict_leg, show_crosshair, show_vol)
        return

    # =========================================================
    # 📊 HEAT MAP MODE: CHARTS + LEADERBOARD + LEDGER
    # =========================================================
    ch1, ch2, ch3 = st.columns([1.35, 1.25, 0.85], gap="small")
    with ch1:
        s_asc = list(reversed(strat_rows))
        fig_p = go.Figure(go.Bar(
            x=[round(r["Net"], 0) for r in s_asc], y=[r["Strategy"] for r in s_asc], orientation="h",
            marker_color=["#22c55e" if r["Net"] >= 0 else "#ef4444" for r in s_asc],
            text=[f"₹{r['Net']:+,.0f} ({r['WinRate']:.0f}% WR)" for r in s_asc], textposition="auto",
            textfont=dict(size=9.5, color="#ffffff")
        ))
        fig_p.add_vline(x=0, line_dash="dot", line_color="#475569", line_width=1)
        fig_p.update_layout(
            title=dict(text=f"🏆 Swing Strategy Net P&L — {period_lbl}", font=dict(size=12.5, color="#ffd700")),
            height=285, margin=dict(l=8, r=10, t=34, b=20), paper_bgcolor="#0d1117", plot_bgcolor="#0b0e14",
            xaxis=dict(showgrid=True, gridcolor="#1e293b", tickprefix="₹", tickfont=dict(color="#9ca3af", size=9.5)),
            yaxis=dict(showgrid=False, tickfont=dict(color="#e6edf3", size=9.5))
        )
        st.plotly_chart(fig_p, use_container_width=True, key=f"leg_pnl_{period_mode}_{cap_per_trade}", config={"displayModeBar": False})

    with ch2:
        fig_c = go.Figure()
        fig_c.add_trace(go.Bar(name="🎯 TGT Hit", x=[r["Strategy"].split(" ", 1)[-1][:13] for r in strat_rows], y=[r["TGT"] for r in strat_rows], marker_color="#22c55e", text=[r["TGT"] for r in strat_rows], textposition="outside"))
        fig_c.add_trace(go.Bar(name="🛑 SL Hit", x=[r["Strategy"].split(" ", 1)[-1][:13] for r in strat_rows], y=[r["SL"] for r in strat_rows], marker_color="#ef4444", text=[r["SL"] for r in strat_rows], textposition="outside"))
        fig_c.update_layout(
            barmode="group", title=dict(text="🎯 TGT vs 🛑 SL (Swing Strategies)", font=dict(size=12.5, color="#38bdf8")),
            height=285, margin=dict(l=6, r=6, t=34, b=42), paper_bgcolor="#0d1117", plot_bgcolor="#0b0e14",
            legend=dict(orientation="h", y=1.02, x=0, font=dict(size=9.5, color="#c9d1d9")),
            xaxis=dict(showgrid=False, tickangle=-25, tickfont=dict(color="#c9d1d9", size=9)),
            yaxis=dict(showgrid=True, gridcolor="#1e293b", tickfont=dict(color="#9ca3af", size=9.5))
        )
        st.plotly_chart(fig_c, use_container_width=True, key=f"leg_cnt_{period_mode}_{cap_per_trade}", config={"displayModeBar": False})

    with ch3:
        ol, ov, oc = [], [], []
        for lb, vl, clh in [("🎯 TGT Hit", tgt_n, "#22c55e"), ("🛑 SL Hit", sl_n, "#ef4444"), ("⚡ Active", act_n, "#38bdf8")]:
            if vl > 0:
                ol.append(lb); ov.append(vl); oc.append(clh)
        fig_d = go.Figure(go.Pie(labels=ol, values=ov, hole=0.60, marker=dict(colors=oc, line=dict(color="#0d1117", width=2)), textinfo="value", textfont=dict(size=11, color="#ffffff")))
        fig_d.update_layout(
            title=dict(text="📊 Swing Outcomes", font=dict(size=12.5, color="#4ade80")),
            height=285, margin=dict(l=4, r=4, t=34, b=20), paper_bgcolor="#0d1117", plot_bgcolor="#0b0e14",
            legend=dict(orientation="h", y=-0.08, x=0, font=dict(size=9.5, color="#c9d1d9")),
            annotations=[dict(text=f"<b>{wr_all:.0f}%</b><br>Win Rate", x=0.5, y=0.5, showarrow=False, font=dict(size=12, color="#e6edf3"))]
        )
        st.plotly_chart(fig_d, use_container_width=True, key=f"leg_dn_{period_mode}_{cap_per_trade}", config={"displayModeBar": False})

    lb_html = ""
    for rk, r in enumerate(strat_rows, start=1):
        bg = "row-dark" if rk % 2 == 1 else "row-light"
        wr_c = "#3fb950" if r["WinRate"] >= 55 else ("#ffd700" if r["WinRate"] >= 40 else "#f85149")
        lb_html += (
            f"<tr class='{bg}'><td><b>{'🏆 1' if rk == 1 else rk}</b></td>"
            f"<td class='t-symbol' style='text-align:left;color:#fff;'>{_html.escape(r['Strategy'])}</td>"
            f"<td><b>{r['Total']}</b></td><td style='color:#3fb950;font-weight:bold;'>{r['TGT']}</td>"
            f"<td style='color:#f85149;font-weight:bold;'>{r['SL']}</td><td style='color:#38bdf8;'>{r['ACT']}</td>"
            f"<td style='color:{wr_c};font-weight:bold;'>{r['WinRate']:.1f}%</td>"
            f"<td style='color:#38bdf8;font-weight:bold;'>{r['PF']:.2f}x</td>"
            f"<td class='{'text-green' if r['Gross'] >= 0 else 'text-red'}'>₹{r['Gross']:+,.0f}</td>"
            f"<td style='color:#f59e0b;'>-₹{r['Charges']:,.0f}</td>"
            f"<td class='{'text-green' if r['Net'] >= 0 else 'text-red'}' style='font-size:12.5px;'>₹{r['Net']:+,.0f}</td></tr>"
        )
    st.markdown(
        "<table class='term-table' style='table-layout:auto;width:100%;'><thead>"
        f"<tr><th colspan='11' class='term-head-swing' style='background:#1e3a5f;'>🏆 LEGENDARY SWING LEADERBOARD — {period_lbl}</th></tr>"
        "<tr style='background:#21262d;'><th>RANK</th><th style='text-align:left;'>STRATEGY</th><th>TRADES</th>"
        "<th style='color:#3fb950;'>🎯 TGT</th><th style='color:#f85149;'>🛑 SL</th><th style='color:#38bdf8;'>ACTIVE</th>"
        "<th>WIN RATE</th><th>PF</th><th>GROSS P&L</th><th style='color:#f59e0b;'>EST. FEES</th><th>NET P&L (₹)</th></tr></thead>"
        f"<tbody>{lb_html}</tbody></table>",
        unsafe_allow_html=True
    )

    f1, f2, f3 = st.columns([1.4, 0.8, 0.8])
    with f1: flt_st = st.selectbox("Filter Strategy:", ["All Strategies"] + [r["Strategy"] for r in strat_rows], key="leg_led_st")
    with f2: flt_oc = st.selectbox("Filter Status:", ["All", "⚡ Active Only", "🎯 TGT Hit", "🛑 SL Hit"], key="leg_led_oc")
    with f3: flt_sd = st.selectbox("Filter Side:", ["All", "🟢 BUY", "🔴 SELL"], key="leg_led_sd")

    led = list(norm_recs)
    if flt_st != "All Strategies": led = [x for x in led if x["Strategy"] == flt_st]
    if flt_oc == "⚡ Active Only": led = [x for x in led if x["Outcome"] == "ACTIVE"]
    elif flt_oc == "🎯 TGT Hit": led = [x for x in led if x["Outcome"] == "TGT"]
    elif flt_oc == "🛑 SL Hit": led = [x for x in led if x["Outcome"] == "SL"]
    if flt_sd == "🟢 BUY": led = [x for x in led if x["Side"] == "BUY"]
    elif flt_sd == "🔴 SELL": led = [x for x in led if x["Side"] == "SELL"]
    led.sort(key=lambda x: (x["Entry_Date"], x["_net"]), reverse=True)

    led_rows = ""
    for i, x in enumerate(led):
        bg = "row-dark" if i % 2 == 0 else "row-light"
        st_c = "#3fb950" if x["Outcome"] == "TGT" else ("#f85149" if x["Outcome"] == "SL" else ("#ffd700" if x["Outcome"] == "WAIT" else ("#8b949e" if x["Outcome"] == "EXP" else "#38bdf8")))
        _leg_row_key = f"{x['Entry_Date']}|{x['Strategy']}|{x['Symbol']}"
        del_href = f"?del_leg_row={urllib.parse.quote(_leg_row_key)}"
        led_rows += (
            f"<tr class='{bg}'><td style='color:#79c0ff;'>{x['Entry_Date']}</td>"
            f"<td style='text-align:left;color:#c9d1d9;'>{_html.escape(x['Strategy'])}</td>"
            f"<td class='t-symbol'><a href='?grid_sym={x['Symbol']}.NS' target='_self'>{x['Symbol']} 📌</a></td>"
            f"<td class='{'text-green' if x['Side'] == 'BUY' else 'text-red'}'>{x['Side']}</td>"
            f"<td>₹{x['Entry']:.2f}</td><td style='color:#f85149;font-weight:bold;'>₹{x['SL']:.2f}</td>"
            f"<td style='color:#3fb950;font-weight:bold;'>₹{x['Target']:.2f}</td>"
            f"<td style='color:#ffd700;'>₹{x['Live_LTP']:.2f}</td><td>{x['Days_Held']}d</td>"
            f"<td style='color:{st_c};font-weight:bold;font-size:10.5px;'>{x['Status']}</td>"
            f"<td class='{'text-green' if x['_net'] >= 0 else 'text-red'}'>{x['PnL_Pct']:+.2f}%</td>"
            f"<td class='{'text-green' if x['_net'] >= 0 else 'text-red'}'>₹{x['_net']:+,.0f}</td>"
            f"<td><a href='{del_href}' target='_self' style='color:#f85149;border:none;font-size:13px;'>🗑️</a></td></tr>"
        )
    st.markdown(
        "<table class='term-table' style='table-layout:auto;width:100%;'><thead>"
        f"<tr><th colspan='13' class='term-head-port' style='background:#0f2942;'>📋 SWING TRADE LEDGER ({len(led)} TRADES — GOOGLE SHEET: Legendary_Swing_Tracker)</th></tr>"
        "<tr style='background:#21262d;'><th>ENTRY DATE</th><th style='text-align:left;'>STRATEGY</th><th style='text-align:left;'>STOCK</th>"
        "<th>SIDE</th><th>ENTRY</th><th style='color:#f85149;'>🛑 SL</th><th style='color:#3fb950;'>🎯 TGT</th>"
        "<th>LTP / EXIT</th><th>DAYS</th><th>STATUS</th><th>P&L %</th><th>NET P&L (₹)</th><th>DEL</th></tr></thead>"
        f"<tbody>{led_rows}</tbody></table>",
        unsafe_allow_html=True
    )
def _toggle_wl_stock(s_ft, s_disp):
    st.session_state.inspected_stock = s_disp
    _UI['inspected_stock'] = s_disp
    if s_ft in st.session_state.pinned_stocks:
        st.session_state.pinned_stocks.remove(s_ft)
    else:
        if len(st.session_state.pinned_stocks) >= 6:
            st.session_state.pinned_stocks.pop(0)
        st.session_state.pinned_stocks.append(s_ft)
    _UI['pinned_stocks'] = list(st.session_state.pinned_stocks)
    new_mode = _calc_grid_mode(len(st.session_state.pinned_stocks))
    st.session_state.grid_layout_mode = new_mode
    st.session_state.pro_grid_radio_key = new_mode
    _UI['grid_layout_mode'] = new_mode
# --- CHART TRADING ENGINE (PAPER TRADING GOOGLE SHEETS + DHAN LIVE/SUPER ORDER API + TRADINGVIEW LINES) ---
if 'chart_trades' not in _SS:
    _SS['chart_trades'] = {}
if 'paper_loaded' not in _SS:
    _SS['paper_loaded'] = False
if 'trade_qty' not in _UI:
    _UI['trade_qty'] = 10
if 'trade_mode' not in _UI:
    _UI['trade_mode'] = "📝 Paper Trading"
if 'trade_prod' not in _UI:
    _UI['trade_prod'] = "INTRADAY"

@st.cache_resource(show_spinner=False)
def init_paper_sheets():
    """Trading_DB Google Sheet lo Paper_Portfolio mariyu Paper_TradeBook tabs auto-create/connect chestundi"""
    try:
        sh = port_ws.spreadsheet
        try:
            pp_ws = sh.worksheet("Paper_Portfolio")
        except Exception:
            pp_ws = sh.add_worksheet(title="Paper_Portfolio", rows=200, cols=12)
            pp_ws.update([["Symbol", "Side", "Prod", "Quantity", "Entry_Price", "SL", "Target", "Date_Time", "Mode"]])
        try:
            pt_ws = sh.worksheet("Paper_TradeBook")
        except Exception:
            pt_ws = sh.add_worksheet(title="Paper_TradeBook", rows=500, cols=12)
            pt_ws.update([["Entry_Time", "Exit_Time", "Symbol", "Side", "Prod", "Quantity", "Entry_Price", "Exit_Price", "PnL_Rs", "PnL_Pct", "Mode"]])
        return pp_ws, pt_ws
    except Exception:
        return None, None

@st.cache_data(ttl=60, show_spinner=False)
def load_paper_portfolio():
    cols = ["Symbol", "Side", "Prod", "Quantity", "Entry_Price", "SL", "Target", "Date_Time", "Mode"]
    try:
        pp_ws, _ = init_paper_sheets()
        if pp_ws is None:
            return pd.DataFrame(columns=cols)
        recs = pp_ws.get_all_records()
        df_p = pd.DataFrame(recs) if recs else pd.DataFrame(columns=cols)
        for c in cols:
            if c not in df_p.columns:
                df_p[c] = ""
        return df_p[cols]
    except Exception:
        return pd.DataFrame(columns=cols)

@st.cache_data(ttl=60, show_spinner=False)
def load_paper_tradebook():
    cols = ["Entry_Time", "Exit_Time", "Symbol", "Side", "Prod", "Quantity", "Entry_Price", "Exit_Price", "PnL_Rs", "PnL_Pct", "Mode"]
    try:
        _, pt_ws = init_paper_sheets()
        if pt_ws is None:
            return pd.DataFrame(columns=cols)
        recs = pt_ws.get_all_records()
        df_t = pd.DataFrame(recs) if recs else pd.DataFrame(columns=cols)
        for c in cols:
            if c not in df_t.columns:
                df_t[c] = ""
        return df_t[cols]
    except Exception:
        return pd.DataFrame(columns=cols)

def save_paper_portfolio_df(df_p):
    try:
        pp_ws, _ = init_paper_sheets()
        if pp_ws is not None:
            pp_ws.clear()
            df_clean = df_p.fillna("")
            pp_ws.update([df_clean.columns.values.tolist()] + df_clean.values.tolist())
            load_paper_portfolio.clear()
    except Exception:
        pass

def save_paper_tradebook_df(df_t):
    try:
        _, pt_ws = init_paper_sheets()
        if pt_ws is not None:
            df_clean = df_t.dropna(how='all').reset_index(drop=True).fillna("")
            pt_ws.clear()
            pt_ws.update([df_clean.columns.values.tolist()] + df_clean.values.tolist())
            load_paper_tradebook.clear()
    except Exception:
        pass

def _sync_chart_trades_to_sheet():
    """_SS['chart_trades'] lo unna active trades annitini Google Sheet Paper_Portfolio lo save chestundi"""
    rows = []
    for f_sym, tr in _SS['chart_trades'].items():
        rows.append({
            "Symbol": str(f_sym).replace(".NS", ""),
            "Side": tr.get("side", "BUY"),
            "Prod": tr.get("prod", "INTRADAY"),
            "Quantity": int(tr.get("qty", 1)),
            "Entry_Price": round(float(tr.get("entry", 0)), 2),
            "SL": round(float(tr.get("sl", 0)), 2),
            "Target": round(float(tr.get("target", 0)), 2),
            "Date_Time": str(tr.get("time", "")),
            "Mode": str(tr.get("mode", "📝 Paper Trading"))
        })
    cols = ["Symbol", "Side", "Prod", "Quantity", "Entry_Price", "SL", "Target", "Date_Time", "Mode"]
    save_paper_portfolio_df(pd.DataFrame(rows, columns=cols) if rows else pd.DataFrame(columns=cols))

# Startup lo Google Sheet nundi active paper trades chart meedaki load cheyadam
if not _SS['paper_loaded']:
    try:
        _df_init_pp = load_paper_portfolio()
        if not _df_init_pp.empty:
            for _, _r in _df_init_pp.iterrows():
                _s_clean = str(_r.get("Symbol", "")).strip().upper()
                if not _s_clean:
                    continue
                _f_sym = _s_clean if (_s_clean.startswith("^") or "=" in _s_clean or _s_clean.endswith(".NS")) else f"{_s_clean}.NS"
                _SS['chart_trades'][_f_sym] = {
                    'side': str(_r.get("Side", "BUY")).upper(),
                    'prod': str(_r.get("Prod", "INTRADAY")).upper(),
                    'qty': int(float(_r.get("Quantity", 10) or 10)),
                    'entry': round(float(_r.get("Entry_Price", 0) or 0), 2),
                    'sl': round(float(_r.get("SL", 0) or 0), 2),
                    'target': round(float(_r.get("Target", 0) or 0), 2),
                    'time': str(_r.get("Date_Time", "-")),
                    'mode': str(_r.get("Mode", "📝 Paper Trading"))
                }
    except Exception:
        pass
    _SS['paper_loaded'] = True

def _place_dhan_free_order(clean_sym, side, qty, prod_type="INTRADAY", sl_p=0.0, tg_p=0.0, use_super=False, order_type="MARKET", limit_p=0.0):
    """Dhan Orders API (/v2/orders) leda Super Order API (/v2/super/orders) dwara MARKET leda LIMIT order vestundi"""
    cid, tok = _dhan_creds()
    if not cid or not tok:
        return False, "secrets.toml lo [dhan] client_id / access_token ledu! (Paper Trade matrame save ayyindi)", "", False
    s_map = get_dhan_security_map()
    sec_id = s_map.get(clean_sym)
    if not sec_id:
        return False, f"Dhan Scrip Master lo '{clean_sym}' securityId dorkaledu", "", False

    dhan_prod = "INTRADAY" if prod_type == "INTRADAY" else "CNC"
    dhan_otype = "LIMIT" if (str(order_type).upper() == "LIMIT" and limit_p > 0) else "MARKET"
    dhan_price = round(float(limit_p), 2) if dhan_otype == "LIMIT" else 0
    corr_id = f"st_{int(time.time())}"

    # 1. Try Dhan Super Order API (Entry + Target + SL together)
    if use_super and sl_p > 0 and tg_p > 0:
        super_payload = {
            "dhanClientId": str(cid),
            "correlationId": corr_id,
            "transactionType": side,
            "exchangeSegment": "NSE_EQ",
            "productType": dhan_prod,
            "orderType": dhan_otype,
            "securityId": str(sec_id),
            "quantity": int(qty),
            "price": dhan_price,
            "targetPrice": round(float(tg_p), 2),
            "stopLossPrice": round(float(sl_p), 2),
            "trailingJump": 0
        }
        try:
            rs = requests.post(f"{DHAN_REST}/super/orders", json=super_payload, headers=_dhan_headers(cid, tok), timeout=8)
            js = rs.json() if rs.content else {}
            if rs.status_code in (200, 201) and js.get("orderId"):
                oid = str(js.get("orderId"))
                return True, f"✅ Dhan Super {dhan_otype} Order Placed! ID: {oid}", oid, True
        except Exception:
            pass

    # 2. Standard Dhan v2 Order (/v2/orders) — Supports MARKET & LIMIT
    payload = {
        "dhanClientId": str(cid),
        "correlationId": corr_id,
        "transactionType": side,
        "exchangeSegment": "NSE_EQ",
        "productType": dhan_prod,
        "orderType": dhan_otype,
        "validity": "DAY",
        "securityId": str(sec_id),
        "quantity": int(qty),
        "disclosedQuantity": 0,
        "price": dhan_price,
        "triggerPrice": 0,
        "afterMarketOrder": False,
        "amoTime": "OPEN",
        "boProfitValue": 0,
        "boStopLossValue": 0
    }
    try:
        r = requests.post(f"{DHAN_REST}/orders", json=payload, headers=_dhan_headers(cid, tok), timeout=8)
        j = r.json() if r.content else {}
        if r.status_code in (200, 201) and j.get("orderId"):
            oid = str(j.get("orderId"))
            return True, f"✅ Dhan {dhan_otype} Order Placed! ID: {oid} ({j.get('orderStatus', 'TRANSIT')})", oid, False
        err_msg = j.get("errorMessage") or j.get("internalErrorMessage") or _dhan_classify(r.status_code, r.text, j)
        return False, f"⚠️ Dhan Rejected: {err_msg}", "", False
    except Exception as e:
        return False, f"⚠️ Network error: {e}", "", False


def _modify_dhan_order_or_super(order_id, is_super, new_ent=0.0, new_sl=0.0, new_tg=0.0, qty=1, order_type="LIMIT"):
    """Chart meeda Buy Price (LIMIT), SL leda Target marchinappudu Dhan App lo modify chestundi"""
    cid, tok = _dhan_creds()
    if not cid or not tok or not order_id:
        return False, "No active Dhan Order ID"

    headers = _dhan_headers(cid, tok)
    dhan_otype = "LIMIT" if (str(order_type).upper() == "LIMIT" and new_ent > 0) else "MARKET"

    if is_super:
        url = f"{DHAN_REST}/super/orders/{order_id}"
        msgs = []
        ok_any = False

        # Modify ENTRY_LEG (if pending, updates Limit Price + SL + Target together)
        if new_ent > 0:
            ent_payload = {
                "dhanClientId": str(cid),
                "orderId": str(order_id),
                "legName": "ENTRY_LEG",
                "orderType": dhan_otype,
                "quantity": int(qty),
                "price": round(float(new_ent), 2) if dhan_otype == "LIMIT" else 0,
                "stopLossPrice": round(float(new_sl), 2) if new_sl > 0 else 0,
                "targetPrice": round(float(new_tg), 2) if new_tg > 0 else 0,
                "trailingJump": 0
            }
            try:
                r_ent = requests.put(url, json=ent_payload, headers=headers, timeout=8)
                if r_ent.status_code in (200, 201, 202):
                    ok_any = True
                    msgs.append(f"Entry({dhan_otype})→₹{new_ent:.2f}")
            except Exception:
                pass

        if new_sl > 0:
            sl_payload = {
                "dhanClientId": str(cid),
                "orderId": str(order_id),
                "legName": "STOP_LOSS_LEG",
                "stopLossPrice": round(float(new_sl), 2),
                "trailingJump": 0
            }
            try:
                r_sl = requests.put(url, json=sl_payload, headers=headers, timeout=8)
                if r_sl.status_code in (200, 201, 202):
                    ok_any = True
                    msgs.append(f"SL→₹{new_sl:.2f}")
            except Exception:
                pass

        if new_tg > 0:
            tg_payload = {
                "dhanClientId": str(cid),
                "orderId": str(order_id),
                "legName": "TARGET_LEG",
                "targetPrice": round(float(new_tg), 2)
            }
            try:
                r_tg = requests.put(url, json=tg_payload, headers=headers, timeout=8)
                if r_tg.status_code in (200, 201, 202):
                    ok_any = True
                    msgs.append(f"TGT→₹{new_tg:.2f}")
            except Exception:
                pass

        if ok_any:
            return True, f"✅ Dhan Super Order Modified ({', '.join(msgs)})!"
        return False, "⚠️ Dhan Super Order Modify Failed"
    else:
        # Standard Order Modify (/v2/orders/{order-id}) -> Converts/Updates Pending Order to LIMIT Price
        url = f"{DHAN_REST}/orders/{order_id}"
        mod_payload = {
            "dhanClientId": str(cid),
            "orderId": str(order_id),
            "orderType": dhan_otype,
            "legName": "ENTRY_LEG",
            "quantity": int(qty),
            "price": round(float(new_ent), 2) if dhan_otype == "LIMIT" else 0,
            "disclosedQuantity": 0,
            "triggerPrice": 0,
            "validity": "DAY"
        }
        try:
            r_m = requests.put(url, json=mod_payload, headers=headers, timeout=8)
            if r_m.status_code in (200, 201, 202):
                return True, f"✅ Dhan Order Modified to {dhan_otype} @ ₹{new_ent:.2f}!"
        except Exception as e:
            return False, f"⚠️ Modify err: {e}"
        return False, "⚠️ Dhan Order already traded or cannot be modified"


def _toggle_trade_prod():
    cur = _UI.get('trade_prod', 'INTRADAY')
    _UI['trade_prod'] = 'CNC' if cur == 'INTRADAY' else 'INTRADAY'


def _update_chart_sl_tg(fetch_sym, new_ent, new_sl, new_tg, order_type="LIMIT"):
    if fetch_sym in _SS['chart_trades']:
        tr = _SS['chart_trades'][fetch_sym]
        old_ent = float(tr.get('entry', 0))
        if new_ent > 0:
            if abs(new_ent - old_ent) >= 0.01:
                tr['order_type'] = "LIMIT"
            tr['entry'] = round(float(new_ent), 2)
        if order_type in ("LIMIT", "MARKET"):
            tr['order_type'] = order_type
        if new_sl > 0:
            tr['sl'] = round(float(new_sl), 2)
        if new_tg > 0:
            tr['target'] = round(float(new_tg), 2)

        tr['mode'] = f"{_UI.get('trade_mode', '📝 Paper Trading')} ({tr.get('order_type', 'MARKET')})"
        _sync_chart_trades_to_sheet()

        clean_sym = str(fetch_sym).replace(".NS", "")
        mode = _UI.get('trade_mode', "📝 Paper Trading")
        oid = tr.get('order_id', '')
        otype_now = tr.get('order_type', 'LIMIT')

        if "Dhan" in mode:
            if oid:
                ok, d_msg = _modify_dhan_order_or_super(
                    oid, tr.get('is_super', False),
                    new_ent=tr['entry'], new_sl=tr['sl'], new_tg=tr['target'],
                    qty=tr.get('qty', 1), order_type=otype_now
                )
                st.toast(f"{d_msg} | Google Sheets Updated!", icon="🚀" if ok else "⚠️")
            else:
                # Place fresh LIMIT order in Dhan at the moved Entry Price
                use_sup = "Super" in mode
                ok, d_msg, new_oid, is_sup = _place_dhan_free_order(
                    clean_sym, tr.get('side', 'BUY'), tr.get('qty', 1),
                    tr.get('prod', 'INTRADAY'), tr['sl'], tr['target'],
                    use_super=use_sup, order_type=otype_now, limit_p=tr['entry']
                )
                tr['order_id'] = new_oid
                tr['is_super'] = is_sup
                st.toast(f"{d_msg} | Saved to Google Sheets!", icon="🟢" if ok else "⚠️")
        else:
            st.toast(
                f"💾 Saved [{otype_now}] Entry: ₹{tr['entry']:.2f} | SL: ₹{tr['sl']:.2f} | TGT: ₹{tr['target']:.2f} to Google Sheets!",
                icon="✅"
            )


def _exec_chart_trade(fetch_sym, side, ltp_p, sl_p, tg_p):
    clean_sym = str(fetch_sym).replace(".NS", "")
    qty = max(1, int(_UI.get('trade_qty', 10)))
    mode = _UI.get('trade_mode', "📝 Paper Trading")
    prod_type = _UI.get('trade_prod', "INTRADAY")
    prod_label = "INTRADAY" if prod_type == "INTRADAY" else "LONGTERM (CNC)"
    now_str = now_ist().strftime('%d-%b %I:%M:%S %p')

    if side == "EXIT":
        old_tr = _SS['chart_trades'].pop(fetch_sym, None)
        _sync_chart_trades_to_sheet()
        if old_tr:
            t_side = old_tr.get('side', 'BUY')
            t_qty = int(old_tr.get('qty', qty))
            t_ent = float(old_tr.get('entry', ltp_p))
            t_prod = old_tr.get('prod', 'INTRADAY')
            pnl_rs = round(((ltp_p - t_ent) * t_qty) if t_side == "BUY" else ((t_ent - ltp_p) * t_qty), 2)
            pnl_pct = round((((ltp_p - t_ent) / t_ent * 100.0) if t_side == "BUY" else ((t_ent - ltp_p) / t_ent * 100.0)), 2) if t_ent > 0 else 0.0

            df_tb = load_paper_tradebook()
            new_closed = pd.DataFrame([{
                "Entry_Time": old_tr.get('time', '-'),
                "Exit_Time": now_str,
                "Symbol": clean_sym,
                "Side": t_side,
                "Prod": t_prod,
                "Quantity": t_qty,
                "Entry_Price": t_ent,
                "Exit_Price": round(float(ltp_p), 2),
                "PnL_Rs": pnl_rs,
                "PnL_Pct": pnl_pct,
                "Mode": old_tr.get('mode', mode)
            }])
            save_paper_tradebook_df(pd.concat([df_tb, new_closed], ignore_index=True))

            if "Dhan" in mode:
                opp_side = "SELL" if t_side == "BUY" else "BUY"
                ok, msg, _, _ = _place_dhan_free_order(clean_sym, opp_side, t_qty, t_prod)
                st.toast(f"EXIT {clean_sym} (PnL: ₹{pnl_rs:+,.2f}): {msg}", icon="✅" if ok else "⚠️")
            else:
                st.toast(f"🏳️ Closed {clean_sym} @ ₹{ltp_p:.2f} | PnL: ₹{pnl_rs:+,.2f} ({pnl_pct:+.2f}%) saved to Google Sheets!", icon="📊")
        return

    oid, is_sup = "", False
    if "Dhan" in mode:
        use_sup = "Super" in mode
        ok, msg, oid, is_sup = _place_dhan_free_order(clean_sym, side, qty, prod_type, sl_p, tg_p, use_super=use_sup, order_type="MARKET", limit_p=ltp_p)
        st.toast(f"{side} [{prod_label}] {clean_sym} ({qty} Qty): {msg}", icon="🟢" if ok else "⚠️")
    else:
        st.toast(f"📝 Paper {side} [{prod_label}] {clean_sym} ({qty} Qty @ ₹{ltp_p:.2f}) saved to Google Sheets!", icon="🚀")

    _SS['chart_trades'][fetch_sym] = {
        'side': side,
        'qty': qty,
        'prod': prod_type,
        'order_type': 'MARKET',
        'entry': round(float(ltp_p), 2),
        'sl': round(float(sl_p), 2),
        'target': round(float(tg_p), 2),
        'time': now_str,
        'mode': f"{mode} (MARKET)",
        'order_id': oid,
        'is_super': is_sup
    }
    _sync_chart_trades_to_sheet()

def _on_trade_cfg_change():
    _UI['trade_qty'] = int(st.session_state.get('tr_qty_key', 10))
    _UI['trade_mode'] = st.session_state.get('tr_mode_key', "📝 Paper Trading")

def render_paper_trading_terminal(df_all_stocks):
    """Renders Dedicated Paper Trading Page (Active Positions + Closed TradeBook from Google Sheets)"""
    df_pp = load_paper_portfolio()
    df_pt = load_paper_tradebook()
    lu = {}
    if df_all_stocks is not None and not df_all_stocks.empty:
        lu = df_all_stocks.drop_duplicates(subset=['T']).set_index('T')['P'].to_dict()

    tot_inv, tot_cur, tot_unreal = 0.0, 0.0, 0.0
    active_rows_html = ""
    for i, (_, r) in enumerate(df_pp.iterrows()):
        sym = str(r.get('Symbol', '')).upper().strip()
        if not sym:
            continue
        side = str(r.get('Side', 'BUY')).upper()
        prod = str(r.get('Prod', 'INTRADAY')).upper()
        try: qty = int(float(r.get('Quantity', 1)))
        except: qty = 1
        try: ent = float(r.get('Entry_Price', 0))
        except: ent = 0.0
        try: sl_v = float(r.get('SL', 0))
        except: sl_v = 0.0
        try: tg_v = float(r.get('Target', 0))
        except: tg_v = 0.0
        dt_str = str(r.get('Date_Time', '-'))
        mode_str = str(r.get('Mode', '📝 Paper'))

        ltp = float(lu.get(sym, ent) or ent)
        inv = ent * qty
        cur_val = ltp * qty
        pnl_rs = ((ltp - ent) * qty) if side == "BUY" else ((ent - ltp) * qty)
        pnl_pct = (pnl_rs / inv * 100.0) if inv > 0 else 0.0

        tot_inv += inv
        tot_cur += cur_val
        tot_unreal += pnl_rs

        bg = "row-dark" if i % 2 == 0 else "row-light"
        s_col = "text-green" if side == "BUY" else "text-red"
        p_col = "text-green" if pnl_rs >= 0 else "text-red"
        p_sign = "+" if pnl_rs > 0 else ""

        active_rows_html += (
            f"<tr class='{bg}'>"
            f"<td class='t-symbol'><a href='?grid_sym={sym}.NS' target='_self'>{sym} 📌</a></td>"
            f"<td>{dt_str}</td>"
            f"<td class='{s_col}'>{side}</td>"
            f"<td style='color:#38bdf8;font-weight:bold;'>{prod}</td>"
            f"<td>{qty}</td>"
            f"<td>₹{ent:.2f}</td>"
            f"<td style='color:#ffd700;font-weight:bold;'>₹{ltp:.2f}</td>"
            f"<td style='color:#f85149;font-weight:bold;'>₹{sl_v:.2f}</td>"
            f"<td style='color:#3fb950;font-weight:bold;'>₹{tg_v:.2f}</td>"
            f"<td class='{p_col}'>{p_sign}₹{pnl_rs:,.2f}</td>"
            f"<td class='{p_col}'>{p_sign}{pnl_pct:.2f}%</td>"
            f"<td style='font-size:10px;color:#8b949e;'>{mode_str}</td>"
            f"</tr>"
        )

    realized_pnl = float(pd.to_numeric(df_pt['PnL_Rs'], errors='coerce').sum()) if not df_pt.empty else 0.0
    net_total_pnl = tot_unreal + realized_pnl

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("📝 Active Capital Used", f"₹{tot_inv:,.0f}")
    k2.metric("📊 Live Open P&L", f"₹{tot_unreal:+,.2f}")
    k3.metric("📜 Realized Paper P&L", f"₹{realized_pnl:+,.2f}")
    k4.metric("🏆 Net Paper P&L", f"₹{net_total_pnl:+,.2f}")

    if active_rows_html:
        st.markdown(
            "<table class='term-table'><thead>"
            "<tr><th colspan='12' class='term-head-port' style='background:#0d47a1;'>📝 ACTIVE PAPER & CHART TRADES (SAVED IN GOOGLE SHEETS: Paper_Portfolio)</th></tr>"
            "<tr style='background:#21262d;'>"
            "<th style='text-align:left;width:10%;'>STOCK</th><th style='width:11%;'>TIME</th><th style='width:6%;'>SIDE</th>"
            "<th style='width:8%;'>TYPE</th><th style='width:5%;'>QTY</th><th style='width:8%;'>ENTRY</th><th style='width:8%;'>LTP</th>"
            "<th style='width:8%;color:#f85149;'>🛑 SL</th><th style='width:8%;color:#3fb950;'>🎯 TGT</th>"
            "<th style='width:9%;'>LIVE P&L</th><th style='width:8%;'>P&L %</th><th style='width:11%;'>MODE</th>"
            "</tr></thead><tbody>" + active_rows_html + "</tbody></table>",
            unsafe_allow_html=True
        )
        ec1, ec2 = st.columns([3, 1])
        with ec1:
            exit_pick = st.selectbox("Select Active Trade to Square-Off / Exit:", ["-- Select Stock --"] + df_pp['Symbol'].tolist(), key="pp_exit_sel", label_visibility="collapsed")
        with ec2:
            if st.button("🏳️ Square-Off Selected Trade", width="stretch", key="pp_exit_btn") and exit_pick != "-- Select Stock --":
                f_s = f"{exit_pick}.NS"
                cur_p = float(lu.get(exit_pick, 0) or _SS['chart_trades'].get(f_s, {}).get('entry', 0))
                _exec_chart_trade(f_s, "EXIT", cur_p, 0, 0)
                st.rerun()
    else:
        st.info("📝 No active paper trades right now. Open any chart in Grid (1, 2, 4, 6) and click BUY or SELL!")

    with st.expander("📜 Closed Paper Trades Ledger (Google Sheet: Paper_TradeBook)", expanded=True):
        if not df_pt.empty:
            st.dataframe(df_pt.iloc[::-1], use_container_width=True, hide_index=True)
            if st.button("🗑️ Clear Closed Paper TradeBook", key="clr_pt_btn"):
                save_paper_tradebook_df(pd.DataFrame(columns=df_pt.columns))
                st.rerun()
        else:
            st.caption("No closed paper trades yet.")

def _back_to_mini_charts():
    st.session_state.grid_layout_mode = "Off"
    st.session_state.pro_grid_radio_key = "Off"
    _UI['grid_layout_mode'] = "Off"

def _clear_all_pro_charts():
    st.session_state.pinned_stocks = []
    _UI['pinned_stocks'] = []
    st.session_state.grid_layout_mode = "Off"
    st.session_state.pro_grid_radio_key = "Off"
    _UI['grid_layout_mode'] = "Off"

def _on_pro_theme_change():
    _UI['pro_grid_theme'] = st.session_state.get('pro_theme_sel_key', 'Light (White)')
    st.session_state.pro_grid_theme = _UI['pro_grid_theme']

def _close_pro_chart(s_ft, current_grid_syms):
    active_list = list(st.session_state.pinned_stocks)
    if not active_list and current_grid_syms:
        active_list = list(current_grid_syms)
    if s_ft in active_list:
        active_list.remove(s_ft)
    st.session_state.pinned_stocks = active_list
    _UI['pinned_stocks'] = list(active_list)
    new_mode = _calc_grid_mode(len(active_list))
    st.session_state.grid_layout_mode = new_mode
    st.session_state.pro_grid_radio_key = new_mode
    _UI['grid_layout_mode'] = new_mode

def _on_pin_checkbox_change(fetch_sym, display_sym, cb_key):
    pin_val = st.session_state.get(cb_key, False)
    if pin_val:
        if fetch_sym not in st.session_state.pinned_stocks:
            if len(st.session_state.pinned_stocks) >= 6:
                st.session_state.pinned_stocks.pop(0)
            st.session_state.pinned_stocks.append(fetch_sym)
        st.session_state.inspected_stock = display_sym
        _UI['inspected_stock'] = display_sym
    else:
        if fetch_sym in st.session_state.pinned_stocks:
            st.session_state.pinned_stocks.remove(fetch_sym)
    _UI['pinned_stocks'] = list(st.session_state.pinned_stocks)
    new_mode = _calc_grid_mode(len(st.session_state.pinned_stocks))
    st.session_state.grid_layout_mode = new_mode
    st.session_state.pro_grid_radio_key = new_mode
    _UI['grid_layout_mode'] = new_mode

def _set_wl_sort(col_name):
    if st.session_state.wl_sort_col == col_name:
        st.session_state.wl_sort_asc = not st.session_state.wl_sort_asc
    else:
        st.session_state.wl_sort_col = col_name
        st.session_state.wl_sort_asc = True if col_name == "Symbol" else False
    _UI['wl_sort_col'] = st.session_state.wl_sort_col
    _UI['wl_sort_asc'] = st.session_state.wl_sort_asc

def _on_filter_sort_change():
    st.session_state.wl_sort_col = None
    _UI['wl_sort_col'] = None
    _UI['sort_mode'] = st.session_state.get('main_sort_sel', 'Score Wise Up ⭐')

def _on_grid_radio_change():
    sel_g = st.session_state.get('pro_grid_radio_key', 'Off')
    st.session_state.grid_layout_mode = sel_g
    _UI['grid_layout_mode'] = sel_g


# --- MINI-CHART GRID & SINGLE CHART (WITH TICK ON ALL INDICES, VOL BARS & 12-HOUR IST TIME) ---
def render_chart_grid(df_grid, show_pin_option, key_prefix, timeframe="Intraday (5m)", chart_dict=None, show_crosshair=False, show_vol=False, is_sector=False):
    if df_grid is None or df_grid.empty:
        return
    if chart_dict is None:
        chart_dict = {}

    store_5m = _SS.get('5m_store', {})
    
    valid_items = []
    for _, row in df_grid.iterrows():
        ft = row['Fetch_T']
        df_c = chart_dict.get(ft, pd.DataFrame())
        if df_c is None or df_c.empty or 'Low' not in df_c.columns or 'High' not in df_c.columns:
            if ft in store_5m and not store_5m[ft].empty:
                df_c = store_5m[ft] if ft == "^VWAP_BS" else _fix_ist_df(process_5m_data(store_5m[ft]))
        if df_c is not None and not df_c.empty and 'Low' in df_c.columns and 'High' in df_c.columns:
            valid_items.append((row, df_c))

    if not valid_items:
        return

    with st.container():
        st.markdown("<div class='pro-mini-board'></div>", unsafe_allow_html=True)
        for row, df_c in valid_items:
            with st.container():
                render_chart(
                    row, df_c,
                    show_pin=show_pin_option,
                    key_suffix=key_prefix,
                    timeframe=timeframe, show_crosshair=show_crosshair, show_vol=show_vol
                )
                if is_sector:
                    btn_lbl = "🔽 View Stocks" if st.session_state.active_sec != row['T'] else "🔼 Hide Stocks"
                    if st.button(btn_lbl, key=f"btn_sec_{row['Fetch_T']}", width="stretch"):
                        st.session_state.active_sec = None if st.session_state.active_sec == row['T'] else row['T']

def render_chart(row, df_chart, show_pin=True, key_suffix="", timeframe="Intraday (5m)", show_crosshair=False, show_vol=False):
    if df_chart is None or df_chart.empty or 'Low' not in df_chart.columns or 'High' not in df_chart.columns:
        return

    display_sym = row['T']
    fetch_sym = row['Fetch_T']
    pct_val = float(row.get('W_C', row['Day_C'])) if timeframe == "Weekly Chart" else float(row['Day_C'])
    color_hex = "#da3633" if pct_val < 0 else "#2ea043"
    sign = "+" if pct_val > 0 else ""
    if fetch_sym == "^VWAP_BS":
        tv_link = "https://in.tradingview.com/"
        display_title = "VWAP Buy/Sell"
    else:
        tv_link = f"https://in.tradingview.com/chart/?symbol={TV_INDICES_URL.get(fetch_sym, 'NSE:' + display_sym)}"
        display_title = display_sym

    _si = row.get('Strategy_Icon')
    strat_tag = (
        f" <span style='font-size:9.5px; background:rgba(0,191,255,0.2); border:1px solid #00BFFF; padding:0px 3px; border-radius:3px; color:#00BFFF;'>{_si}</span>"
        if isinstance(_si, str) and _si and _si != "Neutral" else ""
    )

    if timeframe == "Intraday (5m)":
        day_high, day_low, ltp_now = float(row.get('H', 0)), float(row.get('L', 0)), float(row.get('P', 0))
        if pct_val >= 0:
            intraday_pb = ((day_high - ltp_now) / day_high) * 100 if day_high > 0 else 0
            pb_tag = f" <span style='color:#FF8C00; font-size:10px;'>📉-{intraday_pb:.1f}%</span>" if intraday_pb >= 0.1 else ""
        else:
            intraday_bounce = ((ltp_now - day_low) / day_low) * 100 if day_low > 0 else 0
            pb_tag = f" <span style='color:#00BFFF; font-size:10px;'>📈+{intraday_bounce:.1f}%</span>" if intraday_bounce >= 0.1 else ""
    else:
        pb_val = float(row.get('Pullback_52W', 0))
        pb_tag = f" <span style='color:#FF8C00; font-size:10px;'>📉-{pb_val:.1f}%</span>" if pb_val >= 0.1 else ""

    title_html = (
        f"<a href='{tv_link}' target='_blank' style='color:#ffffff; text-decoration:none; line-height:1.15;'>"
        f"<b>{display_title}</b>{strat_tag}<br>"
        f"<span style='font-size:11px; color:#cccccc;'>₹{row['P']:.2f} "
        f"<span style='color:{color_hex};'>({sign}{pct_val:.2f}%)</span>{pb_tag}</span></a>"
    )

    try:
        if not df_chart.empty and 'Low' in df_chart.columns and 'High' in df_chart.columns:
            df_chart = _fix_ist_df(df_chart) if timeframe == "Intraday (5m)" else df_chart.copy()

            if timeframe == "Intraday (5m)":
                _sess_id = (df_chart.index.to_series().diff() > pd.Timedelta(minutes=120)).cumsum()
                _today_slice = df_chart[_sess_id == _sess_id.iloc[-1]].copy()

                _is_24h = fetch_sym in {"INR=X", "^GSPC", "^GDAXI", "GC=F", "SI=F", "CL=F", "NG=F", "HG=F", "^VWAP_BS"}
                _is_locked_mode = str(key_suffix).startswith("alert_5m_term") or str(key_suffix).startswith("ai_an_chart")
                _alert_dt = str(row.get('Alert_Date', '') or '').strip()[:10] if _is_locked_mode else ""
                _dt_slice = df_chart[df_chart.index.strftime('%Y-%m-%d') == _alert_dt].copy() if _alert_dt else pd.DataFrame()
                if not _dt_slice.empty:
                    df_chart = _dt_slice
                elif _is_24h or (len(_today_slice) < 12 and _today_slice.index[0].hour != 9) or len(_today_slice) > 90:
                    df_chart = df_chart.tail(75).copy()
                else:
                    df_chart = _today_slice

                _is_past_locked = bool(_alert_dt) and (_alert_dt < now_ist().strftime('%Y-%m-%d'))
                if (not df_chart.empty) and (not _is_past_locked):
                    _last_i = df_chart.index[-1]
                    _last_5m_c = float(df_chart.at[_last_i, 'Close'])
                    _live_p = float(row.get('P', 0))
                    if _live_p > 0 and _last_5m_c > 0 and (abs(_live_p - _last_5m_c) / _last_5m_c) <= 0.015:
                        df_chart.at[_last_i, 'Close'] = _live_p
                        if _live_p > float(df_chart.at[_last_i, 'High']):
                            df_chart.at[_last_i, 'High'] = _live_p
                        if _live_p < float(df_chart.at[_last_i, 'Low']) or float(df_chart.at[_last_i, 'Low']) <= 0:
                            df_chart.at[_last_i, 'Low'] = _live_p

            if df_chart.empty:
                return

            if show_pin:
                cb_key = f"cb_{fetch_sym}_{key_suffix}" if key_suffix else f"cb_{fetch_sym}"
                is_pinned = fetch_sym in st.session_state.pinned_stocks
                st.checkbox(
                    "pin", value=is_pinned, key=cb_key, label_visibility="collapsed",
                    on_change=_on_pin_checkbox_change, args=(fetch_sym, display_sym, cb_key)
                )

            
            df_chart = df_chart.dropna(subset=['Open', 'High', 'Low', 'Close']).copy()
            if df_chart.empty:
                return
            _y_lows = [float(df_chart['Low'].min())]
            _y_highs = [float(df_chart['High'].max())]
            if 'VWAP' in df_chart.columns and not df_chart['VWAP'].dropna().empty:
                _y_lows.append(float(df_chart['VWAP'].min()))
                _y_highs.append(float(df_chart['VWAP'].max()))
            if 'EMA_10' in df_chart.columns and not df_chart['EMA_10'].dropna().empty:
                _y_lows.append(float(df_chart['EMA_10'].min()))
                _y_highs.append(float(df_chart['EMA_10'].max()))
            min_val, max_val = min(_y_lows), max(_y_highs)
            y_padding = (max_val - min_val) * 0.16 if (max_val - min_val) != 0 else min_val * 0.005

            chart_times = pd.to_datetime(df_chart.index)
            x_labels = chart_times.strftime('%I:%M %p') if timeframe == "Intraday (5m)" else chart_times.strftime('%d-%b')
            n_bars = len(df_chart)
            x_idx = list(range(n_bars))

            hover_data = (
                "🕒 " + chart_times.strftime('%d-%b %I:%M %p IST') +
                "<br>O: ₹" + df_chart['Open'].round(2).astype(str) +
                " | H: ₹" + df_chart['High'].round(2).astype(str) +
                "<br>L: ₹" + df_chart['Low'].round(2).astype(str) +
                " | C: ₹" + df_chart['Close'].round(2).astype(str)
            )

            rc = dict(row=1, col=1) if show_vol else dict()
            fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.02, row_heights=[0.75, 0.25]) if show_vol else go.Figure()

            if 'Volume' in df_chart.columns:
                vol_sma = df_chart['Volume'].rolling(window=20, min_periods=1).mean()
                hv_mask = df_chart['Volume'] > (vol_sma * 1.618)
                vwap_s = df_chart.get('VWAP', pd.Series(0, index=df_chart.index))
                ema10_s = df_chart.get('EMA_10', pd.Series(0, index=df_chart.index))
                bull = df_chart['Close'] >= df_chart['Open']
                bear = df_chart['Close'] < df_chart['Open']
                mask_hv_bull = (hv_mask & (df_chart['Close'] > vwap_s) & (df_chart['Close'] > ema10_s) & bull).fillna(False)
                mask_hv_bear = (hv_mask & (df_chart['Close'] < vwap_s) & (df_chart['Close'] < ema10_s) & bear).fillna(False)
            else:
                mask_hv_bull = pd.Series(False, index=df_chart.index)
                mask_hv_bear = pd.Series(False, index=df_chart.index)

            fig.add_trace(go.Candlestick(
                x=x_idx,
                open=df_chart['Open'].tolist(),
                high=df_chart['High'].tolist(),
                low=df_chart['Low'].tolist(),
                close=df_chart['Close'].tolist(),
                increasing_line_color='#2ea043', increasing_fillcolor='#2ea043', increasing_line_width=1,
                decreasing_line_color='#da3633', decreasing_fillcolor='#da3633', decreasing_line_width=1,
                showlegend=False, hoverinfo='skip'
            ), **rc)

            if mask_hv_bull.any():
                _b_idx = [i for i, v in enumerate(mask_hv_bull.tolist()) if v]
                _b_df = df_chart[mask_hv_bull]
                fig.add_trace(go.Candlestick(
                    x=_b_idx,
                    open=_b_df['Open'].tolist(),
                    high=_b_df['High'].tolist(),
                    low=_b_df['Low'].tolist(),
                    close=_b_df['Close'].tolist(),
                    increasing_line_color='#00FF00', increasing_fillcolor='#00FF00', increasing_line_width=1.8,
                    decreasing_line_color='#00FF00', decreasing_fillcolor='#00FF00', decreasing_line_width=1.8,
                    showlegend=False, hoverinfo='skip'
                ), **rc)

            if mask_hv_bear.any():
                _s_idx = [i for i, v in enumerate(mask_hv_bear.tolist()) if v]
                _s_df = df_chart[mask_hv_bear]
                fig.add_trace(go.Candlestick(
                    x=_s_idx,
                    open=_s_df['Open'].tolist(),
                    high=_s_df['High'].tolist(),
                    low=_s_df['Low'].tolist(),
                    close=_s_df['Close'].tolist(),
                    increasing_line_color='#FF0000', increasing_fillcolor='#FF0000', increasing_line_width=1.8,
                    decreasing_line_color='#FF0000', decreasing_fillcolor='#FF0000', decreasing_line_width=1.8,
                    showlegend=False, hoverinfo='skip'
                ), **rc)

            fig.add_trace(go.Scatter(
                x=x_idx, y=df_chart['Close'], mode='lines', line=dict(color='rgba(0,0,0,0)'),
                showlegend=False, hoverinfo='text',
                text=hover_data, hovertemplate="%{text}<extra></extra>"
            ), **rc)

            if timeframe == "Daily Chart":
                if 'SMA_50' in df_chart.columns: fig.add_trace(go.Scatter(x=x_idx, y=df_chart['SMA_50'], mode='lines', line=dict(color='#FFD700', width=1.3), showlegend=False, hoverinfo='skip'), **rc)
                if 'SMA_150' in df_chart.columns: fig.add_trace(go.Scatter(x=x_idx, y=df_chart['SMA_150'], mode='lines', line=dict(color='#00BFFF', width=1.3, dash='dash'), showlegend=False, hoverinfo='skip'), **rc)
                if 'SMA_200' in df_chart.columns: fig.add_trace(go.Scatter(x=x_idx, y=df_chart['SMA_200'], mode='lines', line=dict(color='#FF4500', width=1.6), showlegend=False, hoverinfo='skip'), **rc)
                if 'SMA_5' in df_chart.columns and "RSI(2)" in str(_si or "").upper():
                    fig.add_trace(go.Scatter(x=x_idx, y=df_chart['SMA_5'], mode='lines', line=dict(color='#f472b6', width=1.6), showlegend=False, hoverinfo='skip'), **rc)
            elif timeframe == "Weekly Chart":
                if 'SMA_10' in df_chart.columns: fig.add_trace(go.Scatter(x=x_idx, y=df_chart['SMA_10'], mode='lines', line=dict(color='#FFD700', width=1.3), showlegend=False, hoverinfo='skip'), **rc)
                if 'SMA_40' in df_chart.columns: fig.add_trace(go.Scatter(x=x_idx, y=df_chart['SMA_40'], mode='lines', line=dict(color='#FF4500', width=1.6), showlegend=False, hoverinfo='skip'), **rc)
            else:
                # 🔥 NEWS CHART STYLE SMOOTH EMA_10 & VWAP LINE (TODAY'S SESSION)
                df_chart['EMA_10'] = df_chart['Close'].ewm(span=10, adjust=False).mean()
                tag_pos = max(0, int(n_bars * 0.56))
                tag_idx = x_idx[tag_pos]
                has_vwap = 'VWAP' in df_chart.columns
                has_ema = 'EMA_10' in df_chart.columns
                last_vwap = float(df_chart['VWAP'].iloc[-1]) if has_vwap else 0.0
                last_ema = float(df_chart['EMA_10'].iloc[-1]) if has_ema else 0.0
                tag_y_vwap = float(df_chart['VWAP'].iloc[tag_pos]) if has_vwap else 0.0
                tag_y_ema = float(df_chart['EMA_10'].iloc[tag_pos]) if has_ema else 0.0

                v_shift, e_shift = 0, 0
                if has_vwap and has_ema and abs(tag_y_vwap - tag_y_ema) / max(max_val - min_val, 0.001) < 0.10:
                    if tag_y_vwap >= tag_y_ema:
                        v_shift, e_shift = 6, -6
                    else:
                        v_shift, e_shift = -6, 6

                if has_vwap:
                    fig.add_trace(go.Scatter(
                        x=x_idx, y=df_chart['VWAP'], mode='lines',
                        line=dict(color='#FFD700', width=1.5, dash='3px,3px', shape='spline', smoothing=0.8),
                        showlegend=False, hoverinfo='skip'
                    ), **rc)
                    fig.add_annotation(
                        x=tag_idx, y=tag_y_vwap, text=f"V:{last_vwap:.1f}",
                        showarrow=False, xanchor="left", yanchor="middle", yshift=v_shift,
                        font=dict(color="#161b22", size=8.5, family="monospace", weight="bold"),
                        bgcolor="#FFD700", borderpad=1.5, **rc
                    )
                if has_ema:
                    fig.add_trace(go.Scatter(
                        x=x_idx, y=df_chart['EMA_10'], mode='lines',
                        line=dict(color='#00BFFF', width=1.5, dash='5px,3px', shape='spline', smoothing=0.8),
                        showlegend=False, hoverinfo='skip'
                    ), **rc)
                    fig.add_annotation(
                        x=tag_idx, y=tag_y_ema, text=f"E:{last_ema:.1f}",
                        showarrow=False, xanchor="left", yanchor="middle", yshift=e_shift,
                        font=dict(color="#161b22", size=8.5, family="monospace", weight="bold"),
                        bgcolor="#00BFFF", borderpad=1.5, **rc
                    )

                # 🎯 MINI-CHART CVD FLIP ARROWS (▲ Below Candle on Green Flip | 🔻 Above Candle on Red Flip)
                bull_flips_mc, bear_flips_mc = ([], []) if fetch_sym == "^VWAP_BS" else _detect_5m_cvd_flips(df_chart)
                for _bf_idx in bull_flips_mc:
                    fig.add_annotation(
                        x=_bf_idx, y=float(df_chart['Low'].iloc[_bf_idx]),
                        text="▲", showarrow=False,
                        xanchor="center", yanchor="top", yshift=-2,
                        font=dict(size=10, color="#00e676"), **rc
                    )
                for _sf_idx in bear_flips_mc:
                    fig.add_annotation(
                        x=_sf_idx, y=float(df_chart['High'].iloc[_sf_idx]),
                        text="🔻", showarrow=False,
                        xanchor="center", yanchor="bottom", yshift=2,
                        font=dict(size=9.5), **rc
                    )

            if show_vol and 'Volume' in df_chart.columns:
                vol_colors = [
                    '#00FF00' if mask_hv_bull.iloc[i] else ('#FF0000' if mask_hv_bear.iloc[i] else ('rgba(46, 160, 67, 0.45)' if df_chart['Close'].iloc[i] >= df_chart['Open'].iloc[i] else 'rgba(218, 54, 51, 0.45)'))
                    for i in range(n_bars)
                ]
                fig.add_trace(go.Bar(x=x_idx, y=df_chart['Volume'], marker_color=vol_colors, showlegend=False, hoverinfo='skip'), row=2, col=1)
                fig.update_yaxes(showspikes=False, showgrid=False, zeroline=False, showticklabels=False, showline=False, fixedrange=True, row=2, col=1)

            _right_pad = max(3.5, float(n_bars) * 0.065)
            x_full_range = [-0.8, float(n_bars) + _right_pad]

            
            _is_an_chart = (
                str(key_suffix).startswith("alert_5m_term")
                or str(key_suffix).startswith("ai_an_chart")
                or str(key_suffix).startswith("leg_an_chart")
            )
            _an_oc = str(row.get("Alert_Outcome", "") or "").upper()
            _an_st = str(row.get("Alert_Status", "") or "").upper()
            _is_hit_closed = _is_an_chart and (
                _an_oc in ("TGT", "SL") or ("TGT HIT" in _an_st) or ("SL HIT" in _an_st)
            )

            fig.update_layout(
                autosize=True,
                margin=dict(l=2, r=38 if show_crosshair else 12, t=2, b=16 if show_crosshair else 2),
                height=240 if show_vol else 205,
                paper_bgcolor='#0b0e14', plot_bgcolor='#0b0e14',
                showlegend=False, xaxis_rangeslider_visible=False,
                hovermode='closest' if show_crosshair else False, dragmode=False,
                meta={
                    "times": (
                        chart_times.strftime("%d/%m %H:%M").tolist()
                        if timeframe == "Intraday (5m)"
                        else chart_times.strftime("%d/%m/%y").tolist()
                    )
                }
            )

            if _is_hit_closed:
                _side_an = str(row.get("Alert_Side", "BUY") or "BUY").upper()
                _is_buy_an = (_side_an == "BUY")
                _ext_an = float(row.get("Alert_Exit", 0) or 0)
                _now_an = float(row.get("Alert_Now", row.get("P", 0)) or row.get("P", 0))
                _qty_an = int(row.get("Alert_Qty", 0) or 0)
                _pnl_rs_an = float(row.get("Alert_PnL_Rs", 0.0) or 0.0)
                _pnl_pct_an = float(row.get("Alert_PnL_Pct", 0.0) or 0.0)

                _p_col_an = "#3fb950" if _pnl_rs_an >= 0 else "#f85149"
                _p_sign_an = "+" if _pnl_rs_an > 0 else ""
                _hit_badge = "🎯TGT" if (_an_oc == "TGT" or "TGT HIT" in _an_st) else "🛑SL"

                if _is_buy_an:
                    _post_pct = ((_now_an - _ext_an) / _ext_an * 100.0) if _ext_an > 0 else 0.0
                    _post_amt = (_now_an - _ext_an) * _qty_an if (_ext_an > 0 and _qty_an > 0) else 0.0
                else:
                    _post_pct = ((_ext_an - _now_an) / _ext_an * 100.0) if _ext_an > 0 else 0.0
                    _post_amt = (_ext_an - _now_an) * _qty_an if (_ext_an > 0 and _qty_an > 0) else 0.0

                _ps_col_an = "#3fb950" if _post_pct >= 0 else "#f85149"
                _ps_sign_an = "+" if _post_amt > 0 else ""

                _closed_left_html = (
                    f"<a href='{tv_link}' target='_blank' style='color:#ffffff; text-decoration:none;'>"
                    f"<b>{display_title}</b></a> "
                    f"<span style='font-size:9.5px; color:{_p_col_an};'><b>{_hit_badge}</b></span><br>"
                    f"<span style='font-size:10px; color:#ffd700;'>Now: ₹{_now_an:.1f} "
                    f"<span style='color:{_ps_col_an};'>({_post_pct:+.1f}%, {_ps_sign_an}₹{_post_amt:,.0f})</span></span>"
                )
                _closed_right_html = (
                    f"<span style='color:{_p_col_an};'><b>{_p_sign_an}₹{_pnl_rs_an:,.0f} ({_p_sign_an}{_pnl_pct_an:.1f}%)</b></span>"
                )

                fig.add_annotation(
                    text=_closed_left_html, xref="paper", yref="paper",
                    x=0, xanchor="left", xshift=28, y=0.98, yanchor="top", align="left",
                    showarrow=False, font=dict(size=11.5, color="#ffffff"),
                    bgcolor="rgba(0,0,0,0)", borderwidth=0
                )
                fig.add_annotation(
                    text=_closed_right_html, xref="paper", yref="paper",
                    x=1, xanchor="right", xshift=-2, y=0.98, yanchor="top", align="right",
                    showarrow=False, font=dict(size=10, color=_p_col_an, family="monospace"),
                    bgcolor="rgba(0,0,0,0)", borderwidth=0
                )
            else:
                fig.add_annotation(
                    text=title_html, xref="paper", yref="paper",
                    x=0, xanchor="left", xshift=28, y=0.98, yanchor="top", align="left",
                    showarrow=False, font=dict(size=11.5, color="#ffffff"),
                    bgcolor="rgba(0,0,0,0)", borderwidth=0
                )
                

            # 🔥 MINI-CHART ENTRY, STOP LOSS, TAKE PROFIT & VERTICAL LINE (AI Predictions Style)
            _is_locked_mc = str(key_suffix).startswith("alert_5m_term") or str(key_suffix).startswith("ai_an_chart") or str(key_suffix).startswith("leg_an_chart")
            _active_tr_mc = None
            if _is_locked_mc:
                _row_ent = float(row.get('Alert_Entry', 0) or 0)
                if _row_ent > 0:
                    _active_tr_mc = {
                        'side': row.get('Alert_Side', 'BUY'),
                        'entry': _row_ent,
                        'sl': float(row.get('Alert_SL', 0) or 0),
                        'target': float(row.get('Alert_TGT', 0) or 0),
                        'alert_time': str(row.get('Alert_Time', '') or '').strip(),
                        'alert_status': str(row.get('Alert_Status', '') or '').strip()
                    }
                elif key_suffix == "alert_5m_term":
                    _lk_mc = _SS.get('popup_locked_stocks', {}).get(display_sym)
                    if _lk_mc:
                        _active_tr_mc = {
                            'side': _lk_mc.get('side', 'BUY'),
                            'entry': _lk_mc.get('opt_entry', _lk_mc.get('ltp', 0)),
                            'sl': _lk_mc.get('sl', 0),
                            'target': _lk_mc.get('tg', 0),
                            'alert_time': str(_lk_mc.get('lock_time', '') or '').strip(),
                            'alert_status': str(_lk_mc.get('status', '') or '').strip()
                        }
            if not _active_tr_mc:
                _active_tr_mc = _SS.get('chart_trades', {}).get(fetch_sym)
            if _active_tr_mc:
                _mc_ent = float(_active_tr_mc.get('entry', 0))
                _mc_sl = float(_active_tr_mc.get('sl', 0))
                _mc_tg = float(_active_tr_mc.get('target', 0))
                _mc_side = str(_active_tr_mc.get('side', 'BUY')).upper()
                _is_b_mc = (_mc_side == 'BUY')
                _ent_col = "#00e5ff" if _is_b_mc else "#ff9100"

                # Status badge (AI Predictions laaga)
                _st_raw = str(_active_tr_mc.get('alert_status', '')).upper()
                if "TGT" in _st_raw:
                    _st_tag = "🎯TGT"
                elif "SL" in _st_raw:
                    _st_tag = "🛑SL"
                elif "EOD" in _st_raw:
                    _st_tag = "🔒EOD"
                elif "WAIT" in _st_raw or "NO ENTRY" in _st_raw:
                    _st_tag = "⏳WAIT"
                else:
                    _st_tag = "⚡LIVE"

                # Exact Trigger Candle Vertical Dotted Line
                _al_tm = str(_active_tr_mc.get('alert_time', '') or '').strip()
                if _al_tm and isinstance(df_chart.index, pd.DatetimeIndex) and len(df_chart) > 0:
                    try:
                        try:
                            _tp = pd.to_datetime(_al_tm, format='%I:%M %p')
                        except Exception:
                            _tp = pd.to_datetime(_al_tm)
                        _target_mins = _tp.hour * 60 + _tp.minute
                        if 555 <= _target_mins <= 930:
                            _bar_mins = df_chart.index.hour * 60 + df_chart.index.minute
                            _sig_x = int(np.argmin(np.abs(_bar_mins - _target_mins)))
                            if 0 <= _sig_x < len(df_chart):
                                fig.add_vline(
                                    x=_sig_x,
                                    line_dash="dot",
                                    line_color="#cbd5e1",
                                    line_width=1.0,
                                    opacity=0.38,
                                    layer="below",
                                    **rc
                                )
                    except Exception:
                        pass
                elif str(key_suffix).startswith("leg_an_chart") and isinstance(df_chart.index, pd.DatetimeIndex) and len(df_chart) > 0:
                    _leg_ed = str(row.get('Alert_Date', '') or '').strip()[:10]
                    if _leg_ed:
                        _m_idx = np.where(df_chart.index.strftime('%Y-%m-%d') == _leg_ed)[0]
                        if len(_m_idx) > 0:
                            fig.add_vline(
                                x=int(_m_idx[0]), line_dash="dot", line_color="#cbd5e1",
                                line_width=1.0, opacity=0.45, layer="below", **rc
                            )
                # Dotted Entry, SL & TGT Lines (5m -> Non-Shrink Badges | Daily/Weekly -> Full Dotted Lines)
                _is_5m_mc = (timeframe == "Intraday (5m)")
                _c_lo_mc = float(df_chart['Low'].min())
                _c_hi_mc = float(df_chart['High'].max())
                _pad_lo_mc = max((_c_hi_mc - _c_lo_mc) * 0.18, _mc_ent * 0.002)
                _pad_hi_mc = max((_c_hi_mc - _c_lo_mc) * 0.14, _mc_ent * 0.002)
                _sl_pct_mc = abs(_mc_ent - _mc_sl) / max(_mc_ent, 1.0) * 100.0 if _mc_ent > 0 else 0.0
                _tg_pct_mc = abs(_mc_tg - _mc_ent) / max(_mc_ent, 1.0) * 100.0 if _mc_ent > 0 else 0.0

                if _mc_ent > 0:
                    _ent_txt_mc = f"{'BUY' if _is_b_mc else 'SELL'} ₹{_mc_ent:.1f} {_st_tag}"
                    if (not _is_5m_mc) or ((_c_lo_mc - _pad_lo_mc) <= _mc_ent <= (_c_hi_mc + _pad_hi_mc)):
                        fig.add_hline(
                            y=_mc_ent, line_dash="dot", line_color=_ent_col, line_width=1.1,
                            annotation_text=_ent_txt_mc, annotation_position="top left",
                            annotation_font=dict(size=8.5, color="#000000", family="monospace", weight="bold"),
                            annotation_bgcolor=_ent_col, **rc
                        )
                        if not _is_5m_mc:
                            min_val, max_val = min(min_val, _mc_ent), max(max_val, _mc_ent)
                    else:
                        fig.add_annotation(
                            text=_ent_txt_mc, xref="paper", yref="paper", x=0.50, y=0.02,
                            xanchor="center", yanchor="bottom", showarrow=False,
                            font=dict(size=8.5, color="#000000", family="monospace", weight="bold"),
                            bgcolor=_ent_col, borderpad=2
                        )

                if _mc_sl > 0:
                    _sl_txt_mc = f"SL ₹{_mc_sl:.1f}" if _is_5m_mc else f"SL ₹{_mc_sl:.1f} (-{_sl_pct_mc:.1f}%)"
                    if (not _is_5m_mc) or ((_c_lo_mc - _pad_lo_mc) <= _mc_sl <= (_c_hi_mc + _pad_hi_mc)):
                        fig.add_hline(
                            y=_mc_sl, line_dash="dot", line_color="#ff5252", line_width=1.1,
                            annotation_text=_sl_txt_mc,
                            annotation_position="bottom left" if _is_b_mc else "top left",
                            annotation_font=dict(size=8.5, color="#000000", family="monospace", weight="bold"),
                            annotation_bgcolor="#ff6b6b", **rc
                        )
                        if not _is_5m_mc:
                            min_val, max_val = min(min_val, _mc_sl), max(max_val, _mc_sl)
                    else:
                        fig.add_annotation(
                            text=_sl_txt_mc,
                            xref="paper", yref="paper", x=0.01, y=(0.02 if _is_b_mc else 0.79),
                            xanchor="left", yanchor=("bottom" if _is_b_mc else "top"), showarrow=False,
                            font=dict(size=8.5, color="#000000", family="monospace", weight="bold"),
                            bgcolor="#ff6b6b", borderpad=2
                        )

                if _mc_tg > 0:
                    _tg_txt_mc = f"TGT ₹{_mc_tg:.1f}" if _is_5m_mc else f"TGT ₹{_mc_tg:.1f} (+{_tg_pct_mc:.1f}%)"
                    if (not _is_5m_mc) or ((_c_lo_mc - _pad_lo_mc) <= _mc_tg <= (_c_hi_mc + _pad_hi_mc)):
                        fig.add_hline(
                            y=_mc_tg, line_dash="dot", line_color="#00e676", line_width=1.1,
                            annotation_text=_tg_txt_mc,
                            annotation_position="top right" if _is_b_mc else "bottom right",
                            annotation_font=dict(size=8.5, color="#000000", family="monospace", weight="bold"),
                            annotation_bgcolor="#00e676", **rc
                        )
                        if not _is_5m_mc:
                            min_val, max_val = min(min_val, _mc_tg), max(max_val, _mc_tg)
                    else:
                        fig.add_annotation(
                            text=_tg_txt_mc,
                            xref="paper", yref="paper", x=0.99, y=(0.79 if _is_b_mc else 0.02),
                            xanchor="right", yanchor=("top" if _is_b_mc else "bottom"), showarrow=False,
                            font=dict(size=8.5, color="#000000", family="monospace", weight="bold"),
                            bgcolor="#00e676", borderpad=2
                        )

            elif (
                timeframe == "Intraday (5m)"
                and fetch_sym != "^VWAP_BS"
                and key_suffix in ("main_buy", "main_sell", "pin", "search")
                and "AI Predictions" in str(_UI.get("watchlist_mode", ""))
            ):
                _ai_side = (
                    "SELL"
                    if (key_suffix == "main_sell" or any(k in str(_si or "") for k in ("🔴", "🔻", "SELL", "DOWN", "🩸")))
                    else ("BUY" if (key_suffix == "main_buy" or any(k in str(_si or "") for k in ("🟢", "▲", "BUY", "UP", "🚀"))) else ("BUY" if pct_val >= 0 else "SELL"))
                )
                fig, _lz = apply_locked_zone_to_ai_minichart(
                    fig,
                    df_chart=df_chart,
                    sym=display_sym,
                    side=_ai_side,
                    strat_name=str(_si or ""),
                    row=row,
                    rc=rc,
                )
                
            elif (
                timeframe in ("Intraday (5m)", "Daily Chart", "Weekly Chart")
                and fetch_sym != "^VWAP_BS"
                and key_suffix in ("main_buy", "main_sell", "pin", "search")
                and str(_UI.get("watchlist_mode", "")) in ("Legendary Strategy 🏆", "Swing Trading 📈")
            ):
                fig, _leg_z = apply_legendary_levels_to_daily_chart(
                    fig, df_chart=df_chart, sym=display_sym,
                    strat_name=str(_si or ""), row=row, rc=rc, timeframe=timeframe
                )
                if _leg_z and timeframe != "Intraday (5m)":
                    min_val = min(min_val, _leg_z["sl"], _leg_z["tgt"], _leg_z["entry"])
                    max_val = max(max_val, _leg_z["sl"], _leg_z["tgt"], _leg_z["entry"])
            t_step = max(1, n_bars // 4)
            _y_rng_final = [min_val - (y_padding * 1.45), max_val + (y_padding * 2.6)]

            if show_vol:
                fig.update_xaxes(
                    range=x_full_range, autorange=False,
                    showspikes=show_crosshair, spikemode='across+toaxis', spikesnap='cursor',
                    spikethickness=1, spikedash='dash', spikecolor='#8b949e',
                    showgrid=False, zeroline=False, showticklabels=False, showline=False, fixedrange=True,
                    row=1, col=1
                )
                fig.update_xaxes(
                    range=x_full_range, autorange=False,
                    showspikes=show_crosshair, spikemode='across+toaxis', spikesnap='cursor',
                    spikethickness=1, spikedash='dash', spikecolor='#8b949e',
                    tickvals=x_idx[::t_step], ticktext=list(x_labels[::t_step]),
                    tickfont=dict(color='#8b949e', size=8.5),
                    showgrid=False, zeroline=False, showticklabels=show_crosshair, showline=False, fixedrange=True,
                    row=2, col=1
                )
            else:
                fig.update_xaxes(
                    range=x_full_range, autorange=False,
                    showspikes=show_crosshair, spikemode='across+toaxis', spikesnap='cursor',
                    spikethickness=1, spikedash='dash', spikecolor='#8b949e',
                    tickvals=x_idx[::t_step], ticktext=list(x_labels[::t_step]),
                    tickfont=dict(color='#8b949e', size=8.5),
                    showgrid=False, zeroline=False, showticklabels=show_crosshair, showline=False, fixedrange=True
                )

            fig.update_yaxes(
                showspikes=show_crosshair, spikemode='across+toaxis', spikesnap='cursor',
                spikethickness=1, spikedash='dash', spikecolor='#8b949e',
                showgrid=False, zeroline=False, showticklabels=show_crosshair, showline=False,
                side='right', tickfont=dict(color="#ffffff", size=9),
                fixedrange=True, range=_y_rng_final, **rc
            )

            st.plotly_chart(
                fig,
                width="stretch",
                key=f"plot_{fetch_sym}_{key_suffix}_{timeframe}_{show_vol}_{show_crosshair}",
                config={
                    "displayModeBar": "hover",
                    "displaylogo": False,
                    "modeBarButtonsToRemove": [
                        "toImage",
                        "zoom2d", "pan2d", "select2d", "lasso2d",
                        "zoomIn2d", "zoomOut2d", "autoScale2d", "resetScale2d",
                        "hoverClosestCartesian", "hoverCompareCartesian", "toggleSpikelines"
                    ],
                },
            )

    except Exception as e:
        st.markdown(f"<div style='height:150px; display:flex; align-items:center; justify-content:center; color:#888;'>Chart error: {e}</div>", unsafe_allow_html=True)


# --- SUPERTREND & PINE SCRIPT V6 HELPERS ---
def _calc_supertrend(df_c, period=7, mult=3.0):
    try:
        hl2 = (df_c['High'] + df_c['Low']) / 2.0
        tr = pd.concat([df_c['High'] - df_c['Low'], (df_c['High'] - df_c['Close'].shift(1)).abs(), (df_c['Low'] - df_c['Close'].shift(1)).abs()], axis=1).max(axis=1)
        atr = tr.ewm(span=period, adjust=False).mean()
        up, dn = hl2 - (mult * atr), hl2 + (mult * atr)
        st_line = pd.Series(index=df_c.index, dtype=float)
        trend = 1
        for i in range(len(df_c)):
            if i == 0:
                st_line.iloc[i] = up.iloc[i]
                continue
            if df_c['Close'].iloc[i - 1] > up.iloc[i - 1]: up.iloc[i] = max(up.iloc[i], up.iloc[i - 1])
            if df_c['Close'].iloc[i - 1] < dn.iloc[i - 1]: dn.iloc[i] = min(dn.iloc[i], dn.iloc[i - 1])
            if df_c['Close'].iloc[i] > dn.iloc[i - 1]: trend = 1
            elif df_c['Close'].iloc[i] < up.iloc[i - 1]: trend = -1
            st_line.iloc[i] = up.iloc[i] if trend == 1 else dn.iloc[i]
        return st_line
    except Exception:
        return pd.Series(dtype=float)

def _wma_series(s, length):
    length = max(2, int(length))
    weights = np.arange(1, length + 1, dtype=float)
    return s.rolling(length, min_periods=1).apply(lambda x: np.dot(x, weights[-len(x):]) / weights[-len(x):].sum(), raw=True)

def _compute_pinescript_suite(df_p):
    """Computes attached Pine Script v6: Swing Ribbon + Breakout + Big Trader + MTF + Avoid Zone + Trend Speed Analyzer"""
    c = df_p['Close'].astype(float)
    o = df_p['Open'].astype(float)
    h = df_p['High'].astype(float)
    l = df_p['Low'].astype(float)
    v = df_p['Volume'].fillna(0.0).astype(float) if 'Volume' in df_p.columns else pd.Series(0.0, index=df_p.index)

    fast_ma = _wma_series(c, 25)
    slow_ma = _wma_series(c, 35)
    fast_d = np.sign(fast_ma.diff(2).fillna(0.0))
    slow_d = np.sign(slow_ma.diff(2).fillna(0.0))
    close_p = c - fast_ma

    rib_colors = []
    for fd, sd, cp in zip(fast_d, slow_d, close_p):
        if fd > 0:
            col = ("#22c55e" if cp > 0 else "#b1c154") if sd > 0 else "#eab308"
        elif fd < 0:
            col = ("#ef4444" if cp < 0 else "#f97316") if sd < 0 else "#eab308"
        else:
            col = "#eab308"
        rib_colors.append(col)

    prev_c = c.shift(1)
    tr = pd.concat([h - l, (h - prev_c).abs(), (l - prev_c).abs()], axis=1).max(axis=1)
    atr20 = tr.ewm(alpha=1/20, adjust=False).mean()
    atr20_sma = atr20.rolling(20, min_periods=5).mean()
    is_comp = atr20 < atr20_sma

    ltf_basis = c.rolling(20, min_periods=5).mean()
    ltf_dev = 0.5 * c.rolling(20, min_periods=5).std().fillna(0.0)
    ltf_upper = ltf_basis + ltf_dev
    ltf_lower = ltf_basis - ltf_dev

    htf_ema21 = c.ewm(span=21 * 6, adjust=False).mean()
    htf_up = c > htf_ema21
    htf_dn = c < htf_ema21
    mtf_ema20 = c.ewm(span=20, adjust=False).mean()
    mtf_ema100 = c.ewm(span=100, adjust=False).mean()
    mtf_ema200 = c.ewm(span=200, adjust=False).mean()

    t_mins = df_p.index.hour * 60 + df_p.index.minute
    in_avoid = ((t_mins >= 555) & (t_mins < 570)) | ((t_mins >= 900) & (t_mins < 930))
    vol_spike = v > (v.rolling(20, min_periods=5).mean() * 2.0)
    near_high = c >= (h.rolling(20, min_periods=5).max() * 0.98)
    near_low = c <= (l.rolling(20, min_periods=5).min() * 1.02)

    turn_buy = vol_spike & near_low & htf_up & (~in_avoid)
    turn_sell = vol_spike & near_high & htf_dn & (~in_avoid)

    max_len = 50.0
    accel_mult = 5.0
    max_abs_c = c.abs().rolling(200, min_periods=1).max().replace(0, 1.0)
    c_norm = (c + max_abs_c) / (2.0 * max_abs_c)
    dyn_len = 5.0 + c_norm * (max_len - 5.0)

    delta_c = c.diff().abs().fillna(0.0)
    max_delta_c = delta_c.rolling(200, min_periods=1).max().replace(0, 1.0)
    accel_fac = delta_c / max_delta_c
    alpha_s = ((2.0 / (dyn_len + 1.0)) * (1.0 + accel_fac * accel_mult)).clip(upper=1.0)

    dyn_ema = np.zeros(len(c))
    c_vals = c.values
    a_vals = alpha_s.values
    for i in range(len(c_vals)):
        dyn_ema[i] = c_vals[i] if i == 0 else (a_vals[i] * c_vals[i] + (1.0 - a_vals[i]) * dyn_ema[i - 1])
    dyn_ema_s = pd.Series(dyn_ema, index=df_p.index)
    wma2 = _wma_series(c, 2)
    dyn_col = np.where(wma2 > dyn_ema_s, "#00ff00", "#ff0000")

    c_rma = c.ewm(alpha=1/10, adjust=False).mean().values
    o_rma = o.ewm(alpha=1/10, adjust=False).mean().values
    speed_arr = np.zeros(len(c_vals))
    bull_waves, bear_waves = [], []
    cur_spd = 0.0
    for i in range(len(c_vals)):
        if i > 0:
            if c_vals[i] > dyn_ema[i] and c_vals[i - 1] <= dyn_ema[i - 1]:
                if cur_spd < 0: bear_waves.append(abs(cur_spd))
                cur_spd = c_rma[i] - o_rma[i]
            elif c_vals[i] < dyn_ema[i] and c_vals[i - 1] >= dyn_ema[i - 1]:
                if cur_spd > 0: bull_waves.append(abs(cur_spd))
                cur_spd = c_rma[i] - o_rma[i]
        cur_spd += (c_rma[i] - o_rma[i])
        speed_arr[i] = cur_spd

    spd_s = pd.Series(speed_arr, index=df_p.index)
    min_spd = spd_s.rolling(100, min_periods=5).min()
    max_spd = spd_s.rolling(100, min_periods=5).max()
    norm_spd = ((spd_s - min_spd) / (max_spd - min_spd).replace(0, 1.0)).fillna(0.5)
    spd_colors = [
        ("#00ff00" if ns > 0.75 else "#82ffc3") if sp >= 0 else ("#ff0000" if ns < 0.25 else "#f78c8c")
        for sp, ns in zip(speed_arr, norm_spd)
    ]

    bull_avg = float(np.mean(bull_waves[-100:])) if bull_waves else 1.0
    bear_avg = float(np.mean(bear_waves[-100:])) if bear_waves else 1.0
    bull_max = float(np.max(bull_waves[-100:])) if bull_waves else 1.0
    bear_max = float(np.max(bear_waves[-100:])) if bear_waves else 1.0
    cur_w = float(speed_arr[-1]) if len(speed_arr) > 0 else 0.0
    cur_rat_avg = round(cur_w / (bull_avg if cur_w >= 0 else bear_avg), 2)
    cur_rat_max = round(cur_w / (bull_max if cur_w >= 0 else bear_max), 2)
    dom_avg_ratio = round(bull_avg / max(bear_avg, 0.001), 2) if bull_avg >= bear_avg else round(bear_avg / max(bull_avg, 0.001), 2)
    dom_avg_txt = f"Bullish +{dom_avg_ratio}x" if bull_avg >= bear_avg else f"Bearish -{dom_avg_ratio}x"
    dom_col = "#00ff00" if bull_avg >= bear_avg else "#ff4d4d"

    return {
        'fast_ma': fast_ma, 'slow_ma': slow_ma, 'rib_col': rib_colors,
        'ltf_up': ltf_upper, 'ltf_lo': ltf_lower, 'ltf_mid': ltf_basis,
        'mtf20': mtf_ema20, 'mtf100': mtf_ema100, 'mtf200': mtf_ema200,
        'turn_buy': turn_buy, 'turn_sell': turn_sell,
        'dyn_ema': dyn_ema_s, 'dyn_col': dyn_col, 'spd_col': spd_colors,
        'wave_tbl': {'rat_avg': f"{cur_rat_avg}x", 'rat_max': f"{cur_rat_max}x", 'dom': dom_avg_txt, 'col': dom_col}
    }


# --- PRO GRID CHART ENGINE (ZERO-FLICKER IN-PLACE LIVE UPDATE + 100% ZOOM MEMORY) ---
def render_pro_grid_chart(fetch_sym, row_data, df_c, timeframe, theme_mode, active_inds, chart_height=330, key_idx=0, current_grid_syms=None):
    disp_sym = row_data.get('T', fetch_sym.replace('.NS', ''))
    tf_short = "5m (5D)" if timeframe == "Intraday (5m)" else ("1D" if timeframe == "Daily Chart" else "1W")
    ltp_v = float(row_data.get('P', 0))
    chg_v = float(row_data.get('Day_C', 0))
    c_col = "#4ade80" if chg_v >= 0 else "#f87171"
    if current_grid_syms is None:
        current_grid_syms = []

    if "upd_sltg" in st.query_params:
        try:
            _parts = str(st.query_params["upd_sltg"]).split("|")
            st.query_params.clear()
            if len(_parts) >= 5:
                _u_sym, _u_ent, _u_sl, _u_tg, _u_ot = _parts[0], float(_parts[1]), float(_parts[2]), float(_parts[3]), _parts[4]
                _update_chart_sl_tg(_u_sym, _u_ent, _u_sl, _u_tg, _u_ot)
            elif len(_parts) == 3:
                _u_sym, _u_sl, _u_tg = _parts[0], float(_parts[1]), float(_parts[2])
                _update_chart_sl_tg(_u_sym, 0.0, _u_sl, _u_tg, "MARKET")
        except Exception:
            pass

    prod_mode = _UI.get('trade_prod', 'INTRADAY')
    prod_badge_txt = "⚡ INTRADAY" if prod_mode == "INTRADAY" else "📦 LONGTERM"
    prod_badge_col = "#0284c7" if prod_mode == "INTRADAY" else "#7c3aed"

    atr_v = float(row_data.get('ATR', 0))
    if atr_v <= 0:
        atr_v = max(ltp_v * 0.01, 1.0)
    risk_pts = round(max(atr_v * 1.2, ltp_v * 0.005), 2)
    rew_pts = round(risk_pts * 2.0, 2)

    buy_sl, buy_tg = round(ltp_v - risk_pts, 2), round(ltp_v + rew_pts, 2)
    sell_sl, sell_tg = round(ltp_v + risk_pts, 2), round(ltp_v - rew_pts, 2)

    close_token = f"CLOSE_{fetch_sym}_{key_idx}"
    buy_token = f"BUY_{fetch_sym}_{key_idx}"
    sell_token = f"SELL_{fetch_sym}_{key_idx}"
    exit_token = f"EXIT_{fetch_sym}_{key_idx}"
    prod_token = f"PROD_{fetch_sym}_{key_idx}"

    st.markdown("<div class='hidden-close-trigger'></div>", unsafe_allow_html=True)
    st.button(close_token, key=f"close_x_{fetch_sym}_{key_idx}", on_click=_close_pro_chart, args=(fetch_sym, current_grid_syms))

    st.markdown("<div class='hidden-close-trigger'></div>", unsafe_allow_html=True)
    st.button(buy_token, key=f"buy_btn_{fetch_sym}_{key_idx}", on_click=_exec_chart_trade, args=(fetch_sym, "BUY", ltp_v, buy_sl, buy_tg))

    st.markdown("<div class='hidden-close-trigger'></div>", unsafe_allow_html=True)
    st.button(sell_token, key=f"sell_btn_{fetch_sym}_{key_idx}", on_click=_exec_chart_trade, args=(fetch_sym, "SELL", ltp_v, sell_sl, sell_tg))

    st.markdown("<div class='hidden-close-trigger'></div>", unsafe_allow_html=True)
    st.button(exit_token, key=f"exit_btn_{fetch_sym}_{key_idx}", on_click=_exec_chart_trade, args=(fetch_sym, "EXIT", ltp_v, 0, 0))

    st.markdown("<div class='hidden-close-trigger'></div>", unsafe_allow_html=True)
    st.button(prod_token, key=f"prod_btn_{fetch_sym}_{key_idx}", on_click=_toggle_trade_prod)

    if df_c is None or df_c.empty:
        st.info(f"⏳ Loading chart data for {disp_sym}...")
        return

    df_p = _fix_ist_df(df_c) if timeframe == "Intraday (5m)" else df_c.dropna(subset=['Open', 'High', 'Low', 'Close']).copy()
    df_p = df_p.tail(375 if timeframe == "Intraday (5m)" else 500).copy()
    if df_p.empty:
        st.info(f"No valid candles for {disp_sym}")
        return

    if ltp_v > 0:
        _last_idx = df_p.index[-1]
        df_p.at[_last_idx, 'Close'] = ltp_v
        if ltp_v > float(df_p.at[_last_idx, 'High']):
            df_p.at[_last_idx, 'High'] = ltp_v
        if ltp_v < float(df_p.at[_last_idx, 'Low']) or float(df_p.at[_last_idx, 'Low']) <= 0:
            df_p.at[_last_idx, 'Low'] = ltp_v

    if 'VWAP' not in df_p.columns:
        tp = (df_p['High'] + df_p['Low'] + df_p['Close']) / 3.0
        df_p['VWAP'] = tp.expanding().mean()
    df_p['EMA10'] = df_p['Close'].ewm(span=10, adjust=False).mean()
    df_p['EMA20'] = df_p['Close'].ewm(span=20, adjust=False).mean()
    df_p['KALMAN'] = df_p['Close'].ewm(span=8, adjust=False).mean().ewm(span=5, adjust=False).mean()
    df_p['ST'] = _calc_supertrend(df_p, 7, 3.0)
    sma20 = df_p['Close'].rolling(20, min_periods=5).mean()
    std20 = df_p['Close'].rolling(20, min_periods=5).std()
    df_p['BB_UP'] = sma20 + 2.0 * std20
    df_p['BB_DN'] = sma20 - 2.0 * std20

    pine_res = _compute_pinescript_suite(df_p)

    ph = float(row_data.get('Prev_H', df_p['High'].max()))
    pl = float(row_data.get('Prev_L', df_p['Low'].min()))
    pc = float(row_data.get('Prev_C', df_p['Close'].iloc[0]))
    piv = round((ph + pl + pc) / 3.0, 2)
    r1 = round(2 * piv - pl, 2)
    s1 = round(2 * piv - ph, 2)
    sr_high = round(float(df_p['High'].max()), 2)
    sr_low = round(float(df_p['Low'].min()), 2)

    active_tr = _SS['chart_trades'].get(fetch_sym)
    pos_obj = None
    exit_btn_html = ""
    ent_lbl_html = "🔵 BUY:"
    if active_tr:
        t_side = active_tr['side']
        t_qty = int(active_tr['qty'])
        t_prod = active_tr.get('prod', 'INTRADAY')
        t_otype = active_tr.get('order_type', 'MARKET')
        t_ent = float(active_tr['entry'])
        t_sl = float(active_tr['sl'])
        t_tg = float(active_tr['target'])
        ent_lbl_html = "🟢 BUY:" if t_side == "BUY" else "🔴 SELL:"
        pnl_val = (ltp_v - t_ent) * t_qty if t_side == "BUY" else (t_ent - ltp_v) * t_qty
        pnl_pct = ((ltp_v - t_ent) / t_ent * 100.0) if t_side == "BUY" else ((t_ent - ltp_v) / t_ent * 100.0)
        pnl_sign = "+" if pnl_val >= 0 else ""
        pnl_col = "#22c55e" if pnl_val >= 0 else "#ef4444"
        pos_obj = {
            "sym": fetch_sym,
            "side": t_side,
            "prod": "INTRADAY" if t_prod == "INTRADAY" else "LONGTERM",
            "orderType": t_otype,
            "qty": t_qty,
            "entry": t_ent,
            "sl": t_sl,
            "target": t_tg,
            "ltp": ltp_v,
            "pnlVal": round(pnl_val, 2),
            "pnlPct": round(pnl_pct, 2),
            "entryColor": "#38bdf8" if t_otype == "LIMIT" else ("#22c55e" if pnl_val >= 0 else "#f97316")
        }
        exit_btn_html = (
            f"<span style='background:{pnl_col};color:#fff;padding:0px 5px;border-radius:3px;font-size:9.5px;font-weight:bold;'>"
            f"{pnl_sign}₹{pnl_val:,.1f} ({pnl_sign}{pnl_pct:.1f}%)</span>"
            f"<span class='tr-btn exit-b' onclick=\"exitChartTrade('{fetch_sym}', '{exit_token}')\" title='Exit / Square-Off & Save to Paper_TradeBook'>EXIT</span>"
        )

    candles_js, spd_candles_js, vol_js, vwap_js, ema10_js, ema20_js, kal_js, st_js, bb_u_js, bb_d_js = [], [], [], [], [], [], [], [], [], []
    p_fast_js, p_slow_js, p_up_js, p_lo_js, p_mid_js, mtf20_js, mtf100_js, mtf200_js, dyn_ema_js, markers_js = [], [], [], [], [], [], [], [], [], []
    of_footprint_js = []
    vol_sma20_s = df_p['Volume'].fillna(0).rolling(20, min_periods=1).mean() if 'Volume' in df_p.columns else pd.Series(1.0, index=df_p.index)
    running_cvd = 0.0
    prev_day_date = None
    prev_vwap_state = None
    seen_ts = set()

    for idx_i, (dt_idx, r) in enumerate(df_p.iterrows()):
        ts = int(calendar.timegm(pd.Timestamp(dt_idx).timetuple()))
        if ts in seen_ts:
            continue
        seen_ts.add(ts)
        o, h, l, c = round(float(r['Open']), 2), round(float(r['High']), 2), round(float(r['Low']), 2), round(float(r['Close']), 2)
        v = float(r.get('Volume', 0)) if pd.notna(r.get('Volume', 0)) else 0.0
        candles_js.append({'time': ts, 'open': o, 'high': h, 'low': l, 'close': c})
        sc = pine_res['spd_col'][idx_i]
        spd_candles_js.append({'time': ts, 'open': o, 'high': h, 'low': l, 'close': c, 'color': sc, 'wickColor': sc, 'borderColor': sc})
        vol_js.append({'time': ts, 'value': v, 'color': 'rgba(20, 184, 166, 0.45)' if c >= o else 'rgba(239, 68, 68, 0.45)'})

        cur_day_date = pd.Timestamp(dt_idx).date()
        vwap_val = float(r.get('VWAP', c)) if pd.notna(r.get('VWAP', c)) else c
        is_above_vwap = bool(c >= vwap_val)
        is_cvd_reset = (prev_day_date != cur_day_date) or (prev_vwap_state != is_above_vwap)

        if is_cvd_reset:
            running_cvd = 0.0
            prev_day_date = cur_day_date
            prev_vwap_state = is_above_vwap

        rng_hl = max(h - l, 0.001)
        body_loc = (c - o) / rng_hl
        wick_loc = ((c - l) - (h - c)) / rng_hl
        clv_ratio = max(0.05, min(0.95, 0.50 + 0.50 * (0.60 * body_loc + 0.40 * wick_loc)))
        buy_v = round(v * clv_ratio)
        sell_v = round(v - buy_v)
        delta_v = buy_v - sell_v
        running_cvd += delta_v

        is_cvd_positive = bool(running_cvd >= 0)

        top_p = round(h - rng_hl * 0.18, 2)
        mid_p = round((h + l) / 2.0, 2)
        bot_p = round(l + rng_hl * 0.18, 2)
        vsma_v = float(vol_sma20_s.iloc[idx_i]) if float(vol_sma20_s.iloc[idx_i]) > 0 else 1.0
        is_anchor = bool(v >= vsma_v * 2.2)

        of_footprint_js.append({
            'time': ts, 'o': o, 'h': h, 'l': l, 'c': c, 'v': round(v),
            'buy': int(buy_v), 'sell': int(sell_v),
            'delta': int(delta_v), 'cvd': int(running_cvd), 'cvd_up': is_cvd_positive,
            'reset': is_cvd_reset,
            'anchor': is_anchor, 'poc': round((o + c + mid_p) / 3.0, 2),
            'lvls': [
                {'p': top_p, 's': int(sell_v * 0.42), 'b': int(buy_v * 0.25)},
                {'p': mid_p, 's': int(sell_v * 0.36), 'b': int(buy_v * 0.45)},
                {'p': bot_p, 's': int(sell_v * 0.22), 'b': int(buy_v * 0.30)}
            ]
        })

        if pd.notna(r.get('VWAP')): vwap_js.append({'time': ts, 'value': round(float(r['VWAP']), 2)})
        if pd.notna(r.get('EMA10')): ema10_js.append({'time': ts, 'value': round(float(r['EMA10']), 2)})
        if pd.notna(r.get('EMA20')): ema20_js.append({'time': ts, 'value': round(float(r['EMA20']), 2)})
        if pd.notna(r.get('KALMAN')): kal_js.append({'time': ts, 'value': round(float(r['KALMAN']), 2)})
        if pd.notna(r.get('ST')): st_js.append({'time': ts, 'value': round(float(r['ST']), 2)})
        if pd.notna(r.get('BB_UP')): bb_u_js.append({'time': ts, 'value': round(float(r['BB_UP']), 2)})
        if pd.notna(r.get('BB_DN')): bb_d_js.append({'time': ts, 'value': round(float(r['BB_DN']), 2)})

        if pd.notna(pine_res['fast_ma'].iloc[idx_i]):
            p_fast_js.append({'time': ts, 'value': round(float(pine_res['fast_ma'].iloc[idx_i]), 2), 'color': pine_res['rib_col'][idx_i]})
        if pd.notna(pine_res['slow_ma'].iloc[idx_i]):
            p_slow_js.append({'time': ts, 'value': round(float(pine_res['slow_ma'].iloc[idx_i]), 2)})
        if pd.notna(pine_res['ltf_up'].iloc[idx_i]):
            p_up_js.append({'time': ts, 'value': round(float(pine_res['ltf_up'].iloc[idx_i]), 2)})
            p_lo_js.append({'time': ts, 'value': round(float(pine_res['ltf_lo'].iloc[idx_i]), 2)})
            p_mid_js.append({'time': ts, 'value': round(float(pine_res['ltf_mid'].iloc[idx_i]), 2), 'color': pine_res['rib_col'][idx_i]})
        if pd.notna(pine_res['mtf20'].iloc[idx_i]):
            mtf20_js.append({'time': ts, 'value': round(float(pine_res['mtf20'].iloc[idx_i]), 2)})
            mtf100_js.append({'time': ts, 'value': round(float(pine_res['mtf100'].iloc[idx_i]), 2)})
            mtf200_js.append({'time': ts, 'value': round(float(pine_res['mtf200'].iloc[idx_i]), 2)})
        if pd.notna(pine_res['dyn_ema'].iloc[idx_i]):
            dyn_ema_js.append({'time': ts, 'value': round(float(pine_res['dyn_ema'].iloc[idx_i]), 2), 'color': str(pine_res['dyn_col'][idx_i])})

        if bool(pine_res['turn_buy'].iloc[idx_i]):
            markers_js.append({'time': ts, 'position': 'belowBar', 'color': '#22c55e', 'shape': 'arrowUp', 'text': 'BIG BULL'})
        elif bool(pine_res['turn_sell'].iloc[idx_i]):
            markers_js.append({'time': ts, 'position': 'aboveBar', 'color': '#ef4444', 'shape': 'arrowDown', 'text': 'BIG BEAR'})

    is_light = "Light" in theme_mode
    bg_hex = "#ffffff" if is_light else "#0b0e14"
    txt_hex = "#111827" if is_light else "#d1d5db"
    grid_hex = "#f1f5f9" if is_light else "#141923"
    chart_dom_id = f"tv_lw_{key_idx}"
    bar_sp = 4.5 if len(current_grid_syms) >= 2 else 6.5
    wtbl = pine_res['wave_tbl']
    
    # --- 5A START ---
    _oi_grid_info = fetch_nse_oi_spurts().get(str(disp_sym).upper().strip())
    oi_badge_html = ""
    if _oi_grid_info:
        _oi_p_g = float(_oi_grid_info.get("pct_oi", 0.0) or 0.0)
        if _oi_p_g >= 5.0 and chg_v >= 0:
            oi_badge_html = f"<span style='background:#14532d;color:#4ade80;border:1px solid #22c55e;padding:0px 5px;border-radius:3px;font-size:9px;font-weight:bold;'>🔥 OI +{_oi_p_g:.1f}% Long</span>"
        elif _oi_p_g >= 5.0 and chg_v < 0:
            oi_badge_html = f"<span style='background:#7f1d1d;color:#fca5a5;border:1px solid #ef4444;padding:0px 5px;border-radius:3px;font-size:9px;font-weight:bold;'>🩸 OI +{_oi_p_g:.1f}% Short</span>"
        elif _oi_p_g <= -5.0 and chg_v >= 0:
            oi_badge_html = f"<span style='background:#78350f;color:#fde68a;border:1px solid #f59e0b;padding:0px 5px;border-radius:3px;font-size:9px;font-weight:bold;'>⚡ OI {_oi_p_g:.1f}% SC</span>"
        elif _oi_p_g <= -5.0 and chg_v < 0:
            oi_badge_html = f"<span style='background:#431407;color:#fdba74;border:1px solid #f97316;padding:0px 5px;border-radius:3px;font-size:9px;font-weight:bold;'>📉 OI {_oi_p_g:.1f}% LU</span>"
        elif _oi_p_g != 0:
            oi_badge_html = f"<span style='background:#1e293b;color:#94a3b8;padding:0px 5px;border-radius:3px;font-size:9px;font-weight:bold;'>OI {_oi_p_g:+.1f}%</span>"
    

    # 📦 LIVE PAYLOAD OBJECT (Pushed silently via 0-height script so main chart iframe NEVER reloads!)
    live_payload = {
        "sym": fetch_sym,
        "disp_sym": disp_sym,
        "tf_short": tf_short,
        "ltp_fmt": f"₹{ltp_v:,.2f}",
        "chg_fmt": f"({chg_v:+.2f}%)",
        "c_col": c_col,
        "oi_badge_html": oi_badge_html,
        "prod_badge_txt": prod_badge_txt,
        "prod_badge_col": prod_badge_col,
        "buy_title": f"Buy {disp_sym} ({prod_mode}) @ ₹{ltp_v:.2f}",
        "sell_title": f"Sell {disp_sym} ({prod_mode}) @ ₹{ltp_v:.2f}",
        "exit_btn_html": exit_btn_html,
        "ent_lbl_html": ent_lbl_html,
        "sr_high": sr_high,
        "sr_low": sr_low,
        "piv": piv,
        "r1": r1,
        "s1": s1,
        "wtbl": wtbl,
        "activePos": pos_obj,
        "cData": candles_js,
        "spdCandles": spd_candles_js,
        "vData": vol_js,
        "vwapData": vwap_js,
        "ema10Data": ema10_js,
        "ema20Data": ema20_js,
        "kalData": kal_js,
        "stData": st_js,
        "bbUpData": bb_u_js,
        "bbDnData": bb_d_js,
        "pFastData": p_fast_js,
        "pSlowData": p_slow_js,
        "pUpData": p_up_js,
        "pLoData": p_lo_js,
        "pMidData": p_mid_js,
        "mtf20Data": mtf20_js,
        "mtf100Data": mtf100_js,
        "mtf200Data": mtf200_js,
        "dynEmaData": dyn_ema_js,
        "bigMarkers": markers_js,
        "ofData": of_footprint_js,
    }

    # 🔒 100% STATIC HTML TEMPLATE PER (fetch_sym, timeframe, theme_mode, key_idx) -> NEVER BLINKS ON 30s REFRESH!
    static_html_code = f"""
    <!DOCTYPE html>
    <html>
    <head>
    <script src="https://unpkg.com/lightweight-charts@4.1.3/dist/lightweight-charts.standalone.production.js"></script>
    <style>
        body {{
            margin: 0; padding: 0; background: {bg_hex};
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, monospace;
            overflow: hidden; border: 1px solid #2b313f; border-radius: 6px;
            height: 100vh; display: flex; flex-direction: column; box-sizing: border-box;
        }}
        .hdr-bar {{
            background: #111622; color: #fff; padding: 3px 6px; display: flex; justify-content: space-between; align-items: center;
            border-bottom: 1px solid #2b313f; font-size: 11px; user-select: none; min-height: 25px; height: auto;
            flex: 0 0 auto; flex-wrap: wrap; gap: 3px; box-sizing: border-box; z-index: 50;
        }}
        .stk-info {{ display: flex; align-items: center; gap: 4px; flex-wrap: wrap; overflow: visible; }}
        .chart-stage {{ position: relative; flex: 1 1 auto; width: 100%; min-height: 0; overflow: hidden; }}
        @media (max-width: 640px) {{
            .ind-bar {{ width: 100%; justify-content: flex-end; border-top: 1px solid #1e293b; padding-top: 2px; }}
            .ohlc-overlay {{ top: 3px !important; left: 4px !important; font-size: 8.5px !important; }}
            .sltg-box {{ top: 20px !important; left: 4px !important; flex-wrap: wrap !important; gap: 3px !important; max-width: 95vw !important; padding: 2px 4px !important; }}
            .sltg-inp {{ width: 44px !important; font-size: 9px !important; }}
            .draw-menu {{ top: 52px !important; left: 4px !important; right: auto !important; }}
            .ind-menu {{ top: 52px !important; right: 4px !important; }}
        }}
        .ind-bar {{ display: flex; gap: 4px; flex-wrap: nowrap; align-items: center; position: relative; }}
        .tr-btn {{
            padding: 1px 6px; border-radius: 3px; font-size: 9.5px; font-weight: 800; cursor: pointer;
            color: #ffffff; transition: 0.12s; white-space: nowrap; letter-spacing: 0.3px;
        }}
        .prod-b {{ background: #0284c7; border: 1px solid rgba(255,255,255,0.25); font-size: 9px; padding: 1px 5px; }}
        .prod-b:hover {{ opacity: 0.9; }}
        .buy-b {{ background: #16a34a; border: 1px solid #22c55e; }}
        .buy-b:hover {{ background: #15803d; transform: scale(1.04); }}
        .sell-b {{ background: #dc2626; border: 1px solid #ef4444; }}
        .sell-b:hover {{ background: #b91c1c; transform: scale(1.04); }}
        .exit-b {{ background: #eab308; color: #111827; border: 1px solid #facc15; }}
        .exit-b:hover {{ background: #ca8a04; color: #fff; }}
        .ind-drop-btn {{
            background: #1e293b; color: #38bdf8; border: 1px solid #334155; border-radius: 4px;
            padding: 1px 7px; font-size: 10px; font-weight: bold; cursor: pointer; white-space: nowrap;
        }}
        .ind-drop-btn:hover, .ind-drop-btn.active-tool {{ background: #2563eb; color: #fff; border-color: #38bdf8; }}
        .ind-menu {{
            display: none; position: fixed; top: 26px; right: 28px; z-index: 9999;
            background: #111622; border: 1px solid #374151; border-radius: 6px; padding: 6px 8px;
            width: 235px; box-shadow: 0 8px 20px rgba(0,0,0,0.75); color: #e5e7eb; font-size: 10.5px;
        }}
        .draw-menu {{
            display: none; position: fixed; top: 26px; right: 155px; z-index: 9999;
            background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 6px; padding: 6px 0px;
            width: 235px; box-shadow: 0 8px 24px rgba(0,0,0,0.65); color: #0f172a; font-size: 12px;
        }}
        .ind-menu.open, .draw-menu.open {{ display: block; }}
        .ind-row {{
            display: flex; align-items: center; gap: 6px; padding: 3px 4px; cursor: pointer; border-radius: 4px;
        }}
        .ind-row:hover {{ background: #1f2937; }}
        .draw-item {{
            padding: 7px 14px; cursor: pointer; font-weight: 500; display: flex; justify-content: space-between; align-items: center;
        }}
        .draw-item:hover {{ background: #e2e8f0; }}
        .draw-item.active {{ background: #dbeafe; color: #1d4ed8; font-weight: 700; }}
        .draw-clear {{
            padding: 6px 14px 4px 14px; text-align: right; color: #475569; text-decoration: underline;
            cursor: pointer; font-size: 11.5px; border-top: 1px solid #e2e8f0; margin-top: 4px;
        }}
        .draw-clear:hover {{ color: #dc2626; }}
        .ind-sec-lbl {{ font-size: 9px; color: #9ca3af; font-weight: bold; margin: 4px 0 2px 2px; text-transform: uppercase; letter-spacing: 0.5px; }}
        .close-btn {{
            background: #dc2626; color: #ffffff; border: 1px solid #ef4444; border-radius: 3px;
            padding: 0px 5px; font-size: 10px; font-weight: bold; cursor: pointer;
            margin-left: 2px; line-height: 16px; display: inline-block;
        }}
        .close-btn:hover {{ background: #b91c1c; }}
        .ohlc-overlay {{
            position: absolute; top: 4px; left: 6px; z-index: 20; font-size: 10px;
            color: {txt_hex}; background: {'rgba(255,255,255,0.85)' if is_light else 'rgba(11,14,20,0.85)'};
            padding: 1px 5px; border-radius: 4px; pointer-events: none; font-family: monospace;
        }}
        .draw-status-badge {{
            position: absolute; top: 27px; left: 50%; transform: translateX(-50%); z-index: 65;
            background: #2563eb; color: #fff; padding: 2px 10px; border-radius: 12px; font-size: 10px;
            font-weight: bold; display: none; box-shadow: 0 2px 8px rgba(0,0,0,0.5); cursor: pointer;
        }}
        .sltg-box {{
            position: absolute; top: 24px; left: 6px; z-index: 30; display: none; align-items: center; gap: 5px;
            background: rgba(17, 22, 34, 0.94); border: 1px solid #374151; border-radius: 5px;
            padding: 2px 7px; font-size: 10px; color: #fff; font-family: monospace; box-shadow: 0 2px 6px rgba(0,0,0,0.45);
        }}
        .sltg-inp {{
            width: 56px; background: #0b0e14; color: #fff; border: 1px solid #4b5563; border-radius: 3px;
            font-size: 10px; font-family: monospace; font-weight: bold; padding: 1px 3px; text-align: right;
        }}
        .sltg-inp:focus {{ outline: none; border-color: #38bdf8; }}
        .otype-badge {{
            padding: 1px 5px; border-radius: 3px; font-size: 9px; font-weight: bold;
            background: #16a34a; color: #fff; letter-spacing: 0.3px;
        }}
        .save-sltg-btn {{
            background: #2563eb; color: #fff; border: 1px solid #38bdf8; border-radius: 3px;
            padding: 1px 6px; font-size: 9.5px; font-weight: bold; cursor: pointer;
        }}
        .save-sltg-btn:hover {{ background: #1d4ed8; }}
        .line-hover-tip {{
            position: absolute; display: none; z-index: 80; pointer-events: none;
            background: rgba(15, 23, 42, 0.96); border: 1px solid #38bdf8; color: #ffffff;
            padding: 4px 8px; border-radius: 5px; font-size: 10.5px; font-family: monospace;
            white-space: nowrap; box-shadow: 0 4px 12px rgba(0,0,0,0.6);
        }}
        .wave-tbl {{
            position: absolute; top: 28px; right: 62px; z-index: 25; display: none;
            background: rgba(17, 22, 34, 0.90); border: 1px solid #374151; border-radius: 5px;
            padding: 3px 7px; font-size: 9.5px; color: #e5e7eb; font-family: monospace;
        }}
        #draw_svg_{chart_dom_id} {{
            position: absolute; top: 0; left: 0; width: 100%; height: 100%;
            z-index: 15; pointer-events: none; overflow: hidden;
        }}
    </style>
    </head>
    <body>
        <div class="hdr-bar">
            <div class="stk-info">
                <span style="font-weight:800; font-size:11.5px; color:#ffffff;">{disp_sym}</span>
                <span style="background:#1e293b; color:#38bdf8; padding:0px 4px; border-radius:3px; font-size:9px; font-weight:bold;">{tf_short}</span>
                <span id="hdr_ltp_{chart_dom_id}" style="font-weight:700; font-size:11.5px; color:#ffd700;"></span>
                <span id="hdr_chg_{chart_dom_id}" style="font-weight:700; font-size:10px;"></span>
                <span id="hdr_chg_{chart_dom_id}" style="font-weight:700; font-size:10px;"></span>
                <span id="hdr_oi_{chart_dom_id}" style="display:inline-flex;align-items:center;"></span>
                <span id="hdr_prod_{chart_dom_id}" class="tr-btn prod-b" onclick="triggerStBtn('{prod_token}')" title="Switch Intraday (MIS) / Longterm (CNC)">⚡ INTRADAY</span>
                <span id="hdr_buy_{chart_dom_id}" class="tr-btn buy-b" onclick="startNewTrade('{fetch_sym}', '{buy_token}')">BUY</span>
                <span id="hdr_sell_{chart_dom_id}" class="tr-btn sell-b" onclick="startNewTrade('{fetch_sym}', '{sell_token}')">SELL</span>
                <span id="hdr_exit_{chart_dom_id}" style="display:inline-flex;align-items:center;gap:4px;"></span>
            </div>
            <div class="ind-bar">
                <span id="draw_btn_{chart_dom_id}" class="ind-drop-btn" onclick="toggleDrawMenu(event)" title="Drawing Tools">✏️ Draw ▾</span>
                <div id="draw_menu_{chart_dom_id}" class="draw-menu" onclick="event.stopPropagation()">
                    <div id="ditem_hline" class="draw-item" onclick="selectDrawTool('hline')"><span>Horizontal Line</span><span style="color:#64748b;font-size:10px;">━</span></div>
                    <div id="ditem_vline" class="draw-item" onclick="selectDrawTool('vline')"><span>Vertical Line</span><span style="color:#64748b;font-size:10px;">┃</span></div>
                    <div id="ditem_tl_hl" class="draw-item" onclick="selectDrawTool('tl_hl')"><span>Trendline (High/Low)</span><span style="color:#64748b;font-size:10px;">╱</span></div>
                    <div id="ditem_tl_free" class="draw-item" onclick="selectDrawTool('tl_free')"><span>Trendline (FreeHand)</span><span style="color:#64748b;font-size:10px;">✍️</span></div>
                    <div id="ditem_fib" class="draw-item" onclick="selectDrawTool('fib')"><span>Fibonacci (High/Low) <b id="fib_cnt_{chart_dom_id}">(0)</b></span><span style="color:#64748b;font-size:10px;">☰</span></div>
                    <div id="ditem_fib_free" class="draw-item" onclick="selectDrawTool('fib_free')"><span>Fibonacci (FreeHand)</span><span style="color:#2563eb;font-size:10px;">✍️☰</span></div>
                    <div id="ditem_fib_ext" class="draw-item" onclick="selectDrawTool('fib_ext')"><span>Fib Extension (High/Low) <b id="fib_ext_cnt_{chart_dom_id}">(0)</b></span><span style="color:#16a34a;font-size:10px;">📐</span></div>
                    <div id="ditem_fib_ext_free" class="draw-item" onclick="selectDrawTool('fib_ext_free')"><span>Fib Extension (FreeHand)</span><span style="color:#0284c7;font-size:10px;">✍️📐</span></div>
                    <div class="draw-clear" onclick="clearAllDrawings()">Clear all</div>
                </div>

                <span class="ind-drop-btn" onclick="toggleIndMenu(event)">📊 Select Indicator ▾</span>
                <div id="ind_menu_{chart_dom_id}" class="ind-menu" onclick="event.stopPropagation()">
                    <div class="ind-sec-lbl">Default Indicators (Active)</div>
                    <label class="ind-row"><input type="checkbox" id="chk_ema" {'checked' if 'EMAs' in active_inds else ''} onchange="toggleInd('ema')"> <span>EMAs (10, 20)</span></label>
                    <label class="ind-row"><input type="checkbox" id="chk_sr" {'checked' if 'S&R' in active_inds else ''} onchange="toggleInd('sr')"> <span>Support & Resistance (S&R)</span></label>
                    <label class="ind-row"><input type="checkbox" id="chk_piv" {'checked' if 'Pivots(R1,S1)' in active_inds else ''} onchange="toggleInd('piv')"> <span>Pivots (P, R1, S1)</span></label>
                    <label class="ind-row"><input type="checkbox" id="chk_vwap" {'checked' if 'VWAP' in active_inds else ''} onchange="toggleInd('vwap')"> <span>VWAP Line</span></label>
                    <label class="ind-row"><input type="checkbox" id="chk_bb" {'checked' if 'BB' in active_inds else ''} onchange="toggleInd('bb')"> <span>Bollinger Bands (BB)</span></label>
                    <label class="ind-row"><input type="checkbox" id="chk_kal" {'checked' if 'Kalman' in active_inds else ''} onchange="toggleInd('kal')"> <span>Kalman Filter</span></label>
                    <label class="ind-row"><input type="checkbox" id="chk_st" {'checked' if 'ST(7,3)' in active_inds else ''} onchange="toggleInd('st')"> <span>Supertrend ST(7,3)</span></label>
                    <hr style="border:0; border-top:1px solid #374151; margin:4px 0;">
                    <div class="ind-sec-lbl" style="color:#4ade80;">🌲 Pine Script v6 Suite</div>
                    <label class="ind-row"><input type="checkbox" id="chk_pine_all" onchange="togglePineAll(this.checked)"> <b style="color:#38bdf8;">⚡ Enable Full Pine Script</b></label>
                    <label class="ind-row"><input type="checkbox" id="chk_pine_rib" onchange="toggleInd('pine_rib')"> <span>Swing Ribbon + Breakout</span></label>
                    <label class="ind-row"><input type="checkbox" id="chk_pine_big" onchange="toggleInd('pine_big')"> <span>Big Trader Arrows + MTF EMA</span></label>
                    <label class="ind-row"><input type="checkbox" id="chk_pine_tsa" onchange="toggleInd('pine_tsa')"> <span>Trend Speed + Wave Table</span></label>
                    <hr style="border:0; border-top:1px solid #374151; margin:4px 0;">
                    <div class="ind-sec-lbl" style="color:#f59e0b;">🔬 Order Flow & Footprint</div>
                    <label class="ind-row"><input type="checkbox" id="chk_order_flow" checked onchange="toggleInd('order_flow')"> <b style="color:#fbbf24;">📊 Volume Footprint + CVD</b></label>
                </div>
                <span class="close-btn" onclick="triggerStBtn('{close_token}')" title="Close {disp_sym}">✖</span>
            </div>
        </div>

        <div class="chart-stage">
            <div id="ohlc_{chart_dom_id}" class="ohlc-overlay">Move cursor to inspect OHLCV</div>
            <div id="draw_badge_{chart_dom_id}" class="draw-status-badge" onclick="cancelDrawTool()" title="Click to exit drawing mode"></div>
            <div id="wtbl_{chart_dom_id}" class="wave-tbl"></div>

            <div id="sltg_bar_{chart_dom_id}" class="sltg-box">
                <span id="ent_lbl_{chart_dom_id}" style="color:#38bdf8;font-weight:bold;">🔵 BUY:</span>
                <input id="inp_ent_{chart_dom_id}" class="sltg-inp" type="number" step="0.5" onchange="onManualSLTG('ENT')" oninput="onManualSLTG('ENT')">
                <span id="otype_badge_{chart_dom_id}" class="otype-badge">MKT</span>
                <span style="color:#f87171;font-weight:bold;margin-left:3px;">🛑 SL:</span>
                <input id="inp_sl_{chart_dom_id}" class="sltg-inp" type="number" step="0.5" onchange="onManualSLTG('SL')" oninput="onManualSLTG('SL')">
                <span style="color:#4ade80;font-weight:bold;margin-left:3px;">🎯 TGT:</span>
                <input id="inp_tg_{chart_dom_id}" class="sltg-inp" type="number" step="0.5" onchange="onManualSLTG('TG')" oninput="onManualSLTG('TG')">
                <span class="save-sltg-btn" onclick="saveSLTGToSheet()" title="Save Entry (Limit), SL & Target to Google Sheets & Dhan">💾 Save</span>
            </div>

            <div id="line_tip_{chart_dom_id}" class="line-hover-tip"></div>
            <svg id="draw_svg_{chart_dom_id}"></svg>
            <div id="{chart_dom_id}" style="width: 100%; height: 100%;"></div>
        </div>

        <script>
        const SYM_KEY = "{fetch_sym}";
        const CHART_DOM_ID = "{chart_dom_id}";
        const ZOOM_KEY = SYM_KEY + "__" + "{timeframe}";

        window.parent._customSLTG = window.parent._customSLTG || {{}};
        window.parent._savedIndState = window.parent._savedIndState || null;
        window.parent._savedDrawings = window.parent._savedDrawings || {{}};
        window.parent._savedDrawings[SYM_KEY] = window.parent._savedDrawings[SYM_KEY] || [];
        window.parent._savedZoomRange = window.parent._savedZoomRange || {{}};
        window.parent._proChartPayloads = window.parent._proChartPayloads || {{}};
        window.parent._proChartUpdaters = window.parent._proChartUpdaters || {{}};

        window.toggleIndMenu = function(e) {{
            e.stopPropagation();
            document.getElementById('draw_menu_{chart_dom_id}').classList.remove('open');
            document.getElementById('ind_menu_{chart_dom_id}').classList.toggle('open');
        }};
        window.toggleDrawMenu = function(e) {{
            e.stopPropagation();
            document.getElementById('ind_menu_{chart_dom_id}').classList.remove('open');
            document.getElementById('draw_menu_{chart_dom_id}').classList.toggle('open');
        }};
        document.addEventListener('click', () => {{
            const m1 = document.getElementById('ind_menu_{chart_dom_id}');
            const m2 = document.getElementById('draw_menu_{chart_dom_id}');
            if (m1) m1.classList.remove('open');
            if (m2) m2.classList.remove('open');
        }});

        window.triggerStBtn = function(tokenStr) {{
            const btns = window.parent.document.querySelectorAll('button');
            for (const b of btns) {{
                if (b.textContent && b.textContent.trim() === tokenStr) {{
                    b.click();
                    return;
                }}
            }}
        }};

        window.startNewTrade = function(sym, tokenStr) {{
            delete window.parent._customSLTG[sym];
            window.triggerStBtn(tokenStr);
        }};

        window.exitChartTrade = function(sym, tokenStr) {{
            delete window.parent._customSLTG[sym];
            window.triggerStBtn(tokenStr);
        }};

        let cData = [], spdCandles = [], vData = [], vwapData = [], ema10Data = [], ema20Data = [];
        let kalData = [], stData = [], bbUpData = [], bbDnData = [];
        let pFastData = [], pSlowData = [], pUpData = [], pLoData = [], pMidData = [];
        let mtf20Data = [], mtf100Data = [], mtf200Data = [], dynEmaData = [], bigMarkers = [];
        let ofData = [], ofMap = {{}}, candleMap = {{}}, volLookup = {{}};
        let activePos = null;
        let srHighVal = 0, srLowVal = 0, pivVal = 0, r1Val = 0, s1Val = 0;

        const container = document.getElementById('{chart_dom_id}');
        const stageEl = container.parentElement || container;
        const drawSvg = document.getElementById('draw_svg_{chart_dom_id}');
        const drawBadge = document.getElementById('draw_badge_{chart_dom_id}');
        const drawBtn = document.getElementById('draw_btn_{chart_dom_id}');
        const fibCntEl = document.getElementById('fib_cnt_{chart_dom_id}');
        const fibExtCntEl = document.getElementById('fib_ext_cnt_{chart_dom_id}');
        const ohlcBox = document.getElementById('ohlc_{chart_dom_id}');
        const sltgBar = document.getElementById('sltg_bar_{chart_dom_id}');
        const inpEnt = document.getElementById('inp_ent_{chart_dom_id}');
        const inpSL = document.getElementById('inp_sl_{chart_dom_id}');
        const inpTG = document.getElementById('inp_tg_{chart_dom_id}');
        const otypeBadge = document.getElementById('otype_badge_{chart_dom_id}');
        const lineTip = document.getElementById('line_tip_{chart_dom_id}');
        const wTbl = document.getElementById('wtbl_{chart_dom_id}');

        const months = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
        function fmtIST(ts) {{
            const d = new Date(ts * 1000);
            const dd = String(d.getUTCDate()).padStart(2, '0');
            const mm = months[d.getUTCMonth()];
            let H = d.getUTCHours();
            const ampm = H >= 12 ? 'PM' : 'AM';
            H = H % 12 || 12;
            const hh = String(H).padStart(2, '0');
            const mn = String(d.getUTCMinutes()).padStart(2, '0');
            return `${{dd}} ${{mm}} ${{hh}}:${{mn}} ${{ampm}} IST`;
        }}

        const chart = LightweightCharts.createChart(container, {{
            layout: {{ background: {{ type: 'solid', color: '{bg_hex}' }}, textColor: '{txt_hex}', fontSize: 10.5 }},
            localization: {{ timeFormatter: fmtIST }},
            grid: {{ vertLines: {{ color: '{grid_hex}' }}, horzLines: {{ color: '{grid_hex}' }} }},
            crosshair: {{
                mode: LightweightCharts.CrosshairMode.Normal,
                vertLine: {{ width: 1, color: '#6b7280', style: LightweightCharts.LineStyle.Dashed, labelBackgroundColor: '#111827' }},
                horzLine: {{ width: 1, color: '#6b7280', style: LightweightCharts.LineStyle.Dashed, labelBackgroundColor: '#111827' }}
            }},
            rightPriceScale: {{ borderColor: '#cbd5e1', scaleMargins: {{ top: 0.08, bottom: 0.24 }} }},
            timeScale: {{
                borderColor: '#cbd5e1', timeVisible: true, secondsVisible: false,
                rightOffset: 3, barSpacing: {bar_sp},
                tickMarkFormatter: (time, tickMarkType, locale) => {{
                    const d = new Date(time * 1000);
                    const dd = String(d.getUTCDate()).padStart(2, '0');
                    const mm = months[d.getUTCMonth()];
                    let H = d.getUTCHours();
                    const mn = String(d.getUTCMinutes()).padStart(2, '0');
                    if (H === 9 && mn === '15') return `${{dd}} ${{mm}}`;
                    const ampm = H >= 12 ? 'PM' : 'AM';
                    H = H % 12 || 12;
                    return `${{H}}:${{mn}} ${{ampm}}`;
                }}
            }}
        }});

        const candleSeries = chart.addCandlestickSeries({{
            upColor: '#15803d', downColor: '#b91c1c',
            borderUpColor: '#15803d', borderDownColor: '#b91c1c',
            wickUpColor: '#15803d', wickDownColor: '#b91c1c'
        }});

        const volSeries = chart.addHistogramSeries({{
            priceFormat: {{ type: 'volume' }},
            priceScaleId: 'vol_scale',
            lastValueVisible: false,
            priceLineVisible: false
        }});
        chart.priceScale('vol_scale').applyOptions({{
            scaleMargins: {{ top: 0.82, bottom: 0.0 }}
        }});

        const vwapSeries = chart.addLineSeries({{ color: '#eab308', lineWidth: 2, title: 'VWAP', visible: {'true' if 'VWAP' in active_inds else 'false'} }});
        const ema10Series = chart.addLineSeries({{ color: '#00BFFF', lineWidth: 2, lineStyle: 2, title: 'E', priceLineVisible: false, visible: {'true' if 'EMAs' in active_inds else 'false'} }});
        const ema20Series = chart.addLineSeries({{ color: '#9333ea', lineWidth: 1, lineStyle: 2, priceLineVisible: false, visible: false }});
        const kalSeries = chart.addLineSeries({{ color: '#0d9488', lineWidth: 2, priceLineVisible: false, visible: {'true' if 'Kalman' in active_inds else 'false'} }});
        const stSeries = chart.addLineSeries({{ color: '#16a34a', lineWidth: 2, lineStyle: 1, priceLineVisible: false, visible: {'true' if 'ST(7,3)' in active_inds else 'false'} }});
        const bbUpSeries = chart.addLineSeries({{ color: 'rgba(37,99,235,0.4)', lineWidth: 1, priceLineVisible: false, visible: {'true' if 'BB' in active_inds else 'false'} }});
        const bbDnSeries = chart.addLineSeries({{ color: 'rgba(37,99,235,0.4)', lineWidth: 1, priceLineVisible: false, visible: {'true' if 'BB' in active_inds else 'false'} }});

        const pineFastSeries = chart.addLineSeries({{ lineWidth: 2, priceLineVisible: false, visible: false, title: 'FastWMA' }});
        const pineSlowSeries = chart.addLineSeries({{ color: '#64748b', lineWidth: 1, priceLineVisible: false, visible: false }});
        const pineUpBand = chart.addLineSeries({{ color: '#f97316', lineWidth: 1, lineStyle: 2, priceLineVisible: false, visible: false }});
        const pineLoBand = chart.addLineSeries({{ color: '#f97316', lineWidth: 1, lineStyle: 2, priceLineVisible: false, visible: false }});
        const pineMidBand = chart.addLineSeries({{ lineWidth: 3, priceLineVisible: false, visible: false }});

        const pineMtf20 = chart.addLineSeries({{ color: '#f97316', lineWidth: 2, priceLineVisible: false, visible: false, title: 'EMA20' }});
        const pineMtf100 = chart.addLineSeries({{ color: '#3b82f6', lineWidth: 2, priceLineVisible: false, visible: false, title: 'EMA100' }});
        const pineMtf200 = chart.addLineSeries({{ color: '#a855f7', lineWidth: 2, priceLineVisible: false, visible: false, title: 'EMA200' }});
        const pineDynSeries = chart.addLineSeries({{ lineWidth: 2, priceLineVisible: false, visible: false, title: 'DynTrend' }});

        let currentTool = null;
        let pendingPt = null;
        let pendingPt2 = null;
        let isFreeDrawing = false;
        let isFibFreeDragging = false;
        let freePts = [];
        let hLineObjs = [];
        let srLines = [], pivLines = [];
        let entryLineObj = null, slLineObj = null, tgLineObj = null;
        let curEnt = 0, curSL = 0, curTG = 0, curOType = 'MARKET', draggingMode = null;
        let _initialScrollDone = false;
        let _isApplyingPayload = false;
        let _prevBarCount = 0;

        const defaultState = {{
            ema: {'true' if 'EMAs' in active_inds else 'false'},
            sr: {'true' if 'S&R' in active_inds else 'false'},
            piv: {'true' if 'Pivots(R1,S1)' in active_inds else 'false'},
            vwap: {'true' if 'VWAP' in active_inds else 'false'},
            bb: {'true' if 'BB' in active_inds else 'false'},
            kal: {'true' if 'Kalman' in active_inds else 'false'},
            st: {'true' if 'ST(7,3)' in active_inds else 'false'},
            pine_rib: false,
            pine_big: false,
            pine_tsa: false,
            order_flow: true
        }};
        const state = Object.assign({{}}, defaultState, window.parent._savedIndState || {{}});

        function getClosestTime(xCoord) {{
            const t = chart.timeScale().coordinateToTime(xCoord);
            if (t !== null) return t;
            if (cData.length === 0) return 0;
            const logical = chart.timeScale().coordinateToLogical(xCoord);
            if (logical === null) return cData[cData.length - 1].time;
            const idx = Math.max(0, Math.min(cData.length - 1, Math.round(logical)));
            return cData[idx].time;
        }}

        function snapHighLow(timeVal, rawPrice) {{
            const bar = candleMap[timeVal];
            if (!bar) return rawPrice;
            const distH = Math.abs(rawPrice - bar.high);
            const distL = Math.abs(rawPrice - bar.low);
            return distH <= distL ? bar.high : bar.low;
        }}

        window.selectDrawTool = function(toolName) {{
            currentTool = toolName;
            pendingPt = null;
            pendingPt2 = null;
            freePts = [];
            isFreeDrawing = false;
            isFibFreeDragging = false;
            document.getElementById('draw_menu_{chart_dom_id}').classList.remove('open');
            ['hline','vline','tl_hl','tl_free','fib','fib_free','fib_ext','fib_ext_free'].forEach(k => {{
                const el = document.getElementById('ditem_' + k);
                if (el) el.className = 'draw-item' + (k === toolName ? ' active' : '');
            }});
            const names = {{
                hline: '━ Click on chart to place Horizontal Line (Click here to exit)',
                vline: '┃ Click on chart to place Vertical Line (Click here to exit)',
                tl_hl: '╱ Click Point 1 & Point 2 for High/Low Trendline (Click here to exit)',
                tl_free: '✍️ Drag on chart for FreeHand Trendline (Click here to exit)',
                fib: '☰ Click Swing High & Swing Low for Fibonacci (Click here to exit)',
                fib_free: '✍️☰ Drag freely (or Click 2 points) anywhere for FreeHand Fibonacci (Click here to exit)',
                fib_ext: '📐 Step 1/3: Click Swing Start (Point A - High/Low) (Click here to exit)',
                fib_ext_free: '✍️📐 Step 1/3: Click Swing Start (Point A - FreeHand) (Click here to exit)'
            }};
            drawBadge.innerHTML = names[toolName] || '';
            drawBadge.style.display = 'block';
            drawBtn.classList.add('active-tool');
            container.style.cursor = 'crosshair';
        }};

        window.cancelDrawTool = function() {{
            currentTool = null;
            pendingPt = null;
            pendingPt2 = null;
            isFreeDrawing = false;
            isFibFreeDragging = false;
            freePts = [];
            drawBadge.style.display = 'none';
            drawBtn.classList.remove('active-tool');
            container.style.cursor = 'default';
            chart.applyOptions({{ handleScroll: true, handleScale: true }});
            ['hline','vline','tl_hl','tl_free','fib','fib_free','fib_ext','fib_ext_free'].forEach(k => {{
                const el = document.getElementById('ditem_' + k);
                if (el) el.className = 'draw-item';
            }});
        }};

        window.clearAllDrawings = function() {{
            window.parent._savedDrawings[SYM_KEY] = [];
            hLineObjs.forEach(l => candleSeries.removePriceLine(l));
            hLineObjs = [];
            renderAllDrawings();
            cancelDrawTool();
            document.getElementById('draw_menu_{chart_dom_id}').classList.remove('open');
        }};

        function rebuildHPriceLines() {{
            hLineObjs.forEach(l => candleSeries.removePriceLine(l));
            hLineObjs = [];
            const list = window.parent._savedDrawings[SYM_KEY] || [];
            list.forEach(d => {{
                if (d.type === 'hline') {{
                    hLineObjs.push(candleSeries.createPriceLine({{
                        price: d.price,
                        color: '#38bdf8',
                        lineWidth: 1.5,
                        lineStyle: LightweightCharts.LineStyle.Solid,
                        axisLabelVisible: true,
                        title: 'H-Line'
                    }}));
                }}
            }});
        }}

        function drawSR(show) {{
            srLines.forEach(l => candleSeries.removePriceLine(l));
            srLines = [];
            if (show && srHighVal > 0 && srLowVal > 0) {{
                srLines.push(candleSeries.createPriceLine({{ price: srHighVal, color: '#16a34a', lineWidth: 1, lineStyle: 2, axisLabelVisible: true, title: 'Res' }}));
                srLines.push(candleSeries.createPriceLine({{ price: srLowVal, color: '#dc2626', lineWidth: 1, lineStyle: 2, axisLabelVisible: true, title: 'Sup' }}));
            }}
        }}
        function drawPiv(show) {{
            pivLines.forEach(l => candleSeries.removePriceLine(l));
            pivLines = [];
            if (show && pivVal > 0) {{
                pivLines.push(candleSeries.createPriceLine({{ price: pivVal, color: '#d97706', lineWidth: 1, lineStyle: 2, axisLabelVisible: true, title: 'P' }}));
                pivLines.push(candleSeries.createPriceLine({{ price: r1Val, color: '#16a34a', lineWidth: 1, lineStyle: 2, axisLabelVisible: true, title: 'R1' }}));
                pivLines.push(candleSeries.createPriceLine({{ price: s1Val, color: '#dc2626', lineWidth: 1, lineStyle: 2, axisLabelVisible: true, title: 'S1' }}));
            }}
        }}

        function renderAllDrawings(previewPt = null) {{
            const list = window.parent._savedDrawings[SYM_KEY] || [];
            const rect = container.getBoundingClientRect();
            let svgHtml = '';
            let fibCount = 0;
            let fibExtCount = 0;

            const allItems = [...list];
            if (pendingPt && previewPt) {{
                if (currentTool === 'tl_hl' || currentTool === 'fib' || currentTool === 'fib_free') {{
                    const pType = (currentTool === 'fib_free') ? 'fib' : currentTool;
                    allItems.push({{ type: pType, p1: pendingPt, p2: previewPt, preview: true }});
                }} else if (currentTool === 'fib_ext' || currentTool === 'fib_ext_free') {{
                    if (!pendingPt2) {{
                        allItems.push({{ type: 'tl_hl', p1: pendingPt, p2: previewPt, preview: true }});
                    }} else {{
                        allItems.push({{ type: 'fib_ext', p1: pendingPt, p2: pendingPt2, p3: previewPt, preview: true }});
                    }}
                }}
            }}
            if (isFreeDrawing && freePts.length > 1) {{
                allItems.push({{ type: 'free_path', pts: freePts, preview: true }});
            }}

            allItems.forEach(d => {{
                if (d.type === 'vline') {{
                    const x = chart.timeScale().timeToCoordinate(d.time);
                    if (x !== null && x >= 0 && x <= rect.width) {{
                        svgHtml += `<line x1="${{x}}" y1="0" x2="${{x}}" y2="${{rect.height}}" stroke="#f59e0b" stroke-width="1.5" stroke-dasharray="4,4" />`;
                    }}
                }} else if (d.type === 'tl_hl' || d.type === 'tl_free') {{
                    const x1 = chart.timeScale().timeToCoordinate(d.p1.time);
                    const y1 = candleSeries.priceToCoordinate(d.p1.price);
                    const x2 = chart.timeScale().timeToCoordinate(d.p2.time);
                    const y2 = candleSeries.priceToCoordinate(d.p2.price);
                    if (x1 !== null && y1 !== null && x2 !== null && y2 !== null) {{
                        const col = d.type === 'tl_hl' ? '#38bdf8' : '#a855f7';
                        svgHtml += `<line x1="${{x1}}" y1="${{y1}}" x2="${{x2}}" y2="${{y2}}" stroke="${{col}}" stroke-width="2" />`;
                        svgHtml += `<circle cx="${{x1}}" cy="${{y1}}" r="3.5" fill="${{col}}" />`;
                        svgHtml += `<circle cx="${{x2}}" cy="${{y2}}" r="3.5" fill="${{col}}" />`;
                    }}
                }} else if (d.type === 'free_path' && d.pts && d.pts.length > 1) {{
                    const ptsStr = d.pts.map(pt => {{
                        const px = chart.timeScale().timeToCoordinate(pt.time);
                        const py = candleSeries.priceToCoordinate(pt.price);
                        return (px !== null && py !== null) ? `${{px}},${{py}}` : null;
                    }}).filter(Boolean).join(' ');
                    if (ptsStr) {{
                        svgHtml += `<polyline fill="none" stroke="#a855f7" stroke-width="2" points="${{ptsStr}}" />`;
                    }}
                }} else if (d.type === 'fib') {{
                    if (!d.preview) fibCount++;
                    const x1 = chart.timeScale().timeToCoordinate(d.p1.time);
                    const x2 = chart.timeScale().timeToCoordinate(d.p2.time);
                    const y1 = candleSeries.priceToCoordinate(d.p1.price);
                    const y2 = candleSeries.priceToCoordinate(d.p2.price);
                    if (x1 !== null && x2 !== null) {{
                        const leftX = Math.min(x1, x2);
                        const rightX = Math.max(x1, x2, leftX + 135);
                        if (y1 !== null && y2 !== null) {{
                            svgHtml += `<line x1="${{x1}}" y1="${{y1}}" x2="${{x2}}" y2="${{y2}}" stroke="#64748b" stroke-width="1" stroke-dasharray="2,2" />`;
                        }}
                        const diff = d.p2.price - d.p1.price;
                        const fibLevels = [
                            {{ lvl: 0.0, col: '#94a3b8' }},
                            {{ lvl: 0.236, col: '#ef4444' }},
                            {{ lvl: 0.382, col: '#f59e0b' }},
                            {{ lvl: 0.5, col: '#22c55e' }},
                            {{ lvl: 0.618, col: '#06b6d4' }},
                            {{ lvl: 0.786, col: '#3b82f6' }},
                            {{ lvl: 1.0, col: '#94a3b8' }}
                        ];
                        fibLevels.forEach(fl => {{
                            const lvlPrice = d.p2.price - (diff * fl.lvl);
                            const y = candleSeries.priceToCoordinate(lvlPrice);
                            if (y !== null) {{
                                svgHtml += `<line x1="${{leftX}}" y1="${{y}}" x2="${{rightX}}" y2="${{y}}" stroke="${{fl.col}}" stroke-width="1.4" stroke-dasharray="3,2" />`;
                                svgHtml += `<text x="${{leftX + 4}}" y="${{y - 3}}" fill="${{fl.col}}" font-size="9.5" font-family="monospace" font-weight="bold">${{(fl.lvl * 100).toFixed(1)}}% (₹${{lvlPrice.toFixed(1)}})</text>`;
                            }}
                        }});
                    }}
                }} else if (d.type === 'fib_ext' && d.p1 && d.p2 && d.p3) {{
                    if (!d.preview) fibExtCount++;
                    const x1 = chart.timeScale().timeToCoordinate(d.p1.time);
                    const y1 = candleSeries.priceToCoordinate(d.p1.price);
                    const x2 = chart.timeScale().timeToCoordinate(d.p2.time);
                    const y2 = candleSeries.priceToCoordinate(d.p2.price);
                    const x3 = chart.timeScale().timeToCoordinate(d.p3.time);
                    const y3 = candleSeries.priceToCoordinate(d.p3.price);

                    if (x1 !== null && y1 !== null && x2 !== null && y2 !== null) {{
                        svgHtml += `<line x1="${{x1}}" y1="${{y1}}" x2="${{x2}}" y2="${{y2}}" stroke="#94a3b8" stroke-width="1.3" stroke-dasharray="3,3" />`;
                        svgHtml += `<circle cx="${{x1}}" cy="${{y1}}" r="3" fill="#94a3b8" />`;
                        svgHtml += `<text x="${{x1 + 4}}" y="${{y1 - 4}}" fill="#94a3b8" font-size="9" font-family="monospace" font-weight="bold">A</text>`;
                    }}
                    if (x2 !== null && y2 !== null && x3 !== null && y3 !== null) {{
                        svgHtml += `<line x1="${{x2}}" y1="${{y2}}" x2="${{x3}}" y2="${{y3}}" stroke="#38bdf8" stroke-width="1.3" stroke-dasharray="3,3" />`;
                        svgHtml += `<circle cx="${{x2}}" cy="${{y2}}" r="3" fill="#38bdf8" />`;
                        svgHtml += `<text x="${{x2 + 4}}" y="${{y2 - 4}}" fill="#38bdf8" font-size="9" font-family="monospace" font-weight="bold">B</text>`;
                    }}
                    if (x3 !== null && y3 !== null) {{
                        svgHtml += `<circle cx="${{x3}}" cy="${{y3}}" r="3.5" fill="#22c55e" />`;
                        svgHtml += `<text x="${{x3 + 4}}" y="${{y3 - 4}}" fill="#22c55e" font-size="9" font-family="monospace" font-weight="bold">C</text>`;
                    }}

                    let leftX = x3;
                    if (leftX === null && cData.length > 0 && d.p3.time < cData[cData.length - 1].time) {{
                        leftX = 10;
                    }}
                    if (leftX !== null) {{
                        const rightX = Math.max(leftX + 165, rect.width - 62);
                        const impulseDiff = d.p2.price - d.p1.price;
                        const extLevels = [
                            {{ lvl: 0.0,   col: '#94a3b8' }},
                            {{ lvl: 0.382, col: '#f59e0b' }},
                            {{ lvl: 0.5,   col: '#10b981' }},
                            {{ lvl: 0.618, col: '#06b6d4' }},
                            {{ lvl: 0.786, col: '#3b82f6' }},
                            {{ lvl: 1.0,   col: '#22c55e' }},
                            {{ lvl: 1.272, col: '#eab308' }},
                            {{ lvl: 1.618, col: '#f97316' }},
                            {{ lvl: 2.0,   col: '#ec4899' }},
                            {{ lvl: 2.618, col: '#a855f7' }}
                        ];
                        extLevels.forEach(fl => {{
                            const lvlPrice = d.p3.price + (impulseDiff * fl.lvl);
                            const y = candleSeries.priceToCoordinate(lvlPrice);
                            if (y !== null && y >= 4 && y <= rect.height - 60) {{
                                const isKey = (fl.lvl === 1.0 || fl.lvl === 1.618);
                                svgHtml += `<line x1="${{leftX}}" y1="${{y}}" x2="${{rightX}}" y2="${{y}}" stroke="${{fl.col}}" stroke-width="${{isKey ? '1.8' : '1.3'}}" stroke-dasharray="${{isKey ? '5,2' : '3,2'}}" />`;
                                svgHtml += `<text x="${{leftX + 4}}" y="${{y - 3}}" fill="${{fl.col}}" font-size="9.5" font-family="monospace" font-weight="bold">Ext ${{(fl.lvl * 100).toFixed(1)}}% (₹${{lvlPrice.toFixed(1)}})</text>`;
                            }}
                        }});
                    }}
                }}
            }});

            if (typeof state !== 'undefined' && state.order_flow && ofData.length > 0) {{
                const fmtK = (n) => {{
                    const a = Math.abs(n);
                    const s = n < 0 ? '-' : '';
                    if (a >= 1000000) return s + (a / 1000000).toFixed(2) + 'M';
                    if (a >= 10000) return s + Math.round(a / 1000) + 'K';
                    if (a >= 1000) return s + (a / 1000).toFixed(1) + 'K';
                    return s + String(Math.round(a));
                }};
                const visRange = chart.timeScale().getVisibleLogicalRange();
                const startIdx = visRange ? Math.max(0, Math.floor(visRange.from)) : Math.max(0, ofData.length - 35);
                const endIdx = visRange ? Math.min(ofData.length - 1, Math.ceil(visRange.to)) : ofData.length - 1;
                const visCount = Math.max(1, endIdx - startIdx + 1);

                const tblTop = rect.height - 58;
                svgHtml += `<rect x="0" y="${{tblTop}}" width="${{rect.width - 55}}" height="34" fill="rgba(11,14,20,0.92)" stroke="#334155" stroke-width="1"/>`;
                svgHtml += `<text x="4" y="${{tblTop + 12}}" fill="#94a3b8" font-size="9" font-family="monospace" font-weight="bold">Δ DELTA</text>`;
                svgHtml += `<line x1="0" y1="${{tblTop + 17}}" x2="${{rect.width - 55}}" y2="${{tblTop + 17}}" stroke="#1e293b" stroke-width="1"/>`;
                svgHtml += `<text x="4" y="${{tblTop + 29}}" fill="#38bdf8" font-size="9" font-family="monospace" font-weight="bold">∑ CVD</text>`;

                let lastFlipBarIdx = -10;
                for (let i = startIdx; i <= endIdx; i++) {{
                    const item = ofData[i];
                    if (!item) continue;
                    const cx = chart.timeScale().timeToCoordinate(item.time);
                    if (cx === null || cx < 48 || cx > rect.width - 58) continue;

                    if (item.anchor) {{
                        const pyPoc = candleSeries.priceToCoordinate(item.poc);
                        if (pyPoc !== null) {{
                            const aCol = item.delta >= 0 ? 'rgba(34,197,94,0.18)' : 'rgba(239,68,68,0.18)';
                            const bCol = item.delta >= 0 ? '#22c55e' : '#ef4444';
                            svgHtml += `<rect x="${{cx}}" y="${{pyPoc - 5}}" width="${{Math.max(40, rect.width - cx - 58)}}" height="10" fill="${{aCol}}" stroke="${{bCol}}" stroke-width="0.8" stroke-dasharray="3,2"/>`;
                        }}
                    }}

                    if (visCount <= 95) {{
                        const dCol = item.delta >= 0 ? '#4ade80' : '#f87171';
                        const cvdCol = item.cvd >= 0 ? '#4ade80' : '#f87171';
                        const fSize = visCount > 55 ? '6.8' : (visCount > 40 ? '7.5' : '8.5');
                        svgHtml += `<text x="${{cx}}" y="${{tblTop + 12}}" fill="${{dCol}}" font-size="${{fSize}}" font-family="monospace" font-weight="bold" text-anchor="middle">${{fmtK(item.delta)}}</text>`;
                        svgHtml += `<text x="${{cx}}" y="${{tblTop + 29}}" fill="${{cvdCol}}" font-size="${{fSize}}" font-family="monospace" font-weight="bold" text-anchor="middle">${{fmtK(item.cvd)}}</text>`;

                        if ((item.c > item.o && item.delta < 0) || (item.c < item.o && item.delta > 0)) {{
                            const yHigh = candleSeries.priceToCoordinate(item.h);
                            if (yHigh !== null) {{
                                svgHtml += `<circle cx="${{cx}}" cy="${{Math.max(12, yHigh - 8)}}" r="3.5" fill="#facc15" stroke="#000" stroke-width="1"/>`;
                                svgHtml += `<text x="${{cx}}" y="${{Math.max(10, yHigh - 14)}}" fill="#facc15" font-size="7.5" font-family="monospace" font-weight="bold" text-anchor="middle">TRAP</text>`;
                            }}
                        }}
                    }}

                    const prev1 = i > 0 ? ofData[i - 1] : null;
                    const hasTrap = (item.c > item.o && item.delta < 0) || (item.c < item.o && item.delta > 0);

                    if (prev1 && (i - lastFlipBarIdx) >= 3) {{
                        const isGreenFlip = (!item.reset && prev1.cvd < 0 && item.cvd > 0) || (prev1.delta < 0 && item.delta > 0 && item.cvd > 0 && item.c > item.o && prev1.cvd <= 0);
                        const isRedFlip = (!item.reset && prev1.cvd > 0 && item.cvd < 0) || (prev1.delta > 0 && item.delta < 0 && item.cvd < 0 && item.c < item.o && prev1.cvd >= 0);

                        if (isGreenFlip && item.cvd_up === true) {{
                            const yLow = candleSeries.priceToCoordinate(item.l);
                            if (yLow !== null) {{
                                const boxY = Math.min(tblTop - 15, yLow + 10);
                                svgHtml += `<polygon points="${{cx}},${{yLow + 2}} ${{cx - 5}},${{yLow + 9}} ${{cx + 5}},${{yLow + 9}}" fill="#22c55e" stroke="#ffd700" stroke-width="0.8"/>`;
                                svgHtml += `<rect x="${{cx - 25}}" y="${{boxY}}" width="50" height="12" rx="3" fill="#16a34a" stroke="#ffd700" stroke-width="1"/>`;
                                svgHtml += `<text x="${{cx}}" y="${{boxY + 9}}" fill="#ffffff" font-size="8" font-family="monospace" font-weight="bold" text-anchor="middle">▲CVD-FLIP</text>`;
                                lastFlipBarIdx = i;
                            }}
                        }}
                        else if (isRedFlip && item.cvd_up === false) {{
                            const yHigh = candleSeries.priceToCoordinate(item.h);
                            if (yHigh !== null) {{
                                const tipOffset = hasTrap ? 24 : 2;
                                const boxY = Math.max(4, yHigh - (hasTrap ? 44 : 22));
                                svgHtml += `<polygon points="${{cx}},${{yHigh - tipOffset}} ${{cx - 5}},${{yHigh - tipOffset - 7}} ${{cx + 5}},${{yHigh - tipOffset - 7}}" fill="#ef4444" stroke="#ffd700" stroke-width="0.8"/>`;
                                svgHtml += `<rect x="${{cx - 25}}" y="${{boxY}}" width="50" height="12" rx="3" fill="#dc2626" stroke="#ffd700" stroke-width="1"/>`;
                                svgHtml += `<text x="${{cx}}" y="${{boxY + 9}}" fill="#ffffff" font-size="8" font-family="monospace" font-weight="bold" text-anchor="middle">▼CVD-FLIP</text>`;
                                lastFlipBarIdx = i;
                            }}
                        }}
                    }}

                    if (visCount <= 22 && item.lvls) {{
                        item.lvls.forEach(lv => {{
                            const py = candleSeries.priceToCoordinate(lv.p);
                            if (py !== null && py > 20 && py < tblTop - 6) {{
                                svgHtml += `<rect x="${{cx - 28}}" y="${{py - 6}}" width="26" height="11" rx="2" fill="rgba(220,38,38,0.78)"/>`;
                                svgHtml += `<text x="${{cx - 15}}" y="${{py + 2.5}}" fill="#fff" font-size="8" font-family="monospace" font-weight="bold" text-anchor="middle">${{fmtK(lv.s)}}</text>`;
                                svgHtml += `<rect x="${{cx + 2}}" y="${{py - 6}}" width="26" height="11" rx="2" fill="rgba(22,163,74,0.78)"/>`;
                                svgHtml += `<text x="${{cx + 15}}" y="${{py + 2.5}}" fill="#fff" font-size="8" font-family="monospace" font-weight="bold" text-anchor="middle">${{fmtK(lv.b)}}</text>`;
                            }}
                        }});
                    }}
                }}
            }}

            drawSvg.innerHTML = svgHtml;
            if (fibCntEl) fibCntEl.innerText = `(${{fibCount}})`;
            if (fibExtCntEl) fibExtCntEl.innerText = `(${{fibExtCount}})`;
        }}

        function applyAllIndStates() {{
            vwapSeries.applyOptions({{ visible: state.vwap }});
            ema10Series.applyOptions({{ visible: state.ema }});
            ema20Series.applyOptions({{ visible: false }});
            kalSeries.applyOptions({{ visible: state.kal }});
            stSeries.applyOptions({{ visible: state.st }});
            bbUpSeries.applyOptions({{ visible: state.bb }});
            bbDnSeries.applyOptions({{ visible: state.bb }});
            drawSR(state.sr);
            drawPiv(state.piv);

            pineFastSeries.applyOptions({{ visible: state.pine_rib }});
            pineSlowSeries.applyOptions({{ visible: state.pine_rib }});
            pineUpBand.applyOptions({{ visible: state.pine_rib }});
            pineLoBand.applyOptions({{ visible: state.pine_rib }});
            pineMidBand.applyOptions({{ visible: state.pine_rib }});

            pineMtf20.applyOptions({{ visible: state.pine_big }});
            pineMtf100.applyOptions({{ visible: state.pine_big }});
            pineMtf200.applyOptions({{ visible: state.pine_big }});
            candleSeries.setMarkers(state.pine_big ? bigMarkers : []);

            pineDynSeries.applyOptions({{ visible: state.pine_tsa }});
            if (cData.length > 0) {{
                candleSeries.setData(state.pine_tsa ? spdCandles : cData);
            }}
            wTbl.style.display = state.pine_tsa ? 'block' : 'none';

            ['ema','sr','piv','vwap','bb','kal','st','pine_rib','pine_big','pine_tsa','order_flow'].forEach(k => {{
                const el = document.getElementById('chk_' + k);
                if (el) el.checked = !!state[k];
            }});
            const allEl = document.getElementById('chk_pine_all');
            if (allEl) allEl.checked = (state.pine_rib && state.pine_big && state.pine_tsa);
            renderAllDrawings();
        }}

        window.toggleInd = function(k) {{
            state[k] = !state[k];
            window.parent._savedIndState = Object.assign({{}}, state);
            applyAllIndStates();
        }};

        window.togglePineAll = function(on) {{
            state.pine_rib = on;
            state.pine_big = on;
            state.pine_tsa = on;
            window.parent._savedIndState = Object.assign({{}}, state);
            applyAllIndStates();
        }};

        // 🔒 SAVE USER ZOOM & PAN POSITION AUTOMATICALLY
        chart.timeScale().subscribeVisibleLogicalRangeChange((newRange) => {{
            if (!_isApplyingPayload && _initialScrollDone && newRange && typeof newRange.from === 'number' && typeof newRange.to === 'number') {{
                window.parent._savedZoomRange[ZOOM_KEY] = {{ from: newRange.from, to: newRange.to }};
            }}
            renderAllDrawings();
        }});
        chart.timeScale().subscribeVisibleTimeRangeChange(() => renderAllDrawings());

        function calcMetrics(priceVal) {{
            if (!activePos) return {{ diff: 0, pct: 0, rs: 0, sign: '+' }};
            const diff = activePos.side === 'BUY' ? (priceVal - curEnt) : (curEnt - priceVal);
            const pct = curEnt > 0 ? (diff / curEnt) * 100.0 : 0.0;
            const rs = diff * activePos.qty;
            const sign = rs >= 0 ? '+' : '-';
            return {{ diff, pct, rs, sign }};
        }}

        function fmtEntTitle(entPrice, oType) {{
            if (!activePos) return '';
            const liveDiff = activePos.side === 'BUY' ? (activePos.ltp - entPrice) : (entPrice - activePos.ltp);
            const livePct = entPrice > 0 ? (liveDiff / entPrice) * 100.0 : 0.0;
            const liveRs = liveDiff * activePos.qty;
            const sign = liveRs >= 0 ? '+' : '-';
            const modeTag = oType === 'LIMIT' ? '⏳ LIMIT' : (activePos.side === 'BUY' ? '🟢' : '🔴');
            return `${{modeTag}} ${{activePos.side}} [${{activePos.prod}}] ${{activePos.qty}} @ ₹${{entPrice.toFixed(2)}} | ${{sign}}${{Math.abs(livePct).toFixed(2)}}% (${{sign}}₹${{Math.abs(liveRs).toFixed(2)}}) ↕`;
        }}

        function fmtSLTitle(slPrice) {{
            const m = calcMetrics(slPrice);
            return `🛑 SL ₹${{slPrice.toFixed(2)}} | ${{m.sign}}${{Math.abs(m.pct).toFixed(2)}}% (${{m.sign}}₹${{Math.abs(m.rs).toFixed(0)}}) ↕`;
        }}

        function fmtTGTitle(tgPrice) {{
            const m = calcMetrics(tgPrice);
            return `🎯 TGT ₹${{tgPrice.toFixed(2)}} | ${{m.sign}}${{Math.abs(m.pct).toFixed(2)}}% (${{m.sign}}₹${{Math.abs(m.rs).toFixed(0)}}) ↕`;
        }}

        function updateOTypeBadge() {{
            if (!otypeBadge) return;
            if (curOType === 'LIMIT') {{
                otypeBadge.innerText = 'LIMIT';
                otypeBadge.style.background = '#d97706';
            }} else {{
                otypeBadge.innerText = 'MKT';
                otypeBadge.style.background = '#16a34a';
            }}
        }}

        window.saveSLTGToSheet = function() {{
            const vEnt = parseFloat(inpEnt.value) || curEnt;
            const vSL = parseFloat(inpSL.value) || curSL;
            const vTG = parseFloat(inpTG.value) || curTG;
            const url = new URL(window.parent.location.href);
            url.searchParams.set('upd_sltg', `${{SYM_KEY}}|${{vEnt}}|${{vSL}}|${{vTG}}|${{curOType}}`);
            window.parent.location.href = url.toString();
        }};

        window.onManualSLTG = function(changedField) {{
            if (!activePos || !entryLineObj || !slLineObj || !tgLineObj) return;
            const vEnt = parseFloat(inpEnt.value);
            const vSL = parseFloat(inpSL.value);
            const vTG = parseFloat(inpTG.value);
            if (!isNaN(vEnt) && vEnt > 0) {{
                if (changedField === 'ENT' && Math.abs(vEnt - curEnt) >= 0.01) {{
                    curOType = 'LIMIT';
                    updateOTypeBadge();
                }}
                curEnt = vEnt;
                entryLineObj.applyOptions({{
                    price: curEnt,
                    color: curOType === 'LIMIT' ? '#38bdf8' : activePos.entryColor,
                    title: fmtEntTitle(curEnt, curOType)
                }});
            }}
            if (!isNaN(vSL) && vSL > 0) curSL = vSL;
            if (!isNaN(vTG) && vTG > 0) curTG = vTG;
            slLineObj.applyOptions({{ price: curSL, title: fmtSLTitle(curSL) }});
            tgLineObj.applyOptions({{ price: curTG, title: fmtTGTitle(curTG) }});
            window.parent._customSLTG[activePos.sym] = {{ entry: curEnt, sl: curSL, tg: curTG, orderType: curOType }};
        }};

        function syncActiveTradeLines() {{
            if (!activePos) {{
                if (entryLineObj) {{ candleSeries.removePriceLine(entryLineObj); entryLineObj = null; }}
                if (tgLineObj) {{ candleSeries.removePriceLine(tgLineObj); tgLineObj = null; }}
                if (slLineObj) {{ candleSeries.removePriceLine(slLineObj); slLineObj = null; }}
                if (sltgBar) sltgBar.style.display = 'none';
                return;
            }}
            if (draggingMode) return;

            const saved = window.parent._customSLTG[activePos.sym];
            curEnt = (saved && saved.entry > 0) ? saved.entry : activePos.entry;
            curSL = (saved && saved.sl > 0) ? saved.sl : activePos.sl;
            curTG = (saved && saved.tg > 0) ? saved.tg : activePos.target;
            curOType = (saved && saved.orderType) ? saved.orderType : (activePos.orderType || 'MARKET');

            sltgBar.style.display = 'flex';
            if (document.activeElement !== inpEnt) inpEnt.value = curEnt.toFixed(2);
            if (document.activeElement !== inpSL) inpSL.value = curSL.toFixed(2);
            if (document.activeElement !== inpTG) inpTG.value = curTG.toFixed(2);
            updateOTypeBadge();

            const entCol = curOType === 'LIMIT' ? '#38bdf8' : activePos.entryColor;
            if (!entryLineObj) {{
                entryLineObj = candleSeries.createPriceLine({{
                    price: curEnt, color: entCol, lineWidth: 2,
                    lineStyle: LightweightCharts.LineStyle.Solid, axisLabelVisible: true,
                    title: fmtEntTitle(curEnt, curOType)
                }});
            }} else {{
                entryLineObj.applyOptions({{ price: curEnt, color: entCol, title: fmtEntTitle(curEnt, curOType) }});
            }}

            if (!tgLineObj) {{
                tgLineObj = candleSeries.createPriceLine({{
                    price: curTG, color: '#16a34a', lineWidth: 2,
                    lineStyle: LightweightCharts.LineStyle.Dashed, axisLabelVisible: true,
                    title: fmtTGTitle(curTG)
                }});
            }} else {{
                tgLineObj.applyOptions({{ price: curTG, title: fmtTGTitle(curTG) }});
            }}

            if (!slLineObj) {{
                slLineObj = candleSeries.createPriceLine({{
                    price: curSL, color: '#dc2626', lineWidth: 2,
                    lineStyle: LightweightCharts.LineStyle.Dashed, axisLabelVisible: true,
                    title: fmtSLTitle(curSL)
                }});
            }} else {{
                slLineObj.applyOptions({{ price: curSL, title: fmtSLTitle(curSL) }});
            }}
        }}

        container.addEventListener('mousedown', (e) => {{
            const rect = container.getBoundingClientRect();
            const mx = e.clientX - rect.left;
            const my = e.clientY - rect.top;

            if (currentTool) {{
                const tVal = getClosestTime(mx);
                const pVal = candleSeries.coordinateToPrice(my);
                if (!tVal || pVal === null) return;

                if (currentTool === 'hline') {{
                    window.parent._savedDrawings[SYM_KEY].push({{ type: 'hline', price: Math.round(pVal * 20) / 20 }});
                    rebuildHPriceLines();
                    cancelDrawTool();
                }} else if (currentTool === 'vline') {{
                    window.parent._savedDrawings[SYM_KEY].push({{ type: 'vline', time: tVal }});
                    renderAllDrawings();
                    cancelDrawTool();
                }} else if (currentTool === 'tl_hl') {{
                    const snappedP = snapHighLow(tVal, pVal);
                    if (!pendingPt) {{
                        pendingPt = {{ time: tVal, price: snappedP }};
                        drawBadge.innerHTML = '╱ Now click Point 2 on chart (High/Low Snap)';
                    }} else {{
                        window.parent._savedDrawings[SYM_KEY].push({{ type: 'tl_hl', p1: pendingPt, p2: {{ time: tVal, price: snappedP }} }});
                        renderAllDrawings();
                        cancelDrawTool();
                    }}
                }} else if (currentTool === 'fib') {{
                    const snappedP = snapHighLow(tVal, pVal);
                    if (!pendingPt) {{
                        pendingPt = {{ time: tVal, price: snappedP }};
                        drawBadge.innerHTML = '☰ Now click Point 2 on chart for Fibonacci (High/Low)';
                    }} else {{
                        window.parent._savedDrawings[SYM_KEY].push({{ type: 'fib', p1: pendingPt, p2: {{ time: tVal, price: snappedP }} }});
                        renderAllDrawings();
                        cancelDrawTool();
                    }}
                }} else if (currentTool === 'fib_free') {{
                    chart.applyOptions({{ handleScroll: false, handleScale: false }});
                    if (!pendingPt) {{
                        pendingPt = {{ time: tVal, price: pVal }};
                        isFibFreeDragging = true;
                        drawBadge.innerHTML = '✍️☰ Drag & Release (or Click 2nd point) for FreeHand Fibonacci';
                    }} else {{
                        window.parent._savedDrawings[SYM_KEY].push({{ type: 'fib', p1: pendingPt, p2: {{ time: tVal, price: pVal }} }});
                        renderAllDrawings();
                        cancelDrawTool();
                    }}
                }} else if (currentTool === 'fib_ext' || currentTool === 'fib_ext_free') {{
                    const finalP = (currentTool === 'fib_ext') ? snapHighLow(tVal, pVal) : pVal;
                    if (!pendingPt) {{
                        pendingPt = {{ time: tVal, price: finalP }};
                        drawBadge.innerHTML = '📐 Step 2/3: Click Swing End (Point B)';
                    }} else if (!pendingPt2) {{
                        pendingPt2 = {{ time: tVal, price: finalP }};
                        drawBadge.innerHTML = '📐 Step 3/3: Click Pullback / Retracement (Point C)';
                    }} else {{
                        window.parent._savedDrawings[SYM_KEY].push({{
                            type: 'fib_ext',
                            p1: pendingPt,
                            p2: pendingPt2,
                            p3: {{ time: tVal, price: finalP }}
                        }});
                        renderAllDrawings();
                        cancelDrawTool();
                    }}
                }} else if (currentTool === 'tl_free') {{
                    chart.applyOptions({{ handleScroll: false, handleScale: false }});
                    isFreeDrawing = true;
                    freePts = [{{ time: tVal, price: pVal }}];
                }}
                return;
            }}

            if (activePos) {{
                const entY = candleSeries.priceToCoordinate(curEnt);
                const slY = candleSeries.priceToCoordinate(curSL);
                const tgY = candleSeries.priceToCoordinate(curTG);

                if (entY !== null && Math.abs(my - entY) <= 18) {{
                    draggingMode = 'ENT';
                    chart.applyOptions({{ handleScroll: false, handleScale: false }});
                    e.preventDefault();
                }} else if (slY !== null && Math.abs(my - slY) <= 18) {{
                    draggingMode = 'SL';
                    chart.applyOptions({{ handleScroll: false, handleScale: false }});
                    e.preventDefault();
                }} else if (tgY !== null && Math.abs(my - tgY) <= 18) {{
                    draggingMode = 'TG';
                    chart.applyOptions({{ handleScroll: false, handleScale: false }});
                    e.preventDefault();
                }}
            }}
        }});

        window.addEventListener('mousemove', (e) => {{
            const rect = container.getBoundingClientRect();
            const mouseX = e.clientX - rect.left;
            const mouseY = e.clientY - rect.top;

            if (currentTool) {{
                const tVal = getClosestTime(mouseX);
                const pVal = candleSeries.coordinateToPrice(mouseY);
                if (tVal && pVal !== null) {{
                    if (isFreeDrawing) {{
                        freePts.push({{ time: tVal, price: pVal }});
                        renderAllDrawings();
                    }} else if (pendingPt) {{
                        const snapP = (currentTool === 'tl_hl' || currentTool === 'fib' || currentTool === 'fib_ext') ? snapHighLow(tVal, pVal) : pVal;
                        renderAllDrawings({{ time: tVal, price: snapP }});
                    }}
                }}
                return;
            }}

            if (!activePos) return;

            if (!draggingMode) {{
                const entY = candleSeries.priceToCoordinate(curEnt);
                const slY = candleSeries.priceToCoordinate(curSL);
                const tgY = candleSeries.priceToCoordinate(curTG);

                if (slY !== null && Math.abs(mouseY - slY) <= 12) {{
                    container.style.cursor = 'ns-resize';
                    const m = calcMetrics(curSL);
                    lineTip.style.display = 'block';
                    lineTip.style.borderColor = '#ef4444';
                    lineTip.style.left = Math.min(mouseX + 14, rect.width - 260) + 'px';
                    lineTip.style.top = Math.max(28, slY - 28) + 'px';
                    lineTip.innerHTML = `🛑 <b>STOP LOSS: ₹${{curSL.toFixed(2)}}</b> | Move: <b style="color:#f87171;">${{m.sign}}${{Math.abs(m.pct).toFixed(2)}}%</b> | Amt: <b style="color:#f87171;">${{m.sign}}₹${{Math.abs(m.rs).toFixed(2)}}</b>`;
                }} else if (tgY !== null && Math.abs(mouseY - tgY) <= 12) {{
                    container.style.cursor = 'ns-resize';
                    const m = calcMetrics(curTG);
                    lineTip.style.display = 'block';
                    lineTip.style.borderColor = '#22c55e';
                    lineTip.style.left = Math.min(mouseX + 14, rect.width - 260) + 'px';
                    lineTip.style.top = Math.max(28, tgY - 28) + 'px';
                    lineTip.innerHTML = `🎯 <b>TARGET: ₹${{curTG.toFixed(2)}}</b> | Move: <b style="color:#4ade80;">${{m.sign}}${{Math.abs(m.pct).toFixed(2)}}%</b> | Profit: <b style="color:#4ade80;">${{m.sign}}₹${{Math.abs(m.rs).toFixed(2)}}</b>`;
                }} else if (entY !== null && Math.abs(mouseY - entY) <= 12) {{
                    container.style.cursor = 'ns-resize';
                    const mSL = calcMetrics(curSL);
                    const mTG = calcMetrics(curTG);
                    lineTip.style.display = 'block';
                    lineTip.style.borderColor = '#38bdf8';
                    lineTip.style.left = Math.min(mouseX + 14, rect.width - 330) + 'px';
                    lineTip.style.top = Math.max(28, entY - 36) + 'px';
                    lineTip.innerHTML = `<b>${{curOType}} ${{activePos.side}} [${{activePos.prod}}] ${{activePos.qty}} Qty @ ₹${{curEnt.toFixed(2)}}</b> (↕ Drag for Limit Order)<br><span style="color:#f87171;">🛑 SL: ${{mSL.sign}}${{Math.abs(mSL.pct).toFixed(2)}}% (${{mSL.sign}}₹${{Math.abs(mSL.rs).toFixed(0)}})</span> &nbsp;|&nbsp; <span style="color:#4ade80;">🎯 TGT: ${{mTG.sign}}${{Math.abs(mTG.pct).toFixed(2)}}% (${{mTG.sign}}₹${{Math.abs(mTG.rs).toFixed(0)}})</span>`;
                }} else {{
                    container.style.cursor = 'default';
                    lineTip.style.display = 'none';
                }}
                return;
            }}

            const rawPrice = candleSeries.coordinateToPrice(mouseY);
            if (rawPrice === null || rawPrice <= 0) return;
            const newP = Math.round(rawPrice * 20) / 20;

            if (draggingMode === 'ENT') {{
                curEnt = newP;
                curOType = 'LIMIT';
                inpEnt.value = curEnt.toFixed(2);
                updateOTypeBadge();
                entryLineObj.applyOptions({{
                    price: curEnt,
                    color: '#38bdf8',
                    title: fmtEntTitle(curEnt, 'LIMIT')
                }});
                slLineObj.applyOptions({{ price: curSL, title: fmtSLTitle(curSL) }});
                tgLineObj.applyOptions({{ price: curTG, title: fmtTGTitle(curTG) }});
                lineTip.style.display = 'block';
                lineTip.style.borderColor = '#38bdf8';
                lineTip.innerHTML = `⏳ <b>LIMIT ${{activePos.side}}: ₹${{curEnt.toFixed(2)}}</b> (Click 💾 Save to update order)`;
            }} else if (draggingMode === 'SL') {{
                curSL = newP;
                inpSL.value = curSL.toFixed(2);
                slLineObj.applyOptions({{ price: curSL, title: fmtSLTitle(curSL) }});
                const m = calcMetrics(curSL);
                lineTip.style.display = 'block';
                lineTip.innerHTML = `🛑 <b>SL: ₹${{curSL.toFixed(2)}}</b> | <b style="color:#f87171;">${{m.sign}}${{Math.abs(m.pct).toFixed(2)}}% (${{m.sign}}₹${{Math.abs(m.rs).toFixed(2)}})</b>`;
            }} else if (draggingMode === 'TG') {{
                curTG = newP;
                inpTG.value = curTG.toFixed(2);
                tgLineObj.applyOptions({{ price: curTG, title: fmtTGTitle(curTG) }});
                const m = calcMetrics(curTG);
                lineTip.style.display = 'block';
                lineTip.innerHTML = `🎯 <b>TGT: ₹${{curTG.toFixed(2)}}</b> | <b style="color:#4ade80;">${{m.sign}}${{Math.abs(m.pct).toFixed(2)}}% (${{m.sign}}₹${{Math.abs(m.rs).toFixed(2)}})</b>`;
            }}
            window.parent._customSLTG[activePos.sym] = {{ entry: curEnt, sl: curSL, tg: curTG, orderType: curOType }};
        }});

        window.addEventListener('mouseup', (e) => {{
            if (isFreeDrawing) {{
                isFreeDrawing = false;
                if (freePts.length > 1) {{
                    window.parent._savedDrawings[SYM_KEY].push({{ type: 'free_path', pts: [...freePts] }});
                }}
                renderAllDrawings();
                cancelDrawTool();
            }} else if (isFibFreeDragging && currentTool === 'fib_free' && pendingPt) {{
                const rect = container.getBoundingClientRect();
                const mx = e.clientX - rect.left;
                const my = e.clientY - rect.top;
                const tVal = getClosestTime(mx);
                const pVal = candleSeries.coordinateToPrice(my);
                if (tVal && pVal !== null && Math.abs(pVal - pendingPt.price) > (pendingPt.price * 0.0005)) {{
                    window.parent._savedDrawings[SYM_KEY].push({{ type: 'fib', p1: pendingPt, p2: {{ time: tVal, price: pVal }} }});
                    renderAllDrawings();
                    cancelDrawTool();
                }}
                isFibFreeDragging = false;
            }}
            if (draggingMode) {{
                draggingMode = null;
                container.style.cursor = 'default';
                chart.applyOptions({{ handleScroll: true, handleScale: true }});
            }}
        }});

        function updateLegend(bar) {{
            if (!bar) return;
            const chg = (bar.close - bar.open).toFixed(2);
            const pct = ((bar.close - bar.open) / bar.open * 100).toFixed(2);
            const col = bar.close >= bar.open ? '#16a34a' : '#dc2626';
            const v = volLookup[bar.time] || 0;
            const vStr = v > 0 ? (v >= 1000000 ? '&nbsp;Vol <b>'+(v/1000000).toFixed(2)+'M</b>' : '&nbsp;Vol <b>'+(v/1000).toFixed(1)+'K</b>') : '';
            const tStr = fmtIST(bar.time);
            const ofBar = ofMap[bar.time];
            const ofCvdCol = (ofBar && ofBar.cvd < 0) ? '#f87171' : '#4ade80';
            const ofCvdArr = (ofBar && ofBar.cvd < 0) ? '↓' : '↑';
            const ofStr = ofBar ? ` &nbsp;|&nbsp; <span style="color:#4ade80;">Buy:<b>${{(ofBar.buy/1000).toFixed(1)}}K</b></span> <span style="color:#f87171;">Sell:<b>${{(ofBar.sell/1000).toFixed(1)}}K</b></span> <span style="color:${{ofBar.delta>=0?'#4ade80':'#f87171'}};">Δ:<b>${{ofBar.delta>=0?'+':''}}${{(ofBar.delta/1000).toFixed(1)}}K</b></span> <span style="color:${{ofCvdCol}};">CVD:<b>${{(ofBar.cvd/1000).toFixed(1)}}K${{ofCvdArr}}</b></span>` : '';
            ohlcBox.innerHTML = `🕒 <b>${{tStr}}</b> &nbsp; O<b>${{bar.open}}</b> H<b>${{bar.high}}</b> L<b>${{bar.low}}</b> C<b>${{bar.close}}</b> <span style="color:${{col}};font-weight:bold;">${{chg>=0?'+'+chg:chg}} (${{pct>=0?'+'+pct:pct}}%)</span> ${{vStr}}${{ofStr}}`;
        }}

        chart.subscribeCrosshairMove(param => {{
            if (param && param.time) {{
                const d = param.seriesData.get(candleSeries);
                if (d) updateLegend(d);
            }} else if (cData.length > 0) {{
                updateLegend(cData[cData.length - 1]);
            }}
        }});

        container.addEventListener('touchstart', (e) => {{
            if (!e.touches || e.touches.length === 0) return;
            const touch = e.touches[0];
            const rect = container.getBoundingClientRect();
            const my = touch.clientY - rect.top;

            let nearLine = false;
            if (activePos) {{
                const entY = candleSeries.priceToCoordinate(curEnt);
                const slY = candleSeries.priceToCoordinate(curSL);
                const tgY = candleSeries.priceToCoordinate(curTG);
                if ((entY !== null && Math.abs(my - entY) <= 18) ||
                    (slY !== null && Math.abs(my - slY) <= 18) ||
                    (tgY !== null && Math.abs(my - tgY) <= 18)) {{
                    nearLine = true;
                }}
            }}

            if (nearLine || currentTool) {{
                e.preventDefault();
                container.dispatchEvent(new MouseEvent('mousedown', {{
                    clientX: touch.clientX, clientY: touch.clientY, bubbles: true
                }}));
            }}
        }}, {{ passive: false }});

        window.addEventListener('touchmove', (e) => {{
            if (!draggingMode && !isFreeDrawing && !isFibFreeDragging && !currentTool) return;
            if (!e.touches || e.touches.length === 0) return;
            e.preventDefault();
            const touch = e.touches[0];
            window.dispatchEvent(new MouseEvent('mousemove', {{
                clientX: touch.clientX, clientY: touch.clientY, bubbles: true
            }}));
        }}, {{ passive: false }});

        window.addEventListener('touchend', (e) => {{
            if (!draggingMode && !isFreeDrawing && !isFibFreeDragging && !currentTool) return;
            const touch = (e.changedTouches && e.changedTouches.length > 0) ? e.changedTouches[0] : null;
            window.dispatchEvent(new MouseEvent('mouseup', {{
                clientX: touch ? touch.clientX : 0, clientY: touch ? touch.clientY : 0, bubbles: true
            }}));
        }}, {{ passive: false }});

        function syncChartSize() {{
            const w = stageEl.clientWidth || container.clientWidth;
            const h = Math.max(180, (stageEl.clientHeight || container.clientHeight) - 8);
            const isMob = w < 420;
            chart.applyOptions({{
                width: w,
                height: h,
                timeScale: {{ rightOffset: isMob ? 4 : 3, barSpacing: isMob ? 3.5 : {bar_sp} }}
            }});
            renderAllDrawings();
        }}

        function applyLivePayload(p) {{
            if (!p) return;
            _isApplyingPayload = true;
            try {{
                const ltpEl = document.getElementById('hdr_ltp_{chart_dom_id}');
                if (ltpEl) ltpEl.innerText = p.ltp_fmt || '';
                const chgEl = document.getElementById('hdr_chg_{chart_dom_id}');
                if (chgEl) {{
                    chgEl.innerText = p.chg_fmt || '';
                    chgEl.style.color = p.c_col || '#4ade80';
                }}
                const oiEl = document.getElementById('hdr_oi_{chart_dom_id}');
                if (oiEl) oiEl.innerHTML = p.oi_badge_html || '';
                const prodEl = document.getElementById('hdr_prod_{chart_dom_id}');
                if (prodEl) {{
                    prodEl.innerText = p.prod_badge_txt || '⚡ INTRADAY';
                    prodEl.style.background = p.prod_badge_col || '#0284c7';
                }}
                const buyEl = document.getElementById('hdr_buy_{chart_dom_id}');
                if (buyEl) buyEl.title = p.buy_title || '';
                const sellEl = document.getElementById('hdr_sell_{chart_dom_id}');
                if (sellEl) sellEl.title = p.sell_title || '';
                const exitEl = document.getElementById('hdr_exit_{chart_dom_id}');
                if (exitEl) exitEl.innerHTML = p.exit_btn_html || '';
                const entLblEl = document.getElementById('ent_lbl_{chart_dom_id}');
                if (entLblEl) entLblEl.innerHTML = p.ent_lbl_html || '🔵 BUY:';

                if (p.wtbl && wTbl) {{
                    wTbl.innerHTML = `<div>Wave Avg: <b style="color:${{p.wtbl.col}};">${{p.wtbl.rat_avg}}</b> | Max: <b>${{p.wtbl.rat_max}}</b></div><div>Dominance: <b style="color:${{p.wtbl.col}};">${{p.wtbl.dom}}</b></div>`;
                }}

                const savedRange = window.parent._savedZoomRange[ZOOM_KEY] || (_initialScrollDone ? chart.timeScale().getVisibleLogicalRange() : null);

                cData = p.cData || [];
                spdCandles = p.spdCandles || [];
                vData = p.vData || [];
                vwapData = p.vwapData || [];
                ema10Data = p.ema10Data || [];
                ema20Data = p.ema20Data || [];
                kalData = p.kalData || [];
                stData = p.stData || [];
                bbUpData = p.bbUpData || [];
                bbDnData = p.bbDnData || [];
                pFastData = p.pFastData || [];
                pSlowData = p.pSlowData || [];
                pUpData = p.pUpData || [];
                pLoData = p.pLoData || [];
                pMidData = p.pMidData || [];
                mtf20Data = p.mtf20Data || [];
                mtf100Data = p.mtf100Data || [];
                mtf200Data = p.mtf200Data || [];
                dynEmaData = p.dynEmaData || [];
                bigMarkers = p.bigMarkers || [];
                ofData = p.ofData || [];

                ofMap = Object.fromEntries(ofData.map(x => [x.time, x]));
                candleMap = Object.fromEntries(cData.map(b => [b.time, b]));
                volLookup = Object.fromEntries(vData.map(x => [x.time, x.value]));

                srHighVal = p.sr_high || 0;
                srLowVal = p.sr_low || 0;
                pivVal = p.piv || 0;
                r1Val = p.r1 || 0;
                s1Val = p.s1 || 0;
                activePos = p.activePos || null;

                candleSeries.setData(state.pine_tsa ? spdCandles : cData);
                volSeries.setData(vData);
                vwapSeries.setData(vwapData);
                ema10Series.setData(ema10Data);
                ema20Series.setData(ema20Data);
                kalSeries.setData(kalData);
                stSeries.setData(stData);
                bbUpSeries.setData(bbUpData);
                bbDnSeries.setData(bbDnData);
                pineFastSeries.setData(pFastData);
                pineSlowSeries.setData(pSlowData);
                pineUpBand.setData(pUpData);
                pineLoBand.setData(pLoData);
                pineMidBand.setData(pMidData);
                pineMtf20.setData(mtf20Data);
                pineMtf100.setData(mtf100Data);
                pineMtf200.setData(mtf200Data);
                pineDynSeries.setData(dynEmaData);
                candleSeries.setMarkers(state.pine_big ? bigMarkers : []);

                const barDiff = (_prevBarCount > 0 && cData.length >= _prevBarCount) ? (cData.length - _prevBarCount) : 0;
                _prevBarCount = cData.length;

                if (savedRange && typeof savedRange.from === 'number' && typeof savedRange.to === 'number') {{
                    const shifted = {{ from: savedRange.from + barDiff, to: savedRange.to + barDiff }};
                    chart.timeScale().setVisibleLogicalRange(shifted);
                    window.parent._savedZoomRange[ZOOM_KEY] = shifted;
                    _initialScrollDone = true;
                }} else if (!_initialScrollDone && cData.length > 0) {{
                    const w = stageEl.clientWidth || container.clientWidth;
                    const isMob = w < 420;
                    const visBars = isMob ? Math.min(cData.length, 55) : Math.min(cData.length, 75);
                    const defRange = {{ from: Math.max(0, cData.length - visBars), to: cData.length + (isMob ? 4 : 2) }};
                    chart.timeScale().setVisibleLogicalRange(defRange);
                    window.parent._savedZoomRange[ZOOM_KEY] = defRange;
                    _initialScrollDone = true;
                }}

                rebuildHPriceLines();
                syncActiveTradeLines();
                applyAllIndStates();
                if (cData.length > 0) updateLegend(cData[cData.length - 1]);
            }} finally {{
                _isApplyingPayload = false;
            }}
        }}

        window.parent._proChartUpdaters[CHART_DOM_ID] = applyLivePayload;
        if (window.parent._proChartPayloads && window.parent._proChartPayloads[CHART_DOM_ID]) {{
            applyLivePayload(window.parent._proChartPayloads[CHART_DOM_ID]);
        }} else {{
            let _waitCnt = 0;
            const _waitTimer = setInterval(() => {{
                _waitCnt++;
                if (window.parent._proChartPayloads && window.parent._proChartPayloads[CHART_DOM_ID]) {{
                    clearInterval(_waitTimer);
                    applyLivePayload(window.parent._proChartPayloads[CHART_DOM_ID]);
                }} else if (_waitCnt > 50) {{
                    clearInterval(_waitTimer);
                }}
            }}, 40);
        }}

        setTimeout(syncChartSize, 50);
        setTimeout(syncChartSize, 250);
        new ResizeObserver(() => syncChartSize()).observe(stageEl);
        </script>
    </body>
    </html>
    """
    components.html(static_html_code, height=chart_height)

    push_js = f"""<!-- live_push_{int(time.time() * 1000)}_{key_idx} -->
    <script>
    (function() {{
        const p = {json.dumps(live_payload)};
        const domId = {json.dumps(chart_dom_id)};
        window.parent._proChartPayloads = window.parent._proChartPayloads || {{}};
        window.parent._proChartPayloads[domId] = p;
        if (window.parent._proChartUpdaters && typeof window.parent._proChartUpdaters[domId] === 'function') {{
            window.parent._proChartUpdaters[domId](p);
        }}
    }})();
    </script>
    """
    components.html(push_js, height=0)


# =========================================================
# --- 8. FAST CACHED ENGINE & LIVE UI RENDERING ---
# =========================================================
@st.cache_data(ttl=25, show_spinner=False)
def fetch_fast_live_quotes(tkrs_tuple, market_open, cache_ver=7):
    # ZERO-DELAY LIVE ENGINE (WORKS ON BOTH LOCALHOST & GITHUB STREAMLIT CLOUD)
    out = {}
    avg_vol_map = {}
    minutes = get_minutes_passed()
    headers = {"User-Agent": "Mozilla/5.0", "Content-Type": "application/json"}

    norm_to_yf = {}
    for t in tkrs_tuple:
        if str(t).endswith(".NS"):
            raw_s = str(t)[:-3].upper().strip()
            norm_to_yf[raw_s] = t
            norm_to_yf[raw_s.replace("&", "_").replace("-", "_")] = t

    # 1. BASE SCAN (TradingView): 10-Day Average Volume & Instant Fallback కోసం
    try:
        eq_payload = {
            "filter": [{"left": "exchange", "operation": "equal", "right": "NSE"}],
            "options": {"lang": "en"},
            "markets": ["india"],
            "symbols": {"query": {"types": []}},
            "columns": ["name", "close", "open", "high", "low", "change", "change_abs", "volume", "average_volume_10d_calc"],
            "sort": {"sortBy": "volume", "sortOrder": "desc"},
            "range": [0, 2500]
        }
        r_eq = requests.post("https://scanner.tradingview.com/india/scan", json=eq_payload, headers=headers, timeout=6)
        if r_eq.status_code == 200:
            for item in r_eq.json().get("data", []):
                d = item.get("d", [])
                if len(d) >= 7 and d[0] and d[1] is not None:
                    name_tv = str(d[0]).upper().strip()
                    yf_t = norm_to_yf.get(name_tv)
                    if yf_t:
                        ltp = float(d[1])
                        op = float(d[2]) if d[2] is not None else ltp
                        hi = float(d[3]) if d[3] is not None else ltp
                        lo = float(d[4]) if d[4] is not None else ltp
                        chg_pct = float(d[5]) if d[5] is not None else 0.0
                        chg_abs = float(d[6]) if d[6] is not None else 0.0
                        if chg_abs != 0:
                            pc = round(ltp - chg_abs, 2)
                        elif chg_pct != 0 and chg_pct != -100:
                            pc = round(ltp / (1.0 + chg_pct / 100.0), 2)
                        else:
                            pc = op
                        vx = None
                        if len(d) >= 9 and d[8] and float(d[8]) > 0:
                            avg_vol_map[yf_t] = float(d[8])
                            if d[7] and float(d[7]) > 0:
                                vx = round(float(d[7]) / ((float(d[8]) / 375.0) * minutes), 1)
                        out[yf_t] = (ltp, op, hi, lo, pc, vx)
    except Exception:
        pass

    # 2. NSE INDICES (NIFTY, BANKNIFTY, VIX & SECTORS)
    try:
        idx_tv_map = {
            "NSE:NIFTY": "^NSEI", "NSE:BANKNIFTY": "^NSEBANK", "NSE:INDIAVIX": "^INDIAVIX",
            "NSE:CNXIT": "^CNXIT", "NSE:CNXAUTO": "^CNXAUTO", "NSE:CNXMETAL": "^CNXMETAL",
            "NSE:CNXPHARMA": "^CNXPHARMA", "NSE:CNXFMCG": "^CNXFMCG",
            "NSE:CNXENERGY": "^CNXENERGY", "NSE:CNXREALTY": "^CNXREALTY"
        }
        idx_payload = {
            "symbols": {"tickers": list(idx_tv_map.keys()), "query": {"types": []}},
            "columns": ["close", "open", "high", "low", "change", "change_abs"]
        }
        r_idx = requests.post("https://scanner.tradingview.com/india/scan", json=idx_payload, headers=headers, timeout=5)
        if r_idx.status_code == 200:
            for item in r_idx.json().get("data", []):
                s_tv = item.get("s", "")
                d = item.get("d", [])
                yf_t = idx_tv_map.get(s_tv)
                if yf_t and len(d) >= 6 and d[0] is not None:
                    ltp = float(d[0])
                    op = float(d[1]) if d[1] is not None else ltp
                    hi = float(d[2]) if d[2] is not None else ltp
                    lo = float(d[3]) if d[3] is not None else ltp
                    chg_pct = float(d[4]) if d[4] is not None else 0.0
                    chg_abs = float(d[5]) if d[5] is not None else 0.0
                    pc = round(ltp - chg_abs, 2) if chg_abs != 0 else (round(ltp / (1.0 + chg_pct / 100.0), 2) if chg_pct != 0 else op)
                    out[yf_t] = (ltp, op, hi, lo, pc, None)
    except Exception:
        pass

    # 3. GLOBAL INDICES & COMMODITIES (SPX, DAX, USD/INR, GOLD, CRUDE): via yfinance (Only 11 tickers -> 0.5s!)
    try:
        global_list = [t for t in tkrs_tuple if t not in out and (t in INDICES_MAP or t in COMMODITY_MAP)]
        if global_list:
            q_data = yf.download(global_list, period="5d", interval="1d", progress=False, group_by='ticker', threads=5, timeout=6)
            if q_data is not None and not q_data.empty:
                if len(global_list) == 1 and not isinstance(q_data.columns, pd.MultiIndex):
                    q_data.columns = pd.MultiIndex.from_product([global_list, q_data.columns])
                elif isinstance(q_data.columns, pd.MultiIndex) and ('Close' in q_data.columns.levels[0] or 'Open' in q_data.columns.levels[0]):
                    q_data = q_data.swaplevel(axis=1)
                syms = q_data.columns.levels[0] if isinstance(q_data.columns, pd.MultiIndex) else []
                for s in syms:
                    sdf = q_data[s].dropna(subset=['Close'])
                    if not sdf.empty:
                        ltp = float(sdf['Close'].iloc[-1])
                        op = float(sdf['Open'].iloc[-1]) if pd.notna(sdf['Open'].iloc[-1]) else ltp
                        hi = float(sdf['High'].iloc[-1]) if pd.notna(sdf['High'].iloc[-1]) else ltp
                        lo = float(sdf['Low'].iloc[-1]) if pd.notna(sdf['Low'].iloc[-1]) else ltp
                        pc = float(sdf['Close'].iloc[-2]) if len(sdf) >= 2 else op
                        out[s] = (ltp, op, hi, lo, pc, None)
    except Exception:
        pass

    return out


@st.cache_data(ttl=30, show_spinner=False)
def _fast_5m_and_sniper_cache(tickers_tuple):
    five_min_data = fetch_cached_5m_data(list(tickers_tuple))
    processed_charts = {}
    nifty_intra_html = ""
    fetched_5m = five_min_data.columns.levels[0] if isinstance(five_min_data.columns, pd.MultiIndex) else five_min_data.columns

    if "^NSEI" in fetched_5m:
        try:
            n_raw = five_min_data["^NSEI"] if isinstance(five_min_data.columns, pd.MultiIndex) else five_min_data
            n_day = _fix_ist_df(process_5m_data(n_raw))
            if not n_day.empty and len(n_day) >= 2:
                n_day_ret = (float(n_day['Close'].iloc[-1]) / float(n_day['Open'].iloc[0]) - 1.0) * 100.0
                lb_idx = max(0, len(n_day) - 7)
                n_30m_ret = (float(n_day['Close'].iloc[-1]) / float(n_day['Close'].iloc[lb_idx]) - 1.0) * 100.0
                n_bias = "🟢 Bullish" if n_day_ret > 0.10 else ("🔴 Bearish" if n_day_ret < -0.10 else "⚪ Sideways")
                nifty_intra_html = (
                    f"<span style='color:#ffd700; font-weight:bold; font-size:13px; background:#21262d; "
                    f"border:1px solid #30363d; padding:2px 9px; border-radius:4px;'>"
                    f"Nifty Intraday: {n_day_ret:+.2f}% &nbsp;|&nbsp; Last 30m: {n_30m_ret:+.2f}% ({n_bias})</span>"
                )
        except Exception:
            pass

    for sym in tickers_tuple:
        try:
            df_raw = five_min_data[sym] if isinstance(five_min_data.columns, pd.MultiIndex) else five_min_data
            processed_charts[sym] = _fix_ist_df(process_5m_data(df_raw))
        except Exception:
            processed_charts[sym] = pd.DataFrame()

    sniper_res, _ = adaptive_live_engine(five_min_data, list(tickers_tuple), top_n=12, min_edge=60)
    return processed_charts, nifty_intra_html, sniper_res
_effective_refresh = 30

@st.fragment(run_every=f"{_effective_refresh}s")
def render_live_ui():
    col_main_80, col_side_20 = st.columns([4.02, 1.22], gap="small")

    # ---------------------------------------------------------
    # 👉 RIGHT 20% PANEL: COMPACT CONTROLS + EXCEL WATCHLIST
    # ---------------------------------------------------------
    with col_side_20:
        right_panel_box = st.container(height=720, border=True)
        with right_panel_box:
            st.markdown("<div class='right-panel-marker'></div>", unsafe_allow_html=True)
            _wl_modes = [
                "🔔 5m Alert Terminal",
                "📊 AI Strategy Analytics",
                "🏆 Legendary Analytics",
                "🤖 AI Predictions (F&O)",
                "🤖 AI Predictions (Mid Cap)",
                "🤖 AI Predictions (Small Cap)",                
                "High Score Stocks 🔥",
                "Day Trading Stocks 🚀",
                "Swing Trading 📈",
                "Legendary Strategy 🏆",
                "F&O + Top 200 Heatmap 🗺️",
                "Terminal Tables 🗃️",
                "My Portfolio 💼",
                "📝 Paper Trading 💼",
                "Commodity 🛢️",
                "Fundamentals 🏢",
                "Mutual Funds 📈",
                "Month Effect Advantage 📅"
            ]
            _saved_wl = _UI.get('watchlist_mode', _wl_modes[0])
            _wl_idx = _wl_modes.index(_saved_wl) if _saved_wl in _wl_modes else 0
            watchlist_mode = st.selectbox("Watchlist / Strategy", _wl_modes, index=_wl_idx, label_visibility="collapsed")
            _UI['watchlist_mode'] = watchlist_mode

            move_type_filter = ["All Day Trading Moves 🚀"]
            fund_filter = "Top Ranked Stocks ⭐"

            if "AI Predictions" in watchlist_mode:
                ai_strat_options = [
                    ADAPTIVE_STRAT,
                    "All Day Trading Moves 🚀",
                    "🏦 Inst-Backed One-Side Trend",
                    "🔬 CVD Flip Reversal (Before VWAP)",
                    OI_STRAT,
                    NEWS_STRAT,
                    DOMINO_STRAT,
                    "🔥 First Hour Vol Breakout (ORB+VWAP)",
                    "💥 Inside Bar Vol Breakout (NR7)",
                    "🧲 Intraday Dip & Support Bounce",
                    "⚡ Sudden VWAP Cross (Any Time)",
                    "🚀 Gap & Go (Open = Low)",
                    "💥 PDH / PDL Breakout",
                    "All Moves"
                ]
                with st.popover(f"🎯 Select Strategies ({len(st.session_state.selected_ai_strats)} Ticked)", use_container_width=True):
                    st.caption("Tick multiple strategies below:")
                    new_sel_ai = []
                    for s_opt in ai_strat_options:
                        chk = st.checkbox(s_opt, value=(s_opt in st.session_state.selected_ai_strats), key=f"chk_ai_{s_opt}")
                        if chk:
                            new_sel_ai.append(s_opt)
                    if new_sel_ai != st.session_state.selected_ai_strats:
                        st.session_state.selected_ai_strats = new_sel_ai if new_sel_ai else ["All Moves"]
                        _UI['selected_ai_strats'] = list(st.session_state.selected_ai_strats)
                        st.rerun()
                move_type_filter = st.session_state.selected_ai_strats

            elif watchlist_mode == "Swing Trading 📈":
                sw_strat_options = [
                    "📈 Minervini Trend Template (VCP)",
                    "📉 Strict VCP (Price & Vol Contraction)",
                    "🔥 Minervini MidCap 150",
                    "🚀 Minervini SmallCap 250",
                    "All Swing Stocks"
                ]
                with st.popover(f"📈 Swing Strategies ({len(st.session_state.selected_sw_strats)} Ticked)", use_container_width=True):
                    new_sel_sw = []
                    for s_opt in sw_strat_options:
                        chk = st.checkbox(s_opt, value=(s_opt in st.session_state.selected_sw_strats), key=f"chk_sw_{s_opt}")
                        if chk:
                            new_sel_sw.append(s_opt)
                    if new_sel_sw != st.session_state.selected_sw_strats:
                        st.session_state.selected_sw_strats = new_sel_sw if new_sel_sw else ["All Swing Stocks"]
                        _UI['selected_sw_strats'] = list(st.session_state.selected_sw_strats)
                        st.rerun()
                move_type_filter = st.session_state.selected_sw_strats

            elif watchlist_mode == "Legendary Strategy 🏆":
                strat_opts = [
                    "All Swing Trading Moves 📈",
                    "🏦 Institutional Accumulation (FII/DII Footprint)",
                    "🎯 52WH Pullback & 52WL Breakdown (Top 32)",
                    "🧲 The 20-EMA Holy Grail Pullback",
                    "📉 RSI(2) Mean Reversion (Larry Connors)",
                    "📈 Minervini Trend Template (VCP)",
                    "📉 Strict VCP (Price & Vol Contraction)",
                    "📦 Nicolas Darvas (Box Breakout)",
                    "📦 Nicolas Darvas Modified",
                    "📈 Stan Weinstein (Stage 2 Uptrend)",
                    "💥 Dan Zanger (Volume Explosion)",
                    "👑 King Strategy (SMA Bounce)",
                    "⏳ Anticipation SMA Base (20/50/150/200)"
                ]
                move_type_filter = [st.selectbox("Select Strategy", strat_opts, label_visibility="collapsed", key="legendary_filter_key")]

            elif watchlist_mode == "Fundamentals 🏢":
                fund_filter = st.selectbox("Fundamentals Filter", ["Top Ranked Stocks ⭐", "🦅 Warren Buffett Value Stocks", "Swing Trading Candidates 📈", "Nifty 50 Stocks", "My Portfolio 💼"], index=0, label_visibility="collapsed")

            default_view_idx = 0 if watchlist_mode in ["My Portfolio 💼", "F&O + Top 200 Heatmap 🗺️", "🔔 5m Alert Terminal", "📊 AI Strategy Analytics", "🏆 Legendary Analytics"] else 1
            view_mode = st.radio("Mode:", ["Heat Map", "Chart 📈", "News 📰"], index=default_view_idx, horizontal=True)
            _UI['view_mode'] = view_mode

            _grid_opts = ["Off", "1", "2", "4", "6"]
            _cur_g = _UI.get('grid_layout_mode', 'Off')
            if 'pro_grid_radio_key' not in st.session_state or st.session_state.pro_grid_radio_key != _cur_g:
                st.session_state.pro_grid_radio_key = _cur_g if _cur_g in _grid_opts else "Off"

            sel_grid = st.radio("📐 Grid:", _grid_opts, key="pro_grid_radio_key", horizontal=True, on_change=_on_grid_radio_change)
            st.session_state.grid_layout_mode = sel_grid
            _UI['grid_layout_mode'] = sel_grid

            with st.expander("⚙️ Filters, Sort & Search", expanded=False):
                st.session_state.pause_refresh = st.toggle("⏸️ Pause Refresh", value=st.session_state.pause_refresh)
                _sort_opts = [
                    "Score: High to Low ⭐ (Top First)",
                    "Intraday Pullback Max 📉 (DH / DL)",
                    "52W Pullback Max 📉 (Deep Discount)",
                    "% Change: High to Low 🟢",
                    "% Change: Low to High 🔴",
                    "Score: Low to High ⬆️"
                ]
                _saved_sort = _UI.get('sort_mode', _sort_opts[0])
                _sort_idx = _sort_opts.index(_saved_sort) if _saved_sort in _sort_opts else 0
                sort_mode = st.selectbox(
                    "Sort By",
                    _sort_opts,
                    index=_sort_idx,
                    key="main_sort_sel",
                    on_change=_on_filter_sort_change
                )
                _UI['sort_mode'] = sort_mode
                search_stock = st.selectbox("Search Stock", ["-- None --"] + all_names)
                _tf_opts = ["Intraday (5m)", "Daily Chart", "Weekly Chart"]
                _default_tf = 1 if watchlist_mode in ["Swing Trading 📈", "Legendary Strategy 🏆", "🏆 Legendary Analytics"] else 0
                chart_timeframe = st.radio("Timeframe", _tf_opts, index=_default_tf)
                _UI['chart_timeframe'] = chart_timeframe
                show_crosshair = st.toggle("⌖ Mini-Chart Crosshair (Price/Time)", value=False)
                show_vol = st.toggle("📊 Mini-Chart Vol Bars", value=False)

            side_watchlist_slot = st.container()

    # ---------------------------------------------------------
    # 👉 FAST DATA ENGINE (FIXED: LIVE VOLX, TRUE 5M VWAP/EMA10, NR7 & BULL/BEAR POWER)
    # ---------------------------------------------------------
    if st.session_state.pause_refresh:
        with col_main_80:
            st.info("⏸️ Data refresh is paused.")
        return

    df_live = (
        fetch_all_data()
        .drop_duplicates(subset=['T'], keep='first')
        .reset_index(drop=True)
        .copy()
    )
    _m_open_top = is_market_open()

    if not df_live.empty:
        _fast_quotes = fetch_fast_live_quotes(tuple(df_live['Fetch_T'].tolist()), _m_open_top)
        with LIVE_PRICES_LOCK:
            _live_snap = dict(LIVE_PRICES_GLOBAL)
        for _i, _r in df_live.iterrows():
            _ft = str(_r['Fetch_T'])
            _csym = _ft.replace(".NS", "")
            if _ft in _fast_quotes:
                _ltp, _op, _hi, _lo, _pc, _vx = _fast_quotes[_ft]
                df_live.at[_i, 'P'], df_live.at[_i, 'O'], df_live.at[_i, 'H'], df_live.at[_i, 'L'] = _ltp, _op, _hi, _lo
                df_live.at[_i, 'Prev_C'] = _pc
                if _vx is not None and _vx > 0:
                    df_live.at[_i, 'VolX'] = _vx
            if _csym in _live_snap:
                _nltp = _live_snap[_csym]
                df_live.at[_i, 'P'] = _nltp
                if _nltp > df_live.at[_i, 'H']: df_live.at[_i, 'H'] = _nltp
                if _nltp < df_live.at[_i, 'L'] or df_live.at[_i, 'L'] == 0: df_live.at[_i, 'L'] = _nltp

            # Live Recalculation of Day_C, Net_C, Bull_P, Bear_P & 52W Pullback
            _p_now = float(df_live.at[_i, 'P'])
            _o_now = float(df_live.at[_i, 'O'])
            _h_now = float(df_live.at[_i, 'H'])
            _l_now = float(df_live.at[_i, 'L'])
            _pc_now = float(df_live.at[_i, 'Prev_C'])
            _h52_now = float(df_live.at[_i, 'High52W'])

            if _o_now > 0: df_live.at[_i, 'Day_C'] = ((_p_now - _o_now) / _o_now) * 100.0
            if _pc_now > 0: df_live.at[_i, 'C'] = ((_p_now - _pc_now) / _pc_now) * 100.0
            if _h52_now > 0: df_live.at[_i, 'Pullback_52W'] = ((_h52_now - _p_now) / _h52_now) * 100.0
            _rng_now = _h_now - _l_now
            if _rng_now > 0:
                df_live.at[_i, 'Bull_P'] = ((_p_now - _l_now) / _rng_now) * 100.0
                df_live.at[_i, 'Bear_P'] = ((_h_now - _p_now) / _rng_now) * 100.0

    if df_live.empty:
        return

    df_indices = df_live[df_live['Is_Index']].copy()
    df_indices['Order'] = df_indices['T'].map({"NIFTY": 1, "BANKNIFTY": 2, "INDIA VIX": 3, "SPX": 4, "DAX": 5, "USD/INR": 6}).fillna(99)
    df_indices = df_indices.sort_values('Order')

    df_sectors = df_live[df_live['Is_Sector']].copy()
    sec_sort_key = "W_C" if chart_timeframe == "Weekly Chart" else "Day_C"
    df_sectors = df_sectors.sort_values(by=sec_sort_key, ascending=False)

    df_all_stocks = df_live[(~df_live['Is_Index']) & (~df_live['Is_Sector']) & (~df_live['Is_Commodity'])].copy()
    df_commodities = df_live[df_live['Is_Commodity']].copy()
    df_port_saved = load_portfolio().copy()

    # 🔥 FIX: Chinna stocks / BSE stocks / kotha stocks Portfolio lo unte vatini automatic ga df_all_stocks loki add cheyadam
    if not df_port_saved.empty:
        _existing_syms = set(df_all_stocks['T'].astype(str).str.upper().str.strip())
        _missing_port = [
            (str(r['Symbol']).upper().strip(), float(r.get('Buy_Price', 0) or 0))
            for _, r in df_port_saved.iterrows()
            if str(r.get('Symbol', '')).strip() != "" and str(r['Symbol']).upper().strip() not in _existing_syms
        ]
        if _missing_port:
            _extra_rows = []
            for _msym, _mbp in _missing_port:
                _mltp, _mop, _mhi, _mlo, _mpc = _mbp, _mbp, _mbp, _mbp, _mbp
                for _sfx in (".NS", ".BO"):
                    try:
                        _mdf = yf.download(f"{_msym}{_sfx}", period="1mo", interval="1d", progress=False, timeout=8)
                        if isinstance(_mdf.columns, pd.MultiIndex):
                            _mdf.columns = _mdf.columns.get_level_values(0)
                        _mdf = _mdf.dropna(subset=['Close'])
                        if not _mdf.empty:
                            _mltp = float(_mdf['Close'].iloc[-1])
                            _mop = float(_mdf['Open'].iloc[-1]) if pd.notna(_mdf['Open'].iloc[-1]) else _mltp
                            _mhi = float(_mdf['High'].iloc[-1]) if pd.notna(_mdf['High'].iloc[-1]) else _mltp
                            _mlo = float(_mdf['Low'].iloc[-1]) if pd.notna(_mdf['Low'].iloc[-1]) else _mltp
                            _mpc = float(_mdf['Close'].iloc[-2]) if len(_mdf) >= 2 else _mop
                            break
                    except Exception:
                        pass
                _mday_c = ((_mltp - _mop) / _mop * 100.0) if _mop > 0 else 0.0
                _mnet_c = ((_mltp - _mpc) / _mpc * 100.0) if _mpc > 0 else 0.0
                _extra_rows.append({
                    "VCP_Contract": False, "VCP_Vol_Dry": False,
                    "Fetch_T": f"{_msym}.NS", "T": _msym, "P": _mltp, "O": _mop, "H": _mhi, "L": _mlo, "Prev_C": _mpc,
                    "Prev_H": _mhi, "Prev_L": _mlo, "W_EMA10": _mltp, "W_EMA50": _mltp,
                    "D_EMA50": _mltp, "EMA20": _mltp, "SMA20": _mltp, "SMA50": _mltp, "SMA150": _mltp, "SMA200": _mltp,
                    "High52W": _mhi, "Low52W": _mlo, "SMA200_20D": _mltp,
                    "Day_C": _mday_c, "C": _mnet_c, "W_C": _mnet_c, "S": 10, "VolX": 1.0,
                    "Is_Swing": False, "Is_W_Pullback": False, "VWAP": _mltp,
                    "ATR": max(_mltp * 0.02, 1.0), "Narrow_CPR": False, "Bull_P": 50.0, "Bear_P": 50.0,
                    "Is_Index": False, "Is_Sector": False, "Sector": "OTHER", "Is_Commodity": False,
                    "SMA150_20D": _mltp, "Box_Top20": _mhi, "Box_Bot20": _mlo, "Pullback_52W": 0.0,
                    "RSI2": 50.0, "RSI14": 50.0
                })
            if _extra_rows:
                _df_extra = pd.DataFrame(_extra_rows)
                df_live = pd.concat([df_live, _df_extra], ignore_index=True)
                df_all_stocks = pd.concat([df_all_stocks, _df_extra], ignore_index=True)

    if watchlist_mode == "Swing Trading 📈": strict_allowed = set(NIFTY_50 + FNO_STOCKS + MIDCAP_150 + SMALLCAP_250)
    elif watchlist_mode == "🤖 AI Predictions (Mid Cap)": strict_allowed = set(MIDCAP_150)
    elif watchlist_mode == "🤖 AI Predictions (Small Cap)": strict_allowed = set(SMALLCAP_250)
    else: strict_allowed = set(NIFTY_50 + FNO_STOCKS)

    df_stocks = df_all_stocks[df_all_stocks['T'].isin(strict_allowed)].copy()
    _port_tkrs = [f"{str(s).upper().strip()}.NS" for s in df_port_saved['Symbol'].tolist() if str(s).strip() != ""]
    core_tkrs = tuple(sorted(list(set(df_indices['Fetch_T'].tolist() + df_sectors['Fetch_T'].tolist() + df_commodities['Fetch_T'].tolist() + df_stocks['Fetch_T'].tolist() + _port_tkrs + st.session_state.pinned_stocks))))
    processed_charts, nifty_intra_html, sniper_cached_res = _fast_5m_and_sniper_cache(core_tkrs)

    # 🔥 TRUE 5-MIN PRICE (P, O, H, L, Prev_C, Day_C) + VWAP & EMA_10 SYNC INTO DATAFRAMES
    _true_vwap_map, _intra_ema10_map = {}, {}
    _5m_p_map, _5m_o_map, _5m_h_map, _5m_l_map, _5m_pc_map = {}, {}, {}, {}, {}

    with LIVE_PRICES_LOCK:
        _ws_snap = dict(LIVE_PRICES_GLOBAL)

    for _sym_k, _df_5m in processed_charts.items():
        if _df_5m is not None and not _df_5m.empty:
            if 'VWAP' in _df_5m.columns and pd.notna(_df_5m['VWAP'].iloc[-1]) and float(_df_5m['VWAP'].iloc[-1]) > 0:
                _true_vwap_map[_sym_k] = float(_df_5m['VWAP'].iloc[-1])
            if 'EMA_10' in _df_5m.columns and pd.notna(_df_5m['EMA_10'].iloc[-1]) and float(_df_5m['EMA_10'].iloc[-1]) > 0:
                _intra_ema10_map[_sym_k] = float(_df_5m['EMA_10'].iloc[-1])

            _sess = (_df_5m.index.to_series().diff() > pd.Timedelta(minutes=120)).cumsum()
            _last_s = _sess.iloc[-1]
            _td = _df_5m[_sess == _last_s]
            _prev_td = _df_5m[_sess == (_last_s - 1)]
            if not _td.empty:
                _csym = str(_sym_k).replace(".NS", "")
                _5m_p_map[_sym_k] = float(_ws_snap.get(_csym, _td['Close'].iloc[-1]))
                _5m_o_map[_sym_k] = float(_td['Open'].iloc[0])
                _5m_h_map[_sym_k] = max(float(_td['High'].max()), _5m_p_map[_sym_k])
                _5m_l_map[_sym_k] = min(float(_td['Low'].min()), _5m_p_map[_sym_k])
                if not _prev_td.empty:
                    _5m_pc_map[_sym_k] = float(_prev_td['Close'].iloc[-1])

    for _target_df in (df_live, df_all_stocks, df_stocks, df_indices, df_sectors):
        _target_df['VWAP'] = pd.to_numeric(_target_df['Fetch_T'].map(_true_vwap_map), errors='coerce').fillna(_target_df['VWAP']).astype(float)
        _target_df['Intra_EMA10'] = pd.to_numeric(_target_df['Fetch_T'].map(_intra_ema10_map), errors='coerce').fillna(_target_df['VWAP']).astype(float)

        _has_5m = _target_df['Fetch_T'].isin(_5m_p_map.keys()) if _m_open_top else (_target_df['Fetch_T'].isin(_5m_p_map.keys()) & (~_target_df['Fetch_T'].isin(_fast_quotes.keys())))
        if _has_5m.any():
            for _col, _mp in [('P', _5m_p_map), ('O', _5m_o_map), ('H', _5m_h_map), ('L', _5m_l_map), ('Prev_C', _5m_pc_map)]:
                if _mp:
                    _target_df[_col] = _target_df[_col].astype(float)
                    _vals = pd.to_numeric(_target_df['Fetch_T'].map(_mp), errors='coerce')
                    _target_df.loc[_has_5m, _col] = _vals[_has_5m].fillna(_target_df.loc[_has_5m, _col]).astype(float)

        _target_df['Day_C'] = np.where(
            _target_df['O'] > 0,
            ((_target_df['P'] - _target_df['O']) / _target_df['O']) * 100.0,
            _target_df['Day_C']
        )
        _target_df['C'] = np.where(
            _target_df['Prev_C'] > 0,
            ((_target_df['P'] - _target_df['Prev_C']) / _target_df['Prev_C']) * 100.0,
            _target_df['C']
        )
        _rng = (_target_df['H'] - _target_df['L']).replace(0, np.nan)
        _target_df['Bull_P'] = (((_target_df['P'] - _target_df['L']) / _rng) * 100.0).fillna(_target_df['Bull_P'])
        _target_df['Bear_P'] = (((_target_df['H'] - _target_df['P']) / _rng) * 100.0).fillna(_target_df['Bear_P'])

    # 🔥 BUILD LIVE 5-MIN CANDLESTICK CHART FOR VWAP BUY/SELL BREADTH (WITH VWAP & EMA_10)
    _fno_univ_fts = [f"{s}.NS" for s in set(NIFTY_50).union(set(FNO_STOCKS))]
    _b_open_l, _b_high_l, _b_low_l, _b_close_l, _b_vol_l = [], [], [], [], []
    for _u_ft in _fno_univ_fts:
        _df5_u = processed_charts.get(_u_ft)
        if _df5_u is None or _df5_u.empty or 'VWAP' not in _df5_u.columns:
            continue
        _vw_u = _df5_u['VWAP']
        _b_open_l.append((_df5_u['Open'] > _vw_u).astype(float))
        _b_high_l.append((_df5_u['High'] > _vw_u).astype(float))
        _b_low_l.append((_df5_u['Low'] > _vw_u).astype(float))
        _b_close_l.append((_df5_u['Close'] > _vw_u).astype(float))
        if 'Volume' in _df5_u.columns:
            _b_vol_l.append(_df5_u['Volume'].fillna(0.0).astype(float))

    if _b_close_l:
        _c_mat = pd.concat(_b_close_l, axis=1).sort_index()
        _valid_cnt = _c_mat.notna().sum(axis=1)
        _keep_ts = _valid_cnt >= max(3, int(_valid_cnt.max() * 0.35))
        _c_mat = _c_mat.loc[_keep_ts]
        _valid_cnt = _valid_cnt.loc[_keep_ts].replace(0, np.nan)

        _o_mat = pd.concat(_b_open_l, axis=1).reindex(_c_mat.index)
        _h_mat = pd.concat(_b_high_l, axis=1).reindex(_c_mat.index)
        _l_mat = pd.concat(_b_low_l, axis=1).reindex(_c_mat.index)

        _bc = ((_c_mat.sum(axis=1) / _valid_cnt) * 100.0).round(2)
        _bo_raw = ((_o_mat.sum(axis=1) / _valid_cnt) * 100.0).round(2)
        _bo = _bc.shift(1).fillna(_bo_raw).round(2)
        _bh = np.maximum(((_h_mat.sum(axis=1) / _valid_cnt) * 100.0).round(2), np.maximum(_bo, _bc))
        _bl = np.minimum(((_l_mat.sum(axis=1) / _valid_cnt) * 100.0).round(2), np.minimum(_bo, _bc))
        _bv = pd.concat(_b_vol_l, axis=1).reindex(_c_mat.index).sum(axis=1).fillna(1000.0) if _b_vol_l else pd.Series(1000.0, index=_c_mat.index)

        _df_vwap_bs = pd.DataFrame({
            'Open': _bo, 'High': _bh, 'Low': _bl, 'Close': _bc, 'Volume': _bv
        }, index=_c_mat.index).dropna()

        _df_mkt_now = df_live[(~df_live['Is_Index']) & (~df_live['Is_Sector']) & (~df_live['Is_Commodity']) & (df_live['T'].isin(set(NIFTY_50).union(set(FNO_STOCKS))))].drop_duplicates(subset=['T'])
        if not _df_mkt_now.empty and not _df_vwap_bs.empty:
            _live_bpct = round(float((_df_mkt_now['P'] > _df_mkt_now['VWAP']).sum()) / float(len(_df_mkt_now)) * 100.0, 2)
            _last_ts = _df_vwap_bs.index[-1]
            _df_vwap_bs.at[_last_ts, 'Close'] = _live_bpct
            _df_vwap_bs.at[_last_ts, 'High'] = max(float(_df_vwap_bs.at[_last_ts, 'High']), _live_bpct)
            _df_vwap_bs.at[_last_ts, 'Low'] = min(float(_df_vwap_bs.at[_last_ts, 'Low']), _live_bpct)

        _df_vwap_bs_proc = _fix_ist_df(_df_vwap_bs).tail(375).copy()
        if not _df_vwap_bs_proc.empty:
            _df_vwap_bs_proc['EMA_10'] = _df_vwap_bs_proc['Close'].ewm(span=10, adjust=False).mean()
            _df_vwap_bs_proc['EMA_20'] = _df_vwap_bs_proc['Close'].ewm(span=20, adjust=False).mean()
            _df_vwap_bs_proc['EMA_50'] = _df_vwap_bs_proc['Close'].ewm(span=50, adjust=False).mean()
            _df_vwap_bs_proc['EMA_100'] = _df_vwap_bs_proc['Close'].ewm(span=100, adjust=False).mean()
            _df_vwap_bs_proc['EMA_200'] = _df_vwap_bs_proc['Close'].ewm(span=200, adjust=False).mean()
            _tr_bs = pd.concat([
                _df_vwap_bs_proc['High'] - _df_vwap_bs_proc['Low'],
                (_df_vwap_bs_proc['High'] - _df_vwap_bs_proc['Close'].shift(1)).abs(),
                (_df_vwap_bs_proc['Low'] - _df_vwap_bs_proc['Close'].shift(1)).abs()
            ], axis=1).max(axis=1)
            _df_vwap_bs_proc['ATR_13'] = _tr_bs.ewm(span=13, adjust=False).mean().bfill().fillna(2.0)
            _tp_bs = (_df_vwap_bs_proc['High'] + _df_vwap_bs_proc['Low'] + _df_vwap_bs_proc['Close']) / 3.0
            _sdate_bs = _df_vwap_bs_proc.index.date
            _df_vwap_bs_proc['VWAP'] = _tp_bs.groupby(_sdate_bs).transform(lambda x: x.expanding().mean())
            _df_vwap_bs_proc['SMA_50'] = _df_vwap_bs_proc['Close'].rolling(20, min_periods=1).mean()
            _df_vwap_bs_proc['SMA_150'] = _df_vwap_bs_proc['Close'].rolling(50, min_periods=1).mean()
            _df_vwap_bs_proc['SMA_200'] = _df_vwap_bs_proc['Close'].rolling(100, min_periods=1).mean()
            _df_vwap_bs_proc['SMA_10'] = _df_vwap_bs_proc['Close'].rolling(10, min_periods=1).mean()
            _df_vwap_bs_proc['SMA_40'] = _df_vwap_bs_proc['Close'].rolling(40, min_periods=1).mean()

            processed_charts["^VWAP_BS"] = _df_vwap_bs_proc
            _SS.setdefault('5m_store', {})["^VWAP_BS"] = _df_vwap_bs_proc

            _sess_bs = (_df_vwap_bs_proc.index.to_series().diff() > pd.Timedelta(minutes=120)).cumsum()
            _td_bs = _df_vwap_bs_proc[_sess_bs == _sess_bs.iloc[-1]]
            _p_bs = float(_td_bs['Close'].iloc[-1])
            _o_bs = float(_td_bs['Open'].iloc[0])
            _h_bs = float(_td_bs['High'].max())
            _l_bs = float(_td_bs['Low'].min())
            _vw_bs = float(_td_bs['VWAP'].iloc[-1]) if 'VWAP' in _td_bs.columns else _p_bs
            _em_bs = float(_td_bs['EMA_10'].iloc[-1]) if 'EMA_10' in _td_bs.columns else _p_bs
            _net_dom = round(_p_bs - 50.0, 2)
            _bs_icon = "🟢 BUY DOM" if _p_bs >= 53.0 else ("🔴 SELL DOM" if _p_bs <= 47.0 else "⚖️ NEUTRAL")

            _bs_row = {
                "VCP_Contract": False, "VCP_Vol_Dry": False,
                "Fetch_T": "^VWAP_BS", "T": "VWAP B/S%", "P": _p_bs, "O": _o_bs, "H": _h_bs, "L": _l_bs, "Prev_C": 50.0,
                "Prev_H": _h_bs, "Prev_L": _l_bs, "W_EMA10": _em_bs, "W_EMA50": 50.0,
                "D_EMA50": 50.0, "EMA20": _em_bs, "SMA20": 50.0, "SMA50": 50.0, "SMA150": 50.0, "SMA200": 50.0,
                "High52W": 100.0, "Low52W": 0.0, "SMA200_20D": 50.0,
                "Day_C": _net_dom, "C": _net_dom, "W_C": _net_dom, "S": int(_p_bs), "VolX": 1.5,
                "Is_Swing": False, "Is_W_Pullback": False, "VWAP": _vw_bs, "Intra_EMA10": _em_bs,
                "ATR": max(float(_td_bs['ATR_13'].iloc[-1]) if 'ATR_13' in _td_bs.columns else 3.0, 1.5),
                "Narrow_CPR": False, "Bull_P": _p_bs, "Bear_P": 100.0 - _p_bs,
                "Is_Index": True, "Is_Sector": False, "Sector": "MARKET BREADTH", "Is_Commodity": False,
                "SMA150_20D": 50.0, "Box_Top20": _h_bs, "Box_Bot20": _l_bs, "Pullback_52W": 0.0,
                "RSI2": 50.0, "RSI14": _p_bs, "Strategy_Icon": _bs_icon, "Order": 0
            }
            df_live = pd.concat([pd.DataFrame([_bs_row]), df_live[df_live['Fetch_T'] != "^VWAP_BS"]], ignore_index=True)
            df_indices = pd.concat([pd.DataFrame([_bs_row]), df_indices[df_indices['Fetch_T'] != "^VWAP_BS"]], ignore_index=True).sort_values('Order')

    df_lookup = df_live.drop_duplicates(subset=['Fetch_T'], keep='first').set_index('Fetch_T').to_dict('index')
    weekly_trends = {}
    for sym, sym_row in df_lookup.items():
        w_ema10, w_ema50, last_p = float(sym_row.get('W_EMA10', 0)), float(sym_row.get('W_EMA50', 0)), float(sym_row.get('P', 0))
        weekly_trends[sym] = 'Bullish' if (last_p > w_ema10 and w_ema10 >= w_ema50) else ('Bearish' if (last_p < w_ema10 and w_ema10 <= w_ema50) else 'Neutral')

    # 🔥 1. TODAY PERFORMING SECTOR POINTS (Buy & Sell Sectors ki Extra Points)
    df_nifty = df_all_stocks[df_all_stocks['T'].isin(NIFTY_50)].copy()
    sector_perf = df_nifty.groupby('Sector')['C'].mean().sort_values(ascending=False)
    sector_perf = sector_perf[sector_perf.index != "OTHER"]

    sector_bull_perf = sector_perf[sector_perf > 0].sort_values(ascending=False)
    bull_bonus_map = {sec: max(10 - (rank * 2), 0) for rank, sec in enumerate(sector_bull_perf.index)}

    sector_bear_perf = sector_perf[sector_perf < 0].sort_values(ascending=True)
    bear_bonus_map = {sec: max(10 - (rank * 2), 0) for rank, sec in enumerate(sector_bear_perf.index)}

    # 🔥 2. 5-MIN TREND SCORE & ALPHA TAGS
    alpha_tags, trend_scores = {}, {}
    nifty_dist_5m = 0.25
    if "^NSEI" in processed_charts and not processed_charts["^NSEI"].empty:
        _nd = processed_charts["^NSEI"]
        _nltp, _nvwap = float(_nd['Close'].iloc[-1]), float(_nd['VWAP'].iloc[-1])
        if _nvwap > 0:
            nifty_dist_5m = max(abs(_nltp - _nvwap) / _nvwap * 100.0, 0.25)

    for sym, df_day in processed_charts.items():
        if df_day is None or df_day.empty:
            continue
        last_price = float(df_day['Close'].iloc[-1])
        last_vwap = float(df_day['VWAP'].iloc[-1])
        sym_info = df_lookup.get(sym, {})
        net_chg = float(sym_info.get('C', 0))

        alpha_tag = ""
        if len(df_day) >= 50 and last_vwap > 0:
            stock_dist_5m = abs(last_price - last_vwap) / last_vwap * 100.0
            if stock_dist_5m > (nifty_dist_5m * 3): alpha_tag = "🚀Alpha-Mover"
            elif stock_dist_5m > (nifty_dist_5m * 2): alpha_tag = "💪Nifty-Beater"

        one_sided_tag, trend_bonus = "", 0
        if len(df_day) >= 12 and last_vwap > 0:
            trend_candles = (df_day['Low'] >= df_day['VWAP']).sum() if net_chg > 0 else (df_day['High'] <= df_day['VWAP']).sum()
            if (trend_candles / len(df_day)) >= 0.85:
                current_gap_pct = abs(last_price - last_vwap) / last_vwap * 100.0
                if current_gap_pct >= 1.50: one_sided_tag, trend_bonus = "🌊Mega-1.5%", 7
                elif current_gap_pct >= 1.00: one_sided_tag, trend_bonus = "🌊Super-1.0%", 5
                elif current_gap_pct >= 0.50: one_sided_tag, trend_bonus = "🌊Trend-0.5%", 3
                else: one_sided_tag, trend_bonus = "🌊Trend", 1

        trap_tag, trap_bonus = "", 0
        if len(df_day) >= 6 and last_vwap > 0:
            curr_open = float(df_day['Open'].iloc[-1])
            day_open, day_high, day_low = float(sym_info.get('O', 0)), float(sym_info.get('H', 0)), float(sym_info.get('L', 0))
            morning_spike = (day_high - day_open) / day_open * 100.0 if day_open > 0 else 0
            morning_drop = (day_open - day_low) / day_open * 100.0 if day_open > 0 else 0
            if morning_spike >= 1.0 and last_price < last_vwap and last_price < curr_open:
                trap_tag, trap_bonus = "🎯 Reversal Sell 🩸", 6
            elif morning_drop >= 1.0 and last_price > last_vwap and last_price > curr_open:
                trap_tag, trap_bonus = "🎯 Reversal Buy 🚀", 6

        alpha_tags[sym] = f"{alpha_tag} {one_sided_tag} {trap_tag}".strip()
        trend_scores[sym] = trend_bonus + trap_bonus

    # 🔥 3. ADD SECTOR BONUS & TREND SCORE ONLY FOR TERMINAL TABLES, HIGH SCORE & DAY TRADING
    for _tdf in (df_all_stocks, df_stocks):
        _tdf['AlphaTag'] = _tdf['Fetch_T'].map(alpha_tags).fillna("")
        if watchlist_mode in ["Terminal Tables 🗃️", "High Score Stocks 🔥", "Day Trading Stocks 🚀"]:
            _tdf['Trend_Score'] = pd.to_numeric(_tdf['Fetch_T'].map(trend_scores), errors='coerce').fillna(0).astype(int)
            _tdf['Sector_Bonus'] = np.where(
                _tdf['Day_C'] >= 0,
                _tdf['Sector'].map(bull_bonus_map).fillna(0),
                _tdf['Sector'].map(bear_bonus_map).fillna(0)
            ).astype(int)
            _tdf['S'] = _tdf['S'] + _tdf['Trend_Score'] + _tdf['Sector_Bonus']
        else:
            _tdf['Trend_Score'] = 0
            _tdf['Sector_Bonus'] = 0

    df_filtered = df_stocks.copy()
    sort_key = "W_C" if chart_timeframe == "Weekly Chart" else "Day_C"

    if watchlist_mode == "My Portfolio 💼":
        port_tickers = [f"{str(sym).upper().strip()}.NS" for sym in df_port_saved['Symbol'].tolist() if str(sym).strip() != ""]
        df_filtered = df_all_stocks[df_all_stocks['Fetch_T'].isin(port_tickers)].copy()
    elif watchlist_mode == "📝 Paper Trading 💼":
        pp_df_now = load_paper_portfolio()
        pp_tickers = [f"{str(sym).upper().strip()}.NS" for sym in pp_df_now['Symbol'].tolist() if str(sym).strip() != ""] if not pp_df_now.empty else []
        df_filtered = df_all_stocks[df_all_stocks['Fetch_T'].isin(pp_tickers)].copy()
    elif watchlist_mode == "🔔 5m Alert Terminal":
        _restore_today_alerts_from_sheet()
        _lk_syms = list(_SS.get('popup_locked_stocks', {}).keys())
        if not _lk_syms:
            _df_ah = load_5m_alerts_history()
            if not _df_ah.empty:
                _latest_dt = sorted(_df_ah['Date'].astype(str).unique().tolist(), reverse=True)[0]
                _lk_syms = _df_ah[_df_ah['Date'].astype(str) == _latest_dt]['Symbol'].astype(str).str.upper().str.strip().tolist()
        df_filtered = df_all_stocks[df_all_stocks['T'].isin(_lk_syms)].copy()
    elif watchlist_mode == "Commodity 🛢️":
        df_filtered = df_commodities.copy()
    elif watchlist_mode == "Fundamentals 🏢":
        _p_syms = df_port_saved['Symbol'].tolist() if not df_port_saved.empty else []
        _df_f50 = fetch_fundamentals_data(fund_filter, _p_syms)
        if not _df_f50.empty:
            _f50_fts = _df_f50['Fetch_T'].tolist()
            # 2500 స్టాక్స్ నుండి వచ్చిన కొత్త స్టాక్స్‌కి 5-నిమిషాల చార్ట్ డేటా లేకపోతే వెంటనే తెస్తుంది
            _miss_5m = [ft for ft in _f50_fts if ft not in processed_charts or processed_charts[ft].empty]
            if _miss_5m:
                _ex_5m = fetch_cached_5m_data(_miss_5m)
                if not _ex_5m.empty:
                    for _mft in _miss_5m:
                        try:
                            _raw_c = _ex_5m[_mft] if isinstance(_ex_5m.columns, pd.MultiIndex) else _ex_5m
                            processed_charts[_mft] = _fix_ist_df(process_5m_data(_raw_c))
                        except Exception:
                            pass

            _existing_map = df_all_stocks.drop_duplicates(subset=['T']).set_index('T').to_dict('index')
            _f_rows = []
            for _, _fr in _df_f50.iterrows():
                _sym = str(_fr['Symbol']).strip()
                _ft = f"{_sym}.NS"
                _ltp = float(_fr['LTP'])
                _dc = float(_fr['Day_C'])
                _iscore = int(_fr['Inst_Score'])
                _gtag = str(_fr['Grade_Tag'])
                _h52 = float(_fr['52W High'])
                _l52 = float(_fr['52W Low'])

                _df5 = processed_charts.get(_ft, pd.DataFrame())
                _vwap_v = float(_df5['VWAP'].iloc[-1]) if (not _df5.empty and 'VWAP' in _df5.columns) else _ltp
                _ema10_v = float(_df5['EMA_10'].iloc[-1]) if (not _df5.empty and 'EMA_10' in _df5.columns) else _ltp

                if _sym in _existing_map:
                    _base_r = dict(_existing_map[_sym])
                else:
                    _op_v = round(_ltp / (1.0 + _dc / 100.0), 2) if _dc != 0 else _ltp
                    _hi_v = float(_df5['High'].tail(75).max()) if not _df5.empty else max(_ltp, _op_v)
                    _lo_v = float(_df5['Low'].tail(75).min()) if not _df5.empty else min(_ltp, _op_v)
                    _base_r = {
                        "VCP_Contract": False, "VCP_Vol_Dry": False,
                        "Fetch_T": _ft, "T": _sym, "P": _ltp, "O": _op_v, "H": _hi_v, "L": _lo_v, "Prev_C": _op_v,
                        "Prev_H": _hi_v, "Prev_L": _lo_v, "W_EMA10": _ltp, "W_EMA50": _ltp,
                        "D_EMA50": _ltp, "EMA20": _ltp, "SMA20": _ltp, "SMA50": _ltp, "SMA150": _ltp, "SMA200": _ltp,
                        "High52W": _h52, "Low52W": _l52, "SMA200_20D": _ltp,
                        "Day_C": _dc, "C": _dc, "W_C": _dc, "VolX": 1.2,
                        "Is_Swing": True, "Is_W_Pullback": False, "VWAP": _vwap_v, "Intra_EMA10": _ema10_v,
                        "ATR": max(_ltp * 0.02, 1.0), "Narrow_CPR": False, "Bull_P": 60.0 if _dc >= 0 else 40.0, "Bear_P": 40.0 if _dc >= 0 else 60.0,
                        "Is_Index": False, "Is_Sector": False, "Sector": str(_fr['Sector']), "Is_Commodity": False,
                        "SMA150_20D": _ltp, "Box_Top20": _h52, "Box_Bot20": _l52,
                        "Pullback_52W": float(_fr['Dist_52H']), "RSI2": 50.0, "RSI14": 55.0
                    }

                _base_r["T"] = _sym
                _base_r["Fetch_T"] = _ft
                _base_r["P"] = _ltp
                _base_r["Day_C"] = _dc
                _base_r["S"] = _iscore
                _base_r["AI_Prob"] = _iscore
                _base_r["Sector"] = str(_fr['Sector'])
                _base_r["VWAP"] = _vwap_v
                _base_r["Intra_EMA10"] = _ema10_v
                _base_r["Strategy_Icon"] = f"🟢 {_gtag}" if _dc >= 0 else f"🔴 {_gtag}"
                _base_r["AlphaTag"] = f"🏛️Inst:{_iscore} | ROE:{_fr['ROE %']:.0f}% | PE:{_fr['P/E Ratio']:.1f}"
                _f_rows.append(_base_r)
                df_lookup[_ft] = _base_r

            df_filtered = pd.DataFrame(_f_rows)
            # కొత్త స్టాక్స్‌ని df_live & df_all_stocks లోకి కలపడం (Grid, Inspector & News కోసం)
            _new_only = df_filtered[~df_filtered['T'].isin(set(df_all_stocks['T']))]
            if not _new_only.empty:
                df_all_stocks = pd.concat([df_all_stocks, _new_only], ignore_index=True)
                df_live = pd.concat([df_live, _new_only], ignore_index=True)
        else:
            df_filtered = pd.DataFrame(columns=df_stocks.columns)
    elif watchlist_mode == "F&O + Top 200 Heatmap 🗺️":
        df_filtered = df_all_stocks[df_all_stocks['T'].isin(set(NIFTY_50 + FNO_STOCKS))].copy()
    elif watchlist_mode == "Day Trading Stocks 🚀":
        df_filtered = df_stocks[df_stocks['C'].abs() >= 1.0].copy()
        df_filtered['Strategy_Icon'] = np.where(df_filtered['Day_C'] >= 0, "🚀 BUY", "🩸 SELL")
    elif watchlist_mode in ["High Score Stocks 🔥", "Terminal Tables 🗃️"]:
        df_filtered = df_stocks[df_stocks['S'] >= 10].copy()
    elif "AI Predictions" in watchlist_mode:
        _now_ai_dt = now_ist()
        _now_ai_t = _now_ai_dt.time()
        _today_ai_str = _now_ai_dt.strftime('%Y-%m-%d')
        _is_ai_fno = (watchlist_mode == "🤖 AI Predictions (F&O)")
        _ai_10_2_set = _SS.setdefault('ai_fno_10_2_syms', set())
        if _SS.get('ai_fno_10_2_date') != _today_ai_str:
            _ai_10_2_set.clear()
            _SS['ai_fno_10_2_date'] = _today_ai_str
        # 🔥 STEP A: FIX RVOL (VolX) FROM 5-MIN CHARTS SO AFTERNOON/CLOSED MARKET NEVER SHOWS 0.3x
        _true_5m_volx = {}
        for _ft_v, _df5_v in processed_charts.items():
            if _df5_v is not None and not _df5_v.empty and 'Volume' in _df5_v.columns and len(_df5_v) >= 15:
                _v_s = _df5_v['Volume'].fillna(0.0).astype(float)
                _sess_v = (_df5_v.index.to_series().diff() > pd.Timedelta(minutes=120)).cumsum()
                _td_v = _v_s[_sess_v == _sess_v.iloc[-1]]
                _prev_v = _v_s[_sess_v < _sess_v.iloc[-1]]
                _base_v = float(_prev_v.mean()) if (len(_prev_v) >= 10 and float(_prev_v.mean()) > 0) else float(_v_s.mean())
                if _base_v > 0 and not _td_v.empty:
                    _day_ratio = float(_td_v.mean()) / _base_v
                    _rec_ratio = float(_td_v.tail(6).max()) / (_base_v * 1.35)
                    _true_5m_volx[_ft_v] = round(max(_day_ratio, _rec_ratio), 1)

        df_filtered = df_filtered.copy()
        _mapped_vx = pd.to_numeric(df_filtered['Fetch_T'].map(_true_5m_volx), errors='coerce').fillna(df_filtered['VolX'])
        df_filtered['VolX'] = np.clip(np.maximum(df_filtered['VolX'].clip(upper=12.0), _mapped_vx), 0.5, 12.0).round(1)

        # 🚫 GLOBAL FLAT-STOCK FILTER: కనీసం 0.65% ప్రైస్ మూవ్ లేని స్టాక్స్ (ఉదా: IDEA 0.00%) పూర్తిగా తొలగింపు
        df_filtered = df_filtered[df_filtered['Day_C'].abs() >= 0.65].copy()

        intra_ema = df_filtered['Intra_EMA10'].where(df_filtered['Intra_EMA10'] > 0, df_filtered['VWAP'])
        base_buy = (df_filtered['P'] > intra_ema) & (df_filtered['P'] > df_filtered['VWAP']) & (df_filtered['Day_C'] >= 0.65)
        base_sell = (df_filtered['P'] < intra_ema) & (df_filtered['P'] < df_filtered['VWAP']) & (df_filtered['Day_C'] <= -0.65)

        ai_strats_to_run = list(move_type_filter) if isinstance(move_type_filter, list) else [move_type_filter]
        if "All Day Trading Moves 🚀" in ai_strats_to_run:
            for _core_s in [
                "🏦 Inst-Backed One-Side Trend",
                "🔬 CVD Flip Reversal (Before VWAP)",
                "🔥 First Hour Vol Breakout (ORB+VWAP)",
                "💥 Inside Bar Vol Breakout (NR7)",
                "🧲 Intraday Dip & Support Bounce",
                "⚡ Sudden VWAP Cross (Any Time)",
                "🚀 Gap & Go (Open = Low)",
                "💥 PDH / PDL Breakout"
            ]:
                if _core_s not in ai_strats_to_run:
                    ai_strats_to_run.append(_core_s)

        is_multi_strat = len([s for s in ai_strats_to_run if s != "All Day Trading Moves 🚀"]) > 1
        per_strat_cap = 5 if is_multi_strat else 15

        def _calc_unified_power_score(df_in, bonus_pts=0):
            """ప్రైస్ మూవ్ % + వాల్యూమ్ (RVOL) ఆధారంగా అన్ని స్ట్రాటజీలకు సమానమైన స్కోర్ (20 నుండి 39 వరకు)"""
            return np.clip(
                18.0 + (df_in['Day_C'].abs() * 3.2) + (df_in['VolX'].clip(upper=5.0) * 2.5) + bonus_pts,
                20, 39
            ).astype(int)

        # 🏦 Multi-Day Institutional Footprint Check (Zero Extra Load — Uses 1Y Data + Cached NSE Delivery %)
        _del_res_ai = fetch_nse_delivery_pct()
        _del_map_ai, _del_dt_ai = _del_res_ai if isinstance(_del_res_ai, tuple) else (_del_res_ai, "")
        _del_pfx_ai = f"Del({_del_dt_ai})" if _del_dt_ai else "Del"

        _ud_ai = pd.to_numeric(df_filtered['UD_Vol_Ratio'], errors='coerce').fillna(1.0) if 'UD_Vol_Ratio' in df_filtered.columns else pd.Series(1.0, index=df_filtered.index)
        _acc_ai = pd.to_numeric(df_filtered['Inst_Acc_Days'], errors='coerce').fillna(0).astype(int) if 'Inst_Acc_Days' in df_filtered.columns else pd.Series(0, index=df_filtered.index)
        _pp_ai = df_filtered['Pocket_Pivot'].fillna(False).astype(bool) if 'Pocket_Pivot' in df_filtered.columns else pd.Series(False, index=df_filtered.index)
        _rs20_ai = pd.to_numeric(df_filtered['RS_20D'], errors='coerce').fillna(0.0) if 'RS_20D' in df_filtered.columns else pd.Series(0.0, index=df_filtered.index)
        _del_ai = pd.to_numeric(df_filtered['T'].map(lambda s: float(_del_map_ai.get(str(s).strip().upper(), 0.0))), errors='coerce').fillna(0.0)

        _sma50_ok_b = (df_filtered['SMA50'] <= 0) | (df_filtered['P'] > df_filtered['SMA50'])
        _sma50_ok_s = (df_filtered['SMA50'] <= 0) | (df_filtered['P'] < df_filtered['SMA50'])
        _is_inst_bull = (_ud_ai >= 1.30) & (_rs20_ai > 0.0) & _sma50_ok_b & ((_acc_ai >= 2) | _pp_ai | (_del_ai >= 50.0))
        _is_inst_bear = (_ud_ai <= 0.78) & (_rs20_ai < -1.0) & _sma50_ok_s & ((_del_ai == 0.0) | (_del_ai >= 40.0))

        _inst_bull_syms = set(df_filtered.loc[_is_inst_bull, 'T'].astype(str))
        _inst_bear_syms = set(df_filtered.loc[_is_inst_bear, 'T'].astype(str))
        _inst_meta_map = {
            str(df_filtered.at[ix, 'T']): (float(_ud_ai.at[ix]), int(_acc_ai.at[ix]), bool(_pp_ai.at[ix]), float(_rs20_ai.at[ix]), float(_del_ai.at[ix]))
            for ix in df_filtered.index
        }
        all_dfs = []
        for strat in ai_strats_to_run:
            if strat == "All Day Trading Moves 🚀":
                continue

            # 1. 🧠 ORDER-FLOW SNIPER (5-Pillar Quant Score)
            if strat == ADAPTIVE_STRAT:
                for _side, _label in (('buy', 'BUY'), ('sell', 'SELL')):
                    _rows = sniper_cached_res.get(_side, [])
                    if not _rows:
                        continue
                    _m = {r['sym']: r for r in _rows}
                    _side_mask = base_buy if _side == 'buy' else base_sell
                    _sub = df_filtered[_side_mask & df_filtered['Fetch_T'].isin(list(_m.keys()))].copy()
                    if _sub.empty:
                        continue
                    _sub['AI_Prob'] = _sub['Fetch_T'].map(lambda s: int(_m[s]['score']))
                    _sub['S'] = _calc_unified_power_score(_sub, bonus_pts=3)
                    _sub = _sub.sort_values(by=['S', 'AI_Prob'], ascending=[False, False]).head(per_strat_cap)
                    _sub['Strategy_Icon'] = f"🎯 Sniper {_label}"
                    _sub['AlphaTag'] = _sub['Fetch_T'].map(lambda s: f"🎯{_m[s]['tag']} ({_m[s]['score']}%)")
                    all_dfs.append(_sub)

            # 1B. 🏦 INSTITUTIONAL-BACKED ONE-SIDE INTRADAY TREND
            elif strat == "🏦 Inst-Backed One-Side Trend":
                c_buy = base_buy & _is_inst_bull & (df_filtered['VolX'] >= 1.15) & (df_filtered['Day_C'] >= 0.80) & (df_filtered['Bull_P'] >= 60.0)
                c_sell = base_sell & _is_inst_bear & (df_filtered['VolX'] >= 1.15) & (df_filtered['Day_C'] <= -0.80) & (df_filtered['Bear_P'] >= 60.0)
                for _mask, _is_b_side in [(c_buy, True), (c_sell, False)]:
                    _sub = df_filtered[_mask].copy()
                    if not _sub.empty:
                        _sub['S'] = _calc_unified_power_score(_sub, bonus_pts=5)
                        _sub['AI_Prob'] = np.clip(66 + _sub['S'], 78, 99).astype(int)
                        if _is_b_side:
                            _sub['Strategy_Icon'] = _sub['T'].map(
                                lambda s: "🏦 PP-Trend BUY" if _inst_meta_map.get(str(s), (1, 0, False, 0, 0))[2] else "🏦 Inst-Trend BUY"
                            )
                        else:
                            _sub['Strategy_Icon'] = "🏦 Inst-Dump SELL"
                        def _fmt_inst_ai_tag(sym_v):
                            u_v, a_v, p_v, r_v, d_v = _inst_meta_map.get(str(sym_v), (1.0, 0, False, 0.0, 0.0))
                            t_p = [f"U/D:{u_v:.1f}x", f"RS20:{r_v:+.1f}%"]
                            if d_v > 0:
                                t_p.append(f"{_del_pfx_ai}:{d_v:.0f}%")
                            return " | ".join(t_p)
                        _sub['AlphaTag'] = _sub['T'].map(_fmt_inst_ai_tag)
                        all_dfs.append(_sub.sort_values(by='S', ascending=False).head(per_strat_cap))
            # 2. 📰 NEWS + VOL + PRICE CATALYST
            elif strat == NEWS_STRAT:
                _df_news, _ = run_news_vol_price_strategy(df_filtered, processed_charts, min_volx=1.1, min_move_pct=0.75)
                if not _df_news.empty:
                    all_dfs.append(_df_news)

            # 2B-OI. 🔥 NSE LIVE OI SPURTS (+8% LONG / SHORT BUILDUP)
            elif strat == OI_STRAT:
                _oi_map_ai = fetch_nse_oi_spurts()
                if _oi_map_ai:
                    _oi_pct_s = pd.to_numeric(
                        df_filtered['T'].map(lambda s: float((_oi_map_ai.get(str(s).upper().strip()) or {}).get('pct_oi', 0.0))),
                        errors='coerce'
                    ).fillna(0.0)
                    c_oi_buy = base_buy & (_oi_pct_s >= 8.0) & (df_filtered['VolX'] >= 1.1) & (df_filtered['Bull_P'] >= 55.0)
                    c_oi_sell = base_sell & (_oi_pct_s >= 8.0) & (df_filtered['VolX'] >= 1.1) & (df_filtered['Bear_P'] >= 55.0)
                    for _mask, _is_b_oi in [(c_oi_buy, True), (c_oi_sell, False)]:
                        _sub = df_filtered[_mask].copy()
                        if not _sub.empty:
                            _sub['_oi_p'] = _oi_pct_s.loc[_sub.index]
                            _sub['S'] = _calc_unified_power_score(_sub, bonus_pts=5)
                            _sub['AI_Prob'] = np.clip(68 + _sub['S'], 78, 99).astype(int)
                            _sub['Strategy_Icon'] = _sub['_oi_p'].map(
                                lambda v: f"🔥 OI-Long +{v:.0f}% BUY" if _is_b_oi else f"🩸 OI-Short +{v:.0f}% SELL"
                            )
                            _sub['AlphaTag'] = _sub['T'].map(
                                lambda s: f"OI:{(_oi_map_ai.get(str(s).upper().strip()) or {}).get('pct_oi', 0.0):+.1f}% ({(_oi_map_ai.get(str(s).upper().strip()) or {}).get('chg_oi', 0):+,})"
                            )
                            all_dfs.append(_sub.sort_values(by=['_oi_p', 'S'], ascending=[False, False]).head(per_strat_cap).drop(columns=['_oi_p'], errors='ignore'))

            # 2C. 🔬 CVD FLIP REVERSAL (STRICT VWAP CONFIRMATION + CUMULATIVE VOLUME & PRICE RANKING)
            elif strat == "🔬 CVD Flip Reversal (Before VWAP)":
                cvd_buy_rows, cvd_sell_rows = [], []
                for idx_c, r_c in df_filtered.iterrows():
                    ft_c = r_c['Fetch_T']
                    ltp_now = float(r_c['P'])
                    day_c_now = float(r_c.get('Day_C', 0.0))
                    vol_x_now = float(r_c.get('VolX', 1.0))

                    if abs(day_c_now) < 0.70 or vol_x_now < 1.05:
                        continue

                    df_h5 = processed_charts.get(ft_c, pd.DataFrame())
                    if df_h5 is None or df_h5.empty or len(df_h5) < 6 or 'VWAP' not in df_h5.columns:
                        continue
                    _sess_c = (df_h5.index.to_series().diff() > pd.Timedelta(minutes=120)).cumsum()
                    td_c = df_h5[_sess_c == _sess_c.iloc[-1]].copy()
                    if len(td_c) < 4:
                        continue

                    bull_flips_c, bear_flips_c = _detect_5m_cvd_flips(td_c)
                    if not bull_flips_c and not bear_flips_c:
                        continue

                    c_last = float(td_c['Close'].iloc[-1])
                    vw_last = float(td_c['VWAP'].iloc[-1])
                    ema10_last = float(td_c['EMA_10'].iloc[-1]) if 'EMA_10' in td_c.columns else vw_last

                    run_cvd = 0.0
                    tot_wave_vol = 0.0
                    prev_st = None
                    for _, br in td_c.iterrows():
                        o_b, h_b, l_b, c_b = float(br['Open']), float(br['High']), float(br['Low']), float(br['Close'])
                        v_b = float(br.get('Volume', 0) or 0)
                        vw_b = float(br.get('VWAP', c_b) or c_b)
                        st_now = bool(c_b >= vw_b)
                        if prev_st != st_now:
                            run_cvd = 0.0
                            tot_wave_vol = 0.0
                            prev_st = st_now
                        rng_b = max(h_b - l_b, 0.001)
                        body_b = (c_b - o_b) / rng_b
                        wick_b = ((c_b - l_b) - (h_b - c_b)) / rng_b
                        clv_b = max(0.05, min(0.95, 0.50 + 0.50 * (0.60 * body_b + 0.40 * wick_b)))
                        b_vol = round(v_b * clv_b)
                        s_vol = round(v_b - b_vol)
                        run_cvd += (b_vol - s_vol)
                        tot_wave_vol += v_b

                    cvd_k = round(run_cvd / 1000.0, 1)
                    cvd_dom_pct = (abs(run_cvd) / max(tot_wave_vol, 1.0)) * 100.0

                    # చివరి 3 క్యాండిల్స్‌లో CVD ఎంత మల్టిపుల్ (2x, 3x...) అయ్యిందో లెక్కించడం
                    prev_cvd_base = max(abs(run_cvd - float((td_c['Volume'].iloc[-2:].sum()) * 0.35)), 1.0)
                    cvd_mult = round(abs(run_cvd) / prev_cvd_base, 1) if len(td_c) >= 4 else 1.0
                    is_mult_surge = cvd_mult >= 1.8

                    power_rank = (abs(day_c_now) * 4.5) + (min(vol_x_now, 5.0) * 3.0) + (cvd_dom_pct * 0.35) + (3.0 if is_mult_surge else 0.0)
                    dyn_score = int(np.clip(18.0 + (abs(day_c_now) * 3.2) + (min(vol_x_now, 5.0) * 2.5) + (cvd_dom_pct * 0.08) + (2.0 if is_mult_surge else 0.0), 20, 39))
                    dyn_prob = int(np.clip(68 + dyn_score * 0.75, 76, 99))

                    # 🟢 BUY: LTP & 5m Close > VWAP & EMA10 + (Bullish CVD Flip OR Same-Direction CVD Surge)
                    if (ltp_now > vw_last) and (c_last > vw_last) and (ltp_now >= ema10_last) and (run_cvd > 0) and (day_c_now >= 0.70) and bull_flips_c:
                        last_bf = bull_flips_c[-1]
                        flip_tm = pd.Timestamp(td_c.index[last_bf]).strftime("%I:%M %p")
                        rc_copy = r_c.copy()
                        rc_copy['Strategy_Icon'] = f"🚀 CVD-{cvd_mult:.1f}x BUY" if is_mult_surge else "▲ CVD-Flip BUY"
                        rc_copy['AlphaTag'] = f"▲CVD:{cvd_k:+.1f}K ({cvd_mult:.1f}x Surge | {cvd_dom_pct:.0f}% Dom) @{flip_tm}"
                        rc_copy['S'] = dyn_score
                        rc_copy['AI_Prob'] = dyn_prob
                        rc_copy['_cvd_pwr'] = power_rank
                        cvd_buy_rows.append(rc_copy)

                    # 🔴 SELL: LTP & 5m Close < VWAP & EMA10 + (Bearish CVD Flip OR Same-Direction CVD Surge)
                    elif (ltp_now < vw_last) and (c_last < vw_last) and (ltp_now <= ema10_last) and (run_cvd < 0) and (day_c_now <= -0.70) and bear_flips_c:
                        last_sf = bear_flips_c[-1]
                        flip_tm = pd.Timestamp(td_c.index[last_sf]).strftime("%I:%M %p")
                        rc_copy = r_c.copy()
                        rc_copy['Strategy_Icon'] = f"🩸 CVD-{cvd_mult:.1f}x SELL" if is_mult_surge else "🔻 CVD-Flip SELL"
                        rc_copy['AlphaTag'] = f"🔻CVD:{cvd_k:.1f}K ({cvd_mult:.1f}x Surge | {cvd_dom_pct:.0f}% Dom) @{flip_tm}"
                        rc_copy['S'] = dyn_score
                        rc_copy['AI_Prob'] = dyn_prob
                        rc_copy['_cvd_pwr'] = power_rank
                        cvd_sell_rows.append(rc_copy)

                if cvd_buy_rows:
                    df_cb = pd.DataFrame(cvd_buy_rows).sort_values(by='_cvd_pwr', ascending=False).head(per_strat_cap).drop(columns=['_cvd_pwr'], errors='ignore')
                    all_dfs.append(df_cb)
                if cvd_sell_rows:
                    df_cs = pd.DataFrame(cvd_sell_rows).sort_values(by='_cvd_pwr', ascending=False).head(per_strat_cap).drop(columns=['_cvd_pwr'], errors='ignore')
                    all_dfs.append(df_cs)

            # 3. 🔥 FIRST HOUR VOL BREAKOUT (ORB + VWAP)
            elif strat == "🔥 First Hour Vol Breakout (ORB+VWAP)":
                orb_vol = df_filtered['VolX'] >= 1.15
                c_buy = base_buy & (df_filtered['Day_C'] >= 1.0) & orb_vol & (df_filtered['P'] > df_filtered['O']) & ((df_filtered['O'] - df_filtered['L']) <= (df_filtered['P'] * 0.006))
                c_sell = base_sell & (df_filtered['Day_C'] <= -1.0) & orb_vol & (df_filtered['P'] < df_filtered['O']) & ((df_filtered['H'] - df_filtered['O']) <= (df_filtered['P'] * 0.006))
                for _mask, _lbl in [(c_buy, "🚀 1-Hr BO BUY"), (c_sell, "🩸 1-Hr BO SELL")]:
                    _sub = df_filtered[_mask].copy()
                    if not _sub.empty:
                        _sub['S'] = _calc_unified_power_score(_sub, bonus_pts=3)
                        _sub['AI_Prob'] = np.clip(65 + _sub['S'], 75, 98).astype(int)
                        _sub['Strategy_Icon'] = _lbl
                        all_dfs.append(_sub.sort_values(by='S', ascending=False).head(per_strat_cap))

            # 4. 💥 INSIDE BAR VOL BREAKOUT (NR7)
            elif strat == "💥 Inside Bar Vol Breakout (NR7)":
                ib_vol = df_filtered['VolX'] >= 1.1
                prev_range_pct = (df_filtered['Prev_H'] - df_filtered['Prev_L']) / (df_filtered['Prev_L'] + 0.001)
                ib_narrow_prev = (prev_range_pct <= 0.025) | (df_filtered['Narrow_CPR'] == True)
                c_buy = base_buy & ib_vol & ib_narrow_prev & (df_filtered['P'] > df_filtered['O']) & ((df_filtered['P'] > df_filtered['Prev_H']) | (df_filtered['Day_C'] >= 0.85))
                c_sell = base_sell & ib_vol & ib_narrow_prev & (df_filtered['P'] < df_filtered['O']) & ((df_filtered['P'] < df_filtered['Prev_L']) | (df_filtered['Day_C'] <= -0.85))
                for _mask, _lbl in [(c_buy, "💥 NR7 BO BUY"), (c_sell, "🩸 NR7 BO SELL")]:
                    _sub = df_filtered[_mask].copy()
                    if not _sub.empty:
                        _sub['S'] = _calc_unified_power_score(_sub, bonus_pts=3)
                        _sub['AI_Prob'] = np.clip(65 + _sub['S'], 75, 97).astype(int)
                        _sub['Strategy_Icon'] = _lbl
                        all_dfs.append(_sub.sort_values(by='S', ascending=False).head(per_strat_cap))

            # 5. 🧲 INTRADAY DIP & SUPPORT BOUNCE
            elif strat == "🧲 Intraday Dip & Support Bounce":
                day_pb = ((df_filtered['H'] - df_filtered['P']) / (df_filtered['H'] + 0.001)) * 100.0
                dip_ok = (day_pb >= 0.6) & (day_pb <= 3.5)
                near_vwap_b = (df_filtered['P'] >= df_filtered['VWAP']) & (df_filtered['L'] <= df_filtered['VWAP'] * 1.005)
                near_ema_b = (df_filtered['P'] >= intra_ema) & (df_filtered['L'] <= intra_ema * 1.005)
                c_buy = base_buy & dip_ok & (near_vwap_b | near_ema_b) & (df_filtered['VolX'] >= 1.05)

                day_rl = ((df_filtered['P'] - df_filtered['L']) / (df_filtered['L'] + 0.001)) * 100.0
                rally_ok = (day_rl >= 0.6) & (day_rl <= 3.5)
                near_vwap_s = (df_filtered['P'] <= df_filtered['VWAP']) & (df_filtered['H'] >= df_filtered['VWAP'] * 0.995)
                near_ema_s = (df_filtered['P'] <= intra_ema) & (df_filtered['H'] >= intra_ema * 0.995)
                c_sell = base_sell & rally_ok & (near_vwap_s | near_ema_s) & (df_filtered['VolX'] >= 1.05)

                for _mask, _lbl in [(c_buy, "🧲 Dip Bounce BUY"), (c_sell, "🩸 Dip Reject SELL")]:
                    _sub = df_filtered[_mask].copy()
                    if not _sub.empty:
                        _sub['S'] = _calc_unified_power_score(_sub, bonus_pts=2)
                        _sub['AI_Prob'] = np.clip(66 + _sub['S'], 75, 97).astype(int)
                        _sub['Strategy_Icon'] = _lbl
                        all_dfs.append(_sub.sort_values(by='S', ascending=False).head(per_strat_cap))

            # 6. ⚡ SUDDEN VWAP CROSS (LAST 30 MINS / 6 CANDLES)
            elif strat == "⚡ Sudden VWAP Cross (Any Time)":
                buy_mask = pd.Series(False, index=df_filtered.index)
                sell_mask = pd.Series(False, index=df_filtered.index)
                for idx, r in df_filtered[df_filtered['VolX'] >= 1.1].iterrows():
                    df_hist = processed_charts.get(r['Fetch_T'], pd.DataFrame())
                    if not df_hist.empty and len(df_hist) >= 6 and 'VWAP' in df_hist.columns:
                        rec_6 = df_hist.tail(6)
                        c_now, vw_now = float(rec_6['Close'].iloc[-1]), float(rec_6['VWAP'].iloc[-1])
                        if (c_now > vw_now) and (rec_6['Low'].iloc[:-1] <= rec_6['VWAP'].iloc[:-1]).any():
                            buy_mask.loc[idx] = True
                        elif (c_now < vw_now) and (rec_6['High'].iloc[:-1] >= rec_6['VWAP'].iloc[:-1]).any():
                            sell_mask.loc[idx] = True
                for _mask, _lbl in [(base_buy & buy_mask, "⚡ VWAP Cross BUY"), (base_sell & sell_mask, "🩸 VWAP Cross SELL")]:
                    _sub = df_filtered[_mask].copy()
                    if not _sub.empty:
                        _sub['S'] = _calc_unified_power_score(_sub, bonus_pts=2)
                        _sub['AI_Prob'] = np.clip(66 + _sub['S'], 75, 97).astype(int)
                        _sub['Strategy_Icon'] = _lbl
                        all_dfs.append(_sub.sort_values(by='S', ascending=False).head(per_strat_cap))

            # 7. 🚀 GAP & GO (OPEN = LOW / OPEN = HIGH)
            elif strat == "🚀 Gap & Go (Open = Low)":
                high_vol = df_filtered['VolX'] >= 1.15
                c_buy = base_buy & ((df_filtered['O'] - df_filtered['L']) <= (df_filtered['P'] * 0.003)) & high_vol & (df_filtered['Day_C'] >= 1.0)
                c_sell = base_sell & ((df_filtered['H'] - df_filtered['O']) <= (df_filtered['P'] * 0.003)) & high_vol & (df_filtered['Day_C'] <= -1.0)
                for _mask, _lbl in [(c_buy, "🚀 Gap&Go BUY"), (c_sell, "🩸 Gap&Go SELL")]:
                    _sub = df_filtered[_mask].copy()
                    if not _sub.empty:
                        _sub['S'] = _calc_unified_power_score(_sub, bonus_pts=4)
                        _sub['AI_Prob'] = np.clip(67 + _sub['S'], 76, 98).astype(int)
                        _sub['Strategy_Icon'] = _lbl
                        all_dfs.append(_sub.sort_values(by='S', ascending=False).head(per_strat_cap))

            # 8. 💥 PDH / PDL BREAKOUT
            elif strat == "💥 PDH / PDL Breakout":
                vol_confirm = df_filtered['VolX'] >= 1.15
                c_buy = base_buy & (df_filtered['P'] > df_filtered['Prev_H']) & vol_confirm
                c_sell = base_sell & (df_filtered['P'] < df_filtered['Prev_L']) & vol_confirm
                for _mask, _lbl in [(c_buy, "💥 PD Break BUY"), (c_sell, "🩸 PD Break SELL")]:
                    _sub = df_filtered[_mask].copy()
                    if not _sub.empty:
                        _sub['S'] = _calc_unified_power_score(_sub, bonus_pts=4)
                        _sub['AI_Prob'] = np.clip(66 + _sub['S'], 76, 98).astype(int)
                        _sub['Strategy_Icon'] = _lbl
                        all_dfs.append(_sub.sort_values(by='S', ascending=False).head(per_strat_cap))

            # 9. 🤖 ALL MOVES (Pure AI Probability >= 70%)
            elif strat == "All Moves":
                up_prob = (
                    np.where(df_filtered['P'] > df_filtered['VWAP'], 25, 0) +
                    np.where(df_filtered['VolX'] >= 1.2, 20, 0) +
                    np.where(df_filtered.get('Bull_P', 0) >= 75, 30, 0) +
                    np.where((df_filtered['O'] - df_filtered['L']).abs() < (df_filtered['P'] * 0.003), 25, 0)
                )
                dn_prob = (
                    np.where(df_filtered['P'] < df_filtered['VWAP'], 25, 0) +
                    np.where(df_filtered['VolX'] >= 1.2, 20, 0) +
                    np.where(df_filtered.get('Bear_P', 0) >= 75, 30, 0) +
                    np.where((df_filtered['O'] - df_filtered['H']).abs() < (df_filtered['P'] * 0.003), 25, 0)
                )
                _sub_b = df_filtered[(up_prob >= 70) & base_buy].copy()
                if not _sub_b.empty:
                    _sub_b['S'] = _calc_unified_power_score(_sub_b, bonus_pts=1)
                    _sub_b['AI_Prob'] = up_prob[(up_prob >= 70) & base_buy]
                    _sub_b['Strategy_Icon'] = "🚀 AI PREDICTS: UP"
                    all_dfs.append(_sub_b)
                _sub_s = df_filtered[(dn_prob >= 70) & base_sell].copy()
                if not _sub_s.empty:
                    _sub_s['S'] = _calc_unified_power_score(_sub_s, bonus_pts=1)
                    _sub_s['AI_Prob'] = dn_prob[(dn_prob >= 70) & base_sell]
                    _sub_s['Strategy_Icon'] = "🩸 AI PREDICTS: DOWN"
                    all_dfs.append(_sub_s)

        if all_dfs:
            _combined_ai = pd.concat(all_dfs, ignore_index=True)
            _combined_ai['_abs_dc'] = _combined_ai['Day_C'].abs()
            # ఒకే స్టాక్ 2 స్ట్రాటజీలలో వస్తే Institutional / Breakout బ్యాడ్జ్ కనిపించేలా ప్రయారిటీ
            _combined_ai['_strat_prio'] = np.where(
                _combined_ai['Strategy_Icon'].astype(str).str.contains('🏦|1-Hr|NR7|Gap&Go|PD Break|Dip|VWAP Cross|Domino|News', na=False),
                1, 0
            )
            df_filtered = (
                _combined_ai.sort_values(by=['S', '_strat_prio', '_abs_dc', 'VolX'], ascending=[False, False, False, False])
                .drop_duplicates(subset=['Fetch_T'], keep='first')
                .drop(columns=['_abs_dc', '_strat_prio'], errors='ignore')
            )
        else:
            df_filtered = pd.DataFrame(columns=df_filtered.columns)

        if not df_filtered.empty:
            is_sell_sig = df_filtered['Strategy_Icon'].astype(str).str.contains('🔴|🔻|SELL|DOWN|🩸', na=False)
            is_buy = ~is_sell_sig

            # 🏦 Institutional Boost (+4 Score & 🏦 Badge) on ANY matching Intraday Setup
            _boost_mask = (is_buy & df_filtered['T'].isin(_inst_bull_syms)) | (is_sell_sig & df_filtered['T'].isin(_inst_bear_syms))
            if _boost_mask.any():
                _not_tagged = _boost_mask & (~df_filtered['Strategy_Icon'].astype(str).str.contains('🏦', na=False))
                df_filtered.loc[_not_tagged, 'S'] = np.clip(df_filtered.loc[_not_tagged, 'S'] + 4, 20, 40).astype(int)
                if 'AI_Prob' in df_filtered.columns:
                    df_filtered.loc[_not_tagged, 'AI_Prob'] = np.clip(df_filtered.loc[_not_tagged, 'AI_Prob'] + 4, 70, 99).astype(int)
                df_filtered.loc[_not_tagged, 'Strategy_Icon'] = "🏦 " + df_filtered.loc[_not_tagged, 'Strategy_Icon'].astype(str)
                for _b_ix in df_filtered[_not_tagged].index:
                    _bsym = str(df_filtered.at[_b_ix, 'T'])
                    _u, _a, _p, _r20, _dl = _inst_meta_map.get(_bsym, (1.0, 0, False, 0.0, 0.0))
                    _add_t = f"🏦U/D:{_u:.1f}x" + (f" {_del_pfx_ai}:{_dl:.0f}%" if _dl > 0 else "")
                    _old_t = str(df_filtered.at[_b_ix, 'AlphaTag'] or "").strip()
                    df_filtered.at[_b_ix, 'AlphaTag'] = f"{_add_t} | {_old_t}" if _old_t else _add_t

            df_filtered['_abs_dc_f'] = df_filtered['Day_C'].abs()
            df_filtered = df_filtered.sort_values(by=['S', '_abs_dc_f', 'VolX'], ascending=[False, False, False]).drop(columns=['_abs_dc_f'], errors='ignore')

            is_sell_sig = df_filtered['Strategy_Icon'].astype(str).str.contains('🔴|🔻|SELL|DOWN|🩸', na=False)
            is_buy = ~is_sell_sig
            atr_val = df_filtered.get('ATR', df_filtered['P'] * 0.02)
            risk_amt = atr_val * 1.5
            df_filtered['SL'] = np.where(is_buy, (df_filtered['P'] - risk_amt).round(2), (df_filtered['P'] + risk_amt).round(2))
            df_filtered['T1'] = np.where(is_buy, (df_filtered['P'] + risk_amt).round(2), (df_filtered['P'] - risk_amt).round(2))
            df_filtered['T2'] = np.where(is_buy, (df_filtered['P'] + risk_amt * 2.0).round(2), (df_filtered['P'] - risk_amt * 2.0).round(2))

        if _is_ai_fno and is_market_open():
            if _now_ai_t < dt_time(10, 0):
                # 10:00 AM mundu AI Predictions (F&O) lo signals raavu
                df_filtered = pd.DataFrame(columns=df_filtered.columns)
            elif _now_ai_t <= dt_time(14, 0):
                # 10:00 AM - 2:00 PM madhya qualify ayina stocks save cheyadam
                if not df_filtered.empty:
                    _ai_10_2_set.update(df_filtered['Fetch_T'].tolist())
            else:
                # 2:00 PM taruvata kotha stocks add avvavu; 10 AM - 2 PM lo vachinavi matrame live tracking lo untayi
                if not df_filtered.empty:
                    df_filtered = df_filtered[df_filtered['Fetch_T'].isin(_ai_10_2_set)].copy()

    elif watchlist_mode in ["Swing Trading 📈", "Legendary Strategy 🏆"]:
        has_history = (df_filtered['SMA200'] > 0) & (df_filtered['SMA150'] > 0)
        min_c1 = (df_filtered['P'] > df_filtered['SMA150']) & (df_filtered['P'] > df_filtered['SMA200'])
        min_c2 = (df_filtered['SMA50'] > df_filtered['SMA150']) & (df_filtered['SMA150'] > df_filtered['SMA200'])
        min_c3 = df_filtered['SMA200'] > df_filtered['SMA200_20D']
        min_c4 = df_filtered['P'] > df_filtered['SMA50']
        min_c5 = (df_filtered['P'] >= df_filtered['Low52W'] * 1.30) & (df_filtered['P'] >= df_filtered['High52W'] * 0.75)
        vcp_base_cond = has_history & min_c1 & min_c2 & min_c3 & min_c4 & min_c5

        strats_to_run = move_type_filter if isinstance(move_type_filter, list) else [move_type_filter]
        if "All Swing Trading Moves 📈" in strats_to_run or "All Swing Stocks" in strats_to_run:
            strats_to_run = [
                "🏦 Institutional Accumulation (FII/DII Footprint)",
                "📈 Minervini Trend Template (VCP)", "📉 Strict VCP (Price & Vol Contraction)",
                "🧲 The 20-EMA Holy Grail Pullback", "📉 RSI(2) Mean Reversion (Larry Connors)",
                "📦 Nicolas Darvas (Box Breakout)", "📦 Nicolas Darvas Modified",
                "📈 Stan Weinstein (Stage 2 Uptrend)", "💥 Dan Zanger (Volume Explosion)",
                "👑 King Strategy (SMA Bounce)"
            ]

        dfs_to_concat = []
        for strat in strats_to_run:
            if strat in ["📈 Minervini Trend Template (VCP)", "🔥 Minervini MidCap 150", "🚀 Minervini SmallCap 250"]:
                sub_df = df_filtered[vcp_base_cond].copy()
                if not sub_df.empty:
                    # 🏆 Minervini Author Score: Nearness to 52W High + Tightness + Volume
                    near_52h_pts = np.clip((25.0 - sub_df['Pullback_52W']) * 0.6, 2, 12)
                    vcp_bonus = np.where(sub_df['VCP_Contract'], 5, 0) + np.where(sub_df['VCP_Vol_Dry'], 4, 0)
                    sub_df['S'] = (10 + near_52h_pts + vcp_bonus).astype(int)
                    sub_df['Strategy_Icon'] = "🟢 M-VCP"
                    dfs_to_concat.append(sub_df)

            elif strat == "📉 Strict VCP (Price & Vol Contraction)":
                strict_c = vcp_base_cond & (df_filtered['VCP_Contract'] == True) & (df_filtered['VCP_Vol_Dry'] == True)
                sub_df = df_filtered[strict_c].copy()
                if not sub_df.empty:
                    # 🏆 Strict VCP Author Score: Rewards tighter contraction & proximity to pivot
                    box_tight_pts = np.clip((15.0 - ((sub_df['Box_Top20'] - sub_df['Box_Bot20']) / (sub_df['Box_Bot20'] + 0.01) * 100)) * 1.2, 2, 12)
                    sub_df['S'] = (15 + box_tight_pts).astype(int)
                    sub_df['Strategy_Icon'] = "🟢 Strict VCP"
                    dfs_to_concat.append(sub_df)

            elif strat == "🧲 The 20-EMA Holy Grail Pullback":
                hg_c = has_history & (df_filtered['P'] > df_filtered['SMA50']) & (df_filtered['SMA50'] > df_filtered['SMA150']) & (df_filtered['L'] <= df_filtered['EMA20'] * 1.015) & (df_filtered['P'] >= df_filtered['EMA20'] * 0.995) & (df_filtered['Day_C'] > 0)
                sub_df = df_filtered[hg_c].copy()
                if not sub_df.empty:
                    # 🏆 Holy Grail Author Score: Closer to 20-EMA + stronger bounce
                    ema_prox_pts = np.clip(10 - ((sub_df['P'] - sub_df['EMA20']).abs() / sub_df['EMA20'] * 300), 2, 10)
                    sub_df['S'] = (12 + ema_prox_pts + np.clip(sub_df['VolX'] * 2, 0, 6)).astype(int)
                    sub_df['Strategy_Icon'] = "🟢 Holy Grail"
                    dfs_to_concat.append(sub_df)

            elif strat == "📉 RSI(2) Mean Reversion (Larry Connors)":
                lc_c = has_history & (df_filtered['P'] > df_filtered['SMA200']) & (df_filtered['P'] < df_filtered['SMA20']) & ((df_filtered['RSI2'] <= 10.0) | ((df_filtered['RSI2'] <= 25.0) & (df_filtered['P'] > df_filtered['O'])))
                sub_df = df_filtered[lc_c].copy()
                if not sub_df.empty:
                    # 🏆 Larry Connors Author Score: Lower RSI(2) = Higher Mean-Reversion Edge!
                    rsi_edge_pts = np.clip((30.0 - sub_df['RSI2']) * 0.6, 2, 16)
                    sub_df['S'] = (10 + rsi_edge_pts).astype(int)
                    sub_df['Strategy_Icon'] = "🟢 RSI(2) Reversal"
                    dfs_to_concat.append(sub_df)

            elif strat in ["📦 Nicolas Darvas (Box Breakout)", "📦 Nicolas Darvas Modified"]:
                box_w = ((df_filtered['Box_Top20'] - df_filtered['Box_Bot20']) / (df_filtered['Box_Bot20'] + 0.001)) <= 0.22
                d_trend = has_history & min_c1 & min_c2 & min_c3 & (df_filtered['P'] >= df_filtered['High52W'] * 0.85) & box_w
                if "Modified" in strat:
                    d_bo = (df_filtered['P'] >= df_filtered['Box_Top20'] * 0.975) & (df_filtered['P'] <= df_filtered['Box_Top20'] * 1.01)
                    icon_lbl = "🟢 Darvas Anticipation"
                else:
                    d_bo = (df_filtered['P'] >= df_filtered['Box_Top20'] * 0.998) & (df_filtered['VolX'] >= 1.2)
                    icon_lbl = "🟢 Darvas Breakout"
                sub_df = df_filtered[d_trend & d_bo].copy()
                if not sub_df.empty:
                    # 🏆 Darvas Author Score: Box tightness + Volume power
                    sub_df['S'] = (14 + np.clip(sub_df['VolX'] * 3, 1, 12)).astype(int)
                    sub_df['Strategy_Icon'] = icon_lbl
                    dfs_to_concat.append(sub_df)

            elif strat == "📈 Stan Weinstein (Stage 2 Uptrend)":
                w_c = has_history & (df_filtered['P'] > df_filtered['SMA150']) & (df_filtered['SMA50'] > df_filtered['SMA150']) & (df_filtered['SMA150'] > df_filtered['SMA150_20D']) & (df_filtered['P'] <= df_filtered['SMA150'] * 1.20) & (df_filtered['P'] >= df_filtered['High52W'] * 0.75)
                sub_df = df_filtered[w_c].copy()
                if not sub_df.empty:
                    # 🏆 Weinstein Stage 2 Score: Freshness of breakout above rising 30-wk (150d) MA
                    slope_pts = np.clip(((sub_df['SMA150'] - sub_df['SMA150_20D']) / (sub_df['SMA150_20D'] + 0.01)) * 200, 2, 10)
                    sub_df['S'] = (12 + slope_pts + np.clip(sub_df['VolX'] * 2, 0, 6)).astype(int)
                    sub_df['Strategy_Icon'] = "🟢 Stage 2"
                    dfs_to_concat.append(sub_df)

            elif strat == "💥 Dan Zanger (Volume Explosion)":
                bar_r = df_filtered['H'] - df_filtered['L']
                close_pos = (df_filtered['P'] - df_filtered['L']) / (bar_r + 0.001)
                z_c = has_history & (df_filtered['VolX'] >= 1.8) & min_c1 & min_c2 & (df_filtered['P'] >= df_filtered['High52W'] * 0.80) & (close_pos >= 0.70) & (df_filtered['P'] >= df_filtered['Box_Top20'] * 0.99)
                sub_df = df_filtered[z_c].copy()
                if not sub_df.empty:
                    # 🏆 Dan Zanger Author Score: RVOL Explosion weight
                    sub_df['S'] = (15 + np.clip(sub_df['VolX'] * 4, 4, 15)).astype(int)
                    sub_df['Strategy_Icon'] = "🟢 Zanger Explosion"
                    dfs_to_concat.append(sub_df)

            elif strat == "👑 King Strategy (SMA Bounce)":
                k_trend = has_history & min_c2
                t_50 = (df_filtered['L'] <= df_filtered['SMA50'] * 1.02) & (df_filtered['P'] >= df_filtered['SMA50'] * 0.99)
                t_150 = (df_filtered['L'] <= df_filtered['SMA150'] * 1.02) & (df_filtered['P'] >= df_filtered['SMA150'] * 0.99)
                sub_df = df_filtered[k_trend & (t_50 | t_150) & (df_filtered['Day_C'] > 0)].copy()
                if not sub_df.empty:
                    sub_df['S'] = (14 + np.clip(sub_df['Day_C'] * 2 + sub_df['VolX'] * 2, 2, 12)).astype(int)
                    sub_df['Strategy_Icon'] = "🟢 King SMA Bounce"
                    dfs_to_concat.append(sub_df)

            elif strat == "🎯 52WH Pullback & 52WL Breakdown (Top 32)":
                b_52 = df_filtered[has_history & (df_filtered['P'] > df_filtered['SMA200']) & (df_filtered['Pullback_52W'] <= 15.0)].copy()
                if not b_52.empty:
                    b_52['Strategy_Icon'] = "🟢 52WH Pullback"
                    b_52['S'] = (15 + np.clip(15.0 - b_52['Pullback_52W'], 1, 15)).astype(int)
                    dfs_to_concat.append(b_52.sort_values(by='S', ascending=False).head(32))
                dist_52l = ((df_filtered['P'] - df_filtered['Low52W']) / (df_filtered['Low52W'] + 0.01)) * 100
                s_52 = df_filtered[has_history & (df_filtered['P'] < df_filtered['SMA200']) & (dist_52l <= 15.0)].copy()
                if not s_52.empty:
                    s_52['Strategy_Icon'] = "🔴 52WL Breakdown"
                    s_52['S'] = (15 + np.clip(15.0 - dist_52l, 1, 15)).astype(int)
                    dfs_to_concat.append(s_52.sort_values(by='S', ascending=False).head(32))

            elif strat == "⏳ Anticipation SMA Base (20/50/150/200)":
                b_cond = has_history & (df_filtered['SMA150'] > df_filtered['SMA200'])
                for sma_col, lbl in [('SMA20', '🟢 20-SMA Base'), ('SMA50', '🟢 50-SMA Base'), ('SMA150', '🟢 150-SMA Base'), ('SMA200', '🟢 200-SMA Base')]:
                    near_m = (df_filtered[sma_col] > 0) & (df_filtered['P'] >= df_filtered[sma_col] * 0.975) & (df_filtered['P'] <= df_filtered[sma_col] * 1.025)
                    sub_df = df_filtered[b_cond & near_m].copy()
                    if not sub_df.empty:
                        prox_pts = np.clip(10 - ((sub_df['P'] - sub_df[sma_col]).abs() / sub_df[sma_col] * 400), 1, 10)
                        sub_df['S'] = (12 + prox_pts).astype(int)
                        sub_df['Strategy_Icon'] = lbl
                        dfs_to_concat.append(sub_df.sort_values(by='S', ascending=False).head(8))

            elif strat == "🏦 Institutional Accumulation (FII/DII Footprint)":
                deliv_res = fetch_nse_delivery_pct()
                if isinstance(deliv_res, tuple):
                    deliv_map, deliv_dt_lbl = deliv_res
                else:
                    deliv_map, deliv_dt_lbl = deliv_res, ""
                has_deliv_feed = len(deliv_map) > 50
                _del_pfx = f"Del({deliv_dt_lbl})" if deliv_dt_lbl else "Del"

                ud_s = pd.to_numeric(df_filtered['UD_Vol_Ratio'], errors='coerce').fillna(1.0) if 'UD_Vol_Ratio' in df_filtered.columns else pd.Series(1.0, index=df_filtered.index)
                acc_s = pd.to_numeric(df_filtered['Inst_Acc_Days'], errors='coerce').fillna(0).astype(int) if 'Inst_Acc_Days' in df_filtered.columns else pd.Series(0, index=df_filtered.index)
                pp_s = df_filtered['Pocket_Pivot'].fillna(False).astype(bool) if 'Pocket_Pivot' in df_filtered.columns else pd.Series(False, index=df_filtered.index)
                rs20_s = pd.to_numeric(df_filtered['RS_20D'], errors='coerce').fillna(0.0) if 'RS_20D' in df_filtered.columns else pd.Series(0.0, index=df_filtered.index)
                rs60_s = pd.to_numeric(df_filtered['RS_60D'], errors='coerce').fillna(0.0) if 'RS_60D' in df_filtered.columns else pd.Series(0.0, index=df_filtered.index)
                deliv_s = df_filtered['T'].map(lambda s: float(deliv_map.get(str(s).strip().upper(), 0.0))).astype(float)

                inst_trend = has_history & (df_filtered['P'] > df_filtered['SMA50']) & (df_filtered['P'] > df_filtered['SMA200']) & (df_filtered['SMA50'] >= df_filtered['SMA150'] * 0.98) & (df_filtered['Pullback_52W'] <= 22.0)
                inst_rs = (rs20_s > 0.0) & (rs60_s > -2.0)
                inst_flow = (ud_s >= 1.30) & ((acc_s >= 2) | pp_s | (deliv_s >= 55.0))
                if has_deliv_feed:
                    inst_flow = inst_flow & ((deliv_s == 0.0) | (deliv_s >= 35.0) | (acc_s >= 3) | pp_s)

                sub_df = df_filtered[inst_trend & inst_rs & inst_flow].copy()
                if not sub_df.empty:
                    sub_df['_ud'] = ud_s.loc[sub_df.index]
                    sub_df['_acc'] = acc_s.loc[sub_df.index]
                    sub_df['_pp'] = pp_s.loc[sub_df.index]
                    sub_df['_rs20'] = rs20_s.loc[sub_df.index]
                    sub_df['_del'] = deliv_s.loc[sub_df.index]

                    ud_pts = np.clip((sub_df['_ud'] - 1.0) * 5.0, 1, 8)
                    acc_pts = np.clip(sub_df['_acc'] * 2.0, 0, 6)
                    pp_pts = np.where(sub_df['_pp'], 4, 0)
                    rs_pts = np.clip(sub_df['_rs20'] * 0.5, 0, 5)
                    del_pts = np.where(sub_df['_del'] >= 65.0, 6, np.where(sub_df['_del'] >= 50.0, 4, 0))
                    sub_df['S'] = np.clip(12 + ud_pts + acc_pts + pp_pts + rs_pts + del_pts, 15, 39).astype(int)

                    def _mk_inst_icon(r):
                        d_s = f" {_del_pfx}:{r['_del']:.0f}%" if r['_del'] > 0 else ""
                        return f"🏦 Pocket-Pivot{d_s}" if r['_pp'] else f"🏦 Inst-Acc{d_s}"

                    def _mk_inst_tag(r):
                        return f"U/D:{r['_ud']:.1f}x | Acc:{int(r['_acc'])}d | RS20:{r['_rs20']:+.1f}%"

                    sub_df['Strategy_Icon'] = sub_df.apply(_mk_inst_icon, axis=1)
                    sub_df['AlphaTag'] = sub_df.apply(_mk_inst_tag, axis=1)
                    sub_df = sub_df.drop(columns=['_ud', '_acc', '_pp', '_rs20', '_del'], errors='ignore')
                    dfs_to_concat.append(sub_df.sort_values(by='S', ascending=False).head(24))
        if dfs_to_concat:
            df_filtered = pd.concat(dfs_to_concat).drop_duplicates(subset=['Fetch_T'], keep='first')
        else:
            df_filtered = pd.DataFrame(columns=df_filtered.columns)

    # 🔥 UNIFIED SORTING: Watchlist Table & Charts 100% Same Order
    _mkt_side = "BUY"
    if not df_filtered.empty:
        df_filtered = df_filtered.copy()
        df_filtered['Chg_Pts'] = np.where(
            df_filtered['O'] > 0,
            df_filtered['P'] - df_filtered['O'],
            df_filtered['P'] * df_filtered['Day_C'] / 100.0
        )
        df_filtered['Intra_DH_PB'] = np.where(df_filtered['H'] > 0, ((df_filtered['H'] - df_filtered['P']) / df_filtered['H']) * 100, 0.0)
        df_filtered['Intra_DL_Bounce'] = np.where(df_filtered['L'] > 0, ((df_filtered['P'] - df_filtered['L']) / df_filtered['L']) * 100, 0.0)

        scol = st.session_state.wl_sort_col
        sasc = st.session_state.wl_sort_asc
        _tie_cols = ['S', 'AI_Prob', 'VolX', sort_key] if 'AI_Prob' in df_filtered.columns else ['S', 'VolX', sort_key]
        _tie_desc = [False] * len(_tie_cols)
        _tie_asc = [True, True, False, True] if 'AI_Prob' in df_filtered.columns else [True, False, True]

        if scol == "Symbol":
            df_sorted_base = df_filtered.sort_values(by='T', ascending=sasc)
        elif scol == "Last":
            df_sorted_base = df_filtered.sort_values(by='P', ascending=sasc)
        elif scol == "Chg":
            df_sorted_base = df_filtered.sort_values(by='Chg_Pts', ascending=sasc)
        elif scol == "Chg%":
            df_sorted_base = df_filtered.sort_values(by=sort_key, ascending=sasc)
        else:
            if sort_mode == "Intraday Pullback Max 📉 (DH / DL)":
                is_sell_m = df_filtered['Day_C'] < 0
                df_sorted_base = pd.concat([
                    df_filtered[~is_sell_m].sort_values(by=['Intra_DH_PB', 'S'], ascending=[False, False]),
                    df_filtered[is_sell_m].sort_values(by=['Intra_DL_Bounce', 'S'], ascending=[False, False])
                ])
            elif sort_mode == "52W Pullback Max 📉 (Deep Discount)":
                df_sorted_base = df_filtered.sort_values(by=['Pullback_52W', 'S'], ascending=[False, False])
            elif sort_mode in ("% Change: High to Low 🟢", "% Change Up 🟢"):
                df_sorted_base = df_filtered.sort_values(by=sort_key, ascending=False)
            elif sort_mode in ("% Change: Low to High 🔴", "% Change Down 🔴"):
                df_sorted_base = df_filtered.sort_values(by=sort_key, ascending=True)
            elif sort_mode == "Score: Low to High ⬆️":
                df_sorted_base = df_filtered.sort_values(by=_tie_cols, ascending=_tie_asc)
            else:
                # Default for ALL Strategies: Strictly HIGH SCORE to LOW SCORE (35 -> 13)
                df_sorted_base = df_filtered.sort_values(by=_tie_cols, ascending=_tie_desc)

        if "AI Predictions" in watchlist_mode or watchlist_mode in ["Swing Trading 📈", "Legendary Strategy 🏆", "Day Trading Stocks 🚀"]:
            _sell_mask = df_sorted_base['Strategy_Icon'].astype(str).str.contains('🔴|SELL|DOWN|Stage 4|🩸|52WL', na=False)
        else:
            _sell_mask = df_sorted_base[sort_key] < 0

        # 🔥 LIVE పక్కన ఉన్న BUY / SELL సిగ్నల్ గుర్తించడం
        _univ_set = set(NIFTY_50).union(set(FNO_STOCKS))
        _df_m_chk = df_live[(~df_live['Is_Index']) & (~df_live['Is_Sector']) & (~df_live['Is_Commodity']) & (df_live['T'].isin(_univ_set))].drop_duplicates(subset=['T'], keep='first')
        _tot_m = len(_df_m_chk)
        _mkt_side = "BUY"
        if _tot_m > 0:
            _abv_vw = int((_df_m_chk['P'] > _df_m_chk['VWAP']).sum())
            _blw_vw = int((_df_m_chk['P'] < _df_m_chk['VWAP']).sum())
            if _blw_vw > _abv_vw:
                _mkt_side = "SELL"

        if scol is not None:
            df_stocks_display = df_sorted_base.reset_index(drop=True)
        else:
            # SELL సిగ్నల్ ఉంటే SELL స్టాక్స్ పైన + BUY స్టాక్స్ కింద; BUY సిగ్నల్ ఉంటే BUY పైన + SELL కింద
            if _mkt_side == "SELL":
                df_stocks_display = pd.concat([df_sorted_base[_sell_mask], df_sorted_base[~_sell_mask]], ignore_index=True)
            else:
                df_stocks_display = pd.concat([df_sorted_base[~_sell_mask], df_sorted_base[_sell_mask]], ignore_index=True)

        if search_stock != "-- None --" and search_stock in df_stocks_display['T'].values:
            _srch_row = df_stocks_display[df_stocks_display['T'] == search_stock]
            _rest_rows = df_stocks_display[df_stocks_display['T'] != search_stock]
            df_stocks_display = pd.concat([_srch_row, _rest_rows], ignore_index=True)
    else:
        df_stocks_display = df_filtered.copy()
        # 🔥 1) Filter out stale/old-date stocks (like old ICICIPRULI) & 2) Attach News Headlines for Mini-Chart Hover
    if not df_stocks_display.empty and watchlist_mode != "My Portfolio 💼" and chart_timeframe == "Intraday (5m)" and "^NSEI" in processed_charts and not processed_charts["^NSEI"].empty:
        _mkt_latest_dt = processed_charts["^NSEI"].index.date[-1]
        _valid_today_fts = [
            ft for ft in df_stocks_display['Fetch_T']
            if (ft in processed_charts and not processed_charts[ft].empty and processed_charts[ft].index.date[-1] == _mkt_latest_dt)
        ]
        if _valid_today_fts:
            df_stocks_display = df_stocks_display[df_stocks_display['Fetch_T'].isin(_valid_today_fts)].reset_index(drop=True)

    
    # ---------------------------------------------------------
    # 👉 POPULATE RIGHT 20% WATCHLIST (EXCEL HTML TABLE) & INSPECTOR
    # ---------------------------------------------------------
    with side_watchlist_slot:
        with st.expander("📋 Watchlist Table (Click Headers to Sort)", expanded=True):
            st.markdown("<div class='tv-sort-hdr-marker'></div>", unsafe_allow_html=True)
            sh1, sh2, sh3, sh4 = st.columns([0.36, 0.22, 0.20, 0.22], gap="small")
            arr = "▲" if st.session_state.wl_sort_asc else "▼"
            with sh1:
                st.button(f"Symbol{arr if st.session_state.wl_sort_col=='Symbol' else ''}", key="s_sym", width="stretch", on_click=_set_wl_sort, args=("Symbol",))
            with sh2:
                st.button(f"Last{arr if st.session_state.wl_sort_col=='Last' else ''}", key="s_lst", width="stretch", on_click=_set_wl_sort, args=("Last",))
            with sh3:
                st.button(f"Chg{arr if st.session_state.wl_sort_col=='Chg' else ''}", key="s_chg", width="stretch", on_click=_set_wl_sort, args=("Chg",))
            with sh4:
                st.button(f"Chg%{arr if st.session_state.wl_sort_col=='Chg%' else ''}", key="s_pct", width="stretch", on_click=_set_wl_sort, args=("Chg%",))

            with st.container(height=235, border=False):
                wl_rows = [sr for _, sr in df_stocks_display.head(48).iterrows()]

                wl_html = '<table class="term-table" style="margin-top:0px; border-top:none;"><tbody>'
                for i, r_item in enumerate(wl_rows):
                    bg_class = "row-dark" if i % 2 == 0 else "row-light"
                    s_ft = r_item['Fetch_T']
                    s_name = str(r_item['T'])[:8]
                    s_ltp = float(r_item['P'])
                    s_chg_pct = float(r_item['Day_C'])
                    s_open = float(r_item.get('O', 0))
                    s_chg_pts = (s_ltp - s_open) if s_open > 0 else (s_ltp * s_chg_pct / 100.0)

                    p_str = f"{s_ltp:.1f}" if s_ltp < 10000 else f"{s_ltp:.0f}"
                    c_str = f"{s_chg_pts:+.1f}" if abs(s_chg_pts) < 100 else f"{s_chg_pts:+.0f}"
                    pct_str = f"{s_chg_pct:+.2f}%"

                    c_col = "text-green" if s_chg_pct >= 0 else "text-red"
                    grid_link = f"?grid_sym={s_ft}"
                    is_in_grid = s_ft in st.session_state.pinned_stocks
                    pin_dot = "📌" if is_in_grid else ""
                    name_style = "color:#00BFFF; font-weight:bold;" if is_in_grid else "text-decoration:none;"

                    wl_html += f'<tr class="{bg_class}">'
                    wl_html += f'<td class="t-symbol" style="width:36%; text-align:left; padding-left:8px;"><a href="{grid_link}" target="_self" style="{name_style}">{pin_dot}{s_name}</a></td>'
                    wl_html += f'<td style="width:22%; text-align:right; color:#ffd700; font-weight:bold; padding-right:8px; border-left:none;">{p_str}</td>'
                    wl_html += f'<td class="{c_col}" style="width:20%; text-align:right; padding-right:8px; border-left:none;">{c_str}</td>'
                    wl_html += f'<td class="{c_col}" style="width:22%; text-align:right; padding-right:8px; border-left:none;">{pct_str}</td>'
                    wl_html += '</tr>'
                wl_html += '</tbody></table>'
                st.markdown(wl_html, unsafe_allow_html=True)

        if search_stock != "-- None --":
            insp_sym = search_stock
        elif st.session_state.get('inspected_stock') and st.session_state.inspected_stock in df_live['T'].values:
            insp_sym = st.session_state.inspected_stock
        elif len(wl_rows) > 0:
            insp_sym = wl_rows[0]['T']
        else:
            insp_sym = "NIFTY"

        insp_df = df_live[df_live['T'] == insp_sym]
        insp_row = insp_df.iloc[0] if not insp_df.empty else None

        if insp_row is not None:
            i_p = float(insp_row['P'])
            i_pct = float(insp_row['Day_C'])
            i_open = float(insp_row.get('O', 0))
            i_pts = (i_p - i_open) if i_open > 0 else (i_p * i_pct / 100.0)
            i_h, i_l = float(insp_row.get('H', i_p)), float(insp_row.get('L', i_p))
            i_vx = float(insp_row.get('VolX', 1.0))
            i_sec = str(insp_row.get('Sector', 'NSE EQUITY'))
            i_strat = str(insp_row.get('Strategy_Icon', 'Active'))
            pos_pct = min(100, max(5, int(((i_p - i_l) / (i_h - i_l + 0.001)) * 100)))
            c_hex = "#3fb950" if i_pct >= 0 else "#f85149"

            st.markdown(
                f"<div style='background:#111622; border:1px solid #30363d; padding:5px 8px; margin-top:2px; border-radius:6px;'>"
                f"<div style='display:flex; justify-content:space-between; align-items:center;'>"
                f"<span style='font-weight:bold; font-size:12px; color:#fff;'>🔍 {insp_row['T']}</span>"
                f"<span style='font-size:9px; background:#1e293b; color:#38bdf8; padding:1px 5px; border-radius:4px;'>{i_strat}</span></div>"
                f"<div style='font-size:15px; font-weight:bold; color:#fff; font-family:monospace; margin-top:1px;'>₹{i_p:,.2f} "
                f"<span style='font-size:11px; color:{c_hex};'>{i_pts:+.2f} ({i_pct:+.2f}%)</span></div>"
                f"<div style='display:flex; justify-content:space-between; font-size:9px; color:#8b949e; margin-top:2px;'>"
                f"<span>L: ₹{i_l:.1f}</span><span>Day Range ({i_sec})</span><span>H: ₹{i_h:.1f}</span></div>"
                f"<div style='width:100%; background:#21262d; height:4px; border-radius:3px; margin-top:2px;'>"
                f"<div style='width:{pos_pct}%; background:{c_hex}; height:4px; border-radius:3px;'></div></div>"
                f"<div style='display:flex; justify-content:space-between; font-size:9.5px; color:#c9d1d9; margin-top:2px;'>"
                f"<span>RVOL: <b style='color:#00BFFF;'>{i_vx:.1f}x</b></span>"
                f"<span>VWAP: <b style='color:#ffd700;'>₹{float(insp_row.get('VWAP', i_p)):.1f}</b></span></div>"
                f"</div>",
                unsafe_allow_html=True
            )
            if 'ai_verdict_store' not in st.session_state:
                st.session_state.ai_verdict_store = {}
            _cur_sym = str(insp_row['T'])
            if st.button(f"🧠 Ask Gemini AI ({_cur_sym})", key=f"ask_ai_{_cur_sym}", use_container_width=True):
                with st.spinner(f"🔍 {_cur_sym} చార్ట్ & ఆర్డర్-ఫ్లో విశ్లేషిస్తోంది..."):
                    st.session_state.ai_verdict_store[_cur_sym] = gemini_stock_sniper_verdict(
                        _cur_sym, i_p, i_pct, float(insp_row.get('VWAP', i_p)),
                        float(insp_row.get('Intra_EMA10', i_p)), i_vx,
                        float(insp_row.get('Bull_P', 50)), float(insp_row.get('ATR', i_p * 0.02)),
                        i_strat, str(insp_row.get('News_Headline', ''))
                    )
            if _cur_sym in st.session_state.ai_verdict_store:
                st.markdown(
                    f"<div style='background:#0f172a; border:1px solid #38bdf8; border-radius:6px; "
                    f"padding:7px 9px; margin-top:4px; font-size:11.5px; color:#f8fafc; line-height:1.5;'>"
                    f"<b style='color:#38bdf8;'>🧠 Gemini AI ({_cur_sym}):</b><br>"
                    f"{st.session_state.ai_verdict_store[_cur_sym]}</div>",
                    unsafe_allow_html=True
                )

    # ---------------------------------------------------------
    # 👉 LEFT 80% COLUMN: 1-LINE UNIFIED TOP BAR + MAX-SPACE CHARTS
    # ---------------------------------------------------------
    with col_main_80:
        _run_ts = int(time.time() * 1000)
        _mkt_dir_text, _mkt_dir_bg, _mkt_dir_border = "NEUTRAL ⚖️", "#30363d", "#8b949e"

        _unique_universe = set(NIFTY_50).union(set(FNO_STOCKS))
        _df_mkt = df_live[(~df_live['Is_Index']) & (~df_live['Is_Sector']) & (~df_live['Is_Commodity']) & (df_live['T'].isin(_unique_universe))].drop_duplicates(subset=['T'], keep='first')
        _tot_stocks = len(_df_mkt)
        if _tot_stocks > 0:
            _above_vwap = int((_df_mkt['P'] > _df_mkt['VWAP']).sum())
            _below_vwap = int((_df_mkt['P'] < _df_mkt['VWAP']).sum())
            _buy_pct = (_above_vwap / _tot_stocks) * 100.0
            _sell_pct = (_below_vwap / _tot_stocks) * 100.0
            if 47.0 <= _buy_pct <= 53.0 or _above_vwap == _below_vwap:
                _mkt_dir_text, _mkt_dir_bg, _mkt_dir_border = f"⚖️ NEUTRAL {_above_vwap}/{_tot_stocks} ({_buy_pct:.0f}%)", "#484f58", "#8b949e"
            elif _above_vwap > _below_vwap:
                if _buy_pct >= 75.0:
                    _mkt_dir_text, _mkt_dir_bg, _mkt_dir_border = f"🚀 ULTRA BUY {_above_vwap}/{_tot_stocks} ({_buy_pct:.0f}%)", "#009624", "#00e676"
                elif _buy_pct >= 65.0:
                    _mkt_dir_text, _mkt_dir_bg, _mkt_dir_border = f"🔥 STRONG BUY {_above_vwap}/{_tot_stocks} ({_buy_pct:.0f}%)", "#238636", "#3fb950"
                else:
                    _mkt_dir_text, _mkt_dir_bg, _mkt_dir_border = f"🟢 BUY 📈 {_above_vwap}/{_tot_stocks} ({_buy_pct:.0f}%)", "#1e5f29", "#2ea043"
            else:
                if _sell_pct >= 75.0:
                    _mkt_dir_text, _mkt_dir_bg, _mkt_dir_border = f"💀 ULTRA SELL {_below_vwap}/{_tot_stocks} ({_sell_pct:.0f}%)", "#b71c1c", "#ff1744"
                elif _sell_pct >= 65.0:
                    _mkt_dir_text, _mkt_dir_bg, _mkt_dir_border = f"🩸 STRONG SELL {_below_vwap}/{_tot_stocks} ({_sell_pct:.0f}%)", "#c62828", "#ff5252"
                else:
                    _mkt_dir_text, _mkt_dir_bg, _mkt_dir_border = f"🔴 SELL 📉 {_below_vwap}/{_tot_stocks} ({_sell_pct:.0f}%)", "#b52524", "#f85149"

        _status_border = "#238636" if _m_open_top else "#f85149"
        _status_title = "🟢 <b style='font-size:14px;'>LIVE</b>" if _m_open_top else "🔴 <b style='font-size:14px;'>CLOSED</b>"

        # ✅ ALWAYS FETCH SCROLLING NEWS IN ALL MODES (Heat Map, Chart, News)
        _flash_str = fetch_indian_and_global_market_news().get("flash_ticker", "")
        _flash_inner = (
            f"📢 <b>తెలుగు మార్కెట్ వార్తలు:</b> {_flash_str} &nbsp;&nbsp;&nbsp;✦&nbsp;&nbsp;&nbsp; "
            f"📢 <b>తెలుగు మార్కెట్ వార్తలు:</b> {_flash_str}"
            if _flash_str else "📢 <b>తెలుగు మార్కెట్ వార్తలు:</b> 24 గంటల బ్రేకింగ్ న్యూస్ లోడ్ అవుతోంది..."
        )

        # 🔔 5-MIN CANDLE CLOSE AUTO POPUP CALCULATION (FRESH STOCKS FOR POPUP + ALL LOCKED FOR ALERT BUTTON)
        _now_ist_dt = now_ist()
        _candle_slot_5m = f"{_now_ist_dt.strftime('%Y-%m-%d %H')}:{(_now_ist_dt.minute // 5) * 5:02d}_v3"
        _scan_univ_df = df_all_stocks[df_all_stocks['T'].isin(set(NIFTY_50 + FNO_STOCKS + MIDCAP_150))]

        if _SS.get('last_5m_popup_slot') != _candle_slot_5m:
            _fresh_new = scan_all_strategies_top2_90pct(
                _scan_univ_df,
                processed_charts,
                sniper_cached_res
            )
            _SS['last_5m_popup_slot'] = _candle_slot_5m
            _SS['fresh_5m_picks'] = [x['sym'] for x in _fresh_new]

        _all_locked_alerts = _refresh_locked_alerts_live(_scan_univ_df)
        _locked_by_sym = {x['sym']: x for x in _all_locked_alerts}
        _fresh_5m_picks = [_locked_by_sym[s] for s in _SS.get('fresh_5m_picks', []) if s in _locked_by_sym]
        _has_fresh_picks = len(_fresh_5m_picks) > 0

        # ✅ TOP STATUS BAR: Left side has LIVE/CLOSED + STRONG SELL/BUY + Minimized Popup Button (🔔 5m Alert)
        _status_bar_html = (
            "<div id='pro-top-status-bar' style='display:flex;justify-content:space-between;align-items:center;flex-wrap:nowrap;gap:8px;"
            "background:#161b22;border:1.5px solid #238636;border-radius:6px;padding:0px 10px;"
            "height:34px;margin-bottom:0px;font-size:13.5px;overflow-x:auto;overflow-y:hidden;white-space:nowrap;'>"
            "<div id='live-left-group' style='display:flex;align-items:center;gap:6px;flex-shrink:0;'>"
            "<span id='live-status-title'>🟢 <b style='font-size:13.5px;'>LIVE</b></span>"
            "<span id='live-dir-badge' style='background:#30363d;border:1px solid #8b949e;color:#ffffff;padding:2px 9px;border-radius:5px;font-weight:bold;font-size:12.5px;white-space:nowrap;'>NEUTRAL ⚖️</span>"
            "</div>"
            "<span id='live-cd-badge' style='background:#21262d;border:1px solid #30363d;color:#00BFFF;"
            "padding:2px 8px;border-radius:4px;font-weight:bold;font-size:12.5px;font-family:monospace;flex-shrink:0;margin-left:auto;'>⏳ 30s</span>"
            "</div>"
        )

        if st.session_state.grid_layout_mode != "Off":
            tb_status, tb_mode, tb_qty, tb_back, tb_theme, tb_clear = st.columns([5.5, 1.1, 0.65, 0.75, 0.9, 0.7], gap="small")
            with tb_status:
                st.markdown(_status_bar_html, unsafe_allow_html=True)
            with tb_mode:
                st.markdown("<div class='pro-ActionBar'></div>", unsafe_allow_html=True)
                _t_modes = ["📝 Paper Trading", "⚡ Dhan Live Order", "🚀 Dhan Super Order (SL+TGT)"]
                _cur_tm = _UI.get('trade_mode', "📝 Paper Trading")
                _tm_idx = _t_modes.index(_cur_tm) if _cur_tm in _t_modes else 0
                st.selectbox(
                    "Trade Mode", _t_modes,
                    index=_tm_idx,
                    key="tr_mode_key",
                    label_visibility="collapsed",
                    on_change=_on_trade_cfg_change
                )
            with tb_qty:
                st.markdown("<div class='pro-ActionBar'></div>", unsafe_allow_html=True)
                st.selectbox(
                    "Qty", [1, 5, 10, 25, 50, 100, 250, 500],
                    index=[1, 5, 10, 25, 50, 100, 250, 500].index(_UI.get('trade_qty', 10)) if _UI.get('trade_qty', 10) in [1, 5, 10, 25, 50, 100, 250, 500] else 2,
                    key="tr_qty_key",
                    label_visibility="collapsed",
                    on_change=_on_trade_cfg_change
                )
            with tb_back:
                st.markdown("<div class='pro-ActionBar'></div>", unsafe_allow_html=True)
                st.button("↩️ Mini", key="btn_back_mini", width="stretch", on_click=_back_to_mini_charts)
            with tb_theme:
                st.markdown("<div class='pro-ActionBar'></div>", unsafe_allow_html=True)
                _th_opts = ["Light (White)", "Dark (Black)"]
                _th_idx = _th_opts.index(_UI.get('pro_grid_theme', _th_opts[0])) if _UI.get('pro_grid_theme', _th_opts[0]) in _th_opts else 0
                st.selectbox(
                    "Theme", _th_opts, index=_th_idx,
                    key="pro_theme_sel_key", label_visibility="collapsed",
                    on_change=_on_pro_theme_change
                )
            with tb_clear:
                st.markdown("<div class='pro-ActionBar'></div>", unsafe_allow_html=True)
                st.button("🗑️ Clear", key="btn_clear_all", width="stretch", on_click=_clear_all_pro_charts)
        else:
            st.markdown(_status_bar_html, unsafe_allow_html=True)

        # 🔔 BUILD POPUP HTML (1: FRESH LAST 5M STOCKS AUTO-POPUP | 2: ALL LOCKED STOCKS TIME-WISE LIST)
        def _build_alert_cards_html(picks_list, is_fresh_mode=False):
            c_html = ""
            for _idx_p, _pk in enumerate(picks_list):
                _is_b = (_pk.get('side') == "BUY")
                _b_col = "#22c55e" if _is_b else "#ef4444"
                _bg_badge = "rgba(34,197,94,0.18)" if _is_b else "rgba(239,68,68,0.18)"
                _opt_e = float(_pk.get('opt_entry', _pk.get('ltp', 0.0)))
                _sl_e = float(_pk.get('sl', 0.0))
                _tg_e = float(_pk.get('tg', 0.0))
                _ltp_e = float(_pk.get('ltp', _opt_e))
                _rr_e = _pk.get('rr', 2.0)
                _ltm = _pk.get('lock_time', '')
                _lts = float(_pk.get('lock_ts', 0.0))
                _st_txt = _pk.get('status', 'ACTIVE')
                _enote = _pk.get('base_note', f"{_pk.get('side', 'BUY')} @ ₹{_opt_e:.2f}")
                _sym_js = _pk['sym']
                _new_tag = "<span style='background:#2563eb;color:#fff;padding:1px 6px;border-radius:10px;font-size:10px;font-weight:800;margin-left:4px;'>NEW</span>" if is_fresh_mode else ""

                c_html += (
                    f"<div class='alert-stock-card' data-ts='{_lts:.3f}' style='background:#161b22;border:1.5px solid {_b_col};border-radius:8px;padding:9px 11px;margin-top:8px;'>"
                    f"<div style='display:flex;justify-content:space-between;align-items:center;gap:4px;flex-wrap:wrap;'>"
                    f"<span style='font-size:14.5px;font-weight:900;color:#ffffff;'>#{_idx_p+1} {_sym_js} "
                    f"<span style='background:{_bg_badge};color:{_b_col};border:1px solid {_b_col};padding:1px 6px;border-radius:12px;font-size:11px;'>{_pk['side']}</span>{_new_tag}</span>"
                    f"<span style='background:#0f172a;color:#ffd700;padding:1px 7px;border-radius:10px;font-size:10.5px;font-weight:700;border:1px solid #334155;'>🕒 {_ltm}</span>"
                    f"<span style='background:linear-gradient(90deg,#1d4ed8,#7c3aed);color:#fff;padding:1px 7px;border-radius:12px;font-size:11px;font-weight:800;border:1px solid #ffd700;'>🤖 {_pk['prob']}% (1:{_rr_e})</span>"
                    f"</div>"
                    f"<div style='display:flex;justify-content:space-between;align-items:center;font-size:11px;margin-top:4px;'>"
                    f"<span style='color:#ffd700;font-weight:600;'>⚡ {_pk['strats']} | Vol: {_pk['vol_x']:.1f}x</span>"
                    f"<span style='color:#e2e8f0;font-weight:800;'>{_st_txt}</span>"
                    f"</div>"
                    f"<div style='font-size:11px;color:#38bdf8;margin-top:2px;'>💡 {_enote} &nbsp;|&nbsp; <b>Live LTP: ₹{_ltp_e:.2f}</b> ({_pk.get('day_c', 0):+.2f}%)</div>"
                    f"<div style='display:flex;justify-content:space-between;background:#0d1117;padding:5px 8px;border-radius:5px;margin-top:5px;font-family:monospace;font-size:11.5px;'>"
                    f"<span style='color:#38bdf8;'><b>Entry:</b> ₹{_opt_e:.2f}</span>"
                    f"<span style='color:#f87171;'><b>🛑 SL:</b> ₹{_sl_e:.2f}</span>"
                    f"<span style='color:#4ade80;'><b>🎯 TGT:</b> ₹{_tg_e:.2f}</span>"
                    f"</div>"
                    f"<div style='display:flex;gap:8px;margin-top:7px;'>"
                    f"<button type='button' class='pop-5m-open-mini' data-sym='{_sym_js}' "
                    f"style='flex:1;cursor:pointer;text-align:center;background:#16a34a;color:#fff;padding:6px 8px;border-radius:5px;font-size:11.5px;font-weight:bold;border:1px solid #4ade80;user-select:none;touch-action:manipulation;'>📈 Show Mini Chart Below Global Indices</button>"
                    f"</div></div>"
                )
            return c_html

        _fresh_popup_html = ""
        if _fresh_5m_picks:
            _fresh_popup_html = (
                f"<div style='display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid #30363d;padding-bottom:8px;gap:6px;'>"
                f"<span style='color:#ffd700;font-weight:900;font-size:13px;'>🆕 New 5m Alert ({_candle_slot_5m[-8:-3]}) — {len(_fresh_5m_picks)} Fresh</span>"
                f"<div style='display:flex;gap:5px;align-items:center;'>"
                f"<button type='button' id='pop-5m-view-all-btn' "
                f"style='cursor:pointer;background:#1e293b;color:#38bdf8;padding:3px 8px;border-radius:5px;font-size:11px;font-weight:800;border:1px solid #38bdf8;touch-action:manipulation;'>📋 All ({len(_all_locked_alerts)})</button>"
                f"<button type='button' id='pop-5m-x-btn' "
                f"style='cursor:pointer;background:#dc2626;color:#fff;padding:3px 10px;border-radius:6px;font-size:13px;font-weight:900;border:1px solid #ef4444;touch-action:manipulation;' title='Close Popup'>✖</button>"
                f"</div></div>"
                f"<div id='popup-cards-scroll' style='max-height:66vh;overflow-y:auto;padding-right:2px;'>"
                f"{_build_alert_cards_html(_fresh_5m_picks, is_fresh_mode=True)}"
                f"</div>"
            )

        _all_locked_popup_html = ""
        if _all_locked_alerts:
            _all_locked_popup_html = (
                f"<div style='display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid #30363d;padding-bottom:8px;gap:6px;'>"
                f"<span style='color:#ffd700;font-weight:900;font-size:13px;'>🔔 All Locked Alerts ({len(_all_locked_alerts)})</span>"
                f"<div style='display:flex;gap:5px;align-items:center;'>"
                f"<button type='button' id='pop-5m-sort-btn' "
                f"style='cursor:pointer;background:#1e293b;color:#ffd700;padding:3px 8px;border-radius:5px;font-size:11px;font-weight:800;border:1px solid #ffd700;touch-action:manipulation;'>🕒 Latest First ▾</button>"
                f"<button type='button' id='pop-5m-x-btn' "
                f"style='cursor:pointer;background:#dc2626;color:#fff;padding:3px 10px;border-radius:6px;font-size:13px;font-weight:900;border:1px solid #ef4444;touch-action:manipulation;' title='Close Alerts'>✖</button>"
                f"</div></div>"
                f"<div id='popup-cards-scroll' style='max-height:68vh;overflow-y:auto;padding-right:2px;'>"
                f"{_build_alert_cards_html(_all_locked_alerts, is_fresh_mode=False)}"
                f"</div>"
            )

        components.html(
            f"""<!-- refresh_{_run_ts} -->
            <script>
            (function() {{
                const parentWin = window.parent;
                const parentDoc = parentWin.document;
                const curSlot = {json.dumps(_candle_slot_5m)};
                const runVer = {json.dumps(str(_run_ts))};
                const hasFreshPicks = {json.dumps(_has_fresh_picks)};
                const allLockedCount = {len(_all_locked_alerts)};
                const freshPopupHtml = {json.dumps(_fresh_popup_html)};
                const allLockedPopupHtml = {json.dumps(_all_locked_popup_html)};

                // 1. Update Status & Strong Sell / Buy Badge
                const topBar = parentDoc.getElementById('pro-top-status-bar');
                if (topBar) topBar.style.borderColor = {json.dumps(_status_border)};
                const stTitle = parentDoc.getElementById('live-status-title');
                if (stTitle) stTitle.innerHTML = {json.dumps(_status_title)};
                const dirBadge = parentDoc.getElementById('live-dir-badge');
                if (dirBadge) {{
                    dirBadge.innerHTML = {json.dumps(_mkt_dir_text)};
                    dirBadge.style.background = {json.dumps(_mkt_dir_bg)};
                    dirBadge.style.borderColor = {json.dumps(_mkt_dir_border)};
                }}

                // 2. Top-Bar 5m Alert Button (Always shows ALL locked stocks count) + Auto-Popup for Fresh 5m Stocks
                let minBtn = parentDoc.getElementById('sniper-5m-min-btn');
                const leftGrp = parentDoc.getElementById('live-left-group');
                if (!minBtn && leftGrp) {{
                    minBtn = parentDoc.createElement('button');
                    minBtn.type = 'button';
                    minBtn.id = 'sniper-5m-min-btn';
                    minBtn.style.cssText = 'display:none;cursor:pointer;background:linear-gradient(90deg,#d97706,#b91c1c);border:1.5px solid #ffd700;color:#ffffff;padding:2px 9px;border-radius:5px;font-weight:800;font-size:12px;white-space:nowrap;box-shadow:0 0 8px rgba(255,215,0,0.45);user-select:none;touch-action:manipulation;align-items:center;';
                    leftGrp.appendChild(minBtn);
                }}

                let popEl = parentDoc.getElementById('sniper-5m-popup');
                if (!popEl && (allLockedCount > 0 || hasFreshPicks)) {{
                    popEl = parentDoc.createElement('div');
                    popEl.id = 'sniper-5m-popup';
                    popEl.style.cssText = 'position:fixed;bottom:18px;right:18px;width:420px;max-width:94vw;background:rgba(11,14,20,0.98);border:2px solid #ffd700;border-radius:12px;padding:12px 14px;z-index:999999;box-shadow:0 12px 32px rgba(0,0,0,0.85);font-family:Inter,sans-serif;';
                    parentDoc.body.appendChild(popEl);
                }}

                function isSlotDismissed() {{
                    try {{
                        return (parentWin._dismissed5mSlot === curSlot) || (parentWin.sessionStorage.getItem('dismissed_5m_slot') === curSlot);
                    }} catch (e) {{
                        return parentWin._dismissed5mSlot === curSlot;
                    }}
                }}

                function setSlotDismissed(val) {{
                    parentWin._dismissed5mSlot = val ? curSlot : '';
                    try {{
                        if (val) parentWin.sessionStorage.setItem('dismissed_5m_slot', curSlot);
                        else parentWin.sessionStorage.removeItem('dismissed_5m_slot');
                    }} catch (e) {{}}
                }}

                function applyTimeSort(p) {{
                    const wrap = p ? p.querySelector('#popup-cards-scroll') : null;
                    const sortBtn = p ? p.querySelector('#pop-5m-sort-btn') : null;
                    if (!wrap) return;
                    const asc = !!parentWin._allAlertsAsc;
                    const cards = Array.from(wrap.querySelectorAll('.alert-stock-card'));
                    cards.sort((a, b) => {{
                        const ta = parseFloat(a.getAttribute('data-ts') || '0');
                        const tb = parseFloat(b.getAttribute('data-ts') || '0');
                        return asc ? (ta - tb) : (tb - ta);
                    }});
                    cards.forEach(c => wrap.appendChild(c));
                    if (sortBtn) {{
                        sortBtn.innerHTML = asc ? '🕒 Oldest First ▴' : '🕒 Latest First ▾';
                    }}
                }}

                function bindPopupButtons(p) {{
                    if (!p) return;
                    const xBtn = p.querySelector('#pop-5m-x-btn');
                    if (xBtn) {{
                        const doClose = function(e) {{
                            if (e) {{ e.preventDefault(); e.stopPropagation(); }}
                            parentWin._allAlertsOpen = false;
                            setSlotDismissed(true);
                            parentWin.sync5mPopupUI(true);
                        }};
                        xBtn.onclick = doClose;
                        xBtn.ontouchend = doClose;
                    }}

                    const viewAllBtn = p.querySelector('#pop-5m-view-all-btn');
                    if (viewAllBtn) {{
                        const doViewAll = function(e) {{
                            if (e) {{ e.preventDefault(); e.stopPropagation(); }}
                            setSlotDismissed(true);
                            parentWin._allAlertsOpen = true;
                            parentWin.sync5mPopupUI(true);
                        }};
                        viewAllBtn.onclick = doViewAll;
                        viewAllBtn.ontouchend = doViewAll;
                    }}

                    const sortBtn = p.querySelector('#pop-5m-sort-btn');
                    if (sortBtn) {{
                        const doSort = function(e) {{
                            if (e) {{ e.preventDefault(); e.stopPropagation(); }}
                            parentWin._allAlertsAsc = !parentWin._allAlertsAsc;
                            applyTimeSort(p);
                        }};
                        sortBtn.onclick = doSort;
                        sortBtn.ontouchend = doSort;
                    }}

                    p.querySelectorAll('.pop-5m-open-mini').forEach(btn => {{
                        const doOpenMini = function(e) {{
                            if (e) {{ e.preventDefault(); e.stopPropagation(); }}
                            const sym = btn.getAttribute('data-sym');
                            parentWin._selected5mSym = sym;
                            parentWin._allAlertsOpen = false;
                            setSlotDismissed(true);
                            parentWin.sync5mPopupUI(true);
                            parentDoc.querySelectorAll('.sniper-5m-mini-container').forEach(el => {{
                                el.style.display = 'none';
                            }});
                            const targetBox = parentDoc.getElementById('sniper-mini-box-' + sym);
                            if (targetBox) {{
                                targetBox.style.display = 'block';
                                targetBox.scrollIntoView({{ behavior: 'smooth', block: 'center' }});
                                setTimeout(() => parentWin.dispatchEvent(new Event('resize')), 60);
                            }}
                        }};
                        btn.onclick = doOpenMini;
                        btn.ontouchend = doOpenMini;
                    }});
                }}

                parentWin.sync5mPopupUI = function(forceRedraw) {{
                    const p = parentDoc.getElementById('sniper-5m-popup');
                    const m = parentDoc.getElementById('sniper-5m-min-btn');
                    const showAll = !!parentWin._allAlertsOpen && (allLockedCount > 0);
                    const showFresh = !showAll && hasFreshPicks && !isSlotDismissed();
                    const modeNow = showAll ? 'all' : (showFresh ? 'fresh' : 'none');

                    if (m) {{
                        m.style.setProperty('display', (allLockedCount > 0) ? 'inline-flex' : 'none', 'important');
                        m.innerHTML = showAll
                            ? ('🔔 5m Alert (' + allLockedCount + ') ▾')
                            : ('🔔 5m Alert (' + allLockedCount + ') ▴');
                    }}

                    if (p) {{
                        if (modeNow === 'none') {{
                            p.style.setProperty('display', 'none', 'important');
                        }} else {{
                            const needHtml = forceRedraw || (p.getAttribute('data-mode') !== modeNow) || (p.getAttribute('data-ver') !== runVer);
                            if (needHtml) {{
                                const prevScrollEl = p.querySelector('#popup-cards-scroll');
                                const prevScrollTop = prevScrollEl ? prevScrollEl.scrollTop : 0;
                                p.innerHTML = (modeNow === 'all') ? allLockedPopupHtml : freshPopupHtml;
                                p.setAttribute('data-mode', modeNow);
                                p.setAttribute('data-ver', runVer);
                                if (modeNow === 'all') applyTimeSort(p);
                                bindPopupButtons(p);
                                const newScrollEl = p.querySelector('#popup-cards-scroll');
                                if (newScrollEl && prevScrollTop > 0) newScrollEl.scrollTop = prevScrollTop;
                            }}
                            p.style.setProperty('display', 'block', 'important');
                        }}
                    }}
                }};

                if (minBtn) {{
                    const doToggleAll = function(e) {{
                        if (e) {{ e.preventDefault(); e.stopPropagation(); }}
                        setSlotDismissed(true);
                        parentWin._allAlertsOpen = !parentWin._allAlertsOpen;
                        parentWin.sync5mPopupUI(true);
                    }};
                    minBtn.onclick = doToggleAll;
                    minBtn.ontouchend = doToggleAll;
                }}

                parentDoc.querySelectorAll('.sniper-mini-hide-btn').forEach(hBtn => {{
                    const doHideMini = function(e) {{
                        if (e) {{ e.preventDefault(); e.stopPropagation(); }}
                        parentWin._selected5mSym = '';
                        parentDoc.querySelectorAll('.sniper-5m-mini-container').forEach(el => {{
                            el.style.display = 'none';
                        }});
                    }};
                    hBtn.onclick = doHideMini;
                    hBtn.ontouchend = doHideMini;
                }});

                parentWin.sync5mPopupUI(true);

                if (parentWin._selected5mSym) {{
                    const boxEl = parentDoc.getElementById('sniper-mini-box-' + parentWin._selected5mSym);
                    if (boxEl) boxEl.style.display = 'block';
                }}

                // 3. Top Header News Ticker
                if (!parentWin._flashEpoch) parentWin._flashEpoch = Date.now();
                let hdrNewsBar = parentDoc.getElementById('top-header-news-bar');
                if (!hdrNewsBar) {{
                    hdrNewsBar = parentDoc.createElement('div');
                    hdrNewsBar.id = 'top-header-news-bar';
                    hdrNewsBar.innerHTML = '<div id="flash-ticker-el" class="flash-ticker-move"></div>';
                    parentDoc.body.appendChild(hdrNewsBar);
                }}
                const flashEl = parentDoc.getElementById('flash-ticker-el');
                const newFlashHtml = {json.dumps(_flash_inner)};
                if (flashEl) {{
                    if (flashEl.getAttribute('data-news-len') !== String(newFlashHtml.length) || !flashEl.innerHTML) {{
                        flashEl.innerHTML = newFlashHtml;
                        flashEl.setAttribute('data-news-len', String(newFlashHtml.length));
                        const elapsedSec = ((Date.now() - parentWin._flashEpoch) / 1000) % 95;
                        flashEl.style.animationDelay = (-elapsedSec) + 's';
                    }}
                }}

                // 4. Right 20% Panel Toggle Logic
                parentWin._isRight20Hidden = !!parentWin._isRight20Hidden;
                parentWin.applyRight20State = function(forceResize) {{
                    const hidden = !!parentWin._isRight20Hidden;
                    const marker = parentDoc.querySelector('.right-panel-marker');
                    const col20 = marker ? marker.closest('[data-testid="stColumn"], [data-testid="column"]') : null;
                    const rowBlock = col20 ? col20.parentElement : null;
                    const col80 = rowBlock ? rowBlock.firstElementChild : null;

                    if (col20 && col80 && col20 !== col80) {{
                        if (hidden) {{
                            col20.style.setProperty('display', 'none', 'important');
                            col20.style.setProperty('width', '0px', 'important');
                            col20.style.setProperty('flex', '0 0 0px', 'important');
                            col80.style.setProperty('width', '100%', 'important');
                            col80.style.setProperty('flex', '1 1 100%', 'important');
                            col80.style.setProperty('max-width', '100%', 'important');
                        }} else {{
                            col20.style.removeProperty('display');
                            col20.style.removeProperty('width');
                            col20.style.removeProperty('flex');
                            col80.style.removeProperty('width');
                            col80.style.removeProperty('flex');
                            col80.style.removeProperty('max-width');
                        }}
                    }}

                    let edgeTab = parentDoc.getElementById('rp-edge-toggle');
                    if (!edgeTab) {{
                        edgeTab = parentDoc.createElement('div');
                        edgeTab.id = 'rp-edge-toggle';
                        parentDoc.body.appendChild(edgeTab);
                    }}
                    edgeTab.innerHTML = hidden ? '◀ PANEL' : '▶ HIDE';
                    edgeTab.style.background = hidden ? '#238636' : '#1f6feb';
                    edgeTab.onclick = function(e) {{
                        e.preventDefault();
                        e.stopPropagation();
                        parentWin.toggleRight20Panel();
                    }};

                    if (forceResize) {{
                        setTimeout(() => parentWin.dispatchEvent(new Event('resize')), 30);
                        setTimeout(() => parentWin.dispatchEvent(new Event('resize')), 200);
                    }}
                }};

                parentWin.toggleRight20Panel = function() {{
                    parentWin._isRight20Hidden = !parentWin._isRight20Hidden;
                    parentWin.applyRight20State(true);
                }};

                parentWin.applyRight20State(true);
                // 5. Mini-Chart Crosshair Engine (Runs in Main Window -> Survives 30s Refresh + Fullscreen Safe)
                if (!parentDoc.getElementById('mc-xhair-engine-v2')) {{
                    const sc = parentDoc.createElement('script');
                    sc.id = 'mc-xhair-engine-v2';
                    sc.textContent = '(' + (function() {{
                        // Clean up any old broken position style from earlier version
                        document.querySelectorAll('[data-testid="stFullScreenFrame"]').forEach(el => {{
                            if (el.style.position === 'relative') el.style.position = '';
                            el.querySelectorAll(':scope > .mc-xhair-btn, :scope > .mc-xhair-layer').forEach(n => n.remove());
                        }});

                        function getTimes(gd) {{
                            const fl = gd._fullLayout || {{}};
                            if (fl.meta && Array.isArray(fl.meta.times) && fl.meta.times.length) return fl.meta.times;
                            if (gd.layout && gd.layout.meta && Array.isArray(gd.layout.meta.times) && gd.layout.meta.times.length) return gd.layout.meta.times;
                            const traces = gd.data || [];
                            for (let i = 0; i < traces.length; i++) {{
                                if (Array.isArray(traces[i].text) && traces[i].text.length) {{
                                    return traces[i].text.map(t => String(t || '').split('<br>')[0].replace('🕒 ', '').replace(' IST', '').trim());
                                }}
                            }}
                            return [];
                        }}

                        window.attachMiniCrosshairs = function() {{
                            const plots = document.querySelectorAll('.js-plotly-plot');
                            plots.forEach(gd => {{
                                if (!gd || gd.querySelector('.mc-xhair-btn')) return;

                                const btn = document.createElement('button');
                                btn.type = 'button';
                                btn.className = 'mc-xhair-btn';
                                btn.title = 'Toggle Crosshair (Price & Time)';
                                btn.innerHTML = '⌖';

                                const layer = document.createElement('div');
                                layer.className = 'mc-xhair-layer';
                                layer.innerHTML =
                                    '<div class="mc-xh-vline" style="display:none;"></div>' +
                                    '<div class="mc-xh-hline" style="display:none;"></div>' +
                                    '<div class="mc-xh-price" style="display:none;"></div>' +
                                    '<div class="mc-xh-time" style="display:none;"></div>';

                                const vline = layer.querySelector('.mc-xh-vline');
                                const hline = layer.querySelector('.mc-xh-hline');
                                const pBox  = layer.querySelector('.mc-xh-price');
                                const tBox  = layer.querySelector('.mc-xh-time');

                                function hideLines() {{
                                    vline.style.display = 'none';
                                    hline.style.display = 'none';
                                    pBox.style.display  = 'none';
                                    tBox.style.display  = 'none';
                                }}

                                function updateAt(clientX, clientY) {{
                                    const fl = gd._fullLayout;
                                    if (!fl || !fl.xaxis || !fl.yaxis) return;
                                    const rect = gd.getBoundingClientRect();
                                    const px = clientX - rect.left;
                                    const py = clientY - rect.top;
                                    const xa = fl.xaxis, ya = fl.yaxis;

                                    if (px < xa._offset || px > xa._offset + xa._length) return;

                                    const xMin = Number(xa.range[0]);
                                    const xMax = Number(xa.range[1]);
                                    const xFrac = (px - xa._offset) / xa._length;
                                    const times = getTimes(gd);
                                    const rawIdx = Math.round(xMin + xFrac * (xMax - xMin));
                                    const idx = times.length ? Math.max(0, Math.min(times.length - 1, rawIdx)) : rawIdx;
                                    const snapX = times.length ? (xa._offset + ((idx - xMin) / (xMax - xMin)) * xa._length) : px;

                                    vline.style.display = 'block';
                                    vline.style.left = snapX + 'px';
                                    if (times[idx]) {{
                                        tBox.style.display = 'block';
                                        tBox.style.left = Math.max(38, Math.min(rect.width - 44, snapX)) + 'px';
                                        tBox.textContent = times[idx];
                                    }}

                                    if (py >= ya._offset && py <= ya._offset + ya._length) {{
                                        const yMin = Number(ya.range[0]);
                                        const yMax = Number(ya.range[1]);
                                        const yFrac = (py - ya._offset) / ya._length;
                                        const price = yMax - yFrac * (yMax - yMin);

                                        hline.style.display = 'block';
                                        hline.style.top = py + 'px';
                                        pBox.style.display = 'block';
                                        pBox.style.top = Math.max(12, Math.min(rect.height - 14, py)) + 'px';
                                        pBox.textContent = price.toFixed(2);
                                    }} else {{
                                        hline.style.display = 'none';
                                        pBox.style.display = 'none';
                                    }}
                                }}

                                btn.addEventListener('click', (e) => {{
                                    e.preventDefault();
                                    e.stopPropagation();
                                    const isOn = btn.classList.toggle('active');
                                    layer.classList.toggle('active', isOn);
                                    if (!isOn) hideLines();
                                }});

                                layer.addEventListener('mousemove', (e) => updateAt(e.clientX, e.clientY));
                                layer.addEventListener('mouseleave', hideLines);

                                layer.addEventListener('touchstart', (e) => {{
                                    if (e.touches && e.touches[0]) {{
                                        e.preventDefault();
                                        updateAt(e.touches[0].clientX, e.touches[0].clientY);
                                    }}
                                }}, {{ passive: false }});

                                layer.addEventListener('touchmove', (e) => {{
                                    if (e.touches && e.touches[0]) {{
                                        e.preventDefault();
                                        updateAt(e.touches[0].clientX, e.touches[0].clientY);
                                    }}
                                }}, {{ passive: false }});

                                gd.appendChild(layer);
                                gd.appendChild(btn);
                            }});
                        }};

                        window.attachMiniCrosshairs();
                    }}).toString() + ')();';
                    parentDoc.head.appendChild(sc);
                }}
                if (parentWin.attachMiniCrosshairs) {{
                    parentWin.attachMiniCrosshairs();
                    setTimeout(parentWin.attachMiniCrosshairs, 500);
                }}

                if (parentWin._rpSyncInterval) clearInterval(parentWin._rpSyncInterval);
                parentWin._rpSyncInterval = setInterval(() => {{
                    parentWin.applyRight20State(false);
                    parentWin.sync5mPopupUI(false);
                    if (parentWin.attachMiniCrosshairs) parentWin.attachMiniCrosshairs();
                }}, 300);

                if (parentWin._stCdInterval) clearInterval(parentWin._stCdInterval);
                let secLeft = {_effective_refresh};
                const updateBadge = () => {{
                    const el = parentDoc.getElementById('live-cd-badge');
                    if (!el) return;
                    if (secLeft > 0) {{
                        el.innerHTML = '⏳ ' + secLeft + 's';
                        el.style.color = secLeft <= 5 ? '#ffd700' : '#00BFFF';
                        secLeft -= 1;
                    }} else {{
                        el.innerHTML = '🔄 Updating...';
                        el.style.color = '#3fb950';
                    }}
                }};
                updateBadge();
                parentWin._stCdInterval = setInterval(updateBadge, 1000);
            }})();
            </script>""",
            height=0,
        )

        render_news_alert_popup_overlay()
        left_main_box = st.container(height=695, border=False)     
        with left_main_box:
            st.markdown("<div class='left-main-scroll-marker'></div>", unsafe_allow_html=True)
            weekly_charts, daily_charts = {}, {}
            if chart_timeframe in ["Weekly Chart", "Daily Chart"]:
                display_tkrs = [
                    t for t in set(
                        df_indices['Fetch_T'].tolist()
                        + df_sectors['Fetch_T'].tolist()
                        + df_commodities['Fetch_T'].tolist()
                        + st.session_state.pinned_stocks
                        + df_stocks_display['Fetch_T'].head(64).tolist()
                    )
                    if t != "^VWAP_BS"
                ]
                if display_tkrs:
                    hist_data = fetch_historical_charts_data(display_tkrs, chart_timeframe)
                    for sym in display_tkrs:
                        try:
                            df_h = hist_data[sym] if isinstance(hist_data.columns, pd.MultiIndex) else hist_data
                            df_h = df_h.dropna(subset=['Close']).copy()
                            if not df_h.empty:
                                if chart_timeframe == "Weekly Chart":
                                    df_h['SMA_10'] = df_h['Close'].rolling(10).mean()
                                    df_h['SMA_40'] = df_h['Close'].rolling(40).mean()
                                    weekly_charts[sym] = df_h
                                else:
                                    df_h['SMA_5'] = df_h['Close'].rolling(5).mean()
                                    df_h['SMA_50'] = df_h['Close'].rolling(50).mean()
                                    df_h['SMA_150'] = df_h['Close'].rolling(150).mean()
                                    df_h['SMA_200'] = df_h['Close'].rolling(200).mean()
                                    daily_charts[sym] = df_h
                        except Exception:
                            pass
                if "^VWAP_BS" in processed_charts:
                    daily_charts["^VWAP_BS"] = processed_charts["^VWAP_BS"]
                    weekly_charts["^VWAP_BS"] = processed_charts["^VWAP_BS"]

            chart_dict_to_use = weekly_charts if chart_timeframe == "Weekly Chart" else (daily_charts if chart_timeframe == "Daily Chart" else processed_charts)

            # =========================================================
            # 🔥 MODE A: PRO MULTI-CHART GRID (1, 2, 4, 6 STOCKS)
            # =========================================================
            if st.session_state.grid_layout_mode != "Off":
                max_charts = int(st.session_state.grid_layout_mode)
                if st.session_state.pinned_stocks:
                    grid_syms = list(st.session_state.pinned_stocks)[:max_charts]
                else:
                    grid_syms = df_stocks_display['Fetch_T'].head(max_charts).tolist()
                    st.session_state.pinned_stocks = list(grid_syms)
                    _UI['pinned_stocks'] = list(grid_syms)

                n_cols = 1 if len(grid_syms) == 1 else (2 if max_charts <= 4 else 3)
                row_cls = "pro-grid-1row" if len(grid_syms) <= 2 else "pro-grid-2row"
                st.markdown(f"<div class='{row_cls}'></div>", unsafe_allow_html=True)
                c_height = 650 if len(grid_syms) <= 2 else 330

                rows_chunks = [grid_syms[i:i + n_cols] for i in range(0, len(grid_syms), n_cols)]
                for r_idx, chunk_syms in enumerate(rows_chunks):
                    g_cols = st.columns(n_cols, gap="small")
                    for c_idx, g_sym in enumerate(chunk_syms):
                        with g_cols[c_idx]:
                            r_info = df_lookup.get(g_sym, {'T': g_sym.replace('.NS', ''), 'Fetch_T': g_sym})
                            df_c_sym = chart_dict_to_use.get(g_sym, pd.DataFrame())
                            render_pro_grid_chart(
                                g_sym, r_info, df_c_sym, chart_timeframe,
                                st.session_state.pro_grid_theme, st.session_state.pro_grid_inds,
                                chart_height=c_height, key_idx=(r_idx * 10 + c_idx),
                                current_grid_syms=grid_syms
                            )
            # =========================================================
            # 📊 MODE B: DEFAULT MINI-CHARTS / PORTFOLIO / HEATMAP
            # =========================================================
            else:
                if view_mode == "News 📰":
                    render_market_news_hub(df_all_stocks, processed_charts)
                elif watchlist_mode == "Fundamentals 🏢" and view_mode == "Heat Map":
                    st.markdown(
                        f"<div style='font-size:15.5px; font-weight:bold; margin-bottom:6px; color:#ffd700;'>"
                        f"🏛️ Institutional Core Fundamentals — Top 50 Filtered from 2,500+ NSE Stocks ({fund_filter})</div>",
                        unsafe_allow_html=True
                    )
                    port_syms_list = df_port_saved['Symbol'].tolist() if not df_port_saved.empty else []
                    df_fund = fetch_fundamentals_data(fund_filter, port_syms_list)

                    if not df_fund.empty:
                        sec_opts = ["All Sectors (Top 50)"] + sorted(df_fund["Sector"].unique().tolist())
                        sel_f_sec = st.selectbox("🏭 Filter by Sector:", sec_opts, key="inst_fund_sec_sel", label_visibility="collapsed")
                        if sel_f_sec != "All Sectors (Top 50)":
                            df_fund = df_fund[df_fund["Sector"] == sel_f_sec].reset_index(drop=True)

                        html_fund = (
                            '<table class="term-table"><thead>'
                            '<tr><th colspan="13" class="term-head-fund" style="background-color:#d29922; color:#161b22;">'
                            '🏛️ INSTITUTIONAL TOP 50 QUALITY SCREENER (SCANNED ACROSS 2,500+ NSE STOCKS)</th></tr>'
                            '<tr style="background:#21262d;">'
                            '<th style="width:4%;">RANK</th>'
                            '<th style="text-align:left; width:11%;">STOCK</th>'
                            '<th style="width:11%; color:#ffd700;">SECTOR</th>'
                            '<th style="width:9%;">LTP (DAY%)</th>'
                            '<th style="width:8%; color:#00BFFF;">INST SCORE</th>'
                            '<th style="width:12%;">GRADE TAG</th>'
                            '<th style="width:9%;">MKT CAP (Cr)</th>'
                            '<th style="width:6%;">P/E</th>'
                            '<th style="width:6%;">ROE%</th>'
                            '<th style="width:6%;">ROCE%</th>'
                            '<th style="width:6%;">EPS Gr%</th>'
                            '<th style="width:6%;">OPM%</th>'
                            '<th style="width:6%;">D/E</th>'
                            '</tr></thead><tbody>'
                        )
                        for idx_f, row in df_fund.iterrows():
                            bg_c = "row-dark" if idx_f % 2 == 0 else "row-light"
                            s_name = row["Symbol"]
                            dc_v = float(row["Day_C"])
                            dc_col = "text-green" if dc_v >= 0 else "text-red"
                            roe_col = "text-green" if row["ROE %"] >= 18 else ""
                            eps_col = "text-green" if row["EPS Gr %"] >= 15 else ("text-red" if row["EPS Gr %"] < 0 else "")
                            de_col = "text-green" if row["Debt/Equity"] <= 0.3 else ("text-red" if row["Debt/Equity"] > 1.0 else "")
                            rk_lbl = "🏆 1" if idx_f == 0 else f"{idx_f + 1}"

                            html_fund += (
                                f'<tr class="{bg_c}">'
                                f'<td><b>{rk_lbl}</b></td>'
                                f'<td class="t-symbol"><a href="?grid_sym={s_name}.NS" target="_self" title="Click to open in Pro Grid">{s_name} 📌</a></td>'
                                f'<td style="font-size:10px; color:#c9d1d9; font-weight:bold;">{row["Sector"]}</td>'
                                f'<td>₹{row["LTP"]:,.1f} <span class="{dc_col}">({dc_v:+.1f}%)</span></td>'
                                f'<td style="color:#00BFFF; font-weight:bold; font-size:13px;">{int(row["Inst_Score"])}/100</td>'
                                f'<td style="font-size:10px; color:#ffd700;">{row["Grade_Tag"]}</td>'
                                f'<td>₹{row["Market_Cap (Cr)"]:,.0f}</td>'
                                f'<td>{row["P/E Ratio"]:.1f}</td>'
                                f'<td class="{roe_col}">{row["ROE %"]:.1f}%</td>'
                                f'<td>{row["ROCE %"]:.1f}%</td>'
                                f'<td class="{eps_col}">{row["EPS Gr %"]:+.1f}%</td>'
                                f'<td>{row["OPM %"]:.1f}%</td>'
                                f'<td class="{de_col}">{row["Debt/Equity"]:.2f}</td>'
                                f'</tr>'
                            )
                        html_fund += '</tbody></table>'
                        st.markdown(html_fund, unsafe_allow_html=True)
                    else:
                        st.info("Fundamentals data not available at the moment.")

                elif watchlist_mode == "Mutual Funds 📈":
                    st.markdown("<div style='font-size:16px; font-weight:bold; margin-bottom:8px; color:#00BFFF;'>📈 Mutual Funds Screener (Live Morningstar Data)</div>", unsafe_allow_html=True)
                    mc1, mc2 = st.columns(2)
                    with mc1:
                        selected_mf_cat = st.selectbox("Filter by Category", ["All Categories"] + list(MUTUAL_FUNDS.keys()))
                    with mc2:
                        sort_period = st.selectbox("Rank By Performance", ["1Y (%)", "3Y CAGR (%)", "5Y CAGR (%)"], index=2)
                    with st.spinner("Fetching Live Data from Morningstar..."):
                        df_mf_raw = fetch_mf_performance()
                    if not df_mf_raw.empty:
                        df_mf_raw['Sort_Key'] = pd.to_numeric(df_mf_raw[sort_period].replace('N/A', -999))
                        df_mf_raw = df_mf_raw.sort_values(by='Sort_Key', ascending=False)
                        df_mf_data = df_mf_raw[df_mf_raw['Category'] == selected_mf_cat] if selected_mf_cat != "All Categories" else df_mf_raw
                        df_mf_data = df_mf_data.drop(columns=['Sort_Key'], errors='ignore')
                        st.markdown(render_mf_table(df_mf_data), unsafe_allow_html=True)
                        st.markdown(f"<p style='font-size:11px; color:#888;'><i>*Note: Funds are auto-ranked based on <b>{sort_period}</b>. Returns > 20% are highlighted in Bright Green.</i></p>", unsafe_allow_html=True)
                    else:
                        st.error("Failed to fetch Mutual Fund data.")

                elif watchlist_mode == "Month Effect Advantage 📅":
                    st.markdown("<div style='font-size:16px; font-weight:bold; margin-bottom:8px; color:#00BFFF;'>📅 Month Effect Advantage (First 10 Days vs Rest)</div>", unsafe_allow_html=True)
                    st.markdown("<p style='font-size:13px; color:#c9d1d9;'>Top 200 stocks gata 5 yellalo prati nela <b>modati 10 rojullo</b> kachitamga momentum iche best stocks.</p>", unsafe_allow_html=True)
                    scan_list = st.radio("Select Universe to Scan:", ["Top 200 (Nifty + Midcap)", "NIFTY 50 Only", "Custom Stock"], horizontal=True)
                    if scan_list == "Custom Stock":
                        cust_stock = st.selectbox("Select Stock", all_names if all_names else NIFTY_50)
                        tkr_list = [f"{cust_stock}.NS"]
                    elif scan_list == "NIFTY 50 Only":
                        tkr_list = [f"{s}.NS" for s in NIFTY_50]
                    else:
                        tkr_list = [f"{s}.NS" for s in NIFTY_50 + MIDCAP_150]

                    if st.button("🚀 Run 5-Year Month Effect Analysis", width="stretch"):
                        end_dt = datetime.now()
                        start_dt = end_dt - pd.DateOffset(years=5)
                        m_data = yf.download(tkr_list, start=start_dt, end=end_dt, progress=False, group_by='ticker', threads=10)
                        me_res = []
                        for tkr in tkr_list:
                            try:
                                df_t = m_data[tkr] if len(tkr_list) > 1 else m_data
                                df_t = df_t.dropna(subset=['Close']).copy()
                                if df_t.empty: continue
                                df_t['Year'], df_t['Month'], df_t['Day'] = df_t.index.year, df_t.index.month, df_t.index.day
                                f10_rets, rest_rets, losing_rets, wins, tot_m = [], [], [], 0, 0
                                for _, grp in df_t.groupby(['Year', 'Month']):
                                    if len(grp) < 5: continue
                                    f10, rst = grp[grp['Day'] <= 10], grp[grp['Day'] > 10]
                                    if not f10.empty and not rst.empty:
                                        r1 = (f10['Close'].iloc[-1] - f10['Open'].iloc[0]) / f10['Open'].iloc[0] * 100
                                        r2 = (rst['Close'].iloc[-1] - rst['Open'].iloc[0]) / rst['Open'].iloc[0] * 100
                                        f10_rets.append(r1); rest_rets.append(r2)
                                        if r1 > 0: wins += 1
                                        if r1 < 0: losing_rets.append(r1)
                                        tot_m += 1
                                if tot_m > 0:
                                    avg_loss = sum(losing_rets) / len(losing_rets) if losing_rets else 0.0
                                    me_res.append({
                                        "Stock": tkr.replace(".NS", ""),
                                        "Win Rate (1st 10 Days) %": round(wins / tot_m * 100, 2),
                                        "Avg 1st-10th Return (%)": round(sum(f10_rets) / len(f10_rets), 2),
                                        "Avg Loss on Fail (%)": round(avg_loss, 2),
                                        "Avg Rest Return (%)": round(sum(rest_rets) / len(rest_rets), 2),
                                        "Total Months": tot_m
                                    })
                            except Exception:
                                pass
                        if me_res:
                            me_df = pd.DataFrame(me_res).sort_values(by=["Win Rate (1st 10 Days) %", "Avg 1st-10th Return (%)"], ascending=[False, False])
                            strict_cond = (
                                (me_df["Win Rate (1st 10 Days) %"] >= 55) &
                                (me_df["Avg 1st-10th Return (%)"] > 0.5) &
                                (me_df["Avg 1st-10th Return (%)"] > me_df["Avg Rest Return (%)"]) &
                                (me_df["Avg Loss on Fail (%)"] >= -6.0)
                            )
                            st.markdown("### 🏆 Top 10 Best Stocks (High Probability Swing)")
                            top_10 = me_df[strict_cond].head(10)
                            if not top_10.empty:
                                st.dataframe(top_10, use_container_width=True, hide_index=True)
                            st.markdown("### 📊 Full Data Analysis")
                            st.dataframe(me_df, use_container_width=True, hide_index=True)

                elif watchlist_mode == "Terminal Tables 🗃️" and view_mode == "Heat Map":
                    st.markdown(render_highscore_terminal_table(df_stocks_display), unsafe_allow_html=True)
                    st.markdown(render_levels_table(df_stocks_display), unsafe_allow_html=True)

                elif watchlist_mode == "📝 Paper Trading 💼":
                    render_paper_trading_terminal(df_all_stocks)
                elif watchlist_mode == "🔔 5m Alert Terminal":
                    render_5m_alert_terminal(
                        _all_locked_alerts, df_all_stocks, chart_timeframe,
                        chart_dict_to_use, show_crosshair, show_vol,
                        view_mode=view_mode
                    )
                elif watchlist_mode == "📊 AI Strategy Analytics":
                    render_ai_strategy_analytics_terminal(
                        df_all_stocks, processed_charts, sniper_cached_res,
                        view_mode=view_mode, show_crosshair=show_crosshair, show_vol=show_vol
                    )
                elif watchlist_mode == "🏆 Legendary Analytics":
                    render_legendary_analytics_terminal(
                        df_all_stocks, view_mode=view_mode,
                        show_crosshair=show_crosshair, show_vol=show_vol,
                        chart_timeframe=chart_timeframe, processed_charts=processed_charts
                    )
                elif watchlist_mode == "My Portfolio 💼" and view_mode == "Heat Map":
                    try:
                        if not df_port_saved.empty:
                            _lu = df_all_stocks.drop_duplicates(subset=['T']).set_index('T')[['P', 'Prev_C']].to_dict('index')
                            _inv = _cur = _dpnl = 0.0
                            for _, _r in df_port_saved.iterrows():
                                _sym = str(_r['Symbol']).upper().strip()
                                try:
                                    _qty, _bp = float(_r['Quantity']), float(_r['Buy_Price'])
                                except Exception:
                                    continue
                                _ltp = float(_lu.get(_sym, {}).get('P', _bp) or _bp)
                                _pc = float(_lu.get(_sym, {}).get('Prev_C', _bp) or _bp)
                                _inv += _bp * _qty
                                _cur += _ltp * _qty
                                _dpnl += (_ltp - _pc) * _qty
                            _tpnl = _cur - _inv
                            _tpct = (_tpnl / _inv * 100) if _inv > 0 else 0
                            _df_cl = load_closed_trades()
                            _realized_pnl = float(pd.to_numeric(_df_cl['PnL_Rs'], errors='coerce').sum()) if not _df_cl.empty else 0.0
                            _actual_pnl = _tpnl + _realized_pnl
                            _k1, _k2, _k3, _k4, _k5 = st.columns(5)
                            _k1.metric("💰 Invested", f"₹{_inv:,.0f}")
                            _k2.metric("📈 Current Value", f"₹{_cur:,.0f}")
                            _k3.metric("📅 Day P&L", f"₹{_dpnl:,.0f}")
                            _k4.metric("🏆 Total P&L", f"₹{_tpnl:,.0f}", delta=f"{_tpct:+.2f}%")
                            _k5.metric("💎 Actual P&L", f"₹{_actual_pnl:,.0f}", delta=f"TradeBook: {_realized_pnl:+,.0f}")
                    except Exception:
                        pass

                    with st.expander("📊 Portfolio Allocation (Sector • Market-cap • Stock weights)", expanded=True):
                        try:
                            render_portfolio_allocation(df_port_saved, df_all_stocks)
                        except Exception as _pe:
                            st.caption(f"Allocation render error: {_pe}")
                    with st.expander("📈 My Portfolio vs NIFTY & BANKNIFTY (7D / 15D / 30D / 2M / 3M / 6M / 1Y Growth)", expanded=True):
                        try:
                            render_portfolio_vs_benchmark_section(df_port_saved)
                        except Exception as _be:
                            st.caption(f"Benchmark chart error: {_be}")

                    _avail_dates = ["All Dates"] + sorted(list(set(df_port_saved['Date'].dropna().astype(str).tolist()))) if not df_port_saved.empty and 'Date' in df_port_saved.columns else ["All Dates"]
                    sc1, sc2, sc3 = st.columns([0.4, 0.3, 0.3])
                    with sc2:
                        port_date_filter = st.selectbox("📅 Date Filter:", _avail_dates, label_visibility="collapsed")
                    with sc3:
                        port_sort = st.selectbox("↕️ Sort Portfolio:", ["Default", "Date (Newest) ⬇️", "Date (Oldest) ⬆️", "Days Held ⬆️", "Days Held ⬇️", "Day P&L ⬆️", "Day P&L ⬇️", "Total P&L ⬆️", "Total P&L ⬇️", "P&L % ⬆️", "P&L % ⬇️"], label_visibility="collapsed")

                    df_port_view = df_port_saved[df_port_saved['Date'].astype(str) == port_date_filter].copy() if (port_date_filter != "All Dates" and not df_port_saved.empty) else df_port_saved.copy()
                    st.markdown(render_portfolio_table(df_port_view, df_all_stocks, weekly_trends, port_sort), unsafe_allow_html=True)
                    st.markdown("<br>", unsafe_allow_html=True)

                    st.markdown(render_portfolio_news_and_results_table(df_port_saved, df_all_stocks, weekly_trends), unsafe_allow_html=True)
                    with st.expander("🤖 View Portfolio Swing Advisor (Action & Levels)", expanded=False):
                        st.markdown(render_portfolio_swing_advice_table(df_port_saved, df_all_stocks, weekly_trends), unsafe_allow_html=True)

                    with st.expander("➕ Search & Add Stock to Portfolio", expanded=False):
                        with st.form("portfolio_add_form", clear_on_submit=True):
                            c1, c2, c3, c4 = st.columns(4)
                            with c1: new_sym = st.text_input("🔍 NSE Symbol", placeholder="e.g. ITC").upper().strip()
                            with c2: new_qty = st.number_input("📦 Quantity", min_value=1, value=10)
                            with c3: new_price = st.number_input("💰 Buy Price (₹)", min_value=0.0, value=100.0)
                            with c4: new_date = st.date_input("📅 Purchase Date")
                            c5, c6, c7, c8 = st.columns(4)
                            with c5: new_sl = st.number_input("🛑 Fixed SL", min_value=0.0, value=0.0)
                            with c6: new_t1 = st.number_input("🎯 Target 1", min_value=0.0, value=0.0)
                            with c7: new_t2 = st.number_input("🎯 Target 2", min_value=0.0, value=0.0)
                            with c8:
                                st.markdown("<div style='margin-top: 28px;'></div>", unsafe_allow_html=True)
                                submit_btn = st.form_submit_button("➕ Verify & Add", width="stretch")

                        if submit_btn:
                            if new_sym:
                                chk_data = yf.download(f"{new_sym}.NS", period="5d", progress=False)
                                if chk_data.empty:
                                    chk_data = yf.download(f"{new_sym}.BO", period="5d", progress=False)
                                if True:
                                    new_date_str = new_date.strftime("%d-%b-%Y")
                                    df_port_saved = df_port_saved.copy()
                                    if new_sym in df_port_saved['Symbol'].values:
                                        old_row = df_port_saved[df_port_saved['Symbol'] == new_sym].iloc[0]
                                        old_qty, old_price = float(old_row['Quantity']), float(old_row['Buy_Price'])
                                        total_qty = old_qty + new_qty
                                        base_price = ((old_qty * old_price) + (new_qty * new_price)) / total_qty
                                    else:
                                        total_qty, base_price = new_qty, new_price
                                    calc_sl = new_sl if new_sl > 0 else round(base_price * 0.95, 2)
                                    calc_t1 = new_t1 if new_t1 > 0 else round(base_price * 1.10, 2)
                                    calc_t2 = new_t2 if new_t2 > 0 else round(base_price * 1.15, 2)
                                    if new_sym in df_port_saved['Symbol'].values:
                                        df_port_saved.loc[df_port_saved['Symbol'] == new_sym, ['Buy_Price', 'Quantity', 'Date', 'SL', 'T1', 'T2']] = [round(base_price, 2), total_qty, new_date_str, calc_sl, calc_t1, calc_t2]
                                        st.success(f"✅ {new_sym} యావరేజ్ చేయబడింది! (New Avg: ₹{round(base_price, 2)}, SL: {calc_sl})")
                                    else:
                                        new_row = pd.DataFrame({"Symbol": [new_sym], "Buy_Price": [new_price], "Quantity": [new_qty], "Date": [new_date_str], "SL": [calc_sl], "T1": [calc_t1], "T2": [calc_t2]})
                                        df_port_saved = pd.concat([df_port_saved, new_row], ignore_index=True)
                                        st.success(f"✅ {new_sym} పోర్ట్‌ఫోలియోలో యాడ్ చేయబడింది! (SL: {calc_sl}, T1: {calc_t1})")
                                    save_portfolio(df_port_saved)
                                    fetch_all_data.clear()
                                    load_portfolio.clear()
                                    time.sleep(1)
                                    st.rerun()
                            else:
                                st.warning("Type a symbol first!")

                    if not df_port_saved.empty:
                        with st.expander("✏️ Edit Existing Holdings (Targets, Qty, Price)", expanded=False):
                            st.markdown("<p style='font-size:12px; color:#888;'><i>Modify your SL, Targets, or Buy Price directly in the table below and click Save.</i></p>", unsafe_allow_html=True)
                            edited_df = st.data_editor(
                                df_port_saved, width="stretch", hide_index=True,
                                column_config={
                                    "Symbol": st.column_config.TextColumn("Stock Symbol", disabled=True),
                                    "Quantity": st.column_config.NumberColumn("Quantity", min_value=1, step=1),
                                    "Buy_Price": st.column_config.NumberColumn("Buy Average (₹)", min_value=0.0, format="%.2f"),
                                    "SL": st.column_config.NumberColumn("Fixed SL", min_value=0.0, format="%.2f"),
                                    "T1": st.column_config.NumberColumn("Fixed T1", min_value=0.0, format="%.2f"),
                                    "T2": st.column_config.NumberColumn("Fixed T2", min_value=0.0, format="%.2f"),
                                    "Date": st.column_config.TextColumn("Date")
                                }
                            )
                            if st.button("💾 Save Edited Changes", width="stretch"):
                                save_portfolio(edited_df)
                                fetch_all_data.clear()
                                st.rerun()

                        with st.expander("💸 Sell Stock & Book Profit/Loss", expanded=False):
                            with st.form("portfolio_sell_form"):
                                rc1, rc2, rc3, rc4 = st.columns([2, 1, 2, 2])
                                with rc1: sell_sym = st.selectbox("Select Stock to Sell", ["-- Select --"] + df_port_saved['Symbol'].tolist())
                                with rc2: sell_qty = st.number_input("Qty to Sell", min_value=1, value=1)
                                with rc3: sell_price = st.number_input("Exit Price (₹)", min_value=0.0, value=0.0)
                                with rc4:
                                    st.markdown("<div style='margin-top: 28px;'></div>", unsafe_allow_html=True)
                                    sell_btn = st.form_submit_button("💸 Confirm Sell", width="stretch")
                                if sell_btn and sell_sym != "-- Select --" and sell_price > 0:
                                    port_row = df_port_saved[df_port_saved['Symbol'] == sell_sym].iloc[0]
                                    buy_price = float(port_row['Buy_Price'])
                                    try: current_qty = int(float(port_row['Quantity']))
                                    except: current_qty = 0
                                    sell_qty = min(sell_qty, current_qty)
                                    pnl_rs = (sell_price - buy_price) * sell_qty
                                    pnl_pct = ((sell_price - buy_price) / buy_price) * 100
                                    sell_date_str = datetime.now().strftime("%d-%b-%Y")
                                    df_closed = load_closed_trades()
                                    buy_date_str = str(port_row.get('Date', '-'))
                                    new_closed_row = pd.DataFrame({"Buy_Date": [buy_date_str], "Sell_Date": [sell_date_str], "Symbol": [sell_sym], "Quantity": [sell_qty], "Buy_Price": [buy_price], "Sell_Price": [sell_price], "PnL_Rs": [pnl_rs], "PnL_Pct": [pnl_pct]})
                                    df_closed = pd.concat([df_closed, new_closed_row], ignore_index=True)
                                    save_closed_trades(df_closed)
                                    df_port_saved = df_port_saved.copy()
                                    if sell_qty == current_qty: df_port_saved = df_port_saved[df_port_saved['Symbol'] != sell_sym]
                                    else: df_port_saved.loc[df_port_saved['Symbol'] == sell_sym, 'Quantity'] = current_qty - sell_qty
                                    save_portfolio(df_port_saved)
                                    fetch_all_data.clear()
                                    st.rerun()

                        with st.expander("📜 View Trade Book (Closed P&L Ledger)", expanded=False):
                            df_closed_view = load_closed_trades()
                            st.markdown(render_closed_trades_table(df_closed_view), unsafe_allow_html=True)
                            if not df_closed_view.empty:
                                st.download_button("📥 Download Trade Book (CSV)", data=df_closed_view.to_csv(index=False).encode('utf-8'), file_name="trade_book.csv", mime="text/csv")
                                st.markdown("<hr style='border-color:#30363d; margin-top:15px;'>", unsafe_allow_html=True)
                                st.markdown("<p style='font-size:12px; color:#ffd700;'>✏️ <b>Edit / Delete Closed Trades:</b> (రో ని సెలెక్ట్ చేసి Delete నొక్కండి, తర్వాత Save నొక్కండి)</p>", unsafe_allow_html=True)
                                edited_closed_df = st.data_editor(
                                    df_closed_view, width="stretch", hide_index=True,
                                    num_rows="dynamic", key="tradebook_editor"
                                )
                                if st.button("💾 Save Trade Book Changes", width="stretch", key="save_tb"):
                                    save_closed_trades(edited_closed_df)
                                    st.success("✅ Trade Book అప్డేట్ అయ్యింది!")
                                    time.sleep(1)
                                    st.rerun()

                elif view_mode == "Heat Map":
                    map_sort_key = "W_C" if chart_timeframe == "Weekly Chart" else "Day_C"
                    if not df_indices.empty and watchlist_mode != "Commodity 🛢️":
                        html_idx = '<div class="heatmap-grid">'
                        for _, row in df_indices.iterrows():
                            pct_val = float(row.get('W_C', row['Day_C'])) if chart_timeframe == "Weekly Chart" else float(row['Day_C'])
                            bg = "bear-card" if (row['T'] == "INDIA VIX" and pct_val > 0) else ("bull-card" if pct_val > 0 else "neut-card")
                            if row['T'] != "INDIA VIX" and pct_val < 0: bg = "bear-card"
                            html_idx += f'<a href="https://in.tradingview.com/chart/?symbol={TV_INDICES_URL.get(row["Fetch_T"])}" target="_blank" class="stock-card {bg}"><div class="t-score">IDX</div><div class="t-name">{row["T"]}</div><div class="t-price">{row["P"]:.2f}</div><div class="t-pct">{pct_val:+.2f}%</div></a>'
                        st.markdown(html_idx + '</div><hr class="custom-hr">', unsafe_allow_html=True)

                    if not df_sectors.empty and watchlist_mode != "Commodity 🛢️":
                        df_sectors_hm = df_sectors.sort_values(by=map_sort_key, ascending=False)
                        html_sec = '<div class="heatmap-grid">'
                        for _, row in df_sectors_hm.iterrows():
                            pct_val = float(row.get('W_C', row['Day_C'])) if chart_timeframe == "Weekly Chart" else float(row['Day_C'])
                            bg = card_bg_class(pct_val)
                            html_sec += f'<a href="https://in.tradingview.com/chart/?symbol={TV_SECTOR_URL.get(row["Fetch_T"], "")}" target="_blank" class="stock-card {bg}"><div class="t-score" style="color:#00BFFF;">SEC</div><div class="t-name">{row["T"]}</div><div class="t-price">{row["P"]:.2f}</div><div class="t-pct">{pct_val:+.2f}%</div></a>'
                        st.markdown(html_sec + '</div><hr class="custom-hr">', unsafe_allow_html=True)

                    if not df_stocks_display.empty:
                        if watchlist_mode in ["Swing Trading 📈", "Legendary Strategy 🏆", "Day Trading Stocks 🚀"] or "AI Predictions" in watchlist_mode:
                            df_sell = df_stocks_display[df_stocks_display['Strategy_Icon'].str.contains('🔴|SELL|DOWN|Stage 4|🩸', na=False)]
                            df_buy = df_stocks_display[~df_stocks_display['Strategy_Icon'].str.contains('🔴|SELL|DOWN|Stage 4|🩸', na=False)]
                        else:
                            df_buy = df_stocks_display[df_stocks_display[sort_key] >= 0]
                            df_sell = df_stocks_display[df_stocks_display[sort_key] < 0]

                        for df_sec, title, col in [(df_buy, f"🟢 POSITIVE / BUY ({watchlist_mode})", "#3fb950"), (df_sell, f"🔴 NEGATIVE / SELL ({watchlist_mode})", "#f85149")]:
                            if not df_sec.empty:
                                st.markdown(f"<div style='font-size:15px; font-weight:bold; margin: 10px 0 4px 0; color:{col};'>{title}</div>", unsafe_allow_html=True)
                                html_stk = '<div class="heatmap-grid">'
                                for _, row in df_sec.iterrows():
                                    pct_val = float(row.get('W_C', row['Day_C'])) if chart_timeframe == "Weekly Chart" else float(row['Day_C'])
                                    bg = card_bg_class(pct_val)
                                    pb_val = row.get('Pullback_52W', 0)
                                    pb_html = f" | <span style='color:#FFD700; font-size:10px;'>📉-{pb_val:.0f}%</span>" if pb_val >= 3.0 else ""
                                    html_stk += f'<a href="https://in.tradingview.com/chart/?symbol=NSE:{row["T"]}" target="_blank" class="stock-card {bg}"><div class="t-score">⭐{int(row["S"])}</div><div class="t-name">{row["T"]}</div><div class="t-price">{row["P"]:.2f}</div><div class="t-pct">{pct_val:+.2f}%{pb_html}</div></a>'
                                st.markdown(html_stk + '</div>', unsafe_allow_html=True)

                        st.markdown("<br>", unsafe_allow_html=True)
                        if "AI Predictions" in watchlist_mode:
                            with st.expander("🤖 View AI Predictive Radar (Probability Based)", expanded=True):
                                st.markdown(render_highscore_terminal_table(df_stocks_display), unsafe_allow_html=True)
                        elif watchlist_mode in ["Swing Trading 📈", "Legendary Strategy 🏆"]:
                            with st.expander(f"🌊 View {watchlist_mode} Radar (Ranked Table)", expanded=True):
                                st.markdown(render_swing_terminal_table(df_stocks_display), unsafe_allow_html=True)
                        elif watchlist_mode in ["High Score Stocks 🔥", "Day Trading Stocks 🚀"]:
                            with st.expander("🔥 View Day Trading Radar (Ranked Table)", expanded=True):
                                st.markdown(render_highscore_terminal_table(df_stocks_display), unsafe_allow_html=True)
                        elif watchlist_mode != "Commodity 🛢️":
                            with st.expander("🎯 View Trading Levels (Targets & Stop Loss)", expanded=True):
                                st.markdown(render_levels_table(df_stocks_display), unsafe_allow_html=True)
                    else:
                        st.info("No items found.")

                else:
                    if search_stock != "-- None --" and not df_live[df_live['T'] == search_stock].empty:
                        render_chart_grid(pd.DataFrame([df_live[df_live['T'] == search_stock].iloc[0]]), True, "search", chart_timeframe, chart_dict_to_use, show_crosshair, show_vol)
                        st.markdown("<hr class='custom-hr'>", unsafe_allow_html=True)

                    if watchlist_mode not in ["My Portfolio 💼", "Commodity 🛢️"]:
                        with st.expander("🌍 Global & Sectoral Indices Charts (Click to Expand / Minimize)", expanded=False):
                            render_chart_grid(df_indices, True, "idx", chart_timeframe, chart_dict_to_use, show_crosshair, show_vol)
                            show_sec_charts = st.toggle("📊 Show Sectoral Indices Charts", value=False)
                            if show_sec_charts and not df_sectors.empty:
                                render_chart_grid(df_sectors, True, "sec", chart_timeframe, chart_dict_to_use, show_crosshair, show_vol, is_sector=True)
                                if st.session_state.get('active_sec'):
                                    st.markdown(f"<div style='font-size:15px; font-weight:bold; margin:8px 0 4px 0; color:#ffd700;'>🌟 Top 6 Active Movers in {st.session_state.active_sec}</div>", unsafe_allow_html=True)
                                    sec_stock_names = TOP_SECTOR_STOCKS.get(st.session_state.active_sec, [])
                                    sec_df = df_stocks[df_stocks['T'].isin(sec_stock_names)].copy()
                                    if not sec_df.empty:
                                        render_chart_grid(sec_df.head(6), True, "sec_top6", chart_timeframe, chart_dict_to_use, show_crosshair, show_vol)

                        for _k_tr in [k for k, v in _SS.get('chart_trades', {}).items() if v.get('mode') == '🎯 90%+ Optimal Entry']:
                         _SS['chart_trades'].pop(_k_tr, None)
                        for _pk in _all_locked_alerts:
                            _psym = _pk.get('sym', '')
                            _pft = _pk.get('ft', f"{_psym}.NS")
                            _df_5m_p = processed_charts.get(_pft, pd.DataFrame())
                            if (_df_5m_p is None or _df_5m_p.empty) and _pft in _SS.get('5m_store', {}):
                                _df_5m_p = _fix_ist_df(process_5m_data(_SS['5m_store'][_pft]))
                            if not _psym or _df_5m_p is None or _df_5m_p.empty:
                                continue

                            _opt_e = float(_pk.get('opt_entry', _pk.get('ltp', 0.0)))
                            _sl_e = float(_pk.get('sl', 0.0))
                            _tg_e = float(_pk.get('tg', 0.0))
                            _ltp_e = float(_pk.get('ltp', _opt_e))
                            _rr_e = _pk.get('rr', round(abs(_tg_e - _opt_e) / max(abs(_opt_e - _sl_e), 0.01), 1))
                            _enote = _pk.get('entry_note', f"{_pk.get('side', 'BUY')} @ ₹{_opt_e:.2f}")

                            
                            _b_col = "#22c55e" if _pk.get('side') == "BUY" else "#ef4444"

                            # 📈 SVG Mini-Chart విత్ Entry (Blue), SL (Red), Take Profit (Green) లైన్స్
                            _d_sub = _df_5m_p.dropna(subset=['Open', 'High', 'Low', 'Close']).copy()
                            _sess_id = (_d_sub.index.to_series().diff() > pd.Timedelta(minutes=120)).cumsum()
                            _d_sub = _d_sub[_sess_id == _sess_id.iloc[-1]].tail(75).copy()
                            if not _d_sub.empty:
                                _d_sub['VWAP'] = _d_sub['VWAP'] if 'VWAP' in _d_sub.columns else ((_d_sub['High'] + _d_sub['Low'] + _d_sub['Close']) / 3.0).expanding().mean()
                                _d_sub['EMA_10'] = _d_sub['EMA_10'] if 'EMA_10' in _d_sub.columns else _d_sub['Close'].ewm(span=10, adjust=False).mean()
                                _y_min = min(float(_d_sub['Low'].min()), _opt_e, _sl_e, _tg_e)
                                _y_max = max(float(_d_sub['High'].max()), _opt_e, _sl_e, _tg_e)
                                _y_rng = max(_y_max - _y_min, _ltp_e * 0.003)
                                _y_lo, _y_hi = _y_min - _y_rng * 0.12, _y_max + _y_rng * 0.12
                                _W, _H = 680, 210
                                _pt, _pb = 10, 185
                                _nb = len(_d_sub)
                                _sx = (_W - 70) / max(_nb, 1)
                                _bw = max(2.5, min(7.0, _sx * 0.68))

                                def _py(v):
                                    return round(_pb - ((float(v) - _y_lo) / (_y_hi - _y_lo)) * (_pb - _pt), 1)

                                _svg_parts = []
                                _vw_pts, _em_pts = [], []
                                for _i in range(_nb):
                                    _cx = round(10 + _i * _sx + _sx * 0.5, 1)
                                    _ov, _hv, _lv, _cv = float(_d_sub['Open'].iloc[_i]), float(_d_sub['High'].iloc[_i]), float(_d_sub['Low'].iloc[_i]), float(_d_sub['Close'].iloc[_i])
                                    _cc = "#2ea043" if _cv >= _ov else "#da3633"
                                    _yh, _yl, _yo, _yc = _py(_hv), _py(_lv), _py(_ov), _py(_cv)
                                    _svg_parts.append(f"<line x1='{_cx}' y1='{_yh}' x2='{_cx}' y2='{_yl}' stroke='{_cc}' stroke-width='1.2'/>")
                                    _svg_parts.append(f"<rect x='{round(_cx - _bw/2, 1)}' y='{min(_yo, _yc)}' width='{round(_bw, 1)}' height='{max(1.5, abs(_yc - _yo))}' fill='{_cc}'/>")
                                    _vw_pts.append(f"{_cx},{_py(float(_d_sub['VWAP'].iloc[_i]))}")
                                    _em_pts.append(f"{_cx},{_py(float(_d_sub['EMA_10'].iloc[_i]))}")

                                _svg_parts.append(f"<polyline fill='none' stroke='#FFD700' stroke-width='1.5' stroke-dasharray='3,3' points='{' '.join(_vw_pts)}'/>")
                                _svg_parts.append(f"<polyline fill='none' stroke='#00BFFF' stroke-width='1.4' stroke-dasharray='5,3' points='{' '.join(_em_pts)}'/>")

                                # 🔵 Entry Line, 🛑 SL Line, 🎯 Take Profit Line
                                for _lp, _lcol, _llbl in [
                                    (_opt_e, "#38bdf8", f"BUY/SELL ₹{_opt_e:.1f}"),
                                    (_sl_e, "#ef4444", f"SL ₹{_sl_e:.1f}"),
                                    (_tg_e, "#22c55e", f"TGT ₹{_tg_e:.1f}")
                                ]:
                                    _ly = _py(_lp)
                                    _svg_parts.append(f"<line x1='8' y1='{_ly}' x2='{_W - 8}' y2='{_ly}' stroke='{_lcol}' stroke-width='1.6' stroke-dasharray='5,3'/>")
                                    _svg_parts.append(f"<rect x='{_W - 115}' y='{_ly - 8}' width='110' height='15' rx='3' fill='{_lcol}'/><text x='{_W - 60}' y='{_ly + 3}' fill='#000000' font-size='9.5' font-family='monospace' font-weight='bold' text-anchor='middle'>{_llbl}</text>")

                                _custom_svg = f"<svg width='100%' height='{_H}' viewBox='0 0 {_W} {_H}' preserveAspectRatio='none' style='background:#0b0e14;border:1px solid #30363d;border-radius:6px;display:block;'>{''.join(_svg_parts)}</svg>"
                            else:
                                _custom_svg = ""

                            st.markdown(
                                f"""
                                <div id="sniper-mini-box-{_psym}" class="sniper-5m-mini-container"
                                     style="display:none;background:#0d1117;border:2px solid {_b_col};border-radius:10px;padding:10px 14px;margin:8px 0 12px 0;box-shadow:0 8px 24px rgba(0,0,0,0.7);">
                                    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;border-bottom:1px solid #21262d;padding-bottom:6px;flex-wrap:wrap;gap:6px;">
                                        <div>
                                            <span style="font-size:15px;font-weight:900;color:#ffd700;">🎯 5m High-Probability Setup: {_psym} ({_pk.get('side', 'BUY')}) — Prob: {_pk.get('prob', 90)}%</span><br>
                                            <span style="font-size:12px;color:#c9d1d9;">⚡ <b>Strategies:</b> {_pk.get('strats', '')} &nbsp;|&nbsp; 💡 <b>Optimal Zone:</b> {_enote}</span>
                                        </div>
                                        <div style="display:flex;gap:8px;align-items:center;font-family:monospace;font-size:12.5px;flex-wrap:wrap;">
                                            <span style="background:#1e293b;color:#38bdf8;padding:3px 8px;border-radius:5px;border:1px solid #38bdf8;"><b>🔵 ENTRY:</b> ₹{_opt_e:.2f}</span>
                                            <span style="background:#1e293b;color:#f87171;padding:3px 8px;border-radius:5px;border:1px solid #f87171;"><b>🛑 SL:</b> ₹{_sl_e:.2f}</span>
                                            <span style="background:#1e293b;color:#4ade80;padding:3px 8px;border-radius:5px;border:1px solid #4ade80;"><b>🎯 TAKE PROFIT:</b> ₹{_tg_e:.2f} (1:{_rr_e} RR)</span>
                                            <a href="?grid_sym={_pft}" target="_self" style="background:#2563eb;color:#fff;padding:3px 9px;border-radius:5px;font-weight:bold;text-decoration:none;">🖥️ Open Pro Grid</a>
                                            <span class="sniper-mini-hide-btn" style="cursor:pointer;background:#dc2626;color:#fff;padding:3px 9px;border-radius:5px;font-weight:bold;">✖ Hide</span>
                                        </div>
                                    </div>
                                    {_custom_svg}
                                </div>
                                """,
                                unsafe_allow_html=True
                            )

                    pinned_df = df_live[
                        df_live['Fetch_T'].isin(st.session_state.pinned_stocks)
                    ].copy()
                    _exclude_fts = set(pinned_df['Fetch_T'].tolist())
                    if search_stock != '-- None --':
                      _exclude_fts.add(f'{search_stock}.NS')
                    unpinned_df = (
                        df_stocks_display[
                            ~df_stocks_display['Fetch_T'].isin(_exclude_fts)
                        ].drop_duplicates(subset=['T'], keep='first')
                        if not df_stocks_display.empty
                        else pd.DataFrame()
                    )

                    if not pinned_df.empty and watchlist_mode != "My Portfolio 💼":
                        st.markdown("<div style='font-size:15px; font-weight:bold; margin:6px 0 4px 0; color:#ffd700;'>📌 Pinned Priority Charts</div>", unsafe_allow_html=True)
                        render_chart_grid(pinned_df, True, "pin", chart_timeframe, chart_dict_to_use, show_crosshair, show_vol)
                        st.markdown("<hr class='custom-hr'>", unsafe_allow_html=True)

                    if watchlist_mode == "My Portfolio 💼":
                        if not df_stocks_display.empty:
                            st.markdown("<div style='font-size:15px; font-weight:bold; margin-bottom:4px; color:#00BFFF;'>📈 My Portfolio Stock Charts</div>", unsafe_allow_html=True)
                            render_chart_grid(df_stocks_display, True, "port_only_charts", chart_timeframe, chart_dict_to_use, show_crosshair, show_vol)
                        else:
                            st.info("ℹ️ Portfolio is empty.")
                    elif not unpinned_df.empty:
                        if "AI Predictions" in watchlist_mode or watchlist_mode in ["Swing Trading 📈", "Legendary Strategy 🏆", "Day Trading Stocks 🚀"]:
                            df_sell_chart = unpinned_df[unpinned_df['Strategy_Icon'].str.contains('🔴|SELL|DOWN|Stage 4|🩸|52WL', na=False)].head(24)
                            df_buy_chart = unpinned_df[~unpinned_df['Strategy_Icon'].str.contains('🔴|SELL|DOWN|Stage 4|🩸|52WL', na=False)].head(24)
                        else:
                            df_buy_chart = unpinned_df[unpinned_df[sort_key] >= 0].head(32)
                            df_sell_chart = unpinned_df[unpinned_df[sort_key] < 0].head(32)

                        # 🔥 LIVE పక్కన SELL ఉంటే SELL చార్ట్స్ పైన & BUY చార్ట్స్ కింద; BUY ఉంటే BUY చార్ట్స్ పైన & SELL చార్ట్స్ కింద
                        if _mkt_side == "SELL":
                            _chart_sections = [
                                (df_sell_chart, f"🔴 NEGATIVE / SELL ({watchlist_mode})", "#f85149", "main_sell"),
                                (df_buy_chart, f"🟢 POSITIVE / BUY ({watchlist_mode})", "#3fb950", "main_buy")
                            ]
                        else:
                            _chart_sections = [
                                (df_buy_chart, f"🟢 POSITIVE / BUY ({watchlist_mode})", "#3fb950", "main_buy"),
                                (df_sell_chart, f"🔴 NEGATIVE / SELL ({watchlist_mode})", "#f85149", "main_sell")
                            ]

                        for _sec_idx, (_df_c_sec, _sec_title, _sec_col, _sec_key) in enumerate(_chart_sections):
                            if not _df_c_sec.empty:
                                _top_m = "6px" if _sec_idx == 0 else "14px"
                                st.markdown(f"<div style='font-size:15px; font-weight:bold; margin:{_top_m} 0 4px 0; color:{_sec_col};'>{_sec_title}</div>", unsafe_allow_html=True)
                                render_chart_grid(_df_c_sec, True, _sec_key, chart_timeframe, chart_dict_to_use, show_crosshair, show_vol)
                    elif df_stocks_display.empty:
                        st.info("ℹ️ No stocks matched this strategy's strict criteria at the moment. (ఏ స్టాక్స్ ఈ కండిషన్స్ ని మ్యాచ్ చేయలేదు)")

                # =========================================================
                # --- 📚 STRATEGY HELP GUIDE IN TELUGU (DYNAMIC) ---
                # =========================================================
                if "AI Predictions" in watchlist_mode or watchlist_mode == "Day Trading Stocks 🚀":
                    st.markdown("<hr style='border-color:#30363d; margin-top:20px;'>", unsafe_allow_html=True)
                    with st.expander("📚 ఈ డే ట్రేడింగ్ స్ట్రాటజీలను ఎలా వాడాలి? (Telugu Day Trading Guide)", expanded=False):
                        st.markdown("""
                        <div style='background-color:#161b22; padding:15px; border-radius:10px; border: 1px solid #30363d;'>
                        <h4 style='color:#00BFFF; margin-top:0px;'>🤖 AI Predictions Core Logic</h4>
                        <p style='color:#c9d1d9; font-size:14px; margin-bottom:15px;'>ఆల్గారిథమ్ వాల్యూమ్, VWAP దూరం, బుల్స్/బేర్స్ పవర్ (Bulls Power > 80), మరియు ఓపెన్=లో (O=L) లాంటి కండిషన్స్ ని చెక్ చేసి లైవ్ లో ఒక స్కోర్ ఇస్తుంది. ఈ స్కోర్ 70% దాటితేనే "🚀 AI PREDICTS: UP" లేదా "🩸 AI PREDICTS: DOWN" అని చూపిస్తుంది.</p>

                        <h4 style='color:#3fb950; margin-top:15px;'>1. 🔥 First Hour Vol Breakout (ORB+VWAP)</h4>
                        <ul style='color:#c9d1d9; font-size:14px;'>
                            <li><b>ఎప్పుడు వాడాలి:</b> మార్నింగ్ 9:30 AM నుండి 10:30 AM మధ్యలో.</li>
                            <li><b>లాజిక్ & ఎంట్రీ:</b> స్టాక్ కచ్చితంగా VWAP పైన ఉండాలి. ఉదయం ఓపెన్ అయిన ప్రైస్ కిందకి పడకుండా (Open Drive) పైకి వెళ్తూ, 1.5 రెట్ల (1.5x) వాల్యూమ్ తో బ్రేక్అవుట్ ఇస్తుంటే కొనాలి. VWAP కింద స్టాప్ లాస్.</li>
                        </ul>

                        <h4 style='color:#FFD700; margin-top:15px;'>2. ⚡ Sudden VWAP Cross (Any Time)</h4>
                        <ul style='color:#c9d1d9; font-size:14px;'>
                            <li><b>ఎప్పుడు వాడాలి:</b> రోజంతా ఎప్పుడైనా (ముఖ్యంగా మధ్యాహ్నం 1:00 PM తర్వాత బెస్ట్).</li>
                            <li><b>లాజిక్ & ఎంట్రీ:</b> అప్పటిదాకా VWAP కింద నెగటివ్ లో ఉన్న స్టాక్, సడెన్ గా పెద్ద వాల్యూమ్ తో (>= 1.3x) ఒకే 5-నిమిషాల క్యాండిల్ లో VWAP ని కింద నుండి పైకి క్రాస్ చేస్తే కొనాలి. క్రాస్ చేసిన క్యాండిల్ కిందే స్టాప్ లాస్.</li>
                        </ul>

                        <h4 style='color:#FF8C00; margin-top:15px;'>3. 🧲 Intraday Dip & Support Bounce</h4>
                        <ul style='color:#c9d1d9; font-size:14px;'>
                            <li><b>ఎప్పుడు వాడాలి:</b> మార్నింగ్ పెరిగి కాస్త వెనక్కి తగ్గినప్పుడు (Low Risk Entry కోసం).</li>
                            <li><b>లాజిక్ & ఎంట్రీ:</b> డే హై నుండి స్టాక్ 1% నుండి 3% వరకు పడి, కరెక్ట్ గా VWAP లైన్ లేదా 10-EMA లైన్ దగ్గర సపోర్ట్ తీసుకుని గ్రీన్ క్యాండిల్ వేస్తూ బౌన్స్ అవుతుంటే కొనాలి. సపోర్ట్ కిందే స్టాప్ లాస్.</li>
                        </ul>

                        <h4 style='color:#d29922; margin-top:15px;'>4. 💥 Inside Bar Vol Breakout (NR7)</h4>
                        <ul style='color:#c9d1d9; font-size:14px;'>
                            <li><b>ఎప్పుడు వాడాలి:</b> మొమెంటం బ్రేక్అవుట్స్ క్యాచ్ చేయడానికి.</li>
                            <li><b>లాజిక్ & ఎంట్రీ:</b> నిన్న ఒకే చిన్న రేంజ్ లో కదలకుండా ఉన్న (Inside Bar / Narrow Range) స్టాక్, ఈరోజు ఆ రేంజ్ ని వాల్యూమ్ తో బ్రేక్ చేస్తుంటే బ్రేక్అవుట్ ఎంట్రీ తీసుకోవాలి.</li>
                        </ul>

                        <h4 style='color:#2ea043; margin-top:15px;'>5. 🚀 Gap & Go (Open = Low)</h4>
                        <ul style='color:#c9d1d9; font-size:14px;'>
                            <li><b>ఎప్పుడు వాడాలి:</b> స్ట్రాంగ్ పాజిటివ్ ట్రెండ్ ఉన్న రోజుల్లో.</li>
                            <li><b>లాజిక్ & ఎంట్రీ:</b> గ్యాప్ అప్ తో ఓపెన్ అయిన స్టాక్, ఆ ఓపెన్ ప్రైస్ నే కనిష్టంగా (Open = Low) మార్చుకుని కిందకి రాకుండా పైకే వెళ్తుంటే ఈ స్కానర్ చూపిస్తుంది. ఈ స్టాక్స్ రోజంతా ట్రెండింగ్ లో ఉంటాయి.</li>
                        </ul>
                        </div>
                        """, unsafe_allow_html=True)

                elif watchlist_mode == "Legendary Strategy 🏆" or watchlist_mode == "Swing Trading 📈":
                    st.markdown("<hr style='border-color:#30363d; margin-top:20px;'>", unsafe_allow_html=True)
                    with st.expander("📚 ఈ స్వింగ్ ట్రేడింగ్ స్ట్రాటజీలను ఎలా వాడాలి? (Telugu Swing Trading Guide)", expanded=False):
                        st.markdown("""
                        <div style='background-color:#161b22; padding:15px; border-radius:10px; border: 1px solid #30363d;'>
                        <h4 style='color:#00BFFF; margin-top:0px;'>1. 👑 King Strategy (SMA Bounce)</h4>
                        <ul style='color:#c9d1d9; font-size:14px;'>
                            <li><b>ఎప్పుడు వాడాలి:</b> మంచి క్వాలిటీ స్టాక్స్ ని తక్కువ ధరకు (Buy on Dips) కొనేందుకు.</li>
                            <li><b>లాజిక్ & ఎంట్రీ:</b> లాంగ్ టర్మ్ ట్రెండ్ (50 SMA > 150 SMA > 200 SMA) పైన ఉండాలి. స్టాక్ పడుతూ వచ్చి 50 లేదా 150 SMA దగ్గర సపోర్ట్ తీసుకుని 1.2x వాల్యూమ్ తో బౌన్స్ అయితే కొనాలి.</li>
                        </ul>

                        <h4 style='color:#3fb950; margin-top:15px;'>2. 📈 Minervini Trend Template & Strict VCP</h4>
                        <ul style='color:#c9d1d9; font-size:14px;'>
                            <li><b>ఎప్పుడు వాడాలి:</b> పక్కా అప్‌ట్రెండ్ లో కన్సాలిడేట్ అవుతున్న స్టాక్స్ పట్టుకునేందుకు.</li>
                            <li><b>లాజిక్ & ఎంట్రీ:</b> 50 SMA > 150 SMA > 200 SMA ఉండాలి, 200 SMA పైకి వంగి ఉండాలి. ధర 52W Low కంటే 30% పైన మరియు 52W High కి 25% లోపలే ఉండాలి.</li>
                        </ul>

                        <h4 style='color:#FFD700; margin-top:15px;'>3. 📦 Nicolas Darvas & Modified Box</h4>
                        <ul style='color:#c9d1d9; font-size:14px;'>
                            <li><b>ఎప్పుడు వాడాలి:</b> 20-రోజుల బాక్స్ బ్రేక్అవుట్ దగ్గర కొనేందుకు (Buy High, Sell Higher).</li>
                            <li><b>లాజిక్ & ఎంట్రీ:</b> ధర 50 SMA పైన ఉండి, గత 20 రోజుల బాక్స్ రేంజ్ పై భాగాన్ని (Box Top) 1.5x వాల్యూమ్ తో బ్రేక్ చేస్తే కొనాలి.</li>
                        </ul>

                        <h4 style='color:#FF8C00; margin-top:15px;'>4. 🧲 The 20-EMA Holy Grail Pullback</h4>
                        <ul style='color:#c9d1d9; font-size:14px;'>
                            <li><b>ఎప్పుడు వాడాలి:</b> వేగంగా పెరుగుతున్న స్టాక్స్ కొద్దిగా పుల్ బ్యాక్ ఇచ్చినప్పుడు.</li>
                            <li><b>లాజిక్ & ఎంట్రీ:</b> ట్రెండ్ బాగుండి (Price > 50 SMA > 150 SMA), రీసెంట్ గా పడి <b>20-Day EMA</b> సపోర్ట్ ని టచ్ చేసి ఈరోజు గ్రీన్ క్యాండిల్ తో బౌన్స్ ఇస్తుంటే క్యాచ్ చేయాలి.</li>
                        </ul>

                        <h4 style='color:#d29922; margin-top:15px;'>5. 💥 Dan Zanger (Volume Explosion)</h4>
                        <ul style='color:#c9d1d9; font-size:14px;'>
                            <li><b>ఎప్పుడు వాడాలి:</b> సడెన్ గా ఇన్‌స్టిట్యూషన్స్ ఎంటర్ అయిన స్టాక్స్ పసిగట్టేందుకు.</li>
                            <li><b>లాజిక్ & ఎంట్రీ:</b> వాల్యూమ్ డ్రై అయిపోయి ప్రశాంతంగా ఉన్న స్టాక్ లో, ఈరోజు సడెన్ గా <b>2.0 రెట్ల (2.0x) వాల్యూమ్</b> తో పేలి 20-రోజుల బాక్స్ బ్రేక్అవుట్ ఇచ్చి క్యాండిల్ టాప్ 20% లో క్లోజ్ అయితే ఎంటర్ అవ్వాలి.</li>
                        </ul>

                        <h4 style='color:#f85149; margin-top:15px;'>6. 📉 RSI(2) Mean Reversion (Larry Connors)</h4>
                        <ul style='color:#c9d1d9; font-size:14px;'>
                            <li><b>ఎప్పుడు వాడాలి:</b> ఫాస్ట్ స్వింగ్స్ కోసం (2-5 రోజుల ట్రేడ్).</li>
                            <li><b>లాజిక్ & ఎంట్రీ:</b> 200 SMA పైన అప్‌ట్రెండ్ లో ఉన్న స్టాక్, సడెన్ సెల్లింగ్ వల్ల <b>2-Period RSI <= 10</b> కి పడిపోయి ఈరోజు గ్రీన్ క్యాండిల్ వేస్తుంటే కొనాలి.</li>
                        </ul>

                        <h4 style='color:#a371f7; margin-top:15px;'>7. 📈 Stan Weinstein (Stage 2 Uptrend)</h4>
                        <ul style='color:#c9d1d9; font-size:14px;'>
                            <li><b>ఎప్పుడు వాడాలి:</b> బేస్ నుండి కొత్త బుల్ రన్ (Stage 2) ప్రారంభమయ్యే స్టాక్స్ కోసం.</li>
                            <li><b>లాజిక్ & ఎంట్రీ:</b> ధర 150-Day SMA (30-Week MA) పైన ఉండాలి, 150 SMA పైకి స్లోప్ అవుతూ ఉండాలి.</li>
                        </ul>
                        </div>
                        """, unsafe_allow_html=True)

render_live_ui()
