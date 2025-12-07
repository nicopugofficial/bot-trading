"""
BACKTEST CON ML FILTER
Confronta performance: Solo Strategia vs Strategia + ML Filter

Usage:
    python backtest_ml.py BTC
    python backtest_ml.py ALL
"""

import sys
import os
import numpy as np
import pandas as pd
from datetime import datetime

# Importa da altri moduli
from backtest import BacktestEngine
from live_bot import AlphaEngine, SYMBOL_CONFIG

# Prova import ML Filter
try:
    from ml_filter import MLFilter
    ML_AVAILABLE = True
except ImportError:
    ML_AVAILABLE = False
    print("[WARNING] ML Filter non disponibile")

RISK_PCT = 0.01

def run_comparison(symbol, use_ml=False):
    """Esegue backtest con o senza ML filter"""
    
    # Ottieni configurazione
    symbol_base = symbol.split('/')[0]
    config = SYMBOL_CONFIG.get(symbol_base, SYMBOL_CONFIG['DEFAULT'])
    
    engine = BacktestEngine(symbol=symbol)
    engine.download_historical_data(days=180)
    
    df = engine.df
    alpha = AlphaEngine()
    
    # Carica ML filter se richiesto
    ml_filter = None
    if use_ml and ML_AVAILABLE:
        ml_filter = MLFilter(symbol_base)
        if not ml_filter.enabled:
            ml_filter = None
    
    # Parametri
    sl_mult = config['sl']
    tp_mult = config['tp']
    thresh_long = config['thresh_long']
    thresh_short = config['thresh_short']
    
    # Variabili tracking
    balance = 10000.0
    positions = []
    trades = []
    equity_curve = []
    ml_filtered = 0
    ml_approved = 0
    
    total_candles = len(df)
    
    for i in range(50, total_candles):
        current_slice = df.iloc[:i+1]
        current = current_slice.iloc[-1]
        price = current['close']
        
        # Mock data
        deriv = {'price': price, 'funding_rate': 0.0001, 'open_interest': 0, 'basis_pct': 0}
        dom = {'imbalance': 0, 'bid_vol': 0, 'ask_vol': 0}
        ls_ratio = {'long_short_ratio': 1.0}
        
        class MockFeed:
            def identify_order_blocks(self, df): return []
            def identify_fvg(self, df): return []
            def detect_liquidity_grab(self, df): return None
            def detect_mss(self, df): return None
        
        # Calcola score
        score, signals = alpha.analyze(current_slice, deriv, dom, ls_ratio, MockFeed(), onchain=None)
        
        # Gestisci posizioni aperte
        for pos in positions[:]:
            close = False
            exit_price = price
            
            if pos['side'] == 'LONG':
                if price <= pos['sl']:
                    close, exit_price = True, pos['sl']
                elif price >= pos['tp']:
                    close, exit_price = True, pos['tp']
            else:
                if price >= pos['sl']:
                    close, exit_price = True, pos['sl']
                elif price <= pos['tp']:
                    close, exit_price = True, pos['tp']
            
            if close:
                pnl = ((exit_price - pos['entry']) * pos['size'] 
                       if pos['side'] == 'LONG' 
                       else (pos['entry'] - exit_price) * pos['size'])
                balance += pnl
                trades.append({
                    'pnl': pnl,
                    'pnl_pct': pnl / (pos['entry'] * pos['size']) * 100
                })
                positions.remove(pos)
        
        # Apri nuovi trade
        if not positions:
            atr = current.get('ATR', 0)
            if pd.notna(atr) and atr > 0:
                side = None
                if score >= thresh_long:
                    side = 'LONG'
                elif score <= thresh_short:
                    side = 'SHORT'
                
                if side:
                    # Applica ML filter se attivo
                    should_trade = True
                    if ml_filter:
                        should_trade, prob = ml_filter.should_trade(current_slice, score, side)
                        if should_trade:
                            ml_approved += 1
                        else:
                            ml_filtered += 1
                    
                    if should_trade:
                        # Apri trade
                        if side == 'LONG':
                            sl = price - (atr * sl_mult)
                            tp = price + (atr * tp_mult)
                        else:
                            sl = price + (atr * sl_mult)
                            tp = price - (atr * tp_mult)
                        
                        risk_amt = balance * RISK_PCT
                        dist = abs(price - sl)
                        if dist > 0:
                            size = risk_amt / dist
                            if (size * price) > balance * 5:
                                size = (balance * 5) / price
                            
                            positions.append({
                                'side': side,
                                'entry': price,
                                'size': size,
                                'sl': sl,
                                'tp': tp
                            })
        
        equity_curve.append(balance)
    
    # Chiudi posizioni aperte
    for pos in positions:
        pnl = ((df.iloc[-1]['close'] - pos['entry']) * pos['size'] 
               if pos['side'] == 'LONG' 
               else (pos['entry'] - df.iloc[-1]['close']) * pos['size'])
        balance += pnl
        trades.append({'pnl': pnl, 'pnl_pct': pnl / (pos['entry'] * pos['size']) * 100})
    
    # Calcola metriche
    total_pnl = balance - 10000.0
    pnl_pct = (total_pnl / 10000.0) * 100
    win_rate = len([t for t in trades if t['pnl'] > 0]) / len(trades) * 100 if trades else 0
    
    # Max drawdown
    peak = 10000.0
    max_dd = 0
    for eq in equity_curve:
        if eq > peak: peak = eq
        dd = (peak - eq) / peak
        if dd > max_dd: max_dd = dd
    
    # Sharpe
    returns = [t['pnl_pct']/100 for t in trades]
    sharpe = (np.mean(returns) / np.std(returns)) * np.sqrt(252) if len(returns) > 1 and np.std(returns) > 0 else 0
    
    return {
        'symbol': symbol_base,
        'pnl': total_pnl,
        'pnl_pct': pnl_pct,
        'trades': len(trades),
        'win_rate': win_rate,
        'sharpe': sharpe,
        'dd': max_dd * 100,
        'ml_filtered': ml_filtered,
        'ml_approved': ml_approved
    }

