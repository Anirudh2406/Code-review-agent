import os
import sqlite3

def get_user(db_path, username):
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    query = f"SELECT * FROM users WHERE username = '{username}'"  # SQL injection
    cursor.execute(query)
    return cursor.fetchone()

def run_command(user_input):
    os.system(f"echo {user_input}")  # Command injection

def search_files(pattern):
    import subprocess
    result = subprocess.run(f"grep -r {pattern} /var/log", shell=True, capture_output=True)
    return result.stdout.decode()
