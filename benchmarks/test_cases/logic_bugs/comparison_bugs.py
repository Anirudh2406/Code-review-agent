def check_empty(value):
    if value == None:  # Bug: should use 'is None'
        return True
    if value == []:  # Bug: should use 'not value' or 'len(value) == 0'
        return True
    return False

def are_equal(a, b):
    """Compare two values."""
    if type(a) == type(b):  # Bug: should use isinstance
        return a == b
    return False

def find_index(items, target):
    for i, item in enumerate(items):
        if item is target:  # Bug: should use == for value comparison
            return i
    return -1

class Singleton:
    _instance = None
    
    def __new__(cls):
        if cls._instance == None:  # Bug: should use 'is None'
            cls._instance = super().__new__(cls)
        return cls._instance
