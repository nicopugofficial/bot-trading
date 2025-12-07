"""
ML FILTER - Classe per caricare e applicare il modello LightGBM nel bot live
"""

import os
import pickle
import pandas as pd
import numpy as np

class MLFilter:
    """Filtro ML per valutare probabilità di successo di un trade"""
    
    def __init__(self, symbol='ALL'):
        self.model = None
        self.features = None
        self.threshold = 0.5
        self.enabled = False
        
        self._load_model(symbol)
    
    def _load_model(self, symbol):
        """Carica modello salvato"""
        model_dir = "ml_models"
        
        # Prova prima modello specifico, poi ALL
        paths = [
            os.path.join(model_dir, f"trade_filter_{symbol.lower()}.pkl"),
            os.path.join(model_dir, "trade_filter_all.pkl")
        ]
        
        for path in paths:
            if os.path.exists(path):
                try:
                    with open(path, 'rb') as f:
                        data = pickle.load(f)
                    self.model = data['model']
                    self.features = data['features']
                    self.threshold = data.get('threshold', 0.5)
                    self.enabled = True
                    print(f"[ML] Modello caricato: {path}")
                    return
                except Exception as e:
                    print(f"[ML] Errore caricamento modello: {e}")
        
        print("[ML] Nessun modello trovato - ML filter disabilitato")
        self.enabled = False
    
    def extract_features(self, df, score, side):
        """Estrae features dal dataframe corrente"""
        if not self.enabled or len(df) < 21:
            return None
        
        current = df.iloc[-1]
        prev_20 = df.iloc[-21:-1]
        
        features = {}
        
        # RSI normalizzato
        rsi = current.get('RSI', 50)
        features['rsi'] = rsi / 100 if pd.notna(rsi) else 0.5
        
        # ATR %
        atr = current.get('ATR', 0)
        features['atr_pct'] = (atr / current['close'] * 100) if atr > 0 else 0
        
        # BB position
        bb_upper = current.get('BBU_20_2.0', current['close'])
        bb_lower = current.get('BBL_20_2.0', current['close'])
        bb_mid = current.get('BBM_20_2.0', current['close'])
        if bb_upper != bb_lower:
            features['bb_position'] = (current['close'] - bb_mid) / (bb_upper - bb_lower)
        else:
            features['bb_position'] = 0
        
        # VWAP distance
        vwap = current.get('VWAP_D', current['close'])
        features['vwap_distance'] = ((current['close'] - vwap) / vwap * 100) if vwap > 0 else 0
        
        # CVD trend
        if 'CVD' in df.columns:
            cvd = df['CVD'].iloc[-6:]
            features['cvd_trend'] = 1 if len(cvd) > 1 and cvd.iloc[-1] > cvd.iloc[0] else -1
        else:
            features['cvd_trend'] = 0
        
        # Volume ratio
        vol_avg = prev_20['volume'].mean()
        features['volume_ratio'] = current['volume'] / vol_avg if vol_avg > 0 else 1
        
        # Price momentum
        price_5_ago = df['close'].iloc[-6] if len(df) > 5 else current['close']
        features['price_momentum'] = ((current['close'] - price_5_ago) / price_5_ago * 100)
        
        # Score e side
        features['score'] = score
        features['side'] = 1 if side == 'LONG' else 0
        
        return features
    
    def predict_probability(self, df, score, side):
        """Predice probabilità di successo del trade"""
        if not self.enabled:
            return 1.0  # Se disabilitato, passa tutti i trade
        
        features = self.extract_features(df, score, side)
        if features is None:
            return 1.0
        
        try:
            # Crea DataFrame con le features nell'ordine corretto
            X = pd.DataFrame([features])[self.features]
            prob = self.model.predict(X)[0]
            return prob
        except Exception as e:
            print(f"[ML] Errore predizione: {e}")
            return 1.0
    
    def should_trade(self, df, score, side, min_probability=0.40):
        """Decide se aprire il trade basandosi sul modello"""
        prob = self.predict_probability(df, score, side)
        return prob >= min_probability, prob
