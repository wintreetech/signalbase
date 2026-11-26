import { spawn } from "node:child_process";
import { existsSync } from "node:fs";
import { resolve } from "node:path";

const cwd = resolve("..", "backend");
const current = process.platform === "win32" ? ".venv/Scripts/python.exe" : ".venv/bin/python";
const binary = process.env.SIGNALBASE_TEST_PYTHON || (existsSync(resolve(cwd, current)) ? resolve(cwd, current) : "python");
const child = spawn(binary, ["tests/browser_server.py"], { cwd, env: { ...process.env, PYTHONPATH: cwd }, stdio: "inherit" });
for (const signal of ["SIGINT", "SIGTERM"]) process.on(signal, () => child.kill(signal));
child.on("exit", code => process.exit(code ?? 1));
child.on("error", error => { console.error(error.message); process.exit(1); });
