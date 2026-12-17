import requests

# JARVIS AI CONNECTION
OLLAMA_URL = "http://localhost:11434/api/chat"
MODEL = "gemma3:4b" 

messages = [
    {
        "role": "system",
        "content": "You are JARVIS, a smart, friendly and intelligent personal AI assistant."
    }
]

def ask_ai(question):
    messages.append({
        "role": "user",
        "content": question
    })

    try:
        response = requests.post(
            OLLAMA_URL,
            json={
                "model": MODEL,
                "messages": messages,
                "stream": False
            },
            timeout=120
        )

        response.raise_for_status()

        answer = response.json()["message"]["content"]

        messages.append({
            "role": "assistant",
            "content": answer
        })

        return answer

    except requests.exceptions.ConnectionError:
        return "Cannot connect to Ollama. Please start Ollama."

    except requests.exceptions.RequestException as error:
        return f"AI Error: {error}"


# MAIN AI TEST
print("================================")
print("       JARVIS AI SYSTEM")
print("================================")
print("AI Model:", MODEL)
print("Type 'exit' to stop.\n")

while True:
    question = input("You: ")

    if question.lower() in ["exit", "bye", "quit"]:
        print("JARVIS: Goodbye!")
        break

    answer = ask_ai(question)

    print("\nJARVIS:", answer, "\n")