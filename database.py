import sqlite3
import pandas as pd
import csv
import argparse
import time
import random
import os
from datetime import datetime, timedelta, timezone 
from collections import deque

def create_tables():
    """Tworzy tabele w bazie danych"""
    conn = sqlite3.connect('stream_warehouse.db')
    c = conn.cursor()
    
    # Tabela z cechami utworów
    c.execute('''
    CREATE TABLE IF NOT EXISTS songs (
        id INTEGER PRIMARY KEY,
        performer TEXT NOT NULL,
        song_title TEXT NOT NULL,
        genres TEXT,
        spotify_track_preview_url TEXT,
        spotify_track_duration_ms INTEGER,
        spotify_track_popularity INTEGER,
        spotify_track_explicit BOOLEAN,
        danceability REAL,
        energy REAL,
        key TEXT,
        loudness REAL,
        mode TEXT,
        speechiness REAL,
        acousticness REAL,
        instrumentalness REAL,
        liveness REAL,
        valence REAL,
        tempo REAL,
        time_signature TEXT
    )
    ''')
    
    # Tabela ze strumieniem odtworzeń
    c.execute('''
    CREATE TABLE IF NOT EXISTS streams (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        performer TEXT NOT NULL,
        song_title TEXT NOT NULL,
        timestamp_central DATETIME,
        album TEXT,
        timestamp_utc DATETIME
    )
    ''')
    
    # Indeksy dla optymalizacji
    c.execute('CREATE INDEX IF NOT EXISTS idx_songs_performer_song ON songs(performer, song_title)')
    c.execute('CREATE INDEX IF NOT EXISTS idx_streams_timestamp ON streams(timestamp_utc)')
    
    conn.commit()
    conn.close()
    print("Tabele utworzone.")

