"""Part 2 review ledger; consumes already-extracted text, never edits the catalog."""
import hashlib
import json
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from audit_bobbie_coverage import tokens

source_path = ROOT / 'data/analysis/bobbie-short-audit/source-text/part2-pages.json'
catalog_path = ROOT / 'data/Bobbie-Short-sightings-catalog.json'
source = json.loads(source_path.read_text(encoding='utf-8'))
assert hashlib.sha256((ROOT / source['source']).read_bytes()).hexdigest() == source['sha256']
catalog = json.loads(catalog_path.read_text(encoding='utf-8'))
rows = {r['id']: r for r in catalog}
normalized_catalog = {r['id']: ' '.join(tokens(r['narrative'])) for r in catalog}
coverage = json.loads((ROOT / 'data/analysis/bobbie-short-audit/coverage.json').read_text(encoding='utf-8'))
part = next(p for p in coverage['parts'] if p['pdf'] == 'part2')
pages = {p['physical_page']: p for p in source['pages']}
findings = []


def evidence(page, quote, absent=False):
    normalized = ' '.join(tokens(quote))
    assert normalized in ' '.join(tokens(pages[page]['text'])), (page, quote)
    matches = [id for id, text in normalized_catalog.items() if normalized in text]
    if absent:
        assert not matches, (page, quote, matches)
    return {'physical_page': page, 'source_quote': quote,
            'quote_search_method': 'Exact normalized phrase in all 353 catalog narratives, both parts',
            'catalog_narrative_matches': matches}


def add(id, category, title, physical_pages, affected, conclusion, rectification, quotes, **extra):
    findings.append({'id': id, 'status': 'confirmed_against_extracted_source_text',
                     'category': category, 'title': title, 'physical_pages': physical_pages,
                     'affected_catalog_ids': affected, 'conclusion': conclusion,
                     'recommended_rectification': rectification,
                     'evidence': [evidence(*q) for q in quotes], **extra})


add('P2-O01', 'omitted_account', 'I-5 fuel-hauler account, itself describing two sightings', [4, 5], [],
    'The opening road-account passage is absent. A driver wrote in 1996 about two personal sightings; 1996 is the letter date, not an established encounter date. The account describes northbound Interstate 5 near Mt. Shasta in California. The source uses the wording Mt. Shasta County; do not silently convert that to a verified county.',
    'Recover the pp4–5 passage as an account group; preserve two reported encounters without inventing distinct dates or coordinates.',
    [(4, 'a driver hauling fuel while working for a major oil company', True),
     (5, 'Both occurred up the Interstate 5 corridor', True)],
    boundary_note='Before first catalog row part2_0001; record count is not incident count.')
add('P2-O02', 'omitted_account', 'Amos Washington road encounter in Texas', [5, 6], [],
    'The named trucker and his Hwy 62 encounter near Butterfield, Hudspeth County, Texas do not occur in any catalog narrative.',
    'Recover the account separately; leave encounter date unknown unless another cited source supplies it.',
    [(5, 'The informant, Amos Washington said he had to gear down', True)])
add('P2-O03', 'omitted_account', 'Steven M. Jasper County road encounter', [6], [],
    'The Jasper County, Missouri road encounter and car-damage details are absent.',
    'Recover one undated account; preserve reported car damage as a witness claim.',
    [(6, 'Steven M. had an unusual road encounter in Jasper County, Missouri', True)])
add('P2-O04', 'omitted_account', 'Women driving to Lambkins Restaurant near Lincoln, Montana', [6, 7], [],
    'The account of two women travelling to work is absent. The text says it was shared with Stan Huhtala in 2011; the encounter date is not established by that reporting year.',
    'Recover the account with separate reporting-date and encounter-date fields.',
    [(6, 'they had to open and get Lambkins Restaurant ready for the morning breakfast crowd', True)])
add('P2-O05', 'omitted_account', 'Separate I-80 driver account supplied through Stan Huhtala', [7], ['part2_0001'],
    'A separate caller described a black Sasquatch crossing I-80 between Sacramento and Reno at 3 p.m.; this occurs before the Ramos passage where the catalog begins. The preceding name is Stan Huhtala, not Stan Gordon.',
    'Recover separately and keep the source geographical description without assigning an exact highway location.',
    [(7, 'The man was traveling down I-80 in California between Sacramento and Reno', True)])
add('P2-O06', 'omitted_account', 'Wayne A. M. Tennessee account', [7], ['part2_0001'],
    'The October 2004 account attributed to Wayne A. M. of Camp Tom Howard, Tennessee precedes the Ramos account and is absent from catalog narratives.',
    'Recover as a distinct account, retaining the source date/location precision.',
    [(7, 'It was described by Wayne A. M. of Camp Tom Howard, Tennessee in October of 2004', True)])
