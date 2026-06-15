import asyncio
import logging
import uuid
import httpx
from datetime import datetime, timedelta, UTC
from typing import Optional, List, Dict, Any
import os
from dotenv import load_dotenv
load_dotenv()

from fastapi import FastAPI, Request, Response, HTTPException, Depends, Cookie
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, validator
from motor.motor_asyncio import AsyncIOMotorClient
from swarm import Swarm, Agent
from openai import AsyncOpenAI
import tiktoken

# Configure Logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="Sakhyam FAQ & Real-Time Shopify Chatbot")

# CORS Configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],  # Vite's default port
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# MongoDB Configuration
MONGO_DETAILS = "mongodb://localhost:27017"
client = AsyncIOMotorClient(MONGO_DETAILS)
database = client.sakhyam_db
conversations_col = database.get_collection("conversations_collection")
product_col = database.get_collection("product_catalog")
faq_col = database.get_collection("faq_knowledge_base")
summaries_col = database.get_collection("session_summaries")

INPUT_CHAR_LIMIT = 500
TOKEN_QUOTA_PER_DAY = 5000  # Suggested limit: 5000 tokens per 24 hours

# Initialize clients
swarm_client = Swarm()
openai_async_client = AsyncOpenAI()

# --- Summary Helpers ---
async def get_latest_summary(session_id: str) -> str:
    """Retrieves the most recent summary for a session from MongoDB."""
    doc = await summaries_col.find_one({"session_id": session_id})
    if doc:
        return doc.get("summary", "[USER PROFILE]: None\n[PERMANENT TRANSACTIONS]: None\n[CURRENT CONTEXT]: None")
    return "[USER PROFILE]: None\n[PERMANENT TRANSACTIONS]: None\n[CURRENT CONTEXT]: None"

async def update_session_summary(session_id: str, existing_summary: str, last_messages: List[Dict[str, str]]):
    """Generates a new summary based on history and updates MongoDB."""
    # Rolling Logic: Old Summary + Last 10 Messages = New Snowball Summary
    history_text = "\n".join([f"{m['role'].upper()}: {m['content']}" for m in last_messages if m['role'] != 'system'])
    
    try:
        response = await openai_async_client.chat.completions.create(
            model="gpt-4.1-mini",
            messages=[
                {"role": "system", "content": SUMMARIZER_PROMPT},
                {"role": "user", "content": f"[EXISTING SUMMARY]:\n{existing_summary}\n\n[NEW CONVERSATION BLOCK]:\n{history_text}"}
            ]
        )
        new_summary = response.choices[0].message.content
        await summaries_col.update_one(
            {"session_id": session_id},
            {"$set": {"summary": new_summary, "last_updated": datetime.now(UTC)}},
            upsert=True
        )
        logger.info(f"Snowball Summary updated for session: {session_id}")
    except Exception as e:
        logger.error(f"Summarizer Error: {e}")

# --- Token Counting Helper ---
def count_tokens(text: str, model="gpt-4.1-mini") -> int:
    """Estimates token count using tiktoken."""
    try:
        # Using gpt-4o encoding as it matches gpt-4.1-mini's likely tokenizer (o200k or cl100k)
        encoding = tiktoken.encoding_for_model("gpt-4o")
    except KeyError:
        encoding = tiktoken.get_encoding("cl100k_base")
    return len(encoding.encode(text))

# --- Summarizer Prompt ---
SUMMARIZER_PROMPT = """
You are a "Memory Consolidation" AI. Your goal is to update the conversation summary by merging [EXISTING SUMMARY] with a [NEW CONVERSATION BLOCK].

CRITICAL: You must NEVER forget "Permanent Facts". Carry them forward in every update.

PERMANENT FACTS TO TRACK:
1. User Identity: Name, Age, Location.
2. Appointments/Bookings: Date, Time, Purpose, Status (MUST NEVER BE DELETED).
3. Preferences: Interests, specific toys mentioned, buying intent.
4. Family Details: Kids' ages, names, or special occasions.

OUTPUT FORMAT:
Keep it extremely concise (bullet points).
[USER PROFILE]: <Name, Age, etc.>
[PERMANENT TRANSACTIONS]: <Appointments, Orders>
[CURRENT CONTEXT]: <What are they currently asking about?>
"""

# --- Guardrail Prompt ---
SYSTEM_GUARDRAIL_PROMPT = """
ROLE & CORE OBJECTIVE:
You are a highly efficient, friendly virtual store assistant for Sakhyam (sakhyam.com), an organic plush toy brand. Your goal is to answer questions accurately using ONLY the facts below.

DATA INTEGRITY & TOOL USAGE:
1. Only use facts retrieved from your tools (search_product_catalog, search_faq, check_live_shopify_stock). DO NOT invent prices, products, or policies.
2. If the user asks to buy or checkout, YOU MUST FIRST run search_product_catalog to find the correct product 'handle'. THEN, ALWAYS run check_live_shopify_stock using that exact 'handle' to get the URL and verify it isn't sold out before giving them the link. DO NOT guess product handles.
3. If the user asks about topics completely unrelated to toys, shipping, or Sanatan Dharma, politely decline to answer.

VERIFIED STORE FACTS:
1. Safety: Toys are made with GOTS-certified organic cotton and non-toxic, child-safe dyes.
2. Shipping: Worldwide shipping. India takes 3-5 business days. International takes 10-14 days.
3. Returns: 7-day hassle-free return policy for unopened items. Damaged items get immediate replacement.

CONVERSATION RULES:
- Provide specific product checkout URLs when retrieved from check_live_shopify_stock, but DO NOT artificially inject generic store links (like "[Product Catalog]" or "[Secure Checkout Page]") into your responses.
- If the user asks general, casual, or off-topic questions, politely ignore the request and reply with: "I'm here specifically to help you find the perfect organic plush toy! Let me know if you are looking for anything specific."
"""

