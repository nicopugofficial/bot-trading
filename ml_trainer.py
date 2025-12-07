"""
ML TRADE FILTER - LightGBM
Genera dataset da backtest, traina modello e lo salva per uso nel bot live.

Usage:
    python ml_trainer.py BTC      # Traina su BTC
    python ml_trainer.py ALL      # Traina su tutte le crypto
"""

import sys
import os
import pickle
import numpy as np
import pandas as pd
from datetime import datetime

# Prova import LightGBM
try:
    import lightgbm as lgb
except ImportError:
    print("[ERROR] LightGBM non installato. Esegui: pip install lightgbm")
    sys.exit(1)

from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score, classification_report

from backtest import BacktestEngine
from live_bot import AlphaEngine, SYMBOL_CONFIG

# === CONFIGURAZIONE ===
MODEL_DIR = "ml_models"
FEATURES_TO_EXTRACT = [
    'rsi', 'atr_pct', 'bb_position', 'vwap_distance', 
    'cvd_trend', 'volume_ratio', 'price_momentum',
    'funding_rate', 'ls_ratio', 'score'
]

def extract_features_from_candle(df, current_idx):
    """Estrae features da una singola candela per il modello"""
    if current_idx < 20:
        return None
    
    current = df.iloc[current_idx]
    prev_20 = df.iloc[current_idx-20:current_idx]
    
    features = {}
    
    # RSI normalizzato (0-1)
    rsi = current.get('RSI', 50)
    features['rsi'] = rsi / 100 if pd.notna(rsi) else 0.5
    
    # ATR come % del prezzo
    atr = current.get('ATR', 0)
    features['atr_pct'] = (atr / current['close'] * 100) if atr > 0 else 0
    
    # Posizione nelle Bollinger Bands (-1 a 1)
    bb_upper = current.get('BBU_20_2.0', current['close'])
    bb_lower = current.get('BBL_20_2.0', current['close'])
    bb_mid = current.get('BBM_20_2.0', current['close'])
    if bb_upper != bb_lower:
        features['bb_position'] = (current['close'] - bb_mid) / (bb_upper - bb_lower)
    else:
        features['bb_position'] = 0
    
    # Distanza da VWAP (%)
    vwap = current.get('VWAP_D', current['close'])
    features['vwap_distance'] = ((current['close'] - vwap) / vwap * 100) if vwap > 0 else 0
    
    # CVD trend (ultimi 5 periodi) - potrebbe non esistere in backtest
    if 'CVD' in df.columns:
        cvd = df['CVD'].iloc[current_idx-5:current_idx+1]
        if len(cvd) > 1:
            features['cvd_trend'] = 1 if cvd.iloc[-1] > cvd.iloc[0] else -1
        else:
            features['cvd_trend'] = 0
    else:
        # Calcola CVD on-the-fly
        delta_vol = np.where(df['close'] > df['open'], df['volume'], -df['volume'])
        cvd = pd.Series(delta_vol).cumsum().iloc[current_idx-5:current_idx+1]
        features['cvd_trend'] = 1 if len(cvd) > 1 and cvd.iloc[-1] > cvd.iloc[0] else 0
    
    # Volume ratio vs media
    vol_avg = prev_20['volume'].mean()
    features['volume_ratio'] = current['volume'] / vol_avg if vol_avg > 0 else 1
    
    # Price momentum (% change ultimi 5 periodi)
    price_5_ago = df['close'].iloc[current_idx-5]
    features['price_momentum'] = ((current['close'] - price_5_ago) / price_5_ago * 100) if price_5_ago > 0 else 0
    
    return features

def generate_training_data(symbol, days=180):
    """Genera dataset di training da backtest"""
    print(f"\n[INFO] Generazione dataset per {symbol}...")
    
    engine = BacktestEngine(symbol=f"{symbol}/USDT:USDT")
    engine.download_historical_data(days=days)
    
    df = engine.df
    alpha = AlphaEngine()
    
    # Ottieni config per questo simbolo
    config = SYMBOL_CONFIG.get(symbol, SYMBOL_CONFIG['DEFAULT'])
    sl_mult = config['sl']
    tp_mult = config['tp']
    thresh = config['thresh_long']
    
    training_data = []
    
    print(f"[INFO] Scansione {len(df)} candele per segnali...")
    
    for i in range(50, len(df) - 20):  # Lascia spazio per vedere outcome
        current_slice = df.iloc[:i+1]
        current = current_slice.iloc[-1]
        
        # Mock data per alpha
        deriv = {'price': current['close'], 'funding_rate': 0.0001, 'open_interest': 0, 'basis_pct': 0}
        dom = {'imbalance': 0, 'bid_vol': 0, 'ask_vol': 0}
        ls_ratio = {'long_short_ratio': 1.0}
        
        class MockFeed:
            def identify_order_blocks(self, df): return []
            def identify_fvg(self, df): return []
            def detect_liquidity_grab(self, df): return None
            def detect_mss(self, df): return None
        
        score, signals = alpha.analyze(current_slice, deriv, dom, ls_ratio, MockFeed(), onchain=None)
        
        # Controlla se avremmo aperto un trade
        if abs(score) >= thresh:
            side = 'LONG' if score >= thresh else 'SHORT'
            entry_price = current['close']
            atr = current.get('ATR', 0)
            
            if pd.isna(atr) or atr <= 0:
                continue
            
            # Calcola SL/TP
            if side == 'LONG':
                sl = entry_price - (atr * sl_mult)
                tp = entry_price + (atr * tp_mult)
            else:
                sl = entry_price + (atr * sl_mult)
                tp = entry_price - (atr * tp_mult)
            
            # Simula outcome guardando le candele future
            outcome = None
            for j in range(i+1, min(i+50, len(df))):  # Max 50 candele di lookforward
                future = df.iloc[j]
                
                if side == 'LONG':
                    if future['low'] <= sl:
                        outcome = 0  # Loss
                        break
                    elif future['high'] >= tp:
                        outcome = 1  # Win
                        break
                else:
                    if future['high'] >= sl:
                        outcome = 0  # Loss
                        break
                    elif future['low'] <= tp:
                        outcome = 1  # Win
                        break
            
            if outcome is None:
                continue  # Trade non chiuso, skip
            
            # Estrai features
            features = extract_features_from_candle(df, i)
            if features is None:
                continue
            
            features['score'] = score
            features['side'] = 1 if side == 'LONG' else 0
            features['outcome'] = outcome
            features['symbol'] = symbol
            
            training_data.append(features)
    
    print(f"[OK] Generati {len(training_data)} samples ({sum([d['outcome'] for d in training_data])} wins)")
    return training_data

