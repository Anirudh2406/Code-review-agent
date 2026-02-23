def parse_config(path):
    try:
        with open(path) as f:
            import json
            return json.load(f)
    except:  # Bare except
        pass  # Silently swallowed

def connect_db(url):
    try:
        import sqlite3
        return sqlite3.connect(url)
    except Exception:
        return None  # Swallowed, caller doesn't know why

def fetch_data(url):
    try:
        import urllib.request
        return urllib.request.urlopen(url).read()
    except Exception as e:
        print("Error")  # Logs generic message, not the actual error
        return b""
