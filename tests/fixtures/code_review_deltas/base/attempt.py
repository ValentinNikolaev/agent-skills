def result(first, second=None):
    if first != "busy":
        return first
    if second == "ok":
        return second
    return first
