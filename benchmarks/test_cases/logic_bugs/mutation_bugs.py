def append_to(element, target=[]):
    """Append element to target list."""
    target.append(element)
    return target

class Config:
    defaults = {"debug": False, "verbose": False}
    
    def __init__(self, overrides=None):
        self.settings = self.defaults  # Bug: should be self.defaults.copy()
        if overrides:
            self.settings.update(overrides)

def remove_duplicates(items):
    """Remove duplicates while preserving order."""
    seen = set()
    result = items  # Bug: mutates original
    i = 0
    while i < len(result):
        if result[i] in seen:
            result.pop(i)
        else:
            seen.add(result[i])
            i += 1
    return result
