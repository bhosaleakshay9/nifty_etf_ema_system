# NSE ETF Quantitative Dip-Buying & Mean Reversion System

An automated end-of-day (EOD) quantitative trading, backtesting, and portfolio management framework for **National Stock Exchange (NSE) Exchange Traded Funds (ETFs)** in India. 

The system archives official NSE Full Bhavcopy data into a local **DuckDB** database, runs a cross-sectional dip-buying mean-reversion strategy, tracks active positions via an interactive trade manager, and generates institutional-grade PDF performance reports.

---

## ✨ Key Features

- **Automated NSE Data Archiver**: Fetches and caches daily NSE Full Bhavcopy (`sec_bhavdata_full`) and the official NSE ETF security list (`eq_etfseclist.csv`) with built-in retry logic and fallback mechanisms.
- **High-Performance Local Storage**: Uses **DuckDB** to store historical OHLCV, delivery percentages, active trades, and daily trade tracking logs.
- **Cross-Sectional Ranking Engine**: Evaluates the entire NSE ETF universe daily and ranks qualifying setups to deploy capital into the single deepest pullback.
- **Realistic Backtesting Engine**: Simulates chronological entries/exits with T+1 settlement cash-flow modeling, maximum concurrent position tracking, and true capital utilization drawdown metrics.
- **Interactive Portfolio & Trade Manager**: CLI utility to manually log trades, run nightly EOD updates, inspect backdated portfolio snapshots, and view the master ledger.
- **PDF Reporting**: Generates clean, landscape A4 performance summaries using **WeasyPrint**.
- **VS Code Dev Container Ready**: Pre-configured Docker environment with Python 3.11 and all native C-libraries required for DuckDB and WeasyPrint.

---

## 📈 Strategy Overview

The system implements a systematic **Dip-Buying / Mean Reversion** strategy designed for liquid NSE ETFs.

### Entry Criteria
1. **30-Day Pullback**: The ETF's 30-day return must be $\le -2.5\%$.
2. **Daily Dip Trigger**: Today's 1-day return must be $\le -1.0\%$.
3. **Liquidity Filter**: Daily traded volume must exceed **5,00,000 (5 Lakhs)** shares.
4. **No Duplicate Holdings**: ETFs currently held in the active portfolio are excluded from re-entry.
5. **Cross-Sectional Selection**: If multiple ETFs qualify on the same day, the system selects the **single ETF with the most negative 30-day return** and enters at the next trading session's **Open**.
6. **Position Sizing & Capital Cap**: Deploys a fixed allocation per trade (`capital_per_trade`, default `₹5,000`) up to a maximum portfolio cap (`max_capital`, default `₹2,00,000`).

### Exit Criteria
1. **Time-Weighted Profit Target**: Exits once the position has been held for a **minimum of 60 trading sessions** AND reaches the target profit threshold (default **+8%** above entry price).
2. **Stagnation Time Stop**: If a position is held for **more than 120 trading sessions** and the closing price remains below the entry price (`Close < Entry_Price`), the position is closed at the EOD close to free up capital.

> **Note:** Core parameters (`capital_per_trade`, `max_capital`, `target_profit_pct`, `min_hold_days`, `max_loss_hold_days`) are centralized in `ETFSystem.__init__()` inside `src/etf_core.py` for easy tuning.

---

## 📂 Project Structure

```text
etf-quant-system/
├── .devcontainer/
│   ├── devcontainer.json       # VS Code Dev Container configuration
│   └── Dockerfile              # Python 3.11 + WeasyPrint native dependencies
├── data/
│   ├── nse_full_bhavcopy/      # Cached daily NSE Bhavcopy CSVs
│   ├── etf_market_data.duckdb  # Local DuckDB database (OHLCV, trades, logs)
│   └── nse_etf_cache.json      # 7-day cached NSE ETF universe list
├── src/
│   ├── __init__.py
│   ├── etf_core.py             # Archiver, DuckDB engine, scanner, backtester, PDF generator
│   ├── run_backtest.py         # Historical backtest runner & performance diagnostics
│   ├── run_nightly_setup.py    # Daily EOD/Pre-market dip scanner
│   └── run_trade_manager.py    # Interactive CLI portfolio & trade manager
├── requirements.txt
└── README.md
```

---

## 🚀 Getting Started

### Option 1: VS Code Dev Container (Recommended)
This project includes a pre-configured Dev Container that automatically installs Python 3.11, system libraries (`libcairo2`, `libpango`, `libgdk-pixbuf`), and all Python packages.

1. Install **Docker Desktop** and the **Dev Containers** extension in VS Code.
2. Clone the repository and open it in VS Code:
   ```bash
   git clone https://github.com/<your-username>/<your-repo-name>.git
   cd <your-repo-name>
   code .
   ```
3. Press `F1` (or `Ctrl+Shift+P` / `Cmd+Shift+P`) and select:
   **`Dev Containers: Reopen in Container`**
4. Wait for the container to build and run `pip install -r requirements.txt` automatically.

### Option 2: Local Python Setup
Ensure you have **Python 3.11+** and the native system dependencies for WeasyPrint installed on your OS.

```bash
# Clone the repository
git clone https://github.com/<your-username>/<your-repo-name>.git
cd <your-repo-name>

# Create and activate a virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

---

## 🛠️ Usage

### 1. Run Historical Backtest
Syncs missing NSE Bhavcopy files, simulates the strategy from the configured start date, prints performance diagnostics (Win Rate, Profit Factor, Max Capital Required, Top ETFs), and generates `ETF_Strategy_Backtest_Report.pdf`.

```bash
python src/run_backtest.py
```

### 2. Run Nightly EOD / Pre-Market Scanner
Syncs the latest EOD Bhavcopy data and outputs the single highest-ranked ETF setup (if any) to buy at the next market open.

```bash
python src/run_nightly_setup.py
```

### 3. Launch Interactive Trade Manager
Manage your live/paper portfolio, run daily EOD updates, view backdated trade snapshots, or inspect the full master ledger.

```bash
python src/run_trade_manager.py
```

---

## 📦 Tech Stack

- **Data Processing**: `pandas`, `numpy`
- **Database**: `duckdb`
- **Networking**: `requests`, `urllib3`
- **Reporting**: `weasyprint`
- **Environment**: Docker / VS Code Dev Containers

---

## ⚠️ Disclaimer

This project is for **educational and research purposes only**. It is not financial advice, and no guarantee is made regarding the accuracy of historical data or future trading performance. Always conduct your own research and consult a certified financial advisor before deploying real capital in the markets.