# One Card

Complaints about the same local problem, written in different Indian languages, become one card an officer can act on.

Built for the BharatGen Embeddathon, 16-17 December 2026. **Status: the core runs and is tested with a fake model only. It has not been run on Param 2 yet, so there are no results.**

## How it works

1. A citizen reports a problem in any language and picks an area. Phone numbers, email addresses and @handles are removed first.
2. Param 2 Embedding turns the text into one vector.
3. The report joins the closest card in the same area, or starts a new one.
4. A new card goes to the department whose two-sentence description is closest, or waits if none fits. Adding a department moves the waiting cards that fit it.

The two similarity limits in `onecard/core.py` are placeholders until they are tuned on Param 2 scores.

## Model calls (complete list)

The only AI model is **Param 2 Embedding**. No LLM, no other embedding model, no reranker. Every call goes through `onecard/embed.py` and is logged on the Model calls page. Repeated texts are reused from a cache. If the API answers "too many requests", the call is tried at most twice more, and each try is logged.

| When | Text sent | Calls |
|---|---|---|
| A report is sent | The masked report | 1 |
| A department is added | Its description | 1 |
| A report is sent and department texts are not cached | Department descriptions | 1 for all |

## Run it

Needs [uv](https://docs.astral.sh/uv/). Copy `.env.example` to `.env` and fill it in. The key is read only by the server.

    uv run --env-file .env uvicorn onecard.app:app
    uv run pytest

## Limits

- No login yet, so run it on your own machine only.
- Names and street addresses inside a report are not masked.
- Cards show the script a report is written in, not its language.
- The request format in `onecard/embed.py` follows the organisers' Param Embeddings Lab notebook. Sending several texts in one request is not confirmed yet.

## How it was made

The code was written during the build window with an AI coding tool (Claude Code). An earlier prototype by the same author, made before the window, was used as reference for the idea and design.
