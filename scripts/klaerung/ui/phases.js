// What the RE's label steps are called and what they cause. Which step is allowed decides the server (phases.py).

export const FINISHED = 'RE-Ausarbeitung-bestaetigt';

export const UI_DESIGN = 'RE-UI-Design';

export const PHASES = {
  'RE-Eingang': 'Eingang, der Analyst beginnt gleich',
  'RE-Analyse': 'In Analyse',
  'RE-Umfang-zur-Sichtung': 'Umfang liegt dir zur Sichtung vor',
  'RE-Umfang-bestaetigt': 'Umfang bestätigt',
  'RE-Design': 'In Ausarbeitung',
  [FINISHED]: 'Ausarbeitung angenommen',
  [UI_DESIGN]: 'UI-Entwurf in Arbeit',
  'RE-QS': 'In Qualitätsprüfung',
};

export const STEPS = {
  'RE-Umfang-bestaetigt': {
    action: 'Umfang bestätigen',
    effect: 'Du gibst den aktuellen Entwurf für das ganze Feature zur Ausarbeitung frei.',
    automatic: 'Der Requirements Designer beginnt sofort mit PBIs und Akzeptanzkriterien.',
    manual: 'Den Requirements Designer startet dein lokaler Dispatcher oder du in deiner Session.',
  },
  [FINISHED]: {
    action: 'Ausarbeitung annehmen',
    effect: 'Du nimmst die PBIs und Akzeptanzkriterien an. Tu das erst, wenn der Requirements Designer sie im Dialog vorgestellt hat.',
    automatic: 'Die Ausarbeitung wird sofort auf den Hauptbranch gemergt. Danach gleicht der Analyst das Konzept an, und der Junior Engineer liest das Ergebnis.',
    manual: 'Den Merge und den Konzeptabgleich beauftragst du danach in deiner Session.',
  },
};

// The same label accepts the UI draft (DEC-021); what follows depends on how far the draft is.
const UI_STEPS = {
  sketches: {
    action: 'Ablauf bestätigen',
    effect: 'Du bestätigst Ablauf und Skizzen des UI-Designers.',
    automatic: 'Der UI-Designer baut sofort den klickbaren Prototyp.',
    manual: 'Den Prototyp beauftragt dein lokaler Dispatcher oder du in deiner Session.',
  },
  prototype: {
    action: 'UI-Entwurf annehmen',
    effect: 'Du nimmst den Prototyp an, samt den Folgen für PBIs und Akzeptanzkriterien, die der UI-Designer im Dialog genannt hat.',
    automatic: 'Der Entwurf wird sofort festgeschrieben. Hat er Folgen, arbeitet der Requirements Designer sie ein, und du nimmst die Ausarbeitung noch einmal an.',
    manual: 'Den Merge und das Einarbeiten der Folgen beauftragst du danach in deiner Session.',
  },
};

/** The RE's next step in words, or undefined. `uiDraft` is the answer of /api/features/<nr>/ui. */
export function stepOf(feature, uiDraft) {
  if (feature.phase !== UI_DESIGN) return STEPS[feature.next_phase];
  if (!uiDraft?.files.length) return undefined;  // nothing to accept yet
  return UI_STEPS[uiDraft.prototype ? 'prototype' : 'sketches'];
}

/** Phases in which someone works on a note of the RE. */
export const TAKES_NOTES = {
  'RE-Analyse': 'vom Analysten',
  'RE-Umfang-zur-Sichtung': 'vom Analysten',
  'RE-Design': 'vom Requirements Designer',
  [UI_DESIGN]: 'vom UI-Designer',
};

/** The scope is approved only when nothing is open: an approval must not confirm assumptions silently. */
export const isBlocked = (feature, openIds) => feature.next_phase === 'RE-Umfang-bestaetigt' && openIds.length > 0;

/** Reasons to look again before setting the label. */
export function doubts(feature, openIds, hasUnsentText) {
  const result = [];
  if (feature.waiting_for_assistant && ['RE-Analyse', 'RE-Design', UI_DESIGN].includes(feature.phase)) {
    result.push('Dein letzter Beitrag ist noch nicht beantwortet. Der Assistent arbeitet vermutlich noch daran.');
  }
  if (openIds.length) {
    result.push(`Noch ohne Antwort: ${openIds.join(', ')}.${isBlocked(feature, openIds) ? ' Freigeben kannst du, wenn alles beantwortet ist.' : ''}`);
  }
  if (hasUnsentText) result.push('Du hast Text oder Anmerkungen noch nicht gesendet.');
  return result;
}
