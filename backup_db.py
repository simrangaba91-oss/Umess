"""Back up the UMess SQLite database.

Usage:
    python3 backup_db.py

Creates a timestamped copy in backups/ using the SQLite backup API and
keeps only the newest 10 backups. The same backup can be triggered from
the website by mess management, or with:  python3 app.py backup

Restore: stop the server, copy the chosen backup file over umess.db,
then start the server again. See README.txt.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import app as umess

if __name__ == "__main__":
    umess.init_db()
    print("Backup created:", umess.backup_database())
