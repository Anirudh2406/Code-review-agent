import threading

counter = 0

def increment():
    global counter
    for _ in range(100000):
        counter += 1  # Race condition: not atomic

class BankAccount:
    def __init__(self, balance):
        self.balance = balance
    
    def transfer(self, other, amount):
        if self.balance >= amount:
            self.balance -= amount  # Race condition
            other.balance += amount  # Race condition

class LazyCache:
    def __init__(self):
        self._cache = {}
    
    def get(self, key, compute_fn):
        if key not in self._cache:  # Check-then-act race
            self._cache[key] = compute_fn()
        return self._cache[key]
