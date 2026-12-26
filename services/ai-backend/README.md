# AI Finance Agent — Backend (`services/ai-backend`)

Eğitim amaçlı, 0 TL / ücretsiz (Free Tier) öncelikli FastAPI (ASGI) backend servisi.

## Varsayılan Sağlayıcılar (ADR-011)

- Birincil LLM sağlayıcısı: `gemini` (Google AI Studio Free Tier — kredi kartı gerekmez)
- Yedek / çevrimdışı LLM sağlayıcısı: `ollama` (yerel OpenAI uyumlu endpoint: `http://127.0.0.1:11434/v1`, model: `qwen2.5:7b`)
- Test / sıfır kota modu: `mock`
- Ücretli sağlayıcılar (`openai`, `anthropic`) isteğe bağlıdır; anahtarlar boş bırakılsa dahi servis sorunsuz açılır.

> Not: Google AI Studio Free Tier kullanırken yalnızca sentetik/anonim veri kullanın. Gerçek API anahtarlarını `.env` dosyasına veya koda kesinlikle commit etmeyin.

## Kurulum (`uv`)

```powershell
cd services/ai-backend
uv sync --python 3.12
```

## Geliştirme Sunucusu

```powershell
uv run fastapi dev app/main.py --host 127.0.0.1 --port 8000
```

Sağlık kontrolü:

- `GET http://127.0.0.1:8000/api/v1/health`

## Kalite Kontrolleri

```powershell
uv run ruff check .
uv run ruff format --check .
uv run mypy app
uv run pytest
```
