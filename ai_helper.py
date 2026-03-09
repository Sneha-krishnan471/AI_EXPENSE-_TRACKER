import requests
import json
import re

def ask_ai(message):

    prompt = f"""
You are an AI assistant for an expense tracker.

Convert the user message into JSON.

Allowed actions:
create
read
update
delete

Allowed categories:
food
transport
shopping
entertainment
health
general

IMPORTANT:
If the user mentions any food or drink (pizza, pani puri, ice cream, falooda, coffee, snacks),
the category MUST be "food".

Examples:

User: I spent 200 on pizza
Output: {{"action":"create","amount":200,"category":"food"}}

User: I paid 150 for uber
Output: {{"action":"create","amount":150,"category":"transport"}}

User: show my expenses
Output: {{"action":"read"}}

User: delete my last expense
Output: {{"action":"delete"}}

User message: {message}

Return JSON only.
"""

    response = requests.post(
        "http://localhost:11434/api/generate",
        json={
            "model": "llama3.2:1b",
            "prompt": prompt,
            "stream": False
        }
    )

    text = response.json()["response"]

    # Extract JSON safely
    match = re.search(r"\{.*\}", text, re.DOTALL)

    if match:
        return json.loads(match.group())

    return {"action": "unknown"}