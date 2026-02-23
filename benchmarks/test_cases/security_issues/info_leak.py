import traceback

def handle_error(request):
    try:
        process(request)
    except Exception as e:
        return {"error": str(e), "traceback": traceback.format_exc()}  # Leaks internals

def debug_endpoint(request):
    import sys
    return {
        "python_version": sys.version,
        "path": sys.path,
        "modules": list(sys.modules.keys()),
        "env": dict(__import__("os").environ),  # Leaks all env vars including secrets
    }

def log_request(request):
    print(f"Request from {request.get('ip')}: headers={request.get('headers')}")  # Logs sensitive headers

def process(request):
    raise ValueError("failed")
