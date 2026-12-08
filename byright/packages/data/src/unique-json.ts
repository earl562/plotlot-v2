// Callers bound the byte stream before invoking this parser. Do not silently resolve an
// ambiguous key in an invocation or county response, including escaped spellings of that key.
export function parseUniqueJson(bytes: Uint8Array): unknown {
  const text = new TextDecoder("utf-8", { fatal: true }).decode(bytes)
  const parsed: unknown = JSON.parse(text)
  const objects: Set<string>[] = []
  for (const token of text.matchAll(/"(?:\\[\s\S]|[^"\\])*"(\s*:)?|[{}]/g)) {
    if (token[0] === "{") objects.push(new Set())
    else if (token[0] === "}") objects.pop()
    else if (token[1]) {
      const key: string = JSON.parse(token[0].slice(0, -1))
      const keys = objects.at(-1)
      if (!keys || keys.has(key)) throw new SyntaxError("Duplicate JSON member")
      keys.add(key)
    }
  }
  return parsed
}
