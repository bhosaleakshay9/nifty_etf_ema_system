import os
import sys
import pandas as pd
import numpy as np
from datetime import datetime

# Add project root to sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from src.etf_core import ETFSystem

def run_etf_backtest_pipeline(start_date="2025-01-01", generate_pdf_report=True, custom_tickers=None):
    print("=" * 70)
    print("        ETF DAILY STRATEGY BACKTEST ENGINE            ")
    print("=" * 70 + "\n")

    system = ETFSystem()
    
    # Resolve Execution Universe
    if custom_tickers and isinstance(custom_tickers, list):
        universe = custom_tickers
        symbol_display = f"Custom List ({len(universe)} ETFs)"
    else:
        print("[*] Fetching NSE ETF universe components...")
        universe = system.get_etf_universe()
        symbol_display = f"Broad ETF Universe ({len(universe)} ETFs)"

    if not universe:
        print("[!] No tickers found to backtest. Check network connection or cache.")
        return

    # 1. Sync Market Data
    print(f"[Step 1/3] Syncing market data from Bhavcopy for {symbol_display}...")
    system.sync_etf_data(universe, default_start=start_date)

    # 2. Run Algorithmic Backtest Simulation
    today = datetime.today().strftime('%Y-%m-%d')
    print(f"\n[Step 2/3] Executing Backtest Simulation from {start_date} to {today}...")

    results_df = system.run_backtest(universe, start_date=start_date, end_date=today, save_to_db=True)

    if results_df.empty:
        print("\n[!] No trades were generated matching the trigger criteria.")
        return

    # Capital Utilization Engine (True Cash-Flow Drawdown Calculation)
    max_capital = 0
    max_concurrent_trades = 0
    
    if not results_df.empty:
        events = []
        for _, row in results_df.iterrows():
            entry_dt = pd.to_datetime(row['Entry_Date'])
            invested = row.get('Invested', row.get('Invested_INR', 0))
            pnl = row.get('PnL', 0)
            
            # Entry locks capital (Cash OUT)
            events.append({'Date': entry_dt, 'Cash_Flow': -invested, 'Trades_Change': 1})
            
            # Exit releases capital + PnL (Cash IN)
            # Simulated with a 1-day settlement delay (T+1) for safety
            if row['Exit_Date'] != 'Open' and pd.notnull(row['Exit_Date']):
                exit_dt = pd.to_datetime(row['Exit_Date']) + pd.Timedelta(days=1)
                events.append({'Date': exit_dt, 'Cash_Flow': invested + pnl, 'Trades_Change': -1})
                
        events_df = pd.DataFrame(events)
        
        # Sort chronologically. Crucial: If on the same day, process entries (outflows) BEFORE exits
        # to ensure we don't prematurely use margin that hasn't officially settled intraday.
        events_df = events_df.sort_values(by=['Date', 'Cash_Flow'], ascending=[True, True])
        
        events_df['Running_Bank_Balance'] = events_df['Cash_Flow'].cumsum()
        events_df['Concurrent_Trades'] = events_df['Trades_Change'].cumsum()
        
        # The true max capital required is the deepest negative balance our account ever reached
        max_capital = abs(events_df['Running_Bank_Balance'].min())
        max_concurrent_trades = events_df['Concurrent_Trades'].max()

    # 3. Compile Performance Metrics & Diagnostic Analytics
    print("\n[Step 3/3] Compiling Performance Diagnostics...\n")
    print("=" * 70)
    print("                   PERFORMANCE SUMMARY REPORT                 ")
    print("=" * 70)

    total_trades = len(results_df)
    closed_trades = results_df[~results_df['Result'].str.contains('Open|M2M', na=False)]
    open_trades = results_df[results_df['Result'].str.contains('Open|M2M', na=False)]

    winning_trades = results_df[results_df['PnL'] > 0]
    losing_trades = results_df[results_df['PnL'] <= 0]

    win_count = len(winning_trades)
    loss_count = len(losing_trades)
    win_rate = (win_count / total_trades) * 100 if total_trades > 0 else 0

    total_pnl = results_df['PnL'].sum()
    gross_profit = winning_trades['PnL'].sum()
    gross_loss = abs(losing_trades['PnL'].sum())
    profit_factor = (gross_profit / gross_loss) if gross_loss > 0 else float('inf')

    avg_win = winning_trades['PnL'].mean() if win_count > 0 else 0
    avg_loss = abs(losing_trades['PnL'].mean()) if loss_count > 0 else 0
    reward_to_risk = (avg_win / avg_loss) if avg_loss > 0 else float('inf')

    print(f"Total Trades Executed    : {total_trades}")
    print(f"Closed Trades / Active   : {len(closed_trades)} / {len(open_trades)}")
    print(f"Winning / Losing Trades  : {win_count} / {loss_count}")
    print(f"System Win Rate          : {win_rate:.2f}%")
    print(f"Total Net PnL (INR)      : ₹{total_pnl:,.2f}")
    print(f"Gross Profit / Loss      : ₹{gross_profit:,.2f} / -₹{gross_loss:,.2f}")
    print(f"Profit Factor            : {profit_factor:.2f}")
    print(f"Average Win / Loss       : ₹{avg_win:,.2f} / -₹{avg_loss:,.2f}")
    print(f"Reward-to-Risk Ratio     : {reward_to_risk:.2f} : 1")
    print("-" * 70)
    print(f"Max Concurrent Trades    : {max_concurrent_trades} Simultaneous Positions")
    print(f"Maximum Capital Required : ₹{max_capital:,.2f}")
    print(f"Return on Max Capital    : {((total_pnl / max_capital) * 100) if max_capital > 0 else 0:.2f}%")
    print("-" * 70)

    # 4. Top Performing Equities Breakdown (Top 10)
    print("\n--- 1. TOP 10 PROFITABLE ETFs ---")
    summary_by_symbol = []
    for sym in results_df['Ticker'].unique():
        sub = results_df[results_df['Ticker'] == sym]
        w = len(sub[sub['PnL'] > 0])
        l = len(sub[sub['PnL'] <= 0])
        wr = (w / len(sub)) * 100 if len(sub) > 0 else 0
        summary_by_symbol.append({
            'Ticker': sym,
            'Trades': len(sub),
            'Wins': w,
            'Losses': l,
            'Win_Rate_%': round(wr, 2),
            'Net_PnL': round(sub['PnL'].sum(), 2)
        })
    
    eq_summary_df = pd.DataFrame(summary_by_symbol).sort_values(by='Net_PnL', ascending=False)
    print(eq_summary_df.head(10).to_string(index=False))

    # 5. Exit Reason Breakdown
    print("\n--- 2. EXIT TRIGGER BREAKDOWN ---")
    exit_summary = results_df.groupby('Result').agg(
        Trade_Count=('PnL', 'count'),
        Total_PnL=('PnL', 'sum'),
        Avg_PnL=('PnL', 'mean')
    ).reset_index().sort_values(by='Trade_Count', ascending=False)
    exit_summary['Total_PnL'] = exit_summary['Total_PnL'].apply(lambda x: f"₹{x:,.2f}")
    exit_summary['Avg_PnL'] = exit_summary['Avg_PnL'].apply(lambda x: f"₹{x:,.2f}")
    print(exit_summary.to_string(index=False))

    # 6. Top 5 Winners & Top 5 Losers
    print("\n--- 3. TOP 5 BIGGEST WINNERS ---")
    winners = results_df.sort_values(by='PnL', ascending=False).head(5)
    print(winners[['Ticker', 'Entry_Date', 'Exit_Date', 'Result', 'PnL']].to_string(index=False))

    print("\n--- 4. TOP 5 BIGGEST LOSERS ---")
    losers = results_df.sort_values(by='PnL', ascending=True).head(5)
    print(losers[['Ticker', 'Entry_Date', 'Exit_Date', 'Result', 'PnL']].to_string(index=False))

    # 7. Optional PDF Report Generation
    if generate_pdf_report:
        pdf_output = "ETF_Strategy_Backtest_Report.pdf"
        try:
            system.generate_pdf(results_df, filename=pdf_output)
            print(f"\n[+] Professional PDF Report saved to: {pdf_output}")
        except Exception as e:
            print(f"\n[!] PDF generation skipped: {e}")

    print("\n" + "=" * 70)


if __name__ == "__main__":
    # Ensure your custom ETF list is formatted correctly with '.NS' suffix if providing manually.
    run_etf_backtest_pipeline(
        start_date="2025-01-01", 
        generate_pdf_report=True,
        custom_tickers=None
    )