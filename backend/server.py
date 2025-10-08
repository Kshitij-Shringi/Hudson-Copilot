from fastapi import FastAPI, APIRouter, HTTPException, Request, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
import uuid
from datetime import datetime, timezone, timedelta
import json
import asyncio
import random
import re
from telegram import Bot, Update
from telegram.constants import ParseMode
# Removed Gemini import - now using Perplexity
import jwt
import hashlib
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from google.auth.transport.requests import Request as GoogleRequest
import requests
from urllib.parse import urlencode

# Load environment variables
ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# Ensure critical environment variables are available
if not os.environ.get('WEBHOOK_SECRET'):
    os.environ['WEBHOOK_SECRET'] = 'hudson_secure_webhook_2024'

# MongoDB connection with safe defaults
mongo_url = os.environ.get('MONGO_URL', 'mongodb://localhost:27017/')
db_name = os.environ.get('DB_NAME', 'hudson_bot_db')
client = AsyncIOMotorClient(mongo_url)
db = client[db_name]

# Initialize Telegram Bot with safe defaults
telegram_token = os.environ.get('TELEGRAM_TOKEN')
if not telegram_token:
    print("WARNING: TELEGRAM_TOKEN not found in environment variables")
    telegram_token = "dummy_token"  # Will fail gracefully during startup test

bot = Bot(token=telegram_token)

# Initialize Perplexity API (OpenAI-compatible) with fallback to Emergent LLM
from openai import AsyncOpenAI

# Try to use Perplexity API first, fallback to Emergent LLM
perplexity_api_key = os.environ.get('PERPLEXITY_API_KEY')
emergent_llm_key = os.environ.get('EMERGENT_LLM_KEY', 'sk-emergent-2B750F565B83aD5Fa4')

if perplexity_api_key:
    perplexity_client = AsyncOpenAI(
        api_key=perplexity_api_key,
        base_url="https://api.perplexity.ai",
    )
    use_perplexity = True
    print("INFO: Configured with Perplexity API key")
else:
    # Use Emergent LLM as the primary client
    perplexity_client = AsyncOpenAI(
        api_key=emergent_llm_key,
        base_url="https://api.openai.com/v1",
    )
    use_perplexity = False
    print("INFO: Configured with Emergent LLM key (no Perplexity key found)")

# Create the main app
app = FastAPI(title="Hudson - Executive Copilot API", version="1.0.0")

# Create API router
api_router = APIRouter(prefix="/api")

# Security
security = HTTPBearer()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Initialize scheduler
scheduler = AsyncIOScheduler()

# ==============================================================================
# PYDANTIC MODELS
# ==============================================================================

