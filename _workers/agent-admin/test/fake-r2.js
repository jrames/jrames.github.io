// Just enough of an R2 bucket for these tests.
export class FakeR2 {
  constructor() { this.data = new Map(); }
  async put(key, body, options = {}) {
    const bytes = typeof body === "string" ? new TextEncoder().encode(body) : new Uint8Array(body);
    this.data.set(key, { bytes, type: options.httpMetadata?.contentType });
  }
  async get(key) {
    const item = this.data.get(key);
    if (!item) return null;
    return {
      body: new Blob([item.bytes]).stream(), httpEtag: '"etag"',
      arrayBuffer: async () => item.bytes.buffer, json: async () => JSON.parse(new TextDecoder().decode(item.bytes)),
      writeHttpMetadata: (headers) => headers.set("Content-Type", item.type),
    };
  }
  async delete(keys) { for (const key of [keys].flat()) this.data.delete(key); }
  async list({ prefix }) { return { objects: [...this.data.keys()].filter((k) => k.startsWith(prefix)).map((key) => ({ key })), truncated: false }; }
}
