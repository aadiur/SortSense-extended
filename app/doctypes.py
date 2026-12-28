"""
Document-type registry and evidence scoring (offline, no LLM).

One table drives classification, folder matching and instruction parsing, so
"electricity bill" means the same thing everywhere in the app.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache


@dataclass(frozen=True)
class DocType:
    slug: str
    label: str                          # human name, used in filenames
    category: str                       # default destination folder
    strong: tuple[str, ...]             # phrases that all but identify the type
    keywords: tuple[str, ...]           # supporting words
    aliases: tuple[str, ...] = ()       # what people call it (folders, instructions)
    headings: tuple[str, ...] = ()      # decisive only when used as a heading
    study: bool = False                 # academic: subject and academic year matter
    record: bool = False                # named "<sender> <label> <date>" rather than by title
    names: tuple[tuple[str, str], ...] = ()   # a phrase that gives the document a more precise name


DOC_TYPES: tuple[DocType, ...] = (
    DocType("question_paper", "Question Paper", "Education",
            ("question paper", "examination paper", "midterm exam", "final exam", "end semester exam",
             "midterm examination", "final examination", "quiz paper", "exam paper", "sample paper"),
            ("exam", "examination", "midterm", "quiz", "test paper", "maximum marks", "max marks", "answer all"),
            ("exam papers", "exams", "examination papers", "question papers", "previous year papers", "test papers", "pyq"),
            study=True),
    DocType("assignment", "Assignment", "Education",
            ("programming assignment", "lab assignment", "homework assignment", "assignment 1", "assignment 2",
             "assignment 3", "assignment 4", "assignment 5", "assignment no", "lab report"),
            ("assignment", "homework", "lab task", "exercise", "submitted by", "submission date"),
            ("assignments", "homework", "lab reports"), ("assignment", "homework"), study=True),
    DocType("lecture_notes", "Lecture Notes", "Education",
            ("lecture notes", "class notes", "study notes", "course notes", "module notes", "revision notes"),
            ("lecture", "notes", "slides", "chapter", "module"),
            ("notes", "lecture notes", "class notes", "study notes", "lectures"), study=True),
    DocType("syllabus", "Syllabus", "Education",
            ("course syllabus", "course outline", "curriculum outline"),
            ("syllabus", "curriculum", "course objectives", "course outcomes"),
            ("syllabus", "curriculum", "course outline"), ("syllabus",), study=True),
    DocType("admit_card", "Admit Card", "Education",
            ("admit card", "hall ticket"), ("roll no", "register number", "exam centre", "centre of examination", "examination",
             "examinations", "reporting time"),
            ("admit cards", "hall tickets"), record=True, names=(("hall ticket", "Hall Ticket"),)),
    DocType("marksheet", "Marksheet", "Education",
            ("mark sheet", "marksheet", "grade card", "academic transcript", "statement of marks", "grade sheet", "semester results"),
            ("cgpa", "sgpa", "marks obtained", "grade", "roll no", "transcript"),
            ("marksheets", "mark sheets", "grade cards", "transcripts", "results"), record=True,
            names=(("grade sheet", "Grade Sheet"), ("grade card", "Grade Card"), ("academic transcript", "Academic Transcript"))),
    DocType("research_paper", "Research Paper", "Research",
            ("proceedings of", "conference on", "ieee transactions", "acm transactions", "arxiv", "research paper"),
            ("abstract", "introduction", "conclusion", "references", "methodology", "related work"),
            ("research papers", "research", "papers", "journal articles", "thesis", "dissertation"),
            ("abstract",), study=True),
    DocType("circular", "Circular", "Circulars",
            ("official circular", "university circular", "academic circular", "advisory and circular",
             "office of the registrar", "office of the dean", "notification ref", "circular no", "circular ref",
             "notice for the attention", "academic section", "rescheduling of", "practical examinations",
             "scholarship renewal", "hostel fee payment notice", "course registration guidelines"),
            ("circular", "notification", "notice", "advisory", "announcement"),
            ("circulars", "notices", "notifications", "announcements"), ("circular", "notice")),
    DocType("electricity_bill", "Electricity Bill", "Utilities",
            ("electricity bill", "electric bill", "energy bill", "power bill", "electricity charges", "electricity consumption",
             "electricity supply", "electricity board", "eb bill", "tangedco", "tneb", "bescom", "kseb"),
            ("units consumed", "kwh", "consumer no", "consumer number", "meter reading", "meter no", "sanctioned load",
             "bill month", "electricity", "amount payable", "due date"),
            ("electricity bills", "electricity", "electric bills", "power bills", "energy bills"), record=True),
    DocType("water_bill", "Water Bill", "Utilities",
            ("water bill", "water charges", "sewerage charges"),
            ("consumer no", "meter reading", "water", "jal board", "kilolitre", "amount payable", "due date"),
            ("water bills", "water"), record=True),
    DocType("gas_bill", "Gas Bill", "Utilities",
            ("gas bill", "piped natural gas", "lpg invoice", "lpg cylinder"),
            ("consumer no", "gas", "scm", "meter reading", "cylinder", "amount payable", "due date"),
            ("gas bills", "gas"), record=True),
    DocType("phone_bill", "Phone Bill", "Utilities",
            ("mobile bill", "phone bill", "postpaid bill", "telephone bill", "broadband bill", "internet bill",
             "prepaid recharge", "recharge receipt"),
            ("mobile number", "validity", "monthly rental", "bill period", "data usage", "postpaid", "broadband", "plan charges", "amount payable", "due date"),
            ("phone bills", "mobile bills", "internet bills", "broadband bills", "telephone bills"), record=True,
            names=(("recharge receipt", "Recharge Receipt"), ("prepaid recharge", "Recharge Receipt"), ("broadband bill", "Broadband Bill"))),
    DocType("invoice", "Invoice", "Finance",
            ("tax invoice", "invoice no", "invoice number", "invoice date", "bill to", "proforma invoice"),
            ("invoice", "billing", "billed to", "amount due", "payment due", "total amount", "subtotal", "gstin",
             "vendor", "total", "qty", "due date"),
            ("invoices",), ("invoice",), record=True),
    DocType("receipt", "Receipt", "Finance",
            ("payment receipt", "fee receipt", "receipt no", "receipt number", "receipt for", "cash receipt",
             "payment received", "purchase receipt", "payment successful", "upi transaction id", "order summary"),
            ("receipt", "total amount paid", "amount paid", "paid", "transaction id", "fees", "fee payment", "total", "bill total", "paid via",
             "order id"),
            ("receipts", "fee receipts", "payment receipts"), ("receipt",), record=True,
            names=(("property tax", "Property Tax Receipt"), ("donation receipt", "Donation Receipt"), ("tuition fee", "Tuition Fee Receipt"), ("fee receipt", "Fee Receipt"), ("order summary", "Order Receipt"),
                   ("payment successful", "Payment Receipt"))),
    DocType("bank_statement", "Bank Statement", "Finance",
            ("account statement", "bank statement", "statement of account", "credit card statement", "statement period"),
            ("opening balance", "closing balance", "account number", "account no", "ifsc", "withdrawal", "deposit",
             "debit", "credit", "statement", "minimum amount due", "credit limit"),
            ("bank statements", "statements", "account statements", "bank", "banking"), record=True,
            names=(("credit card statement", "Credit Card Statement"),)),
    DocType("payslip", "Payslip", "Finance",
            ("salary slip", "payslip", "pay slip", "salary statement"),
            ("gross salary", "net pay", "basic pay", "deductions", "employee id", "provident fund", "salary"),
            ("payslips", "pay slips", "salary slips", "salary"), record=True),
    DocType("tax_document", "Tax Document", "Taxes",
            ("income tax return", "form 16", "form w 2", "form 1099", "itr acknowledgement", "tax return",
             "form no 16", "tax deducted at source", "interest certificate"),
            ("assessment year", "financial year", "tds", "pan", "taxable income", "income tax"),
            ("tax documents", "tax returns", "taxes", "tax", "income tax", "itr", "tax papers"), record=True,
            names=(("interest certificate", "Interest Certificate"), ("form no 16", "Form 16"), ("form 16", "Form 16"), ("income tax return", "Income Tax Return"))),
    DocType("insurance", "Insurance Policy", "Insurance",
            ("insurance policy", "policy schedule", "certificate of insurance", "policy number"),
            ("sum insured", "sum assured", "premium", "insured", "policy holder", "nominee", "insurance"),
            ("insurance", "insurance policies", "policies"), record=True),
    DocType("resume", "Resume", "Resumes",
            ("curriculum vitae",),
            ("work experience", "experience", "education", "skills", "projects", "certifications", "objective"),
            ("resumes", "resume", "cv", "cvs", "curriculum vitae"), ("resume", "cv"), record=True),
    DocType("offer_letter", "Offer Letter", "Employment",
            ("offer letter", "offer of employment", "appointment letter", "letter of appointment", "experience letter",
             "relieving letter", "worked with us", "pleased to offer you", "was employed with us"),
            ("joining date", "compensation", "designation", "employment", "ctc", "probation", "date of joining"),
            ("offer letters", "employment", "appointment letters"), record=True,
            names=(("experience letter", "Experience Letter"), ("worked with us", "Experience Letter"), ("relieving letter", "Relieving Letter"),
                   ("appointment letter", "Appointment Letter"))),
    DocType("contract", "Agreement", "Legal",
            ("rental agreement", "rent agreement", "lease agreement", "this agreement is made", "this agreement is entered", "sale deed",
             "power of attorney"),
            ("agreement", "contract", "lease", "party", "parties", "landlord", "tenant", "witness", "hereby",
             "terms and conditions"),
            ("contracts", "agreements", "legal", "legal documents", "lease")),
    DocType("medical_report", "Medical Report", "Medical",
            ("medical report", "blood test", "pathology report", "discharge summary", "test report", "lab test report",
             "diagnostic report", "medical certificate", "under my treatment", "medical fitness", "prescription", "rx", "radiology report",
             "complete blood count", "lipid profile", "thyroid profile", "urine analysis", "mri", "ct scan", "x ray", "ultrasound",
             "after food", "before food", "covid 19 vaccination", "vaccination certificate", "immunization record"),
            ("patient", "patient name", "diagnosis", "doctor", "hospital", "specimen", "haemoglobin", "hemoglobin",
             "reference range", "dosage", "clinic", "referred by", "mbbs", "impression",
             "radiologist", "optometrist", "eye test", "sample collected", "vaccine", "dose", "tab", "clinical history"),
            ("medical", "medical reports", "health", "health records", "prescriptions", "medical records"), record=True,
            names=(("discharge summary", "Discharge Summary"), ("eye test", "Eye Prescription"), ("optometrist", "Eye Prescription"),
                   ("prescription", "Prescription"), ("rx", "Prescription"), ("after food", "Prescription"),
                   ("before food", "Prescription"), ("medical certificate", "Medical Certificate"), ("under my treatment", "Medical Certificate"), ("covid 19 vaccination", "Vaccination Certificate"),
                   ("vaccination certificate", "Vaccination Certificate"), ("mri", "MRI Report"), ("ct scan", "CT Scan Report"),
                   ("x ray", "X-Ray Report"), ("ultrasound", "Ultrasound Report"), ("blood test", "Blood Test"),
                   ("complete blood count", "Blood Test"), ("lipid profile", "Lipid Profile"), ("thyroid profile", "Thyroid Test"),
                   ("pathology report", "Pathology Report"), ("radiology report", "Radiology Report"))),
    DocType("travel_ticket", "Ticket", "Travel",
            ("boarding pass", "e ticket", "eticket", "flight ticket", "train ticket", "travel itinerary",
             "electronic reservation slip", "booking confirmation", "hotel booking", "hotel voucher", "bus ticket",
             "trip itinerary", "tour itinerary", "booking is confirmed", "booking reference",
             "reservation confirmed", "reservation ticket", "electronic visa", "visa application", "visa grant", "visa appointment", "schengen visa", "passport seva", "passport seva kendra", "appointment receipt"),
            ("pnr", "passenger", "flight", "departure", "arrival", "seat", "gate", "check in", "check out", "itinerary",
             "boarding", "boarding point", "date of journey", "journey date", "airport", "single entry", "multiple entry"),
            ("travel", "tickets", "travel tickets", "flight tickets", "boarding passes", "trips", "bookings"), record=True,
            names=(("boarding pass", "Boarding Pass"), ("hotel booking", "Hotel Booking"), ("hotel voucher", "Hotel Booking"),
                   ("electronic reservation slip", "Train Ticket"), ("train ticket", "Train Ticket"), ("bus ticket", "Bus Ticket"),
                   ("flight ticket", "Flight Ticket"), ("trip itinerary", "Trip Itinerary"), ("travel itinerary", "Travel Itinerary"),
                   ("electronic visa", "Visa"), ("visa application", "Visa Application"),
                   ("visa grant", "Visa"), ("visa appointment", "Visa Appointment"), ("passport seva", "Passport Appointment"))),
    DocType("certificate", "Certificate", "Personal",
            ("certificate of completion", "certificate of appreciation", "certificate of participation",
             "certificate of achievement", "hereby certifies that", "certifies that", "this is to certify"),
            ("certificate", "certify", "certified", "awarded to", "successfully completed"),
            ("certificates", "certifications"), ("certificate",)),
    DocType("meeting_minutes", "Meeting Minutes", "Meetings",
            ("minutes of meeting", "minutes of the board meeting", "minutes of the annual", "meeting minutes", "minutes of the meeting", "meeting notes"),
            ("agenda", "attendees", "action items", "minutes", "chaired by"),
            ("meetings", "meeting notes", "minutes", "meeting minutes"), ("agenda",)),
    DocType("letter", "Letter", "Letters",
            ("leave application", "application for leave"),
            ("dear sir", "dear madam", "yours sincerely", "yours faithfully", "thanking you", "to whom it may concern"),
            ("letters", "applications")),
    DocType("cover_letter", "Cover Letter", "Employment",
            ("cover letter", "writing to apply", "my resignation", "resignation letter", "dear hiring manager", "application for the position", "pleased to recommend", "letter of recommendation"),
            ("position", "resume", "experience", "application", "sincerely"), ("cover letters",), record=True,
            names=(("my resignation", "Resignation Letter"), ("resignation letter", "Resignation Letter"),
                   ("pleased to recommend", "Recommendation Letter"), ("letter of recommendation", "Recommendation Letter"))),
    DocType("internship", "Internship Certificate", "Employment",
            ("internship completion", "internship certificate", "completed an internship", "internship offer"),
            ("internship", "intern", "certificate", "certify", "successfully completed"), ("internships", "internship"), record=True,
            names=(("internship offer", "Internship Offer"),)),
    DocType("work_agreement", "Agreement", "Employment",
            ("non disclosure agreement", "service agreement", "employment agreement", "memorandum of understanding",
             "consulting agreement"),
            ("agreement", "party", "receiving party", "disclosing party", "confidential information", "obligations", "term",
             "this agreement is entered"), ("ndas", "nda", "service agreements"), record=True,
            names=(("non disclosure agreement", "Non-Disclosure Agreement"), ("service agreement", "Service Agreement"),
                   ("employment agreement", "Employment Agreement"), ("memorandum of understanding", "Memorandum of Understanding"))),
    DocType("proposal", "Project Proposal", "Employment",
            ("project proposal", "business proposal", "statement of work", "scope of work", "business plan"),
            ("proposal", "deliverables", "timeline", "client", "executive summary", "stakeholders"), ("proposals",), ("proposal",)),
    DocType("quotation", "Quotation", "Finance",
            ("quotation no", "quotation number", "price quotation", "estimate no"),
            ("quotation", "estimate", "valid for", "total", "unit price"), ("quotations", "quotes", "estimates"),
            ("quotation", "estimate"), record=True),
    DocType("loan_document", "Loan Letter", "Finance",
            ("sanction letter", "loan agreement", "loan statement", "loan account number", "repayment schedule", "loan account statement"),
            ("loan", "emi", "rate of interest", "repayment", "principal", "sanctioned", "tenure"), ("loans", "loan documents"), record=True,
            names=(("sanction letter", "Loan Sanction Letter"), ("loan agreement", "Loan Agreement"), ("loan statement", "Loan Statement"))),
    DocType("investment_statement", "Investment Statement", "Finance",
            ("mutual fund", "consolidated account statement", "demat account", "contract note", "holding statement", "capital gains statement"),
            ("folio", "nav", "units", "isin", "sip", "market value", "demat", "equity", "dividend"),
            ("investments", "mutual funds", "stocks", "shares"), record=True,
            names=(("mutual fund", "Mutual Fund Statement"), ("contract note", "Contract Note"), ("demat account", "Demat Statement"))),
    DocType("id_document", "ID Document", "Personal",
            ("aadhaar", "unique identification authority", "permanent account number card", "e pan", "passport no", "republic of india passport", "smart family card", "legal heir certificate", "driving licence",
             "driving license", "voter id", "elector photo identity", "ration card", "birth certificate", "marriage certificate",
             "community certificate", "income certificate", "nativity certificate"),
            ("date of birth", "dob", "father s name", "place of birth", "government of india", "date of expiry", "nationality",
             "enrolment no", "valid till", "sex", "licence no"),
            ("id proofs", "ids", "id cards", "identity documents", "identity", "id documents"), record=True,
            names=(("aadhaar", "Aadhaar"), ("unique identification authority", "Aadhaar"), ("permanent account number card", "PAN Card"),
                   ("e pan", "PAN Card"), ("passport no", "Passport"), ("republic of india passport", "Passport"), ("smart family card", "Ration Card"), ("legal heir certificate", "Legal Heir Certificate"), ("driving licence", "Driving Licence"),
                   ("driving license", "Driving License"), ("voter id", "Voter ID"), ("elector photo identity", "Voter ID"),
                   ("ration card", "Ration Card"), ("birth certificate", "Birth Certificate"),
                   ("marriage certificate", "Marriage Certificate"), ("community certificate", "Community Certificate"),
                   ("income certificate", "Income Certificate"), ("nativity certificate", "Nativity Certificate"))),
    DocType("student_certificate", "Student Certificate", "Education",
            ("bonafide certificate", "bonafide student", "transfer certificate", "study certificate", "conduct certificate"),
            ("student", "college", "school", "certify", "certificate", "academic year"), ("bonafide certificates",), record=True,
            names=(("bonafide certificate", "Bonafide Certificate"), ("bonafide student", "Bonafide Certificate"),
                   ("transfer certificate", "Transfer Certificate"), ("conduct certificate", "Conduct Certificate"))),
    DocType("timetable", "Timetable", "Education",
            ("time table", "timetable", "class schedule", "exam schedule", "academic calendar"),
            ("monday", "tuesday", "wednesday", "period", "semester", "section"), ("timetables", "time tables", "schedules"), study=True),
    DocType("lab_record", "Lab Record", "Education",
            ("practical record", "laboratory record", "lab record", "lab manual", "laboratory manual"),
            ("experiment", "aim", "apparatus", "apparatus required", "procedure", "result", "laboratory"),
            ("lab records", "lab manuals", "practicals"), study=True),
    DocType("essay", "Essay", "Education",
            ("an essay by", "essay on"), ("essay", "class", "introduction", "conclusion"), ("essays",), ("essay",), study=True),
    DocType("invitation", "Invitation", "Personal",
            ("wedding invitation", "birthday invitation", "pleasure of your company", "cordially invite", "you are invited", "invite you to celebrate", "together with their families",
             "housewarming ceremony"),
            ("invitation", "venue", "marriage", "wedding", "ceremony", "celebrate", "reception"), ("invitations", "invites"), ("invitation",)),
    DocType("recipe", "Recipe", "Personal",
            ("ingredients",), ("recipe", "tbsp", "tsp", "cup", "marinate", "fry", "cook", "bake", "preheat", "simmer", "chopped", "stir"),
            ("recipes", "cooking"), ("recipe",)),
    DocType("manual", "User Manual", "Personal",
            ("user manual", "instruction manual", "owner s manual", "user guide", "quick start guide", "installation guide", "warranty card",
             "warranty certificate"),
            ("safety instructions", "troubleshooting", "warranty", "before first use", "model no", "serial no", "warranty period"),
            ("manuals", "user manuals", "warranties", "guides"), names=(("user manual", "User Manual"), ("instruction manual", "User Manual"), ("user guide", "User Guide"),
                   ("warranty card", "Warranty Card"), ("warranty certificate", "Warranty Card"))),
    DocType("event_ticket", "Event Ticket", "Personal",
            ("bookmyshow", "movie ticket", "your ticket is confirmed", "admit one", "event ticket", "concert ticket"),
            ("screen", "seats", "booking id", "pvr", "inox", "cinemas", "show"), ("movie tickets", "event tickets"), record=True,
            names=(("bookmyshow", "Movie Ticket"), ("movie ticket", "Movie Ticket"), ("concert ticket", "Concert Ticket"))),
    DocType("plan_list", "List", "Personal",
            ("grocery list", "shopping list", "packing list", "to do list", "workout plan", "diet plan", "meal plan", "guest list"),
            ("biceps", "bench press", "protein", "diet", "milk", "eggs", "kg", "packets"), ("lists", "fitness", "workouts")),
    DocType("book", "Book", "Books",
            ("isbn", "a novel", "part one", "chapter one", "first published", "all rights reserved"),
            ("publishers", "press", "edition", "copyright", "harpercollins", "penguin", "bestseller", "author"),
            ("books", "ebooks", "e books", "novels")),
)

# What these are about is said by their words, not by their kind
VAGUE_TYPES = {"certificate", "letter", "circular", "quotation"}
BY_SLUG = {t.slug: t for t in DOC_TYPES}

# What users call the broad category folders.
CATEGORY_ALIASES: dict[str, tuple[str, ...]] = {
    "Utilities": ("utilities", "utility bills", "bills", "household bills", "bills and utilities"),
    "Finance": ("finance", "finances", "financial", "financial documents", "accounts", "money"),
    "Education": ("education", "academic", "academics", "study", "studies", "study material", "college", "school",
                  "university", "coursework"),
    "Research": ("research",), "Circulars": ("circulars", "notices"), "Personal": ("personal", "personal documents"),
    "Legal": ("legal",), "Travel": ("travel", "trips", "travel documents"), "Medical": ("medical", "health", "healthcare", "medical records",
                                                              "health records", "medical documents"),
    "Insurance": ("insurance",), "Taxes": ("taxes", "tax"), "Resumes": ("resumes", "career", "job applications"),
    "Employment": ("employment", "job", "career"), "Meetings": ("meetings",), "Letters": ("letters",),
    "Books": ("books", "ebooks", "novels"), "Work": ("work", "office", "job", "career", "work documents", "office documents"),
    "Pictures": ("pictures", "photos", "images"), "Videos": ("videos", "movies"), "Music": ("music", "audio", "songs"),
    "Archives": ("archives", "zips", "zip files"), "Installers": ("installers", "software", "apps", "setups", "programs"),
    "Code": ("code", "source code", "scripts"), "Presentations": ("presentations", "slides", "ppts"),
    "Spreadsheets": ("spreadsheets", "excel", "excel sheets"),
}

_AMOUNT = re.compile(r"(?:\u20b9|\$|\u20ac|\u00a3|\brs\.?|\binr|\busd|\beur|\bgbp)\s?\d", re.I)
_RESUME_SECTIONS = {"experience", "work experience", "professional experience", "education", "skills", "technical skills",
                    "projects", "objective", "summary", "certifications", "achievements", "internships"}


def normalize(text: str) -> str:
    """Lower-case words separated by single spaces; punctuation and underscores removed."""
    return " ".join(re.sub(r"[\W_]+", " ", text.lower()).split())


@lru_cache(maxsize=4096)
def _phrase(phrase: str) -> re.Pattern[str]:
    return re.compile(r"(?<!\w)" + re.escape(phrase) + r"(?!\w)")


def contains_phrase(normalized_text: str, phrase: str) -> bool:
    return bool(phrase) and phrase in normalized_text and bool(_phrase(phrase).search(normalized_text))


def _count(haystack: str, phrases: tuple[str, ...]) -> int:
    return sum(1 for p in phrases if contains_phrase(haystack, p))


@dataclass(frozen=True)
class TypeResult:
    doc_type: DocType | None
    score: float = 0.0
    matched: tuple[str, ...] = ()
    rival: DocType | None = None         # a different-category type with nearly equal evidence


def _titled(heading: str, word: str) -> bool:
    """True for 'Invoice', 'Invoice INV 2024 001' or 'Holiday Notice', not 'Topic Abstract Classes'."""
    if heading == word:
        return True
    words = heading.split()
    return word != "abstract" and (len(words) <= 5 and words[0] == word or len(words) <= 3 and words[-1] == word)


def _text_score(t: DocType, body: str, headings: list[str], has_amount: bool, resume_sections: int) -> float:
    strong = _count(body, t.strong)
    keywords = _count(body, t.keywords)
    in_heading = any(_count(h, t.strong) or any(_titled(h, word) for word in t.headings) for h in headings)
    if t.slug == "resume" and resume_sections >= 3:
        strong += 2
    if strong:
        score = 0.50 + 0.15 * (strong - 1)
    elif in_heading:
        score = 0.50
    elif keywords:
        return min(0.50, 0.20 + 0.10 * (keywords - 1))
    else:
        return 0.0
    score += 0.10 * min(keywords, 2) + (0.15 if in_heading else 0.0)
    if t.record and has_amount and t.category in ("Finance", "Utilities"):
        score += 0.05
    return score


def classify_type(text: str, filename: str) -> TypeResult:
    """Best document type for the text plus filename, as an evidence score the caller caps."""
    body = normalize(text[:6000])
    lines = [ln for ln in text[:6000].splitlines() if ln.strip()]
    # A heading is a short line near the top - not a sentence that merely mentions the phrase.
    headings = [n for ln in lines[:6] if (n := normalize(ln)) and len(n.split()) <= 8 and not ln.rstrip().endswith(".")]
    name = normalize(re.sub(r"\.[A-Za-z0-9]{1,5}$", "", filename))
    has_amount = bool(_AMOUNT.search(text[:6000]))
    sections = len({normalize(ln) for ln in lines} & _RESUME_SECTIONS)

    scored: list[tuple[float, DocType]] = []
    for t in DOC_TYPES:
        in_text = _text_score(t, body, headings, has_amount, sections)
        in_name = 0.45 if _count(name, t.strong) else 0.25 if _count(name, t.keywords + t.headings) else 0.0
        if in_text >= 0.50:
            in_name /= 2  # clear content outweighs whatever the sender called the file
        total = in_text + in_name + (0.10 if in_text and in_name else 0.0)
        if total:
            scored.append((round(total, 3), t))
    if not scored:
        return TypeResult(None)
    scored.sort(key=lambda s: s[0], reverse=True)
    top, best = scored[0]
    rival = next((t for s, t in scored[1:] if t.category != best.category and s >= 0.50 and top - s < 0.10), None)
    matched = tuple(p for p in best.strong + best.keywords if contains_phrase(body, p) or contains_phrase(name, p))
    return TypeResult(best, top, matched, rival)