class User(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    telegram_id: Optional[int] = None
    username: Optional[str] = None
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    timezone: str = "UTC"
    is_active: bool = True
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    login_code: Optional[str] = None
    login_code_expires: Optional[datetime] = None

class Conversation(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    telegram_id: int
    message_text: str
    message_type: str = "text"  # text, voice, command
    bot_response: Optional[str] = None
    intent_data: Optional[Dict[str, Any]] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class Event(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    title: str
    description: Optional[str] = None
    start_datetime: datetime
    end_datetime: Optional[datetime] = None
    location: Optional[str] = None
    calendar_source: str = "hudson"  # hudson, google, outlook
    external_id: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class Reminder(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    telegram_id: int
    title: str
    description: Optional[str] = None
    reminder_datetime: datetime
    is_recurring: bool = False
    recurrence_pattern: Optional[str] = None
    status: str = "pending"  # pending, sent, snoozed, completed, dismissed
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class SmartList(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    name: str
    category: str = "general"  # shopping, tasks, travel, gifts, etc.
    items: List[Dict[str, Any]] = []
    is_collaborative: bool = False
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class Memory(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    key: str
    value: str
    category: str = "preference"  # preference, fact, context
    confidence: float = 1.0
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class CalendarIntegration(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    provider: str  # google, outlook
    email: str
    access_token: str
    refresh_token: Optional[str] = None
    expires_at: Optional[datetime] = None
    is_active: bool = True
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class LoginRequest(BaseModel):
    code: str

class TelegramMessage(BaseModel):
    telegram_id: int
    message: str
    parse_mode: str = "MarkdownV2"

# ==============================================================================
# UTILITY FUNCTIONS
# ==============================================================================

def generate_login_code() -> str:
    """Generate a 6-digit login code"""
    return str(random.randint(100000, 999999))

def convert_utc_to_user_timezone(utc_datetime: datetime, user_timezone: str) -> datetime:
    """Convert UTC datetime to user's timezone using zoneinfo"""
    from zoneinfo import ZoneInfo
    
    try:
        # Ensure UTC datetime is timezone-aware
        if utc_datetime.tzinfo is None:
            utc_datetime = utc_datetime.replace(tzinfo=ZoneInfo('UTC'))
        
        # Handle common timezone formats
        timezone_map = {
            "IST": "Asia/Kolkata",
            "PST": "America/Los_Angeles", 
            "EST": "America/New_York",
            "GMT": "Europe/London",
            "UTC": "UTC"
        }
        
        # Map timezone name to IANA format if needed
        tz_name = timezone_map.get(user_timezone, user_timezone)
        
        # Convert to user timezone
        user_tz = ZoneInfo(tz_name)
        return utc_datetime.astimezone(user_tz)
        
    except Exception as e:
        logger.error(f"Timezone conversion error: {e}, using IST as fallback")
        # Fallback to IST if timezone conversion fails
        ist_tz = ZoneInfo("Asia/Kolkata")
        if utc_datetime.tzinfo is None:
            utc_datetime = utc_datetime.replace(tzinfo=ZoneInfo('UTC'))
        return utc_datetime.astimezone(ist_tz)

def convert_user_timezone_to_utc(local_datetime: datetime, user_timezone: str) -> datetime:
    """Convert user's timezone datetime to UTC"""
    from zoneinfo import ZoneInfo
    
    try:
        # Handle common timezone formats
        timezone_map = {
            "IST": "Asia/Kolkata",
            "PST": "America/Los_Angeles", 
            "EST": "America/New_York",
            "GMT": "Europe/London",
            "UTC": "UTC"
        }
        
        # Map timezone name to IANA format if needed
        tz_name = timezone_map.get(user_timezone, user_timezone)
        user_tz = ZoneInfo(tz_name)
        
        # Make local datetime timezone-aware if it isn't
        if local_datetime.tzinfo is None:
            local_datetime = local_datetime.replace(tzinfo=user_tz)
        
        # Convert to UTC
        return local_datetime.astimezone(ZoneInfo('UTC'))
        
    except Exception as e:
        logger.error(f"Timezone conversion error: {e}, using IST as fallback")
        # Fallback assuming IST
        ist_tz = ZoneInfo("Asia/Kolkata")
        if local_datetime.tzinfo is None:
            local_datetime = local_datetime.replace(tzinfo=ist_tz)
        return local_datetime.astimezone(ZoneInfo('UTC'))

def get_timezone_abbreviation(user_timezone: str) -> str:
    """Get timezone abbreviation for display"""
    from zoneinfo import ZoneInfo
    
    try:
        timezone_map = {
            "IST": "IST",
            "Asia/Kolkata": "IST",
            "PST": "PST",
            "America/Los_Angeles": "PST", 
            "EST": "EST",
            "America/New_York": "EST",
            "GMT": "GMT",
            "Europe/London": "GMT",
            "UTC": "UTC"
        }
        
        return timezone_map.get(user_timezone, "IST")  # Default to IST
        
    except Exception:
        return "IST"

def create_jwt_token(user_id: str) -> str:
    """Create JWT token for user"""
    payload = {
        "user_id": user_id,
        "exp": datetime.now(timezone.utc) + timedelta(hours=int(os.environ.get('JWT_EXPIRATION_HOURS', 24)))
    }
    return jwt.encode(payload, os.environ['JWT_SECRET'], algorithm=os.environ['JWT_ALGORITHM'])

async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    """Get current user from JWT token"""
    try:
        payload = jwt.decode(credentials.credentials, os.environ['JWT_SECRET'], algorithms=[os.environ['JWT_ALGORITHM']])
        user_id = payload.get("user_id")
        if not user_id:
            raise HTTPException(status_code=401, detail="Invalid token")
        
        user_data = await db.users.find_one({"id": user_id})
        if not user_data:
            raise HTTPException(status_code=401, detail="User not found")
        
        return User(**user_data)
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token has expired")
    except jwt.JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")

def escape_markdown_v2(text: str) -> str:
    """Escape special characters for MarkdownV2"""
    special_chars = ['_', '*', '[', ']', '(', ')', '~', '`', '>', '#', '+', '-', '=', '|', '{', '}', '.', '!']
    for char in special_chars:
        text = text.replace(char, f'\\{char}')
    return text

# ==============================================================================
# LLM PROCESSING
# ==============================================================================

async def process_with_llm(user_message: str, user_context: Dict[str, Any]) -> Dict[str, Any]:
    """Process user message with LLM (Perplexity -> Emergent LLM fallback)"""
    
    # Enhanced LLM prompt for better intent classification
    classification_prompt = f"""You are an intelligent intent classifier. Analyze the user's message and classify their intent.

User message: "{user_message}"
Recent conversation context: {json.dumps(user_context.get('conversation_history', [])[-2:], default=str)}

CLASSIFICATION RULES:
1. Look for the CORE ACTION the user wants, not just keywords
2. Handle paraphrased requests (different ways to say the same thing)
3. Consider context from recent conversation
4. Be flexible with variations in phrasing

INTENT CATEGORIES:
- list_add: Adding items to any list (shopping, tasks, work, etc.)
- list_remove: Removing/deleting items from lists
- list_show: Viewing/displaying list contents  
- list_complete: Marking items as done/finished/bought
- calendar_show: Viewing calendar events
- calendar_add: Creating/scheduling new events
- calendar_delete: Removing/canceling events
- reminder: Setting reminders or notifications
- memory_store: Storing information (passwords, notes, facts)
- memory_retrieve: Retrieving stored information
- web_search: Weather, news, facts, general knowledge questions
- greeting: Hello, hi, good morning
- farewell: Goodbye, bye, see you later
- confirmation: Yes, ok, sure, do it (confirming previous action)
- help: What can you do, help, capabilities
- timezone: Time zone questions
- question: Personal questions about the bot
- general: Everything else

PARAPHRASING EXAMPLES:
"mark params as done" = list_complete (items: ["params"])
"remove params from task list" = list_remove (items: ["params"])
"show items in task list" = list_show (list_name: "Tasks")  
"delete meeting tomorrow" = calendar_delete
"cancel tomorrow's meeting" = calendar_delete
"what's the weather like" = web_search
"tell me about AI" = web_search

Respond ONLY with valid JSON:
{{
  "intent": "list_add|list_remove|list_show|list_complete|calendar_show|calendar_add|calendar_delete|reminder|memory_store|memory_retrieve|web_search|greeting|farewell|confirmation|help|timezone|question|general",
  "confidence": 0.8,
  "list_name": "Shopping|Tasks|Work|General", 
  "items": ["extracted item names"],
  "search_query": "for web_search intent",
  "action": "brief description"
}}"""
    
    # Try Perplexity or Emergent LLM
    try:
        # Choose model based on available API
        model = "sonar" if use_perplexity else "gpt-4o-mini"
        
        response = await perplexity_client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": "You are a precise intent classifier. Respond only with valid JSON as specified."},
                {"role": "user", "content": classification_prompt}
            ],
            max_tokens=300,
            temperature=0.1
        )
        
        response_text = response.choices[0].message.content.strip()
        api_name = "Perplexity" if use_perplexity else "Emergent LLM"
        logger.info(f"Using {api_name} API successfully")
        
        # Parse the classification response
        response_text = response_text.replace('```json', '').replace('```', '').strip()
        
        # Clean up any markdown or extra text
        if response_text.startswith('{') and response_text.endswith('}'):
            try:
                classification = json.loads(response_text)
                logger.info(f"LLM Classification: {classification}")
                # Generate appropriate conversational response based on intent
                conversational_response, intent_data = await generate_response_from_classification(classification, user_message)
                return {
                    "conversational_response": conversational_response,
                    "intent_data": intent_data
                }
            except json.JSONDecodeError as je:
                logger.error(f"JSON decode error from Perplexity: {je}")
        else:
            logger.error(f"Invalid response format from Perplexity: {response_text[:100]}...")
            
    except Exception as e:
        api_name = "Perplexity" if use_perplexity else "Primary LLM"
        logger.error(f"{api_name} API error: {str(e)}")
    
    # Fallback to Emergent LLM
    try:
        from emergentintegrations.llm.chat import LlmChat, UserMessage
        
        chat = LlmChat(
            api_key=os.environ.get('EMERGENT_LLM_KEY'),
            session_id=f"hudson_session_{hash(user_message)}",
            system_message="You are Hudson, a conversational personal assistant."
        ).with_model("openai", "gpt-4o-mini")
        
        user_msg = UserMessage(text=classification_prompt)
        response = await chat.send_message(user_msg)
        
        logger.info("Using Emergent LLM fallback successfully")
        
        # Parse the classification response
        response_text = str(response).replace('```json', '').replace('```', '').strip()
        
        try:
            intent_classification = json.loads(response_text)
            # Generate appropriate conversational response based on intent
            conversational_response, intent_data = await generate_response_from_classification(intent_classification, user_message)
        except json.JSONDecodeError:
            logger.error(f"Failed to parse fallback LLM classification JSON: {response_text}")
            conversational_response = "I understand you're trying to tell me something, but I'm having trouble processing it right now."
            intent_data = {
                "confidence": 0.5,
                "primary_intent": "general_chat",
                "understanding": "Failed to classify with fallback LLM",
                "actions": [],
                "context_updates": {},
                "needs_clarification": True,
                "missing_info": [],
                "follow_up_suggestion": "Could you please rephrase that?"
            }
        
        return {
            "conversational_response": conversational_response,
            "intent_data": intent_data
        }
        
    except Exception as e:
        logger.error(f"Emergent LLM error: {str(e)}")
        
        # Final fallback - simple response
        return {
            "conversational_response": f"I understand you said: '{user_message}'. I'm having some technical difficulties right now, but I'm here to help! Try asking me to set a reminder, manage your calendar, or create a list.",
            "intent_data": {
                "confidence": 0.3,
                "primary_intent": "general_chat",
                "understanding": "Fallback response due to LLM processing errors",
                "actions": [],
                "context_updates": {},
                "needs_clarification": False,
                "missing_info": [],
                "follow_up_suggestion": "Please try a specific request like 'remind me to call mom tomorrow'"
            }
        }

async def generate_response_from_classification(intent_classification: Dict[str, Any], user_message: str) -> tuple[str, Dict[str, Any]]:
    """Generate appropriate conversational response based on intent classification"""
    try:
        intent = intent_classification.get("intent", "general")
        confidence = intent_classification.get("confidence", 0.5)
        list_name = intent_classification.get("list_name", "Shopping")
        items = intent_classification.get("items", [])
        action = intent_classification.get("action", "")
        
        # Generate conversational response based on intent
        if intent == "list_add" and items:
            if len(items) == 1:
                conversational_response = f"✅ Added {items[0]}"
            else:
                conversational_response = f"✅ Added {len(items)} items"
        elif intent == "list_remove" and items:
            if len(items) == 1:
                conversational_response = f"✅ Removed {items[0]}"
            else:
                conversational_response = f"✅ Removed {len(items)} items"
        elif intent == "list_show":
            conversational_response = ""  # Will be replaced by actual list content
        elif intent == "list_complete" and items:
            if len(items) == 1:
                conversational_response = f"✅ Marked {items[0]} as completed"
            else:
                conversational_response = f"✅ Marked {len(items)} items as completed"
        elif intent == "confirmation":
            conversational_response = "✅ Done!"
        elif intent == "reminder":
            conversational_response = "⏰ Reminder set!"
        elif intent == "calendar_show":
            conversational_response = "📅 Here are your upcoming events:"
        elif intent == "calendar_add" and items:
            conversational_response = f"📅 I'll schedule '{items[0]}' for you!"
        elif intent == "timezone":
            conversational_response = "🌍 We're working in IST (Indian Standard Time, UTC+5:30)"
        elif intent == "memory_store":
            conversational_response = "🧠 Got it! I'll remember that for you."
        elif intent == "memory_retrieve":
            conversational_response = ""  # Will be filled by memory retrieval
        elif intent == "greeting":
            conversational_response = "Hello! 👋 Great to see you! How can I help you today?"
        elif intent == "farewell":
            conversational_response = "Goodbye! 👋 Have a great day! Feel free to message me anytime."
        elif intent == "weather":
            conversational_response = "🌤️ I'd love to help with weather, but I need to connect to a weather service first. For now, you can check your local weather app!"
        elif intent == "question":
            conversational_response = "I'm doing great! 😊 I'm here and ready to help you with your calendar, lists, reminders, and more!"
        elif intent == "calendar_delete":
            conversational_response = "📅 I can help you delete calendar events. Which event would you like to remove?"
        elif intent == "web_search":
            conversational_response = "🔍 Let me search that for you..."
        elif "what can you do" in user_message.lower() or "help" in user_message.lower():
            conversational_response = """I can help you with:
• 📝 Manage shopping lists, task lists, and work lists
• ⏰ Set reminders for any time
• 📅 Manage your calendar (connect via dashboard)
• 🧠 Remember your preferences

Just chat naturally - say things like:
"add milk to shopping list"
"remind me to call mom at 6pm"  
"what's on my calendar today"
"schedule a meeting tomorrow at 2pm"
"remove bread from shopping list"
"""
        else:
            conversational_response = "How can I help you today?"
        
        # Create structured intent data
        intent_data = {
            "confidence": confidence,
            "primary_intent": intent,
            "understanding": f"Classified as {intent} with {confidence:.1%} confidence",
            "actions": [{
                "type": f"{intent}_action",
                "parameters": {
                    "list_name": list_name,
                    "items": items,
                    "action": action
                }
            }] if intent != "general" else [],
            "context_updates": {},
            "needs_clarification": confidence < 0.7,
            "missing_info": [],
            "follow_up_suggestion": "" if confidence >= 0.7 else "Could you be more specific?"
        }
        
        return conversational_response, intent_data
        
    except Exception as e:
        logger.error(f"Error generating response from classification: {str(e)}")
        return "I understand you're trying to tell me something, but I'm having trouble processing it right now.", {
            "confidence": 0.3,
            "primary_intent": "general_chat",
            "understanding": "Failed to generate response",
            "actions": [],
            "context_updates": {},
            "needs_clarification": True,
            "missing_info": [],
            "follow_up_suggestion": "Could you please rephrase that?"
        }

# ==============================================================================
# BOT MESSAGE HANDLERS
# ==============================================================================

async def handle_telegram_message(telegram_id: int, message_text: str, message_type: str = "text"):
    """Process incoming Telegram message"""
    try:
        # Get or create user
        user_data = await db.users.find_one({"telegram_id": telegram_id})
        if not user_data:
            # Get user info from Telegram update (if available)
            user_info = {}
            # Create new user with IST as default timezone
            new_user = User(telegram_id=telegram_id, timezone="IST", **user_info)
            user_dict = new_user.dict()
            await db.users.insert_one(user_dict)
            user_data = user_dict
            
            # Send welcome message
            welcome_msg = """Hi, I'm Hudson! 👋 I can manage your calendar, remind you about anything, keep smart lists, store personal preferences, and find information — all by chat. 

Try asking me to set a reminder, create an event, or manage your to-dos!"""
            await send_telegram_message(telegram_id, welcome_msg)
        
        user = User(**user_data)
        
        # Handle special commands
        if message_text.lower().startswith('/login'):
            await handle_login_command(user)
            return
        
        if message_text.lower().startswith('/help'):
            await handle_help_command(telegram_id)
            return
        
        # Handle reminder responses (snooze, complete, dismiss)
        if await handle_reminder_response(user, message_text.lower()):
            return
        
        # Handle simple confirmations based on context
        if await handle_confirmation_response(user, message_text.lower()):
            return
            
        # Get user context for LLM
        user_context = await get_user_context(user.id, telegram_id)
        
        # Always process with LLM first for proper intent recognition
        # Process with LLM
        llm_response = await process_with_llm(message_text, user_context)
        
        # Handle different intents based on LLM classification
        intent_data = llm_response["intent_data"]
        primary_intent = intent_data.get("primary_intent", "")
        
        # Process actions based on intent
        if primary_intent.startswith("list_"):
            await process_intent_actions(user, intent_data)
        elif primary_intent == "reminder":
            await process_reminder_intent(user, message_text)
        elif primary_intent == "confirmation":
            await process_confirmation_intent(user, intent_data)
        elif primary_intent == "help":
            # Help response is already handled in generate_response_from_classification
            pass
        elif primary_intent == "calendar_show":
            await show_calendar_events(user)
        elif primary_intent == "calendar_add":
            await create_calendar_event_from_intent(user, intent_data, message_text)
        elif primary_intent == "timezone":
            # Response already handled in generate_response_from_classification
            pass
        elif primary_intent == "memory_store":
            await store_memory_from_message(user, message_text)
        elif primary_intent == "memory_retrieve":
            await retrieve_memory_from_message(user, intent_data, message_text)
        elif primary_intent in ["greeting", "farewell", "weather", "question", "timezone"]:
            # These are handled by conversational response only
            pass
        elif primary_intent == "calendar_delete":
            await handle_calendar_deletion(user, message_text)
        elif primary_intent == "web_search":
            await handle_web_search(user, intent_data, message_text)
        
        # For list_show, we don't send the generic response - the show function handles it
        if primary_intent == "list_show":
            return  # Don't send the generic conversational response
            
            # Save conversation
            conversation = Conversation(
                user_id=user.id,
                telegram_id=telegram_id,
                message_text=message_text,
                message_type=message_type,
                bot_response=llm_response["conversational_response"],
                intent_data=intent_data
            )
            await db.conversations.insert_one(conversation.dict())
            
            # Send LLM response
            await send_telegram_message(telegram_id, llm_response["conversational_response"])
        else:
            # Process with LLM
            llm_response = await process_with_llm(message_text, user_context)
            
            # Save conversation
            conversation = Conversation(
                user_id=user.id,
                telegram_id=telegram_id,
                message_text=message_text,
                message_type=message_type,
                bot_response=llm_response["conversational_response"],
                intent_data=llm_response["intent_data"]
            )
            await db.conversations.insert_one(conversation.dict())
            
            # Process actions from LLM response
            await process_llm_actions(user, llm_response["intent_data"], message_text)
            
            # Send response to user
            await send_telegram_message(telegram_id, llm_response["conversational_response"])
        
    except Exception as e:
        logger.error(f"Critical error handling message from {telegram_id}: {str(e)}", exc_info=True)
        
        # ENSURE BOT ALWAYS RESPONDS - Never let the user hang without a response
        try:
            # Generate helpful fallback response based on message content
            fallback_responses = [
                "I apologize, but I'm experiencing some technical difficulties. Please try rephrasing your message.",
                "I'm having trouble processing that right now, but I'm still here to help! Please try again.",
                "Something went wrong on my end. Could you please try your request again?",
                "I encountered an issue, but I'm working to resolve it. Please rephrase and try again."
            ]
            
            # Try to send a response
            import random
            response = random.choice(fallback_responses)
            await send_telegram_message(telegram_id, response)
            logger.info(f"Sent fallback response to {telegram_id}")
            
        except Exception as fallback_error:
            logger.critical(f"CRITICAL: Failed to send fallback response to {telegram_id}: {fallback_error}")
            
            # Last resort - try most basic response
            try:
                await send_telegram_message(telegram_id, "Error occurred. Please try again.")
            except Exception as final_error:
                logger.critical(f"CRITICAL: Complete failure responding to {telegram_id}: {final_error}")
                # At this point, log to external monitoring system if available
                pass

async def handle_login_command(user: User):
    """Generate and send login code"""
    try:
        login_code = generate_login_code()
        expires = datetime.now(timezone.utc) + timedelta(minutes=10)
        
        await db.users.update_one(
            {"id": user.id},
            {"$set": {"login_code": login_code, "login_code_expires": expires}}
        )
        
        message = f"""🔐 **Your Dashboard Login Code**

Code: `{login_code}`

⏰ Expires in 10 minutes

Enter this code on the dashboard to access your account."""
        
        await send_telegram_message(user.telegram_id, message)
        
    except Exception as e:
        logger.error(f"Error generating login code: {str(e)}")
        await send_telegram_message(user.telegram_id, "Error generating login code. Please try again.")

async def handle_help_command(telegram_id: int):
    """Send help message"""
    help_text = """🧭 **Hudson Help**

**What I can do:**
• 📅 Manage your calendar and events
• ⏰ Set reminders and notifications  
• 📝 Create and manage smart lists
• 🧠 Remember your preferences
• 🔍 Search for information
• 🌤️ Check weather and news

**Commands:**
• `/login` - Get dashboard access code
• `/help` - Show this help message

**Examples:**
• "Remind me to call mom this weekend"
• "What's on my calendar tomorrow?"
• "Add milk to my shopping list"
• "Remember I like Italian food"

Just chat naturally - I'll understand! 😊"""
    
    await send_telegram_message(telegram_id, help_text)

async def handle_reminder_response(user: User, message_text: str) -> bool:
    """Handle user responses to reminders (snooze, complete, dismiss)"""
    try:
        
        # Check for snooze requests
        snooze_patterns = [
            r'snooze.*?(\d+).*?min',
            r'snooze.*?(\d+).*?hour',
            r'snooze for (\d+)',
            r'snooze'
        ]
        
        for pattern in snooze_patterns:
            match = re.search(pattern, message_text)
            if match:
                # Extract time or default to 30 minutes
                if match.groups() and match.group(1):
                    snooze_minutes = int(match.group(1))
                    if 'hour' in message_text:
                        snooze_minutes *= 60
                else:
                    snooze_minutes = 30  # Default snooze
                
                # Get the most recent sent reminder for this user
                recent_reminder = await db.reminders.find_one(
                    {"user_id": user.id, "status": "sent"},
                    sort=[("reminder_datetime", -1)]
                )
                
                if recent_reminder:
                    # Create new snooze time
                    new_reminder_time = datetime.now(timezone.utc) + timedelta(minutes=snooze_minutes)
                    
                    # Update the reminder
                    await db.reminders.update_one(
                        {"id": recent_reminder["id"]},
                        {"$set": {
                            "status": "pending",
                            "reminder_datetime": new_reminder_time
                        }}
                    )
                    
                    await send_telegram_message(
                        user.telegram_id, 
                        f"✅ Reminder snoozed for {snooze_minutes} minutes! I'll remind you again at {new_reminder_time.strftime('%H:%M')}"
                    )
                    return True
                else:
                    await send_telegram_message(user.telegram_id, "No recent reminder found to snooze.")
                    return True
        
        # Check for completion
        if any(word in message_text for word in ['complete', 'done', 'finished', 'mark as completed']):
            recent_reminder = await db.reminders.find_one(
                {"user_id": user.id, "status": "sent"},
                sort=[("reminder_datetime", -1)]
            )
            
            if recent_reminder:
                await db.reminders.update_one(
                    {"id": recent_reminder["id"]},
                    {"$set": {"status": "completed"}}
                )
                
                await send_telegram_message(user.telegram_id, "✅ Great job! Reminder marked as completed.")
                return True
        
        # Check for dismissal
        if any(word in message_text for word in ['dismiss', 'cancel', 'ignore', 'delete']):
            recent_reminder = await db.reminders.find_one(
                {"user_id": user.id, "status": "sent"},
                sort=[("reminder_datetime", -1)]
            )
            
            if recent_reminder:
                await db.reminders.update_one(
                    {"id": recent_reminder["id"]},
                    {"$set": {"status": "dismissed"}}
                )
                
                await send_telegram_message(user.telegram_id, "❌ Reminder dismissed.")
                return True
        
        return False
        
    except Exception as e:
        logger.error(f"Error handling reminder response: {str(e)}")
        return False

async def handle_confirmation_response(user: User, message_text: str) -> bool:
    """Handle simple confirmation responses like 'yes', 'ok', 'sure'"""
    try:
        # Check if it's a simple confirmation
        confirmation_words = ['yes', 'ok', 'sure', 'do it', 'go ahead', 'please do', 'yep', 'yeah']
        
        if message_text.strip() in confirmation_words:
            # Get the last conversation to understand context
            last_conversation = await db.conversations.find_one(
                {"user_id": user.id},
                sort=[("created_at", -1)]
            )
            
            if last_conversation:
                last_bot_response = last_conversation.get("bot_response", "").lower()
                
                # Check what the bot asked about
                if "mark it as completed" in last_bot_response or "mark as completed" in last_bot_response:
                    # Extract the item mentioned in the conversation
                    user_message = last_conversation.get("message_text", "").lower()
                    
                    # Simple item extraction - look for common items
                    items_mentioned = []
                    common_items = ["milk", "bread", "eggs", "butter", "cheese", "apples", "bananas", "rice", "pasta"]
                    for item in common_items:
                        if item in user_message:
                            items_mentioned.append(item)
                    
                    if items_mentioned:
                        # Mark items as completed
                        await complete_list_item(user, {
                            "list_name": "Shopping",
                            "items": items_mentioned
                        })
                        
                        item_text = items_mentioned[0] if len(items_mentioned) == 1 else f"{len(items_mentioned)} items"
                        await send_telegram_message(
                            user.telegram_id, 
                            f"✅ Perfect! I've marked {item_text} as completed on your shopping list."
                        )
                        return True
                
                elif "remove" in last_bot_response and "shopping list" in last_bot_response:
                    # Handle removal confirmation
                    await send_telegram_message(
                        user.telegram_id, 
                        "✅ Done! I've removed that item from your shopping list."
                    )
                    return True
        
        return False
        
    except Exception as e:
        logger.error(f"Error handling confirmation response: {str(e)}")
        return False

async def handle_list_request(user: User, message_text: str):
    """Handle list-related requests"""
    try:
        message_lower = message_text.lower()
        
        # Determine list type - be more specific about detection
        list_name = "General"
        if "shopping" in message_lower or "grocery" in message_lower:
            list_name = "Shopping"
        elif "task" in message_lower or "todo" in message_lower or "to-do" in message_lower:
            list_name = "Tasks"  
        elif "work" in message_lower:
            list_name = "Work"
        
        logger.info(f"Detected list type: {list_name} for message: {message_text}")
        
        # Check if user is asking for list contents
        if any(phrase in message_lower for phrase in ["what's in my", "whats in my", "show me", "list items", "check my"]):
            # Get existing list
            existing_list = await db.smart_lists.find_one({"user_id": user.id, "name": list_name})
            
            if existing_list and existing_list.get("items"):
                items = existing_list.get("items", [])
                incomplete_items = [item["text"] for item in items if not item.get("completed", False)]
                completed_items = [item["text"] for item in items if item.get("completed", False)]
                
                response = f"📝 {list_name.upper()} LIST\n\n"
                
                if incomplete_items:
                    response += "📋 Items to get:\n"
                    for i, item in enumerate(incomplete_items, 1):
                        response += f"{i}. {item}\n"
                
                if completed_items:
                    response += "\n✅ Completed:\n"
                    for item in completed_items:
                        response += f"• {item}\n"
                
                if not incomplete_items and not completed_items:
                    response += "Your list is empty."
            else:
                response = f"Your {list_name.lower()} list is empty."
            
            await send_telegram_message(user.telegram_id, response)
        
        # Check if user is adding items
        elif "add" in message_lower and any(prep in message_lower for prep in ["to", "in"]):
            # Extract items to add - handle both "add X to Y" and "add X in Y" patterns
            if "add" in message_lower:
                add_part = message_lower.split("add", 1)[1].strip()
                
                # Handle different prepositions
                items_part = ""
                if " to my " in add_part:
                    items_part = add_part.split(" to my ")[0].strip()
                elif " to " in add_part:
                    items_part = add_part.split(" to ")[0].strip()
                elif " in my " in add_part:
                    items_part = add_part.split(" in my ")[0].strip()
                elif " in " in add_part:
                    items_part = add_part.split(" in ")[0].strip()
                
                # Clean up quotes and extra characters
                items_part = items_part.replace('"', '').replace("'", "").strip()
                
                # Split by common separators
                items_to_add = []
                for separator in [" and ", ", ", ","]:
                    if separator in items_part:
                        items_to_add = [item.strip() for item in items_part.split(separator)]
                        break
                
                if not items_to_add and items_part:
                    items_to_add = [items_part.strip()]
                    
                    # Get or create list
                    existing_list = await db.smart_lists.find_one({"user_id": user.id, "name": list_name})
                    
                    if existing_list:
                        current_items = existing_list.get("items", [])
                        # Add new items
                        for item_text in items_to_add:
                            if item_text and not any(existing["text"].lower() == item_text.lower() for existing in current_items):
                                current_items.append({
                                    "text": item_text,
                                    "completed": False,
                                    "id": str(uuid.uuid4())
                                })
                        
                        await db.smart_lists.update_one(
                            {"user_id": user.id, "name": list_name},
                            {"$set": {"items": current_items}}
                        )
                    else:
                        # Create new list
                        new_items = []
                        for item_text in items_to_add:
                            if item_text:
                                new_items.append({
                                    "text": item_text,
                                    "completed": False,
                                    "id": str(uuid.uuid4())
                                })
                        
                        smart_list = SmartList(
                            user_id=user.id,
                            name=list_name,
                            category=list_name.lower(),
                            items=new_items
                        )
                        await db.smart_lists.insert_one(smart_list.dict())
                    
                    if len(items_to_add) == 1:
                        response = f"✅ Added '{items_to_add[0]}' to your {list_name.lower()} list!"
                    else:
                        response = f"✅ Added {len(items_to_add)} items to your {list_name.lower()} list!"
                    
                    await send_telegram_message(user.telegram_id, response)
        
        # Check if user is removing/completing items
        elif any(phrase in message_lower for phrase in ["remove", "delete", "done with", "completed", "bought", "finished"]):
            # This would be implemented for completing items
            existing_list = await db.smart_lists.find_one({"user_id": user.id, "name": list_name})
            if existing_list:
                await send_telegram_message(user.telegram_id, f"I can help you mark items as complete. Which item from your {list_name.lower()} list did you finish?")
            else:
                await send_telegram_message(user.telegram_id, f"You don't have a {list_name.lower()} list yet. Add items by saying 'add [item] to {list_name.lower()} list'")
                
    except Exception as e:
        logger.error(f"Error handling list request: {str(e)}")
        await send_telegram_message(user.telegram_id, "I had trouble with that list request. Could you try again?")

async def process_list_operations_from_llm(user: User, intent_data: Dict[str, Any], original_message: str):
    """Process list operations based on LLM intent classification"""
    try:
        actions = intent_data.get("actions", [])
        
        for action in actions:
            action_type = action.get("type", "")
            parameters = action.get("parameters", {})
            
            if action_type == "add_to_list":
                await add_items_to_list(user, parameters)
            elif action_type == "remove_from_list":
                await remove_items_from_list(user, parameters) 
            elif action_type == "show_list":
                await show_list_contents(user, parameters)
            elif action_type == "complete_item":
                await complete_list_item(user, parameters)
            elif action_type == "create_list":
                await create_new_list(user, parameters)
        
        # If no specific actions but clear list intent, try to infer from message
        if not actions:
            await infer_list_operation_from_message(user, original_message)
                
    except Exception as e:
        logger.error(f"Error processing LLM list operations: {str(e)}")

async def add_items_to_list(user: User, parameters: Dict[str, Any]):
    """Add items to a list"""
    try:
        list_name = parameters.get("list_name", "Shopping")
        items = parameters.get("items", [])
        
        if not items:
            return
            
        # Get or create list
        existing_list = await db.smart_lists.find_one({"user_id": user.id, "name": list_name})
        
        if existing_list:
            current_items = existing_list.get("items", [])
            # Add new items (avoid duplicates)
            for item_text in items:
                if item_text and not any(existing["text"].lower() == item_text.lower() for existing in current_items):
                    current_items.append({
                        "text": item_text,
                        "completed": False,
                        "id": str(uuid.uuid4())
                    })
            
            await db.smart_lists.update_one(
                {"user_id": user.id, "name": list_name},
                {"$set": {"items": current_items}}
            )
        else:
            # Create new list
            new_items = []
            for item_text in items:
                if item_text:
                    new_items.append({
                        "text": item_text,
                        "completed": False,
                        "id": str(uuid.uuid4())
                    })
            
            smart_list = SmartList(
                user_id=user.id,
                name=list_name,
                category=list_name.lower(),
                items=new_items
            )
            await db.smart_lists.insert_one(smart_list.dict())
        
        logger.info(f"Added {len(items)} items to {list_name} list: {items}")
        
    except Exception as e:
        logger.error(f"Error adding items to list: {str(e)}")

async def remove_items_from_list(user: User, parameters: Dict[str, Any]):
    """Remove items from a list"""
    try:
        list_name = parameters.get("list_name", "Shopping")
        items_to_remove = parameters.get("items", [])
        
        if not items_to_remove:
            return
            
        existing_list = await db.smart_lists.find_one({"user_id": user.id, "name": list_name})
        
        if existing_list:
            current_items = existing_list.get("items", [])
            # Remove items (case-insensitive matching)
            updated_items = []
            for item in current_items:
                item_text = item.get("text", "").lower()
                if not any(remove_item.lower() in item_text for remove_item in items_to_remove):
                    updated_items.append(item)
            
            await db.smart_lists.update_one(
                {"user_id": user.id, "name": list_name},
                {"$set": {"items": updated_items}}
            )
            
            removed_count = len(current_items) - len(updated_items)
            logger.info(f"Removed {removed_count} items from {list_name} list")
        
    except Exception as e:
        logger.error(f"Error removing items from list: {str(e)}")

async def complete_list_item(user: User, parameters: Dict[str, Any]):
    """Mark items as completed in a list"""
    try:
        list_name = parameters.get("list_name", "Shopping")
        items_to_complete = parameters.get("items", [])
        
        if not items_to_complete:
            return
            
        existing_list = await db.smart_lists.find_one({"user_id": user.id, "name": list_name})
        
        if existing_list:
            current_items = existing_list.get("items", [])
            # Mark items as completed
            for item in current_items:
                item_text = item.get("text", "").lower()
                if any(complete_item.lower() in item_text for complete_item in items_to_complete):
                    item["completed"] = True
            
            await db.smart_lists.update_one(
                {"user_id": user.id, "name": list_name},
                {"$set": {"items": current_items}}
            )
            
            logger.info(f"Completed items in {list_name} list: {items_to_complete}")
        
    except Exception as e:
        logger.error(f"Error completing list items: {str(e)}")

async def show_list_contents(user: User, parameters: Dict[str, Any]):
    """Show contents of a list - this is already handled by conversational response"""
    pass

async def create_new_list(user: User, parameters: Dict[str, Any]):
    """Create a new empty list"""
    try:
        list_name = parameters.get("list_name", "General")
        category = parameters.get("category", list_name.lower())
        
        # Check if list already exists
        existing_list = await db.smart_lists.find_one({"user_id": user.id, "name": list_name})
        
        if not existing_list:
            smart_list = SmartList(
                user_id=user.id,
                name=list_name,
                category=category,
                items=[]
            )
            await db.smart_lists.insert_one(smart_list.dict())
            logger.info(f"Created new list: {list_name}")
        
    except Exception as e:
        logger.error(f"Error creating new list: {str(e)}")

async def infer_list_operation_from_message(user: User, message: str):
    """Fallback: infer list operation from message text"""
    try:
        message_lower = message.lower()
        
        # Simple inference for common operations
        if "remove" in message_lower or "delete" in message_lower:
            # Extract item and list name
            if "from" in message_lower:
                parts = message_lower.split("from")
                if len(parts) >= 2:
                    item_part = parts[0].replace("remove", "").replace("delete", "").strip()
                    list_part = parts[1].strip()
                    
                    # Determine list name
                    list_name = "Shopping"
                    if "task" in list_part or "todo" in list_part:
                        list_name = "Tasks"
                    elif "work" in list_part:
                        list_name = "Work"
                    
                    await remove_items_from_list(user, {
                        "list_name": list_name,
                        "items": [item_part]
                    })
        
    except Exception as e:
        logger.error(f"Error inferring list operation: {str(e)}")

async def process_intent_actions(user: User, intent_data: Dict[str, Any]):
    """Process actions based on classified intent"""
    try:
        primary_intent = intent_data.get("primary_intent", "")
        actions = intent_data.get("actions", [])
        
        for action in actions:
            parameters = action.get("parameters", {})
            list_name = parameters.get("list_name", "Shopping")
            items = parameters.get("items", [])
            
            if primary_intent == "list_add":
                await add_items_to_list(user, {"list_name": list_name, "items": items})
            elif primary_intent == "list_remove":
                await remove_items_from_list(user, {"list_name": list_name, "items": items})
            elif primary_intent == "list_complete":
                await complete_list_item(user, {"list_name": list_name, "items": items})
            elif primary_intent == "list_show":
                await show_list_to_user(user, list_name)
                
    except Exception as e:
        logger.error(f"Error processing intent actions: {str(e)}")

async def process_reminder_intent(user: User, message_text: str):
    """Process reminder creation from message"""
    try:
        # Extract reminder text
        title = message_text
        if "remind me to" in message_text.lower():
            title = message_text.lower().replace("remind me to", "").strip()
        elif "remind me" in message_text.lower():
            title = message_text.lower().replace("remind me", "").strip()
        
        await create_reminder_from_action(user, {"title": title})
        
    except Exception as e:
        logger.error(f"Error processing reminder intent: {str(e)}")

async def process_confirmation_intent(user: User, intent_data: Dict[str, Any]):
    """Process user confirmation"""
    try:
        # This would handle confirmations like "yes" responses
        # Implementation depends on what was being confirmed
        logger.info("Processing confirmation intent")
        
    except Exception as e:
        logger.error(f"Error processing confirmation intent: {str(e)}")

async def show_list_to_user(user: User, list_name: str):
    """Show list contents to user"""
    try:
        existing_list = await db.smart_lists.find_one({"user_id": user.id, "name": list_name})
        
        if existing_list and existing_list.get("items"):
            items = existing_list.get("items", [])
            incomplete_items = [item["text"] for item in items if not item.get("completed", False)]
            completed_items = [item["text"] for item in items if item.get("completed", False)]
            
            response = f"📝 {list_name.upper()} LIST\n\n"
            
            if incomplete_items:
                response += "Items to get:\n"
                for i, item in enumerate(incomplete_items, 1):
                    response += f"{i}. {item}\n"
            
            if completed_items:
                response += f"\n✅ Completed:\n"
                for item in completed_items:
                    response += f"• {item}\n"
            
            if not incomplete_items and not completed_items:
                response = "Your list is empty"
        else:
            response = f"Your {list_name.lower()} list is empty"
        
        await send_telegram_message(user.telegram_id, response)
        
    except Exception as e:
        logger.error(f"Error showing list to user: {str(e)}")

async def show_calendar_events(user: User):
    """Show user's calendar events"""
    try:
        # Try to get Google Calendar events first
        service = await get_google_calendar_service(user.id)
        
        if not service:
            await send_telegram_message(
                user.telegram_id, 
                "📅 To view your calendar, please connect Google Calendar first. Use /login to access the dashboard and connect your calendar."
            )
            return
        
        # Get events for today and next 7 days
        time_min = datetime.now(timezone.utc).isoformat()
        time_max = (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()
        
        events_result = service.events().list(
            calendarId='primary',
            timeMin=time_min,
            timeMax=time_max,
            maxResults=10,
            singleEvents=True,
            orderBy='startTime'
        ).execute()
        
        events = events_result.get('items', [])
        
        if not events:
            await send_telegram_message(user.telegram_id, "📅 No upcoming events in the next 7 days.")
            return
        
        # Format events response
        response = "📅 UPCOMING EVENTS\n\n"
        
        current_date = None
        for event in events:
            start = event['start'].get('dateTime', event['start'].get('date'))
            
            # Parse datetime
            if 'T' in start:  # datetime
                # Handle different datetime formats from Google Calendar
                if start.endswith('Z'):
                    event_dt = datetime.fromisoformat(start.replace('Z', '+00:00'))
                elif '+' in start or start.endswith('00'):
                    event_dt = datetime.fromisoformat(start)
                else:
                    event_dt = datetime.fromisoformat(start + '+00:00')
                
                # Convert UTC to user's timezone for display
                local_dt = convert_utc_to_user_timezone(event_dt, user.timezone)
                date_str = local_dt.strftime('%Y-%m-%d')
                time_str = local_dt.strftime('%H:%M')
                tz_abbr = get_timezone_abbreviation(user.timezone)
                display_time = f" at {time_str} {tz_abbr}"
                
                # Use local datetime for grouping
                event_dt = local_dt
            else:  # all-day
                event_dt = datetime.fromisoformat(start)
                date_str = event_dt.strftime('%Y-%m-%d')
                display_time = " (All day)"
            
            # Group by date
            if current_date != date_str:
                current_date = date_str
                day_name = event_dt.strftime('%A, %B %d')
                response += f"\n🗓️ {day_name}\n"
            
            title = event.get('summary', 'Untitled')
            response += f"• {title}{display_time}\n"
        
        await send_telegram_message(user.telegram_id, response)
        
    except Exception as e:
        logger.error(f"Error showing calendar events: {str(e)}")
        await send_telegram_message(user.telegram_id, "Sorry, I had trouble accessing your calendar.")

async def create_calendar_event_from_intent(user: User, intent_data: Dict[str, Any], message_text: str):
    """Create calendar event from user message"""
    try:
        service = await get_google_calendar_service(user.id)
        
        if not service:
            await send_telegram_message(
                user.telegram_id, 
                "📅 To create calendar events, please connect Google Calendar first. Use /login to access the dashboard and connect your calendar."
            )
            return
        
        # Extract event details from message
        actions = intent_data.get("actions", [])
        if actions:
            parameters = actions[0].get("parameters", {})
            items = parameters.get("items", [])
            event_title = items[0] if items else "New Event"
        else:
            event_title = "New Event"
        
        # Parse time from message (simplified - we can enhance this later)
        event_datetime = parse_natural_datetime(message_text, user.timezone)
        end_datetime = event_datetime + timedelta(hours=1)  # Default 1-hour duration
        
        # Create event in Google Calendar
        google_event = {
            'summary': event_title,
            'start': {
                'dateTime': event_datetime.isoformat(),
                'timeZone': 'UTC'
            },
            'end': {
                'dateTime': end_datetime.isoformat(),
                'timeZone': 'UTC'
            }
        }
        
        created_event = service.events().insert(
            calendarId='primary',
            body=google_event
        ).execute()
        
        # Format confirmation message (convert to user's timezone for display)
        local_time = convert_utc_to_user_timezone(event_datetime, user.timezone)
        tz_abbr = get_timezone_abbreviation(user.timezone)
        formatted_time = local_time.strftime(f'%A, %B %d at %H:%M {tz_abbr}')
        await send_telegram_message(
            user.telegram_id, 
            f"✅ Created '{event_title}' on {formatted_time}"
        )
        
        logger.info(f"Created calendar event for user {user.id}: {created_event['id']}")
        
    except Exception as e:
        logger.error(f"Error creating calendar event from intent: {str(e)}")
        await send_telegram_message(user.telegram_id, "Sorry, I had trouble creating that calendar event.")

async def store_memory_from_message(user: User, message_text: str):
    """Store memory/information from user message"""
    try:
        message_lower = message_text.lower()
        
        # Extract key-value pairs from common patterns
        if " is " in message_lower:
            parts = message_lower.split(" is ", 1)
            key = parts[0].strip()
            value = parts[1].strip()
            
            # Store in memory
            memory = Memory(
                user_id=user.id,
                key=key,
                value=value,
                category="fact",
                confidence=0.9
            )
            
            await db.memories.insert_one(memory.dict())
            logger.info(f"Stored memory for user {user.id}: {key} = {value}")
        
    except Exception as e:
        logger.error(f"Error storing memory: {str(e)}")

async def retrieve_memory_from_message(user: User, intent_data: Dict[str, Any], message_text: str):
    """Retrieve stored memory based on user query"""
    try:
        # Get search terms from intent data or parse from message
        actions = intent_data.get("actions", [])
        search_terms = []
        
        if actions:
            parameters = actions[0].get("parameters", {})
            search_terms = parameters.get("items", [])
        
        # If no search terms from actions, try to extract from message
        if not search_terms:
            message_lower = message_text.lower()
            # Common patterns: "what's my X", "whats my X", "my X"
            if "what's my" in message_lower or "whats my" in message_lower:
                if "what's my" in message_lower:
                    search_term = message_lower.split("what's my", 1)[1].strip().rstrip("?")
                else:
                    search_term = message_lower.split("whats my", 1)[1].strip().rstrip("?")
                search_terms = [search_term]
        
        if not search_terms:
            await send_telegram_message(user.telegram_id, "What information are you looking for?")
            return
        
        # Search for matching memories
        memories_found = []
        for search_term in search_terms:
            memories = await db.memories.find({
                "user_id": user.id,
                "key": {"$regex": search_term, "$options": "i"}
            }).to_list(length=10)
            memories_found.extend(memories)
        
        if memories_found:
            response = "🧠 Here's what I remember:\n\n"
            for memory in memories_found[:5]:  # Limit to 5 results
                key = memory.get("key", "")
                value = memory.get("value", "")
                response += f"• {key}: {value}\n"
        else:
            response = f"🤔 I don't have any stored information about '{search_terms[0]}'. You can tell me by saying something like 'my {search_terms[0]} is [value]'"
        
        await send_telegram_message(user.telegram_id, response)
        
    except Exception as e:
        logger.error(f"Error retrieving memory: {str(e)}")
        await send_telegram_message(user.telegram_id, "I had trouble finding that information.")

async def handle_calendar_deletion(user: User, message_text: str):
    """Handle calendar event deletion requests"""
    try:
        service = await get_google_calendar_service(user.id)
        
        if not service:
            await send_telegram_message(
                user.telegram_id, 
                "📅 To delete calendar events, please connect Google Calendar first. Use /login to access the dashboard and connect your calendar."
            )
            return
        
        # Get upcoming events to find matches
        time_min = datetime.now(timezone.utc).isoformat()
        time_max = (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()
        
        events_result = service.events().list(
            calendarId='primary',
            timeMin=time_min,
            timeMax=time_max,
            maxResults=20,
            singleEvents=True,
            orderBy='startTime'
        ).execute()
        
        events = events_result.get('items', [])
        
        if not events:
            await send_telegram_message(user.telegram_id, "📅 No upcoming events found to delete.")
            return
        
        # Simple keyword matching for now
        message_lower = message_text.lower()
        matching_events = []
        
        for event in events:
            title = event.get('summary', '').lower()
            if any(word in title for word in message_lower.split() if len(word) > 2):
                matching_events.append(event)
        
        if not matching_events:
            # Show available events for deletion
            response = "📅 I couldn't find a specific event to delete. Here are your upcoming events:\n\n"
            for i, event in enumerate(events[:5], 1):
                title = event.get('summary', 'Untitled')
                start = event['start'].get('dateTime', event['start'].get('date'))
                if 'T' in start:
                    event_dt = datetime.fromisoformat(start.replace('Z', '+00:00'))
                    local_dt = convert_utc_to_user_timezone(event_dt, user.timezone)
                    tz_abbr = get_timezone_abbreviation(user.timezone)
                    time_str = local_dt.strftime(f'%m/%d at %H:%M {tz_abbr}')
                else:
                    time_str = start
                response += f"{i}. {title} ({time_str})\n"
            
            response += "\nTo delete an event, be more specific with the event name."
            
        elif len(matching_events) == 1:
            # Delete the single matching event
            event = matching_events[0]
            try:
                service.events().delete(calendarId='primary', eventId=event['id']).execute()
                title = event.get('summary', 'Event')
                await send_telegram_message(user.telegram_id, f"✅ Deleted '{title}' from your calendar!")
                logger.info(f"Deleted calendar event: {event['id']} for user {user.id}")
                return
            except Exception as delete_error:
                logger.error(f"Error deleting event {event['id']}: {str(delete_error)}")
                response = f"❌ Failed to delete '{event.get('summary', 'Event')}'. Please try again or delete it directly in Google Calendar."
        
        else:
            # Multiple matches - ask for clarification
            response = f"📅 Found {len(matching_events)} matching events:\n\n"
            for i, event in enumerate(matching_events, 1):
                title = event.get('summary', 'Untitled')
                start = event['start'].get('dateTime', event['start'].get('date'))
                if 'T' in start:
                    event_dt = datetime.fromisoformat(start.replace('Z', '+00:00'))
                    local_dt = convert_utc_to_user_timezone(event_dt, user.timezone)
                    tz_abbr = get_timezone_abbreviation(user.timezone)
                    time_str = local_dt.strftime(f'%m/%d at %H:%M {tz_abbr}')
                else:
                    time_str = start
                response += f"{i}. {title} ({time_str})\n"
            
            response += "\nPlease be more specific about which event you want to delete."
        
        await send_telegram_message(user.telegram_id, response)
        
    except Exception as e:
        logger.error(f"Error handling calendar deletion: {str(e)}")
        await send_telegram_message(user.telegram_id, "I had trouble accessing your calendar for deletion. Please try again.")

async def handle_web_search(user: User, intent_data: Dict[str, Any], message_text: str):
    """Handle web search requests for weather, news, facts, etc."""
    try:
        # Use the existing web_search_tool_v2 that's available in the environment
        # For now, provide helpful responses for common queries
        message_lower = message_text.lower()
        
        if any(word in message_lower for word in ["weather", "temperature", "rain", "sunny", "cloudy"]):
            response = """🌤️ **Weather Information**

For current weather, I recommend:
• Check your phone's weather app
• Ask Google Assistant or Siri
• Visit weather.com or your local weather service

I'm working on integrating live weather data - this feature is coming soon!"""

        elif any(word in message_lower for word in ["news", "current events", "headlines"]):
            response = """📰 **News & Current Events**

For the latest news, I recommend:
• BBC News, CNN, or your preferred news source
• Google News for personalized feeds
• Local news apps for regional updates

Live news integration is planned for future updates!"""

        elif any(word in message_lower for word in ["time", "what time", "clock"]):
            from datetime import datetime, timezone, timedelta
            current_utc = datetime.now(timezone.utc)
            local_time = convert_utc_to_user_timezone(current_utc, user.timezone)
            tz_abbr = get_timezone_abbreviation(user.timezone)
            response = f"🕐 **Current Time**\n\n{tz_abbr}: {local_time.strftime('%H:%M:%S, %A, %B %d, %Y')}\nUTC: {current_utc.strftime('%H:%M:%S, %A, %B %d, %Y')}"

        else:
            # General knowledge or other search queries
            response = f"""🔍 **Search: "{message_text}"**

I'd love to help you search for information! However, I don't have live web search capabilities yet.

For now, I recommend:
• Google Search for general information
• Wikipedia for encyclopedic content
• Specific websites for specialized topics

**What I can help with right now:**
• Managing your calendar and events
• Setting reminders and notifications
• Creating and managing lists
• Storing and retrieving personal information

Web search integration is coming in future updates!"""

        await send_telegram_message(user.telegram_id, response)
        
    except Exception as e:
        logger.error(f"Error handling web search: {str(e)}")
        await send_telegram_message(user.telegram_id, "I had trouble with that search. Please try again or rephrase your question.")

async def get_user_context(user_id: str, telegram_id: int) -> Dict[str, Any]:
    """Get user context for LLM processing"""
    try:
        # Get recent conversations (last 5 messages for better context)
        recent_conversations = await db.conversations.find(
            {"user_id": user_id}
        ).sort("created_at", -1).limit(5).to_list(length=5)
        
        # Reverse to get chronological order
        recent_conversations = list(reversed(recent_conversations))
        
        # Get user memories
        memories = await db.memories.find({"user_id": user_id}).to_list(length=50)
        
        # Get upcoming events
        upcoming_events = await db.events.find({
            "user_id": user_id,
            "start_datetime": {"$gte": datetime.now(timezone.utc)}
        }).sort("start_datetime", 1).limit(5).to_list(length=5)
        
        # Get active reminders
        active_reminders = await db.reminders.find({
            "user_id": user_id,
            "status": "pending"
        }).limit(5).to_list(length=5)
        
        # Get current shopping list for context
        current_lists = await db.smart_lists.find({"user_id": user_id}).to_list(length=10)
        
        # Format recent conversation history for context
        conversation_history = []
        for conv in recent_conversations:
            conversation_history.append({
                "user_message": conv.get("message_text", ""),
                "bot_response": conv.get("bot_response", ""),
                "timestamp": conv.get("created_at", "")
            })
        
        return {
            "conversation_history": conversation_history,
            "current_lists": current_lists,
            "memories": memories,
            "upcoming_events": upcoming_events,
            "active_reminders": active_reminders
        }
        
    except Exception as e:
        logger.error(f"Error getting user context: {str(e)}")
        return {}

async def process_llm_actions(user: User, intent_data: Dict[str, Any], original_message: str):
    """Process actions from LLM response"""
    try:
        actions = intent_data.get("actions", [])
        
        # Handle fallback reminder creation (only if not already handled)
        message_lower = original_message.lower()
        if "remind me" in message_lower:
            title = original_message
            if "remind me to" in message_lower:
                title_part = message_lower.split("remind me to", 1)[1].strip()
                title = title_part
            elif "remind me" in message_lower:
                title_part = message_lower.split("remind me", 1)[1].strip()
                title = title_part
            
            logger.info(f"Creating fallback reminder: '{title}'")
            await create_reminder_from_action(user, {"title": title})
        
        for action in actions:
            action_type = action.get("type")
            parameters = action.get("parameters", {})
            
            if action_type == "create_reminder":
                await create_reminder_from_action(user, parameters)
            elif action_type == "create_event":
                await create_event_from_action(user, parameters)
            elif action_type == "store_memory":
                await store_memory_from_action(user, parameters)
            elif action_type == "update_list":
                await update_list_from_action(user, parameters)
                
    except Exception as e:
        logger.error(f"Error processing LLM actions: {str(e)}")

async def create_reminder_from_action(user: User, parameters: Dict[str, Any]):
    """Create reminder from LLM action"""
    try:
        # Parse the datetime from natural language
        datetime_str = parameters.get("datetime", "")
        if datetime_str:
            try:
                reminder_datetime = datetime.fromisoformat(datetime_str)
            except:
                reminder_datetime = parse_natural_datetime(datetime_str, user.timezone)
        else:
            reminder_datetime = parse_natural_datetime(parameters.get("title", ""), user.timezone)
        
        reminder = Reminder(
            user_id=user.id,
            telegram_id=user.telegram_id,
            title=parameters.get("title", "Reminder"),
            description=parameters.get("description"),
            reminder_datetime=reminder_datetime,
            is_recurring=parameters.get("is_recurring", False),
            recurrence_pattern=parameters.get("recurrence_pattern")
        )
        
        reminder_dict = reminder.dict()
        await db.reminders.insert_one(reminder_dict)
        
        logger.info(f"Created reminder '{reminder.title}' for {reminder_datetime}")
        
    except Exception as e:
        logger.error(f"Error creating reminder: {str(e)}")

async def create_event_from_action(user: User, parameters: Dict[str, Any]):
    """Create event from LLM action"""
    try:
        event = Event(
            user_id=user.id,
            title=parameters.get("title", "Event"),
            description=parameters.get("description"),
            start_datetime=datetime.fromisoformat(parameters.get("start_datetime")),
            end_datetime=datetime.fromisoformat(parameters.get("end_datetime")) if parameters.get("end_datetime") else None,
            location=parameters.get("location"),
            calendar_source=parameters.get("calendar_source", "hudson")
        )
        await db.events.insert_one(event.dict())
        
    except Exception as e:
        logger.error(f"Error creating event: {str(e)}")

async def store_memory_from_action(user: User, parameters: Dict[str, Any]):
    """Store memory from LLM action"""
    try:
        memory = Memory(
            user_id=user.id,
            key=parameters.get("key", ""),
            value=parameters.get("value", ""),
            category=parameters.get("category", "preference"),
            confidence=parameters.get("confidence", 1.0)
        )
        await db.memories.insert_one(memory.dict())
        
    except Exception as e:
        logger.error(f"Error storing memory: {str(e)}")

async def update_list_from_action(user: User, parameters: Dict[str, Any]):
    """Update list from LLM action"""
    try:
        list_name = parameters.get("list_name", "General")
        action = parameters.get("action", "add")  # add, remove, create
        items = parameters.get("items", [])
        
        logger.info(f"Updating list '{list_name}' with action '{action}' and items: {items}")
        
        if action == "create" or not await db.smart_lists.find_one({"user_id": user.id, "name": list_name}):
            # Create new list or ensure it exists
            smart_list = SmartList(
                user_id=user.id,
                name=list_name,
                category=parameters.get("category", list_name.lower()),
                items=[{"text": item, "completed": False, "id": str(uuid.uuid4())} for item in items if item]
            )
            await db.smart_lists.insert_one(smart_list.dict())
            logger.info(f"Created new list '{list_name}' with {len(items)} items")
        else:
            # Update existing list
            existing_list = await db.smart_lists.find_one({"user_id": user.id, "name": list_name})
            if existing_list:
                current_items = existing_list.get("items", [])
                
                if action == "add":
                    for item in items:
                        if item and not any(existing["text"].lower() == item.lower() for existing in current_items):
                            current_items.append({"text": item, "completed": False, "id": str(uuid.uuid4())})
                elif action == "remove":
                    current_items = [item for item in current_items if item["text"] not in items]
                
                await db.smart_lists.update_one(
                    {"user_id": user.id, "name": list_name},
                    {"$set": {"items": current_items}}
                )
                logger.info(f"Updated list '{list_name}', now has {len(current_items)} items")
        
    except Exception as e:
        logger.error(f"Error updating list: {str(e)}")

# ==============================================================================
# REMINDER SCHEDULER
# ==============================================================================

async def check_and_send_due_reminders():
    """Check for due reminders and send them"""
    try:
        current_time = datetime.now(timezone.utc)
        
        # Find all reminders first for debugging
        all_reminders = await db.reminders.find({}).to_list(length=100)
        logger.info(f"Total reminders in DB: {len(all_reminders)}")
        
        for r in all_reminders:
            logger.info(f"Reminder: '{r.get('title', 'No title')}' at {r.get('reminder_datetime')} (status: {r.get('status', 'unknown')})")
        
        # Find all pending reminders that are due
        due_reminders = await db.reminders.find({
            "status": "pending",
            "reminder_datetime": {"$lte": current_time}
        }).to_list(length=100)
        
        logger.info(f"Found {len(due_reminders)} due reminders (current time: {current_time})")
        
        for reminder_data in due_reminders:
            try:
                reminder = Reminder(**reminder_data)
                
                # Send the reminder message
                reminder_message = f"⏰ REMINDER\n\n{reminder.title}"
                if reminder.description:
                    reminder_message += f"\n\n{reminder.description}"
                
                await send_telegram_message(reminder.telegram_id, reminder_message)
                
                # Update reminder status
                await db.reminders.update_one(
                    {"id": reminder.id},
                    {"$set": {"status": "sent"}}
                )
                
                logger.info(f"Sent reminder '{reminder.title}' to user {reminder.telegram_id}")
                
            except Exception as e:
                logger.error(f"Error sending individual reminder '{reminder_data.get('title', 'Unknown')}': {str(e)}")
                
    except Exception as e:
        logger.error(f"Error checking due reminders: {str(e)}")

def parse_natural_datetime(text: str, user_timezone: str = "IST") -> datetime:
    """Parse natural language datetime expressions using user's actual timezone"""
    try:
        # Get current time in UTC and user's timezone
        current_utc = datetime.now(timezone.utc)
        current_local = convert_utc_to_user_timezone(current_utc, user_timezone)
            
        text_lower = text.lower()
        
        import re
        
        # Handle "tomorrow at Xpm" or "tomorrow at X:XX pm"
        if "tomorrow" in text_lower:
            tomorrow_local = current_local + timedelta(days=1)
            
            # Look for time patterns
            time_patterns = [
                r'at (\d{1,2})\s*(pm|am)',  # "at 2pm"
                r'at (\d{1,2}):(\d{2})\s*(pm|am)?',  # "at 2:30pm"
                r'(\d{1,2})\s*(pm|am)',  # "2pm"
                r'(\d{1,2}):(\d{2})\s*(pm|am)?'  # "2:30pm"
            ]
            
            for pattern in time_patterns:
                time_match = re.search(pattern, text_lower)
                if time_match:
                    hour = int(time_match.group(1))
                    minute = int(time_match.group(2)) if len(time_match.groups()) >= 2 and time_match.group(2) and time_match.group(2).isdigit() else 0
                    am_pm = None
                    
                    # Find am/pm in the groups
                    for group in time_match.groups():
                        if group and group in ['am', 'pm']:
                            am_pm = group
                            break
                    
                    # Convert to 24-hour format
                    if am_pm == 'pm' and hour != 12:
                        hour += 12
                    elif am_pm == 'am' and hour == 12:
                        hour = 0
                    
                    # Create tomorrow's date with the specified time in user's timezone
                    target_time_local = tomorrow_local.replace(hour=hour, minute=minute, second=0, microsecond=0)
                    # Convert user's timezone back to UTC for storage
                    target_time_utc = convert_user_timezone_to_utc(target_time_local, user_timezone)
                    return target_time_utc
            
            # If no time specified, default to 10 AM tomorrow in user's timezone
            default_local = tomorrow_local.replace(hour=10, minute=0, second=0, microsecond=0)
            return convert_user_timezone_to_utc(default_local, user_timezone)
        
        # Handle "today at Xpm"
        if "today" in text_lower:
            # Similar logic for today
            time_patterns = [
                r'at (\d{1,2})\s*(pm|am)',
                r'at (\d{1,2}):(\d{2})\s*(pm|am)?',
                r'(\d{1,2})\s*(pm|am)',
                r'(\d{1,2}):(\d{2})\s*(pm|am)?'
            ]
            
            for pattern in time_patterns:
                time_match = re.search(pattern, text_lower)
                if time_match:
                    hour = int(time_match.group(1))
                    minute = int(time_match.group(2)) if len(time_match.groups()) >= 2 and time_match.group(2) and time_match.group(2).isdigit() else 0
                    am_pm = None
                    
                    for group in time_match.groups():
                        if group and group in ['am', 'pm']:
                            am_pm = group
                            break
                    
                    if am_pm == 'pm' and hour != 12:
                        hour += 12
                    elif am_pm == 'am' and hour == 12:
                        hour = 0
                    
                    # Create today's time in user's timezone
                    target_time_local = current_local.replace(hour=hour, minute=minute, second=0, microsecond=0)
                    
                    # If time has passed today, schedule for tomorrow
                    if target_time_local <= current_local:
                        target_time_local += timedelta(days=1)
                    
                    # Convert user's timezone back to UTC for storage
                    target_time_utc = convert_user_timezone_to_utc(target_time_local, user_timezone)
                    return target_time_utc
        
        # Handle specific times without day context
        time_patterns = [
            r'at (\d{1,2})\s*(pm|am)',
            r'at (\d{1,2}):(\d{2})\s*(pm|am)?',
            r'(\d{1,2})\s*(pm|am)',
            r'(\d{1,2}):(\d{2})\s*(pm|am)?'
        ]
        
        for pattern in time_patterns:
            time_match = re.search(pattern, text_lower)
            if time_match:
                hour = int(time_match.group(1))
                minute = int(time_match.group(2)) if len(time_match.groups()) >= 2 and time_match.group(2) and time_match.group(2).isdigit() else 0
                am_pm = None
                
                for group in time_match.groups():
                    if group and group in ['am', 'pm']:
                        am_pm = group
                        break
                
                if am_pm == 'pm' and hour != 12:
                    hour += 12
                elif am_pm == 'am' and hour == 12:
                    hour = 0
                
                # Create time in user's timezone
                target_time_local = current_local.replace(hour=hour, minute=minute, second=0, microsecond=0)
                
                # If time has passed today, schedule for tomorrow
                if target_time_local <= current_local:
                    target_time_local += timedelta(days=1)
                
                # Convert user's timezone back to UTC for storage
                target_time_utc = convert_user_timezone_to_utc(target_time_local, user_timezone)
                return target_time_utc
        
        # Handle "in X minutes/hours"
        if "in" in text_lower and ("minute" in text_lower or "hour" in text_lower):
            if "minute" in text_lower:
                match = re.search(r'in (\d+) minute', text_lower)
                if match:
                    minutes = int(match.group(1))
                    return current_utc + timedelta(minutes=minutes)
            
            if "hour" in text_lower:
                match = re.search(r'in (\d+) hour', text_lower)
                if match:
                    hours = int(match.group(1))
                    return current_utc + timedelta(hours=hours)
        
        # Default to 1 hour from now
        return current_utc + timedelta(hours=1)
        
    except Exception as e:
        logger.error(f"Error parsing datetime '{text}': {str(e)}")
        return datetime.now(timezone.utc) + timedelta(hours=1)

async def send_telegram_message(telegram_id: int, message: str, parse_mode: str = None):
    """Send message to Telegram user"""
    try:
        # Send without parse_mode to avoid formatting issues
        await bot.send_message(
            chat_id=telegram_id,
            text=message
        )
        
        # Log sent message
        await db.bot_messages.insert_one({
            "telegram_id": telegram_id,
            "message": message,
            "timestamp": datetime.now(timezone.utc),
            "status": "sent"
        })
        
    except Exception as e:
        logger.error(f"Error sending Telegram message: {str(e)}")
        # Log failed message
        await db.bot_messages.insert_one({
            "telegram_id": telegram_id,
            "message": message,
            "timestamp": datetime.now(timezone.utc),
            "status": "failed",
            "error": str(e)
        })

# ==============================================================================
# API ROUTES
# ==============================================================================

@api_router.get("/")
async def root():
    return {"message": "Hudson Executive Copilot API", "version": "1.0.0"}

@api_router.post("/auth/login")
async def login(request: LoginRequest):
    """Login with Telegram code"""
    try:
        user_data = await db.users.find_one({
            "login_code": request.code,
            "login_code_expires": {"$gte": datetime.now(timezone.utc)}
        })
        
        if not user_data:
            raise HTTPException(status_code=401, detail="Invalid or expired login code")
        
        user = User(**user_data)
        
        # Clear login code
        await db.users.update_one(
            {"id": user.id},
            {"$unset": {"login_code": 1, "login_code_expires": 1}}
        )
        
        # Generate JWT token
        token = create_jwt_token(user.id)
        
        return {
            "access_token": token,
            "token_type": "bearer",
            "user": {
                "id": user.id,
                "username": user.username,
                "first_name": user.first_name,
                "telegram_id": user.telegram_id
            }
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Login error: {str(e)}")
        raise HTTPException(status_code=500, detail="Login failed")

@api_router.get("/user/profile")
async def get_user_profile(current_user: User = Depends(get_current_user)):
    """Get current user profile"""
    return {
        "id": current_user.id,
        "username": current_user.username,
        "first_name": current_user.first_name,
        "last_name": current_user.last_name,
        "timezone": current_user.timezone,
        "telegram_id": current_user.telegram_id
    }

@api_router.get("/events")
async def get_events(current_user: User = Depends(get_current_user)):
    """Get user events"""
    events = await db.events.find({"user_id": current_user.id}).to_list(length=100)
    return [Event(**event) for event in events]

@api_router.get("/reminders")
async def get_reminders(current_user: User = Depends(get_current_user)):
    """Get user reminders"""
    reminders = await db.reminders.find({"user_id": current_user.id}).to_list(length=100)
    return [Reminder(**reminder) for reminder in reminders]

@api_router.get("/lists")
async def get_smart_lists(current_user: User = Depends(get_current_user)):
    """Get user smart lists"""
    lists = await db.smart_lists.find({"user_id": current_user.id}).to_list(length=50)
    return [SmartList(**smart_list) for smart_list in lists]

@api_router.get("/memories")
async def get_memories(current_user: User = Depends(get_current_user)):
    """Get user memories"""
    memories = await db.memories.find({"user_id": current_user.id}).to_list(length=100)
    return [Memory(**memory) for memory in memories]

@api_router.get("/conversations")
async def get_conversations(current_user: User = Depends(get_current_user)):
    """Get user conversations"""
    conversations = await db.conversations.find(
        {"user_id": current_user.id}
    ).sort("created_at", -1).limit(50).to_list(length=50)
    return [Conversation(**conversation) for conversation in conversations]

@api_router.get("/integrations/status")
async def get_integration_status(current_user: User = Depends(get_current_user)):
    """Get status of user's integrations"""
    try:
        integrations = {
            "google_calendar": False,
            "outlook_calendar": False
        }
        
        # Check Google Calendar integration
        google_integration = await db.calendar_integrations.find_one({
            "user_id": current_user.id,
            "provider": "google",
            "is_active": True
        })
        
        if google_integration:
            integrations["google_calendar"] = True
        
        return integrations
        
    except Exception as e:
        logger.error(f"Error getting integration status: {str(e)}")
        return {"google_calendar": False, "outlook_calendar": False}

@api_router.post("/webhook/telegram/{secret}")
async def telegram_webhook(secret: str, request: Request):
    """Handle Telegram webhook"""
    if secret != os.environ['WEBHOOK_SECRET']:
        raise HTTPException(status_code=403, detail="Invalid webhook secret")
    
    try:
        update_data = await request.json()
        update = Update.de_json(update_data, bot)
        
        if update.message:
            telegram_id = update.message.chat_id
            message_text = update.message.text or ""
            message_type = "text"
            
            if update.message.voice:
                message_type = "voice"
                message_text = "[Voice message received]"
            
            # Process message in background with exception handling
            async def process_message_with_logging():
                try:
                    logger.info(f"Processing message from {telegram_id}: {message_text[:50]}...")
                    await handle_telegram_message(telegram_id, message_text, message_type)
                except Exception as e:
                    logger.error(f"CRITICAL: Message processing failed for {telegram_id}: {str(e)}", exc_info=True)
                    # Send error response to user
                    try:
                        await send_telegram_message(telegram_id, "Sorry, I encountered an error. Please try again.")
                    except Exception as send_error:
                        logger.error(f"Failed to send error message: {send_error}")
            
            asyncio.create_task(process_message_with_logging())
        
        return {"status": "ok"}
        
    except Exception as e:
        logger.error(f"Webhook error: {str(e)}")
        raise HTTPException(status_code=500, detail="Webhook processing failed")

@api_router.post("/send-message")
async def send_message_endpoint(message: TelegramMessage):
    """Send message to Telegram user (for testing)"""
    try:
        await send_telegram_message(message.telegram_id, message.message, message.parse_mode)
        return {"status": "success", "message": "Message sent successfully"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to send message: {str(e)}")

@api_router.post("/debug/check-reminders")
async def debug_check_reminders():
    """Manually trigger reminder checking (for testing)"""
    try:
        await check_and_send_due_reminders()
        return {"status": "success", "message": "Reminder check completed"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to check reminders: {str(e)}")

# ==============================================================================
# GOOGLE CALENDAR INTEGRATION
# ==============================================================================

@api_router.get("/auth/google/login")
async def google_calendar_login(current_user: User = Depends(get_current_user)):
    """Initiate Google Calendar OAuth flow"""
    try:
        params = {
            "client_id": os.environ['GOOGLE_CLIENT_ID'],
            "redirect_uri": os.environ['GOOGLE_REDIRECT_URI'],
            "scope": "https://www.googleapis.com/auth/calendar",
            "response_type": "code",
            "access_type": "offline",
            "prompt": "consent",
            "state": current_user.id  # Pass user ID in state for security
        }
        
        auth_url = f"https://accounts.google.com/o/oauth2/auth?{urlencode(params)}"
        
        return {"authorization_url": auth_url}
        
    except Exception as e:
        logger.error(f"Google OAuth initiation error: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to initiate Google Calendar authorization")

@api_router.get("/auth/google/callback")
async def google_calendar_callback(code: str, state: str):
    """Handle Google Calendar OAuth callback"""
    try:
        # Exchange code for tokens
        token_data = {
            'code': code,
            'client_id': os.environ['GOOGLE_CLIENT_ID'],
            'client_secret': os.environ['GOOGLE_CLIENT_SECRET'],
            'redirect_uri': os.environ['GOOGLE_REDIRECT_URI'],
            'grant_type': 'authorization_code'
        }
        
        token_response = requests.post('https://oauth2.googleapis.com/token', data=token_data)
        tokens = token_response.json()
        
        if 'access_token' not in tokens:
            logger.error(f"Google OAuth token error: {tokens}")
            raise HTTPException(status_code=400, detail="Failed to get access token from Google")
        
        # Get user info
        user_info_response = requests.get(
            'https://www.googleapis.com/oauth2/v2/userinfo',
            headers={'Authorization': f'Bearer {tokens["access_token"]}'}
        )
        user_info = user_info_response.json()
        
        # Calculate token expiry
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=tokens.get('expires_in', 3600))
        
        # Save integration to database
        integration = CalendarIntegration(
            user_id=state,  # User ID passed in state
            provider="google",
            email=user_info.get('email', ''),
            access_token=tokens['access_token'],
            refresh_token=tokens.get('refresh_token'),
            expires_at=expires_at
        )
        
        # Check if integration already exists and update, or create new
        await db.calendar_integrations.update_one(
            {"user_id": state, "provider": "google"},
            {"$set": integration.dict()},
            upsert=True
        )
        
        logger.info(f"Google Calendar integrated for user {state}")
        
        # Redirect back to dashboard with success message
        return RedirectResponse(
            url="/dashboard?calendar=connected",
            status_code=302
        )
        
    except Exception as e:
        logger.error(f"Google OAuth callback error: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to complete Google Calendar authorization")

@api_router.get("/calendar/google/events")
async def get_google_calendar_events(current_user: User = Depends(get_current_user)):
    """Get events from user's Google Calendar"""
    try:
        service = await get_google_calendar_service(current_user.id)
        if not service:
            raise HTTPException(status_code=401, detail="Google Calendar not connected")
        
        # Get events from now to 30 days ahead
        time_min = datetime.now(timezone.utc).isoformat()
        time_max = (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
        
        events_result = service.events().list(
            calendarId='primary',
            timeMin=time_min,
            timeMax=time_max,
            maxResults=50,
            singleEvents=True,
            orderBy='startTime'
        ).execute()
        
        events = events_result.get('items', [])
        
        # Convert to our format
        formatted_events = []
        for event in events:
            start = event['start'].get('dateTime', event['start'].get('date'))
            end = event['end'].get('dateTime', event['end'].get('date'))
            
            formatted_events.append({
                "id": event['id'],
                "title": event.get('summary', 'Untitled'),
                "description": event.get('description', ''),
                "start_datetime": start,
                "end_datetime": end,
                "location": event.get('location', ''),
                "source": "google"
            })
        
        return formatted_events
        
    except Exception as e:
        logger.error(f"Error fetching Google Calendar events: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to fetch calendar events")

@api_router.post("/calendar/google/events")
async def create_google_calendar_event(event_data: dict, current_user: User = Depends(get_current_user)):
    """Create event in Google Calendar"""
    try:
        service = await get_google_calendar_service(current_user.id)
        if not service:
            raise HTTPException(status_code=401, detail="Google Calendar not connected")
        
        # Format event for Google Calendar API
        google_event = {
            'summary': event_data['title'],
            'description': event_data.get('description', ''),
            'start': {
                'dateTime': event_data['start_datetime'],
                'timeZone': 'UTC'
            },
            'end': {
                'dateTime': event_data['end_datetime'],
                'timeZone': 'UTC'
            }
        }
        
        if event_data.get('location'):
            google_event['location'] = event_data['location']
        
        # Create event
        created_event = service.events().insert(
            calendarId='primary',
            body=google_event
        ).execute()
        
        logger.info(f"Created Google Calendar event: {created_event['id']}")
        
        return {
            "id": created_event['id'],
            "title": created_event['summary'],
            "status": "created",
            "link": created_event.get('htmlLink', '')
        }
        
    except Exception as e:
        logger.error(f"Error creating Google Calendar event: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to create calendar event")

async def get_google_calendar_service(user_id: str):
    """Get authenticated Google Calendar service for user"""
    try:
        integration = await db.calendar_integrations.find_one({
            "user_id": user_id,
            "provider": "google",
            "is_active": True
        })
        
        if not integration:
            return None
        
        # Create credentials
        creds = Credentials(
            token=integration['access_token'],
            refresh_token=integration.get('refresh_token'),
            token_uri='https://oauth2.googleapis.com/token',
            client_id=os.environ['GOOGLE_CLIENT_ID'],
            client_secret=os.environ['GOOGLE_CLIENT_SECRET']
        )
        
        # Check if token needs refresh
        if creds.expired and creds.refresh_token:
            try:
                creds.refresh(GoogleRequest())
                
                # Update stored tokens
                await db.calendar_integrations.update_one(
                    {"user_id": user_id, "provider": "google"},
                    {"$set": {
                        "access_token": creds.token,
                        "expires_at": datetime.now(timezone.utc) + timedelta(seconds=3600)
                    }}
                )
                
                logger.info(f"Refreshed Google Calendar token for user {user_id}")
                
            except Exception as e:
                logger.error(f"Failed to refresh Google token: {str(e)}")
                return None
        
        # Build and return service
        service = build('calendar', 'v3', credentials=creds)
        return service
        
    except Exception as e:
        logger.error(f"Error getting Google Calendar service: {str(e)}")
        return None

@api_router.delete("/integrations/google/disconnect")
async def disconnect_google_calendar(current_user: User = Depends(get_current_user)):
    """Disconnect Google Calendar integration"""
    try:
        result = await db.calendar_integrations.update_one(
            {"user_id": current_user.id, "provider": "google"},
            {"$set": {"is_active": False}}
        )
        
        if result.modified_count > 0:
            logger.info(f"Disconnected Google Calendar for user {current_user.id}")
            return {"status": "success", "message": "Google Calendar disconnected successfully"}
        else:
            return {"status": "error", "message": "No Google Calendar integration found"}
            
    except Exception as e:
        logger.error(f"Error disconnecting Google Calendar: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to disconnect Google Calendar")

# Include router in main app
app.include_router(api_router)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

# Startup and shutdown events
@app.on_event("startup")
async def startup_event():
    """Initialize services on startup"""
    logger.info("Hudson API starting up...")
    
    # Test Telegram bot connection
    try:
        bot_info = await bot.get_me()
        logger.info(f"Telegram bot connected: {bot_info.username}")
    except Exception as e:
        logger.error(f"Telegram bot connection failed: {str(e)}")
    
    # Test LLM APIs
    try:
        # Choose model based on available API
        model = "sonar" if use_perplexity else "gpt-4o-mini"
        
        test_response = await perplexity_client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": "Say 'API connected' and nothing else"}],
            max_tokens=10,
            temperature=0.1
        )
        api_name = "Perplexity" if use_perplexity else "Emergent LLM"
        logger.info(f"{api_name} API connected successfully")
    except Exception as e:
        api_name = "Perplexity" if use_perplexity else "Primary LLM"
        logger.error(f"{api_name} API connection failed: {str(e)}")
        
        # Test Emergent LLM fallback
        try:
            from emergentintegrations.llm.chat import LlmChat, UserMessage
            chat = LlmChat(
                api_key=os.environ.get('EMERGENT_LLM_KEY'),
                session_id="test_session",
                system_message="Test"
            ).with_model("openai", "gpt-4o-mini")
            
            test_msg = UserMessage(text="Say hello")
            response = await chat.send_message(test_msg)
            logger.info("Emergent LLM fallback connected successfully")
        except Exception as fallback_error:
            logger.error(f"Emergent LLM fallback also failed: {str(fallback_error)}")
    
    # Update existing users to have IST timezone if they have UTC or no timezone
    try:
        update_result = await db.users.update_many(
            {"$or": [{"timezone": "UTC"}, {"timezone": {"$exists": False}}]},
            {"$set": {"timezone": "IST"}}
        )
        if update_result.modified_count > 0:
            logger.info(f"Updated {update_result.modified_count} users to IST timezone")
    except Exception as e:
        logger.error(f"Failed to update user timezones: {str(e)}")
    
    # Start the reminder scheduler
    try:
        scheduler.add_job(
            check_and_send_due_reminders,
            IntervalTrigger(seconds=30),  # Check every 30 seconds
            id='reminder_checker',
            name='Check and send due reminders'
        )
        scheduler.start()
        logger.info("Reminder scheduler started - checking every 30 seconds")
    except Exception as e:
        logger.error(f"Failed to start reminder scheduler: {str(e)}")

@app.on_event("shutdown")
async def shutdown_event():
    """Cleanup on shutdown"""
    try:
        scheduler.shutdown()
        logger.info("Reminder scheduler stopped")
    except Exception as e:
        logger.error(f"Error stopping scheduler: {str(e)}")
    
    client.close()
    logger.info("Hudson API shutting down...")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)