# reels-marketing-analyzer

CLI-инструмент для **маркетингового разбора Facebook Reels** (+ Instagram Reels, TikTok и YouTube Shorts — код общий): скачивает видео, собирает метаданные и топ-комменты, прогоняет всё через GPT-4o / Claude и выдаёт детальный отчёт — хуки, механика удержания, стратегия, воспроизводимая формула, идеи улучшений, comment intelligence.

Транскрибация есть в коде как отдельный модуль, но **по умолчанию выключена** — включается флагом `--with-transcription` или вызовом `reels_analyzer.transcriber.transcribe(...)` из кода, если нужно встроить в существующий пайплайн.

## Что он делает (default: FB Reels, без транскрибации)

1. **Скачивает видео** через `yt-dlp` (IG Reels, **FB Reels** — основной сценарий, TikTok, YouTube Shorts). Опционально — через **Apify** (`--use-apify`) для более богатых метаданных.
2. **(опционально) Транскрибирует речь** — `--with-transcription` → OpenAI Whisper API, либо `--transcribe local` → локальный `faster-whisper` бесплатно.
3. **Извлекает ключевые кадры** через `ffmpeg` (8 штук по умолчанию) и отправляет в vision-модель.
4. **Достаёт топ-комменты + reactions breakdown** (только при `--use-apify` и валидном `APIFY_TOKEN`).
5. **Выдаёт структурированный отчёт** в Markdown + JSON:
   - резюме и почему видео зашло;
   - разбор хука (текст, тайминг, механика, оценка 0-10);
   - механика удержания (ритм, pattern interrupts, приёмы монтажа, слабые места);
   - стратегия (ЦА, ценность, триггеры, CTA);
   - оценка хэштегов;
   - **воспроизводимая формула** — шот-скрипт с таймингом;
   - список улучшений;
   - 3-5 альтернативных хуков для A/B-тестов;
   - **comment intelligence** — тональность, голос аудитории, повторяющиеся вопросы, возражения, идеи для follow-up;
   - Facebook reactions breakdown (like/love/haha/wow/sad/angry);
   - риски платформы.

## Установка

Требуется Python 3.10+ и `ffmpeg` в PATH.

```bash
git clone <repo-url>
cd reels-marketing-analyzer
pip install -e .

# Опционально — для --with-transcription --transcribe local
pip install -e '.[local-whisper]'

# ffmpeg
# Ubuntu/Debian: sudo apt install ffmpeg
# macOS:        brew install ffmpeg
```

## Настройка

```bash
cp .env.example .env
```

Минимум — `OPENAI_API_KEY`. Для FB-reels с комментами добавьте `APIFY_TOKEN`.

| Переменная | Зачем | По умолчанию |
|---|---|---|
| `LLM_PROVIDER` | `openai` или `anthropic` | `openai` |
| `OPENAI_API_KEY` | Анализ (GPT-4o vision) | — |
| `OPENAI_MODEL` | Модель анализа | `gpt-4o` |
| `OPENAI_TRANSCRIBE_MODEL` | Модель Whisper API | `whisper-1` |
| `ANTHROPIC_API_KEY` | Если хотите Claude | — |
| `ANTHROPIC_MODEL` | Модель Claude | `claude-3-5-sonnet-latest` |
| `TRANSCRIBE_BACKEND` | `openai` или `local` | `openai` |
| `APIFY_TOKEN` | Для `--use-apify` (рекомендуется для FB) | — |
| `APIFY_FACEBOOK_ACTOR` | Основной актор FB scraping | `apify/facebook-video-scraper` |
| `APIFY_FACEBOOK_COMMENT_ACTOR` | Актор для топ-комментов FB | `apify/facebook-comments-scraper` |
| `TOP_COMMENTS_LIMIT` | Сколько комментов тянуть | `20` |

## Использование

**Основной сценарий — FB Reel через Apify с комментами:**

```bash
analyze-reel "https://www.facebook.com/reel/<id>/" --use-apify
```

**Минимально — без Apify (только yt-dlp, без комментов):**

```bash
analyze-reel "https://www.facebook.com/reel/<id>/"
```

**Бюджетный (в ~15× дешевле):**

```bash
analyze-reel "https://www.facebook.com/reel/<id>/" --use-apify --model gpt-4o-mini
```

**С транскрибацией (если нужна расшифровка речи в отчёте):**