def main():
    if len(sys.argv) > 1:
        symbol = sys.argv[1].upper()
    else:
        symbol = input("Inserisci crypto (es. BTC, ALL): ").strip().upper() or 'BTC'
    
    print("\n" + "="*70)
    print("BACKTEST COMPARISON: STRATEGIA vs STRATEGIA + ML")
    print("="*70)
    
    if symbol == 'ALL':
        cryptos = ['BTC', 'ETH', 'SOL', 'XRP', 'DOGE']
    else:
        cryptos = [symbol]
    
    results = []
    
    for crypto in cryptos:
        sym = f"{crypto}/USDT:USDT"
        print(f"\n{'='*70}")
        print(f"TESTING: {crypto}")
        print("="*70)
        
        # Test SENZA ML
        print("\n[1/2] Backtest SENZA ML Filter...")
        res_no_ml = run_comparison(sym, use_ml=False)
        
        # Test CON ML
        print("\n[2/2] Backtest CON ML Filter...")
        res_ml = run_comparison(sym, use_ml=True)
        
        results.append({
            'symbol': crypto,
            'no_ml': res_no_ml,
            'ml': res_ml
        })
    
    # === STAMPA RISULTATI ===
    print("\n" + "="*70)
    print("RISULTATI COMPARAZIONE")
    print("="*70)
    print(f"\n{'Crypto':<8} {'SENZA ML':>12} {'CON ML':>12} {'Diff':>10} {'Trades':>10} {'Filtrati':>10}")
    print("-"*70)
    
    for r in results:
        no_ml = r['no_ml']
        ml = r['ml']
        diff = ml['pnl_pct'] - no_ml['pnl_pct']
        diff_icon = "↑" if diff > 0 else "↓" if diff < 0 else "="
        
        print(f"{r['symbol']:<8} {no_ml['pnl_pct']:>+11.1f}% {ml['pnl_pct']:>+11.1f}% {diff:>+9.1f}% {ml['trades']:>10} {ml['ml_filtered']:>10}")
    
    print("-"*70)
    
    # Salva risultati
    with open('backtest_ml_comparison.txt', 'w') as f:
        f.write("BACKTEST COMPARISON: STRATEGIA vs STRATEGIA + ML\n")
        f.write("="*70 + "\n\n")
        for r in results:
            f.write(f"\n{r['symbol']}:\n")
            f.write(f"  Senza ML: {r['no_ml']['pnl_pct']:+.2f}% | {r['no_ml']['trades']} trades | WR: {r['no_ml']['win_rate']:.1f}%\n")
            f.write(f"  Con ML:   {r['ml']['pnl_pct']:+.2f}% | {r['ml']['trades']} trades | WR: {r['ml']['win_rate']:.1f}%\n")
            f.write(f"  Filtrati: {r['ml']['ml_filtered']} | Approvati: {r['ml']['ml_approved']}\n")
    
    print(f"\n[OK] Risultati salvati in: backtest_ml_comparison.txt")

if __name__ == "__main__":
    main()
