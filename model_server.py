"""Hugging Face model server with Ollama-compatible API.

Replaces the need for a separate Ollama process. Runs models directly from
Hugging Face using the transformers library.

Usage:
    python model_server.py

This starts an HTTP server on port 11434 by default (matching Ollama's port)
so the existing SpeechOS code works without modification.

Supports:
    - Text generation models (for planner/agent)
    - Vision-language models (for screen analysis)
    - Model downloading and caching from Hugging Face
    - JSON format mode for structured output
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import os
import sys
import time
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse


# =============================================================================
# Configuration
# =============================================================================

HOST = os.environ.get("MODEL_SERVER_HOST", "127.0.0.1")
PORT = int(os.environ.get("MODEL_SERVER_PORT", "11434"))

# Default models (Hugging Face model IDs)
DEFAULT_TEXT_MODEL = os.environ.get(
    "MODEL_SERVER_TEXT_MODEL", "HuggingFaceTB/SmolLM2-1.7B-Instruct"
)
DEFAULT_VISION_MODEL = os.environ.get(
    "MODEL_SERVER_VISION_MODEL", "llava-hf/llava-1.5-7b-hf"
)

# Cache directory for downloaded models
CACHE_DIR = os.environ.get("MODEL_SERVER_CACHE", os.path.expanduser("~/.cache/speechos/models"))


# =============================================================================
# Model Manager
# =============================================================================

class ModelManager:
    """Manages loading, caching, and inference of Hugging Face models."""

    def __init__(self):
        self._text_model = None
        self._text_tokenizer = None
        self._text_model_id = None
        
        self._vision_model = None
        self._vision_processor = None
        self._vision_model_id = None
        
        self._lock = threading.Lock()

    def load_text_model(self, model_id: str) -> None:
        """Load a text generation model from Hugging Face."""
        if self._text_model_id == model_id and self._text_model is not None:
            return  # Already loaded

        print(f"[Model] Loading text model: {model_id}")
        sys.stdout.flush()
        
        try:
            from transformers import AutoModelForCausalLM, AutoTokenizer
            import torch
            
            tokenizer = AutoTokenizer.from_pretrained(
                model_id, cache_dir=CACHE_DIR, trust_remote_code=True
            )
            
            # Use appropriate device
            device = "mps" if _is_macos_apple_silicon() else "cpu"
            
            model = AutoModelForCausalLM.from_pretrained(
                model_id,
                cache_dir=CACHE_DIR,
                trust_remote_code=True,
                torch_dtype=torch.float16 if device == "mps" else torch.float32,
                device_map="auto" if device != "cpu" else None,
            )
            
            if device == "cpu":
                model = model.to("cpu")
            elif device == "mps":
                model = model.to("mps")
            
            self._text_model = model
            self._text_tokenizer = tokenizer
            self._text_model_id = model_id
            
            print(f"[Model] Text model '{model_id}' loaded successfully on {device}")
            sys.stdout.flush()
            
        except Exception as e:
            print(f"[Model] Failed to load text model '{model_id}': {e}")
            sys.stdout.flush()
            raise

    def load_vision_model(self, model_id: str) -> None:
        """Load a vision-language model from Hugging Face."""
        if self._vision_model_id == model_id and self._vision_model is not None:
            return  # Already loaded

        print(f"[Model] Loading vision model: {model_id}")
        sys.stdout.flush()
        
        try:
            from transformers import (
                AutoModelForVision2Seq, AutoProcessor, AutoTokenizer
            )
            import torch
            
            processor = AutoProcessor.from_pretrained(
                model_id, cache_dir=CACHE_DIR, trust_remote_code=True
            )
            
            device = "mps" if _is_macos_apple_silicon() else "cpu"
            
            model = AutoModelForVision2Seq.from_pretrained(
                model_id,
                cache_dir=CACHE_DIR,
                trust_remote_code=True,
                torch_dtype=torch.float16 if device == "mps" else torch.float32,
                device_map="auto" if device != "cpu" else None,
            )
            
            if device == "cpu":
                model = model.to("cpu")
            elif device == "mps":
                model = model.to("mps")
            
            self._vision_model = model
            self._vision_processor = processor
            self._vision_model_id = model_id
            
            print(f"[Model] Vision model '{model_id}' loaded successfully on {device}")
            sys.stdout.flush()
            
        except Exception as e:
            print(f"[Model] Failed to load vision model '{model_id}': {e}")
            sys.stdout.flush()
            raise

    def generate_text(
        self,
        model_id: str,
        messages: List[Dict[str, Any]],
        *,
        max_tokens: int = 512,
        temperature: float = 0.1,
        format_json: bool = False,
        timeout: int = 30,
    ) -> str:
        """Generate text from a text-only model.
        
        Args:
            model_id: Hugging Face model ID to use.
            messages: List of message dicts with 'role' and 'content'.
            max_tokens: Maximum tokens to generate.
            temperature: Sampling temperature.
            format_json: If True, encourage JSON output.
            timeout: Generation timeout in seconds.
        
        Returns:
            Generated text content.
        """
        with self._lock:
            if self._text_model is None or self._text_model_id != model_id:
                self.load_text_model(model_id)
        
        # Apply chat template
        if self._text_tokenizer.chat_template:
            prompt = self._text_tokenizer.apply_chat_template(
                messages, tokenize=False, add_generation_prompt=True
            )
        else:
            # Fallback: simple formatting
            prompt = ""
            for msg in messages:
                role = msg.get("role", "user")
                content = msg.get("content", "")
                if role == "system":
                    prompt += f"System: {content}\n"
                elif role == "user":
                    prompt += f"User: {content}\n"
                elif role == "assistant":
                    prompt += f"Assistant: {content}\n"
            prompt += "Assistant: "
        
        if format_json:
            prompt += "\nRespond with valid JSON only.\n"
        
        import torch
        
        inputs = self._text_tokenizer(prompt, return_tensors="pt", truncation=True)
        inputs = {k: v.to(self._text_model.device) for k, v in inputs.items()}
        
        with torch.no_grad():
            outputs = self._text_model.generate(
                **inputs,
                max_new_tokens=max_tokens,
                temperature=temperature,
                do_sample=temperature > 0,
                pad_token_id=self._text_tokenizer.eos_token_id,
                eos_token_id=self._text_tokenizer.eos_token_id,
            )
        
        generated = outputs[0][inputs["input_ids"].shape[1]:]
        return self._text_tokenizer.decode(generated, skip_special_tokens=True)

    def generate_vision(
        self,
        model_id: str,
        images_base64: List[str],
        prompt: str,
        *,
        max_tokens: int = 256,
        temperature: float = 0.1,
        timeout: int = 60,
    ) -> str:
        """Generate text from a vision-language model.
        
        Args:
            model_id: Hugging Face model ID to use.
            images_base64: List of base64-encoded images.
            prompt: Text prompt.
            max_tokens: Maximum tokens to generate.
            temperature: Sampling temperature.
            timeout: Generation timeout in seconds.
        
        Returns:
            Generated text content.
        """
        with self._lock:
            if self._vision_model is None or self._vision_model_id != model_id:
                self.load_vision_model(model_id)
        
        from PIL import Image
        
        # Decode base64 images
        pil_images = []
        for b64_str in images_base64:
            image_data = base64.b64decode(b64_str)
            pil_image = Image.open(io.BytesIO(image_data))
            pil_images.append(pil_image)
        
        import torch
        
        # Process inputs
        inputs = self._vision_processor(
            text=prompt,
            images=pil_images,
            return_tensors="pt",
            padding=True,
        )
        inputs = {k: v.to(self._vision_model.device) for k, v in inputs.items()}
        
        with torch.no_grad():
            outputs = self._vision_model.generate(
                **inputs,
                max_new_tokens=max_tokens,
                temperature=temperature,
                do_sample=temperature > 0,
            )
        
        return self._vision_processor.decode(
            outputs[0], skip_special_tokens=True
        )

    def is_model_loaded(self, model_id: str) -> bool:
        """Check if a model is currently loaded."""
        return (
            (self._text_model_id == model_id and self._text_model is not None)
            or (self._vision_model_id == model_id and self._vision_model is not None)
        )

    def unload_all(self) -> None:
        """Unload all models to free memory."""
        self._text_model = None
        self._text_tokenizer = None
        self._text_model_id = None
        self._vision_model = None
        self._vision_processor = None
        self._vision_model_id = None
        import gc
        gc.collect()
        print("[Model] All models unloaded")
        sys.stdout.flush()


# Global model manager
_model_manager = ModelManager()


def _is_macos_apple_silicon() -> bool:
    """Check if running on Apple Silicon Mac."""
    import platform
    if platform.system() != "Darwin":
        return False
    try:
        import subprocess
        result = subprocess.run(
            ["sysctl", "-n", "machdep.cpu.brand_string"],
            capture_output=True, text=True, check=False,
        )
        return "Apple" in result.stdout
    except:
        return False


# =============================================================================
# Helpers for model ID resolution
# =============================================================================

# Map short Ollama-style names to Hugging Face model IDs
MODEL_ALIASES = {
    # Text models
    "llama3.2:1b": "meta-llama/Llama-3.2-1B-Instruct",
    "llama3.2:3b": "meta-llama/Llama-3.2-3B-Instruct",
    "qwen2.5:1.5b-instruct": "Qwen/Qwen2.5-1.5B-Instruct",
    "qwen2.5:0.5b-instruct": "Qwen/Qwen2.5-0.5B-Instruct",
    "smollm2:1.7b": "HuggingFaceTB/SmolLM2-1.7B-Instruct",
    "smollm2:360m": "HuggingFaceTB/SmolLM2-360M-Instruct",
    "gemma2:2b": "google/gemma-2-2b-it",
    "phi3:mini": "microsoft/Phi-3-mini-4k-instruct",
    
    # Vision models
    "llava:7b": "llava-hf/llava-1.5-7b-hf",
    "llava:13b": "llava-hf/llava-1.5-13b-hf",
    "qwen2.5vl:7b": "Qwen/Qwen2.5-VL-7B-Instruct",
    "qwen2.5vl:3b": "Qwen/Qwen2.5-VL-3B-Instruct",
}


def resolve_model_id(name: str) -> str:
    """Resolve a model name to a Hugging Face model ID."""
    name = name.strip()
    
    # Check aliases first
    if name in MODEL_ALIASES:
        return MODEL_ALIASES[name]
    
    # Check if it has a colon (likely Ollama-style name)
    if ":" in name:
        base = name.split(":")[0]
        if base in MODEL_ALIASES:
            return MODEL_ALIASES[base]
    
    # Assume it's already a Hugging Face model ID
    return name


# =============================================================================
# HTTP Request Handler
# =============================================================================

class ModelServerHandler(BaseHTTPRequestHandler):
    """HTTP request handler with Ollama-compatible API."""

    def log_message(self, format, *args):
        """Override to use stderr and avoid polluting stdout."""
        print(f"[Server] {args[0]} {args[1]} {args[2]}", file=sys.stderr)

    def _send_json(self, data: Any, status: int = 200):
        """Send a JSON response."""
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(json.dumps(data).encode("utf-8"))

    def _read_body(self) -> bytes:
        """Read the request body."""
        content_length = int(self.headers.get("Content-Length", 0))
        if content_length > 0:
            return self.rfile.read(content_length)
        return b""

    def _get_model_id_from_request(self, body: dict) -> str:
        """Extract and resolve the model ID from a request body."""
        model_name = body.get("model", DEFAULT_TEXT_MODEL)
        return resolve_model_id(model_name)

    def _is_text_model(self, model_id: str) -> bool:
        """Check if a model ID is a text-only model (not vision)."""
        vision_keywords = ["llava", "vision", "vl", "vlm"]
        model_lower = model_id.lower()
        return not any(kw in model_lower for kw in vision_keywords)

    # ---- Routes ----

    def do_OPTIONS(self):
        """Handle CORS preflight requests."""
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        """Handle GET requests."""
        parsed = urlparse(self.path)

        if parsed.path == "/api/tags":
            self._handle_list_models()
        elif parsed.path == "/":
            self._handle_root()
        else:
            self._send_json({"error": "Not found"}, 404)

    def do_POST(self):
        """Handle POST requests."""
        parsed = urlparse(self.path)

        if parsed.path == "/api/chat":
            self._handle_chat()
        elif parsed.path == "/api/generate":
            self._handle_generate()
        else:
            self._send_json({"error": "Not found"}, 404)

    # ---- API Handlers ----

    def _handle_root(self):
        """Handle GET / - server info."""
        self._send_json({
            "server": "SpeechOS Model Server",
            "version": "0.1.0",
            "backend": "transformers",
            "models": list(MODEL_ALIASES.keys()),
        })

    def _handle_list_models(self):
        """Handle GET /api/tags - list available models."""
        models = []
        
        # Add pre-configured aliases
        for alias, hf_id in MODEL_ALIASES.items():
            models.append({
                "name": alias,
                "model": hf_id,
                "modified_at": "",
                "size": "",
            })
        
        # Add currently loaded models
        if _model_manager._text_model_id:
            models.append({
                "name": _model_manager._text_model_id,
                "model": _model_manager._text_model_id,
                "loaded": True,
            })
        if _model_manager._vision_model_id:
            models.append({
                "name": _model_manager._vision_model_id,
                "model": _model_manager._vision_model_id,
                "loaded": True,
            })
        
        self._send_json({"models": models})

    def _handle_chat(self):
        """Handle POST /api/chat - chat completion (main endpoint)."""
        body = json.loads(self._read_body())
        model_id = self._get_model_id_from_request(body)
        messages = body.get("messages", [])
        stream = body.get("stream", False)
        format_json = body.get("format") == "json"
        options = body.get("options", {})
        
        timeout = options.get("timeout", 60)
        temperature = options.get("temperature", 0.1)
        max_tokens = options.get("num_predict", 512)

        # Check if there are images in the messages
        has_images = any(
            "images" in msg and msg.get("images")
            for msg in messages
        )

        if has_images:
            # Vision model request
            self._handle_vision_chat(model_id, messages, timeout, temperature, max_tokens)
        else:
            # Text-only request
            self._handle_text_chat(model_id, messages, stream, format_json, timeout, temperature, max_tokens)

    def _handle_text_chat(self, model_id, messages, stream, format_json, timeout, temperature, max_tokens):
        """Handle text-only chat request."""
        start_time = time.time()
        
        try:
            content = _model_manager.generate_text(
                model_id=model_id,
                messages=messages,
                max_tokens=max_tokens,
                temperature=temperature,
                format_json=format_json,
                timeout=timeout,
            )
            
            elapsed = (time.time() - start_time) * 1000
            
            if stream:
                # Send streaming response (single chunk for simplicity)
                chunk = {
                    "model": model_id,
                    "message": {"role": "assistant", "content": content},
                    "done": True,
                    "total_duration": int(elapsed * 1000),
                    "load_duration": 0,
                    "prompt_eval_count": 0,
                    "eval_count": 0,
                }
                self.send_response(200)
                self.send_header("Content-Type", "application/x-ndjson")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                self.wfile.write((json.dumps(chunk) + "\n").encode("utf-8"))
            else:
                response = {
                    "model": model_id,
                    "message": {"role": "assistant", "content": content},
                    "done": True,
                    "total_duration": int(elapsed * 1000),
                }
                self._send_json(response)
                
        except Exception as e:
            error_msg = f"Model inference failed: {e}"
            print(f"[Server] Error: {error_msg}", file=sys.stderr)
            self._send_json({"error": error_msg, "done": True}, 500)

    def _handle_vision_chat(self, model_id, messages, timeout, temperature, max_tokens):
        """Handle vision/chat request with images."""
        # Extract prompt and images from the last user message
        prompt = ""
        images = []
        
        for msg in messages:
            if msg.get("role") == "user":
                content = msg.get("content", "")
                images = msg.get("images", [])
                prompt = content
                # If content is a list (multimodal message format), extract text
                if isinstance(content, list):
                    prompt = " ".join(
                        item.get("text", "") for item in content
                        if isinstance(item, dict) and "text" in item
                    )
        
        if not prompt:
            prompt = "Describe what you see in this image."
        
        start_time = time.time()
        
        try:
            content = _model_manager.generate_vision(
                model_id=model_id,
                images_base64=images,
                prompt=prompt,
                max_tokens=max_tokens,
                temperature=temperature,
                timeout=timeout,
            )
            
            elapsed = (time.time() - start_time) * 1000
            
            # Strip the prompt from the response if the model echoes it
            if content.startswith(prompt[:50]):
                content = content[len(prompt):].strip()
            
            response = {
                "model": model_id,
                "message": {"role": "assistant", "content": content},
                "done": True,
                "total_duration": int(elapsed * 1000),
            }
            self._send_json(response)
            
        except Exception as e:
            error_msg = f"Vision model inference failed: {e}"
            print(f"[Server] Error: {error_msg}", file=sys.stderr)
            self._send_json({"error": error_msg, "done": True}, 500)

    def _handle_generate(self):
        """Handle POST /api/generate - simple text completion."""
        body = json.loads(self._read_body())
        model_id = self._get_model_id_from_request(body)
        prompt = body.get("prompt", body.get("content", ""))
        system = body.get("system", "")
        stream = body.get("stream", False)
        format_json = body.get("format") == "json"
        options = body.get("options", {})
        
        timeout = options.get("timeout", 60)
        temperature = options.get("temperature", 0.1)
        max_tokens = options.get("num_predict", 512)
        
        # Build messages
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        
        start_time = time.time()
        
        try:
            content = _model_manager.generate_text(
                model_id=model_id,
                messages=messages,
                max_tokens=max_tokens,
                temperature=temperature,
                format_json=format_json,
                timeout=timeout,
            )
            
            elapsed = (time.time() - start_time) * 1000
            
            if stream:
                chunk = {
                    "model": model_id,
                    "response": content,
                    "done": True,
                    "total_duration": int(elapsed * 1000),
                }
                self.send_response(200)
                self.send_header("Content-Type", "application/x-ndjson")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                self.wfile.write((json.dumps(chunk) + "\n").encode("utf-8"))
            else:
                response = {
                    "model": model_id,
                    "response": content,
                    "done": True,
                    "total_duration": int(elapsed * 1000),
                }
                self._send_json(response)
                
        except Exception as e:
            error_msg = f"Generation failed: {e}"
            print(f"[Server] Error: {error_msg}", file=sys.stderr)
            self._send_json({"error": error_msg, "done": True}, 500)


# =============================================================================
# Server Runner
# =============================================================================

def _warn_about_transformers():
    """Print a warning if transformers is not installed."""
    try:
        import transformers  # noqa: F401
        import torch  # noqa: F401
        from PIL import Image  # noqa: F401
    except ImportError as e:
        print(f"Error: {e}")
        print()
        print("Missing required dependencies. Install with:")
        print()
        print("  pip install transformers torch pillow accelerate")
        print()
        print("For Apple Silicon Macs, also install:")
        print("  pip install torch torchvision torchaudio --index-url")
        print("  https://download.pytorch.org/whl/nightly/cpu")
        print()
        sys.exit(1)


def parse_args():
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Hugging Face model server with Ollama-compatible API"
    )
    parser.add_argument(
        "--host", default=HOST,
        help=f"Host to bind to (default: {HOST})"
    )
    parser.add_argument(
        "--port", type=int, default=PORT,
        help=f"Port to bind to (default: {PORT})"
    )
    parser.add_argument(
        "--text-model", default=DEFAULT_TEXT_MODEL,
        help=f"Default text model (default: {DEFAULT_TEXT_MODEL})"
    )
    parser.add_argument(
        "--vision-model", default=DEFAULT_VISION_MODEL,
        help=f"Default vision model (default: {DEFAULT_VISION_MODEL})"
    )
    parser.add_argument(
        "--preload-text", action="store_true",
        help="Preload the text model on startup"
    )
    parser.add_argument(
        "--preload-vision", action="store_true",
        help="Preload the vision model on startup"
    )
    parser.add_argument(
        "--list-models", action="store_true",
        help="List available model aliases and exit"
    )
    return parser.parse_args()


def main():
    """Main entry point."""
    args = parse_args()
    
    # Handle --list-models flag
    if args.list_models:
        print("Available model aliases:")
        print()
        print("  Text Models:")
        for alias, hf_id in MODEL_ALIASES.items():
            if not any(kw in hf_id.lower() for kw in ["llava", "vision", "vl"]):
                print(f"    {alias:25s} → {hf_id}")
        print()
        print("  Vision Models:")
        for alias, hf_id in MODEL_ALIASES.items():
            if any(kw in hf_id.lower() for kw in ["llava", "vl"]):
                print(f"    {alias:25s} → {hf_id}")
        print()
        print("You can also use any Hugging Face model ID directly.")
        return
    
    # Check dependencies
    _warn_about_transformers()
    
    # Set environment variables for the existing SpeechOS code
    os.environ.setdefault("OLLAMA_HOST", f"http://{args.host}:{args.port}")
    
    # Preload models if requested
    if args.preload_text:
        print(f"[Startup] Preloading text model: {args.text_model}")
        sys.stdout.flush()
        _model_manager.load_text_model(resolve_model_id(args.text_model))
    
    if args.preload_vision:
        print(f"[Startup] Preloading vision model: {args.vision_model}")
        sys.stdout.flush()
        _model_manager.load_vision_model(resolve_model_id(args.vision_model))
    
    # Create and start the server
    server = HTTPServer((args.host, args.port), ModelServerHandler)
    
    print(f"\n{'='*60}")
    print(f"  SpeechOS Model Server")
    print(f"{'='*60}")
    print(f"  API:      http://{args.host}:{args.port}")
    print(f"  Text:     {args.text_model}")
    print(f"  Vision:   {args.vision_model}")
    print(f"  Backend:  transformers")
    print(f"{'='*60}\n")
    print(f"Run SpeechOS as usual (it connects to this server automatically)")
    print(f"or test with: curl http://{args.host}:{args.port}/api/tags")
    sys.stdout.flush()
    
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[Server] Shutting down...")
        server.shutdown()
        _model_manager.unload_all()
        print("[Server] Goodbye.")


if __name__ == "__main__":
    main()