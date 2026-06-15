import asyncio
import logging
import httpx
from motor.motor_asyncio import AsyncIOMotorClient

# Configure Logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

MONGO_DETAILS = "mongodb://localhost:27017"
SHOPIFY_PRODUCTS_URL = "https://sakhyam.com/products.json?limit=250"

# FAQs derived from user input
FAQS = [
    {
        "faq_id": "faq_brand",
        "category": "FAQ",
        "topic_keywords": ["about", "brand", "sakhyam", "what is"],
        "answer_text": "Sakhyam is the world's first kids' spiritual brand! We bring the rich cultural heritage and teachings of Sanatan Dharma to life through fun, interactive, and meaningful products like soft dolls, educational storybooks, activity books, and flashcards designed specifically for children.",
        "suggested_follow_up": "What age group are your products for?"
    },
    {
        "faq_id": "faq_safety",
        "category": "FAQ",
        "topic_keywords": ["safe", "safety", "toddler", "material", "washable", "toxic", "organic"],
        "answer_text": "Yes, absolutely! Our soft dolls (like the Makhanlal Krishna and Puri Dham sets) are crafted from premium, high-quality, safe, and washable materials. They are completely toxic-chemical free and eco-friendly, making them safe companions for daily play.",
        "suggested_follow_up": "How do I wash the soft dolls?"
    },
    {
        "faq_id": "faq_language",
        "category": "FAQ",
        "topic_keywords": ["hindi", "english", "bilingual", "language", "books"],
        "answer_text": "Many of our books feature bilingual or specific language options! For example, our 'Mini Tales: Ramayana for Toddlers' is a 2-in-1 book in both Hindi & English. We also have dedicated Hindi books like 'Bhagwan ka Sansar: Shri Jagannath'.",
        "suggested_follow_up": "Show me your storybook collection."
    },
    {
        "faq_id": "faq_combo",
        "category": "Pricing",
        "topic_keywords": ["combo", "discount", "deal", "offer", "sale"],
        "answer_text": "Yes, we do! We have a dedicated 'Combo Deals' collection where you can find bundled books, toys, and activity sets at discounted rates. We also run seasonal sales across the store.",
        "suggested_follow_up": "View current Combo Deals."
    },
    {
        "faq_id": "faq_payment",
        "category": "Buying",
        "topic_keywords": ["payment", "methods", "pay", "cod", "upi", "credit card"],
        "answer_text": "We accept a wide range of safe payment methods including all major Credit/Debit Cards, Net Banking, popular Mobile Wallets, UPI, and Cash on Delivery (COD).",
        "suggested_follow_up": "Is there an extra fee for Cash on Delivery?"
    },
    {
        "faq_id": "faq_modification",
        "category": "Buying",
        "topic_keywords": ["cancel", "change", "modify", "order"],
        "answer_text": "Order changes or cancellations are only possible *before* the order has been shipped. Please reach out to our customer support team immediately with your Order ID, and we will assist you if it hasn't left our warehouse.",
        "suggested_follow_up": "How do I check my order shipping status?"
    },
    {
        "faq_id": "faq_shipping",
        "category": "Inquiry",
        "topic_keywords": ["shipping", "delivery", "time", "international"],
        "answer_text": "Standard domestic delivery across India usually takes 3 to 7 business days depending on your location. For international shipping inquiries or bulk overseas corporate orders, please contact our support desk directly so we can share custom shipping quotes.",
        "suggested_follow_up": "Track my existing order."
    },
    {
        "faq_id": "faq_bulk",
        "category": "Inquiry",
        "topic_keywords": ["bulk", "return gift", "wholesale", "birthday"],
        "answer_text": "We would love to be part of your celebrations! We cater to bulk orders for birthdays, school events, and cultural festivals. Please share your required product quantities and event date with us so we can offer you specialized wholesale pricing.",
        "suggested_follow_up": "Connect me to a representative for bulk orders."
    },
    {
        "faq_id": "faq_categories",
        "category": "FAQ",
        "topic_keywords": ["categories", "besides toys", "other items", "books"],
        "answer_text": "Beyond our popular soft dolls, Sakhyam features an extensive range of items: Copy Colouring Books, Story Books, Toddler Board Books, Mandala Art, Fun Activity Books (Mazes/Puzzles), ABCD Divine Flash Cards, Character Face Masks (Ram Lila / Krishna Lila Sets), and custom home accessories like Acrylic Fridge Magnets.",
        "suggested_follow_up": "Show me the Activity Books."
    }
]

async def fetch_live_products():
    logger.info(f"Fetching live products from {SHOPIFY_PRODUCTS_URL}...")
    headers = {"User-Agent": "Mozilla/5.0"}
    async with httpx.AsyncClient(follow_redirects=True) as client:
        response = await client.get(SHOPIFY_PRODUCTS_URL, headers=headers)
        if response.status_code != 200:
            logger.error(f"Failed to fetch products: {response.status_code}")
            return []
        
        data = response.json()
        shopify_products = data.get("products", [])
        
        formatted_products = []
        for p in shopify_products:
            # Extract basic price from first variant
            price = p["variants"][0]["price"] if p.get("variants") else "0.00"
            
            # Simple HTML tag removal for description
            import re
            clean_description = re.sub('<[^<]+?>', '', p.get("body_html", ""))
            
            formatted_products.append({
                "product_id": str(p["id"]),
                "title": p["title"],
                "handle": p["handle"],
                "category": p.get("product_type") or "General",
                "price_inr": float(price),
                "description": clean_description[:500] + ("..." if len(clean_description) > 500 else "")
            })
        
        return formatted_products

async def sync_database():
    logger.info("Connecting to MongoDB...")
    client = AsyncIOMotorClient(MONGO_DETAILS)
    db = client.sakhyam_db
    
    products_col = db.get_collection("product_catalog")
    faqs_col = db.get_collection("faq_knowledge_base")
    
    # Fetch Live Data
    live_products = await fetch_live_products()
    if not live_products:
        logger.warning("No products fetched. Aborting database clear.")
        client.close()
        return

    logger.info("Clearing existing catalog and FAQ data...")
    await products_col.delete_many({})
    await faqs_col.delete_many({})
    
    logger.info(f"Inserting {len(live_products)} live products...")
    await products_col.insert_many(live_products)
    
    logger.info(f"Inserting {len(FAQS)} FAQs...")
    await faqs_col.insert_many(FAQS)
    
    logger.info("Database synchronization complete with LIVE data!")
    client.close()

if __name__ == "__main__":
    asyncio.run(sync_database())
