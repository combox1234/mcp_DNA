import asyncio
import time
import logging
import traceback
from typing import Dict, Any, Optional
from models import MCPRequest, MCPResponse, ModelType, MODEL_CAPABILITIES

logger = logging.getLogger(__name__)

class ModelRouter:
    """
    Router service for handling MCP requests to different models.

    - Supports auto-routing between cheap and expensive backends
    - Collects simple in-memory latency/accuracy metrics per model
    """

    def __init__(self):
        self.model_handlers = {
            ModelType.AIDEN_7B: self._handle_aiden_7b,
            ModelType.CODEGEN: self._handle_codegen,
            ModelType.DEBUGGER: self._handle_debugger,
            # New routing targets
            ModelType.MISTRAL_7B: self._handle_aiden_7b,  # cheap proxy
            ModelType.GPT_4: self._handle_codegen         # expensive proxy
        }

        self.model_profiles: Dict[str, Dict[str, float]] = {
            ModelType.MISTRAL_7B.value: {"cost": 0.002, "latency_est": 0.4, "accuracy": 0.75},
            ModelType.AIDEN_7B.value: {"cost": 0.01, "latency_est": 0.6, "accuracy": 0.82},
            ModelType.CODEGEN.value: {"cost": 0.05, "latency_est": 1.0, "accuracy": 0.90},
            ModelType.GPT_4.value: {"cost": 0.30, "latency_est": 1.6, "accuracy": 0.98},
            ModelType.DEBUGGER.value: {"cost": 0.04, "latency_est": 0.8, "accuracy": 0.92},
        }

        self.metrics_store: Dict[str, Dict[str, Any]] = {}
        for model_name in self.model_profiles.keys():
            self.metrics_store[model_name] = {
                "total_requests": 0,
                "success_count": 0,
                "latencies": [],
                "last_latency": None,
                "accuracy_estimate": self.model_profiles[model_name]["accuracy"],
                "cost_per_request": self.model_profiles[model_name]["cost"]
            }

        self.request_count = 0

    async def route_request(self, request: MCPRequest) -> MCPResponse:
        start_time = time.time()
        self.request_count += 1
        target_model = None
        try:
            if request.context.get("force_model"):
                forced = request.context.get("force_model")
                try:
                    target_model = ModelType(forced)
                except Exception:
                    target_model = None

            if not target_model and "backend" in request.context:
                candidate = request.context["backend"]
                try:
                    target_model = ModelType(candidate)
                except Exception:
                    target_model = None

            if not target_model:
                target_model = self.auto_route(request)

            if target_model not in self.model_handlers:
                raise ValueError(f"Unsupported target model: {target_model}")

            logger.info(f"Routing request {request.request_id} to model {target_model}")
            handler = self.model_handlers[target_model]
            handler_start = time.time()
            response_text = await handler(request)
            latency = time.time() - handler_start

            self._update_metrics(target_model.value, latency, success=True)
            processing_time = time.time() - start_time

            return MCPResponse(
                request_id=request.request_id,
                model=target_model,
                response=response_text,
                metadata={
                    "routed_model": target_model.value,
                    "model_capabilities": MODEL_CAPABILITIES.get(target_model).dict() if MODEL_CAPABILITIES.get(target_model) else {},
                    "input_tokens": len(request.prompt.split()),
                    "output_tokens": len(response_text.split()),
                    "temperature": request.temperature,
                    "max_tokens": request.max_tokens
                },
                processing_time=processing_time,
                success=True
            )

        except Exception as e:
            processing_time = time.time() - start_time
            logger.error(f"Error processing request {request.request_id}: {e}")
            logger.error(traceback.format_exc())
            if target_model:
                self._update_metrics(target_model.value, None, success=False)
            return MCPResponse(
                request_id=request.request_id,
                model=request.model,
                response=f"Error processing request: {str(e)}",
                metadata={
                    "error": str(e),
                    "error_type": type(e).__name__,
                    "traceback": traceback.format_exc()
                },
                processing_time=processing_time,
                success=False
            )

    def auto_route(self, request: MCPRequest) -> ModelType:
        prompt = request.prompt or ""
        ctx = request.context or {}
        tokens = len(prompt.split())
        has_code_block = ("```" in prompt) or ("def " in prompt) or ("class " in prompt) or ("{" in prompt and "}" in prompt)
        wants_explain = any(k in prompt.lower() for k in ["explain", "prove", "optimize", "design", "complex", "detailed", "architecture"])
        required_accuracy = float(ctx.get("required_accuracy", 0.0))

        score = 0.0
        score += min(tokens, 2000) / 2000 * 0.5
        if has_code_block:
            score += 0.15
        if wants_explain:
            score += 0.2
        if request.max_tokens and request.max_tokens > 1024:
            score += 0.15
        score = max(0.0, min(1.0, score))

        logger.debug(f"Auto-routing: tokens={tokens}, score={score:.3f}, required_accuracy={required_accuracy}")

        if required_accuracy and required_accuracy > self.model_profiles[ModelType.MISTRAL_7B.value]["accuracy"]:
            for m in [ModelType.GPT_4, ModelType.CODEGEN, ModelType.AIDEN_7B]:
                if required_accuracy <= self.model_profiles.get(m.value, {}).get("accuracy", 0.0):
                    return m
            return ModelType.GPT_4

        if score < 0.25:
            return ModelType.MISTRAL_7B
        elif score < 0.6:
            if request.model == ModelType.DEBUGGER:
                return ModelType.DEBUGGER
            if request.model == ModelType.CODEGEN:
                return ModelType.CODEGEN
            return ModelType.AIDEN_7B
        else:
            return ModelType.GPT_4

    def _update_metrics(self, model_name: str, latency: Optional[float], success: bool):
        store = self.metrics_store.get(model_name)
        if not store:
            self.metrics_store[model_name] = {
                "total_requests": 0,
                "success_count": 0,
                "latencies": [],
                "last_latency": None,
                "accuracy_estimate": self.model_profiles.get(model_name, {}).get("accuracy", 0.0),
                "cost_per_request": self.model_profiles.get(model_name, {}).get("cost", 0.0)
            }
            store = self.metrics_store[model_name]
        store["total_requests"] += 1
        if success:
            store["success_count"] += 1
        if latency is not None:
            store["last_latency"] = latency
            store["latencies"].append(latency)
            if len(store["latencies"]) > 200:
                store["latencies"].pop(0)

    def get_metrics(self) -> Dict[str, Any]:
        per_model = {}
        for model_name, store in self.metrics_store.items():
            latencies = store.get("latencies", [])
            avg_latency = float(sum(latencies) / len(latencies)) if latencies else 0.0
            success_rate = float(store["success_count"] / store["total_requests"]) if store["total_requests"] > 0 else 0.0
            per_model[model_name] = {
                "model": model_name,
                "total_requests": store["total_requests"],
                "success_rate": round(success_rate, 3),
                "avg_latency_s": round(avg_latency, 4),
                "last_latency_s": round(store.get("last_latency") or 0.0, 4),
                "accuracy_estimate": store.get("accuracy_estimate"),
                "cost_per_request": store.get("cost_per_request")
            }
        overall = {
            "total_routed_requests": self.request_count,
            "models_tracked": list(self.metrics_store.keys())
        }
        return {"overall": overall, "per_model": per_model}

    # --- existing handler stubs ---
    async def _handle_aiden_7b(self, request: MCPRequest) -> str:
        logger.info(f"Processing with AIDEN-7B model: {request.request_id}")
        await asyncio.sleep(0.5)
        language = request.context.get("language", "python")
        if any(k in request.prompt.lower() for k in ["debug", "fix", "error", "bug"]):
            return self._generate_debugging_response(request.prompt, language)
        elif any(k in request.prompt.lower() for k in ["generate", "create", "write"]):
            return self._generate_code_response(request.prompt, language)
        else:
            return self._generate_general_response(request.prompt, language)

    async def _handle_codegen(self, request: MCPRequest) -> str:
        logger.info(f"Processing with CODEGEN model: {request.request_id}")
        await asyncio.sleep(1.0)
        language = request.context.get("language", "python")
        return self._generate_advanced_code_response(request.prompt, language)

    async def _handle_debugger(self, request: MCPRequest) -> str:
        logger.info(f"Processing with DEBUGGER model: {request.request_id}")
        await asyncio.sleep(0.8)
        language = request.context.get("language", "python")
        code_snippet = request.context.get("code", "")
        return self._generate_debugging_analysis(request.prompt, language, code_snippet)

    def _generate_general_response(self, prompt: str, language: str) -> str:
        """Generate a generic AI response."""
        return f"[General Response in {language}] Based on your prompt: {prompt}"

    def _generate_code_response(self, prompt: str, language: str) -> str:
        """Generate a basic code snippet."""
        code = f"# {prompt}\nprint('Hello from {language}!')"
        return f"[Code Generation in {language}]\n{code}"

    def _generate_debugging_response(self, prompt: str, language: str) -> str:
        """Generate a simple debugging suggestion."""
        return f"[Debugging in {language}] I reviewed your prompt and suggest checking variable names and syntax."

    def _generate_advanced_code_response(self, prompt: str, language: str) -> str:
        """Generate a more advanced code snippet."""
        code = f"# Advanced solution for: {prompt}\n" \
               f"def main():\n    print('Advanced {language} code generated')\n\n" \
               f"if __name__ == '__main__':\n    main()"
        return f"[Advanced Code in {language}]\n{code}"

    def _generate_debugging_analysis(self, prompt: str, language: str, code_snippet: str) -> str:
        """Generate an analysis of provided code."""
        return f"[Debug Analysis in {language}] For your code:\n{code_snippet}\n\n" \
               f"Potential issues: check indentation, variable scope, and function calls."

