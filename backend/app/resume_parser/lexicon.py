"""Word lists used by the rule-based extractors."""

import re

CITIES = {
    # Pakistan
    "islamabad", "rawalpindi", "lahore", "karachi", "peshawar", "quetta", "multan", "faisalabad",
    "hyderabad", "sialkot", "gujranwala", "abbottabad", "bahawalpur", "sargodha", "sukkur", "mardan",
    "gujrat", "jhelum", "taxila", "wah cantt", "murree", "mirpur", "muzaffarabad", "gilgit", "sahiwal",
    "okara", "sheikhupura", "larkana", "dera ismail khan", "kohat", "chakwal", "attock", "swat", "mansehra",
    # Common international
    "dubai", "abu dhabi", "riyadh", "jeddah", "doha", "london", "manchester", "new york", "san francisco",
    "toronto", "berlin", "kuala lumpur", "singapore", "istanbul", "sydney", "melbourne", "seattle",
    "austin", "boston", "chicago", "paris", "amsterdam", "dublin", "remote",
}
COUNTRIES = {
    "pakistan", "uae", "united arab emirates", "saudi arabia", "ksa", "qatar", "uk", "united kingdom",
    "usa", "us", "united states", "canada", "germany", "malaysia", "singapore", "turkey", "australia",
    "india", "china", "france", "netherlands", "ireland", "oman", "bahrain", "kuwait",
}
WORK_MODES = {"remote", "hybrid", "on-site", "onsite", "on site", "wfh"}

TITLE_WORDS = {
    "engineer", "developer", "intern", "internship", "analyst", "manager", "assistant", "lead", "designer",
    "consultant", "specialist", "architect", "scientist", "officer", "associate", "executive",
    "coordinator", "administrator", "tester", "qa", "trainee", "head", "director", "teacher", "lecturer",
    "researcher", "programmer", "technician", "representative", "admin", "instructor", "tutor",
    "president", "secretary", "volunteer", "freelancer", "freelance", "founder", "co-founder", "cto",
    "ceo", "sqa", "devops", "sre", "fellow", "apprentice", "mentor", "supervisor", "advisor", "writer",
}
ORG_WORDS = {
    "ltd", "ltd.", "limited", "inc", "inc.", "llc", "pvt", "pvt.", "private", "solutions", "technologies",
    "technology", "tech", "systems", "labs", "lab", "software", "softwares", "company", "co.", "corp",
    "corporation", "group", "bank", "university", "college", "institute", "department", "agency",
    "studio", "studios", "digital", "consulting", "services", "enterprises", "international", "global",
    "networks", "ventures", "foundation", "academy", "school", "hospital", "ministry", "authority",
    "telecom", "pakistan", "fiverr", "upwork", "(fictional)", "media", "innovations", "logics", "soft",
    "it", "hub", "partners", "industries", "organization", "organisation", "ngo",
}

INSTITUTION_RE = re.compile(
    r"\b(?:(?:University|Universiti|College|Institute|School|Academy|Campus|Polytechnic)(?:s|ies)?|Faculty|"
    r"NUST|FAST|COMSATS|LUMS|NUML|IBA|PIEAS|UET|GIKI|NED|QAU|IIUI|Bahria|Riphah|SZABIST|"
    r"Beaconhouse|Roots|PIAIC|Board of Intermediate|BISE|FBISE)\b",
    re.I,
)

ISSUERS = [
    "Amazon Web Services", "AWS", "Google Cloud", "Google", "Microsoft", "Meta", "IBM", "Cisco", "Oracle",
    "Coursera", "Udemy", "edX", "Udacity", "DataCamp", "LinkedIn Learning", "HackerRank", "freeCodeCamp",
    "Kaggle", "PMI", "Scrum.org", "Scrum Alliance", "CompTIA", "Stanford Online", "DeepLearning.AI",
    "NAVTTC", "DigiSkills", "Huawei", "Red Hat", "MongoDB University", "HubSpot", "Simplilearn",
    "Great Learning", "Alibaba Cloud", "PIAIC", "Saylani", "Harvard", "MIT", "W3Schools", "Codecademy",
    "Sololearn", "Linux Foundation", "Salesforce", "Adobe", "NVIDIA", "Tableau", "Pluralsight",
]

SPOKEN_LANGUAGES = [
    "English", "Urdu", "Punjabi", "Pashto", "Sindhi", "Balochi", "Saraiki", "Hindko", "Kashmiri",
    "Arabic", "Persian", "Farsi", "French", "German", "Spanish", "Chinese", "Mandarin", "Turkish",
    "Hindi", "Japanese", "Korean", "Italian", "Russian", "Portuguese", "Bengali", "Malay",
]
PROFICIENCY = [
    "native", "mother tongue", "bilingual", "fluent", "professional", "full professional",
    "professional working", "proficient", "advanced", "upper intermediate", "intermediate",
    "conversational", "basic", "elementary", "beginner", "limited working", "working knowledge", "c1",
    "c2", "b1", "b2", "a1", "a2", "ielts", "first language",
]


def is_place(text: str) -> bool:
    """True if every comma-separated part is a known city/country/work mode."""
    parts = [p.strip().lower().strip(".") for p in re.split(r"[,/]", text) if p.strip()]
    return bool(parts) and all(p in CITIES or p in COUNTRIES or p in WORK_MODES for p in parts)


def has_place(text: str) -> bool:
    low = text.lower()
    return any(re.search(rf"\b{re.escape(c)}\b", low) for c in CITIES | COUNTRIES)


def words(text: str) -> set[str]:
    return {w.strip(".,()").lower() for w in re.split(r"[\s/,]+", text) if w}