add('P2-O07', 'omitted_account_body', 'Bancroft Whistle Man account loses its substantive body', [66], ['part2_0026'],
    'The preceding row retains only the introductory sentence identifying Alicia Bancroft, her children and Phoenicia, New York. The actual encounter description, children’s statements and attribution are missing.',
    'Restore the body and separate it from the previous Idaho case; a folder dated 2001 is not by itself a proven encounter date.',
    [(66, 'Mrs. Bancroft was met at the backdoor by her children', True)])
add('P2-O08', 'omitted_account', '2007 Enchanted Forest / Tofino humanoid account', [98], ['part2_0045', 'part2_0046'],
    'A complete short account between the Ape Island and Beaufort County narratives is absent.',
    'Recover separately; preserve 2007 as the reported year and the source locality wording.',
    [(98, 'In 2007 there was another case reported of a dark colored humanoid', True)])
add('P2-O09', 'omitted_account_beginning', 'Pocono Buck cabin narrative loses witness context', [98, 99], ['part2_0046', 'part2_0047'],
    'The heading remains at the end of part2_0046; the opening paragraph on p98 is absent, while continuation starts on p99. Missing context includes Wayne County, Pennsylvania, north of Hawley, inherited cabin, 2006 occupancy and the name Pocono Buck.',
    'Rejoin the whole narrative and derive date/location only after distinguishing inherited stories from the couple’s own observations.',
    [(98, 'We thought we should tell someone about the unusual occurrences at our cabin property in the Poconos north of Hawley', True)])
add('P2-O10', 'omitted_account', 'Mountain Fork River dog-killing account', [102], ['part2_0049', 'part2_0050'],
    'The entire short McCurtain County, Oklahoma passage is absent between catalog rows. Source wording juxtaposes 1926 with newspaper publication July 9, 1978; this chronology needs preservation and review rather than silent repair.',
    'Recover as a separately sourced historical claim; keep publication and claimed event dates distinct and flag ambiguous wording.',
    [(102, 'two hunters who saw a man-like beast kill their dog near the Mountain Fork River', True)])
add('P2-O11', 'omitted_account', '1996 Tanana elder tracks near Nulato', [158, 159], ['part2_0093', 'part2_0094'],
    'The track report crossing the page break is absent. The source includes 19-inch tracks, approximately five-foot spacing, snow-melt caveat and failed attempt to enlist a bush pilot.',
    'Recover as a track-only report, preserving the source uncertainty about track measurements.',
    [(158, 'One of the Tanana elders reported 19-inch tracks', True),
     (159, 'Attempts to get a bush pilot to follow the tracks failed', True)])
add('P2-O12', 'omitted_account', 'Bob’s 2002 Connecticut vocalization report', [163], ['part2_0100', 'part2_0101'],
    'The account and quotation from Bob at the Monroe-Shelton line are absent between general screaming commentary and the Cody Richards account. The witness explicitly did not see an animal.',
    'Recover as an unidentified-vocalization report; do not convert it into a visual sighting.',
    [(163, 'Monroe-Shelton Line, Connecticut', True),
     (163, 'I never really saw anything because it was too dark', True)])
add('P2-O13', 'omitted_account', 'Sleepy Cat Peak hunters’ vocalization account', [169, 170, 171], ['part2_0104', 'part2_0105'],
    'The Scream unhinges hardened hunters heading survives at the end of part2_0104, but the complete substantive account across pp169–171 does not. Physical p170 has no catalog reference. Source gives August 1981 for the incident and December 2011 for Missy Jessie Rice’s letter; the freezer/two-seasons comment is internally difficult to reconcile and should remain flagged.',
    'Recover pp169–171 as a single account group with distinct incident and letter dates; classify as sound/experience rather than observed animal and retain internal chronology caveat.',
    [(169, 'In August 1981 on the West side of Sleepy Cat Peak', True),
     (170, 'Both experienced men retired for the night', True),
     (171, 'Missy Jessie Rice', True)])
add('P2-O14', 'omitted_account_body', 'Bill Meszaros Salmon River narrative loses the observation', [196], ['part2_0122', 'part2_0123'],
    'part2_0122 keeps the introductory attribution and location, but the quotation carrying the alleged figure, canoe and thrown boulders is absent. August 2001 is when the account came to the author.',
    'Restore the quoted body and separate from adjoining accounts; do not assume report month equals event month.',
    [(196, 'saw a large manlike figure shadowing our canoe on the bank', True)])
