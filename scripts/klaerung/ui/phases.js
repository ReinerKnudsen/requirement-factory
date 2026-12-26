// What the RE's label steps are called and what they cause. Which step is allowed decides the server (phases.py).

export const FINISHED = 'RE-Ausarbeitung-bestaetigt';

export const PHASES = {
  'RE-Eingang': 'Eingang, der Analyst beginnt gleich',
  'RE-Analyse': 'In Analyse',
  'RE-Umfang-zur-Sichtung': 'Umfang liegt dir zur Sichtung vor',
  'RE-Umfang-bestaetigt': 'Umfang bestätigt',
  'RE-Design': 'In Ausarbeitung',
  [FINISHED]: 'Ausarbeitung angenommen',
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
    automatic: 'Die Ausarbeitung wird sofort auf den Hauptbranch gemergt. Danach gleicht der Analyst das Konzept an.',
    manual: 'Den Merge und den Konzeptabgleich beauftragst du danach in deiner Session.',
  },
};

/** Phases in which someone works on a note of the RE. */
export const TAKES_NOTES = {
  'RE-Analyse': 'vom Analysten',
  'RE-Umfang-zur-Sichtung': 'vom Analysten',
  'RE-Design': 'vom Requirements Designer',
};

/** The scope is approved only when nothing is open: an approval must not confirm assumptions silently. */
export const isBlocked = (feature, openIds) => feature.next_phase === 'RE-Umfang-bestaetigt' && openIds.length > 0;

/** Reasons to look again before setting the label. */
export function doubts(feature, openIds, hasUnsentText) {
  const result = [];
  if (feature.waiting_for_assistant && ['RE-Analyse', 'RE-Design'].includes(feature.phase)) {
    result.push('Dein letzter Beitrag ist noch nicht beantwortet. Der Assistent arbeitet vermutlich noch daran.');
  }
  if (openIds.length) {
    result.push(`Noch ohne Antwort: ${openIds.join(', ')}.${isBlocked(feature, openIds) ? ' Freigeben kannst du, wenn alles beantwortet ist.' : ''}`);
  }
  if (hasUnsentText) result.push('Du hast Text oder Anmerkungen noch nicht gesendet.');
  return result;
}
