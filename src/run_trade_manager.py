import os
import sys
import pandas as pd
from datetime import datetime

# Add project root to sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from src.etf_core import ETFSystem

def display_menu():
    print("\n" + "="*50)
    print("      ETF PORTFOLIO & TRADE MANAGER UTILITY")
    print("="*50)
    print("1. Add a New Trade to Ledger Manually")
    print("2. Run Nightly End-of-Day Target/Stop Update")
    print("3. View Current Active Portfolio")
    print("4. View Daily Trade Snapshot (Backdated)")
    print("5. Run Backtest & Sync Database (Overwrites DB)")
    print("6. View Full Master Ledger (All Trades)")
    print("7. Scan Watchlist (Dip-Buying Setups)")
    print("8. Exit")
    return input("Select an option (1-8): ")

if __name__ == "__main__":
    system = ETFSystem()
    
    while True:
        choice = display_menu()
        
        if choice == '1':
            ticker = input("Enter Ticker Symbol (e.g., NIFTYBEES.NS): ").strip().upper()
            entry_date = input("Enter Entry Date (YYYY-MM-DD): ").strip()
            entry_price = float(input("Enter Entry Price: ").strip())
            qty = int(input("Enter Quantity: ").strip())
            
            system.sync_etf_data([ticker])
            
            # Direct insert to ledger using the ETF schema
            system.db_conn.execute("""
                INSERT INTO etf_active_trades (Ticker, Entry_Date, Entry_Price, Initial_Quantity, Quantity, Current_Stop, T1_Hit, T2_Hit, Days_Held, Status, Realized_PnL)
                VALUES (?, ?, ?, ?, ?, ?, False, False, 0, 'Active', 0.0)
            """, [ticker, entry_date, entry_price, qty, qty, 0.0])
            print(f"[+] {ticker} successfully added to portfolio.")
            
        elif choice == '2':
            target_date = input(f"Enter Tracking Date [Default: {datetime.today().strftime('%Y-%m-%d')}]: ").strip()
            if not target_date:
                target_date = datetime.today().strftime('%Y-%m-%d')
            
            active_df = system.db_conn.execute("SELECT Ticker FROM etf_active_trades WHERE Status = 'Active' OR Exit_Date IS NULL").df()
            if not active_df.empty:
                system.sync_etf_data(active_df['Ticker'].tolist())
                updates = system.process_trade_manager(target_date)
                if not updates.empty:
                    print("\n--- Daily Holding & Exit Updates ---")
                    print(updates.to_string(index=False))
            else:
                print("\n[i] No active trades to process.")

        elif choice == '3':
            active_df = system.db_conn.execute("""
                SELECT 
                    Ticker, 
                    Entry_Date, 
                    Entry_Price, 
                    Quantity, 
                    Days_Held 
                FROM etf_active_trades 
                WHERE Status = 'Active' OR Exit_Date IS NULL
                ORDER BY Entry_Date DESC
            """).df()
            
            print("\n--- Current Active Portfolio ---")
            if active_df.empty:
                print("Portfolio is empty.")
            else:
                print(active_df.to_string(index=False))

        elif choice == '4':
            target_date = input(f"Enter Date (YYYY-MM-DD) [Default: {datetime.today().strftime('%Y-%m-%d')}]: ").strip()
            if not target_date:
                target_date = datetime.today().strftime('%Y-%m-%d')
            
            snapshot = system.get_trades_on_date(target_date)
            print(f"\n=== TRADE SNAPSHOT FOR {target_date} ===")
            if snapshot.empty:
                print(f"No trade data logged on {target_date}.")
            else:
                print(snapshot.to_string(index=False))
                
        elif choice == '5':
            print("\n[WARNING] This will clear existing DB records and rewrite them based on backtest parameters.")
            start_bt = input("Enter Backtest Start Date (e.g., 2024-01-01) [Default: 2024-01-01]: ").strip()
            if not start_bt:
                start_bt = "2024-01-01"
            
            target_date = datetime.today().strftime('%Y-%m-%d')
            
            print("\n[1/3] Syncing market data for ETF universe...")
            universe = system.get_etf_universe()
            system.sync_etf_data(universe, default_start=start_bt)
            
            print("\n[2/3] Running backtest and saving daily logs to database...")
            bt_results = system.run_backtest(universe, start_date=start_bt, end_date=target_date, save_to_db=True)
            
            print("\n[3/3] Backtest Complete. Database is fully synced date-wise.")
            
        elif choice == '6':
            ledger_query = """
                SELECT 
                    a.Ticker, 
                    a.Entry_Date, 
                    ROUND(a.Entry_Price, 2) AS Entry_Price, 
                    a.Status, 
                    a.Exit_Date, 
                    ROUND(a.Exit_Price, 2) AS Exit_Price,
                    CASE 
                        WHEN a.Status = 'Active' AND t.Close_Price IS NOT NULL 
                        THEN ROUND((a.Quantity * (t.Close_Price - a.Entry_Price)) + COALESCE(a.Realized_PnL, 0), 2)
                        ELSE ROUND(a.Realized_PnL, 2)
                    END AS Total_PnL
                FROM etf_active_trades a
                LEFT JOIN (
                    SELECT Ticker, Close_Price
                    FROM etf_trade_tracking
                    QUALIFY ROW_NUMBER() OVER(PARTITION BY Ticker ORDER BY Tracking_Date DESC) = 1
                ) t ON a.Ticker = t.Ticker
                ORDER BY a.Entry_Date DESC
            """
            ledger = system.db_conn.execute(ledger_query).df()
            print("\n=== FULL MASTER LEDGER ===")
            if ledger.empty:
                print("Ledger is empty.")
            else:
                print(ledger.to_string(index=False))

        elif choice == '7':
            print("\n[*] Fetching ETF Universe...")
            universe = system.get_etf_universe()
            print(f"[*] Ensuring data is synced for {len(universe)} ETFs...")
            system.sync_etf_data(universe)
            
            print("\n[*] Scanning for Actionable Dip-Buying Setups. Please wait...")
            ready, _, _ = system.scan_market_radar(universe)
            
            print("\n" + "="*70)
            print("   CONFIRMED SETUP (EXECUTE BUY TOMORROW AT OPEN)")
            print("="*70)
            if ready.empty: 
                print("  [None] No ETFs meet the 30-day and 1-day drop criteria.")
            else: 
                print(ready.to_string(index=False))
            print()

        elif choice == '8':
            print("Exiting Trade Manager.")
            break
        else:
            print("Invalid selection. Try again.")