#!/usr/bin/env python3
"""Offline isolated tests for tools/rgx/rgx.py (search, scoping, 6 ecosystems, safety, atomic undo)."""

from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RGX = ROOT / "tools" / "rgx" / "rgx.py"
PY = sys.executable


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="rgx tests ") as tmp:
        home = Path(tmp).resolve()
        state_dir = home / ".rgx-state"
        env = dict(
            os.environ,
            HOME=str(home),
            RGX_STATE_DIR=str(state_dir),
            GIT_CONFIG_NOSYSTEM="1",
            PYTHONDONTWRITEBYTECODE="1",
            PYTHONUTF8="1",
            NO_COLOR="1",
        )

        def run(*args: str, fail: bool = False, cwd: Path = home) -> subprocess.CompletedProcess:
            p = subprocess.run(
                [PY, str(RGX), *args],
                cwd=str(cwd),
                env=env,
                capture_output=True,
                text=True,
                timeout=60,
            )
            if "Traceback" in p.stderr:
                raise AssertionError(f"Traceback in stderr for {args}:\n{p.stderr}")
            if bool(p.returncode) != fail:
                raise AssertionError(
                    f"Expected fail={fail}, got rc={p.returncode} for {args}\nSTDOUT:\n{p.stdout}\nSTDERR:\n{p.stderr}"
                )
            return p

        def run_json(*args: str, fail: bool = False, cwd: Path = home) -> dict:
            p = run(*args, "--json", fail=fail, cwd=cwd)
            return json.loads(p.stdout)

        # 1. Version check
        assert run("--version").stdout.strip() == "rgx 1.1.0"

        # Build synthetic multi-ecosystem workspace inside disposable HOME
        ws = home / "workspace"
        ws.mkdir()

        # Kotlin / Android + Gradle module
        kt_billing = ws / "android" / "feature" / "billing" / "src" / "main" / "kotlin" / "com" / "acme" / "billing"
        kt_billing.mkdir(parents=True)
        (ws / "android" / "feature" / "billing" / "build.gradle.kts").write_text("plugins {}\n", encoding="utf-8")
        (kt_billing / "UserProfileRepo.kt").write_text(
            "package com.acme.billing\n\n"
            "class UserProfileRepo {\n"
            "    // userProfile comment should optionally skip\n"
            "    fun load(userProfileId: String): String {\n"
            "        val user_profile = \"https://example.invalid/user-profile/$userProfileId\"\n"
            "        val USER_PROFILE = user_profile\n"
            "        return USER_PROFILE\n"
            "    }\n"
            "}\n",
            encoding="utf-8",
        )
        kt_app = ws / "android" / "app" / "src" / "main" / "kotlin" / "com" / "acme" / "app"
        kt_app.mkdir(parents=True)
        (kt_app / "Screen.kt").write_text(
            "package com.acme.app\n"
            "import com.acme.billing.UserProfileRepo\n\n"
            "fun render(r: UserProfileRepo) = r.load(\"1\")\n",
            encoding="utf-8",
        )

        # Swift / iOS (SwiftPM)
        swift_src = ws / "ios" / "Sources" / "BillingKit"
        swift_src.mkdir(parents=True)
        (ws / "ios" / "Package.swift").write_text("// swift-tools-version:5.9\n", encoding="utf-8")
        (swift_src / "BillingClient.swift").write_text(
            "import Foundation\n\n"
            "public struct BillingClient {\n"
            "    public func chargeToken() -> String {\n"
            "        return \"swift_token_v1\"\n"
            "    }\n"
            "}\n",
            encoding="utf-8",
        )
        swift_app = ws / "ios" / "App"
        swift_app.mkdir(parents=True)
        (swift_app / "View.swift").write_text(
            "@testable import BillingKit\n"
            "func runView() { _ = BillingClient().chargeToken() }\n",
            encoding="utf-8",
        )

        # Python package
        py_pkg = ws / "pyproj" / "billing" / "invoices"
        py_pkg.mkdir(parents=True)
        (ws / "pyproj" / "pyproject.toml").write_text('[project]\nname = "py-billing"\n', encoding="utf-8")
        (ws / "pyproj" / "billing" / "__init__.py").write_text("", encoding="utf-8")
        (py_pkg / "__init__.py").write_text("", encoding="utf-8")
        (py_pkg / "calc.py").write_text(
            "def compute_total(amount):\n"
            "    # token_marker in comment\n"
            "    return amount  # token_marker inline\n",
            encoding="utf-8",
        )
        (ws / "pyproj" / "caller.py").write_text(
            "from billing.invoices import compute_total\n"
            "VAL = compute_total(10)\n",
            encoding="utf-8",
        )

        # TypeScript / JS package
        ts_pkg = ws / "web" / "packages" / "billing-ui"
        ts_pkg.mkdir(parents=True)
        (ts_pkg / "package.json").write_text('{"name": "@acme/billing-ui"}\n', encoding="utf-8")
        (ts_pkg / "index.ts").write_text(
            "export function formatPrice(n: number): string {\n"
            "  return `USD ${n}`;\n"
            "}\n",
            encoding="utf-8",
        )
        (ws / "web" / "app.ts").write_text(
            "import { formatPrice } from '@acme/billing-ui';\n"
            "console.log(formatPrice(5));\n",
            encoding="utf-8",
        )

        # Rust crate
        rs_pkg = ws / "rust" / "billing-core" / "src"
        rs_pkg.mkdir(parents=True)
        (ws / "rust" / "billing-core" / "Cargo.toml").write_text('[package]\nname = "billing-core"\n', encoding="utf-8")
        (rs_pkg / "lib.rs").write_text(
            "pub fn calc_tax(x: i32) -> i32 {\n"
            "    x + 1\n"
            "}\n",
            encoding="utf-8",
        )

        # Go package
        go_pkg = ws / "go" / "billing"
        go_pkg.mkdir(parents=True)
        (ws / "go" / "go.mod").write_text("module example.invalid/acme/billing\n", encoding="utf-8")
        (go_pkg / "bill.go").write_text(
            "package billing\n\n"
            "func Charge() string {\n"
            "    return \"go_ok\"\n"
            "}\n",
            encoding="utf-8",
        )

        # Multi-path specific filename scenario (service-a, service-b, service-c)
        for svc in ("service-a", "service-b", "service-c"):
            d = ws / svc
            d.mkdir()
            (d / "Config.kt").write_text(
                "object Config {\n"
                "    const val ENDPOINT = \"https://old.example.invalid/v1\"\n"
                "    const val REGEX_LIT = \"a.b(c)\"\n"
                "}\n",
                encoding="utf-8",
            )
            (d / "Other.kt").write_text(
                "const val ENDPOINT = \"https://old.example.invalid/v1\"\n",
                encoding="utf-8",
            )

        # Binary file & CRLF + BOM + executable file
        (ws / "service-a" / "blob.bin").write_bytes(b"\x00\x01old.example.invalid\x00\xff")
        crlf_file = ws / "service-a" / "script.sh"
        crlf_file.write_bytes(b"\xef\xbb\xbf#!/bin/sh\r\necho id valid id\r\n")
        os.chmod(crlf_file, 0o755)

        # Home noisy cache + sensitive dirs for safety tests
        (home / "Library" / "Caches" / "noisy").mkdir(parents=True)
        (home / "Library" / "Caches" / "noisy" / "CachedBilling.txt").write_text("cached\n", encoding="utf-8")
        (home / ".ssh").mkdir(parents=True)
        (home / ".ssh" / "config").write_text("Host old-host\n", encoding="utf-8")

        # 2. Test `rgx files` (with rg AND with --no-rg fallback)
        for extra in ((), ("--no-rg",)):
            f_res = run_json("files", "*Billing*", "--in", str(ws), *extra)
            names = {Path(x["path"]).name for x in f_res["files"]}
            assert "BillingClient.swift" in names
            assert len(f_res["files"]) >= 1

        # --home prunes Library/Caches by default, includes with --all
        h_default = run_json("files", "*CachedBilling*", "--home", fail=True)
        assert h_default["count"] == 0
        h_all = run_json("files", "*CachedBilling*", "--home", "--all")
        assert h_all["count"] == 1

        # 3. Test `rgx find`: literal metachars, --word, --lines, --skip-comments, enclosing symbols, --no-rg
        for extra in ((), ("--no-rg",)):
            lit = run_json("find", "a.b(c)", "--in", str(ws / "service-a" / "Config.kt"), *extra)
            assert lit["total_matches"] == 1
            assert lit["matches"][0]["line"] == 3

            sym_kt = run_json("find", "user_profile", "--in", str(kt_billing / "UserProfileRepo.kt"), *extra)
            assert sym_kt["matches"][0]["symbol"] == "fun load"

            sym_sw = run_json("find", "swift_token_v1", "--in", str(swift_src / "BillingClient.swift"), *extra)
            assert sym_sw["matches"][0]["symbol"] == "func chargeToken"

            sym_py = run_json("find", "amount", "--in", str(py_pkg / "calc.py"), "--lines", "3:3", *extra)
            assert sym_py["total_matches"] == 1 and sym_py["matches"][0]["symbol"] == "def compute_total"

            sym_ts = run_json("find", "USD", "--in", str(ts_pkg / "index.ts"), *extra)
            assert sym_ts["matches"][0]["symbol"] == "function formatPrice"

            sym_rs = run_json("find", "x + 1", "--in", str(rs_pkg / "lib.rs"), *extra)
            assert sym_rs["matches"][0]["symbol"] == "fn calc_tax"

            sym_go = run_json("find", "go_ok", "--in", str(go_pkg / "bill.go"), *extra)
            assert sym_go["matches"][0]["symbol"] == "func Charge"

            # Comment skip vs include
            with_c = run_json("find", "token_marker", "--in", str(py_pkg / "calc.py"), *extra)
            assert with_c["total_matches"] == 2
            no_c = run_json("find", "token_marker", "--in", str(py_pkg / "calc.py"), "--skip-comments", fail=True, *extra)
            assert no_c["total_matches"] == 0

        # 4. Test 6-ecosystem --package and --module scoping
        pkg_kt = run_json("find", "UserProfileRepo", "--in", str(ws), "--package", "com.acme.billing")
        assert pkg_kt["total_files"] == 1
        pkg_kt_imp = run_json("find", "UserProfileRepo", "--in", str(ws), "--package", "com.acme.billing", "--with-importers")
        assert pkg_kt_imp["total_files"] == 2

        mod_gradle = run_json("find", "UserProfileRepo", "--in", str(ws / "android"), "--module", ":feature:billing")
        assert mod_gradle["total_files"] == 1

        mod_swift = run_json("find", "BillingClient", "--in", str(ws / "ios"), "--module", "BillingKit")
        assert mod_swift["total_files"] == 1
        pkg_swift_imp = run_json("find", "BillingClient", "--in", str(ws / "ios"), "--package", "BillingKit", "--with-importers")
        assert pkg_swift_imp["total_files"] == 2

        pkg_py = run_json("find", "compute_total", "--in", str(ws / "pyproj"), "--package", "billing.invoices")
        assert pkg_py["total_files"] == 1
        pkg_py_imp = run_json("find", "compute_total", "--in", str(ws / "pyproj"), "--package", "billing.invoices", "--with-importers")
        assert pkg_py_imp["total_files"] == 2

        pkg_ts = run_json("find", "formatPrice", "--in", str(ws / "web"), "--package", "@acme/billing-ui")
        assert pkg_ts["total_files"] == 1
        pkg_ts_imp = run_json("find", "formatPrice", "--in", str(ws / "web"), "--package", "@acme/billing-ui", "--with-importers")
        assert pkg_ts_imp["total_files"] == 2

        mod_rs = run_json("find", "calc_tax", "--in", str(ws / "rust"), "--module", "billing-core")
        assert mod_rs["total_files"] == 1

        pkg_go = run_json("find", "go_ok", "--in", str(ws / "go"), "--package", "billing")
        assert pkg_go["total_files"] == 1

        # 5. Test specific filename across multiple specific paths (--in service-a service-b --name Config.kt)
        dry = run_json(
            "replace", "https://old.example.invalid/v1", "https://new.example.invalid/v2",
            "--in", str(ws / "service-a"), str(ws / "service-b"), "--name", "Config.kt",
        )
        assert dry["dry_run"] is True and dry["applied"] is False and dry["files_changed"] == 2
        # Dry-run MUST modify zero bytes
        assert "old.example.invalid" in (ws / "service-a" / "Config.kt").read_text(encoding="utf-8")

        applied = run_json(
            "replace", "https://old.example.invalid/v1", "https://new.example.invalid/v2",
            "--in", str(ws / "service-a"), str(ws / "service-b"), "--name", "Config.kt", "--apply",
        )
        assert applied["applied"] is True and applied["files_changed"] == 2 and applied["tx_id"]
        assert "new.example.invalid/v2" in (ws / "service-a" / "Config.kt").read_text(encoding="utf-8")
        assert "new.example.invalid/v2" in (ws / "service-b" / "Config.kt").read_text(encoding="utf-8")
        # service-c/Config.kt, Other.kt, and blob.bin MUST be untouched
        assert "old.example.invalid" in (ws / "service-c" / "Config.kt").read_text(encoding="utf-8")
        assert "old.example.invalid" in (ws / "service-a" / "Other.kt").read_text(encoding="utf-8")
        assert b"old.example.invalid" in (ws / "service-a" / "blob.bin").read_bytes()

        # Undo restores both files cleanly
        u_dry = run_json("undo", "--dry-run")
        assert u_dry["ok"] is True and u_dry["dry_run"] is True and u_dry["files_count"] == 2
        u_ok = run_json("undo")
        assert u_ok["ok"] is True and u_ok["dry_run"] is False
        assert "old.example.invalid" in (ws / "service-a" / "Config.kt").read_text(encoding="utf-8")
        assert "old.example.invalid" in (ws / "service-b" / "Config.kt").read_text(encoding="utf-8")

        # 6. Test --word + CRLF + BOM + chmod preservation
        run_json("replace", "id", "userId", "--in", str(crlf_file), "--word", "--apply")
        raw_after = crlf_file.read_bytes()
        assert raw_after.startswith(b"\xef\xbb\xbf")
        assert b"echo userId valid userId\r\n" in raw_after
        assert stat.S_IMODE(crlf_file.stat().st_mode) == 0o755

        # 7. Test --preserve-case + --skip-comments + nested dir/file rename + atomic undo
        nested_dir = ws / "nested_demo" / "user_profile"
        nested_dir.mkdir(parents=True)
        nested_kt = nested_dir / "UserProfileService.kt"
        nested_kt.write_text(
            "// userProfile comment preserved\n"
            "class UserProfileService {\n"
            "    val userProfile = \"https://api.example.invalid/user-profile\"\n"
            "    val user_profile = USER_PROFILE\n"
            "}\n",
            encoding="utf-8",
        )
        ren = run_json(
            "rename", "userProfile", "accountSettings",
            "--in", str(ws / "nested_demo"),
            "--preserve-case", "--skip-comments", "--include-dirs", "--apply",
        )
        assert ren["applied"] is True and ren["path_renames_count"] == 2
        moved_file = ws / "nested_demo" / "account_settings" / "AccountSettingsService.kt"
        assert moved_file.is_file() and not nested_kt.exists()
        txt = moved_file.read_text(encoding="utf-8")
        assert "// userProfile comment preserved" in txt  # comment skipped!
        assert "class AccountSettingsService" in txt
        assert "val accountSettings = \"https://api.example.invalid/account-settings\"" in txt
        assert "val account_settings = ACCOUNT_SETTINGS" in txt

        # SHA-256 guard: modifying moved_file after transaction must block undo unless --force
        moved_file.write_text(txt + "// manual edit\n", encoding="utf-8")
        blocked_undo = run_json("undo", fail=True)
        assert blocked_undo["ok"] is False and any("SHA-256 mismatch" in i for i in blocked_undo["issues"])
        # Restore exact post-tx content so normal undo succeeds cleanly
        moved_file.write_text(txt, encoding="utf-8")
        undo_nested = run_json("undo")
        assert undo_nested["ok"] is True and undo_nested["renames_count"] == 2
        assert nested_kt.is_file() and not moved_file.exists()
        assert "class UserProfileService" in nested_kt.read_text(encoding="utf-8")

        # 8. Test --map non-chaining swap & --map-file
        swap_file = ws / "swap.txt"
        swap_file.write_text("ALPHA BETA ALPHA\n", encoding="utf-8")
        run_json("replace", "--map", "ALPHA=BETA", "--map", "BETA=ALPHA", "--in", str(swap_file), "--word", "--apply")
        assert swap_file.read_text(encoding="utf-8") == "BETA ALPHA BETA\n"

        map_json = ws / "pairs.json"
        map_json.write_text(json.dumps({"BETA": "GAMMA", "ALPHA": "DELTA"}), encoding="utf-8")
        run_json("replace", "--map-file", str(map_json), "--in", str(swap_file), "--word", "--apply")
        assert swap_file.read_text(encoding="utf-8") == "GAMMA DELTA GAMMA\n"

        # 9. Test collision detection aborts without modifying files
        col_dir = ws / "collision_test"
        col_dir.mkdir()
        (col_dir / "Foo.kt").write_text("class Foo\n", encoding="utf-8")
        (col_dir / "Bar.kt").write_text("class Bar\n", encoding="utf-8")
        col_err = run_json("rename", "Foo", "Bar", "--in", str(col_dir), "--apply", fail=True)
        assert "collision" in col_err["error"].lower()
        assert (col_dir / "Foo.kt").read_text(encoding="utf-8") == "class Foo\n"

        # 10. Test Safety Layers: protected paths, $HOME gate, blast-radius gate, --require-clean-git
        for bad_path in ("/", "/etc", str(home / ".ssh"), str(home / "Library")):
            if Path(bad_path).exists():
                err = run_json("replace", "a", "b", "--in", bad_path, "--apply", fail=True)
                assert "Refusing write" in err["error"]

        # $HOME direct write blocked without --allow-broad
        home_err = run_json("replace", "old-host", "new-host", "--in", str(home), "--apply", fail=True)
        assert "--allow-broad" in home_err["error"]

        # Even WITH --allow-broad, ~/.ssh/config MUST remain untouched
        (home / "safe_note.txt").write_text("old-host\n", encoding="utf-8")
        run_json("replace", "old-host", "new-host", "--in", str(home), "--allow-broad", "--apply")
        assert (home / "safe_note.txt").read_text(encoding="utf-8") == "new-host\n"
        assert (home / ".ssh" / "config").read_text(encoding="utf-8") == "Host old-host\n"

        # Blast-radius --max-files gate
        blast_err = run_json(
            "replace", "old.example.invalid", "x.invalid",
            "--in", str(ws / "service-a"), str(ws / "service-b"), "--name", "Config.kt",
            "--max-files", "1", "--apply", fail=True,
        )
        assert "Blast-radius gate" in blast_err["error"]

        # --require-clean-git gate
        git_dir = ws / "git_demo"
        git_dir.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=str(git_dir), env=env, check=True)
        gf = git_dir / "Main.kt"
        gf.write_text("val v = \"old\"\n", encoding="utf-8")
        subprocess.run(["git", "add", "Main.kt"], cwd=str(git_dir), env=env, check=True)
        subprocess.run(
            ["git", "-c", "user.name=Demo", "-c", "user.email=demo@example.invalid", "commit", "-qm", "init"],
            cwd=str(git_dir), env=env, check=True,
        )
        gf.write_text("val v = \"old\"\n// dirty\n", encoding="utf-8")
        git_err = run_json("replace", "old", "new", "--in", str(git_dir), "--require-clean-git", "--apply", fail=True)
        assert "--require-clean-git" in git_err["error"]
        # Also verify .git/ is never writable
        dot_git_err = run_json("replace", "ref", "x", "--in", str(git_dir / ".git"), "--apply", fail=True)
        assert "VCS metadata" in dot_git_err["error"]

        # 11. History & doctor check
        hist = run_json("history", "--limit", "5")
        assert len(hist["transactions"]) >= 3

        doc = run_json("doctor")
        assert doc["command"] == "doctor" and "ast-grep" in doc["engines"] and "fd" in doc["engines"]

        # 12. Optional fd backend (--no-fd fallback parity) & ast-grep (--ast structural find/replace + atomic undo)
        f_default = run_json("files", "*Config.kt", "--in", str(ws))
        f_nofd = run_json("files", "*Config.kt", "--in", str(ws), "--no-fd")
        assert {x["path"] for x in f_default["files"]} == {x["path"] for x in f_nofd["files"]}
        if doc["engines"]["fd"]["installed"]:
            assert f_default["engine"] == "fd"

        if doc["engines"]["ast-grep"]["installed"]:
            ast_dir = ws / "ast_demo"
            ast_dir.mkdir()
            ts_file = ast_dir / "calc.ts"
            ts_orig = (
                "// oldCall(ignoredInComment)\n"
                "const note = 'oldCall(ignoredInString)';\n"
                "const a = oldCall(x);\n"
                "const b = oldCall(y + 1);\n"
            )
            ts_file.write_text(ts_orig, encoding="utf-8")

            ast_find = run_json("find", "oldCall($ARG)", "--ast", "--in", str(ast_dir))
            assert ast_find["engine"] == "ast-grep"
            assert ast_find["total_matches"] == 2
            assert all(m["line"] in (3, 4) for m in ast_find["matches"])

            # Dry-run AST replace must not modify disk
            ast_dry = run_json("replace", "oldCall($ARG)", "newCall($ARG, true)", "--ast", "--in", str(ast_dir))
            assert ast_dry["dry_run"] is True and ast_dry["engine"] == "ast-grep" and ast_dry["total_replacements"] == 2
            assert ts_file.read_text(encoding="utf-8") == ts_orig

            # Apply AST replace -> comment & string MUST stay untouched, code rewritten
            ast_app = run_json("replace", "oldCall($ARG)", "newCall($ARG, true)", "--ast", "--in", str(ast_dir), "--apply")
            assert ast_app["applied"] is True and ast_app["tx_id"]
            ts_after = ts_file.read_text(encoding="utf-8")
            assert "// oldCall(ignoredInComment)" in ts_after
            assert "'oldCall(ignoredInString)'" in ts_after
            assert "newCall(x, true)" in ts_after and "newCall(y + 1, true)" in ts_after

            # Atomic SHA-256 undo restores exact original bytes
            ast_undo = run_json("undo", ast_app["tx_id"])
            assert ast_undo["ok"] is True
            assert ts_file.read_text(encoding="utf-8") == ts_orig

        print("OK  rgx search, fd/ast-grep engines, 6-ecosystem package/module scoping, preserve-case, map, safety gates & atomic undo")


if __name__ == "__main__":
    main()
