import assert from "node:assert/strict"
import { spawn } from "node:child_process"
import { once } from "node:events"
import { setTimeout as delay } from "node:timers/promises"

function signalGroup(pid, signal) {
  try {
    process.kill(-pid, signal)
    return true
  } catch (error) {
    if (error.code === "ESRCH") return false
    throw error
  }
}

/** POSIX only: negative IDs address the fresh group created by this exact spawn. */
export async function supervise(python, cwd, env) {
  const child = spawn(python, ["-u", "-m", "tests.security.authorized_browser_stack"], {
    cwd,
    env,
    detached: true,
    stdio: ["ignore", "inherit", "inherit"],
  })
  const exited = once(child, "exit")
  const pid = child.pid
  if (!pid) await exited // spawn error rejects
  assert(Number.isSafeInteger(pid) && pid > 1)
  let interrupted = false
  const timers = []
  let fail
  const expired = new Promise((_, reject) => {
    fail = reject
  })
  function stop() {
    if (interrupted) return
    interrupted = true
    child.kill("SIGINT") // allow the Python context managers to finish first
    timers.push(setTimeout(() => signalGroup(pid, "SIGTERM"), 20_000))
    timers.push(setTimeout(() => signalGroup(pid, "SIGKILL"), 25_000))
    timers.push(setTimeout(() => fail(new Error("Owned verification failed to terminate")), 30_000))
  }
  process.on("SIGTERM", stop)
  process.on("SIGINT", stop)
  timers.push(setTimeout(stop, 360_000))
  try {
    const [code] = await Promise.race([exited, expired])
    assert(!interrupted && code === 0, "Owned journey was interrupted or failed")
  } finally {
    for (const timer of timers) clearTimeout(timer)
    process.off("SIGTERM", stop)
    process.off("SIGINT", stop)
    if (signalGroup(pid, 0)) {
      signalGroup(pid, "SIGTERM")
      for (let i = 0; i < 20 && signalGroup(pid, 0); i++) await delay(100)
      if (signalGroup(pid, 0)) signalGroup(pid, "SIGKILL")
      for (let i = 0; i < 30 && signalGroup(pid, 0); i++) await delay(100)
      assert(!signalGroup(pid, 0), "Owned verification process group remains")
    }
  }
}
