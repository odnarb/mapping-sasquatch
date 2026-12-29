/** Shared prompts for entry, validation and the report reader. Wording describes
 * perceptions. Choosing a description never infers a cause or another answer. */
export const steps = ['Your account', 'Time & place', 'Observations', 'Files & follow-up', 'Review & save']

export const fields = {
  perspective: 'Whose account', reference: 'Source or reference', account: 'Account',
  witnesses: 'Other witnesses', witnessNotes: 'What others noticed',
  location: 'General area', when: 'Date and time', duration: 'Duration', distance: 'Closest distance',
  activity: 'Activity', lighting: 'Light', surroundings: 'Surroundings', conditions: 'Weather and visibility',
  aftermath: 'What happened later', alternatives: 'Other explanations considered',
}

export const options = {
  perspective: ['I was there', 'Told to me', 'From a record'],
  lighting: ['Dawn', 'Daylight', 'Dusk', 'Night', 'Unsure'],
  surroundings: ['Woods', 'Mountain', 'Road', 'Trail', 'Water nearby', 'Open field', 'Residential', 'Other'],
  timing: ['Before', 'During', 'After', 'Unsure'],
}

export const groups = {
  Sound: {
    title: 'Sound & vibration',
    hint: 'Calls, knocks, silence or an infrasound feeling',
    tags: ['Howl', 'Scream', 'Growl', 'Whoop', 'Whistle', 'Chatter or speech', 'Knocks', 'Footsteps',
      'Branch snap', 'Sudden silence', 'Low rumble', 'Vibration', 'Infrasound feeling', 'Other sound'],
    prompt: 'Describe the direction, pattern and any physical sensation.',
    extra: { key: 'perception', label: 'How did you notice it?', choices: ['Heard it', 'Felt it', 'Heard and felt it', 'Unsure'] },
  },
  Feelings: {
    title: 'Feelings & perceptions',
    hint: 'Feeling watched, fear, terror, dread or mind-speak',
    tags: ['Feeling watched', 'Unease', 'Scared', 'Terror', 'Dread', 'Frozen in place', 'Pressure', 'Tingling',
      'Dizziness', 'Mind-speak', 'Calm', 'Curiosity', 'Other feeling'],
    prompt: 'What did you feel, and how did it change?',
    extra: { key: 'sequence', label: 'How did this relate in time to any sound or vibration?',
      choices: ['Before it', 'At the same time', 'After it', 'No sound or vibration', 'Unsure'] },
  },
  Lights: {
    title: 'Lights & objects',
    hint: 'Orbs, unusual lights or a UFO in the area',
    tags: ['Orbs', 'Moving lights', 'Stationary lights', 'Flash', 'Beam', 'UFO / UAP', 'Other object'],
    prompt: 'Describe the color, size, motion and position relative to the horizon.',
  },
  Sight: {
    title: 'Appearance & behavior',
    hint: 'Figure, size, movement or interaction',
    tags: ['Silhouette', 'Face', 'Eyes or eye shine', 'Hair or fur', 'Upright', 'On all fours',
      'Walking', 'Running', 'Crossing', 'Watching', 'Following or pacing', 'Hiding', 'Throwing objects', 'Other movement'],
    prompt: 'How many did you see? Describe height, build, color, movement and anything that blocked your view.',
  },
  Tracks: {
    title: 'Tracks & traces',
    hint: 'Footprints, broken branches or disturbed ground',
    tags: ['Footprints', 'Handprints', 'Hair', 'Broken vegetation', 'Tree structures', 'Disturbed ground', 'Other trace'],
    prompt: 'Describe the surface, measurements, spacing, direction or scale reference.',
  },
  Odor: {
    title: 'Smell',
    hint: 'Odor, strength and changes in the wind',
    tags: ['Musky', 'Skunk-like', 'Rotten', 'Wet animal', 'Sulfur-like', 'Other odor'],
    prompt: 'What did it remind you of? Did the smell move or fade?',
  },
  Animals: {
    title: 'Animals nearby',
    hint: 'Pets, livestock and wildlife reactions',
    tags: ['Dog', 'Livestock', 'Birds', 'Other wildlife', 'Alarm call', 'Went quiet', 'Hid or fled', 'Approached'],
    prompt: 'What were they doing before, during and after the encounter?',
  },
  Other: {
    title: 'Something else',
    hint: 'Anything you noticed that the other prompts missed',
    tags: [], prompt: 'Describe what stood out in your own words.',
  },
}

export const observations = Object.keys(groups)
export const blank = { account: '', when: '', location: '', observations: [], details: {}, attachments: [] }
export const fileSources = ['Recorded by me', 'Another witness', 'Other source', 'Unsure']

export function entryFor(report) {
  if (!report) return blank
  return { ...blank, ...report, details: report.details ?? {}, attachments: report.attachments ?? [] }
}

export function answersFor(draft, key) {
  return draft.details?.[key] ?? { tags: [], timing: [], notes: '' }
}

export function toggleChoice(values = [], value) {
  if (values.includes(value)) return values.filter(choice => choice !== value)
  return value === 'Unsure' ? [value] : [...values.filter(choice => choice !== 'Unsure'), value]
}