add('P2-O15', 'omitted_account', 'Tishomingo State Park college group report', [199], ['part2_0124', 'part2_0125'],
    'The Carol G./Jennifer C. spring-break account is absent. Tishomingo occurs elsewhere in part2_0200 for unrelated January 2011 snow tracks near Paden; that is not this 2010-reported skipping account.',
    'Recover separately; 2010 is the reporting year in the text, not necessarily a precisely dated encounter.',
    [(199, 'A van load of spring break college girls', True)])
add('P2-O16', 'omitted_account', 'May 2009 Notice Creek singing/chanting account', [226], ['part2_0144', 'part2_0145'],
    'Only its heading survives at the end of part2_0144. The actual May 2009 Don Monroe/M.K. Davis/Bryan Davis narrative is absent. Other mentions of Notice Creek describe 2012 tracks (part2_0132) and a claimed 1960s shooting (part1_0010), not this event.',
    'Recover as an unidentified singing/chanting account with the named witnesses; do not treat the author’s interpretation as a confirmed cause.',
    [(226, 'reported up Notice Creek in May of 2009', True)])
add('P2-O17', 'omitted_account_body', 'John Lewis inherited railroad-lineman story loses primary quotation', [268], ['part2_0166'],
    'The catalog retains the author’s setup and attribution to John Lewis in 2007 but drops the entire inherited-story quotation about an unnamed railroad worker. The narrative is a multigeneration historical allegation, not a firsthand 2007 sighting.',
    'Restore the body as a historical secondhand account; do not infer an exact encounter year from the phrase 1900’s.',
    [(268, 'My Grandpa was working for Southern Pacific Railroad', True)])
add('P2-O18', 'omitted_account', 'Cecelia L. / Duffy Schuler historical death account', [278], ['part2_0174', 'part2_0175'],
    'A complete historical diary/death allegation is absent after its heading. Source names Duffy Schuler, search date April 30, 1905 and Devils Nest/Herrick Township, Nebraska. No Sasquatch is directly observed in this paragraph.',
    'Recover as an attributed historical unexplained-death claim, separately flagging unclear family chronology and absence of direct sighting.',
    [(278, 'Cecelia L. shared a diary entry', True)])
add('P2-O19', 'omitted_account_beginning', 'Portlock letter loses dates and source chain', [309], ['part2_0182', 'part2_0183'],
    'part2_0183 begins with The letter said, after two omitted introductory paragraphs. Those paragraphs supply Alaskan Sportsman publication 1935, schoolteacher/cannery setting and claimed event year 1905. Continuation also introduces a separate 1968 goat-hunter account.',
    'Restore the missing provenance, separate the 1905 and 1968 accounts and keep 1935 as publication year. The row’s January 1995 date comes from a different, later map story.',
    [(309, 'published in 1935. In the Letters to the Editor section', True),
     (309, 'The year was 1905', True)])
add('P2-O20', 'omitted_account_context', 'Black Mountains introductory report and source transition omitted', [319, 320], ['part2_0193', 'part2_0194'],
    'The p320 continuation of a general sighting cluster includes an unnamed man reportedly chased down the trail, then introduces the later 2012 Bruce Benda report. The 2012 detailed quotation is retained, so this is not total loss of Benda’s account.',
    'Restore the continuation; keep the undated chase allegation distinct from Benda’s track report.',
    [(320, 'One man indicated he had been chased down the hiking trail', True)])
add('P2-O21', 'omitted_account', 'Nine-Mile Canyon track account', [344], ['part2_0210', 'part2_0211'],
    'The paragraph reporting a two-mile stretch of 17-inch tracks near Nine-Mile Canyon/China Lake, California and its commentary is missing. A nine miles phrase in part2_0099 concerns New Hampshire and does not duplicate this report.',
    'Recover as a track report dated only to the early 1970s by context; preserve source measurement claims without assuming independent verification.',
    [(344, 'a two-mile stretch of 17-inch tracks', True)])
add('P2-O22', 'omitted_account_beginning', 'Hunter tent/blind account loses first page', [361, 362], ['part2_0220', 'part2_0221'],
    'The heading survives at end of part2_0220 and the last quoted paragraph survives at start of part2_0221, but the entire p361 substantive setup and observations are absent: 2004 season, torn blind, odor, hair and flea observations and consultation with a chemist. part2_0221 then joins an unrelated Arkansas elderly-driver narrative.',
    'Restore and join the complete Dr. S. tent account; split it from the Arkansas road account and keep the tentative animal attribution.',
    [(361, 'With three weeks approaching the 2004 deer hunting season', True)])
