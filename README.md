# Minimal ReAct Agent Demo

A tiny FastAPI app that demonstrates a simple ReAct loop: thought, action, observation, final answer.

## Run locally

1. Install dependencies:
   ```bash
   python -m pip install -r requirements.txt
   ```
2. Start the app:
   ```bash
   uvicorn main:app --reload
   ```
3. Open `http://127.0.0.1:8000` in your browser.

## Notes

- No authentication or database required.
- The backend uses a simple web-search helper and a minimal ReAct decision loop.
- If web search fails, the tool returns a fallback message.
