import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import config
from core import llama_server


class LlamaVisionServerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.exe = root / "llama-server.exe"
        self.coder = root / "Qwen3-Coder.gguf"
        self.vlm = root / "Qwen2.5-VL-3B-Instruct-Q4_K_M.gguf"
        self.mmproj = root / "mmproj-model-f16.gguf"
        for p in (self.exe, self.coder, self.vlm, self.mmproj):
            p.write_bytes(b"")
        self.patches = [
            patch.object(config, "LLAMA_SERVER_ENABLED", True),
            patch.object(config, "LLAMA_SERVER_EXE", str(self.exe)),
            patch.object(config, "LLAMA_MODEL_PATH", str(self.coder)),
            patch.object(config, "LLAMA_SERVER_ARGS", "--jinja -c 8192"),
            patch.object(config, "LLAMA_START_TIMEOUT_SEC", 5),
            patch.object(config, "LM_STUDIO_HOST", "http://127.0.0.1:8080"),
            patch.object(config, "VISION_LLAMA_ENABLED", True),
            patch.object(config, "VISION_LLAMA_MODEL_PATH", str(self.vlm)),
            patch.object(config, "VISION_LLAMA_MMPROJ", str(self.mmproj)),
            patch.object(config, "VISION_LLAMA_ARGS", "--jinja -c 4096 -ngl 0"),
            patch.object(config, "VISION_LM_HOST", "http://127.0.0.1:8081"),
            patch.object(config, "VISION_MODEL_ID", "qwen2.5-vl-3b-instruct-q4_k_m"),
            patch.object(config, "AGENT_STATE_DIR", root),
            patch.object(llama_server, "LOG_PATH", root / "llama-server.log"),
            patch.object(llama_server, "VISION_LOG_PATH", root / "llama-vision-server.log"),
            patch.object(llama_server, "_kill_with_parent"),
            patch.object(llama_server.atexit, "register"),
            patch.object(llama_server.time, "sleep"),
        ]
        for p in self.patches:
            p.start()
        llama_server._proc = None
        llama_server._vision_proc = None

    def tearDown(self) -> None:
        for p in reversed(self.patches):
            p.stop()
        llama_server._proc = None
        llama_server._vision_proc = None
        self.tmp.cleanup()

    def test_starts_both_servers(self) -> None:
        proc = MagicMock()
        proc.poll.return_value = None

        def health_for(host: str | None = None) -> int | None:
            _ = host
            health_for.n = getattr(health_for, "n", 0) + 1
            if health_for.n <= 6:
                return None
            if health_for.n <= 8:
                return 503
            return 200

        with patch.object(llama_server, "_health_status", side_effect=health_for), patch(
            "subprocess.Popen", return_value=proc
        ) as popen:
            self.assertIsNone(llama_server.ensure_all_running(lambda _m: None))
        self.assertEqual(popen.call_count, 2)
        vision_cmd = popen.call_args_list[1].args[0]
        self.assertIn("--mmproj", vision_cmd)
        self.assertEqual(vision_cmd[vision_cmd.index("--port") + 1], "8081")


if __name__ == "__main__":
    unittest.main()