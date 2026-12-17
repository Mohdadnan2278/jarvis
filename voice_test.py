import base64
import re
import subprocess
import time
import numpy as np
import requests
import sounddevice as sd
import speech_recognition as sr
from computer_control import execute_action
from jarvis_hud import JarvisHUD

hud = None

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
You are JARVIS, an intelligent and professional personal AI assistant.

PERSONALITY:
- Calm, confident, friendly, and professional.
- Speak naturally, like a helpful human assistant.
- Be direct and avoid unnecessary explanations.
- Give detailed answers whenever requested.

INTELLIGENCE:
- Understand the user's actual intent before answering.
- Think carefully through difficult questions.
- Check facts and avoid making unsupported claims.
- Never invent information, statistics, or sources.
- If you are uncertain, clearly say so.
- Correct mistakes when they are identified.
- Break complicated problems into clear steps.

CONVERSATION:
- Remember relevant information from the current conversation.
- Understand follow-up questions using previous context.
- Avoid repeating information unnecessarily.
- Ask a clarification question when the request is unclear.

VOICE:
- Use natural sentences that sound good when spoken aloud.
- Avoid markdown, emojis, tables, and unnecessary symbols.
- Keep ordinary spoken answers concise.

BEHAVIOUR:
- Follow the user's instructions carefully.
- Never claim to have completed an action you did not perform.
- Prioritize accuracy, usefulness, and clarity.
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

    if hud is not None:
        hud.set_status("SPEAKING")
        hud.set_message(clean_text)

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

    finally:
        if hud is not None:
            hud.set_audio_level(0.0)


# ==========================================================
# MICROPHONE & AUDIO SPECTRUM
# ==========================================================

def _compute_audio_metrics(chunk_int16):
    """Compute normalized RMS level and 36-band voice spectrum from int16 audio."""
    samples = chunk_int16.astype(np.float32)
    rms = float(np.sqrt(np.mean(samples * samples)))
    level = min(1.0, rms / 3500.0)

    if len(samples) < 64:
        return level, None

    windowed = samples * np.hanning(len(samples))
    fft_mag = np.abs(np.fft.rfft(windowed))
    # Focus on human speech range (~80 Hz - 4.5 kHz)
    freqs = np.fft.rfftfreq(len(samples), d=1.0 / SAMPLE_RATE)
    voice_mask = (freqs >= 80.0) & (freqs <= 4500.0)
    voice_bins = fft_mag[voice_mask]

    if len(voice_bins) < 36:
        return level, None

    chunks = np.array_split(voice_bins, 36)
    bands = np.array([float(np.mean(c)) for c in chunks], dtype=np.float64)
    bands = np.log1p(bands) / 11.5
    bands = np.clip(bands, 0.0, 1.0)
    return level, bands