add('P2-O23', 'omitted_account_beginning', 'Garcia snowmobiler loses date, witness and forest context', [384, 385], ['part2_0239', 'part2_0240'],
    'part2_0239 ends at the snowmobiler heading; p384 opening paragraph is omitted, and part2_0240 starts mid-sentence. The omitted paragraph supplies approximately 1995, Garcia of Beaverton, Oregon and Gifford Pinchot National Forest.',
    'Restore the opening, keep forest location separate from residence and later move to California, and keep January 18, 2006 as the Cliff Olson attribution date. Preserve the source’s approximate/twelve-years chronology rather than calculating a falsely exact date.',
    [(384, 'The fellow\'s name was “Garcia,” he lived in Beaverton, Oregon', True)])
add('P2-T01', 'omitted_nonincident_context', 'Ortega account loses closing attribution and commentary', [31], ['part2_0007', 'part2_0008'],
    'The Ortega encounter itself is represented in part2_0007, but its closing author discussion, interview context and Ortega 2002 attribution are absent. This gap is not an additional independent sighting.',
    'Attach missing source/provenance text to the existing recovered Ortega case; distinguish author inference from witness statements.',
    [(31, 'Ortega’s colorful description was tempered with excitement', True)])
add('P2-T02', 'omitted_nonincident_context', 'Devil-place-name / Piscataway commentary omitted', [278, 279], ['part2_0174', 'part2_0175'],
    'The source transition into place-name and historical commentary is absent. It is context and author interpretation, not a separately dated sighting.',
    'Preserve as source commentary outside the encounter table.',
    [(279, 'tattooed themselves with images of devils', True)])
add('P2-M01', 'mixed_cases_and_metadata', 'part2_0002 is a twelve-page mixture; 1990 is unrelated military history', list(range(9, 21)), ['part2_0002'],
    'One catalog row includes Horace’s winter 1950 New Mexico railroad account, methodological commentary, a disputed California habituation account, admitted hoax examples, UFO/military discussion and Coon investigation narratives. Its selected August 1990 date is the Desert Storm aside on p15; it cannot serve as the event date for this row.',
    'Replace chunk-level event metadata with explicit case segments; separate event, report, publication and background dates; retain disputed/hoax labels from the source. Do not treat author medical or scientific assertions as verified facts.',
    [(9, 'winter in 1950, January I think it was'), (15, 'prior to Desert Storm in August 1990'),
     (13, 'openly confessed he was hoaxing just to see if any of the Bigfoot people would take the bait')],
    current_date=rows['part2_0002']['date'])
add('P2-M02', 'commentary_not_independent_incident', 'part2_0092 is a comment on the preceding Colp account', [158], ['part2_0091', 'part2_0092'],
    'part2_0092 summarizes/interprets the Colp narrative already present in part2_0091 and adds generalized Thomas Bay/Kushtaka context. It should not count as an additional independent sighting.',
    'Attach this commentary to the source case/group; do not use the separate row as independent corroboration or an extra event.',
    [(158, 'The Colp story is more an account of Sasquatch ‘attack’ rather than a chase story')])
add('P2-M03', 'split_case', 'Zoobies encounter split mid-account across two rows', [344, 345, 346, 347, 348], ['part2_0211', 'part2_0212'],
    'part2_0211 introduces Dr. Baddour, the Zoobies and a traffic stop. part2_0212 starts with the gun on the front seat during that same stop and continues the investigation. These are not two independent sightings just because the extractor emitted two rows.',
    'Rejoin the shared account/investigation before resolving distinct reported encounters inside it; retain separately attributed witnesses and observations.',
    [(344, 'On the front seat of his car, he had a loaded .44 magnum revolver')])
add('P2-M04', 'wrong_date_type_and_mixed_cases', 'Drue trail-tape account uses testimony date', [348, 349, 350], ['part2_0213'],
    'The row date is June 7, 2012, matching the Drue M. attribution; source recounts a September 2011 hunt and return that December when the altered tape was found. The row additionally includes Lori Bossert in Georgia and an outhouse narrative in Tennessee.',
    'Split accounts; store June 7, 2012 as report date and the December 2011 observation with appropriate uncertainty, preserving the September setup as context.',
    [(348, 'September 2011 on the upper end of the Coeur D’ Alene River'), (349, 'Drue M. June 7, 2012')],
    current_date=rows['part2_0213']['date'])
add('P2-M05', 'wrong_date_location_and_mixed_cases', 'Farmhouse construction year and county promoted to event metadata', [363, 364], ['part2_0222', 'part2_0223'],
    'part2_0222 assigns year 1880 and South Kortright, Delaware. Source says the farmhouse was built in 1880 in South Kortright, Delaware County, New York; the encounter was an October night with no year established in this passage. The row then includes the start of the distinct Barone Michigan barn account, which continues in part2_0223.',
    'Split Brian’s New York account from the Barone Michigan account; clear Brian’s inferred encounter year, set state New York, county Delaware and month October; retain 1880 only as building context. Do not assign a geocode until location review.',
    [(363, 'My parents purchased an old farmhouse that was built in 1880'),
     (363, 'South Kortright, Delaware County New York'), (364, 'Tina and her sister Roxanne Barone had a very unusual story to tell')],
    current_date=rows['part2_0222']['date'], current_location=rows['part2_0222']['location'])
