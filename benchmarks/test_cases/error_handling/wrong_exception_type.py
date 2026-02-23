def safe_get(dictionary, key):
    try:
        return dictionary[key]
    except ValueError:  # Bug: should be KeyError
        return None

def safe_int(value):
    try:
        return int(value)
    except TypeError:  # Bug: misses ValueError for "abc"
        return 0

def safe_json_parse(text):
    try:
        import json
        return json.loads(text)
    except ValueError:  # Bug: json.JSONDecodeError is a subclass, but misses other issues
        return {}

def divide(a, b):
    try:
        return a / b
    except ValueError:  # Bug: should be ZeroDivisionError
        return 0
