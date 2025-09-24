# MCP Server – Dynamic Model Routing with Metrics

## Overview
This MCP Server implementation supports **automatic routing** between cheap and expensive AI models based on prompt complexity.  
It also logs **latency and accuracy metrics** for each model and exposes them via an API endpoint.

### Features
- **Dynamic Routing**  
  - Routes short/simple prompts to cheap models (`mistral-7b`)  
  - Routes complex/high-accuracy prompts to expensive models (`gpt-4`)
- **Auto Complexity Scoring**  
  - Uses token count, code detection, keywords, and required accuracy
- **Metrics Tracking**  
  - Tracks total requests, average latency, last latency, success rate, accuracy estimate, and cost estimate
- **Metrics API Endpoint**  
  - `GET /api/v1/routing/metrics` returns real-time routing statistics
- **Manual Overrides**  
  - Force routing by setting `context.backend` or `context.force_model`

---

## Requirements
- Python 3.9+
- Dependencies from `requirements.txt`
- FastAPI + Uvicorn

---

## Installation
```bash
git clone <your-repo-url>
cd MCP_SERVER
pip install -r requirements.txt

Execution   

1. Start the MCP Server

python start_server.py
Server starts on: http://localhost:8000

2. Run a Simple Query (Cheap Model – Mistral)

PowerShell:

Invoke-RestMethod -Uri "http://localhost:8000/mcp" `
  -Method POST `
  -Headers @{ "Content-Type" = "application/json"; "X-API-Key" = "mcp-key-dev-123" } `
  -Body '{
    "model": "aiden-7b",
    "prompt": "What is WWE?",
    "context": { "language": "python" }
  }'


Expected output:

{
  "model": "mistral-7b",
  "metadata": { "routed_model": "mistral-7b" },
  "response": "[General Response in python] Based on your prompt: What is WWE?"
}

3. Run a Complex Query (Expensive Model – GPT-4)

PowerShell:

Invoke-RestMethod -Uri "http://localhost:8000/mcp" `
  -Method POST `
  -Headers @{ "Content-Type" = "application/json"; "X-API-Key" = "mcp-key-dev-123" } `
  -Body '{
    "model": "aiden-7b",
    "prompt": "Design a distributed system for real-time multiplayer gaming with global server regions and failover. Explain tradeoffs in consistency, latency, and cost.",
    "context": { "language": "python", "required_accuracy": 0.95 }
  }'

Expected output:

{
  "model": "gpt-4",
  "metadata": { "routed_model": "gpt-4" },
  "response": "[Advanced Code in python] ..."
}


4. View Metrics

PowerShell:

Invoke-RestMethod -Uri "http://localhost:8000/api/v1/routing/metrics" `
  -Method GET `
  -Headers @{ "X-API-Key" = "mcp-key-dev-123" } | ConvertTo-Json -Depth 5

Example output:

{
  "overall": {
    "total_routed_requests": 2,
    "models_tracked": ["mistral-7b", "aiden-7b", "codegen", "gpt-4", "debugger"]
  },
  "per_model": {
    "mistral-7b": {
      "total_requests": 1,
      "success_rate": 1.0,
      "avg_latency_s": 0.5093
    },
    "gpt-4": {
      "total_requests": 1,
      "success_rate": 1.0,
      "avg_latency_s": 1.0475
    }
  }
}

How Routing Works
Complexity Scoring:
Token length contributes up to 0.5 score
Code detection adds 0.15
Keywords (explain, prove, design, etc.) add 0.2
Large max tokens (>1024) add 0.15

Model Decision:
Score < 0.25 → mistral-7b (cheap)
Score < 0.6 → aiden-7b or codegen (balanced)
Score >= 0.6 → gpt-4 (expensive)
required_accuracy in context can force higher models

Notes:
This setup uses mock response generators for demonstration.
Replace _generate_* methods with real model API calls in production.
Metrics are stored in-memory; for persistence, integrate with Redis or a database.
The routing logic can be easily extended with a trained classifier for better accuracy.

Development Notes:
Files Changed for Dynamic Routing Feature:

services.py
    Added extended ModelRouter with auto_route() logic, metrics tracking, and model profiles.
    Added _generate_* helper methods for mock responses.

models.py
    Added new ModelType values: MISTRAL_7B, GPT_4.
    Added Pydantic models for metrics output.

main.py
    Added /api/v1/routing/metrics endpoint.




