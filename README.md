# GenStudio

A Windows desktop app for generating images and videos with your own API keys. One window gives you access to fal.ai, Replicate, OpenAI and Google models.

## Download

Get **GenStudio.exe** from the [Releases page](../../releases/tag/latest). Every push to `main` builds a fresh copy automatically. Windows SmartScreen may warn you because the exe isn't code-signed. If it does, click **More info → Run anyway**.

## Setup

1. Open the **Settings** tab and paste in a key for any provider you want to use:
   - **fal.ai** (recommended): one key covers Nano Banana, FLUX, Seedream, GPT Image, Veo 3.1, Kling 3.0, Seedance and many more. [Get a key](https://fal.ai/dashboard/keys)
   - **Replicate**: [Get a key](https://replicate.com/account/api-tokens)
   - **OpenAI**: GPT Image models. [Get a key](https://platform.openai.com/api-keys)
   - **Google**: Nano Banana and Veo through the Gemini API. [Get a key](https://aistudio.google.com/apikey)
2. Click **Save**. Keys are stored in Windows Credential Manager, not in a text file.

## Tabs

| Tab | What it does |
|---|---|
| **Image** | Text to image |
| **Edit** | Upload, paste, or send over one or more images and describe the change |
| **Video** | Text to video, or Image to video (animates a still) |
| **Gallery** | Everything you've generated. Search, reuse prompts, open files, see estimated spend |
| **Settings** | API keys, output folder, theme, model list |

- Outputs are saved to `Pictures\GenStudio\<date>\` by default.
- **→Edit / →Video** buttons send a result straight into the next step.
- **×2 / ×4** queues several runs at once. Jobs run in parallel and can be cancelled.
- **Advanced JSON** passes extra parameters to the model, e.g. `{"seed": 42, "negative_prompt": "blurry"}`. The "docs" link under each model shows every parameter it accepts.
- Costs shown are **rough estimates** for default settings. Check your provider dashboard for actual billing.

## Adding models

New models come out constantly. To add one:
- In any tab, choose **➕ Custom model…** and paste a model ID (e.g. `fal-ai/flux/dev`), or
- **Settings → Edit models.json**, add an entry, then click **Reload models**.

Each entry in `models.json` looks like this:

```json
{"provider": "fal", "mode": "i2v", "id": "fal-ai/kling-video/v3/pro/image-to-video",
 "name": "Kling 3.0 Pro", "image_param": "start_image_url", "est_usd": 1.2,
 "options": [{"key": "duration", "label": "Length", "choices": ["5", "10"]}]}
```

`mode` is one of `t2i`, `edit`, `t2v` or `i2v`. Model IDs are listed at [fal.ai/models](https://fal.ai/models) and [replicate.com/explore](https://replicate.com/explore).

## Notes

- OpenAI shut down its Sora video API in September 2026, so OpenAI is image-only here.
- Video generations take 1–5 minutes and cost real money (about $0.35–$3+ per clip on premium models).

## Run from source

Install Python 3.10+ from python.org, then double-click `run.bat`. Use `build.bat` to build the exe locally.

## Prompt Builder

Each generation tab has a collapsible **Prompt Builder** under the prompt box.

- Pick from a list for each category (style, lighting, mood, shot, lens, composition, color, quality, things to avoid). Video adds camera movement, motion and audio; Edit adds "keep unchanged". You can also type your own text in any box.
- Type your core idea in the prompt box. The builder adds your picks when you generate, and the preview shows exactly what will be sent.
- **Auto / Sentences / Tags:** Auto writes plain sentences, and switches to comma-separated tags for SDXL-family models.
- **🎲 Random** fills the categories at random. Tick "keep on 🎲" on a row to lock it.
- **Presets** save and reload a full combination.
- **💾** saves what you typed as a new option. **Edit option lists** opens `prompt_options.json` where you can add or hide options.

## Safety checker switch

Open-weight models that expose a safety-checker setting (FLUX Dev/Schnell, SDXL) show a **Turn off this model's safety checker** checkbox. Hosted frontier models (Nano Banana, GPT Image, Veo, Kling, Seedance) don't offer one, and their filters always apply. Provider terms of service still apply either way.

## Prompt LLM (PrivateLM, llama.cpp, LM Studio, Ollama…)

In **Settings → Prompt LLM**, enter the Base URL (e.g. `http://192.168.1.74:8080/v1`), API key and model name of any OpenAI-compatible server, then **Save**. **Test / fetch model** checks the connection and fills in the model name. In the Prompt Builder, **✨ Enhance with LLM** rewrites your idea and option picks into a finished prompt tailored to the selected image/video model. **↩ Undo** restores what you had. Your computer must be on the same network as the server.

## Local image server (CyberRealistic and other Stable Diffusion models)

A text LLM such as Gemma can't generate images, so local image generation needs an image engine. In **Settings → Local image server**, choose a protocol, enter the server address, and click **Save** then **Test**. Then pick **CyberRealistic (SD 1.5)** in the Image tab.

- **Automatic1111 / Forge:** start it with `--api` and use `http://<pc-ip>:7860`.
- **OpenAI Images API:** LocalAI, stable-diffusion.cpp servers and similar. Use the address ending in `/v1`.

Notes for SD 1.5 models: the builder writes tag-style prompts, and "Avoid" items are sent as a real negative prompt instead of being added to the prompt text. Native size is 512×512 (the model page recommends 25–30 steps and CFG 7–8). Without a GPU expect several minutes per image. Video is not supported locally.

## Venice AI and OpenRouter

Both are in Settings with their own key rows (keys live in Windows Credential Manager).

- **Venice AI**: text → image, image editing (one image uses `/image/edit`, 2–3 images use `/image/multi-edit`) and video (queued, polled until the MP4 is ready). Its `safe_mode` is wired to the safety-checker switch.
- **OpenRouter**: text → image and editing through its `/images` endpoint (falls back to chat-completions image output for models that need it). No video.
- Both also work as the **prompt writer**: Settings → Prompt LLM → press the *OpenRouter* or *Venice* preset (it reuses the key you saved above).
- Model IDs on both services change often. If one fails, pick **Custom model…** and paste an ID from `GET /models?type=image` (Venice) or openrouter.ai/models.

## Faces (keep the same person)

1. **Faces tab** → *Add from photo or video…*. The app finds faces (OpenCV YuNet), samples about one frame per second of a video, and groups the faces by person (SFace). The two small models download once to `%APPDATA%/GenStudio/models`.
2. Name the people you want and press Save. Crops are stored in `%APPDATA%/GenStudio/faces`.
3. On the **Edit** tab (or **Image → Video** with a Veo reference model) tick the people under *People*, choose a model marked 👤 (Nano Banana, Seedream edit, Venice Qwen multi-edit, OpenRouter Nano Banana/GPT-5 Image, Veo 3.1 reference-to-video). Their saved photos are sent as reference images and the prompt gets a line telling the model which image is which person.

Limits: consistency is close, not perfect, and it varies by model. The local Stable Diffusion 1.5 server can't do this without extra add-ons (IP-Adapter/ReActor).

Safety: you must tick a one-time consent box (the faces are you, or people who agreed), and the "safety checker off" switch is **ignored** whenever saved faces are attached.
