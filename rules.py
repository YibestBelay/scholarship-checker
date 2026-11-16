"""Eligibility rules: sort each post into "worth checking", "have a look" or "skip".

The rules only read the post's own text, so they can be wrong. They exist to hide the
obvious no's (wrong region, students only, other nationalities, paid events). The real
decision always comes from the official page.

Tune the checker by editing the word lists below.
"""
from __future__ import annotations

import calendar
import re
from dataclasses import dataclass, field
from datetime import date

WORTH, MAYBE, SKIP = "worth", "maybe", "skip"


@dataclass
class Profile:
    birth_year: int
    birth_month: int
    nationality: str  # e.g. "Ethiopia"

    def age_on(self, day: date) -> int:
        return day.year - self.birth_year - (1 if day.month < self.birth_month else 0)


@dataclass
class Verdict:
    bucket: str
    skip_reasons: list[str] = field(default_factory=list)
    good_signs: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _words(*fragments: str) -> re.Pattern[str]:
    """Match any fragment as a whole word (works for 'u.s.' and 'türkiye' too)."""
    return re.compile(r"(?<![a-z0-9])(?:" + "|".join(fragments) + r")(?![a-z0-9])")


# --- Where you want to go (matched in the title, Telegram headline and site categories) ---
TARGET_PLACES = _words(
    "europe", "european", "erasmus", "usa", r"u\.s\.a?\.?", "united states", "america", "american",
    "canada", "canadian", "uk", "united kingdom", "britain", "british", "england", "scotland", "wales",
    "ireland", "irish", "germany", "german", "france", "french", "netherlands", "dutch", "belgium",
    "belgian", "switzerland", "swiss", "austria", "austrian", "italy", "italian", "spain", "spanish",
    "portugal", "portuguese", "sweden", "swedish", "norway", "norwegian", "denmark", "danish",
    "finland", "finnish", "iceland", "poland", "polish", "hungary", "hungarian", "czech", "czechia",
    "slovakia", "slovenia", "croatia", "estonia", "latvia", "lithuania", "luxembourg", "greece",
    "greek", "cyprus", "malta", "romania", "bulgaria", "serbia", "türkiye", "turkey", "turkish",
    "geneva", "brussels", "vienna", "london", "paris", "berlin", "munich", "amsterdam", "oxford",
    "cambridge", "zurich", "lausanne", "epfl", "eth", "cern", "toronto", "montreal", "vancouver",
    "new york", "washington", "harvard", "stanford", "yale", "mit",
)

# Places outside Europe and North America. A post is skipped only if it names one of these
# and none of the target places.
OTHER_PLACES = _words(
    "china", "chinese", "japan", "japanese", "korea", "korean", "taiwan", "hong kong", "macau",
    "singapore", "malaysia", "thailand", "indonesia", "vietnam", "philippines", "india", "pakistan",
    "bangladesh", "nepal", "sri lanka", "qatar", "uae", "dubai", "abu dhabi", "saudi", "kuwait",
    "oman", "bahrain", "israel", "australia", "australian", "new zealand", "south africa", "kenya",
    "rwanda", "nigeria", "ghana", "egypt", "morocco", "tunisia", "brazil", "mexico", "chile",
    "argentina", "colombia", "russia", "kazakhstan", "uzbekistan", "brunei", "tsinghua", "peking",
    "kaist", "kaust", "riken", "utokyo", "yenching",
)