def load_songs():
    """Ładuje dane historyczne o utworach do tabeli songs"""
    print("Ładowanie danych historycznych o utworach...")
    conn = sqlite3.connect('stream_warehouse.db')
    c = conn.cursor()
    
    csv_path = os.path.join('data', 'Scrobble_Features.csv')
    if not os.path.exists(csv_path):
        print(f"BŁĄD: Plik {csv_path} nie istnieje!")
        return
    
    loaded_rows = 0
    with open(csv_path, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for i, row in enumerate(reader):
            try:
                # Konwersja pustych wartości
                for key in row:
                    if row[key] == '':
                        row[key] = None
                
                # Konwersja wartości logicznej
                explicit_value = None
                if row.get('spotify_track_explicit'):
                    explicit_value = 1 if row['spotify_track_explicit'].lower() == 'true' else 0
                
                # Wstawianie danych
                c.execute('''
                INSERT OR IGNORE INTO songs (
                    performer, song_title, genres, spotify_track_preview_url,
                    spotify_track_duration_ms, spotify_track_popularity, spotify_track_explicit,
                    danceability, energy, key, loudness, mode, speechiness,
                    acousticness, instrumentalness, liveness, valence, tempo, time_signature
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    row.get('Performer'),
                    row.get('Song'),
                    row.get('spotify_genre'),
                    row.get('spotify_track_preview_url'),
                    int(float(row['spotify_track_duration_ms'])) if row.get('spotify_track_duration_ms') else None,
                    int(float(row['spotify_track_popularity'])) if row.get('spotify_track_popularity') else None,
                    explicit_value,
                    float(row['danceability']) if row.get('danceability') else None,
                    float(row['energy']) if row.get('energy') else None,
                    row.get('key'),
                    float(row['loudness']) if row.get('loudness') else None,
                    row.get('mode'),
                    float(row['speechiness']) if row.get('speechiness') else None,
                    float(row['acousticness']) if row.get('acousticness') else None,
                    float(row['instrumentalness']) if row.get('instrumentalness') else None,
                    float(row['liveness']) if row.get('liveness') else None,
                    float(row['valence']) if row.get('valence') else None,
                    float(row['tempo']) if row.get('tempo') else None,
                    row.get('time_signature')
                ))
                loaded_rows += 1
            except Exception as e:
                print(f"Błąd przy wierszu {i}: {str(e)}")
    
    conn.commit()
    conn.close()
    print(f"Zaladowano {loaded_rows} utworów do tabeli songs.")


def load_historical_streams():
    """Ładuje historyczne dane strumieniowe do tabeli streams"""
    print("Ładowanie historycznych danych strumieniowych...")
    conn = sqlite3.connect('stream_warehouse.db')
    c = conn.cursor()
    
    csv_path = os.path.join('data', 'streaming_activity.csv')
    if not os.path.exists(csv_path):
        print(f"BŁĄD: Plik {csv_path} nie istnieje!")
        return
    
    try:
        stream_data = pd.read_csv(csv_path)
        total_rows = len(stream_data)
        print(f"Znaleziono {total_rows} historycznych zdarzeń strumieniowych")
        
        inserted_rows = 0
        for i, row in stream_data.iterrows():
            try:
                # Konwersja timestampów
                ts_central = datetime.strptime(row['TimeStamp_Central'], '%m/%d/%Y %I:%M:%S %p')
                ts_utc = datetime.strptime(row['TimeStamp_UTC'], '%m/%d/%Y %I:%M:%S %p')
                
                # Wstawianie do bazy
                c.execute('''
                INSERT INTO streams (performer, song_title, timestamp_central, album, timestamp_utc)
                VALUES (?, ?, ?, ?, ?)
                ''', (
                    row['Performer'],
                    row['Song'],
                    ts_central.isoformat(),
                    row['Album'],
                    ts_utc.isoformat()
                ))
                inserted_rows += 1
            except Exception as e:
                print(f"Błąd przy wierszu {i}: {str(e)}")
        
        conn.commit()
        print(f"Zaladowano {inserted_rows} historycznych zdarzeń do tabeli streams.")
    except Exception as e:
        print(f"Błąd: {str(e)}")
    finally:
        conn.close()
        
def select_song(songs, genre_history):
    """Selects a song based on genre history and popularity (updated for new data structure)"""
    current_weights = []
    for song in songs:
        # Unpack first 5 elements (duration is at index 5)
        performer, song_title, popularity, genres, tempo = song[:5]
        weight = popularity if popularity is not None else 30
        
        # Genre matching bonus
        if genres and genre_history:
            song_genres = genres.split(',')
            if any(genre in genre_history for genre in song_genres):
                weight *= 1.5
        
        current_weights.append(weight)
    
    return random.choices(songs, weights=current_weights, k=1)[0]

def generate_last_24h():
    """Generates data from last 24 hours ending at current time (single device)"""
    print("\nGenerating last 24 hours of stream data (single device)...")
    conn = sqlite3.connect('stream_warehouse.db')
    c = conn.cursor()
    
    # Get songs data with duration
    c.execute("SELECT performer, song_title, spotify_track_popularity, genres, tempo, spotify_track_duration_ms FROM songs")
    songs = c.fetchall()
    
    if not songs:
        print("Brak utworów w bazie danych.")
        return
    
    # Calculate time range - ends at current time
    end_time = datetime.now()
    start_time = end_time - timedelta(hours=24)
    events = []
    genre_history = deque(maxlen=5)
    
    # Start playback simulation from start_time
    current_time = start_time
    print(f"Simulating playback starting at {start_time} (ending at {end_time})...")
    
    event_count = 0
    while current_time < end_time:
        # Select song
        selected_song = select_song(songs, genre_history)
        performer, song_title, _, genres, _, duration_ms = selected_song
        
        # Update genre history
        if genres:
            main_genre = random.choice(genres.split(','))
            genre_history.append(main_genre)
        
        # Generate album type
        album_types = ["Album", "Single", "EP", "Compilation", "Live"]
        album = random.choices(
            album_types, 
            weights=[0.6, 0.25, 0.08, 0.05, 0.02], 
            k=1
        )[0] + (f" {random.randint(1, 100)}" if random.random() > 0.3 else "")
        
        # Create event
        event_time_utc = current_time + timedelta(hours=6)  # Convert to UTC
        events.append((
            performer,
            song_title,
            current_time.isoformat(),
            album,
            event_time_utc.isoformat()
        ))
        event_count += 1
        
        # Calculate next event time (song duration + random gap)
        duration_sec = (duration_ms or 180000) / 1000  # default 3 min if missing
        gap_sec = random.uniform(1, 10)  # 1-10 seconds gap between songs
        current_time += timedelta(seconds=duration_sec + gap_sec)
        
        # Batch insert every 100 events
        if len(events) >= 100:
            c.executemany('''
            INSERT INTO streams (performer, song_title, timestamp_central, album, timestamp_utc)
            VALUES (?, ?, ?, ?, ?)
            ''', events)
            conn.commit()
            print(f"Added {len(events)} events, current time: {current_time}")
            events = []
    
    # Insert remaining events
    if events:
        c.executemany('''
        INSERT INTO streams (performer, song_title, timestamp_central, album, timestamp_utc)
        VALUES (?, ?, ?, ?, ?)
        ''', events)
        conn.commit()
    
    conn.close()
    print(f"Generated {event_count} events covering {end_time - start_time}.")


def generate_stream_data(duration_minutes=60):
    """Generates real-time stream data for specified duration (single device)"""
    print("\nGenerating real-time stream data (single device)...")
    conn = sqlite3.connect('stream_warehouse.db')
    c = conn.cursor()
    
    # Get songs data with duration
    c.execute("SELECT performer, song_title, spotify_track_popularity, genres, tempo, spotify_track_duration_ms FROM songs")
    songs = c.fetchall()
    
    if not songs:
        print("Brak utworów w bazie danych.")
        return
    
    end_time = datetime.now() + timedelta(minutes=duration_minutes)
    print(f"Starting real-time simulation for {duration_minutes} minutes (until {end_time})")
    print("Press Ctrl+C to stop early...")
    
    genre_history = deque(maxlen=5)
    event_count = 0
    start_time = datetime.now()
    
    try:
        while datetime.now() < end_time:
            # Select song
            selected_song = select_song(songs, genre_history)
            performer, song_title, _, genres, _, duration_ms = selected_song
            
            # Update genre history
            if genres:
                main_genre = random.choice(genres.split(','))
                genre_history.append(main_genre)
            
            # Generate album
            album_types = ["Album", "Single", "EP", "Compilation", "Live"]
            album = random.choices(
                album_types, 
                weights=[0.6, 0.25, 0.08, 0.05, 0.02], 
                k=1
            )[0] + (f" {random.randint(1, 100)}" if random.random() > 0.3 else "")
            
            # Get current timestamps
            now_central = datetime.now()
            now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
            
            # Insert event immediately
            c.execute('''
            INSERT INTO streams (performer, song_title, timestamp_central, album, timestamp_utc)
            VALUES (?, ?, ?, ?, ?)
            ''', (
                performer,
                song_title,
                now_central.isoformat(),
                album,
                now_utc.isoformat()
            ))
            conn.commit()
            
            event_count += 1
            print(f"Now playing: {performer} - {song_title} [{album}] at {now_central.strftime('%H:%M:%S')}")
            
            # Calculate song duration (default to 3 minutes if missing)
            duration_sec = (duration_ms or 180000) / 1000
            
            # Wait for the song duration
            time.sleep(duration_sec)
            
            # Add gap between songs (1-10 seconds)
            gap_sec = random.uniform(1, 10)
            time.sleep(gap_sec)
            
            # Check if we've exceeded the time limit
            if datetime.now() >= end_time:
                break
                
    except KeyboardInterrupt:
        print("\nSimulation stopped by user")
    
    conn.close()
    actual_duration = (datetime.now() - start_time).total_seconds() / 60
    print(f"Finished! Played {event_count} songs over {actual_duration:.1f} minutes.")

def simulate_stream(speed_factor=1.0):
    """Symuluje strumień danych z pliku CSV z opóźnieniem"""
    print("\nSymulacja strumienia danych z pliku CSV...")
    conn = sqlite3.connect('stream_warehouse.db')
    c = conn.cursor()
    
    csv_path = os.path.join('data', 'streaming_activity.csv')
    print(f"Wczytywanie danych z: {csv_path}")
    
    if not os.path.exists(csv_path):
        print(f"BŁĄD: Plik {csv_path} nie istnieje!")
        return
    
    try:
        stream_data = pd.read_csv(csv_path)
        print(f"Znaleziono {len(stream_data)} zdarzeń strumieniowych")
    except Exception as e:
        print(f"Błąd przy wczytywaniu pliku CSV: {str(e)}")
        return
    
    start_time = time.time()
    inserted_rows = 0
    
    for i, row in stream_data.iterrows():
        try:
            # Konwersja timestampów
            ts_central = datetime.strptime(row['TimeStamp_Central'], '%m/%d/%Y %I:%M:%S %p')
            ts_utc = datetime.strptime(row['TimeStamp_UTC'], '%m/%d/%Y %I:%M:%S %p')
            
            # Wstawianie do bazy
            c.execute('''
            INSERT INTO streams (performer, song_title, timestamp_central, album, timestamp_utc)
            VALUES (?, ?, ?, ?, ?)
            ''', (
                row['Performer'],
                row['Song'],
                ts_central.isoformat(),
                row['Album'],
                ts_utc.isoformat()
            ))
            inserted_rows += 1
            
            # Symulacja "strumienia" z możliwością regulacji prędkości
            delay = random.uniform(0.1, 0.5) / speed_factor
            time.sleep(delay)
            
        except Exception as e:
            print(f"Błąd przy wierszu {i}: {str(e)}")
    
    conn.commit()
    conn.close()
    print(f"Zakończono symulację! Wstawiono {inserted_rows} zdarzeń")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='System strumieniowej hurtowni danych')
    parser.add_argument('--init', action='store_true', help='Utwórz tabele i załaduj dane historyczne')
    parser.add_argument('--generate', action='store_true', help='Generuj sztuczny strumień danych')
    parser.add_argument('--simulate', action='store_true', help='Symuluj strumień z pliku CSV')
    parser.add_argument('--load-history', action='store_true', help='Załaduj historyczne dane strumieniowe')
    parser.add_argument('--speed', type=float, default=1.0, help='Współczynnik prędkości symulacji (dla --simulate)')
    parser.add_argument('--interval', type=float, default=5.0, help='Interwał generowania zdarzeń w sekundach (dla --generate)')
    parser.add_argument('--duration', type=float, default=60.0, help='Czas trwania generowania w minutach (dla --generate)')
    parser.add_argument('--generate-24h', action='store_true', help='Generuj dane z ostatnich 24h')
    
    args = parser.parse_args()
    
    if args.init:
        create_tables()
        load_songs()
        load_historical_streams()
    
    if args.load_history:
        create_tables()
        load_historical_streams()
    
    if args.simulate:
        create_tables()
        simulate_stream(speed_factor=args.speed)
    
    if args.generate:
        create_tables()
        generate_stream_data( duration_minutes=args.duration)

    if args.generate_24h:
        create_tables()
        generate_last_24h()
    
    if not any([args.init, args.load_history, args.simulate, args.generate]):
        print("Brak akcji. Użyj --init, --load-history, --simulate lub --generate")