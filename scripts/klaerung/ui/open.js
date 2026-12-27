// What is still open in a feature. Reads the section "Offen" that the Requirements Designer keeps
// in the README of the PBI folder, and splits what the assistants write to the RE from what they
// write for each other.

/**
 * Points of the section "## Offen", by who takes care of them:
 *
 *   - RE: Woran wird die Frist geprüft?     -> re
 *   - Factory: DEP-12 bei #7 eintragen.     -> factory
 *   - Noch ohne Zuordnung.                  -> other (written before this form existed)
 */
export function openPoints(readme) {
  const section = readme?.match(/^## Offen[ \t]*\n([\s\S]*?)(?=^#{1,2} |$(?![\s\S]))/m)?.[1] ?? '';
  const points = { re: [], factory: [], other: [] };
  for (const text of section.split(/^[-*] /m).slice(1).map(point => point.trim())) {
    const [, owner, rest] = text.match(/^\**(RE|Factory):\**\s*([\s\S]*)$/) ?? [];
    points[owner?.toLowerCase() ?? 'other'].push(rest ?? text);
  }
  return points;
}

/** [text for the RE, text for the other assistants]; the line "Für die Assistenten" separates them. */
export function splitReport(body) {
  const [forRe, ...rest] = body.split(/^[ \t#*_]*Für die Assistenten[ \t:*_]*$/m);
  return [forRe.trim(), rest.join('\n').trim()];
}
