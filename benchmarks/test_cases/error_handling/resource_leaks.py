def read_file(path):
    f = open(path)  # No context manager, never closed on error
    data = f.read()
    f.close()
    return data

def process_files(paths):
    handles = []
    for path in paths:
        handles.append(open(path))  # Accumulates open handles
    results = [h.read() for h in handles]
    for h in handles:
        h.close()  # Not reached if read() throws
    return results

import socket

def fetch_from_server(host, port, message):
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect((host, port))
    sock.send(message.encode())
    data = sock.recv(4096)
    sock.close()  # Not reached if recv() throws
    return data.decode()

class DatabasePool:
    def __init__(self):
        self.connections = []
    
    def get_connection(self):
        conn = self._create_connection()
        self.connections.append(conn)
        return conn  # No release mechanism
    
    def _create_connection(self):
        return {"connected": True}
