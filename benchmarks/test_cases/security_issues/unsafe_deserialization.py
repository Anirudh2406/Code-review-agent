import pickle
import yaml

def load_user_data(data_bytes):
    return pickle.loads(data_bytes)  # Arbitrary code execution

def load_config(config_string):
    return yaml.load(config_string)  # Unsafe YAML load (no Loader specified)

def cache_get(cache_file):
    with open(cache_file, "rb") as f:
        return pickle.load(f)  # Unsafe deserialization from file

def process_message(serialized_msg):
    import marshal
    code = marshal.loads(serialized_msg)  # Arbitrary code execution
    exec(code)
