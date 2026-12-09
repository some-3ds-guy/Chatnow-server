import os
import io
import wave
import base64
import struct
import urllib.parse
import requests
import static_ffmpeg
static_ffmpeg.add_paths()

from flask import Flask, request, Response
from PIL import Image
from unidecode import unidecode
from gtts import gTTS
from pydub import AudioSegment
import speech_recognition as sr

app = Flask(__name__)

LANG_MAP = {
    "en": "English", "pl": "Polish", "ru": "Russian",
    "es": "Spanish", "de": "German", "fr": "French", "ja": "Japanese"
}

STT_LANG_MAP = {
    "en": "en-US", "pl": "pl-PL", "ru": "ru-RU",
    "es": "es-ES", "de": "de-DE", "fr": "fr-FR", "ja": "ja-JP"
}

def ask_free_ai(prompt, lang_name):
    system_prompt = f"You are ChatNow on a Nintendo 3DS. Answer concisely in {lang_name}."
    payload = {
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": prompt}
        ],
        "model": "openai"
    }
    res = requests.post("https://pollinations.ai", json=payload, timeout=30)
    return res.text

@app.route("/", methods=["GET"])
def home():
    return "ChatNow 3DS Server is Awake & Running!"

@app.route("/chat", methods=["POST"])
def chat():
    data = request.json
    prompt = data.get("prompt", "")
    lang_name = LANG_MAP.get(data.get("lang", "en"), "English")
    try:
        reply = ask_free_ai(prompt, lang_name)
        return Response(unidecode(reply), mimetype="text/plain")
    except Exception as e:
        return Response(f"Error: {str(e)}", status=500)

@app.route("/vision", methods=["POST"])
def vision():
    lang_code = request.args.get("lang", "en")
    lang_name = LANG_MAP.get(lang_code, "English")
    user_prompt = request.args.get("prompt", "Describe what you see.")
    raw_rgb565 = request.data

    try:
        img = Image.frombytes("RGB", (400, 240), raw_rgb565, "raw", "BGR;16")
        jpg_io = io.BytesIO()
        img.save(jpg_io, format="JPEG", quality=80)
        b64_img = base64.b64encode(jpg_io.getvalue()).decode("utf-8")

        payload = {
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": f"{user_prompt} Answer concisely in {lang_name}."},
                        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64_img}"}}
                    ]
                }
            ],
            "model": "openai"
        }
        res = requests.post("https://pollinations.ai", json=payload, timeout=40)
        return Response(unidecode(res.text), mimetype="text/plain")
    except Exception as e:
        return Response(f"Vision Error: {str(e)}", status=500)

@app.route("/voice", methods=["POST"])
def voice():
    lang_code = request.args.get("lang", "en")
    lang_name = LANG_MAP.get(lang_code, "English")
    stt_lang = STT_LANG_MAP.get(lang_code, "en-US")
    raw_pcm = request.data

    try:
        wav_io = io.BytesIO()
        with wave.open(wav_io, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(16360)
            wf.writeframes(raw_pcm)
        wav_io.seek(0)

        recognizer = sr.Recognizer()
        with sr.AudioFile(wav_io) as source:
            audio_data = recognizer.record(source)
        user_text = recognizer.recognize_google(audio_data, language=stt_lang)

        reply_text = ask_free_ai(f"{user_text} (Reply briefly in max 2 short sentences)", lang_name)

        tts = gTTS(text=reply_text, lang=lang_code)
        mp3_io = io.BytesIO()
        tts.write_to_fp(mp3_io)
        mp3_io.seek(0)

        audio = AudioSegment.from_file(mp3_io, format="mp3")
        audio = audio.set_frame_rate(16000).set_channels(1).set_sample_width(2)
        return Response(audio.raw_data[:240000], mimetype="application/octet-stream")
    except Exception as e:
        return Response(b"", status=500)

@app.route("/image", methods=["POST"])
def image():
    prompt = request.json.get("prompt", "")
    try:
        encoded_prompt = urllib.parse.quote(prompt)
        img_url = f"https://pollinations.ai{encoded_prompt}?width=400&height=240&nologo=true"
        img_data = requests.get(img_url, timeout=30).content

        img = Image.open(io.BytesIO(img_data)).convert("RGB").resize((400, 240)).rotate(90, expand=True)
        rgb565_bytes = bytearray()
        for r, g, b in img.getdata():
            rgb565 = ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)
            rgb565_bytes.extend(struct.pack("<H", rgb565))

        return Response(bytes(rgb565_bytes), mimetype="application/octet-stream")
    except Exception as e:
        return Response(f"Error: {str(e)}", status=500)

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