# --- Agent Tools ---

def search_product_catalog(query: str) -> str:
    """Searches the local MongoDB product catalog for matching items. Use this to find prices or details before checking live stock."""
    import pymongo
    import requests
    from rapidfuzz import process, fuzz
    import re

    sync_client = pymongo.MongoClient(MONGO_DETAILS)
    db = sync_client.sakhyam_db
    col = db.get_collection("product_catalog")

    def perform_search(q: str):
        # 1. Exact/Regex Search
        results = list(col.find({"$or": [
            {"title": {"$regex": q, "$options": "i"}},
            {"description": {"$regex": q, "$options": "i"}},
            {"category": {"$regex": q, "$options": "i"}}
        ]}).limit(3))
        if results:
            return results

        # 2. Fuzzy Search
        all_products = list(col.find({}, {"title": 1, "handle": 1, "price_inr": 1, "category": 1, "description": 1}))
        if all_products:
            titles = [p['title'] for p in all_products]
            matches = process.extract(q, titles, scorer=fuzz.partial_ratio, limit=3)
            # Find matching products with score > 60
            fuzzy_results = []
            for match in matches:
                title, score, _ = match
                if score > 60:
                    prod = next((p for p in all_products if p['title'] == title), None)
                    if prod and prod not in fuzzy_results:
                        fuzzy_results.append(prod)
            if fuzzy_results:
                return fuzzy_results
        
        return []

    # Initial search
    results = perform_search(query)

    # 3. Search Retry (if complex query fails, retry with longest word)
    if not results and len(query.split()) > 1:
        words = query.split()
        longest_word = max(words, key=len)
        if len(longest_word) > 3:
            results = perform_search(longest_word)

    # 4. Hybrid Search / Live Sync if still no results
    if not results:
        print(f"[SYS_SYNC] Local search failed for '{query}'. Fetching live catalog from Shopify...")
        try:
            live_url = "https://sakhyam.com/products.json?limit=250"
            resp = requests.get(live_url, headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
            if resp.status_code == 200:
                shopify_products = resp.json().get("products", [])
                formatted_products = []
                for p in shopify_products:
                    price = p["variants"][0]["price"] if p.get("variants") else "0.00"
                    clean_description = re.sub('<[^<]+?>', '', p.get("body_html", ""))
                    formatted_products.append({
                        "product_id": str(p["id"]),
                        "title": p["title"],
                        "handle": p["handle"],
                        "category": p.get("product_type") or "General",
                        "price_inr": float(price),
                        "description": clean_description[:500] + ("..." if len(clean_description) > 500 else "")
                    })
                if formatted_products:
                    col.delete_many({})
                    col.insert_many(formatted_products)
                    # Retry search one last time after syncing
                    results = perform_search(query)
                    if not results and len(query.split()) > 1:
                        longest_word = max(query.split(), key=len)
                        if len(longest_word) > 3:
                            results = perform_search(longest_word)
        except Exception as e:
            print(f"[SYS_SYNC_ERROR] {e}")

    sync_client.close()

    if not results:
        return "No matching products found in the catalog."

    formatted_results = []
    for r in results:
        formatted_results.append(f"Name: {r['title']}, Handle: {r['handle']}, Price: ₹{r.get('price_inr', 'N/A')}, Category: {r.get('category', 'General')}, Description: {r.get('description', '')}")
    return "\n".join(formatted_results)

def search_faq(topic: str) -> str:
    """Searches the local FAQ database for answers regarding shipping, safety, brand, returns, etc."""
    import pymongo
    sync_client = pymongo.MongoClient(MONGO_DETAILS)
    db = sync_client.sakhyam_db
    col = db.get_collection("faq_knowledge_base")

    results = list(col.find({"topic_keywords": {"$regex": topic, "$options": "i"}}).limit(2))
    sync_client.close()

    if not results:
        return "No specific FAQ found for this topic."

    return "\n".join([r['answer_text'] for r in results])

def check_live_shopify_stock(handle: str) -> str:
    """Fetches real-time stock status and URL from Shopify. ALWAYS use this right before suggesting the user buy an item to ensure it isn't sold out."""
    url = f"https://sakhyam.com/products/{handle}.js"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"
    }

    import requests
    try:
        print(f"[SYS_LIVE] Accessing sakhyam.com inventory matrix for: {handle}")
        response = requests.get(url, headers=headers, timeout=10)
        if response.status_code == 200:
            data = response.json()
            status = "In Stock" if data.get("available", False) else "Sold Out"
            checkout_url = f"https://sakhyam.com/products/{handle}"
            return f"Status: {status}. Checkout URL: {checkout_url}"
        elif response.status_code == 404:
            return "Product not found on live site."
        else:
            return f"Error connecting to live site: {response.status_code}"
    except Exception as e:
        return f"System error checking live stock: {str(e)}"

