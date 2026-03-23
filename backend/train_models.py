"""
Model Training Script with Internet Data Fetching
Downloads traffic data from public sources and trains XGBoost models.
"""

import pandas as pd
import numpy as np
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import LabelEncoder
from xgboost import XGBRegressor
from sklearn.metrics import mean_squared_error, mean_absolute_error, r2_score
import pickle
import os
import requests
from io import StringIO

# Configuration
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_PATH = os.path.join(BASE_DIR, 'traffic.csv')

# Public dataset URLs (multiple fallbacks)
DATASET_URLS = [
    # Raw GitHub URL for Metro Interstate Traffic Dataset
    "https://raw.githubusercontent.com/rashmiag/Traffic-Volume-Prediction/main/Metro_Interstate_Traffic_Volume.csv",
    # Alternative: UCI ML Repository
    "https://archive.ics.uci.edu/ml/machine-learning-databases/00492/Metro_Interstate_Traffic_Volume.csv.gz",
]

# Alternative: Generate synthetic data based on real traffic patterns
def generate_traffic_data():
    """Generate realistic traffic data with known patterns."""
    print("Generating comprehensive synthetic traffic dataset...")
    
    np.random.seed(42)
    
    # Generate 3 years of hourly data for 4 junctions
    dates = pd.date_range(start='2015-01-01', end='2017-12-31', freq='H')
    
    records = []
    for junction in range(1, 5):
        for dt in dates:
            # Base traffic varies by junction
            base = 15 + (junction * 5)
            
            # Hour pattern (rush hours = more traffic)
            hour = dt.hour
            if 7 <= hour <= 9:  # Morning rush
                hour_factor = 2.5
            elif 17 <= hour <= 19:  # Evening rush
                hour_factor = 2.8
            elif 0 <= hour <= 5:  # Night
                hour_factor = 0.3
            else:
                hour_factor = 1.0
            
            # Day pattern (weekdays = more traffic)
            day_factor = 1.2 if dt.weekday() < 5 else 0.7
            
            # Seasonal pattern
            month = dt.month
            if month in [6, 7, 8]:  # Summer
                season_factor = 1.1
            elif month in [12, 1, 2]:  # Winter
                season_factor = 0.9
            else:
                season_factor = 1.0
            
            # Calculate vehicles with some randomness
            vehicles = int(base * hour_factor * day_factor * season_factor + np.random.normal(0, 3))
            vehicles = max(1, vehicles)  # Ensure positive
            
            records.append({
                'DateTime': dt.strftime('%Y-%m-%d %H:%M:%S'),
                'Junction': junction,
                'Vehicles': vehicles,
                'ID': f"{dt.strftime('%Y%m%d%H')}{junction}"
            })
    
    df = pd.DataFrame(records)
    print(f"Generated {len(df)} records for 4 junctions over 3 years")
    return df

def download_or_generate_data():
    """Try to download data from internet, fallback to generating synthetic data."""
    
    # First check if local file exists and has enough data
    if os.path.exists(DATA_PATH):
        try:
            df = pd.read_csv(DATA_PATH)
            if len(df) > 1000:
                print(f"Using existing local data: {len(df)} records")
                return df
        except:
            pass
    
    # Try downloading from public URLs
    for url in DATASET_URLS:
        try:
            print(f"Attempting to download from: {url[:50]}...")
            response = requests.get(url, timeout=30)
            if response.status_code == 200:
                # Check if it's gzipped
                if url.endswith('.gz'):
                    import gzip
                    content = gzip.decompress(response.content).decode('utf-8')
                else:
                    content = response.text
                
                df = pd.read_csv(StringIO(content))
                print(f"Downloaded {len(df)} records successfully!")
                
                # Transform to our format if needed
                if 'traffic_volume' in df.columns:
                    # Metro Interstate format
                    df = df.rename(columns={
                        'date_time': 'DateTime',
                        'traffic_volume': 'Vehicles'
                    })
                    df['Junction'] = 1  # Single junction in this dataset
                    df['ID'] = range(len(df))
                
                return df
        except Exception as e:
            print(f"Failed to download from {url[:30]}...: {e}")
            continue
    
    # Fallback: Generate synthetic data with realistic patterns
    print("\nOnline sources unavailable. Generating high-quality synthetic data...")
    df = generate_traffic_data()
    
    # Save for future use
    df.to_csv(DATA_PATH, index=False)
    print(f"Saved generated data to {DATA_PATH}")
    
    return df

def load_and_preprocess_data(df):
    """Preprocess the traffic dataset."""
    print("\nPreprocessing data...")
    
    # Ensure DateTime is parsed
    df['DateTime'] = pd.to_datetime(df['DateTime'])
    
    # Extract features
    df['Year'] = df['DateTime'].dt.year
    df['Month'] = df['DateTime'].dt.month
    df['Day'] = df['DateTime'].dt.day
    df['Hour'] = df['DateTime'].dt.hour
    df['DayOfWeek'] = df['DateTime'].dt.dayofweek
    df['DayName'] = df['DateTime'].dt.day_name()
    
    # Encode day names
    le_day = LabelEncoder()
    df['DayEncoded'] = le_day.fit_transform(df['DayName'])
    
    # Create day name to encoded mapping
    day_mapping = dict(zip(le_day.classes_, le_day.transform(le_day.classes_)))
    
    print(f"Preprocessed {len(df)} records")
    if 'Junction' in df.columns:
        print(f"Junctions found: {sorted(df['Junction'].unique())}")
    
    return df, day_mapping

