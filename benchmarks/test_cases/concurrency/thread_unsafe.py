import threading

class ConnectionPool:
    def __init__(self, max_size=10):
        self.pool = []
        self.max_size = max_size
    
    def get_connection(self):
        if self.pool:  # Check-then-act: not thread-safe
            return self.pool.pop()
        return self._create_connection()
    
    def release(self, conn):
        if len(self.pool) < self.max_size:  # Not thread-safe
            self.pool.append(conn)
    
    def _create_connection(self):
        return {"id": id(threading.current_thread())}


shared_list = []

def producer(items):
    for item in items:
        shared_list.append(item)  # Thread-unsafe list operations

def consumer():
    while shared_list:
        item = shared_list.pop(0)  # Thread-unsafe, may IndexError
        process(item)

def process(item):
    pass
