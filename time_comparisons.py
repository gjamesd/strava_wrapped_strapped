"""
Time comparison data for fun "equivalent time" messages.
"""

TIME_COMPARISONS = [
    {"hours": 24, "comparison": "1 day"},
    {"hours": 48, "comparison": "2 days"},
    {"hours": 72, "comparison": "3 days"},
    {"hours": 96, "comparison": "4 days"},
    {"hours": 120, "comparison": "5 days"},
    {"hours": 168, "comparison": "1 week"},
    {"hours": 336, "comparison": "2 weeks"},
    {"hours": 504, "comparison": "3 weeks"},
    {"hours": 672, "comparison": "1 month"},
    {"hours": 1344, "comparison": "2 months"},
    {"hours": 2016, "comparison": "3 months"},
    {"hours": 2688, "comparison": "4 months"},
    {"hours": 3360, "comparison": "5 months"},
    {"hours": 4032, "comparison": "6 months"},
    {"hours": 5256, "comparison": "8 months"},
    {"hours": 6570, "comparison": "10 months"},
    {"hours": 8760, "comparison": "1 year"},
]


def get_time_comparison(total_hours: float) -> str:
    """
    Get a fun comparison for the total time spent.
    Returns the closest comparison that's less than or equal to the time.
    """
    # Find the largest comparison that's <= total_hours
    best_match = None
    for comp in TIME_COMPARISONS:
        if comp["hours"] <= total_hours:
            best_match = comp
        else:
            break
    
    if best_match:
        # Calculate how many times
        times = total_hours / best_match["hours"]
        if times >= 2:
            return f"{best_match['comparison']} {int(times)} times"
        else:
            return f"{best_match['comparison']}"
    
    # If time is very large, use the largest comparison
    largest = TIME_COMPARISONS[-1]
    times = total_hours / largest["hours"]
    return f"{largest['comparison']} {int(times)} times"

