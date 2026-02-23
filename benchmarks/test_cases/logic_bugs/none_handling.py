def get_user_name(user_dict):
    """Get the user's full name."""
    return user_dict["first_name"] + " " + user_dict["last_name"]  # No None check

def safe_divide(a, b):
    """Safely divide two numbers."""
    if b == 0:
        return None
    return a / b

def process_result(x, y):
    result = safe_divide(x, y)
    return result * 2  # Bug: result could be None

def find_first_match(items, predicate):
    """Find first matching item."""
    for item in items:
        if predicate(item):
            return item
    # Bug: implicitly returns None, caller doesn't handle it

def get_nested_value(data, *keys):
    current = data
    for key in keys:
        current = current[key]  # Bug: no check if current is None or key exists
    return current
