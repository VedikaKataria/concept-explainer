"""Linear and binary search, worked out in code. The same rules as web/src/search/searchSteps.ts."""


def positions_checked(values, target, algorithm):
    """Every position the search looks at, in order. The last one holds the target if it was found."""
    if algorithm == "linear":
        for i, value in enumerate(values):
            if value == target:
                return list(range(i + 1))
        return list(range(len(values)))

    checked, low, high = [], 0, len(values) - 1
    while low <= high:
        middle = (low + high) // 2  # rounded down
        checked.append(middle)
        if values[middle] == target:
            break
        if values[middle] < target:
            low = middle + 1
        else:
            high = middle - 1
    return checked


def found_position(values, target, algorithm):
    """Where the search finds the target, or None if it reports that it is missing."""
    checked = positions_checked(values, target, algorithm)
    return checked[-1] if checked and values[checked[-1]] == target else None


def most_checks(length, algorithm):
    """The largest number of checks a list of this length can need."""
    # Halving a list of n values: n.bit_length() is how many times it can be halved, plus one.
    return length if algorithm == "linear" else length.bit_length()


def describe(values, target, algorithm):
    checked = positions_checked(values, target, algorithm)
    position = found_position(values, target, algorithm)
    steps = ", ".join(f"position {p} (holds {values[p]})" for p in checked)
    result = f"found at position {position}" if position is not None else "reported as not in the list"
    return (f"{algorithm} search for {target} in {values}, positions counted from 0: checks {steps}. "
            f"{len(checked)} check(s) in total; {target} is {result}.")