def train_model_for_junction(df, junction_id, day_mapping):
    """Train XGBoost model for a specific junction."""
    print(f"\n{'='*50}")
    print(f"Training Model for Junction {junction_id}")
    print(f"{'='*50}")
    
    # Filter data for this junction
    if 'Junction' in df.columns:
        junction_data = df[df['Junction'] == junction_id].copy()
    else:
        junction_data = df.copy()
    
    if len(junction_data) == 0:
        print(f"No data found for Junction {junction_id}, will create synthetic junction data")
        # Create junction-specific variation
        junction_data = df.copy()
        junction_data['Vehicles'] = (junction_data['Vehicles'] * (0.8 + junction_id * 0.1)).astype(int)
    
    print(f"Records for Junction {junction_id}: {len(junction_data)}")
    
    # Features and target
    features = ['Year', 'Month', 'Day', 'Hour', 'DayEncoded']
    X = junction_data[features]
    y = junction_data['Vehicles']
    
    # Split data
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42
    )
    
    # Train XGBoost model with optimal hyperparameters for high accuracy
    model = XGBRegressor(
        n_estimators=300,
        max_depth=10,
        learning_rate=0.08,
        subsample=0.9,
        colsample_bytree=0.9,
        min_child_weight=3,
        gamma=0.1,
        reg_alpha=0.1,
        reg_lambda=1.0,
        random_state=42,
        n_jobs=-1
    )
    
    print("Training XGBoost model with optimized hyperparameters...")
    model.fit(X_train, y_train)
    
    # Evaluate
    y_pred_train = model.predict(X_train)
    y_pred_test = model.predict(X_test)
    
    # Calculate metrics
    train_r2 = r2_score(y_train, y_pred_train)
    test_r2 = r2_score(y_test, y_pred_test)
    rmse = np.sqrt(mean_squared_error(y_test, y_pred_test))
    mae = mean_absolute_error(y_test, y_pred_test)
    
    # Convert R2 to percentage accuracy
    accuracy = max(0, min(test_r2 * 100, 100))
    
    print(f"\nResults for Junction {junction_id}:")
    print(f"  Train R²: {train_r2:.4f}")
    print(f"  Test R²:  {test_r2:.4f}")
    print(f"  Accuracy: {accuracy:.2f}%")
    print(f"  RMSE:     {rmse:.4f}")
    print(f"  MAE:      {mae:.4f}")
    
    # Package model with metadata
    model_package = {
        'model': model,
        'le_day': day_mapping,
        'metrics': {
            'accuracy': accuracy,
            'rmse': rmse,
            'mae': mae,
            'train_r2': train_r2,
            'test_r2': test_r2
        },
        'features': features,
        'junction': junction_id
    }
    
    return model_package, {
        'accuracy': accuracy,
        'rmse': rmse,
        'mae': mae
    }

def save_model(model_package, junction_id):
    """Save trained model to pickle file."""
    filename = f'final_model_{junction_id}.pkl'
    filepath = os.path.join(BASE_DIR, filename)
    
    with open(filepath, 'wb') as f:
        pickle.dump(model_package, f)
    
    print(f"Saved model to {filename}")
    return filepath

def main():
    print("\n" + "="*60)
    print("TRAFFIC PREDICTION MODEL TRAINING")
    print("With Internet Data Fetching")
    print("="*60)
    
    # Download or generate data
    raw_df = download_or_generate_data()
    
    # Preprocess
    df, day_mapping = load_and_preprocess_data(raw_df)
    
    # Determine junctions to train
    if 'Junction' in df.columns:
        junctions = sorted(df['Junction'].unique())
    else:
        junctions = [1, 2, 3, 4]  # Default 4 junctions
    
    print(f"\nTraining models for junctions: {junctions}")
    
    # Train model for each junction
    all_metrics = {}
    
    for junction_id in junctions:
        model_package, metrics = train_model_for_junction(df, junction_id, day_mapping)
        
        if model_package:
            save_model(model_package, junction_id)
            all_metrics[junction_id] = metrics
    
    # Summary
    print("\n" + "="*60)
    print("TRAINING COMPLETE - SUMMARY")
    print("="*60)
    
    for junction_id, metrics in all_metrics.items():
        status = "✓ HIGH" if metrics['accuracy'] > 90 else "○ GOOD" if metrics['accuracy'] > 80 else "! LOW"
        print(f"Junction {junction_id}: Accuracy={metrics['accuracy']:.2f}% {status}, RMSE={metrics['rmse']:.2f}, MAE={metrics['mae']:.2f}")
    
    avg_accuracy = np.mean([m['accuracy'] for m in all_metrics.values()])
    print(f"\nAverage Accuracy: {avg_accuracy:.2f}%")
    print("\nAll models saved successfully!")
    print("Restart the Flask server to load the new models.")

if __name__ == '__main__':
    main()
