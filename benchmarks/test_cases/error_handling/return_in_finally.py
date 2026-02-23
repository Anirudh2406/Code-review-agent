def get_value(data, key):
    try:
        return data[key]
    except KeyError:
        raise ValueError(f"Key {key} not found")
    finally:
        return None  # Silently overrides both return and raise

def process_with_cleanup(resource):
    try:
        result = resource.process()
        return result
    except Exception:
        raise RuntimeError("Processing failed")
    finally:
        resource.cleanup()
        return -1  # Silently swallows RuntimeError

def risky_operation():
    try:
        return 1 / 0
    finally:
        return 0  # Hides ZeroDivisionError