add('P2-M06', 'publication_year_as_event_year', 'Big Muddy events dated to Reader’s Digest publication', [365], ['part2_0224'],
    'The row uses 1976, the Reader’s Digest article year. Source describes a 1973 Murphysboro cluster including June 25 and several later encounters.',
    'Separate publication from event date, and separate or group the multiple 1973 reports explicitly rather than treating the paragraph as one encounter.',
    [(365, 'The Reader’s Digest ran an article in 1976'), (365, 'On June 25 of that year')],
    current_date=rows['part2_0224']['date'])
add('P2-M07', 'report_forwarding_date_as_event_date', 'Sam’s Old Bottom account dated to 2001 forwarding', [380], ['part2_0238'],
    'Source says Richard Saunders and the Elliotts experienced the camping encounter in June 1986. June 29, 2001 is when the author forwarded the report to Ken Marvel, yet the catalog chooses the latter.',
    'Set encounter month June 1986 and report-forwarded date June 29, 2001 in separate fields.',
    [(380, 'In June of 1986 Richard Saunders, Jerry and Paul Elliott'), (380, 'June 29, 2001 but I never heard back')],
    current_date=rows['part2_0238']['date'])
add('P2-M08', 'conference_date_as_event_date_and_mixed_cases', 'Mike Wooley case dated to conference recording', [380, 381, 382, 383, 384], ['part2_0239'],
    'The row chooses October 2010, the Tyler, Texas conference recording. The Wooley encounter is explicitly during deer season 1981 in Louisiana. The large chunk includes additional accounts and therefore cannot safely share one date/location.',
    'Split individual accounts, assign Wooley event year 1981 with season precision, and retain conference recording October 2010 separately.',
    [(380, 'recorded at the TBRC Bigfoot Conference in Tyler Texas in October 2010'),
     (380, 'During the deer season of 1981, Wooley went down an old logging road')],
    current_date=rows['part2_0239']['date'])
add('P2-M09', 'attribution_date_and_later_residence_as_event_metadata', 'Garcia row reflects citation date and later move', [384, 385], ['part2_0240'],
    'The catalog date is January 18, 2006 from the Cliff Olson attribution, and its only region is California from Garcia’s later move. The missing opening places the event in Gifford Pinchot National Forest approximately 1995, with Garcia then living in Beaverton, Oregon. The national forest state should be resolved separately against a geographical authority before geocoding.',
    'Restore p384, separate event location from residence and relocation, preserve approximate date and keep citation date distinct.',
    [(384, 'roughly 1995'), (385, 'sold his outfit and moved back to California'),
     (385, 'Cliff Olson, Oregon City, Oregon – January 18, 2006')],
    current_date=rows['part2_0240']['date'], current_location=rows['part2_0240']['location'])
add('P2-M10', 'mixed_cases_and_highway_name_as_region', 'B.C. account compilation assigned only Alaska', [399, 400, 401], ['part2_0249'],
    'The row opens with fall 1998 Jedney (B.C.) meat-rack theft, then includes Bob Morgan’s May 28, 2010 sound report, three Jack Mould encounters, fisheries-officer and pilot observations and other references. It assigns one 2010 date and only Alaska as region, apparently from Alaska Highway / the author’s travel comparison. This cannot represent a single Alaska event.',
    'Split the explicitly separate cases, preserve 1998/2010 dates on their own cases, and retain Jedney as B.C. rather than derive state from highway name. Resolve further locality spellings without inventing coordinates.',
    [(399, 'During the fall of 1998 I knew a party hunting the Jedney (B.C.) area off the Alaska Highway'),
     (400, 'May 28, 2010, in the Quantum River Valley'),
     (400, 'on three separate occasions close to his cabin'), (401, 'remaining in British Columbia today')],
    current_date=rows['part2_0249']['date'], current_location=rows['part2_0249']['location'])

