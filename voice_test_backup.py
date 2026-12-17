import sounddevice as sd
import speech_recognition as sr
import pyttsx3
import requests
import re
import subprocess
import base64

# ==========================================================
# JARVIS CONFIGURATION
# ==========================================================

OLLAMA_URL = "http://localhost:11434/api/chat"
MODEL = "gemma3:4b"

SAMPLE_RATE = 44100
LANGUAGE = "en-IN"

WAKE_WORDS = (
    "hey jarvis",
    "okay jarvis",
    "ok jarvis",
    "hi jarvis",
    "hey javascript",
)

VOICE_RATE = 145
VOICE_VOLUME = 1.0

MAX_HISTORY_MESSAGES = 21

# ==========================================================
# SYSTEM PROMPT
# ==========================================================

SYSTEM_PROMPT = """
You are JARVIS, a professional personal AI assistant.

Personality:
- Calm, intelligent, friendly and confident.
- Speak naturally and conversationally.
- Answer questions accurately.
- Be concise unless detailed explanations are requested.
- Remember relevant details from the conversation.
- Never invent facts.
- Ask clarification questions when necessary.
- Avoid unnecessary markdown and symbols.
- Never claim to have performed an action you did not perform.
"""

messages = [
    {"role": "system", "content": SYSTEM_PROMPT}
]

# ==========================================================
# SPEECH RECOGNITION
# ==========================================================

recognizer = sr.Recognizer()

recognizer.pause_threshold = 0.8
recognizer.dynamic_energy_threshold = True
recognizer.energy_threshold = 300

# ==========================================================
# VOICE ENGINE
# ==========================================================

def speak(text):
    if not text:
        return

    clean_text = re.sub(r"\s+", " ", str(text)).strip()
    if not clean_text:
        return

    print("\nJARVIS:", clean_text, flush=True)

    encoded = base64.b64encode(
        clean_text.encode("utf-16le")
    ).decode("ascii")

    command = f"""
    Add-Type -AssemblyName System.Speech
    $voice = New-Object System.Speech.Synthesis.SpeechSynthesizer
    $text = [System.Text.Encoding]::Unicode.GetString(
        [System.Convert]::FromBase64String('{encoded}')
    )
    $voice.Speak($text)
    $voice.Dispose()
    """

    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", command],
            check=True
        )
        print("VOICE PLAYBACK COMPLETED", flush=True)

    except Exception as error:
        print("SPEECH ERROR:", repr(error), flush=True)




# ==========================================================
# MICROPHONE
# ==========================================================

def record_and_transcribe(seconds):

    try:

        print("Listening...", flush=True)

        recording = sd.rec(
            int(seconds * SAMPLE_RATE),
            samplerate=SAMPLE_RATE,
            channels=1,
            dtype="int16"
        )

        sd.wait()

        audio = sr.AudioData(
            recording.tobytes(),
            SAMPLE_RATE,
            2
        )

        result = recognizer.recognize_google(
            audio,
            language=LANGUAGE
        )

        result = result.lower().strip()

        return result if result else None

    except sr.UnknownValueError:
        print("Could not understand speech.", flush=True)
        return None

    except sr.RequestError as error:
        print("GOOGLE SPEECH ERROR:", repr(error), flush=True)
        return None

    except Exception as error:
        print("MICROPHONE ERROR:", repr(error), flush=True)
        return None


# ==========================================================
# WAKE WORD
# ==========================================================

def normalize(text):

    return re.sub(
        r"[^a-z ]",
        "",
        text.lower()
    ).strip()


def extract_command(text):

    text = normalize(text)

    for wake in WAKE_WORDS:

        if wake in text:

            command = text.split(wake, 1)[1].strip()

            return command

    return None


def wait_for_wake_word():

    print("\nJARVIS is waiting for Hey JARVIS...", flush=True)

    while True:

        heard = record_and_transcribe(5)

        if not heard:
            continue

        print("HEARD:", heard, flush=True)

        if extract_command(heard) is not None:
            return heard

        if any(wake in normalize(heard) for wake in WAKE_WORDS):
            return heard


