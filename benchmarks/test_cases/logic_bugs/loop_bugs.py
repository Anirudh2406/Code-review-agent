def remove_evens(numbers):
    """Remove even numbers from list."""
    for num in numbers:  # Bug: modifying list during iteration
        if num % 2 == 0:
            numbers.remove(num)
    return numbers

def flatten(nested):
    """Flatten a nested list."""
    result = []
    for item in nested:
        if type(item) == list:  # Bug: doesn't handle tuples, other iterables
            result.extend(item)  # Bug: only flattens one level
        else:
            result.append(item)
    return result

def running_average(values):
    """Calculate running average."""
    total = 0
    averages = []
    for i, val in enumerate(values):
        total += val
        averages.append(total / i)  # Bug: division by zero when i=0, should be i+1
    return averages

def zip_longest_custom(list1, list2, fill=None):
    result = []
    for i in range(max(len(list1), len(list2))):
        a = list1[i] if i < len(list1) else fill
        b = list2[i] if i <= len(list2) else fill  # Bug: should be <, not <=
        result.append((a, b))
    return result
