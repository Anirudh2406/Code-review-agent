class FileProcessor:
    def __init__(self, path):
        self.file = open(path)  # Opens in __init__, not __enter__
    
    def __enter__(self):
        return self
    
    def __exit__(self, *args):
        self.file.close()
        return True  # Bug: suppresses ALL exceptions

    def process(self):
        return self.file.read()


class Connection:
    def __enter__(self):
        self.connect()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.disconnect()
        # Bug: doesn't return False/None, so exceptions propagate
        # but disconnect() might fail and mask the original exception
    
    def connect(self):
        self.connected = True
    
    def disconnect(self):
        self.connected = False


def nested_contexts():
    f1 = open("file1.txt")
    f2 = open("file2.txt")  # If this fails, f1 is leaked
    try:
        return f1.read() + f2.read()
    finally:
        f1.close()
        f2.close()  # If f1.close() fails, f2 is leaked
