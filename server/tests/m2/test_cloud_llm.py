from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app.contexts.workflow_orchestration.adapters.worker import StageBlocked, WorkflowWorker


def test_deepseek_cloud_adapter_n04_n19_protocol_and_missing_key(monkeypatch) -> None:
    calls = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            size = int(self.headers.get("Content-Length", "0"))
            payload = json.loads(self.rfile.read(size))
            calls.append({"path": self.path, "auth": self.headers.get("Authorization"), "payload": payload})
            system = payload["messages"][0]["content"]
            if "文案助手" in system:
                content = {"title": "云端文案", "narration": "清晨的一杯咖啡，让灵感慢慢醒来。", "hook": "一杯咖啡的灵感", "cta": "收藏并关注", "keywords": ["咖啡", "灵感"]}
            else:
                content = {"strategy": "先取得真实指标，再验证选题", "recommendations": ["明确发布渠道", "一次只测试一个变量"]}
            body = json.dumps({"model": "deepseek-chat-test", "usage": {"prompt_tokens": 10, "completion_tokens": 20}, "choices": [{"message": {"content": json.dumps(content, ensure_ascii=False)}}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    secret = "test-secret-not-real"
    monkeypatch.setenv("DEEPSEEK_API_KEY", secret)
    monkeypatch.setenv("DEEPSEEK_BASE_URL", f"http://127.0.0.1:{server.server_port}")
    monkeypatch.setenv("DEEPSEEK_MODEL", "deepseek-chat-test")
    try:
        worker = WorkflowWorker("pytest-cloud-llm")
        script, artifact, provider = worker._execute({"stage_code": "N04", "run_title": "咖啡短片", "input_json": {"run_input": {"idea": "清晨咖啡灵感"}}})
        assert artifact is None and provider == "deepseek_official_api"
        assert script["engine"] == "deepseek_official_api" and script["generated_by_neural_model"] is True
        assert script["script"]["cta"] == "收藏并关注" and script["model"] == "deepseek-chat-test"
        assert script["external_network"] is True and secret not in json.dumps(script)
        advice, _, _ = worker._execute({"stage_code": "N19", "run_title": "咖啡短片", "input_json": {"run_input": {"metrics": {"views": 0, "engagement": 0}}}})
        assert advice["engine"] == "deepseek_official_api" and len(advice["recommendations"]) == 2
        assert calls[0]["path"] == "/chat/completions" and calls[0]["auth"] == "Bearer " + secret
        assert calls[0]["payload"]["model"] == "deepseek-chat-test" and calls[0]["payload"]["response_format"] == {"type": "json_object"}
        assert "清晨咖啡灵感" in calls[0]["payload"]["messages"][1]["content"]
        monkeypatch.delenv("DEEPSEEK_API_KEY")
        with pytest.raises(StageBlocked, match="cloud_llm_not_configured"):
            worker._execute({"stage_code": "N04", "run_title": "咖啡短片", "input_json": {"run_input": {"idea": "x"}}})
    finally:
        server.shutdown()
        server.server_close()
