from app.integrations.dataforseo import DataForSEO
from app.integrations.openai import OpenAI

PROVIDERS = {"dataforseo": DataForSEO(), "openai": OpenAI()}

PLATFORM_CAPABILITIES = [
    {"id": "chatgpt", "name": "ChatGPT", "methods": ["model_api", "consumer_interface"]},
    {"id": "claude", "name": "Claude", "methods": ["model_api"]},
    {"id": "gemini", "name": "Gemini", "methods": ["model_api", "consumer_interface"]},
]
