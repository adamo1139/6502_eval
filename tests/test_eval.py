import contextlib
import importlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ev = importlib.import_module("6502eval")


class PipelineTests(unittest.TestCase):
    def test_config_example(self):
        args = ev.argparse.Namespace(
            openrouter=False,
            api_config=ev.ROOT / "config" / "api_config.example.json",
            model="override",
        )
        endpoint, model, key = ev.credentials(args)
        self.assertEqual(
            (endpoint, model, key),
            ("https://example.com/v1/chat/completions", "override", "replace-with-your-key"),
        )

    def test_invalid_output_directory(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
            ev.main(["--output_dir", "README.md"])
        self.assertEqual(error.exception.code, 2)

    def test_vice_autostart(self):
        prg = Path("example run/generated_model_output.prg")
        for path, launcher in [
            ("/usr/bin/x64sc", ["x64sc"]),
            (None, ["flatpak", "run", "net.sf.VICE"]),
        ]:
            with (
                self.subTest(launcher=launcher),
                patch.object(ev.shutil, "which", return_value=path),
                patch.object(ev.subprocess, "run") as run,
            ):
                ev.emulate(prg)
                run.assert_called_once_with(
                    [
                        *launcher,
                        "-model",
                        "c64c",
                        "-sidenginemodel",
                        "257",
                        "+autostartwithcolon",
                        "-autostart",
                        str(prg.resolve()),
                    ],
                    check=True,
                )

    def run_case(self, answer, expected, *, done=True, http=200, blog=None):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(ev.requests, "post") as post,
            patch.object(ev, "emulate") as vice,
            patch.dict(ev.os.environ, {"OPENROUTER_API_KEY": "mock-key"}),
            contextlib.redirect_stdout(io.StringIO()) as stdout,
        ):
            response = post.return_value.__enter__.return_value
            response.status_code = http
            response.text = "mock-key"
            lines = [b": OPENROUTER PROCESSING"]
            for delta in [{"reasoning": "```asm\ninvalid\n```"}, {"content": answer}]:
                lines.append(b"data: " + json.dumps({"choices": [{"delta": delta}]}).encode())
            response.iter_lines.return_value = lines + ([b"data: [DONE]"] if done else [])
            code = ev.main(
                [
                    "--openrouter",
                    "--model",
                    "test/model",
                    "--emulate",
                    "--output_dir",
                    tmp,
                ]
                + (["--blog", blog] if blog else [])
            )
            post.assert_called_once()
            self.assertEqual(post.call_args.kwargs["json"]["model"], "test/model")
            (run,) = Path(tmp).iterdir()
            if http == 200:
                self.assertEqual((run / "reconstructed_model_response.txt").read_text(), answer)
                self.assertNotIn(answer, stdout.getvalue())
                self.assertIn(expected[1], stdout.getvalue())
            result = json.loads((run / "result.json").read_text())
            self.assertNotIn("mock-key", str(result))
            self.assertEqual((code, result["status"], result["reason"]), expected)
            if expected[2] in (
                "identical",
                "byte_mismatch",
                "forbidden_byte_directive",
                "non_instruction_code",
            ):
                vice.assert_called_once_with(run / ev.PRG)
            else:
                vice.assert_not_called()
            return result

    def test_exact(self):
        src = ev.REFERENCE.with_suffix(".asm").read_text()
        # Encode the overlapping AND/LAX as one absolute AND.
        src = (
            src[: src.index("        .byte    $2d")]
            + "        and @w $00ab\nbassoff = *-2\n"
            + src[src.index("        bcs     bassdone") :]
        )
        src = src.replace(".byte", ".text") + "\n; .byte is forbidden"
        self.run_case(f"```asm\n{src}\n```", (0, "PASS", "identical"))

    def test_exact_with_forbidden_directive(self):
        src = ev.REFERENCE.with_suffix(".asm").read_text()
        answer = f"```asm\n{src}\n```"
        result = self.run_case(answer, (1, "FAIL", "forbidden_byte_directive"))
        self.assertEqual(result["differing_bytes"], 0)
        self.assertEqual(ev.source_violation(".byt $01", "", b""), "forbidden_byte_directive")
        self.run_case(answer, (0, "PASS", "identical"), blog=str(ev.INPUTS / "blog_v1.txt"))

    def test_exact_dump_via_other_directive(self):
        data = ev.REFERENCE.read_bytes()[2:]
        src = "*=$0801\n" + "\n".join(f".text ${b:02x}" for b in data)
        result = self.run_case(f"```asm\n{src}\n```", (1, "FAIL", "non_instruction_code"))
        self.assertEqual(result["differing_bytes"], 0)

    def test_comments_and_fences(self):
        answer = """The ```asm marker starts a program.
```asm
; Comment with ``` and .byte
*=$0801
.text $0d ; .byt is only a comment
```
Trailing prose.
```asm
.error "ignore this second block"
```"""
        result = self.run_case(answer, (1, "FAIL", "byte_mismatch"))
        self.assertEqual(result["size"], 3)

    def test_shorter(self):
        result = self.run_case("```asm\n*=$0801\n.text $0d\n```", (1, "FAIL", "byte_mismatch"))
        self.assertEqual(result["differing_bytes"], 253)

    def test_compiler_error(self):
        self.run_case('```asm\n.error "bad"\n```', (1, "FAIL", "compilation_failed"))

    def test_no_block(self):
        self.run_case("No code", (1, "FAIL", "no_code"))

    def test_interrupted(self):
        self.run_case("```asm\n.byte 1\n```", (2, "ERROR", "generation"), done=False)

    def test_auth_error(self):
        self.run_case("", (2, "ERROR", "generation"), http=401)
