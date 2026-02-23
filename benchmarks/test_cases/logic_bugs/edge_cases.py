def binary_search(arr, target):
    low, high = 0, len(arr)  # Bug: should be len(arr) - 1
    while low <= high:
        mid = (low + high) // 2
        if arr[mid] == target:
            return mid
        elif arr[mid] < target:
            low = mid + 1
        else:
            high = mid - 1
    return -1

def reverse_string(s):
    if len(s) == 0:
        return s
    return s[-1] + reverse_string(s[1:-1]) + s[0]  # Bug: incorrect recursion for odd-length

def most_frequent(items):
    """Return the most frequent item."""
    counts = {}
    for item in items:
        counts[item] = counts.get(item, 0) + 1
    max_count = max(counts.values())  # Bug: crashes on empty list
    for item, count in counts.items():
        if count == max_count:
            return item
