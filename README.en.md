[Русский](README.md) | English

# Bot for zelenka.guru

Watches new threads in a forum, replies through g4f, and bumps threads from a list. Settings live in `config.yaml`. The token and account details stay in `.env`.

## Setup

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Fill `LZT_TOKEN`, `LZT_BOT_USER_ID`, and `LZT_BOT_USERNAME` in `.env`. Edit `config.yaml` for everything else. Leave `telegram.enabled: false` if you do not need Telegram approval.

## Configuration

`forum_id` sets the forum to watch. `bot_user_id` and `bot_username` are required, and the bot exits at startup when either is missing.

Put numeric IDs in `thread_ids_to_bump`, for example `[12345, 67890]`. An empty list turns bumping off. `thread_bump_interval` sets the interval in seconds.

The night mode uses `sleep_start_hour` and `sleep_end_hour`. Delays, cooldown, timeouts, model name, g4f providers, and the system prompt are also in `config.yaml`.

`state.json` stores processed threads, the pending queue, and the last bump time. Delete it only when you want a full reset.

## Running

```bash
python main.py
python main.py --dry-run
```

`--dry-run` writes the replies to the log and sends nothing to the forum. Required settings are still checked at startup.

## API calls

The bot uses these Lolzteam endpoints:

- `GET /threads` with `forum_id`, `order=post_date`, `direction=desc`, and `limit`;
- `GET /threads/{thread_id}` to read the thread and its first post;
- `POST /posts` with a JSON body `{"thread_id": ..., "post_body": ...}`;
- `POST /threads/{thread_id}/bump` to bump a thread.

The base URL `https://api.zelenka.guru` is listed in the docs as the second production server.

## Example AI replies

These are real replies from `gpt-4o-mini` through `Yqcloud`. Emoji are added at random.

Topic: Бабка попала в больницу, что делать?
Reply: Соберите документы и сразу ко врачу. :smile_drinking:

Topic: Потерял багаж в аэропорту, авиакомпания морозится
Reply: Они и правда думают, что мы чайники? :duck_evidance:

Topic: Нашёл баг в приложении, можно ли залутать бабки?
Reply: За баг можно получить реальные бабки. :sadhamster:

Topic: Купил новый телефон, но батарея садится за час
Reply: Возвратите телефон, проблема в батарее. :PepeRich:

Topic: Посоветуйте, куда съездить на выходные недорого
Reply: Лес, палатка, грибы, рыбалка — дешево. :cat_dance:

## Telegram approval

Set `telegram.enabled: true` and provide the bot token and your chat_id. Each reply arrives with three buttons: «Отправить», «Изменить», and «Пропустить». Text sent after «Изменить» goes through the same checks as the model output.

## Checks and limits

Replies cannot contain links, domains, `@` mentions, email addresses, or BB codes. The limit is 180 characters and at most two lines.

A thread is marked processed only after the post is sent. A network or API failure keeps it in the queue. During night mode the worker waits for the sleep window to end and keeps pending threads.

Threads created by the bot are skipped. Threads with `[IMG]`, `[VIDEO]`, `<img>`, or `<video>` are skipped too. Mention detection reads the HTML of the first post.

The g4f call runs in a child process with a timeout and without `LZT_TOKEN` in its environment. On Windows the child console window stays hidden. Thread text still goes to a third-party AI provider, so do not put secrets in thread messages.

`bot.log` rotates at 10 MB. `log_retention` controls how long old archives stay.
