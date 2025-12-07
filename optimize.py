"""
OPTIMIZATION SYSTEM - Trading Bot
Esegue Grid Search per trovare i parametri migliori su BTC.

Usage:
    python optimize.py
"""

import sys
import itertools
from backtest import BacktestEngine

# === CONFIGURAZIONE GRID SEARCH ===
# Usa argomento CLI o default BTC
if len(sys.argv) > 1:
    crypto = sys.argv[1].upper()
else:
    crypto = input("Inserisci Crypto da ottimizzare (default: BTC): ").strip().upper() or 'BTC'

SYMBOL = f'{crypto}/USDT:USDT'

# Parametri da testare
SL_MULTS = [1.5, 2.0, 2.5]
TP_MULTS = [2.0, 3.0, 4.0]
SCORE_THRESHOLDS = [2.5, 3.0, 3.5]

def main():
    print(f"\n{'='*60}")
    print(f"OPTIMIZATION STARTED: {SYMBOL}")
    print(f"{'='*60}\n")
    
    # Inizializza engine e scarica dati una volta sola
    engine = BacktestEngine(symbol=SYMBOL)
    engine.download_historical_data(days=180)
    
    results = []
    total_combinations = len(SL_MULTS) * len(TP_MULTS) * len(SCORE_THRESHOLDS)
    count = 0
    
    print(f"\n[INFO] Testing {total_combinations} combinations...")
    
    # Grid Search Loop
    for sl in SL_MULTS:
        for tp in TP_MULTS:
            for thresh in SCORE_THRESHOLDS:
                count += 1
                print(f"[{count}/{total_combinations}] Testing SL:{sl} TP:{tp} Thresh:{thresh}...", end='\r')
                
                # Esegui backtest silenzioso
                # Reset equity curve e trades per ogni iterazione
                engine.trades = []
                engine.equity_curve = []
                
                metrics = engine.run_backtest(
                    sl_mult=sl,
                    tp_mult=tp,
                    score_thresh_long=thresh,
                    score_thresh_short=-thresh,
                    silent=True
                )
                
                results.append({
                    'sl': sl,
                    'tp': tp,
                    'thresh': thresh,
                    **metrics
                })
    
    print(f"\n\n[OK] Optimization Completed!")
    
    # Ordina per P&L decrescente
    sorted_results = sorted(results, key=lambda x: x['pnl'], reverse=True)
    
    # Stampa Top 5
    print(f"\n{'='*60}")
    print(f"TOP 5 CONFIGURATIONS ({SYMBOL})")
    print(f"{'='*60}")
    print(f"{'#':<3} {'SL':<5} {'TP':<5} {'Thresh':<7} {'P&L ($)':<10} {'Win%':<7} {'DD%':<7}")
    print("-" * 60)
    
    for i, res in enumerate(sorted_results[:5], 1):
        print(f"{i:<3} {res['sl']:<5} {res['tp']:<5} {res['thresh']:<7} {res['pnl']:<10.2f} {res['win_rate']:<7.1f} {res['dd']*100:<7.1f}")
        
    # Salva su file
    with open('optimization_results.txt', 'w') as f:
        f.write(f"OPTIMIZATION RESULTS FOR {SYMBOL}\n")
        f.write("="*60 + "\n")
        f.write(f"{'Rank':<5} {'SL':<5} {'TP':<5} {'Thresh':<7} {'P&L':<10} {'Win%':<7} {'DD%':<7}\n")
        f.write("-" * 60 + "\n")
        for i, res in enumerate(sorted_results, 1):
            f.write(f"{i:<5} {res['sl']:<5} {res['tp']:<5} {res['thresh']:<7} {res['pnl']:<10.2f} {res['win_rate']:<7.1f} {res['dd']*100:<7.1f}\n")
            
    print(f"\n[INFO] Risultati salvati in optimization_results.txt")

if __name__ == "__main__":
    main()
