import os

def read_user_file(base_dir, filename):
    path = os.path.join(base_dir, filename)  # Bug: filename could be ../../etc/passwd
    with open(path) as f:
        return f.read()

def serve_static(request_path):
    static_dir = "/var/www/static"
    full_path = static_dir + "/" + request_path  # No sanitization
    if os.path.exists(full_path):
        with open(full_path) as f:
            return f.read()
    return "Not found"

def save_upload(upload_dir, filename, content):
    filepath = os.path.join(upload_dir, filename)
    with open(filepath, "w") as f:  # filename could contain ../
        f.write(content)
