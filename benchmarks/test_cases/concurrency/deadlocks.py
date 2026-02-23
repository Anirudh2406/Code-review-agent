import threading

lock_a = threading.Lock()
lock_b = threading.Lock()

def worker_1():
    with lock_a:
        with lock_b:  # Potential deadlock: inconsistent lock ordering
            process()

def worker_2():
    with lock_b:
        with lock_a:  # Deadlock: reversed lock order
            process()

class Account:
    def __init__(self, name, balance):
        self.name = name
        self.balance = balance
        self.lock = threading.Lock()
    
    def transfer_to(self, other, amount):
        with self.lock:
            with other.lock:  # Deadlock if other.transfer_to(self, ...) runs concurrently
                self.balance -= amount
                other.balance += amount

def process():
    pass
