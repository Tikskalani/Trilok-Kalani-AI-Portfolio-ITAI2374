# Labs 11 and 12: Voice Interaction and Speech Processing, LLM Agent Integration and Natural-Language Behavior

**Problem.** Lab 11: give the robot a voice and ears (text to speech, speech to text, a wake word). Lab 12: connect it to large language models so it can follow natural-language requests.

**Approach.** In one session (November 13, 2026) I tested four TTS engines (Espeak, Pico2Wave, Piper, OpenAI TTS) and Vosk speech to text, then combined them with a wake word. For Lab 12 I compared a local Ollama model with cloud OpenAI gpt-4o-mini, and ran SunFounder's voice-active GPT demo, where the model's reply has a spoken part and an `ACTIONS:` line that maps to movements.

**Results.** Report: [L11_L12_Voice_and_LLM_Trilok_Kalani_ITAI2374.pdf](results/L11_L12_Voice_and_LLM_Trilok_Kalani_ITAI2374.pdf)
- Piper had the best offline voice on the Pi. Espeak and Pico2Wave are fast but robotic.
- Vosk (small English model) was reliable for short, clear phrases but garbled longer or noisy speech.
- gpt-4o-mini answered quickly and followed the ACTIONS format. The local llama3.2:3b was too slow for voice, so I used llama3.2:1b.
- Neither model had real-time data, so both refused to give the Houston weather.
- Most failures came from the pipeline (misheard speech, a flat battery, a mis-pasted API key), not from the language models.

**How to run.** These are SunFounder's AI Interaction lessons 14 to 20. Speech tests use the examples from the `sunfounder-voice-assistant` package, and the LLM demos are in `~/pidog/examples` (the OpenAI key goes in `secret.py`, which is never committed).

```bash
# Lab 11, speech (sunfounder-voice-assistant examples)
python3 tts_piper.py
python3 stt_vosk_wake_word.py

# Lab 12, LLMs (~/pidog/examples)
sudo python3 18.online_llm_test.py
sudo python3 19_voice_active_dog_ollama.py
sudo python3 20_voice_active_dog_gpt.py
```

Python packages are listed in `requirements.txt`. The full robot setup is in the [course README](../README.md).

**Data.** No dataset. Speech recognition used the pretrained `vosk-model-small-en-us-0.15`, local LLMs were pulled with Ollama (`llama3.2:1b`, `llama3.2:3b`), and cloud calls went to the OpenAI API with my own key, which is kept in `secret.py` and never committed.

**What I learned.** The one-shot `ACTIONS:` design has a real weakness: the model never finds out whether its actions worked, and it can't look anything up. That's the problem my capstone, [Boxy](../Final-Capstone-Boxy), solves with function calling and tool results.
