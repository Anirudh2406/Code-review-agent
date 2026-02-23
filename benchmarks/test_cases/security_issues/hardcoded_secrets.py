API_KEY = "sk-proj-abc123def456ghi789"
DATABASE_URL = "postgresql://admin:password123@prod-db.example.com:5432/myapp"
SECRET_KEY = "super-secret-key-do-not-share"

def connect_to_api():
    import requests
    headers = {"Authorization": f"Bearer {API_KEY}"}
    return requests.get("https://api.example.com/data", headers=headers)

def get_db_connection():
    import psycopg2
    return psycopg2.connect(DATABASE_URL)

AWS_ACCESS_KEY = "AKIAIOSFODNN7EXAMPLE"
AWS_SECRET_KEY = "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY"
