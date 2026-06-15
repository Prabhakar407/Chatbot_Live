# Product Requirement Document (PRD)
## Project Name: Sakhyam FAQ & Mock-Inventory Chatbot Prototype

---

## 1. Product Overview & Context
Sakhyam is an e-commerce brand specializing in kids' spiritual products (Krishna/Jagannath plush toys, divine activity cards, and board books). For this testing prototype, we are creating a safe, non-hallucinating chatbot widget backend that behaves like a live representative on `https://sakhyam.com/`.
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
## 2. Core User Experience (UX) Goals
* **Instant Answers:** Provide immediate, high-fidelity responses to standard customer questions.
* **Strategic Engagement:** The chatbot must never give dead-end answers. Every single interaction must finish with a proactive follow-up question (e.g., *“Would you like me to recommend a toy based on your child's age?”*) to boost click-through rates.
* **High-Fidelity Simulation:** When a user asks about product availability, the chatbot must appear to "think" and scan the website's live inventory records, providing a premium shopping feel.

## 3. Functional Requirements
* **Session Continuity:** The chatbot must remember who the user is throughout a browsing session so it can map conversation context.
* **Predefined Routing:** If a question matches a known category (Safety, Shipping, Returns, Stock), it returns the exact approved response.
* **Graceful Deflection (Unhandled Queries):** If a user types something

 completely unrelated (e.g., *"What is the weather today?"*), the bot must gently say it cannot find that information, flag the message internally for review, and pass it off to a simulated human queue.

## 4.Consult before changing
The agent must ask me before making any change in code and sugest me what the agent will do.And if the agent get any doubt about anything the agent should ask me instead of halucinating.