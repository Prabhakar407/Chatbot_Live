# Technical Requirements & Guardrails: Sakhyam Prototype

This document establishes the technical limits, guardrail logic, and state management rules for the Sakhyam FAQ & Mock Inventory Chatbot.

## 1. Technical Guardrails & Constraints

### 🛑 Guardrail Logic (Prompt Injection & Topic Control)
* **System Constraint:** The chatbot must refuse to answer questions unrelated to Sakhyam products, shipping, orders, or spiritual kid toys. 
* **Implementation:** If the `match_confidence` score drops below a 65% token ratio, the engine forces a hard fallback response, preventing the user from hijacking the underlying model logic.

### 📊 Token Management (Input/Output Tracking)
* **Input Token Count Guard:** Incoming user messages are strictly capped via Pydantic at a length of 500 characters. This keeps input processing fast and protects against long-text denial-of-service attempts.
* **Output Token Count Guard:** Predefined answers are hardcoded responses. This ensures output token consumption is completely predictable and fixed per interaction.

### 🧠 Context Window & Chat Memory
* Since we are using predefined static matching instead of feeding a massive live chat history back into an LLM context window, **our memory footprint is practically zero**. 
* This completely eliminates the risk of hitting context window ceilings, saving significant processing power while ensuring instant response speeds.

## 2. Storing Chat History, Sessions & Cookies

### 🍪 Session Tracking via Web Cookies
1.  When a user opens the frontend chatbot widget for the first time, the client-side JavaScript checks for a local cookie called `sakhyam_chat_sid`.
2.  If the cookie does not exist, the browser generates a unique `UUIDv4` string and stores it as a cookie with a 7-day expiration date.
3.  Every subsequent request sent to our FastAPI `/api/chat` endpoint automatically passes this cookie string in the payload header.

### 🗄️ MongoDB Transaction Storage
Every conversation transaction is indexed cleanly inside MongoDB by its unique `session_id`. Instead of loading a giant history array every single turn, we pull only the **last 3 rows matching that session ID** if we need to see what the user previously talked about.

## 3. Simulated Inventory Engine (Pretending to Check the Website)
To make the bot appear highly intelligent without actually scraping `sakhyam.com`, we use a **time-delay mock state matrix**. 
* When a user asks: *"Is the Krishna plush toy available?"*, the backend will intentionally pause execution for **1.2 seconds** using Python's `asyncio.sleep()`.
* The terminal logs will print: `[SYS_MOCK] Accessing sakhyam.com inventory matrix...`
* The system then randomly returns an "In Stock" or "Limited Stock" predefined message to pretend a live lookup took place.