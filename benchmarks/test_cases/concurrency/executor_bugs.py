import concurrent.futures
import threading

local_data = threading.local()

def process_item(item):
    local_data.result = item * 2
    return local_data.result  # Thread local might have stale data from previous task

def run_parallel(items):
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
        futures = {executor.submit(process_item, item): item for item in items}
        results = []
        for future in concurrent.futures.as_completed(futures):
            results.append(future.result())  # No exception handling
        return results

def fire_and_forget_tasks(tasks):
    executor = concurrent.futures.ThreadPoolExecutor()  # Never shut down
    for task in tasks:
        executor.submit(task)  # Exceptions silently lost

def parallel_writes(filename, lines):
    with concurrent.futures.ThreadPoolExecutor() as executor:
        for line in lines:
            executor.submit(write_line, filename, line)  # Interleaved writes

def write_line(filename, line):
    with open(filename, "a") as f:
        f.write(line + "\n")