# Disposition of every >=25-token candidate run supplied by the parent's comparison.
# Multiple runs may be pieces of the same paragraph split by coincidental 5-word matches.
dispositions = {
    2: ('omitted_front_matter', [], 'Author introduction and limits of reported behavior; not an omitted individual encounter.'),
    3: ('omitted_front_matter', [], 'Author methods, old computers and interview/reporting context; not an omitted individual encounter.'),
    4: ('mixed_front_matter_and_account_beginning', ['P2-O01'], 'First two runs are author methods/paraphrasing/permission context; final run transitions from general road-runner discussion into fuel-hauler account.'),
    5: ('omitted_accounts', ['P2-O01', 'P2-O02'], 'Runs 0–1 contain I-5 fuel-hauler account; run 2 contains Amos Washington road account.'),
    6: ('omitted_accounts_and_transitions', ['P2-O02', 'P2-O03', 'P2-O04'], 'Amos tail, introductory road behavior, Steven M. and Lincoln women are absent; some short familiar phrases coincidentally match other catalog rows.'),
    7: ('omitted_accounts_and_transitions', ['P2-O04', 'P2-O05', 'P2-O06'], 'Lincoln women continuation plus separate I-80 and Wayne A. M. accounts precede first retained Ramos story.'),
    31: ('omitted_account_provenance_and_commentary', ['P2-T01'], 'Missing final attribution/author commentary; Ortega core case is retained.'),
    66: ('omitted_account_body', ['P2-O07'], 'Bancroft heading and introductory sentence retained, substantive narrative omitted.'),
    98: ('omitted_account_and_separate_account_beginning', ['P2-O08', 'P2-O09'], 'Run 0 is Tofino short report plus next heading; run 1 is opening of Pocono Buck cabin account whose continuation survives on p99.'),
    102: ('omitted_account', ['P2-O10'], 'Short Mountain Fork River dog-killing account omitted.'),
    158: ('omitted_account', ['P2-O11'], 'Beginning of Tanana elder track report omitted.'),
    159: ('omitted_account_continuation', ['P2-O11'], 'Tanana track report continuation omitted; not an extra case.'),
    163: ('omitted_account', ['P2-O12'], 'All three runs belong to Bob’s Connecticut vocalization account.'),
    169: ('omitted_account', ['P2-O13'], 'Opening of Sleepy Cat Peak account; heading is retained in previous row.'),
    170: ('omitted_account_continuation', ['P2-O13'], 'Whole unreferenced page is Sleepy Cat Peak narrative continuation.'),
    171: ('omitted_account_continuation_and_provenance', ['P2-O13'], 'Conclusion and Missy Jessie Rice attribution omitted, plus next heading; new trailer account survives.'),
    196: ('omitted_account_body', ['P2-O14'], 'Observation in Meszaros quotation omitted; introduction is retained. Run also includes next heading.'),
    199: ('omitted_account', ['P2-O15'], 'Carol G./Jennifer C. Tishomingo State Park encounter omitted.'),
    226: ('omitted_account', ['P2-O16'], 'May 2009 chanting narrative omitted; heading retained.'),
    268: ('omitted_account_body', ['P2-O17'], 'John Lewis inherited story’s substantive quotation omitted; introductory setup retained.'),
    278: ('omitted_account', ['P2-O18', 'P2-T02'], 'Cecelia/Duffy historical death claim omitted; tail transitions into commentary.'),
    279: ('omitted_nonincident_commentary', ['P2-T02'], 'Devil place names and Piscataway commentary, plus next heading; not a separate sighting.'),
    309: ('omitted_account_beginning_and_provenance', ['P2-O19'], '1905 event context and 1935 letter-publication provenance omitted; later portion survives.'),
    320: ('omitted_cluster_context_and_transition', ['P2-O20'], 'General cluster continuation includes short chase report and introduces Benda. Benda’s detailed dated account is retained.'),
    344: ('omitted_account_and_commentary', ['P2-O21'], 'Run 0 is Nine-Mile Canyon track description; run 1 author measurement commentary plus next Zoobies heading.'),
    361: ('omitted_account_beginning', ['P2-O22'], 'Two runs are source p361 Dr. S. tent-blind account; final paragraph retained on p362. Not OCR column order: paragraphs are absent from all narratives.'),
    384: ('omitted_account_beginning', ['P2-O23'], 'Garcia opening omitted; next-page continuation retained.')
}
assert set(dispositions) == set(part['pages_with_candidate_missing_runs'])
run_ledger = []
for cp in part['pages']:
    n = cp['physical_page']
    if n not in dispositions:
        continue
    classification, links, rationale = dispositions[n]
    body = re.sub(rf'^\s*{n}\b\s*', '', pages[n]['text'], count=1)
    words = tokens(body)
    for idx, run in enumerate(cp['candidate_missing_runs']):
        full = ' '.join(words[run['token_start']:run['token_end_exclusive']])
        exact_matches = [id for id, text in normalized_catalog.items() if full in text]
        assert not exact_matches, (n, idx, exact_matches)
        specific = classification
        if n == 4 and idx < 2:
            specific = 'omitted_front_matter'
        if n == 98:
            specific = 'omitted_account' if idx == 0 else 'omitted_account_beginning'
        if n == 344:
            specific = 'omitted_account' if idx == 0 else 'omitted_nonincident_commentary'
        run_ledger.append({'physical_page': n, 'run_index_zero_based': idx,
                           'token_start': run['token_start'], 'token_end_exclusive': run['token_end_exclusive'],
                           'token_count': run['token_count'], 'normalized_excerpt': run['normalized_excerpt'],
                           'disposition': specific, 'review_method': 'Manual extracted-page and neighboring catalog-boundary comparison',
                           'finding_ids': links, 'rationale': rationale,
                           'exact_normalized_full_run_matches_in_all_353_narratives': exact_matches,
                           'explained_by_ocr_hyphenation_or_table_reordering': False})

