# Sakhyam FAQ & Inventory Chatbot - Project Instructions

This file contains foundational mandates for the Sakhyam prototype. These instructions take precedence over general defaults.

## 🛠️ Core Technology Stack
- **Backend:** FastAPI (Python)
- **AI Engine:** GPT-4 (via OpenAI API) with Tool Calling / MCP.
- **Database:** MongoDB (using `conversations_collection`, `product_catalog`, and `faq_knowledge_base`)
- **State Management:** Web cookies (`sakhyam_chat_sid` containing UUIDv4)

## 📐 Engineering Standards
- **Dynamic AI Responses:** Use the LLM to generate conversational responses. The LLM must rely STRICTLY on data retrieved from the database or Shopify tools to prevent hallucinations.
- **Engagement Rule:** Every bot response MUST finish with a proactive follow-up question to encourage user interaction.
- **Input Constraints:** Enforce a **500-character** limit on incoming user messages via Pydantic.
- **Data Access (Memory):** Pull the last **10 rows** matching a `session_id` when retrieving conversation context from MongoDB for the LLM.

## 🔄 Workflow & Collaboration Mandates
- **Consult Before Change:** You MUST ask the user before making any code changes. Explain the proposed change and wait for explicit confirmation.
- **Zero Hallucination:** If you are unsure about any project detail or technical implementation, ask for clarification instead of guessing.
- **Reproduction First:** Before applying a bug fix, you must empirically reproduce the failure with a test or script.

## 📂 Project Structure
- `/` - Project root with documentation and main configurations.
- `DATABASE_SCHEMA.json` - Defines MongoDB collection structures.
- `ARCHITECTURE_AND_GUARDRAILS.md` - Detailed logic for fallback and session management.
