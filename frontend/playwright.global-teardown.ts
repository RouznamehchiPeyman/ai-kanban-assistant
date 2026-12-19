import { execFileSync } from "node:child_process";

async function globalTeardown() {
  execFileSync(
    "docker",
    [
      "compose",
      "-p",
      "kanban-playwright",
      "-f",
      "../compose.yaml",
      "down",
      "--remove-orphans",
    ],
    { cwd: process.cwd(), stdio: "pipe" }
  );
}

export default globalTeardown;
