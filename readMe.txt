✅ 3. Available commands

The script uses command-line arguments.
Here are the main options you can run:

🔹 Initialize database & load historical data

Creates the SQLite database (database.db), creates the tables, loads songs and streams:

python database.py --init

🔹 Load only historical streams

If you only want to reload stream history:

python database.py --load-history

🔹 Simulate streaming from CSV (with adjustable speed)

This will “replay” streaming_activity.csv into the database, simulating a stream:

python database.py --simulate --speed 2.0


--speed 1.0 → real pace

--speed 2.0 → 2× faster

--speed 0.5 → half speed

🔹 Generate artificial real-time stream

This will generate random events in real time (default 60 minutes):

python database.py --generate --duration 10


That runs for 10 minutes, playing songs with real-time delays.

🔹 Generate “last 24 hours” of data

Fills the database with synthetic events covering the last 24 hours up to now:

python database.py --generate-24h