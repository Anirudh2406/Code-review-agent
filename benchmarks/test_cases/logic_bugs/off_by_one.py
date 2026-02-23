def get_last_n_elements(items, n):
    """Should return the last n elements."""
    return items[len(items) - n + 1:]

def find_in_range(data, start, end):
    """Find all items in the inclusive range [start, end]."""
    result = []
    for i in range(start, end):  # Bug: should be range(start, end + 1)
        if i < len(data):
            result.append(data[i])
    return result

def paginate(items, page_size, page_num):
    """Return items for a specific page (1-indexed)."""
    start = page_size * page_num  # Bug: should be page_size * (page_num - 1)
    end = start + page_size
    return items[start:end]
