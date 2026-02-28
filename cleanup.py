# Drop ALL datasets with only 3 columns (old fallback schema)
import sqlite3
conn = sqlite3.connect('data/prompt2dataset.db')
conn.row_factory = sqlite3.Row

for ds in conn.execute("SELECT id FROM _datasets").fetchall():
    did = ds['id']
    table = 'ds_' + did.replace('-', '_')
    try:
        cols = conn.execute(f"PRAGMA table_info({table})").fetchall()
        if len(cols) <= 3:
            conn.execute(f"DROP TABLE IF EXISTS {table}")
            conn.execute("DELETE FROM _datasets WHERE id = ?", (did,))
            print(f"Dropped {table} ({len(cols)} cols)")
    except:
        pass

conn.commit()
print("Done")