import queue
import threading

def producer_consumer():
    q = queue.Queue()
    
    def producer():
        for i in range(100):
            q.put(i)
        # Bug: no sentinel value to signal completion
    
    def consumer():
        while True:
            item = q.get()  # Blocks forever after producer finishes
            process(item)
            q.task_done()
    
    t1 = threading.Thread(target=producer)
    t2 = threading.Thread(target=consumer, daemon=True)  # daemon=True hides the problem
    t1.start()
    t2.start()
    t1.join()
    # t2 never joins, may lose items

def unbounded_queue():
    q = queue.Queue()  # No maxsize — unbounded memory growth
    
    def fast_producer():
        while True:
            q.put(generate_data())
    
    def slow_consumer():
        while True:
            data = q.get()
            slow_process(data)  # Consumer can't keep up

def generate_data():
    return "data"

def slow_process(data):
    import time
    time.sleep(1)

def process(item):
    pass