# --- Title rules ---
GUIDE = _words(r"how to", r"step[- ]by[- ]step", "guide", "tips", "list of", r"top \d+", r"\d+ best")
WOMEN_ONLY = _words("women", "woman", "female", "girls?")
POSTDOC = _words(r"post-?doc(?:toral)?s?")
BACHELOR_STUDY = _words(r"bachelor'?s?", "undergraduate")
GRADUATE_STUDY = _words(r"master'?s?", "masters", "graduate", "postgraduate", "phd", "doctoral", "msc", "mba")
SUMMER_STUDENT = _words(
    r"summer (?:research|students?|school|program|programme|internships?|fellowships?|camp|intern|"
    r"undergraduate|scholars)",
    "amgen scholars", "surf", "reu", "undergraduate research",
)
CONFERENCE = _words("conference", "forum", "summit", "congress", "youth festival", "model un")
FUNDED_SEATS = re.compile(r"\d+\s+(?:fully[- ])?funded seats|(?<![a-z])funded seats(?![a-z])")
OTHER_NATIONALITY = _words(
    r"for (?:pakistani|indian|nigerian|kenyan|bangladeshi|ghanaian|egyptian|nepali|nepalese|"
    r"sri lankan|filipino|indonesian|vietnamese|chinese|american|us|u\.s\.|canadian|british|uk|eu|"
    r"european|syrian|afghan|palestinian|ukrainian|turkish|iranian|iraqi|latin american|caribbean|"
    r"asian) (?:students|citizens|nationals|applicants|youth|women|scholars)"
)

