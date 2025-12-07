"""
SENTIMENT ANALYZER - Entry Point
Sistema di analisi sentiment per crypto trading

Usage:
    python main.py              # Analisi singola crypto
    python main.py --all        # Analisi tutte le crypto
    python main.py --monitor    # Monitoraggio continuo
"""

import sys
import time
import argparse
from datetime import datetime

from config import CRYPTO_KEYWORDS, UPDATE_INTERVAL_SECONDS
from aggregator import SentimentAggregator


def print_sentiment_table(sentiments):
    """Stampa tabella formattata dei sentiment"""
    print("\n" + "="*70)
    print(f"{'CRYPTO SENTIMENT ANALYSIS':^70}")
    print(f"{'Updated: ' + datetime.now().strftime('%Y-%m-%d %H:%M:%S'):^70}")
    print("="*70)
    
    print(f"\n{'Symbol':<8} {'Score':>10} {'Label':>12} {'Volume':>10} {'Reddit':>10} {'News':>10}")
    print("-"*70)
    
    for symbol, data in sentiments.items():
        score_bar = '█' * int(abs(data['score']) * 10)
        sign = '+' if data['score'] > 0 else ''
        
        reddit = data['sources'].get('reddit', 0)
        news = data['sources'].get('news', 0)
        
        print(f"{symbol:<8} {sign}{data['score']:>9.2f} {data['label']:>12} {data['volume']:>10} {reddit:>+10.2f} {news:>+10.2f}")
    
    print("-"*70)
    
    # Fear & Greed globale
    fng = next(iter(sentiments.values()))['details'].get('fng_value')
    fng_label = next(iter(sentiments.values()))['details'].get('fng_label')
    if fng:
        print(f"\n📊 Fear & Greed Index: {fng} ({fng_label})")


def main():
    parser = argparse.ArgumentParser(description='Crypto Sentiment Analyzer')
    parser.add_argument('--all', action='store_true', help='Analizza tutte le crypto')
    parser.add_argument('--monitor', action='store_true', help='Monitoraggio continuo')
    parser.add_argument('--crypto', type=str, default='BTC', help='Crypto da analizzare')
    args = parser.parse_args()
    
    print("\n" + "="*60)
    print("CRYPTO SENTIMENT ANALYZER")
    print("="*60)
    
    agg = SentimentAggregator()
    
    if args.monitor:
        # Monitoraggio continuo
        print(f"\n[INFO] Monitoraggio attivo (refresh ogni {UPDATE_INTERVAL_SECONDS}s)")
        print("[INFO] Premi CTRL+C per fermare\n")
        
        cryptos = list(CRYPTO_KEYWORDS.keys())[:5]  # Top 5
        
        while True:
            try:
                sentiments = agg.get_all_sentiment(cryptos, force_refresh=True)
                print_sentiment_table(sentiments)
                
                print(f"\n[INFO] Prossimo aggiornamento tra {UPDATE_INTERVAL_SECONDS}s...")
                time.sleep(UPDATE_INTERVAL_SECONDS)
                
            except KeyboardInterrupt:
                print("\n[INFO] Monitoraggio terminato.")
                break
    
    elif args.all:
        # Tutte le crypto
        print("\n[INFO] Analizzando tutte le crypto...")
        sentiments = agg.get_all_sentiment(force_refresh=True)
        print_sentiment_table(sentiments)
    
    else:
        # Singola crypto
        crypto = args.crypto.upper()
        print(f"\n[INFO] Analizzando {crypto}...")
        
        sentiment = agg.get_crypto_sentiment(crypto, force_refresh=True)
        signal = agg.get_trading_signal(crypto)
        
        print(f"\n{'='*50}")
        print(f"{crypto} SENTIMENT ANALYSIS")
        print(f"{'='*50}")
        print(f"\nOverall Score: {sentiment['score']:+.2f} ({sentiment['label'].upper()})")
        print(f"Normalized (0-1): {sentiment['normalized']:.2f}")
        print(f"Mentions: {sentiment['volume']}")
        
        print(f"\nSources:")
        for src, score in sentiment['sources'].items():
            if score is not None:
                print(f"  • {src.capitalize()}: {score:+.2f}")
        
        print(f"\n{'='*50}")
        print(f"TRADING SIGNAL")
        print(f"{'='*50}")
        
        if signal['signal'] > 0:
            print(f"\n🟢 BULLISH (+{signal['confidence']:.0%} confidence)")
        elif signal['signal'] < 0:
            print(f"\n🔴 BEARISH ({signal['confidence']:.0%} confidence)")
        else:
            print(f"\n⚪ NEUTRAL")
        
        print(f"\n[OK] Risultati salvati in sentiment_cache.json")


if __name__ == "__main__":
    main()
