import sqlite3
conn = sqlite3.connect('data/prompt2dataset.db')
conn.row_factory = sqlite3.Row

# Check columns of the new table
cols = conn.execute("PRAGMA table_info(ds_ceab2d81_0b57_431c_b7d2_9a0cc16d1963)").fetchall()
print("Columns:", [c['name'] for c in cols])

# Check schema that was generated
for ds in conn.execute("SELECT name, schema_json FROM _datasets WHERE id = 'ceab2d81-0b57-431c-b7d2-9a0cc16d1963'"):
    import json
    schema = json.loads(ds['schema_json'])
    print("Dataset name:", ds['name'])
    print("Schema fields:", [f['name'] for f in schema.get('fields', [])])