# --- Body rules ---
RECENT_GRADUATES = re.compile(
    r"recent(?:ly)? graduat|graduates? (?:are|is) (?:also )?eligible|"
    r"(?:students|graduates) (?:and|or) (?:recent )?graduates|recent alumni|no longer (?:a )?student"
)
ENROLLED_CLAUSE = re.compile(
    r"(?<![a-z])(?:must|should|needs? to)\s+(?:be|remain|still be)\s+(?:currently\s+|actively\s+)?"
    r"enrolled(?![a-z])[^.;\n]{0,120}"
)
STUDENT_LEVEL = re.compile(r"bachelor|undergraduate|(?:first|second|third|fourth|final) year|high school|secondary school")
STUDENT_ONLY = re.compile(
    r"enrolled in (?:a|an|their) (?:bachelor|undergraduate)|"
    r"current(?:ly enrolled)? (?:bachelor'?s|undergraduate) students?|"
    r"open (?:only )?to (?:current |currently enrolled )?(?:undergraduate|bachelor'?s) students|"
    r"undergraduate students (?:only|who are)"
)
CITIZENSHIP_ONLY = [
    re.compile(p)
    for p in (
        r"citizens? of the united states",
        r"(?<!non-)(?<!non )(?<![a-z])u\.?s\.? citizens?(?:hip)?(?![a-z])",
        r"(?<![a-z])american citizens?(?![a-z])",
        r"permanent residents? of the (?:u\.?s\.?|united states)",
        r"(?<!non-)(?<!non )(?<![a-z/-])(?:eu/eea|eu|eea) (?:citizens|nationals)(?![a-z])",
        r"citizens? of (?:an? )?(?:eu|eea|european union) (?:member )?(?:state|country|countries)",
        r"citizens? of (?:eligible )?commonwealth",
        r"(?<![a-z])uk (?:citizens|nationals)(?![a-z])",
        r"(?<![a-z])canadian citizens?(?![a-z])",
    )
]
NEGATED_AFTER = re.compile(r"^[^.;\n]{0,40}?(?:not eligible|ineligible|cannot apply|can't apply|are excluded|may not apply|are not)")
OPEN_TO_ALL = re.compile(
    r"(?<![a-z])(?:all|any) (?:countries|nationalities|nationality|country)(?![a-z])|"
    r"regardless of (?:nationality|citizenship)|"
    r"open to (?:applicants|students|candidates|youth|young people|participants) (?:from|of) (?:all|any)|"
    r"international (?:students|applicants) (?:are eligible|can apply|may apply)"
)
COUNTRY_LIST_TRIGGER = re.compile(
    r"eligible countries|following countries|countries (?:are )?eligible|"
    r"list of (?:eligible |participating )?countries|(?:citizens?|nationals) of (?:the )?(?:eligible|following|listed)"
)
COUNTRY_NAMES = _words(
    "afghanistan", "algeria", "angola", "bangladesh", "belize", "benin", "bhutan", "bolivia", "botswana",
    "burkina faso", "burundi", "cambodia", "cameroon", "chad", "comoros", "congo", "djibouti", "dominica",
    "egypt", "eritrea", "eswatini", "fiji", "gabon", "gambia", "ghana", "grenada", "guatemala", "guinea",
    "guyana", "haiti", "honduras", "india", "indonesia", "jamaica", "jordan", "kenya", "kiribati", "laos",
    "lebanon", "lesotho", "liberia", "madagascar", "malawi", "malaysia", "maldives", "mali", "mauritania",
    "mauritius", "morocco", "mozambique", "myanmar", "namibia", "nauru", "nepal", "nicaragua", "niger",
    "nigeria", "pakistan", "papua new guinea", "philippines", "rwanda", "samoa", "senegal",
    "sierra leone", "solomon islands", "somalia", "south africa", "south sudan", "sri lanka", "sudan",
    "syria", "tanzania", "togo", "tonga", "tunisia", "tuvalu", "uganda", "vanuatu", "vietnam", "yemen",
    "zambia", "zimbabwe",
)
AGE_RANGE = re.compile(
    r"(?:between|aged?|ages|age limit:?|age range:?)\s+(?:the ages? of\s+)?(\d{2})\s*(?:-|–|—|and|to)\s*(\d{2})"
)
AGE_MAX_INCLUSIVE = re.compile(
    r"(?:not (?:be )?older than|no older than|maximum age(?: limit)?(?: of| is|:)?|age limit(?: of| is|:)?|"
    r"up to (?:the )?age(?: of)?|not (?:exceed|be over)(?: the age of)?)\s+(\d{2})(?!\s*(?:-|–|—|to|and)\s*\d)"
)
AGE_MAX_EXCLUSIVE = re.compile(r"(?:younger than|under the age of|below the age of|under|below)\s+(\d{2})")
AGE_OR_YOUNGER = re.compile(r"(\d{2})\s+years?(?: of age| old)?\s+or (?:younger|less|below|under)")
NOT_AN_AGE = re.compile(r"experience|hours|semester|credit|months|pages|words|minutes|percent|%")
FEE_AMOUNT = re.compile(
    r"(?:application|registration|participation|handling|processing|admin(?:istration)?|enrol?ment|"
    r"non-refundable)\s+fees?(?![a-z])[^.\n]{0,40}?(?:€|\$|£|usd|eur|chf|cad|gbp|aud)\s?\d|"
    r"(?:€|\$|£)\s?\d[\d,.]*\s*(?:usd|eur|cad|chf)?\s*(?:application|registration|participation|handling|"
    r"processing) fee|(?<![a-z])deposit(?![a-z])[^.\n]{0,30}?(?:€|\$|£|usd|eur|cad)\s?\d"
)
NO_FEE = re.compile(
    r"(?<![a-z])no (?:application |registration |program(?:me)? |participation )?fees?(?![a-z])|"
    r"free (?:to apply|of charge)|fee[- ]free|without (?:any )?(?:application )?fee|"
    r"application fee:? (?:none|not required|waived)"
)
NO_TEST = re.compile(
    r"(?<![a-z])no (?:ielts|toefl|english (?:language )?(?:test|certificate))(?![a-z])|"
    r"(?:ielts|toefl)(?: or (?:toefl|ielts))? (?:is |are )?not (?:required|mandatory|needed)|"
    r"without (?:ielts|toefl)|medium of instruction|english[- ]medium"
)
TEST_NEEDED = re.compile(r"(?<![a-z])(?:ielts|toefl)(?![a-z])[^.\n]{0,60}?(?:required|minimum|overall|score of|band|\b[5-9]\.[05]\b)")
EXPERIENCE_YEARS = re.compile(
    r"(?:at least|minimum(?: of)?|a minimum of)\s+(two|three|four|five|six|[2-9])\+?\s*(?:years?|yrs)['’]?\s+"
    r"(?:of\s+)?(?:relevant\s+|professional\s+|work\s+|full[- ]time\s+|post[- ]?graduate\s+)*(?:work\s+)?experience"
)
WORK_HOURS = re.compile(r"(\d,?\d{3})\s+(?:work(?:ing)?\s+)?hours\s+of\s+(?:work\s+)?experience|(\d,?\d{3})\s+work(?:ing)?\s+hours")
MASTERS_NEEDED = re.compile(
    r"(?:must|should|needs? to) (?:hold|have)(?: completed)? (?:a |an )?master'?s(?: degree)?|"
    r"master'?s degree (?:is )?(?:required|mandatory)|hold(?:ing)? a master'?s degree"
)
FULLY_FUNDED = re.compile(r"fully[- ]funded|full scholarship|full funding|all expenses (?:paid|covered)")
AFRICA = _words("africa", "african", r"developing countr(?:y|ies)", "least developed", r"low[- ]income countr(?:y|ies)", "global south")
ERASMUS_MUNDUS = re.compile(r"erasmus mundus")


