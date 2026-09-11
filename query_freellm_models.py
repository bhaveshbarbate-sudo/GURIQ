import sqlite3

db_path = r"C:\Users\bhave\freellmapi\server\data\freeapi.db"

conn = sqlite3.connect(db_path)
cursor = conn.cursor()

# Get all enabled models
cursor.execute("""
    SELECT platform, model_id, enabled, source, context_window, supports_vision, supports_tools, intelligence_rank, display_name
    FROM models WHERE enabled=1 ORDER BY platform, model_id;
""")
rows = cursor.fetchall()

print("=== ENABLED MODELS ===")
for row in rows:
    print(f"Platform: {row[0]}, Model: {row[1]}, Enabled: {row[2]}, Source: {row[3]}, Context: {row[4]}, Vision: {row[5]}, Tools: {row[6]}, Rank: {row[7]}, Display: {row[8]}")

# Also get all models (including disabled) to see what's available
cursor.execute("""
    SELECT platform, model_id, enabled, source, context_window, supports_vision, supports_tools, intelligence_rank, display_name
    FROM models ORDER BY platform, model_id;
""")
all_rows = cursor.fetchall()

print("\n=== ALL MODELS ===")
for row in all_rows:
    print(f"Platform: {row[0]}, Model: {row[1]}, Enabled: {row[2]}, Source: {row[3]}, Context: {row[4]}, Vision: {row[5]}, Tools: {row[6]}, Rank: {row[7]}, Display: {row[8]}")

# Get API keys
cursor.execute("SELECT id, platform, label, enabled FROM api_keys WHERE enabled=1;")
keys = cursor.fetchall()

print("\n=== ENABLED API KEYS ===")
for key in keys:
    print(f"ID: {key[0]}, Platform: {key[1]}, Label: {key[2]}, Enabled: {key[3]}")

# Get fallback config
cursor.execute("SELECT model_db_id, priority, enabled FROM fallback_config WHERE enabled=1;")
fallback = cursor.fetchall()

print("\n=== FALLBACK CONFIG ===")
for f in fallback:
    print(f"Model DB ID: {f[0]}, Priority: {f[1]}, Enabled: {f[2]}")

conn.close()