def listen_for_command(wake_text):

    command = extract_command(wake_text)

    if command:
        print("YOU:", command, flush=True)
        return command

    speak("Yes?")

    print("Waiting for your command...", flush=True)

    command = record_and_transcribe(8)

    if command:
        print("YOU:", command, flush=True)

    return command


# ==========================================================
# CONVERSATION HISTORY
# ==========================================================

def keep_recent_history():

    global messages

    if len(messages) > MAX_HISTORY_MESSAGES:

        messages = [
            messages[0]
        ] + messages[-(MAX_HISTORY_MESSAGES - 1):]


# ==========================================================
# AI BRAIN — OLLAMA
# ==========================================================

def ask_ai(question):

    global messages

    messages.append({
        "role": "user",
        "content": question
    })

    keep_recent_history()

    try:

        print("\nConnecting to Gemma 3...", flush=True)

        response = requests.post(
            OLLAMA_URL,

            json={
                "model": MODEL,
                "messages": messages,
                "stream": False,

                "options": {
                    "temperature": 0.5,
                    "num_predict": 300
                }
            },

            timeout=120
        )

        response.raise_for_status()

        data = response.json()

        answer = data.get(
            "message", {}
        ).get("content", "").strip()

        # Prevent empty AI responses.

        if not answer:

            print("WARNING: Gemma returned an empty answer.", flush=True)

            messages.pop()

            return (
                "I received an empty response from my AI system. "
                "Please try asking again."
            )

        messages.append({
            "role": "assistant",
            "content": answer
        })

        keep_recent_history()

        return answer

    except requests.exceptions.RequestException as error:

        print("OLLAMA CONNECTION ERROR:", repr(error), flush=True)

        if messages[-1]["role"] == "user":
            messages.pop()

        return (
            "I cannot connect to my AI system. "
            "Please check whether Ollama is running."
        )

    except (ValueError, KeyError, TypeError) as error:

        print("AI RESPONSE ERROR:", repr(error), flush=True)

        if messages[-1]["role"] == "user":
            messages.pop()

        return "I received an invalid response from my AI system."


# ==========================================================
# CONVERSATION MODE
# ==========================================================

def listen_for_follow_up():

    print("\nJARVIS is ready for your next question.", flush=True)

    command = record_and_transcribe(8)

    if command:

        print("YOU:", command, flush=True)

        return command

    print("No follow-up detected.", flush=True)

    return None


# ==========================================================
# MAIN SYSTEM
# ==========================================================

def main():

    speak(
        "Good day. JARVIS is online. "
        "Say Hey JARVIS whenever you need assistance."
    )

    print("\n================================")
    print("       JARVIS AI SYSTEM")
    print("================================")
    print("AI Model:", MODEL)
    print("Voice: Windows SAPI5")
    print("Speech Recognition: Google")
    print("Status: ONLINE")
    print("================================")

    waiting_for_wake_word = True

    while True:

        try:

            if waiting_for_wake_word:

                wake_text = wait_for_wake_word()

                command = listen_for_command(wake_text)

            else:

                command = listen_for_follow_up()

                if not command:

                    waiting_for_wake_word = True
                    continue

            if not command:
                waiting_for_wake_word = True
                continue

            normalized = normalize(command)

            if normalized in (
                "goodbye",
                "bye",
                "exit",
                "quit",
                "stop jarvis",
                "thats all"
            ):

                speak("Goodbye. It was a pleasure assisting you.")

                if normalized in ("exit", "quit", "stop jarvis"):
                    break

                waiting_for_wake_word = True
                continue

            print("\nProcessing your request...", flush=True)

            answer = ask_ai(command)

            print(
                "\nDEBUG AI ANSWER:",
                repr(answer),
                flush=True
            )

            speak(str(answer) + " Would you like to ask anything else?")

            waiting_for_wake_word = False

        except KeyboardInterrupt:
            break

        except Exception as error:

            print("SYSTEM ERROR:", repr(error), flush=True)

            speak("I encountered a system error.")

            waiting_for_wake_word = True

    print("\nJARVIS session ended.", flush=True)


# ==========================================================
# START
# ==========================================================

if __name__ == "__main__":

    try:
        main()

    except KeyboardInterrupt:
        print("\nJARVIS stopped.", flush=True)