def _normalize(text: str) -> str:
    return text.lower().replace("’", "'").replace("‘", "'")


def _without_cross_links(body: str) -> str:
    """Drop the site's 'Check <other scholarship>' lines; they describe other posts."""
    return "\n".join(line for line in body.splitlines() if not line.startswith(("check ", "also check", "read also")))


def _negated(text: str, end: int) -> bool:
    return bool(NEGATED_AFTER.search(text[end:end + 60]))


def _age_limits(body: str) -> list[int]:
    """Maximum ages stated in the text (only numbers that read like an age limit)."""
    limits: list[int] = []

    def plausible(match: re.Match[str], value: int) -> bool:
        window = body[max(0, match.start() - 40): match.end() + 30]
        return 18 <= value <= 60 and ("age" in window or "old" in window or "years" in window) and not NOT_AN_AGE.search(window)

    for m in AGE_RANGE.finditer(body):
        low, high = int(m.group(1)), int(m.group(2))
        if 15 <= low < high and plausible(m, high):
            limits.append(high)
    for m in AGE_MAX_INCLUSIVE.finditer(body):
        if plausible(m, int(m.group(1))):
            limits.append(int(m.group(1)))
    for m in AGE_MAX_EXCLUSIVE.finditer(body):
        value = int(m.group(1))
        negated = "not" in body[max(0, m.start() - 8): m.start()]  # "must not be under 18" is a minimum age
        if value >= 21 and not negated and plausible(m, value):  # "under 18" is usually a consent rule
            limits.append(value - 1)
    for m in AGE_OR_YOUNGER.finditer(body):
        if plausible(m, int(m.group(1))):
            limits.append(int(m.group(1)))
    return limits


