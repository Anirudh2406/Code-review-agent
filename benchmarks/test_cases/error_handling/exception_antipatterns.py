class AppError(Exception):
    pass

def process(data):
    if not data:
        raise Exception("No data")  # Too generic, should use specific exception

def validate_and_process(value):
    try:
        if value < 0:
            raise AppError("Negative value")
        return value * 2
    except AppError:
        return -1  # Catches own exception - likely a logic error

def log_and_reraise(func):
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except Exception as e:
            print(f"Error: {e}")
            raise Exception(str(e))  # Loses original traceback and type
    return wrapper

def fragile_chain():
    try:
        step1()
    except Exception:
        pass  # If step1 fails, step2 runs with bad state
    step2()

def step1():
    raise ValueError("step1 failed")

def step2():
    pass
