import signal
import threading

shutdown_flag = False

def signal_handler(signum, frame):
    global shutdown_flag
    shutdown_flag = True  # Not thread-safe, no memory barrier

signal.signal(signal.SIGINT, signal_handler)

def worker():
    while not shutdown_flag:  # May never see the update (no volatile/barrier)
        do_work()

def do_work():
    pass

class GracefulShutdown:
    def __init__(self):
        self.running = True
        self.lock = threading.Lock()
    
    def stop(self):
        self.running = False  # No lock used here, inconsistent
    
    def run(self):
        while True:
            with self.lock:
                if not self.running:
                    break
            do_work()
