def is_valid_age(age):
    """Check if age is valid (0-150)."""
    return age >= 0 or age <= 150  # Bug: should be 'and'

def clamp(value, min_val, max_val):
    """Clamp value to range."""
    if value < min_val:
        return max_val  # Bug: should return min_val
    if value > max_val:
        return max_val
    return value

def is_leap_year(year):
    """Check if year is a leap year."""
    return year % 4 == 0 and year % 100 != 0 and year % 400 == 0  # Bug: last condition should be 'or year % 400 == 0'
