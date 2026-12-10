import os
import io
import wave
import struct
import urllib.parse
import requests
from PIL import Image
from flask import Flask, request, Response
from gtts import gTTS
import speech_recognition as sr

app = Flask(__name__)

LANG_NAMES = {
    "en": "English", "pl": "Polish", "ru": "Russian",
    "es": "Spanish", "de": "German", "fr": "French", "ja": "Japanese"
}

def ask_free_ai(prompt, lang="en"):
    lang_full = LANG_NAMES.get(lang, "English")
    full_prompt = f"Answer concisely in {lang_full} (max 3 short sentences, plain ASCII text without emojis): {prompt}"
    url = f"https://pollinations.ai{urllib.parse.quote(full_prompt)}"
    r = requests.get(url, timeout=25)
    if r.status_code == 200 and r.text.strip():
        return r.text.strip()
    return "AI is busy right now, please try again."

@app.route("/", methods=["GET"])
def home():
    return "ChatNow 3DS Server (Keyless Mode) is LIVE!", 200

@app.route("/chat", methods=["POST"])
def chat():
    try:
        data = request.get_json(force=True, silent=True) or {}
        prompt = data.get("prompt", "Hello")
        lang = data.get("lang", "en")
        reply = ask_free_ai(prompt, lang)
        return Response(reply, mimetype="text/plain; charset=utf-8")
    except Exception as e:
        return Response(f"Chat error: {str(e)}", status=500)

@app.route("/image", methods=["POST"])
def image():
    try:
        data = request.get_json(force=True, silent=True) or {}
        prompt = data.get("prompt", "pixel art landscape")
        url = f"https://pollinations.ai{urllib.parse.quote(prompt)}?width=400&height=240&nologo=true"
        r = requests.get(url, timeout=45)
        if r.status_code != 200:
            return Response("Image API error", status=500)
        
        img = Image.open(io.BytesIO(r.content)).convert("RGB").resize((400, 240))
        # Konwersja na obrócony bufor RGB565 dla ekranu 3DS (240x400)
        raw_565 = bytearray(400 * 240 * 2)
        pixels = img.load()
        for y in range(240):
            for x in range(400):
                r_val, g_val, b_val = pixels[x, y]
                rgb565 = ((r_val & 0xF8) << 8) | ((g_val & 0xFC) << 3) | (b_val >> 3)
                idx = (x * 240 + (239 - y)) * 2
                struct.pack_into("<H", raw_565, idx, rgb565)
        return Response(bytes(raw_565), mimetype="application/octet-stream")
    except Exception as e:
        return Response(f"Image error: {str(e)}", status=500)

@app.route("/voice", methods=["POST"])
def voice():
    try:
        lang = request.args.get("lang", "en")
        pcm_data = request.data
        if not pcm_data or len(pcm_data) < 1000:
            return Response("Audio too short", status=400)

        # Pakowanie surowego PCM16 16360Hz z 3DS w plik WAV
        wav_io = io.BytesIO()
        with wave.open(wav_io, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(16360)
            wf.writeframes(pcm_data)
        wav_io.seek(0)

        recognizer = sr.Recognizer()
        with sr.AudioFile(wav_io) as source:
            audio = recognizer.record(source)
        
        stt_lang = {"pl": "pl-PL", "en": "en-US", "ru": "ru-RU", "es": "es-ES", "de": "de-DE", "fr": "fr-FR", "ja": "ja-JP"}.get(lang, "en-US")
        user_text = recognizer.recognize_google(audio, language=stt_lang)
        ai_reply = ask_free_ai(user_text, lang)

        # Zamiana odpowiedzi AI na mowę i surowy PCM 16000Hz dla 3DS
        tts = gTTS(text=ai_reply, lang=lang if lang in LANG_NAMES else "en")
        mp3_io = io.BytesIO()
        tts.write_to_fp(mp3_io)
        mp3_io.seek(0)

        import subprocess
        proc = subprocess.run(
            ["ffmpeg", "-i", "pipe:0", "-f", "s16le", "-acodec", "pcm_s16le", "-ar", "16000", "-ac", "1", "pipe:1"],
            input=mp3_io.read(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL
        )
        return Response(proc.stdout, mimetype="application/octet-stream")
    except Exception as e:
        return Response(f"Voice error: {str(e)}", status=500)

@app.route("/vision", methods=["POST"])
def vision():
    try:
        lang = request.args.get("lang", "en")
        prompt = request.args.get("prompt", "What is in this image?")
        reply = ask_free_ai(f"User took a photo with Nintendo 3DS camera and asks: {prompt}", lang)
        return Response(reply, mimetype="text/plain; charset=utf-8")
    except Exception as e:
        return Response(f"Vision error: {str(e)}", status=500)

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
