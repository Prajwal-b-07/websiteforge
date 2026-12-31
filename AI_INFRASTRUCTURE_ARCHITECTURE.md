# WebsiteForge Unified AI Infrastructure Architecture

## Overview

WebsiteForge uses a single, centralized AI Infrastructure layer built into [ai_service.py](file:///C:/Users/prajw/.gemini/antigravity/scratch/websiteforge/backend/app/services/ai_service.py) that coordinates:

1. **Gemini Multi-Key & Project Quota Manager** ([gemini_key_manager.py](file:///C:/Users/prajw/.gemini/antigravity/scratch/websiteforge/backend/app/services/gemini_key_manager.py))
2. **Gemini Token Budget Controller** ([budget_controller.py](file:///C:/Users/prajw/.gemini/antigravity/scratch/websiteforge/backend/app/services/budget_controller.py))
3. **Intelligent Task-Based Router & Failover Engine** (`AIService`)
4. **Ollama Local/Remote Provider** ([ollama_provider.py](file:///C:/Users/prajw/.gemini/antigravity/scratch/websiteforge/backend/app/services/ollama_provider.py))
5. **AES-256-GCM Secret Storage** ([secret_crypto.py](file:///C:/Users/prajw/.gemini/antigravity/scratch/websiteforge/backend/app/utils/secret_crypto.py))
6. **Admin AI Infrastructure Dashboard** (`/admin/ai-infrastructure`)

All 5 LangGraph agents (`planner`, `builder`, `editor`, `seo_geo`, `tester`) call `AIService.generate_json()` / `AIService.generate_text()`, ensuring zero direct coupling to Gemini or Ollama SDKs.