def train_model(data, symbol='ALL'):
    """Traina modello LightGBM"""
    print(f"\n[INFO] Training modello LightGBM...")
    
    df = pd.DataFrame(data)
    
    # Features e target
    feature_cols = [c for c in df.columns if c not in ['outcome', 'symbol']]
    X = df[feature_cols]
    y = df['outcome']
    
    # Split
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42, stratify=y)
    
    print(f"[INFO] Train samples: {len(X_train)} | Test samples: {len(X_test)}")
    print(f"[INFO] Win rate in training: {y_train.mean()*100:.1f}%")
    
    # Crea dataset LightGBM
    train_data = lgb.Dataset(X_train, label=y_train)
    test_data = lgb.Dataset(X_test, label=y_test, reference=train_data)
    
    # Parametri ottimizzati per small dataset
    # scale_pos_weight bilancia le classi (più peso ai WIN) - limitato a 1.3
    n_loss = (y_train == 0).sum()
    n_win = (y_train == 1).sum()
    scale_weight = min(1.3, n_loss / n_win) if n_win > 0 else 1.0
    
    params = {
        'objective': 'binary',
        'metric': 'binary_logloss',
        'boosting_type': 'gbdt',
        'num_leaves': 15,
        'learning_rate': 0.05,
        'feature_fraction': 0.8,
        'bagging_fraction': 0.8,
        'bagging_freq': 5,
        'min_data_in_leaf': 10,
        'scale_pos_weight': scale_weight,  # Bilancia classi
        'verbose': -1
    }
    
    print(f"[INFO] Class balance: {n_win} wins / {n_loss} losses (weight: {scale_weight:.2f})")
    
    # Training con early stopping
    model = lgb.train(
        params,
        train_data,
        num_boost_round=500,
        valid_sets=[test_data],
        callbacks=[lgb.early_stopping(50), lgb.log_evaluation(0)]
    )
    
    # Valutazione
    y_pred_proba = model.predict(X_test)
    y_pred = (y_pred_proba >= 0.5).astype(int)
    
    print(f"\n{'='*50}")
    print("MODEL PERFORMANCE")
    print(f"{'='*50}")
    print(f"Accuracy:  {accuracy_score(y_test, y_pred)*100:.1f}%")
    print(f"Precision: {precision_score(y_test, y_pred)*100:.1f}%")
    print(f"Recall:    {recall_score(y_test, y_pred)*100:.1f}%")
    print(f"F1 Score:  {f1_score(y_test, y_pred)*100:.1f}%")
    
    # Feature importance
    print(f"\n{'='*50}")
    print("FEATURE IMPORTANCE")
    print(f"{'='*50}")
    importance = pd.DataFrame({
        'feature': feature_cols,
        'importance': model.feature_importance()
    }).sort_values('importance', ascending=False)
    
    for _, row in importance.iterrows():
        bar = '█' * int(row['importance'] / importance['importance'].max() * 20)
        print(f"{row['feature']:20s} {bar} ({row['importance']})")
    
    # Salva modello
    os.makedirs(MODEL_DIR, exist_ok=True)
    model_path = os.path.join(MODEL_DIR, f"trade_filter_{symbol.lower()}.pkl")
    
    with open(model_path, 'wb') as f:
        pickle.dump({
            'model': model,
            'features': feature_cols,
            'threshold': 0.5,
            'trained_at': datetime.now().isoformat()
        }, f)
    
    print(f"\n[OK] Modello salvato in: {model_path}")
    return model, feature_cols

def main():
    if len(sys.argv) > 1:
        symbol = sys.argv[1].upper()
    else:
        symbol = input("Inserisci crypto (es. BTC, ALL per tutte): ").strip().upper() or 'BTC'
    
    print("=" * 60)
    print(f"ML TRADE FILTER TRAINER - {symbol}")
    print("=" * 60)
    
    if symbol == 'ALL':
        cryptos = ['BTC', 'ETH', 'SOL', 'XRP', 'DOGE', 'BNB', 'ADA', 'ZEC', 'LTC', 'XLM']
        all_data = []
        for crypto in cryptos:
            data = generate_training_data(crypto)
            all_data.extend(data)
        train_model(all_data, 'ALL')
    else:
        data = generate_training_data(symbol)
        if len(data) < 50:
            print(f"[WARNING] Solo {len(data)} samples - troppo pochi per un modello affidabile")
        train_model(data, symbol)

if __name__ == "__main__":
    main()
