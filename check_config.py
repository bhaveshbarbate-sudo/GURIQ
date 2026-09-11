import os
os.environ["AI_PROVIDER"] = "freellmapi"
os.environ["AI_MODEL"] = "glm-4.5-flash"
os.environ["FREELLM_API_KEY"] = "dummy"
os.environ["FREELLM_API_BASE"] = "http://localhost:3001/v1"

from app.modules.ai import providers
config = providers.get_config()
print('Provider:', config.provider)
print('Model:', config.model)
print('Mode:', providers.get_mode())
print('Has FreeLLM API Key:', bool(providers._has_provider_key('freellmapi')))