export class BodyTooLarge extends Error {}
export class InvalidJsonBody extends Error {}

// Like the engine's unique-json reader, scan original member spellings (including escapes).
// This HTTP contract also requires integer *tokens*: JSON.parse alone rounds 1e-500 down to 0.
function parseScreenJson(text: string, numbers: "integer" | "decimal"): unknown {
  const members: Set<string>[] = [];
  for (const token of text.matchAll(/"(?:\\[\s\S]|[^"\\])*"(\s*:)?|[{}]|(-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)/g)) {
    if (token[0] === "{") members.push(new Set());
    else if (token[0] === "}") members.pop();
    else if (token[1]) {
      const name: string = JSON.parse(token[0].slice(0, -1));
      const keys = members.at(-1);
      if (!keys || keys.has(name)) throw new SyntaxError("Duplicate JSON member");
      keys.add(name);
    } else if (numbers === "integer" && token[2] && /[.eE]/.test(token[2])) {
      throw new SyntaxError("Expected an integer token");
    }
  }
  return JSON.parse(text);
}

/** Count actual (decoded transport) bytes; Content-Length is neither required nor trusted. */
export async function readScreenJson(
  source: Request | Response, limit: number, signal: AbortSignal, numbers: "integer" | "decimal" = "integer",
): Promise<unknown> {
  const reader = source.body?.getReader();
  if (!reader) throw new InvalidJsonBody();
  const abort = () => { void reader.cancel().catch(() => undefined); };
  signal.addEventListener("abort", abort, { once: true });
  try {
    signal.throwIfAborted();
    if (source.headers.get("content-type")?.split(";")[0].trim().toLowerCase() !== "application/json") {
      throw new InvalidJsonBody();
    }
    let size = 0;
    let text = "";
    const decoder = new TextDecoder("utf-8", { fatal: true });
    for (;;) {
      const { done, value } = await reader.read();
      signal.throwIfAborted();
      if (done) return parseScreenJson(text + decoder.decode(), numbers);
      size += value.byteLength;
      if (size > limit) throw new BodyTooLarge();
      text += decoder.decode(value, { stream: true });
    }
  } finally {
    signal.removeEventListener("abort", abort);
    abort();
    reader.releaseLock();
  }
}
