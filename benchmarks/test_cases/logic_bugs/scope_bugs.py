result = []

def collect_even(numbers):
    for n in numbers:
        if n % 2 == 0:
            result.append(n)  # Bug: uses global result, not local
    return result

def make_multipliers(n):
    multipliers = []
    for i in range(n):
        multipliers.append(lambda x: x * i)  # Bug: late binding closure
    return multipliers

def try_parse_int(value):
    try:
        result = int(value)
    except ValueError:
        pass
    return result  # Bug: result may be unbound if exception occurs
