"""Task scenarios for the usability study. Wording is non-technical on purpose — participants phrase
the question themselves (by voice or typing); `expected_chart` is what a correct answer looks like."""

TASKS = [
    {"id": "T1", "difficulty": "easy",
     "scenario": "You are the new manager. Find out how many orders the platform has handled in total.",
     "expected_chart": "stat"},
    {"id": "T2", "difficulty": "easy",
     "scenario": "Find out which 5 restaurants receive the most orders.",
     "expected_chart": "bar"},
    {"id": "T3", "difficulty": "easy",
     "scenario": "Find out how customers pay: what share of orders uses each payment method?",
     "expected_chart": "pie"},
    {"id": "T4", "difficulty": "medium",
     "scenario": "Find out how monthly revenue has changed over the last 6 months.",
     "expected_chart": "line"},
    {"id": "T5", "difficulty": "medium",
     "scenario": "Find out which delivery zone has the slowest deliveries on average.",
     "expected_chart": "bar"},
    {"id": "T6", "difficulty": "medium",
     "scenario": "Find out which type of cuisine is rated highest by customers.",
     "expected_chart": "bar"},
    {"id": "T7", "difficulty": "medium",
     "scenario": "Find out what share of orders were delivered, cancelled or are still in progress.",
     "expected_chart": "pie"},
    {"id": "T8", "difficulty": "hard",
     "scenario": "Find out the average order value for each payment method.",
     "expected_chart": "bar"},
]
