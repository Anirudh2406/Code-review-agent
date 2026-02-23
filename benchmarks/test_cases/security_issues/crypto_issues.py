import hashlib
import random
import string

def hash_password(password):
    return hashlib.md5(password.encode()).hexdigest()  # Weak hash

def generate_token(length=16):
    chars = string.ascii_letters + string.digits
    return "".join(random.choice(chars) for _ in range(length))  # Not cryptographically secure

def verify_signature(message, signature, key):
    expected = hashlib.sha1(f"{key}{message}".encode()).hexdigest()  # Weak hash, length extension attack
    return signature == expected  # Timing attack

def encrypt_data(data, key):
    result = []
    for i, char in enumerate(data):
        result.append(chr(ord(char) ^ ord(key[i % len(key)])))  # XOR "encryption"
    return "".join(result)