# All pages are processed in full for textual cues; classifications deliberately do
# not pretend that a keyword proves a distinct case, a real sighting, or a date.
manual_pages = set(range(1, 19)) | set(dispositions) | {348, 349, 362, 363, 364, 365, 380, 385, 399, 400, 401, 402, 403, 404}
page_classes = []
for cp in part['pages']:
    n = cp['physical_page']
    text = pages[n]['text']
    body = re.sub(rf'^\s*{n}\b\s*', '', text, count=1).strip()
    words = tokens(body)
    report_terms = sorted(set(w for w in words if w in {'report', 'reported', 'reports', 'witness', 'witnesses', 'encounter', 'encounters', 'sighting', 'sightings', 'informant', 'testimony'}))
    opinion_terms = sorted(set(w for w in words if w in {'perhaps', 'apparently', 'speculation', 'hypothesis', 'theory', 'opinion', 'suppose'}))
    years = sorted({int(y) for y in re.findall(r'\b(?:17|18|19|20)\d{2}\b', body)})
    classification = 'report_or_case_discussion_candidate' if report_terms else 'prose_or_case_continuation_unresolved'
    basis = 'Automated full-page textual cue screen; neither case boundaries nor event metadata verified.'
    if not words:
        classification = 'no_extractable_body_text_image_or_blank_unresolved'
        basis = 'No text beyond page number. No visual review; do not assume the PDF page is blank.'
    elif n == 1:
        classification = 'title'
        basis = 'Manual extracted-text review.'
    elif n in {2, 3}:
        classification = 'introduction_methods_and_caveats'
        basis = 'Manual extracted-text review.'
    elif n == 4:
        classification = 'mixed_methods_and_first_case_beginning'
        basis = 'Manual extracted-text review.'
    elif n in {10, 14, 15, 16}:
        classification = 'methodology_or_background_commentary'
        basis = 'Manual extracted-text review. Page15 includes UFO observation and military discussion, not a dated Sasquatch encounter.'
    elif n == 17:
        classification = 'methodology_caveats_and_next_case_heading'
        basis = 'Manual extracted-text review.'
    elif n in {11, 12, 13}:
        classification = 'disputed_case_and_methodology_or_hoax_examples'
        basis = 'Manual extracted-text review; source caveats must survive into case records.'
    elif n in {403, 404}:
        classification = 'photo_captions'
        basis = 'Manual extracted-text review only; photographs not visually interpreted.'
    elif n == 402:
        classification = 'reported_physical_evidence_commentary_and_photo_caption'
        basis = 'Manual extracted-text review; source scientific attribution is not independently verified.'
    elif n in manual_pages:
        classification = 'case_narrative_or_continuation_mixed_with_commentary'
        basis = 'Manual review of extracted page in context for targeted findings; not exhaustive incident annotation.'
    head_lines = [re.sub(r'\s+', ' ', line).strip() for line in body.splitlines() if line.strip()]
    page_classes.append({'physical_page': n,
                         'printed_number_at_start_matches_physical_page': bool(re.match(rf'^\s*{n}\b', text)),
                         'classification': classification, 'classification_basis': basis,
                         'manual_targeted_page_review': n in manual_pages,
                         'all_text_screened': True, 'character_count': len(body), 'token_count': len(words),
                         'first_text_line': head_lines[0][:200] if head_lines else None,
                         'textual_report_terms': report_terms, 'textual_uncertainty_or_commentary_terms': opinion_terms,
                         'year_mentions_not_inferred_event_dates': years,
                         'catalog_ids_declaring_page': cp['referencing_records'],
                         'matching_5gram_percent_not_incident_recall': cp['match_5gram_percent'],
                         'candidate_missing_run_count': len(cp['candidate_missing_runs']),
                         'finding_ids': [f['id'] for f in findings if n in f['physical_pages']]})

