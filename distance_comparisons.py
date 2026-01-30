"""
Distance comparison data for fun "equivalent distance" messages.
"""

DISTANCE_COMPARISONS = [
    {"distance": 100, "comparison": "New York to Philadelphia"},
    {"distance": 200, "comparison": "San Francisco to Los Angeles"},
    {"distance": 300, "comparison": "Chicago to Detroit"},
    {"distance": 400, "comparison": "Boston to Washington D.C."},
    {"distance": 500, "comparison": "San Diego to Las Vegas"},
    {"distance": 600, "comparison": "Miami to Atlanta"},
    {"distance": 700, "comparison": "Seattle to San Francisco"},
    {"distance": 800, "comparison": "Denver to Chicago"},
    {"distance": 900, "comparison": "Portland to Los Angeles"},
    {"distance": 1000, "comparison": "New York to Miami"},
    {"distance": 1500, "comparison": "Los Angeles to Chicago"},
    {"distance": 2000, "comparison": "New York to Los Angeles"},
    {"distance": 2500, "comparison": "Miami to Seattle"},
    {"distance": 3000, "comparison": "New York to San Francisco"},
]


def get_distance_comparison(total_miles: float) -> str:
    """
    Get a fun comparison for the total distance traveled.
    Returns the closest comparison that's less than or equal to the distance.
    """
    # Find the largest comparison that's <= total_miles
    best_match = None
    for comp in DISTANCE_COMPARISONS:
        if comp["distance"] <= total_miles:
            best_match = comp
        else:
            break
    
    if best_match:
        # Calculate how many times
        times = total_miles / best_match["distance"]
        if times >= 2:
            return f"{best_match['comparison']} {int(times)} times"
        else:
            return f"{best_match['comparison']}"
    
    # If distance is very large, use the largest comparison
    largest = DISTANCE_COMPARISONS[-1]
    times = total_miles / largest["distance"]
    return f"{largest['comparison']} {int(times)} times"