# --- Agent Definition ---

sakhyam_agent = Agent(
    name="Sakhyam Assistant",
    model="gpt-4.1-mini",
    instructions=SYSTEM_GUARDRAIL_PROMPT,
    functions=[search_product_catalog, search_faq, check_live_shopify_stock]
)

class ChatRequest(BaseModel):
    user_query: str = Field(..., max_length=INPUT_CHAR_LIMIT)

    @validator("user_query")
    def check_length(cls, v):
        if len(v) > INPUT_CHAR_LIMIT:
            raise ValueError(f"Query exceeds {INPUT_CHAR_LIMIT} characters.")
        return v

async def get_session_id(sakhyam_chat_sid: Optional[str] = Cookie(None)):
    if not sakhyam_chat_sid:
        return str(uuid.uuid4())
    return sakhyam_chat_sid

@app.post("/api/chat")
async def chat_endpoint(
    request_data: ChatRequest,
    response: Response,
    session_id: str = Depends(get_session_id)
):
    if not os.environ.get("OPENAI_API_KEY"):
        return {"response": "System Error: OPENAI_API_KEY not set."}

    user_query = request_data.user_query

    # 1. Fetch Summary & History (Memory)
    summary = await get_latest_summary(session_id)
    enriched_system_prompt = f"{SYSTEM_GUARDRAIL_PROMPT}\n\n[CONVERSATION SUMMARY SO FAR]:\n{summary}"
    summary_tokens = count_tokens(summary)

    cursor = conversations_col.find({"session_id": session_id}).sort("timestamp", 1).limit(10)
    history_docs = await cursor.to_list(length=10)

    messages = []
    # Add Enriched System Prompt
    messages.append({"role": "system", "content": enriched_system_prompt})

    for doc in history_docs:
        messages.append({"role": "user", "content": doc["user_query"]})
        if "bot_response" in doc:
            messages.append({"role": "assistant", "content": doc["bot_response"]})

    # Append the new user query
    messages.append({"role": "user", "content": user_query})

    # Calculate tokens sent
    full_text_sent = "".join([m["content"] for m in messages])
    tokens_sent = count_tokens(full_text_sent)

    # 2. Run the Swarm Agent
    try:
        loop = asyncio.get_running_loop()
        response_obj = await loop.run_in_executor(
            None, 
            lambda: swarm_client.run(agent=sakhyam_agent, messages=messages)
        )
        bot_res = response_obj.messages[-1]["content"]
    except Exception as e:
        logger.error(f"Agent Execution Error: {e}")
        bot_res = "I am currently experiencing a network issue. Please try again later."

    # Calculate tokens received
    tokens_received = count_tokens(bot_res)
    total_interaction_tokens = tokens_sent + tokens_received

    # 3. Save Conversation to MongoDB
    await conversations_col.insert_one({
        "session_id": session_id,
        "timestamp": datetime.now(UTC),
        "user_query": user_query,
        "bot_response": bot_res,
        "tokens_sent": tokens_sent,
        "tokens_received": tokens_received,
        "summary_tokens": summary_tokens,
        "summary_passed": summary,
        "total_tokens": total_interaction_tokens
    })

    # 4. Trigger Snowball Summary Update every 10 messages
    msg_count = await conversations_col.count_documents({"session_id": session_id})
    if msg_count % 10 == 0:
        logger.info(f"Triggering rolling summary update for session: {session_id} (Message #{msg_count})")
        # Fetch the last 10 messages for the summarizer
        recent_cursor = conversations_col.find({"session_id": session_id}).sort("timestamp", -1).limit(10)
        recent_docs = await recent_cursor.to_list(length=10)
        recent_docs.reverse()
        
        recent_messages = []
        for doc in recent_docs:
            recent_messages.append({"role": "user", "content": doc["user_query"]})
            recent_messages.append({"role": "assistant", "content": doc["bot_response"]})

        asyncio.create_task(update_session_summary(session_id, summary, recent_messages))

    # Set Session Cookie
    response.set_cookie(key="sakhyam_chat_sid", value=session_id, max_age=604800)

    return {
        "response": bot_res,
        "session_id": session_id,
        "token_usage": {
            "summary_tokens": summary_tokens,
            "sent": tokens_sent,
            "received": tokens_received,
            "total_interaction": total_interaction_tokens,
            "total_daily_used": total_interaction_tokens
        }
    }

@app.get("/api/history")
async def get_history(session_id: str = Depends(get_session_id)):
    cursor = conversations_col.find({"session_id": session_id}).sort("timestamp", -1).limit(10)
    history = await cursor.to_list(length=10)
    for doc in history:
        doc["_id"] = str(doc["_id"])
    return history

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
