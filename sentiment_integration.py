"""
SENTIMENT INTEGRATION
Modulo per integrare il sentiment analyzer nel trading bot.
Importa questo modulo da live_bot.py per avere accesso al sentiment.
"""

import sys
import os

# Aggiungi path del sentiment_analyzer
SENTIMENT_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'sentiment_analyzer')
sys.path.insert(0, SENTIMENT_DIR)

try:
    from aggregator import SentimentAggregator
    SENTIMENT_AVAILABLE = True
except ImportError as e:
    SENTIMENT_AVAILABLE = False
    print(f"[WARNING] Sentiment analyzer non disponibile: {e}")


class SentimentSignal:
    """
    Wrapper per usare il sentiment nel trading bot.
    Fornisce segnali compatibili con AlphaEngine.
    """
    
    def __init__(self, update_interval=300):
        """
        Args:
            update_interval: secondi tra aggiornamenti sentiment (default 5 min)
        """
        self.enabled = False
        self.aggregator = None
        self.cache = {}
        self.update_interval = update_interval
        
        if SENTIMENT_AVAILABLE:
            try:
                self.aggregator = SentimentAggregator()
                self.enabled = True
                print("[OK] Sentiment Signal inizializzato")
            except Exception as e:
                print(f"[WARNING] Sentiment init error: {e}")
    
    def get_signal(self, symbol):
        """
        Ottiene segnale sentiment per una crypto.
        
        Args:
            symbol: es. 'BTC', 'ETH'
            
        Returns:
            dict con:
                - score: -1 to 1
                - signal: +1 (bullish), 0 (neutral), -1 (bearish)
                - label: 'bullish'/'neutral'/'bearish'
                - confidence: 0 to 1
        """
        if not self.enabled:
            return {'score': 0, 'signal': 0, 'label': 'neutral', 'confidence': 0}
        
        try:
            # Estrai simbolo base (BTC da BTC/USDT:USDT)
            symbol_base = symbol.split('/')[0] if '/' in symbol else symbol
            
            # Ottieni sentiment (usa cache interna dell'aggregator)
            sentiment = self.aggregator.get_crypto_sentiment(symbol_base)
            trading_signal = self.aggregator.get_trading_signal(symbol_base)
            
            return {
                'score': sentiment['score'],
                'signal': trading_signal['signal'],
                'label': sentiment['label'],
                'confidence': abs(sentiment['score']),
                'volume': sentiment['volume'],
                'sources': sentiment['sources']
            }
        except Exception as e:
            print(f"[WARNING] Sentiment error for {symbol}: {e}")
            return {'score': 0, 'signal': 0, 'label': 'neutral', 'confidence': 0}
    
    def should_trade(self, symbol, side):
        """
        Verifica se il sentiment supporta la direzione del trade.
        
        Args:
            symbol: es. 'BTC'
            side: 'LONG' o 'SHORT'
            
        Returns:
            tuple (should_trade: bool, reason: str)
        """
        if not self.enabled:
            return True, "Sentiment non attivo"
        
        signal = self.get_signal(symbol)
        
        # Se sentiment è neutrale, permetti il trade
        if signal['signal'] == 0:
            return True, f"Sentiment neutrale ({signal['score']:+.2f})"
        
        # Verifica allineamento
        if side == 'LONG' and signal['signal'] > 0:
            return True, f"Sentiment bullish ({signal['score']:+.2f}) supporta LONG"
        elif side == 'SHORT' and signal['signal'] < 0:
            return True, f"Sentiment bearish ({signal['score']:+.2f}) supporta SHORT"
        elif side == 'LONG' and signal['signal'] < 0:
            # Sentiment contrario ma non blocchiamo, solo warning
            if signal['confidence'] > 0.3:
                return False, f"Sentiment bearish ({signal['score']:+.2f}) BLOCCA LONG"
            return True, f"Sentiment leggermente bearish, LONG permesso"
        elif side == 'SHORT' and signal['signal'] > 0:
            if signal['confidence'] > 0.3:
                return False, f"Sentiment bullish ({signal['score']:+.2f}) BLOCCA SHORT"
            return True, f"Sentiment leggermente bullish, SHORT permesso"
        
        return True, "Sentiment OK"
    
    def get_score_bonus(self, symbol, side):
        """
        Calcola bonus/malus da aggiungere allo score del trade.
        
        Args:
            symbol: es. 'BTC'
            side: 'LONG' o 'SHORT'
            
        Returns:
            float: bonus da -1 a +1
        """
        if not self.enabled:
            return 0
        
        signal = self.get_signal(symbol)
        sentiment_score = signal['score']
        
        # Se sentiment allineato con direzione, bonus
        # Se contrario, malus
        if side == 'LONG':
            return sentiment_score  # Positivo = bonus, negativo = malus
        else:  # SHORT
            return -sentiment_score  # Negativo = bonus per short, positivo = malus


# Singleton per uso globale
_sentiment_signal = None

def get_sentiment_signal():
    """Factory function per ottenere istanza singleton"""
    global _sentiment_signal
    if _sentiment_signal is None:
        _sentiment_signal = SentimentSignal()
    return _sentiment_signal


# === TEST ===
if __name__ == "__main__":
    signal = SentimentSignal()
    
    print("\n[TEST] Sentiment Signal")
    print("="*50)
    
    for crypto in ['BTC', 'ETH', 'SOL']:
        result = signal.get_signal(crypto)
        print(f"\n{crypto}:")
        print(f"  Score: {result['score']:+.2f}")
        print(f"  Signal: {result['signal']} ({result['label']})")
        
        # Test should_trade
        should_long, reason = signal.should_trade(crypto, 'LONG')
        print(f"  LONG: {'✅' if should_long else '❌'} - {reason}")
