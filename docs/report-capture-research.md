# What to capture in an encounter report

This offline scan covers all 5,571 reviewed BFRO records (2026-12-12) and all 1,006 Bobbie Short accounts (2026-10-08). No personal submissions enter the scan.

## Form design

- Begin with the account in the narrator’s own words. Offer optional prompts afterward so the form can preserve unexpected details.
- Keep approximate dates, duration, place, activity, lighting, weather, witnesses and distance. Allow an estimate or an unknown answer.
- Separate sounds heard from sensations felt. Preserve “infrasound” as a reporter’s description, with space for how it felt, when it occurred and any recording.
- Ask about feeling watched, fear, terror, dread and “mind-speak” independently of a sighting or sound. Allow descriptions of orbs, lights or a UFO in the area even without a perceived connection.
- Keep movement, appearance, interaction, animal reactions, traces and aftermath distinct. For files, record who captured them, what they show and how their timing relates to the event, without collecting names.

## Coverage of supporting fields

These BFRO counts include any nonempty text. A witness field can explicitly say the person was alone.

| Field | Records with text |
| --- | ---: |
| Environment | 5,251 |
| Other witnesses | 5,051 |
| Time and conditions | 5,045 |
| Location details | 4,750 |
| Other stories | 4,007 |

## Mentions by field

Each cell counts records with at least one matching word or phrase in that field. Columns and rows overlap. The two collections also differ in purpose and coverage. Do not add the counts or interpret them as frequencies of encounters.

For example, passages can deny telepathy, mention UFOs in unrelated stories or speculate about infrasound in a follow-up. “Foot” can refer to anatomy and “following” can refer to time. A mention of a camera does not establish that a file exists. Use the prompts to invite descriptions, never to infer causes or preselect answers.

### Setting and sequence

| Language | BFRO observation | BFRO also noticed | BFRO follow-up | Bobbie Short narrative |
| --- | ---: | ---: | ---: | ---: |
| Nonempty records | 5,524 | 3,707 | 4,627 | 1,006 |
| Duration in seconds or minutes | 2,400 | 145 | 1,834 | 130 |
| Distances or sizes in conventional units | 4,271 | 399 | 3,235 | 477 |
| Weather or visibility | 744 | 81 | 477 | 78 |
| Light source | 903 | 45 | 628 | 60 |
| Road or trail | 3,240 | 323 | 1,988 | 266 |
| Water feature | 2,368 | 215 | 1,848 | 312 |
| Dogs or pets | 1,041 | 238 | 627 | 97 |

### Sound and sensations

| Language | BFRO observation | BFRO also noticed | BFRO follow-up | Bobbie Short narrative |
| --- | ---: | ---: | ---: | ---: |
| Nonempty records | 5,524 | 3,707 | 4,627 | 1,006 |
| Howl, scream, roar or growl | 1,651 | 313 | 1,067 | 134 |
| Whistle or whoop | 327 | 49 | 322 | 35 |
| Knocking, banging or tapping | 599 | 124 | 510 | 27 |
| Footsteps or footfalls | 307 | 37 | 220 | 12 |
| Silence or quiet | 711 | 165 | 345 | 50 |
| Low pitch, rumble or vibration | 104 | 9 | 79 | 3 |
| Explicit infrasound language | 4 | 1 | 7 | 1 |
| Pressure, tingling or dizziness | 24 | 1 | 19 | 7 |
| Smell or odor | 892 | 350 | 719 | 80 |

### Reactions, impressions and unusual sights

| Language | BFRO observation | BFRO also noticed | BFRO follow-up | Bobbie Short narrative |
| --- | ---: | ---: | ---: | ---: |
| Nonempty records | 5,524 | 3,707 | 4,627 | 1,006 |
| Being watched (literal phrase) | 240 | 63 | 168 | 13 |
| Fear, scared or afraid | 1,686 | 142 | 791 | 147 |
| Terror or panic | 357 | 20 | 122 | 47 |
| Dread or unease | 139 | 25 | 95 | 6 |
| Unable to move or frozen | 373 | 6 | 139 | 33 |
| Mind-speak or telepathy | 2 | 0 | 1 | 2 |
| Orbs | 2 | 2 | 2 | 0 |
| UFO, UAP or flying saucer | 19 | 2 | 5 | 4 |
| Lights in the sky or moving lights | 5 | 2 | 3 | 1 |

### Appearance, interaction and aftermath

| Language | BFRO observation | BFRO also noticed | BFRO follow-up | Bobbie Short narrative |
| --- | ---: | ---: | ---: | ---: |
| Nonempty records | 5,524 | 3,707 | 4,627 | 1,006 |
| Hair, fur or coat | 2,267 | 169 | 1,723 | 325 |
| Eyes or eye shine | 1,188 | 68 | 795 | 100 |
| Walking or running | 3,812 | 389 | 2,246 | 361 |
| Following or pacing | 883 | 61 | 1,314 | 103 |
| Throwing or tossing | 499 | 60 | 351 | 81 |
| Tracks or prints | 1,675 | 438 | 1,304 | 208 |
| Broken vegetation | 67 | 40 | 55 | 5 |
| Return visit or next day | 1,521 | 202 | 918 | 117 |
| Photo, recording or video | 1,004 | 112 | 998 | 76 |

## Reproduction

Run `python -B scripts/scan_report_details.py` from the project root with the reviewed inputs in place. Pass `--check` to compare this document without writing. The script checks both source files against their manifests, normalizes case and whitespace, and uses explicit whole-word expressions. It drops BFRO text from the investigator biography heading onward. The term scan excludes headlines, review annotations and separate location or witness fields. All book account types are included, including known retellings and disputed or fictional examples.

See [the scan and complete term lists](../scripts/scan_report_details.py), [BFRO collection notes](../scripts/scrape_bfro.md) and [Bobbie Short review](bobbie-short-rebuild.md).
