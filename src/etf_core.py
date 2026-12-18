import os
import io
import json
import warnings
from datetime import datetime, timedelta
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
import pandas as pd
import numpy as np
import duckdb
from weasyprint import HTML

warnings.filterwarnings('ignore')


class NSEFullBhavcopyArchiver:
    def __init__(self, archive_dir="data/nse_full_bhavcopy"):
        self.archive_dir = archive_dir
        os.makedirs(self.archive_dir, exist_ok=True)
        
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.5",
            "Referer": "https://www.nseindia.com/all-reports"
        })
        
        retry = Retry(connect=3, backoff_factor=1, status_forcelist=[403, 429, 500, 502, 503, 504])
        adapter = HTTPAdapter(max_retries=retry)
        self.session.mount('http://', adapter)
        self.session.mount('https://', adapter)

    def _establish_cookies(self):
        try:
            self.session.get("https://www.nseindia.com", timeout=10)
        except Exception:
            pass

    def download_full_bhavcopy(self, target_date):
        date_str = target_date.strftime("%d%m%Y")
        filename = f"sec_bhavdata_full_{date_str}.csv"
        filepath = os.path.join(self.archive_dir, filename)
        
        if os.path.exists(filepath):
            return filepath
            
        url = f"https://nsearchives.nseindia.com/products/content/{filename}"
        self._establish_cookies()

        try:
            response = self.session.get(url, timeout=15)
            if response.status_code == 404:
                return None
            response.raise_for_status()

            with open(filepath, 'wb') as f:
                f.write(response.content)
            print(f"[+] Downloaded from NSE: {filename}")
            return filepath
        except requests.exceptions.RequestException:
            return None


