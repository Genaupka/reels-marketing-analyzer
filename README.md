# reels-marketing-analyzer

CLI-инструмент, который скачивает Instagram/Facebook Reels, TikTok и YouTube Shorts и выдаёт **детальный маркетинговый разбор**: хуки, механика удержания, целевая стратегия, воспроизводимая формула, идеи улучшений и альтернативные хуки для A/B-тестов. Транскрибация в комплекте.

## Что он делает

1. **Скачивает видео** через `yt-dlp` (Instagram Reels, FB Reels, TikTok, YouTube Shorts). Опционально — через **Apify** (`--use-apify`) для более богатых метаданных (просмотры, лайки, музыка).
2. **Транскрибирует речь** через OpenAI Whisper API (по умолчанию) или локально через `faster-whisper` (бесплатно).
3. **Берёт ключевые кадры** (ffmpeg) и прогоняет их через vision-модель (GPT-4o или Claude 3.5 Sonnet).
4. **Выдаёт структурированный отчёт** в Markdown + JSON:
   - резюме видео и почему оно зашло;
   - разбор хука (текст, тайминг, механика, оценка 0-10);
   - механика удержания (ритм, pattern interrupts, приёмы монтажа, слабые места);
   - стратегия (ЦА, ценность, триггеры, CTA);
   - оценка хэштегов;
   - **воспроизводимая формула** — готовый шот-скрипт с таймингом;
   - список улучшений;
   - 3-5 альтернативных хуков для A/B-тестов;
   - **comment intelligence** — разбор топ-комментов: тональность, голос аудитории, повторяющиеся вопросы, возражения, идеи для follow-up видео (только при `--use-apify`);
   - reactions breakdown для Facebook (like/love/haha/wow/sad/angry);
   - риски платформы.

## Установка

Требуется Python 3.10+ и `ffmpeg` в PATH.

```bash
# Клонировать репозиторий
git clone <repo-url>
cd reels-marketing-analyzer

# Поставить зависимости
pip install -e .

# Опционально — локальный Whisper (без OpenAI API)
pip install -e '.[local-whisper]'

# Поставить ffmpeg (если нет)
# Ubuntu/Debian: sudo apt install ffmpeg
# macOS:        brew install ffmpeg
```

## Настройка

Скопируйте `.env.example` в `.env` и заполните ключи:

```bash
cp .env.example .env
```

Минимально нужно `OPENAI_API_KEY`. Остальное опционально.

| Переменная | Зачем | По умолчанию |
|---|---|---|
| `LLM_PROVIDER` | `openai` или `anthropic` | `openai` |
| `OPENAI_API_KEY` | Анализ + vision + Whisper API | — |
| `OPENAI_MODEL` | Модель для анализа | `gpt-4o` |
| `OPENAI_TRANSCRIBE_MODEL` | Модель транскрибации | `whisper-1` |
| `ANTHROPIC_API_KEY` | Если хотите Claude | — |
| `ANTHROPIC_MODEL` | Модель Claude | `claude-3-5-sonnet-latest` |
| `TRANSCRIBE_BACKEND` | `openai` или `local` | `openai` |
| `APIFY_TOKEN` | Для `--use-apify` (IG/FB) | — |

## Использование

```bash
# Минимально
analyze-reel "https://www.instagram.com/reel/CxYz123/"

# С Apify (для IG/FB), локальным Whisper, Claude вместо GPT
analyze-reel "https://www.instagram.com/reel/CxYz123/" \
  --use-apify \
  --transcribe local \
  --provider anthropic

# Отчёт сохранится в ./output/<platform>/<slug>/analysis.md
```

Все флаги:

```
--output-dir PATH       корневая папка для результатов (default: ./output)
--env-file PATH         путь к .env
--use-apify             использовать Apify для IG/FB (нужен APIFY_TOKEN)
                        также подтягивает топ-20 комментов + reactions breakdown
--provider {openai,anthropic}
--transcribe {openai,local}
--model NAME            напр. gpt-4o-mini (~15x дешевле) или claude-3-5-haiku-latest
--skip-transcription    пропустить Whisper
--skip-frames           пропустить кадровый анализ (-25% стоимости)
--max-frames INT        сколько кадров сэмплировать (default: 8)
```

## Выход

```
output/
└── instagram/
    └── https-www-instagram-com-reel-cxyz123/
        ├── <id>.mp4            # само видео
        ├── ytdlp_info.json     # сырые метаданные yt-dlp
        ├── audio/<id>.m4a      # извлечённое аудио 16kHz mono
        ├── frames/             # сэмплированные кадры
        ├── transcript.json     # таймкодированный транскрипт
        ├── metadata.json       # структурированные метаданные
        ├── analysis.json       # сырой JSON от LLM
        └── analysis.md         # финальный читаемый отчёт
```

## Стоимость (ориентир)

- **OpenAI GPT-4o + 8 кадров** (low detail) + ~500 слов анализа: ≈ $0.03-0.05 за видео.
- **OpenAI Whisper API**: $0.006/мин — за 30-сек Reels ≈ $0.003.
- **Apify Instagram Reel Scraper**: ~$0.02 за Reel на pay-per-result.
- **Локальный Whisper**: бесплатно, но медленнее (CPU: ~30 сек на 30-сек видео с моделью `base`).

Итого: один Reel через OpenAI + yt-dlp ≈ **$0.03-0.06**. Бесплатные альтернативы — yt-dlp + локальный Whisper + Claude (если есть подписка).

## Тесты

```bash
pip install -e '.[dev]'
pytest
ruff check src tests
```

## Лицензия

MIT.
