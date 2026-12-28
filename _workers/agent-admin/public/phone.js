/** (210) 555-5555 for any US number; anything else stays as typed. format_phone in
 *  _tools/agent_kit.py does the same for the finished kit. */
export function formatPhone(phone) {
  const match = phone.trim().match(
    /^(?:\+?1[\s.-]*)?\(?(\d{3})\)?[\s./-]*(\d{3})[\s.-]*(\d{4})(?:[\s,]*(?:extension|ext\.?|x|#)\s*(\d+))?$/i);
  if (!match) return phone.trim();
  const [, area, prefix, line, extension] = match;
  return `(${area}) ${prefix}-${line}${extension ? ` ext. ${extension}` : ""}`;
}
