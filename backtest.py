"""
BACKTEST SYSTEM - Trading Bot
Testa la strategia su dati storici (giugno-dicembre 2025)

Usage:
    python backtest.py
"""

import ccxt
import pandas as pd
import pandas_ta as ta
import numpy as np
from datetime import datetime, timedelta
from collections import deque
import sys
import warnings

# Importa classi dal bot live
sys.path.append('.')
from live_bot import AlphaEngine, RiskManager

warnings.filterwarnings("ignore")

# === CONFIGURAZIONE BACKTEST ===
SYMBOL = 'BTC/USDT:USDT'
TIMEFRAME = '15m'
BACKTEST_DAYS = 180  # 6 mesi
INITIAL_CAPITAL = 10000.0
SCORE_THRESHOLD_LONG = 3.0
SCORE_THRESHOLD_SHORT = -3.0
RISK_PCT = 0.01

# === CLASSE BACKTEST ENGINE ===
class BacktestEngine:
    def __init__(self, symbol=SYMBOL, initial_capital=INITIAL_CAPITAL):
        self.symbol = symbol
        self.initial_capital = initial_capital
        self.df = None
        self.trades = []
        self.equity_curve = []
        
    def download_historical_data(self, days=BACKTEST_DAYS):
        """Scarica dati storici da Binance"""
        print(f"[INFO] Scaricamento dati storici per {self.symbol}...")
        print(f"[INFO] Periodo: ultimi {days} giorni")
        
        exchange = ccxt.binanceusdm({'enableRateLimit': True})
        
        # Calcola timestamp di inizio (6 mesi fa)
        end_date = datetime.now()
        start_date = end_date - timedelta(days=days)
        since = int(start_date.timestamp() * 1000)
        
        all_candles = []
        current_since = since
        
        # Scarica in chunk (max 1500 candele per chiamata)
        while True:
            print(f"[INFO] Download chunk from {datetime.fromtimestamp(current_since/1000).strftime('%Y-%m-%d %H:%M')}...")
            
            candles = exchange.fetch_ohlcv(
                self.symbol, 
                timeframe=TIMEFRAME, 
                since=current_since,
                limit=1500
            )
            
            if not candles:
                break
                
            all_candles.extend(candles)
            
            # Aggiorna timestamp per prossimo chunk
            current_since = candles[-1][0] + 1
            
            # Stop se abbiamo raggiunto il presente
            if candles[-1][0] >= int(datetime.now().timestamp() * 1000):
                break
        
        print(f"[OK] Scaricate {len(all_candles)} candele")
        
        # Converti in DataFrame
        df = pd.DataFrame(all_candles, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
        df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
        df.set_index('timestamp', inplace=True)
        
        # Calcola indicatori
        print(f"[INFO] Calcolo indicatori tecnici...")
        df = self.calculate_indicators(df)
        
        self.df = df
        print(f"[OK] Dati pronti: {df.index[0]} to {df.index[-1]}")
        return df
    
    def calculate_indicators(self, df):
        """Calcola tutti gli indicatori tecnici"""
        # VWAP
        df.ta.vwap(append=True)
        
        # TWAP
        df['TWAP'] = df['close'].expanding().mean()
        
        # Bollinger Bands
        df.ta.bbands(length=20, std=2, append=True)
        
        # RSI
        df['RSI'] = df.ta.rsi(length=14)
        
        # ATR
        df['ATR'] = df.ta.atr(length=14)
        
        # CVD
        df['delta_vol'] = np.where(df['close'] > df['open'], df['volume'], -df['volume'])
        df['cvd'] = df['delta_vol'].cumsum()
        
        # Fibonacci Levels
        high_20 = df['high'].rolling(20).max()
        low_20 = df['low'].rolling(20).min()
        range_20 = high_20 - low_20
        df['fib_0618'] = high_20 - (range_20 * 0.618)
        df['fib_0786'] = high_20 - (range_20 * 0.786)
        df['fib_0382'] = high_20 - (range_20 * 0.382)
        
        return df
    
    def run_backtest(self, sl_mult=2.0, tp_mult=3.0, score_thresh_long=3.0, score_thresh_short=-3.0, silent=False):
        """Esegue backtest candela per candela con parametri dinamici"""
        if not silent:
            print(f"\n{'='*80}")
            print(f"{'BACKTEST STARTED':^80}")
            print(f"{'='*80}\n")
            print(f"[CONFIG] SL: {sl_mult}x | TP: {tp_mult}x | Thresh: {score_thresh_long}/{score_thresh_short}")
        
        # Inizializza componenti (senza PerformanceTracker per evitare CSV)
        risk_manager = RiskManager(initial_capital=self.initial_capital)
        alpha = AlphaEngine()
        
        # Executor custom per backtest
        class BacktestExecutor:
            def __init__(self, initial_balance):
                self.balance = initial_balance
                self.positions = []
                self.closed_trades = []
                
            def manage(self, current_price, current_idx):
                """Gestisci posizioni con SL/TP"""
                for pos in self.positions[:]:
                    close = False
                    exit_price = current_price
                    
                    if pos['side'] == 'LONG':
                        if current_price <= pos['sl']:
                            close = True
                            exit_price = pos['sl']
                        elif current_price >= pos['tp']:
                            close = True
                            exit_price = pos['tp']
                    else:
                        if current_price >= pos['sl']:
                            close = True
                            exit_price = pos['sl']
                        elif current_price <= pos['tp']:
                            close = True
                            exit_price = pos['tp']
                    
                    if close:
                        pnl = ((exit_price - pos['entry']) * pos['size'] 
                               if pos['side'] == 'LONG' 
                               else (pos['entry'] - exit_price) * pos['size'])
                        
                        self.balance += pnl
                        pnl_pct = pnl / (pos['entry'] * pos['size']) * 100
                        
                        self.closed_trades.append({
                            'entry_idx': pos['entry_idx'],
                            'exit_idx': current_idx,
                            'side': pos['side'],
                            'entry': pos['entry'],
                            'exit': exit_price,
                            'size': pos['size'],
                            'pnl': pnl,
                            'pnl_pct': pnl_pct,
                            'score': pos['score']
                        })
                        
                        self.positions.remove(pos)
            
            def open_trade(self, side, price, atr, score, current_idx):
                """Apri trade"""
                if self.positions:  # Solo 1 trade alla volta
                    return
                
                # Parametri dinamici
                # sl_mult e tp_mult vengono passati dalla funzione esterna
                
                if side == 'LONG':
                    sl = price - (atr * sl_mult)
                    tp = price + (atr * tp_mult)
                else:
                    sl = price + (atr * sl_mult)
                    tp = price - (atr * tp_mult)
                
                risk_amt = self.balance * RISK_PCT
                dist = abs(price - sl)
                if dist == 0:
                    return
                size = risk_amt / dist
                
                if (size * price) > self.balance * 5:
                    size = (self.balance * 5) / price
                
                self.positions.append({
                    'side': side,
                    'entry': price,
                    'size': size,
                    'sl': sl,
                    'tp': tp,
                    'score': score,
                    'entry_idx': current_idx
                })
        
        executor = BacktestExecutor(self.initial_capital)
        
        # Simula mercato candela per candela
        if not silent:
            print(f"[INFO] Simulazione in corso...")
        total_candles = len(self.df)
        
        for i in range(50, total_candles):  # Start da 50 per avere dati sufficienti per indicatori
            # Dati "fino ad ora"
            current_slice = self.df.iloc[:i+1]
            current = current_slice.iloc[-1]
            
            # Mock deriv/dom/ls_ratio per AlphaEngine
            deriv = {
                'price': current['close'],
                'funding_rate': 0.0001,  # Mock
                'open_interest': 0,
                'basis_pct': 0
            }
            
            dom = {'imbalance': 0, 'bid_vol': 0, 'ask_vol': 0}
            ls_ratio = {'long_short_ratio': 1.0}
            
            # Mock feed per Order Blocks, FVG, etc.
            class MockFeed:
                def identify_order_blocks(self, df):
                    return []
                def identify_fvg(self, df):
                    return []
                def detect_liquidity_grab(self, df):
                    return None
                def detect_mss(self, df):
                    return None
            
            feed = MockFeed()
            
            # Calcola score
            score, signals = alpha.analyze(current_slice, deriv, dom, ls_ratio, feed, onchain=None)
            
            # Gestisci posizioni aperte
            executor.manage(current['close'], i)
            
            # Apri nuovi trade
            if not executor.positions:
                atr = current.get('ATR', 0)
                if pd.notna(atr) and atr > 0:
                    if score >= score_thresh_long:
                        executor.open_trade('LONG', current['close'], atr, score, i)
                    elif score <= score_thresh_short:
                        executor.open_trade('SHORT', current['close'], atr, score, i)
            
            # Track equity
            self.equity_curve.append({
                'timestamp': current.name,
                'balance': executor.balance
            })
            
            # Progress
            if not silent and i % 500 == 0:
                progress = (i / total_candles) * 100
                print(f"[PROGRESS] {progress:.1f}% - Balance: ${executor.balance:.2f} - Trades: {len(executor.closed_trades)}")
        
        # Chiudi eventuali posizioni aperte alla fine
        if executor.positions:
            final_price = self.df.iloc[-1]['close']
            executor.manage(final_price, len(self.df)-1)
        
        self.trades = executor.closed_trades
        self.final_balance = executor.balance
        
        if not silent:
            print(f"\n[OK] Backtest completato!")
            print(f"[INFO] Trades chiusi: {len(self.trades)}")
            print(f"[INFO] Balance finale: ${self.final_balance:.2f}\n")
        
        return self.generate_report(silent=silent)
    
    def generate_report(self, silent=False):
        """Genera report dettagliato e restituisce metriche"""
        if not self.trades:
            if not silent: print("[WARNING] Nessun trade eseguito!")
            return {'pnl': 0, 'trades': 0, 'win_rate': 0, 'sharpe': 0, 'dd': 0}
        
        wins = [t for t in self.trades if t['pnl'] > 0]
        losses = [t for t in self.trades if t['pnl'] <= 0]
        
        total_pnl = sum([t['pnl'] for t in self.trades])
        win_rate = len(wins) / len(self.trades) * 100 if self.trades else 0
        
        # Calcola max drawdown
        peak = self.initial_capital
        max_dd = 0
        for equity in self.equity_curve:
            if equity['balance'] > peak:
                peak = equity['balance']
            dd = (peak - equity['balance']) / peak
            if dd > max_dd:
                max_dd = dd
        
        # Sharpe Ratio semplificato
        returns = [t['pnl_pct']/100 for t in self.trades]
        if len(returns) > 1:
            sharpe = (np.mean(returns) / np.std(returns)) * np.sqrt(252) if np.std(returns) > 0 else 0
        else:
            sharpe = 0
            
        metrics = {
            'pnl': total_pnl,
            'pnl_pct': (total_pnl/self.initial_capital)*100,
            'trades': len(self.trades),
            'win_rate': win_rate,
            'sharpe': sharpe,
            'dd': max_dd
        }
        
        if silent:
            return metrics
        
        # === PRINT REPORT ===
        report = f"""
{'='*80}
{'BACKTEST REPORT':^80}
{'='*80}

Symbol: {self.symbol}
Period: {self.df.index[0].strftime('%Y-%m-%d')} to {self.df.index[-1].strftime('%Y-%m-%d')} ({BACKTEST_DAYS} days)
Timeframe: {TIMEFRAME}
Initial Capital: ${self.initial_capital:,.2f}

{'-'*80}
TRADE STATISTICS
{'-'*80}
Total Trades: {len(self.trades)}
Winning Trades: {len(wins)} ({win_rate:.2f}%)
Losing Trades: {len(losses)} ({100-win_rate:.2f}%)

Average Win: ${avg_win:.2f}
Average Loss: ${avg_loss:.2f}
Win/Loss Ratio: {abs(avg_win/avg_loss) if avg_loss != 0 else 0:.2f}

Best Trade: +${best_trade:.2f}
Worst Trade: ${worst_trade:.2f}

{'-'*80}
FINANCIAL PERFORMANCE
{'-'*80}
Total P&L: ${total_pnl:,.2f} ({(total_pnl/self.initial_capital)*100:+.2f}%)
Final Balance: ${self.final_balance:,.2f}

Max Drawdown: {max_dd*100:.2f}%

{'-'*80}
RISK METRICS
{'-'*80}
Sharpe Ratio: {sharpe:.2f}
Win Rate: {win_rate:.2f}%
Expected Value: ${total_pnl/len(self.trades):.2f} per trade

{'='*80}
"""
        
        print(report)
        
        # Salva su file
        report_filename = f"backtest_report_{self.symbol.replace('/', '').replace(':', '')}_{datetime.now().strftime('%Y%m%d')}.txt"
        with open(report_filename, 'w', encoding='utf-8') as f:
            f.write(report)
            f.write("\n\nDETAILED TRADE LOG\n")
            f.write("="*80 + "\n")
            for i, trade in enumerate(self.trades, 1):
                entry_date = self.df.index[trade['entry_idx']].strftime('%Y-%m-%d %H:%M')
                exit_date = self.df.index[trade['exit_idx']].strftime('%Y-%m-%d %H:%M')
                f.write(f"\nTrade #{i}\n")
                f.write(f"  Entry: {entry_date} @ ${trade['entry']:.4f} ({trade['side']})\n")
                f.write(f"  Exit:  {exit_date} @ ${trade['exit']:.4f}\n")
                f.write(f"  P&L: ${trade['pnl']:.2f} ({trade['pnl_pct']:+.2f}%)\n")
                f.write(f"  Score: {trade['score']:.1f}\n")
        
        print(f"[OK] Report salvato in: {report_filename}\n")
        return report_filename


# === MAIN ===
def main():
    print("\n" + "="*80)
    print("BACKTESTING SYSTEM - Trading Bot".center(80))
    print("="*80 + "\n")
    
    # Permetti di scegliere crypto
    symbol_input = input("Inserisci Crypto da testare (default: BTC): ").strip() or "BTC"
    
    # Costruisci symbol
    if '/' not in symbol_input:
        symbol = f"{symbol_input.upper()}/USDT:USDT"
    else:
        symbol = symbol_input
    
    # Crea engine
    engine = BacktestEngine(symbol=symbol)
    
    # Download dati
    engine.download_historical_data(days=BACKTEST_DAYS)
    
    # Run backtest
    engine.run_backtest()
    
    print("[INFO] Backtest completato! Controlla il report generato.")


if __name__ == "__main__":
    main()