```bash
analyze-reel "https://www.facebook.com/reel/<id>/" --use-apify --with-transcription
```

**Все флаги:**

```
--output-dir PATH       корневая папка для результатов (default: ./output)
--env-file PATH         путь к .env
--use-apify             использовать Apify (нужен APIFY_TOKEN)
                        подтягивает топ-20 комментов + FB reactions breakdown
--provider {openai,anthropic}
--transcribe {openai,local}
                        используется, только если включена транскрибация
--model NAME            напр. gpt-4o-mini (~15x дешевле) или claude-3-5-haiku-latest
--with-transcription /
--no-transcription      включить/выключить Whisper-транскрибацию (default: выкл)
--skip-frames           не сэмплировать кадры (vision отключается)
--max-frames INT        сколько кадров сэмплировать (default: 8)
```

## Выход

```
output/
└── facebook/
    └── https-www-facebook-com-reel-123/
        ├── <id>.mp4            # само видео
        ├── ytdlp_info.json     # сырые метаданные yt-dlp (если yt-dlp путь)
        ├── apify_item.json     # сырые метаданные Apify (если --use-apify)
        ├── apify_comments.json # топ-комменты (если Apify доступ к comment-actor)
        ├── frames/             # сэмплированные кадры
        ├── transcript.json     # транскрипт (пустой, если --no-transcription)
        ├── metadata.json       # структурированные метаданные (+top_comments, +reactions)
        ├── analysis.json       # сырой JSON от LLM (включая comment_intelligence)
        └── analysis.md         # финальный читаемый отчёт
```

## Стоимость за 1 Reel (по умолчанию — без транскрибации)

| Статья | За 1 Reel | Примечание |
|---|---:|---|
| OpenAI GPT-4o (анализ + 8 кадров vision) | ~$0.016 | Можно `--model gpt-4o-mini` → ~$0.001 |
| Apify FB scrape | ~$0.005 | `apify/facebook-video-scraper` |
| Apify FB comments | ~$0.002 | Отдельный actor, опционально |
| **Итого: full pipeline** | **~$0.023** | Apify + GPT-4o |
| Итого: бюджет (`--model gpt-4o-mini`) | ~$0.008 | -15× на анализе |
| Итого: minimal (yt-dlp, без комментов) | ~$0.016 | Никаких Apify-расходов |
| *Добавка: с `--with-transcription`* | *+$0.003* | *Whisper API 30 сек = 0.003; local — бесплатно* |

Примеры на объёмы:

| Reels | Full pipeline | Budget (gpt-4o-mini) |
|---|---:|---:|
| 10 | $0.23 | $0.08 |
| 100 | $2.30 | $0.80 |
| 180 | $4.14 | $1.44 |
| 1000 | $23.00 | $8.00 |

Apify Free plan даёт $5/мес кредитов — этого хватает на ~700 FB Reels с комментами.

## Встраивание в существующий пайплайн

Если у вас уже есть своя оркестрация, CLI вам не нужен — используйте модули напрямую:

```python
from pathlib import Path
from reels_analyzer.config import load_config
from reels_analyzer.downloader import download_reel
from reels_analyzer.frames import extract_key_frames
from reels_analyzer.analyzer import analyze
from reels_analyzer.report import write_report
from reels_analyzer.models import Transcript

config = load_config()  # читает .env + env vars
out_dir = Path("my/output/path")
out_dir.mkdir(parents=True, exist_ok=True)

# 1. скачиваем + метаданные (с FB комментами если Apify доступен)
video_path, metadata = download_reel(url, out_dir, config, prefer_apify=True)

# 2. кадры
frames = extract_key_frames(video_path, out_dir / "frames", max_frames=8)

# 3. транскрибация - опционально
# from reels_analyzer.transcriber import transcribe
# transcript = transcribe(video_path, out_dir / "audio", config)
transcript = Transcript(text="", segments=[])  # без транскрибации

# 4. анализ
analysis = analyze(metadata, transcript, frames, config)

# 5. отчёт
report_path = write_report(out_dir, metadata, transcript, frames, analysis)
```

Каждый модуль независим: можно взять только `downloader` для сбора данных, только `analyzer` если у вас уже есть кадры и метаданные, и т.д.

## Тесты

```bash
pip install -e '.[dev]'
pytest             # 28 тестов, сеть не требуется
ruff check src tests
```

## Лицензия

MIT.