class ETFSystem:
    def __init__(self, db_path="data/etf_market_data.duckdb"):
        self.capital_per_trade = 5000
        self.max_capital = 200000
        self.db_path = db_path
        
        # Strategy Exit Parameters (Single Source of Truth)
        self.target_profit_pct = 0.12   # Change to 0.12 if you want a 12% target
        self.min_hold_days = 60
        self.max_loss_hold_days = 120
        
        os.makedirs(os.path.dirname(self.db_path) if os.path.dirname(self.db_path) else '.', exist_ok=True)
        
        self.db_conn = duckdb.connect(self.db_path)
        self._init_db()
        self.archiver = NSEFullBhavcopyArchiver()

    def _init_db(self):
        self.db_conn.execute("""
            CREATE TABLE IF NOT EXISTS etf_data (
                Ticker VARCHAR, Date TIMESTAMP, Open DOUBLE, High DOUBLE, Low DOUBLE, Close DOUBLE, Deliv_Per DOUBLE, Volume DOUBLE,
                UNIQUE(Ticker, Date)
            )
        """)
        self.db_conn.execute("""
            CREATE TABLE IF NOT EXISTS etf_active_trades (
                Ticker VARCHAR, Entry_Date DATE, Entry_Price DOUBLE, Initial_Quantity INTEGER, Quantity INTEGER, 
                Current_Stop DOUBLE, T1_Hit BOOLEAN, T2_Hit BOOLEAN, 
                Days_Held INTEGER, Status VARCHAR, Exit_Date DATE, Exit_Price DOUBLE, Realized_PnL DOUBLE,
                UNIQUE(Ticker, Entry_Date)
            )
        """)
        self.db_conn.execute("""
            CREATE TABLE IF NOT EXISTS etf_trade_tracking (
                Ticker VARCHAR, Tracking_Date DATE, Close_Price DOUBLE, ATR_14 DOUBLE, 
                Trailing_Stop DOUBLE, Note VARCHAR, UNIQUE(Ticker, Tracking_Date)
            )
        """)

    def get_etf_universe(self, force_refresh=False):
        cache_file = os.path.join("data", "nse_etf_cache.json")
        default_etfs = [
            "SENSEXIETF.NS", "INFRAIETF.NS", "TNIDETF.NS", "MOLOWVOL.NS", "HDFCSILVER.NS", 
            "ABSLBANETF.NS", "SILVERBEES.NS", "SILVERIETF.NS", "SBIETFQLTY.NS", "CONSUMIETF.NS", 
            "BANKIETF.NS", "HEALTHIETF.NS", "NIFTYQLITY.NS", "MOHEALTH.NS", "AXISHCETF.NS", 
            "HDFCLOWVOL.NS", "CONSUMBEES.NS", "GOLDBEES.NS", "AXISILVER.NS", "AUTOIETF.NS", 
            "HDFCMOMENT.NS", "SETFGOLD.NS", "ALPHAETF.NS", "QGOLDHALF.NS", "HDFCNIF100.NS", 
            "SILVER.NS", "UTINIFTETF.NS", "NIF100BEES.NS", "HDFCNEXT50.NS", "INFRABEES.NS", 
            "NEXT50IETF.NS", "MOM30IETF.NS", "GOLDIETF.NS", "JUNIORBEES.NS", "HDFCGOLD.NS", 
            "DIVOPPBEES.NS", "GOLDSHARE.NS", "NV20BEES.NS", "BSLNIFTY.NS", "HDFCBSE500.NS", 
            "QUAL30IETF.NS", "GOLDETF.NS", "ABSLNN50ET.NS", "ESILVER.NS", "NIFTYETF.NS", 
            "BSE500IETF.NS", "FINIETF.NS", "SENSEXETF.NS", "AXISGOLD.NS", "ICICIB22.NS", 
            "FMCGIETF.NS", "NIFTYBEES.NS", "MOM100.NS", "SETFNN50.NS", "PSUBNKBEES.NS", 
            "SBIETFIT.NS", "LOWVOLIETF.NS", "MIDCAPETF.NS", "AXISBNKETF.NS", "HEALTHY.NS", 
            "BANKETF.NS", "NIF100IETF.NS", "CPSEETF.NS", "ITETF.NS", "ITIETF.NS", 
            "BANKBEES.NS", "MON100.NS", "SETFNIFBK.NS", "MAKEINDIA.NS", "MONQ50.NS", 
            "AUTOBEES.NS", "MIDSELIETF.NS", "HDFCNIFTY.NS", "UTIBANKETF.NS", "PSUBNKIETF.NS", 
            "PVTBANIETF.NS", "UTINEXT50.NS", "HDFCSML250.NS", "TECH.NS", "NV20IETF.NS", 
            "MAHKTECH.NS", "BFSI.NS", "ALPL30IETF.NS", "NIFTYIETF.NS", "MONIFTY500.NS", 
            "SETFNIF50.NS", "COMMOIETF.NS", "MIDCAPIETF.NS", "BSLGOLDETF.NS", "MOVALUE.NS", 
            "MID150BEES.NS", "MOMOMENTUM.NS", "SILVERETF.NS", "ITBEES.NS", "MOMENTUM.NS", 
            "HNGSNGBEES.NS", "MASPTOP50.NS", "HDFCMID150.NS", "PHARMABEES.NS", "MAFANG.NS"
        ]

        min_valid_etfs = 20

        if os.path.exists(cache_file) and not force_refresh:
            try:
                with open(cache_file, 'r') as f:
                    cache_data = json.load(f)
                    cached_tickers = cache_data.get("tickers", [])
                    last_upd = datetime.fromisoformat(cache_data.get("last_updated", "2000-01-01"))
                    if (datetime.now() - last_upd) < timedelta(days=7) and len(cached_tickers) >= min_valid_etfs:
                        return cached_tickers
            except Exception:
                pass

        # Dedicated NSE ETF list (updated daily)
        url = "https://nsearchives.nseindia.com/content/equities/eq_etfseclist.csv"
        try:
            self.archiver._establish_cookies()
            response = self.archiver.session.get(url, timeout=10)
            response.raise_for_status()

            df = pd.read_csv(io.StringIO(response.text))
            df.columns = df.columns.str.strip()

            symbol_col = next((col for col in df.columns if col.upper() == 'SYMBOL'), None)

            if symbol_col:
                fresh_tickers = sorted({
                    f"{str(sym).strip()}.NS"
                    for sym in df[symbol_col].dropna()
                    if str(sym).strip()
                })
            else:
                fresh_tickers = []

            if len(fresh_tickers) < min_valid_etfs:
                print(f"[!] Warning: Unexpectedly small ETF list ({len(fresh_tickers)}). Reverting to default fallback list.")
                return default_etfs

            os.makedirs(os.path.dirname(cache_file), exist_ok=True)
            with open(cache_file, 'w') as f:
                json.dump({"last_updated": datetime.now().isoformat(), "tickers": fresh_tickers}, f, indent=4)
            return fresh_tickers

        except Exception as e:
            print(f"[!] Warning: Failed to fetch ETF list from NSE ({e}). Reverting to default fallback list.")
            return default_etfs

    def sync_etf_data(self, tickers, default_start="2024-01-01"):
        print("[i] Synchronizing ETF Database via Bhavcopy Archives...")
        res = self.db_conn.execute("SELECT MAX(Date) FROM etf_data").fetchone()
        last_db_date = res[0] if res and res[0] else None
        
        start_dt = pd.to_datetime(last_db_date) + timedelta(days=1) if last_db_date else pd.to_datetime(default_start)
        end_dt = pd.to_datetime(datetime.today().date())
        
        if start_dt > end_dt:
            print("[i] ETF Database is already up to date.")
            return

        date_range = pd.date_range(start=start_dt, end=end_dt, freq='B')
        ticker_set = set(tickers)
        total_synced_days = 0
        
        for dt in date_range:
            filepath = self.archiver.download_full_bhavcopy(dt)
            if not filepath: 
                continue
                
            try:
                df = pd.read_csv(filepath, skipinitialspace=True, low_memory=False)
                df.columns = df.columns.str.strip()
                
                df = df[df['SERIES'].str.strip().isin(['EQ', 'BE', 'SM'])]
                df['Ticker'] = df['SYMBOL'].str.strip() + '.NS'
                df = df[df['Ticker'].isin(ticker_set)]
                if df.empty: 
                    continue
                
                df['Date'] = pd.to_datetime(df['DATE1'].str.strip(), format='%d-%b-%Y')
                df['DELIV_PER'] = pd.to_numeric(df['DELIV_PER'], errors='coerce').fillna(0.0)
                
                if 'TTL_TRD_QNTY' in df.columns:
                    df['Volume'] = pd.to_numeric(df['TTL_TRD_QNTY'], errors='coerce').fillna(0.0)
                elif 'TOTTRDQTY' in df.columns:
                    df['Volume'] = pd.to_numeric(df['TOTTRDQTY'], errors='coerce').fillna(0.0)
                else:
                    df['Volume'] = 0.0
                
                insert_df = df[['Ticker', 'Date', 'OPEN_PRICE', 'HIGH_PRICE', 'LOW_PRICE', 'CLOSE_PRICE', 'DELIV_PER', 'Volume']].rename(
                    columns={'OPEN_PRICE': 'Open', 'HIGH_PRICE': 'High', 'LOW_PRICE': 'Low', 'CLOSE_PRICE': 'Close', 'DELIV_PER': 'Deliv_Per'}
                )

                self.db_conn.execute("""
                    INSERT INTO etf_data SELECT * FROM insert_df 
                    ON CONFLICT (Ticker, Date) DO UPDATE SET 
                    Open=EXCLUDED.Open, High=EXCLUDED.High, Low=EXCLUDED.Low, Close=EXCLUDED.Close, Deliv_Per=EXCLUDED.Deliv_Per, Volume=EXCLUDED.Volume
                """)
                total_synced_days += 1
            except Exception as e:
                print(f"[!] Error processing {filepath}: {e}")
                
        print(f"[+] Sync complete. Processed {total_synced_days} market sessions.")

    def get_ticker_data(self, ticker, start_date=None, end_date=None):
        q = f"SELECT * FROM etf_data WHERE Ticker = '{ticker}'"
        if start_date: 
            q += f" AND Date >= '{start_date}'"
        if end_date: 
            q += f" AND Date <= '{end_date} 23:59:59'"
        df = self.db_conn.execute(q + " ORDER BY Date").df()
        if not df.empty: 
            df.set_index('Date', inplace=True)
            df = df.dropna()
        return df

    def _calculate_indicators(self, df):
        if df.empty or len(df) < 31: 
            return df
            
        df['Prev_Close'] = df['Close'].shift(1)
        
        # Dip Buying Indicators
        df['Return_1d'] = (df['Close'] / df['Prev_Close']) - 1.0
        df['Return_30d'] = (df['Close'] / df['Close'].shift(30)) - 1.0
        
        # Placeholders to maintain database tracking schema
        df['ATR_14'] = 0.0
            
        return df

    def scan_market_radar(self, tickers):
        active_trades = self.db_conn.execute(
            "SELECT DISTINCT Ticker FROM etf_active_trades WHERE Status = 'Active' OR Exit_Date IS NULL"
        ).df()['Ticker'].tolist()
        
        ready = []
        
        for t in tickers:
            if t in active_trades:
                continue
                
            df = self._calculate_indicators(self.get_ticker_data(t))
            if len(df) < 31: 
                continue
            
            b0 = df.iloc[-1]
            sig_date = b0.name.strftime('%Y-%m-%d')
            
            # Rule 1: Last 30 days return <= -2.5%
            cond_30d = b0['Return_30d'] <= -0.025
            
            # Rule 2: Today's return is <= -1%
            cond_1d = b0['Return_1d'] <= -0.010
            
            # Rule 3: Volume > 5 Lakhs
            cond_vol = b0['Volume'] > 500000
            
            if cond_30d and cond_1d and cond_vol:
                ready.append({
                    'Ticker': t, 
                    'Signal_Date': sig_date, 
                    'Status': 'Confirmed', 
                    'Close': round(b0['Close'], 2), 
                    'Return_1d_%': round(b0['Return_1d'] * 100, 2),
                    'Return_30d_%': round(b0['Return_30d'] * 100, 2),
                    'Volume': int(b0['Volume']),
                    'Init_Stop': 0.0
                })

        ready_df = pd.DataFrame(ready)
        
        if not ready_df.empty:
            # Sort ascending by Return_30d_% (Max negative return at the top)
            ready_df = ready_df.sort_values(by='Return_30d_%', ascending=True)
            ready_df['Action'] = 'EXECUTE BUY'
            # Select only the top 1 ETF
            ready_df = ready_df.head(1)

        return ready_df, pd.DataFrame(), pd.DataFrame()

    def process_trade_manager(self, tracking_date):
        tracking_date_obj = pd.to_datetime(tracking_date, dayfirst=True)
        tracking_date_str = tracking_date_obj.strftime('%Y-%m-%d')
        active_trades = self.db_conn.execute(
            "SELECT * FROM etf_active_trades WHERE Status = 'Active' OR Exit_Date IS NULL"
        ).df()
        
        if active_trades.empty: return pd.DataFrame()

        logs = []
        for _, trade in active_trades.iterrows():
            ticker = trade['Ticker']
            e_price = trade['Entry_Price']
            qty = trade['Quantity']
            days = trade['Days_Held']
            realized_pnl = trade['Realized_PnL'] if pd.notna(trade['Realized_PnL']) else 0.0
            
            df = self.get_ticker_data(ticker, end_date=tracking_date_str)
            if df.empty or df.index[-1].strftime('%Y-%m-%d') != tracking_date_str: continue
            
            today = df.iloc[-1]
            c_high, c_close = today['High'], today['Close']
            
            status, note = 'Active', 'Holding'
            exit_date, exit_price = None, None
            days += 1
            
            target_pct_label = f"{self.target_profit_pct * 100:g}%"
            target_price = e_price * (1 + self.target_profit_pct)
            
            # Exit Rule 1: Minimum hold days AND profit target achieved
            if days >= self.min_hold_days and c_high >= target_price:
                status = f'Closed ({self.min_hold_days}d + {target_pct_label} Hit)'
                exit_price = max(today['Open'], target_price) 
                qty = 0
                note = f"Target >= {target_pct_label} Achieved after {self.min_hold_days} Days"
                exit_date = tracking_date_str
                realized_pnl += trade['Quantity'] * (exit_price - e_price)

            # Exit Rule 2: > max hold days AND trade is in negative
            elif days > self.max_loss_hold_days and c_close < e_price:
                status = f'Closed ({self.max_loss_hold_days}d Time Stop - Loss)'
                exit_price = c_close
                qty = 0
                note = f">{self.max_loss_hold_days} Days in Loss. Sold all."
                exit_date = tracking_date_str
                realized_pnl += trade['Quantity'] * (exit_price - e_price)

            
            self.db_conn.execute("""
                UPDATE etf_active_trades 
                SET Quantity=?, Days_Held=?, Status=?, Exit_Date=?, Exit_Price=?, Realized_PnL=?
                WHERE Ticker=? AND Entry_Date=?
            """, [qty, days, status, exit_date, exit_price, realized_pnl, ticker, trade['Entry_Date']])
            
            self.db_conn.execute("""
                INSERT INTO etf_trade_tracking (Ticker, Tracking_Date, Close_Price, ATR_14, Trailing_Stop, Note)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT (Ticker, Tracking_Date) DO UPDATE SET
                    Close_Price = EXCLUDED.Close_Price, ATR_14 = EXCLUDED.ATR_14, Trailing_Stop = EXCLUDED.Trailing_Stop, Note = EXCLUDED.Note
            """, [ticker, tracking_date_str, c_close, 0.0, 0.0, note])
            
            # Formatted log dictionary for Option 2 display
            logs.append({
                'Ticker': ticker,
                'Entry_Date': pd.to_datetime(trade['Entry_Date']).strftime('%Y-%m-%d'),
                'Entry_Price': round(e_price, 2),
                'Close': round(c_close, 2),
                'Stop': f"{days}/{self.max_loss_hold_days}d (Time Stop)", 
                'Exit_Date': exit_date if exit_date else "-",
                'Exit_Price': round(exit_price, 2) if exit_price else "-",
                'Status': status,
                'Note': note
            })
            
        return pd.DataFrame(logs)

    def run_backtest(self, tickers, start_date, end_date, save_to_db=True):
        print(f"--- Running ETF Dip-Buying Strategy Backtest ({start_date} to {end_date}) ---")
        
        fetch_start = (pd.to_datetime(start_date) - timedelta(days=60)).strftime('%Y-%m-%d')
        universe_dfs = {}
        all_dates = set()
        
        # 1. Pre-calculate indicators for all tickers
        for t in tickers:
            df = self._calculate_indicators(self.get_ticker_data(t, fetch_start, end_date))
            if not df.empty and len(df) >= 31:
                df['Trigger'] = (df['Return_30d'] <= -0.025) & (df['Return_1d'] <= -0.010) & (df['Volume'] > 500000)
                universe_dfs[t] = df
                all_dates.update(df.index[df.index >= pd.to_datetime(start_date)])
                
        sorted_dates = sorted(list(all_dates))
        if not sorted_dates: 
            return pd.DataFrame()
            
        active_trades = {}
        closed_trades = []
        
        # 2. Iterate chronologically to manage capital and active exclusions
        for i, c_date in enumerate(sorted_dates):
            
            # --- PROCESS EXITS ---
            to_remove = []
            for t, trade in active_trades.items():
                df = universe_dfs[t]
                if c_date not in df.index: 
                    continue
                    
                row = df.loc[c_date]
                trade['Days_Held'] += 1
                trade['Logs'].append((t, c_date.strftime('%Y-%m-%d'), round(row['Close'], 2), 0.0, 0.0, "Holding"))
                
                exit_triggered = False
                target_pct_label = f"{self.target_profit_pct * 100:g}%"
                target_price = trade['Entry_Price'] * (1 + self.target_profit_pct)
                
                # Rule 6 & Exit Rule 1: Min hold days AND profit target
                if trade['Days_Held'] >= self.min_hold_days and row['High'] >= target_price:
                    exit_price = max(row['Open'], target_price)
                    status_text = f'Closed ({self.min_hold_days}d + {target_pct_label} Hit)'
                    log_text = f"Target >= {target_pct_label} Hit"
                    exit_triggered = True
                    
                # Exit Rule 2: > max hold days AND position is negative
                elif trade['Days_Held'] > self.max_loss_hold_days and row['Close'] < trade['Entry_Price']:
                    exit_price = row['Close']
                    status_text = f'Closed ({self.max_loss_hold_days}d Time Stop - Loss)'
                    log_text = f">{self.max_loss_hold_days} Days in Loss. Sold all."
                    exit_triggered = True
                    
                if exit_triggered:
                    pnl = trade['Quantity'] * (exit_price - trade['Entry_Price'])
                    trade['Status'] = status_text
                    trade['Exit_Date'] = c_date
                    trade['Exit_Price'] = round(exit_price, 2)
                    trade['Realized_PnL'] = round(pnl, 2)
                    trade['Total_PnL'] = round(pnl, 2)
                    trade['Logs'][-1] = (t, c_date.strftime('%Y-%m-%d'), round(row['Close'], 2), 0.0, 0.0, log_text)
                    
                    closed_trades.append(trade)
                    to_remove.append(t)
                        
            for t in to_remove:
                del active_trades[t]
                
            # --- PROCESS ENTRIES ---
            if i == 0: 
                continue
                
            # Entry logic is based on previous day's close triggers
            prev_date = sorted_dates[i-1]
            candidates = []
            
            current_invested = sum(trade['Invested'] for trade in active_trades.values())
            
            # Rule 5: Ensure we don't breach max capital
            if (current_invested + self.capital_per_trade) <= self.max_capital:
                for t, df in universe_dfs.items():
                    # Rule 4: Exclude ETFs we are currently holding
                    if t in active_trades: 
                        continue 
                        
                    if prev_date in df.index:
                        p_row = df.loc[prev_date]
                        if p_row['Trigger']:
                            candidates.append({
                                'Ticker': t,
                                'Return_30d': p_row['Return_30d']
                            })
                            
                if candidates:
                    # Rule 2: Sort by max negative return
                    candidates.sort(key=lambda x: x['Return_30d'])
                    best_candidate = candidates[0]
                    t = best_candidate['Ticker']
                    
                    df = universe_dfs[t]
                    if c_date in df.index:
                        e_row = df.loc[c_date]
                        e_price = e_row['Open']
                        if pd.notna(e_price) and e_price > 0:
                            qty = int(self.capital_per_trade // e_price)
                            if qty > 0:
                                active_trades[t] = {
                                    'Ticker': t, 'Entry_Date': c_date, 'Exit_Date': None, 'Entry_Price': round(e_price, 2), 
                                    'Exit_Price': None, 
                                    'Invested': round(qty * e_price, 2), 'Initial_Quantity': qty, 'Quantity': qty, 
                                    'Current_Stop': 0.0, 'T1_Hit': False, 'T2_Hit': False, 'Days_Held': 0, 'Status': 'Active', 
                                    'Realized_PnL': 0.0, 'Total_PnL': 0.0, 'Logs': [] 
                                }
                                
        # Finalize currently open trades for reporting
        for t, trade in active_trades.items():
            df = universe_dfs[t]
            last_date = sorted_dates[-1]
            if last_date in df.index:
                row = df.loc[last_date]
                unrealized = trade['Quantity'] * (row['Close'] - trade['Entry_Price'])
                trade['Total_PnL'] = round(unrealized, 2)
            closed_trades.append(trade)

        closed_trades.sort(key=lambda x: x['Entry_Date'])

        if save_to_db and closed_trades:
            print("Flushing date-wise logs into DuckDB shared table...")
            self.db_conn.execute("DELETE FROM etf_active_trades")
            self.db_conn.execute("DELETE FROM etf_trade_tracking")
            
            for t in closed_trades:
                self.db_conn.execute("""
                    INSERT INTO etf_active_trades 
                    (Ticker, Entry_Date, Entry_Price, Initial_Quantity, Quantity, Current_Stop, T1_Hit, T2_Hit, Days_Held, Status, Exit_Date, Exit_Price, Realized_PnL)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT (Ticker, Entry_Date) DO NOTHING
                """, [
                    t['Ticker'], t['Entry_Date'].strftime('%Y-%m-%d'), t['Entry_Price'], t['Initial_Quantity'], t['Quantity'], 
                    t['Current_Stop'], t['T1_Hit'], t['T2_Hit'], t['Days_Held'], t['Status'], 
                    t['Exit_Date'].strftime('%Y-%m-%d') if t.get('Exit_Date') else None, 
                    t.get('Exit_Price'), t.get('Realized_PnL', 0.0)
                ])
                
                if t['Logs']:
                    self.db_conn.executemany("""
                        INSERT INTO etf_trade_tracking (Ticker, Tracking_Date, Close_Price, ATR_14, Trailing_Stop, Note)
                        VALUES (?, ?, ?, ?, ?, ?)
                        ON CONFLICT (Ticker, Tracking_Date) DO NOTHING
                    """, t['Logs'])

        df_res = pd.DataFrame([{k: v for k, v in t.items() if k not in ('Logs', 'Status')} for t in closed_trades])
        if not df_res.empty: 
            df_res['Entry_Date'] = df_res['Entry_Date'].apply(lambda x: x.strftime('%Y-%m-%d'))
            df_res['Exit_Date'] = df_res['Exit_Date'].apply(lambda x: x.strftime('%Y-%m-%d') if pd.notnull(x) else 'Open')
            df_res.rename(columns={'Report_Status': 'Result', 'Total_PnL': 'PnL'}, inplace=True)
            df_res['Result'] = df_res.apply(lambda row: 'Open (M2M)' if row['Exit_Date'] == 'Open' else 'Closed', axis=1)
            
        return df_res

    def get_trades_on_date(self, target_date=None):
        fallback_date = datetime.today().strftime('%Y-%m-%d')
        
        if not target_date:
            target_date = fallback_date
        else:
            try:
                clean_date = str(target_date).replace("'", "").replace('"', '').strip()
                if not clean_date:
                    target_date = fallback_date
                else:
                    target_date = pd.to_datetime(clean_date, dayfirst=True).strftime('%Y-%m-%d')
            except Exception:
                print(f"\n[!] Invalid date format entered: '{target_date}'. Defaulting to today ({fallback_date}).")
                target_date = fallback_date
            
        query = f"""
            SELECT 
                a.Ticker AS Equity_Name,
                ROUND(t.Close_Price, 2) AS Current_Price,
                a.Entry_Date,
                ROUND(a.Entry_Price, 2) AS Entry_Price,
                CASE WHEN a.Exit_Date IS NOT NULL AND a.Exit_Date <= '{target_date}' THEN a.Exit_Date ELSE NULL END AS Exit_Date,
                CASE WHEN a.Exit_Date IS NOT NULL AND a.Exit_Date <= '{target_date}' THEN ROUND(a.Exit_Price, 2) ELSE NULL END AS Exit_Price,
                ROUND(t.Trailing_Stop, 2) AS Stop_Loss_Price,
                CASE 
                    WHEN a.Exit_Date IS NOT NULL AND a.Exit_Date <= '{target_date}' THEN ROUND(a.Realized_PnL, 2)
                    ELSE ROUND((a.Quantity * (t.Close_Price - a.Entry_Price)) + COALESCE(a.Realized_PnL, 0), 2)
                END AS PnL
            FROM etf_active_trades a
            JOIN etf_trade_tracking t ON a.Ticker = t.Ticker 
                AND t.Tracking_Date = '{target_date}'
                AND a.Entry_Date <= '{target_date}'
                AND (a.Exit_Date IS NULL OR a.Exit_Date >= '{target_date}')
            ORDER BY a.Entry_Date DESC
        """
        return self.db_conn.execute(query).df()

    def generate_pdf(self, df, filename="ETF_Strategy_Report.pdf"):
        if df.empty:
            print("[!] Cannot generate PDF: No trade data available.")
            return

        total_trades = len(df)
        winning_trades = len(df[df['PnL'] > 0])
        losing_trades = len(df[df['PnL'] <= 0])
        win_rate = (winning_trades / total_trades) * 100 if total_trades > 0 else 0
        total_pnl = df['PnL'].sum()

        html = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
    @page {{ size: A4 landscape; margin: 12mm; }}
    body {{ font-family: 'Helvetica Neue', Arial, sans-serif; color: #2c3e50; font-size: 8.5pt; }}
    .header {{ background-color: #0c2461; color: #00d2d3; padding: 14px; text-align: center; border-radius: 4px; }}
    h1 {{ margin: 0; font-size: 15pt; color: #ffffff; }}
    p {{ margin: 4px 0 0 0; color: #d2dae2; font-size: 9pt; }}
    .dashboard {{ display: table; width: 100%; margin: 12px 0; table-layout: fixed; }}
    .card {{ display: table-cell; background: #ffffff; padding: 10px; border: 1px solid #dcdde1; text-align: center; border-radius: 4px; }}
    .spacer {{ display: table-cell; width: 10px; }}
    .val {{ font-size: 14pt; font-weight: bold; color: #1e3799; }}
    .lbl {{ font-size: 7.5pt; color: #718093; text-transform: uppercase; margin-top: 4px; }}
    table {{ width: 100%; border-collapse: collapse; margin-top: 10px; background: #ffffff; }}
    th, td {{ padding: 5px 6px; text-align: center; border: 1px solid #dcdde1; font-size: 8pt; }}
    th {{ background-color: #f1f2f6; font-weight: bold; color: #2f3542; }}
    tr:nth-child(even) {{ background-color: #f8f9fa; }}
    .win {{ color: #2ed573; font-weight: bold; }}
    .loss {{ color: #eb2f06; font-weight: bold; }}
</style>
</head>
<body>
    <div class="header">
        <h1>NSE ETF Strategy Performance Report</h1>
        <p>Tactical Dip Buying & Mean Reversion Model</p>
    </div>
    <div class="dashboard">
        <div class="card"><div class="val">{total_trades}</div><div class="lbl">Total Trades</div></div>
        <div class="spacer"></div>
        <div class="card"><div class="val"><span class="win">{winning_trades}</span> / <span class="loss">{losing_trades}</span></div><div class="lbl">Wins / Losses</div></div>
        <div class="spacer"></div>
        <div class="card"><div class="val">{win_rate:.1f}%</div><div class="lbl">Win Rate</div></div>
        <div class="spacer"></div>
        <div class="card"><div class="val">&#8377;{total_pnl:,.2f}</div><div class="lbl">Total Net PnL</div></div>
    </div>
    <table>
        <thead>
            <tr>
                <th>Ticker</th>
                <th>Entry Date</th>
                <th>Exit Date</th>
                <th>Entry Price</th>
                <th>Exit Price</th>
                <th>Qty</th>
                <th>Result</th>
                <th>PnL (&#8377;)</th>
            </tr>
        </thead>
        <tbody>
"""
        for _, r in df.iterrows():
            pnl_val = r['PnL']
            pnl_class = "win" if pnl_val > 0 else "loss"
            pnl_display = f"<span class='{pnl_class}'>{'+' if pnl_val > 0 else ''}{pnl_val:,.2f}</span>"
            exit_p = f"{r['Exit_Price']:,.2f}" if pd.notnull(r.get('Exit_Price')) and r.get('Exit_Price') else '-'
            
            html += f"""
            <tr>
                <td><strong>{r['Ticker']}</strong></td>
                <td>{r['Entry_Date']}</td>
                <td>{r['Exit_Date']}</td>
                <td>{r['Entry_Price']:,.2f}</td>
                <td>{exit_p}</td>
                <td>{r['Initial_Quantity']}</td>
                <td>{r.get('Result', '-')}</td>
                <td>{pnl_display}</td>
            </tr>"""

        html += "</tbody></table></body></html>"
        HTML(string=html).write_pdf(filename)
        print(f"[+] Report generated: {filename}")