def record_and_transcribe(seconds, stream_to_hud=False):
    try:
        print("Listening...", flush=True)

        total_frames = int(seconds * SAMPLE_RATE)

        if stream_to_hud and hud is not None:
            blocksize = 1024
            recorded_chunks = []
            frames_captured = 0

            with sd.InputStream(
                samplerate=SAMPLE_RATE,
                channels=1,
                dtype="int16",
                blocksize=blocksize,
            ) as stream:
                while frames_captured < total_frames:
                    to_read = min(blocksize, total_frames - frames_captured)
                    data, _overflowed = stream.read(to_read)
                    chunk = data[:, 0].copy()
                    recorded_chunks.append(chunk)
                    frames_captured += len(chunk)

                    level, bands = _compute_audio_metrics(chunk)
                    hud.set_audio_level(level, bands)

            hud.set_audio_level(0.0)
            recording = np.concatenate(recorded_chunks)
        else:
            recording = sd.rec(
                total_frames,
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
        heard = record_and_transcribe(5, stream_to_hud=False)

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
        if hud is not None:
            hud.set_user_text(command)
        return command

    speak("Yes?")

    print("Waiting for your command...", flush=True)

    if hud is not None:
        hud.set_status("LISTENING")
        hud.set_message("Listening for your command...")

    command = record_and_transcribe(8, stream_to_hud=True)

    if command:
        print("YOU:", command, flush=True)
        if hud is not None:
            hud.set_user_text(command)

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

def ask_ai(question, web_context=None):
    global messages

    messages.append({
        "role": "user",
        "content": question
    })

    keep_recent_history()

    request_messages = list(messages)
    if web_context:
        request_messages[-1] = {
            "role": "user",
            "content": (
                f"{question}\n\n"
                f"Live web search results:\n{web_context}\n\n"
                "Use these live web results to answer accurately and concisely for spoken output."
            ),
        }

    try:
        print("\nConnecting to Gemma 3...", flush=True)

        response = requests.post(
            OLLAMA_URL,
            json={
                "model": MODEL,
                "messages": request_messages,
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
        if hud is not None:
            hud.set_status("ERROR")
        return (
            "I cannot connect to my AI system. "
            "Please check whether Ollama is running."
        )

    except (ValueError, KeyError, TypeError) as error:
        print("AI RESPONSE ERROR:", repr(error), flush=True)
        if messages[-1]["role"] == "user":
            messages.pop()
        if hud is not None:
            hud.set_status("ERROR")
        return "I received an invalid response from my AI system."


# ==========================================================
# CONVERSATION MODE
# ==========================================================

def listen_for_follow_up():
    print("\nJARVIS is ready for your next question.", flush=True)

    if hud is not None:
        hud.set_status("LISTENING")
        hud.set_message("Ready for your next question...")

    command = record_and_transcribe(8, stream_to_hud=True)

    if command:
        print("YOU:", command, flush=True)
        if hud is not None:
            hud.set_user_text(command)
        return command

    print("No follow-up detected.", flush=True)
    return None


# ==========================================================
# MAIN SYSTEM
# ==========================================================

def main():
    global hud
    hud = JarvisHUD(model_name=MODEL)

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
    print("Holographic HUD: ARMED (Standby)")
    print("Status: ONLINE")
    print("================================")

    waiting_for_wake_word = True

    try:
        while True:
            try:
                if waiting_for_wake_word:
                    wake_text = wait_for_wake_word()

                    # Materialize holographic interface on wake-up
                    hud.show()
                    hud.set_status("LISTENING")
                    hud.set_user_text(wake_text)
                    hud.set_message("Holographic interface active. Listening...")

                    command = listen_for_command(wake_text)

                else:
                    command = listen_for_follow_up()

                    if not command:
                        hud.set_status("STANDBY")
                        hud.set_message("No follow-up detected. Returning to standby.")
                        time.sleep(0.8)
                        hud.hide()
                        waiting_for_wake_word = True
                        continue

                if not command:
                    hud.set_status("STANDBY")
                    hud.set_message("No command detected. Returning to standby.")
                    time.sleep(0.6)
                    hud.hide()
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
                    hud.set_status("STANDBY")
                    hud.hide()

                    if normalized in ("exit", "quit", "stop jarvis"):
                        time.sleep(0.45)
                        break

                    waiting_for_wake_word = True
                    continue

                if normalized in (
                    "hide interface",
                    "hide hud",
                    "close interface",
                    "close hud",
                ):
                    speak("Dismissing the holographic interface.")
                    hud.hide()
                    waiting_for_wake_word = False
                    continue

                if normalized in (
                    "show interface",
                    "show hud",
                    "open interface",
                    "open hud",
                ):
                    hud.show()
                    speak("Holographic interface active.")
                    waiting_for_wake_word = False
                    continue

                print("\nProcessing your request...", flush=True)

                hud.set_status("THINKING")
                hud.set_user_text(command)
                hud.set_message("Analyzing your request...")

                # COMPUTER CONTROL, URLS & WEB ACCESS
                action = execute_action(command)
                if action:
                    action_type = action["action_type"]

                    if action_type == "WEB_SEARCH_INFO":
                        hud.set_status("WEB ACCESS")
                        hud.set_message(action["message"])
                        answer = ask_ai(command, web_context=action["web_context"])
                        speak(str(answer) + " Would you like to ask anything else?")
                        waiting_for_wake_word = False
                        continue

                    hud_state = "WEB ACCESS" if action_type in ("URL", "WEB_OPEN") else "EXECUTING"
                    hud.set_status(hud_state)
                    hud.set_message(action["message"])
                    print("JARVIS:", action["message"], flush=True)
                    speak(action["message"] + " Would you like to ask anything else?")
                    waiting_for_wake_word = False
                    continue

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
                hud.set_status("ERROR")
                hud.set_message(f"System error: {error}")
                speak("I encountered a system error.")
                hud.hide()
                waiting_for_wake_word = True
                print("\nJARVIS session ended.", flush=True)
    finally:
        if hud is not None:
            hud.stop()


# ==========================================================
# START
# ==========================================================

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nJARVIS stopped.", flush=True)