result = {
    'audit_title': 'Bobbie Short Part 2 extraction completeness and incident-boundary audit',
    'audited_at': datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z'),
    'source_pdf': source['source'], 'source_pdf_sha256': source['sha256'],
    'source_extracted_text': source_path.relative_to(ROOT).as_posix(),
    'source_extracted_text_sha256': hashlib.sha256(source_path.read_bytes()).hexdigest(),
    'catalog_path': catalog_path.relative_to(ROOT).as_posix(),
    'catalog_sha256': hashlib.sha256(catalog_path.read_bytes()).hexdigest(),
    'parent_coverage_path': 'data/analysis/bobbie-short-audit/coverage.json',
    'scope': {
        'physical_pages': 406, 'part2_catalog_rows': 250, 'all_pages_full_text_computationally_screened': True,
        'all_pages_have_classification': True,
        'manual_targeted_full_extracted_page_review': sorted(manual_pages),
        'manual_targeted_full_extracted_page_review_count': len(manual_pages),
        'manual_inspection_of_every_page_every_account': False,
        'all_parent_missing_run_candidates_inspected_in_page_and_catalog_context': True,
        'candidate_pages': len(dispositions), 'candidate_runs': len(run_ledger),
        'pdf_pages_visually_rendered_or_reviewed': [],
        'external_source_truth_or_fact_check_performed': False,
        'catalog_modified': False,
        'incident_recall_or_unique_incident_count_established': False
    },
    'summary': {
        'conclusion': 'The catalog is incomplete as an extraction and is not an incident-level dataset. It preserves much narrative text but omits entire accounts and account sections, splits some accounts, merges others, promotes commentary into rows, and misassigns dates and locations.',
        'normalized_5word_text_match_percent_from_parent': part['text_match_5gram_percent'],
        'percentage_meaning': 'Text preservation screen only, not percentage of sightings found and not factual verification.',
        'unreferenced_physical_pages': part['pages_without_catalog_reference'],
        'extracted_page_number_mismatches': [p['physical_page'] for p in page_classes if not p['printed_number_at_start_matches_physical_page']],
        'confirmed_findings': len(findings),
        'finding_categories': dict(Counter(f['category'] for f in findings)),
        'page_classification_counts': dict(Counter(p['classification'] for p in page_classes)),
        'missing_run_disposition_counts': dict(Counter(r['disposition'] for r in run_ledger)),
        'candidate_runs_explained_as_ocr_or_table_order_only': 0,
        'first_six_road_account_groups_missing': ['P2-O01', 'P2-O02', 'P2-O03', 'P2-O04', 'P2-O05', 'P2-O06'],
        'counting_warning': 'Finding counts and missing-run counts are not counts of unique sightings. A source account can contain several encounters; one missing paragraph can contain several cases; continuation fragments and commentary must not be counted as independent evidence.'
    },
    'limitations': [
        'All 406 pages received full-text computational screening and a provisional page classification; only the explicitly listed targeted pages were manually read in full extracted text. This is not 406 pages of visual PDF verification or an exhaustive manual event inventory.',
        'Every parent candidate missing run >=25 normalized words was manually assessed against source context and catalog boundaries. Smaller omissions may remain undetected.',
        'Exact phrase absence was checked across both parts of all 353 narratives; a differently worded retelling elsewhere cannot be excluded without a separate event-deduplication audit.',
        'Repeated names/place names were checked for Tishomingo, Notice Creek and Nine-Mile; unrelated matches do not repair the documented omissions.',
        'No extractable text on pages29,207,405,406 does not prove those pages are blank; image review remains outstanding.',
        'Dates, claims of DNA/hair identification, alleged deaths, reported medical history and claimed explanations in the book are source assertions, not independently verified facts.',
        'The author says accounts were selected, condensed, paraphrased and sometimes names changed; even complete extraction of this book would not establish completeness of the author’s original archive.',
        'No source PDF, extracted text or existing catalog row was changed by this audit.'
    ],
    'recommended_next_step': 'Retain the current 250 Part2 rows as provenance chunks. Re-extract incident/account segments from the complete page text with separate event/report/publication dates; separate witness statements from author commentary; label evidence type and disputed/hoax status; link source spans and repeated cases; manually review before geocoding or independent frequency analysis.',
    'findings': findings,
    'candidate_missing_run_dispositions': run_ledger,
    'pages': page_classes
}
assert len(page_classes) == 406
assert [p['physical_page'] for p in page_classes] == list(range(1, 407))
assert len(run_ledger) == 48
assert len({f['id'] for f in findings}) == len(findings)
assert result['catalog_sha256'] == coverage['catalog_sha256']
out = ROOT / 'research/bobbie-short-part2-audit.json'
out.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
print(json.dumps({'file': str(out), 'findings': len(findings), 'pages': len(page_classes),
                  'missing_runs_reviewed': len(run_ledger), 'manual_targeted_pages': len(manual_pages)}, indent=2))
