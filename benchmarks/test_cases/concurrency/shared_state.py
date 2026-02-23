import threading

class GlobalRegistry:
    _items = {}  # Class-level mutable shared state
    
    @classmethod
    def register(cls, key, value):
        cls._items[key] = value  # No synchronization
    
    @classmethod
    def get(cls, key):
        return cls._items.get(key)  # No synchronization

request_count = 0

def handle_request(request):
    global request_count
    request_count += 1  # Race condition
    if request_count > 1000:
        reset_counter()
    return process_request(request)

def reset_counter():
    global request_count
    request_count = 0

def process_request(request):
    return {"status": "ok"}

class UnsafeIterator:
    def __init__(self):
        self.items = []
        self.index = 0
    
    def add(self, item):
        self.items.append(item)
    
    def next(self):
        if self.index < len(self.items):  # Check-then-act
            item = self.items[self.index]
            self.index += 1
            return item
        return None
