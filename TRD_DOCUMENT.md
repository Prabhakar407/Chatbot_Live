# Technical Requirement Document (TRD)
## System Specifications & Engineering Guardrails

---

## 1. System Engineering & Token Guardrails
To prevent common API issues, memory leaks, or endless token consumption, the backend enforces strict algorithmic guardrails:

* **Input Token Control (Payload Cap):** The incoming user message string is strictly evaluated. If it exceeds 500 characters, the API drops the request with a `422 Unprocessable Entity` error. This restricts malicious long-text inputs.
* **Output Token Control (Deterministic Responses):** Because the responses are mapped from hardcoded strings rather than dynamically generated on the fly by an LLM, the output token count is 100% predictable, protecting our runtime budget.
* **Context Window Optimization:** Standard LLMs require feeding entire historical chat logs back into the model context window on every turn, which gets expensive. This system completely avoids that by treating every message as an independent database transaction mapped to a unique `session_id`.

## 2. Session Architecture & Cookie Tracking
To manage chat state, the architecture mimics a standard stateless web session: