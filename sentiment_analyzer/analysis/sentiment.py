"""
SENTIMENT ANALYSIS ENGINE
Analizza testo e assegna score positivo/negativo
"""

# Prova modelli sentiment
try:
    from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
    VADER_AVAILABLE = True
except ImportError:
    VADER_AVAILABLE = False

try:
    from textblob import TextBlob
    TEXTBLOB_AVAILABLE = True
except ImportError:
    TEXTBLOB_AVAILABLE = False

import re


class SentimentAnalyzer:
    """
    Analizzatore sentiment multi-modello.
    Usa VADER (ottimo per social media) con fallback a TextBlob.
    """
    
    def __init__(self):
        self.vader = None
        self.method = None
        
        if VADER_AVAILABLE:
            self.vader = SentimentIntensityAnalyzer()
            self.method = 'vader'
            print("[OK] Sentiment analyzer (VADER) inizializzato")
        elif TEXTBLOB_AVAILABLE:
            self.method = 'textblob'
            print("[OK] Sentiment analyzer (TextBlob) inizializzato")
        else:
            self.method = 'keywords'
            print("[WARNING] Nessun modello sentiment disponibile. Usando keywords. Installa: pip install vaderSentiment")
    
    def preprocess(self, text):
        """Pulisce il testo prima dell'analisi"""
        if not text:
            return ""
        
        # Rimuovi URL
        text = re.sub(r'http\S+|www\.\S+', '', text)
        
        # Rimuovi menzioni @user
        text = re.sub(r'@\w+', '', text)
        
        # Rimuovi hashtag (mantieni il testo)
        text = re.sub(r'#(\w+)', r'\1', text)
        
        # Rimuovi caratteri speciali eccetto punteggiatura base
        text = re.sub(r'[^\w\s.,!?\'"-]', '', text)
        
        # Normalizza spazi
        text = ' '.join(text.split())
        
        return text.strip()
    
    def analyze(self, text):
        """
        Analizza sentiment di un testo.
        
        Returns:
            dict con 'score' (-1 to 1), 'label' (positive/negative/neutral)
        """
        text = self.preprocess(text)
        
        if not text:
            return {'score': 0, 'label': 'neutral', 'confidence': 0}
        
        if self.method == 'vader':
            return self._analyze_vader(text)
        elif self.method == 'textblob':
            return self._analyze_textblob(text)
        else:
            return self._analyze_keywords(text)
    
    def _analyze_vader(self, text):
        """Analisi con VADER (ottimizzato per social media)"""
        scores = self.vader.polarity_scores(text)
        compound = scores['compound']  # -1 to 1
        
        if compound >= 0.05:
            label = 'positive'
        elif compound <= -0.05:
            label = 'negative'
        else:
            label = 'neutral'
        
        return {
            'score': compound,
            'label': label,
            'confidence': abs(compound),
            'details': scores
        }
    
    def _analyze_textblob(self, text):
        """Analisi con TextBlob"""
        blob = TextBlob(text)
        polarity = blob.sentiment.polarity  # -1 to 1
        
        if polarity > 0.1:
            label = 'positive'
        elif polarity < -0.1:
            label = 'negative'
        else:
            label = 'neutral'
        
        return {
            'score': polarity,
            'label': label,
            'confidence': abs(polarity)
        }
    
    def _analyze_keywords(self, text):
        """Fallback: analisi basata su keywords"""
        text_lower = text.lower()
        
        positive_words = [
            'bullish', 'moon', 'pump', 'gains', 'profit', 'up', 'high', 'buy',
            'breakout', 'rally', 'surge', 'soar', 'boom', 'win', 'bull', 'growth',
            'adoption', 'partnership', 'launch', 'upgrade', 'success', 'ath',
            'long', 'hodl', 'diamond', 'hands'
        ]
        
        negative_words = [
            'bearish', 'crash', 'dump', 'loss', 'down', 'low', 'sell', 'fear',
            'scam', 'fraud', 'hack', 'stolen', 'fail', 'bear', 'decline', 'drop',
            'plunge', 'tank', 'collapse', 'warning', 'risk', 'short', 'rekt',
            'bubble', 'dead', 'ban', 'regulation'
        ]
        
        pos_count = sum(1 for w in positive_words if w in text_lower)
        neg_count = sum(1 for w in negative_words if w in text_lower)
        
        total = pos_count + neg_count
        if total == 0:
            return {'score': 0, 'label': 'neutral', 'confidence': 0}
        
        score = (pos_count - neg_count) / total
        
        if score > 0.2:
            label = 'positive'
        elif score < -0.2:
            label = 'negative'
        else:
            label = 'neutral'
        
        return {
            'score': score,
            'label': label,
            'confidence': abs(score),
            'pos_words': pos_count,
            'neg_words': neg_count
        }
    
    def analyze_batch(self, texts):
        """Analizza lista di testi e ritorna score aggregato"""
        if not texts:
            return {'score': 0, 'label': 'neutral', 'count': 0}
        
        scores = [self.analyze(t)['score'] for t in texts]
        avg_score = sum(scores) / len(scores)
        
        if avg_score > 0.1:
            label = 'positive'
        elif avg_score < -0.1:
            label = 'negative'
        else:
            label = 'neutral'
        
        return {
            'score': avg_score,
            'label': label,
            'count': len(texts),
            'positive_count': sum(1 for s in scores if s > 0.05),
            'negative_count': sum(1 for s in scores if s < -0.05),
            'neutral_count': sum(1 for s in scores if -0.05 <= s <= 0.05)
        }


# === TEST ===
if __name__ == "__main__":
    analyzer = SentimentAnalyzer()
    
    test_texts = [
        "Bitcoin is going to the moon! 🚀 Bullish on BTC!",
        "Crypto market crash incoming, sell everything now!",
        "The price of ETH remained stable today.",
        "This new partnership will bring massive adoption.",
        "Warning: this looks like a massive scam, stay away!"
    ]
    
    print("\n[TEST] Sentiment Analysis\n" + "="*50)
    
    for text in test_texts:
        result = analyzer.analyze(text)
        print(f"\n\"{text[:50]}...\"")
        print(f"  → Score: {result['score']:.2f} | Label: {result['label']}")
