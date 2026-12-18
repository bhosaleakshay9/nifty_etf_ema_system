import os
import sys
import pandas as pd
from datetime import datetime

# Add project root to sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from src.etf_core import ETFSystem

def main():
    print("=" * 70)
    print("      ETF PRE-MARKET / EOD SETUP SCANNER (DIP-BUYING STRATEGY)     ")
    print("=" * 70 + "\n")

    system = ETFSystem()
    
    print("[*] Resolving ETF Universe...")
    universe = system.get_etf_universe()
    print(f"Tracking {len(universe)} ETF symbols.")

    print("\n[*] Syncing missing EOD Bhavcopy data for ETFs...")
    system.sync_etf_data(universe)

    # Automatically detect the latest date in the database
    latest_date_query = system.db_conn.execute("SELECT MAX(Date) FROM etf_data").fetchone()[0]
    if latest_date_query:
        latest_date_str = latest_date_query.strftime('%Y-%m-%d')
        print(f"\n[i] Latest EOD Data Available: {latest_date_str}")
    else:
        print("\n[!] No market data found. Please run a full backtest sync.")
        return

    print(f"[*] Scanning market radar based on {latest_date_str} close. Please wait...\n")
    
    # The new dip-buying algorithm only yields a single confirmed daily candidate 
    # based on the max negative 30-day return cross-sectional ranking.
    ready, _, _ = system.scan_market_radar(universe)

    print("="*70)
    print(f"   ✅ CONFIRMED SETUP (ACTION: BUY AT OPEN)")
    print("="*70)
    if ready.empty: 
        print("  [None] No setups triggered the dip-buying criteria today.")
    else: 
        print(ready.to_string(index=False))
        
    print("\n" + "=" * 70)

if __name__ == "__main__":
    main()