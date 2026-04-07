from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel
from typing import Optional
import os
import re
import html
import requests
from urllib.parse import quote_plus

app = FastAPI(title="ReAct Agent Demo")

class AgentRequest(BaseModel):
    question: str

REACT_PROMPT = """
You are a ReAct agent. Follow the strict structure below.
Thought: Internal reasoning step-by-step.
Action: Choose either SearchTool(query) or NoAction.
Observation: The result of the tool, or "No action taken".
Final Answer: Provide a concise, grounded answer.

Tool:
SearchTool(query) -> returns short summaries of web search results.

Rules:
- Think step-by-step.
- Use SearchTool only when necessary.
- Do not hallucinate facts.
- Prefer the tool for external or current information.
"""

SEARCH_TOOL_DOC = {
    "name": "SearchTool",
    "description": "Use this tool only when the user asks for external or current facts.",
    "example": "SearchTool(\"Who won the 2024 Olympics opening ceremony?\")",
}

KNOWN_ANSWERS = {
    "what is react": "ReAct is a reasoning pattern that alternates internal thought with tool actions before giving a final answer.",
    "what is react pattern": "ReAct is a reasoning pattern that alternates internal thought, tool action, observation, and a final answer.",
    "what is python": "Python is a high-level programming language used for backend services, scripting, and data work.",
}


def duckduckgo_instant_answer(query: str) -> str:
    url = "https://api.duckduckgo.com/?q=" + quote_plus(query) + "&format=json&no_html=1&skip_disambig=1"
    headers = {"User-Agent": "Mozilla/5.0"}
    response = requests.get(url, headers=headers, timeout=6)
    response.raise_for_status()
    data = response.json()

    abstract = data.get("AbstractText", "").strip()
    if abstract:
        source = data.get("AbstractURL") or data.get("AbstractSource") or ""
        source_text = f" ({source})" if source else ""
        return f"{abstract}{source_text}"

    items = []
    for topic in data.get("RelatedTopics", [])[:4]:
        if "Text" in topic and topic["Text"]:
            items.append(topic["Text"].strip())
        elif "Result" in topic and topic["Result"]:
            snippet = re.sub(r'<.*?>', ' ', topic["Result"])
            snippet = html.unescape(snippet).strip()
            if snippet:
                items.append(snippet)

    if items:
        return '\n'.join(f"- {item}" for item in items)
    return ""


def scrape_duckduckgo(query: str) -> str:
    url = "https://html.duckduckgo.com/html/?q=" + quote_plus(query)
    headers = {"User-Agent": "Mozilla/5.0"}
    response = requests.get(url, headers=headers, timeout=6)
    response.raise_for_status()
    html_text = response.text

    snippets = re.findall(r'<a[^>]+class="result__snippet"[^>]*>(.*?)</a>', html_text, flags=re.S)
    if not snippets:
        snippets = re.findall(r'<div[^>]+class="result__snippet"[^>]*>(.*?)</div>', html_text, flags=re.S)

    cleaned = []
    for snippet in snippets[:3]:
        text = re.sub(r'<.*?>', ' ', snippet)
        text = html.unescape(text).strip()
        text = ' '.join(text.split())
        if text:
            cleaned.append(text)

    if cleaned:
        return '\n'.join(f"- {line}" for line in cleaned)
    return "No search snippets found."


def search_web(query: str) -> str:
    try:
        result = duckduckgo_instant_answer(query)
        if result:
            return result
        return scrape_duckduckgo(query)
    except Exception as exc:
        return f"Search tool failed to fetch web results. ({exc})"


def needs_search(question: str) -> bool:
    query = question.lower().strip()
    if any(token in query for token in ["today", "current", "latest", "recent", "new", "news", "when", "who", "what", "where", "how many", "population", "price", "exchange", "year", "date"]):
        return True
    return False


def summarize_observation(observation: str) -> Optional[str]:
    if not observation or observation.startswith("Search tool failed") or observation == "No search snippets found.":
        return None
    lines = [line.strip() for line in observation.splitlines() if line.strip()]
    if not lines:
        return None
    first_line = lines[0]
    return first_line[2:] if first_line.startswith("- ") else first_line


def local_react_agent(question: str) -> str:
    normalized = question.lower().strip()
    if normalized in KNOWN_ANSWERS:
        thought = "I can answer directly from internal knowledge."
        action = "NoAction"
        observation = "No action taken."
        final = KNOWN_ANSWERS[normalized]
    else:
        action = f"SearchTool(\"{question}\")"
        observation = search_web(question)
        thought = "I should use the search tool because I do not have a confident internal answer."
        summary = summarize_observation(observation)
        if summary:
            final = f"Based on the search result, {summary}"
        else:
            final = "I could not find a clear answer from the search tool. The observation above is the best information available."

    return f"Thought: {thought}\nAction: {action}\nObservation: {observation}\nFinal Answer: {final}"


@app.get("/", response_class=HTMLResponse)
def home() -> HTMLResponse:
    html_body = """
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<title>ReAct Agent Demo</title>
<style>
body { font-family: Arial, sans-serif; margin: 0; padding: 24px; background: #f7f7f7; }
main { max-width: 720px; margin: 0 auto; background: white; padding: 24px; border-radius: 12px; box-shadow: 0 12px 24px rgba(0,0,0,0.08); }
textarea, input { width: 100%; box-sizing: border-box; font-size: 1rem; }
#chat { min-height: 240px; margin-bottom: 16px; padding: 16px; background: #f2f2f2; border-radius: 10px; overflow-wrap: anywhere; }
.message { margin-bottom: 12px; }
.message strong { display: block; margin-bottom: 4px; }
button { padding: 10px 16px; border: none; border-radius: 8px; background: #2563eb; color: white; cursor: pointer; }
button:disabled { opacity: 0.6; cursor: default; }
</style>
</head>
<body>
<main>
<h1>ReAct Agent Demo</h1>
<div id="chat"></div>
<input id="question" type="text" placeholder="Ask a question..." />
<button id="sendBtn">Send</button>
<script>
const chat = document.getElementById('chat');
const questionInput = document.getElementById('question');
const sendBtn = document.getElementById('sendBtn');
function appendMessage(role, text) {
  const block = document.createElement('div');
  block.className = 'message';
  block.innerHTML = `<strong>${role}</strong><div>${text.replace(/\\n/g, '<br>')}</div>`;
  chat.appendChild(block);
  chat.scrollTop = chat.scrollHeight;
}
async function send() {
  const question = questionInput.value.trim();
  if (!question) return;
  appendMessage('User', question);
  questionInput.value = '';
  sendBtn.disabled = true;
  appendMessage('Agent', 'Thinking...');
  try {
    const response = await fetch('/api/agent', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question }),
    });
    const data = await response.json();
    chat.lastChild.querySelector('div').innerHTML = data.agent_response.replace(/\\n/g, '<br>');
  } catch (error) {
    chat.lastChild.querySelector('div').innerHTML = 'Error: could not reach the agent.';
  } finally {
    sendBtn.disabled = false;
  }
}
sendBtn.addEventListener('click', send);
questionInput.addEventListener('keydown', (event) => {
  if (event.key === 'Enter') send();
});
</script>
</main>
</body>
</html>
"""
    return HTMLResponse(html_body)


@app.post("/api/agent")
def run_agent(request: AgentRequest):
    question = request.question.strip()
    if not question:
        return JSONResponse(status_code=400, content={"error": "Question is required."})
    return {"agent_response": local_react_agent(question)}