def classify(post, profile: Profile, today: date) -> Verdict:
    """Decide what to do with one post. `post` needs title, headlines, categories and text."""
    headline = _normalize(" | ".join([post.title, *post.headlines]))
    place_text = _normalize(" | ".join([post.title, *post.headlines, *post.categories]))
    categories = _normalize(" | ".join(post.categories))
    body = _without_cross_links(_normalize(post.text))
    everything = f"{place_text}\n{body}"
    nationality = profile.nationality.lower()
    verdict = Verdict(bucket=MAYBE)
    skip, good, warn = verdict.skip_reasons, verdict.good_signs, verdict.warnings
    recent_grads_ok = bool(RECENT_GRADUATES.search(body))

    # Region
    target = TARGET_PLACES.search(place_text)
    other = OTHER_PLACES.search(place_text)
    if other and not target:
        skip.append(f"outside Europe and North America ({other.group(0).title()})")
    if target:
        good.append(target.group(0).upper() if len(target.group(0)) <= 3 else target.group(0).title())

    # What kind of opportunity
    if GUIDE.search(headline):
        skip.append("a guide or list, not an opportunity")
    if WOMEN_ONLY.search(headline):
        skip.append("for women only")
    if POSTDOC.search(headline):
        skip.append("for people who already have a PhD")
    if BACHELOR_STUDY.search(headline) and not GRADUATE_STUDY.search(headline) and not SUMMER_STUDENT.search(headline):
        skip.append("for bachelor's study; you already have two degrees")
    nationality_match = OTHER_NATIONALITY.search(headline)
    if nationality_match:
        skip.append(f"only {nationality_match.group(0)}")
    if re.search(r"paid|fee[- ]based", categories):
        skip.append("the site files it under paid or fee-based events")
    if FUNDED_SEATS.search(headline):
        skip.append("an event selling most seats, with a few 'funded seats' (usually a paid event)")
    if SUMMER_STUDENT.search(headline):
        if recent_grads_ok:
            warn.append("summer programme: usually for current students, but it mentions recent graduates")
        else:
            skip.append("summer programmes like this are for current students")

    # Students only
    student_clause = next((m.group(0) for m in ENROLLED_CLAUSE.finditer(body) if STUDENT_LEVEL.search(m.group(0))), None)
    if (student_clause or STUDENT_ONLY.search(body)) and not SUMMER_STUDENT.search(headline):
        if recent_grads_ok:
            warn.append("may be for current students only; it also mentions recent graduates")
        else:
            skip.append("for current students only")

    # Citizenship
    open_to_all = bool(OPEN_TO_ALL.search(body))
    if open_to_all:
        good.append("open to all nationalities")
    for pattern in CITIZENSHIP_ONLY:
        found = next((m for m in pattern.finditer(body) if not _negated(body, m.end())), None)
        if found:
            if open_to_all:
                warn.append(f"mentions “{found.group(0)}”: check who can apply")
            else:
                skip.append(f"only for certain citizens (“{found.group(0)}”)")
            break
    for trigger in COUNTRY_LIST_TRIGGER.finditer(body):
        window = body[trigger.start(): trigger.start() + 2500]
        names = {m.group(0) for m in COUNTRY_NAMES.finditer(window)}
        if len(names) >= 5 and nationality not in window:
            skip.append(f"has a list of eligible countries and {profile.nationality} isn't on it")
            break
    if nationality in everything:
        good.append(f"mentions {profile.nationality}")
    elif AFRICA.search(everything):
        good.append("mentions Africa or developing countries")

    # Age
    limits = _age_limits(body)
    if limits:
        limit, age = min(limits), profile.age_on(today)
        if limit < age:
            skip.append(f"age limit {limit}; you are {age}")
        elif limit == age:
            month = calendar.month_name[profile.birth_month]
            warn.append(f"age limit {limit}: you turn {age + 1} in {month}, so check the date it is measured on")

    # Money, English, experience, degree
    if FULLY_FUNDED.search(everything):
        good.append("says fully funded")
    if NO_FEE.search(body):
        good.append("no fee mentioned")
    if FEE_AMOUNT.search(body):
        warn.append("mentions a fee or deposit: check every cost before applying")
    is_conference = bool(CONFERENCE.search(headline)) and "fellowship" not in headline
    if is_conference:
        warn.append("a short event, not a study place; such events often charge fees, so check every cost")
    if ERASMUS_MUNDUS.search(everything):
        good.append("Erasmus Mundus")
    if NO_TEST.search(body):
        good.append("may not need IELTS/TOEFL")
    elif TEST_NEEDED.search(body):
        warn.append("may need IELTS or TOEFL")
    experience = EXPERIENCE_YEARS.search(body)
    if experience:
        warn.append(f"asks for at least {experience.group(1)} years of work experience")
    hours = WORK_HOURS.search(body)
    if hours:
        warn.append(f"asks for {hours.group(1) or hours.group(2)} hours of work experience")
    masters = next((m for m in MASTERS_NEEDED.finditer(body) if not _negated(body, m.end())), None)
    if masters:
        warn.append("needs a master's degree")

    verdict.good_signs = list(dict.fromkeys(good))
    verdict.warnings = list(dict.fromkeys(warn))
    verdict.skip_reasons = list(dict.fromkeys(skip))
    if verdict.skip_reasons:
        verdict.bucket = SKIP
    elif target and not is_conference and ("says fully funded" in verdict.good_signs or len(verdict.good_signs) >= 3):
        verdict.bucket = WORTH
    return verdict
