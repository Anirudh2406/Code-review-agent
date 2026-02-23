import json
import os

def load_user_config(user_id):
    path = f"/etc/app/users/{user_id}.json"
    with open(path) as f:  # FileNotFoundError not handled
        return json.load(f)  # JSONDecodeError not handled

def get_env_int(name):
    return int(os.environ[name])  # KeyError and ValueError not handled

def process_api_response(response_text):
    data = json.loads(response_text)
    user = data["user"]  # KeyError not handled
    email = user["email"]  # KeyError not handled
    name = user["profile"]["name"]  # KeyError and possible None
    return {"email": email, "name": name}

def read_csv_row(line):
    parts = line.split(",")
    return {
        "id": int(parts[0]),    # IndexError, ValueError
        "name": parts[1],       # IndexError
        "score": float(parts[2])  # IndexError, ValueError
    }
