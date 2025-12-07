"""
SENTIMENT AGGREGATOR
Combina tutti gli scrapers e produce score aggregato per crypto
"""

import sys
import json
import os
from datetime import datetime

sys.path.append('.')
from config import CRYPTO_KEYWORDS, CACHE_FILE, UPDATE_INTERVAL_SECONDS
from scrapers.reddit import get_reddit_scraper
from scrapers.news import NewsScraper, FearGreedIndex
from analysis.sentiment import SentimentAnalyzer


class SentimentAggregator:
    """
    Aggrega sentiment da tutte le fonti e produce score finale.
    
    Output:
    {
        'BTC': {
            'score': 0.72,          # -1 to 1
            'normalized': 0.86,     # 0 to 1 (per ML filter)
            'label': 'bullish',
            'volume': 150,          # numero di menzioni
            'sources': {'reddit': 0.65, 'news': 0.80}
        },
        ...
    }
    """
    
    def __init__(self):
        self.reddit = get_reddit_scraper()
        self.news = NewsScraper()
        self.fng = FearGreedIndex()
        self.sentiment = SentimentAnalyzer()
        
        self.cache = {}
        self.last_update = None
        
        # Carica cache se esiste
        self._load_cache()
        
        print("[OK] Sentiment Aggregator inizializzato")
    
    def _load_cache(self):
        """Carica cache da file"""
        try:
            if os.path.exists(CACHE_FILE):
                with open(CACHE_FILE, 'r') as f:
                    data = json.load(f)
                    self.cache = data.get('sentiment', {})
                    self.last_update = datetime.fromisoformat(data['updated']) if data.get('updated') else None
        except:
            pass
    
    def _save_cache(self):
        """Salva cache su file"""
        try:
            with open(CACHE_FILE, 'w') as f:
                json.dump({
                    'updated': datetime.now().isoformat(),
                    'sentiment': self.cache
                }, f, indent=2)
        except Exception as e:
            print(f"[WARNING] Cache save failed: {e}")
    
    def get_crypto_sentiment(self, crypto_symbol, force_refresh=False):
        """
        Calcola sentiment per una singola crypto.
        
        Args:
            crypto_symbol: es. 'BTC', 'ETH'
            force_refresh: ignora cache
            
        Returns:
            dict con score, label, volume, sources
        """
        # Check cache
        if not force_refresh and crypto_symbol in self.cache:
            cached = self.cache[crypto_symbol]
            cache_time = datetime.fromisoformat(cached['updated'])
            if (datetime.now() - cache_time).seconds < UPDATE_INTERVAL_SECONDS:
                return cached
        
        print(f"[INFO] Analizzando sentiment per {crypto_symbol}...")
        
        # Raccogli dati da tutte le fonti
        reddit_posts = self.reddit.get_posts(crypto_symbol, limit=30)
        news_items = self.news.get_all_news(crypto_symbol, limit=20)
        
        # Analizza sentiment Reddit
        reddit_texts = [f"{p['title']} {p['text']}" for p in reddit_posts]
        reddit_sentiment = self.sentiment.analyze_batch(reddit_texts)
        
        # Analizza sentiment News
        news_texts = [f"{n['title']} {n['text']}" for n in news_items]
        news_sentiment = self.sentiment.analyze_batch(news_texts)
        
        # Fear & Greed (global, non per crypto)
        fng_data = self.fng.get_current()
        fng_score = (fng_data['value'] / 50 - 1) if fng_data else 0  # Normalizza -1 to 1
        
        # Calcola score pesato
        weights = {'reddit': 0.4, 'news': 0.4, 'fng': 0.2}
        
        weighted_score = (
            reddit_sentiment['score'] * weights['reddit'] +
            news_sentiment['score'] * weights['news'] +
            fng_score * weights['fng']
        )
        
        # Determina label
        if weighted_score > 0.15:
            label = 'bullish'
        elif weighted_score < -0.15:
            label = 'bearish'
        else:
            label = 'neutral'
        
        result = {
            'symbol': crypto_symbol,
            'score': round(weighted_score, 3),
            'normalized': round((weighted_score + 1) / 2, 3),  # 0-1 per ML
            'label': label,
            'volume': len(reddit_posts) + len(news_items),
            'sources': {
                'reddit': round(reddit_sentiment['score'], 3),
                'news': round(news_sentiment['score'], 3),
                'fng': round(fng_score, 3) if fng_data else None
            },
            'details': {
                'reddit_count': len(reddit_posts),
                'news_count': len(news_items),
                'fng_value': fng_data['value'] if fng_data else None,
                'fng_label': fng_data['label'] if fng_data else None
            },
            'updated': datetime.now().isoformat()
        }
        
        # Salva in cache
        self.cache[crypto_symbol] = result
        self._save_cache()
        
        return result
    
    def get_all_sentiment(self, cryptos=None, force_refresh=False):
        """
        Calcola sentiment per tutte le crypto.
        
        Args:
            cryptos: lista di simboli (default: tutti in CRYPTO_KEYWORDS)
            
        Returns:
            dict {symbol: sentiment_data}
        """
        if cryptos is None:
            cryptos = list(CRYPTO_KEYWORDS.keys())
        
        results = {}
        for crypto in cryptos:
            results[crypto] = self.get_crypto_sentiment(crypto, force_refresh)
        
        return results
    
    def get_trading_signal(self, crypto_symbol):
        """
        Genera segnale di trading basato su sentiment.
        
        Returns:
            dict con 'signal' (+1, 0, -1), 'score', 'confidence'
        """
        sentiment = self.get_crypto_sentiment(crypto_symbol)
        
        if sentiment['score'] > 0.3:
            signal = 1  # LONG
        elif sentiment['score'] < -0.3:
            signal = -1  # SHORT
        else:
            signal = 0  # NEUTRAL
        
        return {
            'signal': signal,
            'score': sentiment['score'],
            'label': sentiment['label'],
            'confidence': abs(sentiment['score']),
            'volume': sentiment['volume']
        }


# === TEST ===
if __name__ == "__main__":
    agg = SentimentAggregator()
    
    print("\n" + "="*60)
    print("SENTIMENT ANALYSIS")
    print("="*60)
    
    # Test su BTC
    btc = agg.get_crypto_sentiment('BTC', force_refresh=True)
    
    print(f"\n{btc['symbol']}:")
    print(f"  Score: {btc['score']:+.2f} ({btc['label'].upper()})")
    print(f"  Volume: {btc['volume']} menzioni")
    print(f"  Sources:")
    for src, score in btc['sources'].items():
        if score is not None:
            print(f"    - {src}: {score:+.2f}")
    
    # Trading signal
    signal = agg.get_trading_signal('BTC')
    print(f"\n  Trading Signal: {'+' if signal['signal'] > 0 else '-' if signal['signal'] < 0 else '='} ({signal['label']})")
