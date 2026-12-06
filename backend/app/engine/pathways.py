"""Programme -> subjects -> skills -> projects -> practical experience -> careers -> higher study / entrepreneurship (Part 10).

Provenance is explicit. Almost everything here is GENERAL GUIDANCE about the discipline: Adamas does not publish
programme curricula, bootcamps or internship guarantees on the pages Tara has verified, so Tara must never say
"Adamas teaches X" or "Adamas provides bootcamp Y". The only Adamas-provided items listed are ones verified on the
official site (VERIFIED_ADAMAS_SUPPORT).
"""

from __future__ import annotations

from typing import Any

from app.knowledge.catalog import COURSE_BY_ID

VERIFIED_ADAMAS_SUPPORT = [
    {"item": "A Career Development Centre with a placement cell handbook and an internship & placement policy", "source_id": "src-home"},
    {"item": "An incubation centre listed on the official site", "source_id": "src-home"},
    {"item": "Batch-wise placement record PDFs (2018-19 to 2023-24), without programme-wise salary data", "source_id": "src-placement-records"},
]

P: dict[str, dict[str, list[str]]] = {
    "cse": {"subjects": ["programming", "data structures & algorithms", "databases", "operating systems", "computer networks", "software engineering"],
            "skills": ["one programming language in depth", "problem solving / DSA", "Git and collaboration", "SQL", "cloud basics"],
            "projects": ["a full-stack web app", "an open-source contribution", "a data-driven mini product"],
            "experience": ["software internship", "hackathons", "freelance or college tech projects"],
            "higher_studies": ["M.Tech / MS in Computer Science", "MBA (with work experience)"],
            "entrepreneurship": ["build a prototype, test it with real users, then learn pricing and sales"]},
    "ai": {"subjects": ["linear algebra & probability", "programming in Python", "machine learning", "deep learning", "data handling"],
           "skills": ["Python", "statistics", "ML libraries", "model evaluation", "communicating results"],
           "projects": ["an end-to-end ML project on a real dataset", "a small NLP or computer-vision app", "a Kaggle-style competition entry"],
           "experience": ["ML or data internship", "research assistantship"],
           "higher_studies": ["M.Tech / MS in AI or Data Science", "research degree (PhD)"],
           "entrepreneurship": ["an AI tool for a narrow, real problem — validate demand before building big"]},
    "cyber": {"subjects": ["networks", "operating systems", "cryptography basics", "security fundamentals"],
              "skills": ["Linux", "networking", "scripting", "security tools", "secure coding"],
              "projects": ["a home security lab", "capture-the-flag competitions", "a vulnerability write-up"],
              "experience": ["SOC or security internship", "bug-bounty practice (legal, in-scope only)"],
              "higher_studies": ["M.Tech / MS in Cyber Security", "industry certifications after the degree"],
              "entrepreneurship": ["security services for small businesses after gaining experience"]},
    "data": {"subjects": ["statistics", "programming", "databases", "data visualisation", "machine learning basics"],
             "skills": ["SQL", "Python or R", "Excel", "dashboards", "storytelling with data"],
             "projects": ["an analysis of a public dataset with a dashboard", "a forecasting project"],
             "experience": ["data-analyst internship", "analytics work for a club or local business"],
             "higher_studies": ["M.Sc / M.Tech in Data Science", "MBA in Business Analytics"],
             "entrepreneurship": ["analytics services for small businesses"]},
    "cloud": {"subjects": ["networks", "operating systems", "distributed systems", "virtualisation"], "skills": ["Linux", "a major cloud platform", "containers", "automation scripts"],
              "projects": ["deploy and monitor a web app in the cloud", "infrastructure-as-code demo"], "experience": ["DevOps / cloud internship"],
              "higher_studies": ["M.Tech / MS", "cloud certifications"], "entrepreneurship": ["managed-hosting or automation services"]},
    "robotics": {"subjects": ["programming", "electronics", "control systems", "AI basics"], "skills": ["embedded programming", "sensors & actuators", "Python/C++", "ROS basics"],
                 "projects": ["a line-following or obstacle-avoiding robot", "a computer-vision robot task"], "experience": ["robotics club or competitions", "automation internship"],
                 "higher_studies": ["M.Tech / MS in Robotics or AI"], "entrepreneurship": ["automation solutions for local industry"]},
    "electrical": {"subjects": ["circuits", "machines", "power systems", "control", "power electronics"], "skills": ["circuit design", "simulation tools", "electrical safety"],
                   "projects": ["a solar or EV-charging prototype", "a home-automation system"], "experience": ["industrial training at a utility or manufacturer"],
                   "higher_studies": ["M.Tech in power or control systems", "PSU/government exams via GATE"], "entrepreneurship": ["energy or EV-service businesses"]},
    "ece": {"subjects": ["electronic devices", "digital electronics", "signals & systems", "communication", "microcontrollers"], "skills": ["embedded C", "circuit simulation", "PCB basics", "programming"],
            "projects": ["an IoT device", "an embedded sensor system"], "experience": ["embedded or telecom internship"],
            "higher_studies": ["M.Tech in VLSI / embedded / communication", "MS abroad"], "entrepreneurship": ["IoT products for a specific need"]},
    "civil": {"subjects": ["mechanics", "structures", "surveying", "geotechnics", "construction management"], "skills": ["AutoCAD", "structural analysis", "estimation"],
              "projects": ["a building or bridge design study", "a site survey project"], "experience": ["site internship with a contractor or consultancy"],
              "higher_studies": ["M.Tech (Structural Engineering)", "government engineering exams"], "entrepreneurship": ["contracting or design consultancy after experience"]},
    "mech": {"subjects": ["thermodynamics", "mechanics", "manufacturing", "machine design"], "skills": ["CAD", "manufacturing processes", "basic programming"],
             "projects": ["a CAD-designed mechanism", "an energy-efficiency study"], "experience": ["plant or automotive internship"],
             "higher_studies": ["M.Tech", "MBA in operations"], "entrepreneurship": ["fabrication or maintenance services"]},
    "biomed": {"subjects": ["human physiology", "biomedical instrumentation", "biomaterials", "signal processing"], "skills": ["instrumentation", "electronics", "regulatory awareness"],
               "projects": ["a low-cost health-monitoring device"], "experience": ["hospital equipment or med-device internship"],
               "higher_studies": ["M.Tech / MS in Biomedical Engineering"], "entrepreneurship": ["med-tech products — strict regulatory approval needed"]},
    "biotech": {"subjects": ["cell & molecular biology", "biochemistry", "genetics", "microbiology", "bioprocess"], "skills": ["lab techniques", "documentation & quality systems", "basic bioinformatics"],
                "projects": ["a lab research project", "a bioinformatics analysis"], "experience": ["research or industry lab internship"],
                "higher_studies": ["M.Sc / M.Tech in Biotechnology", "PhD"], "entrepreneurship": ["food/health products — needs regulatory and quality approvals"]},
    "bca": {"subjects": ["programming", "databases", "web technologies", "software engineering"], "skills": ["one language in depth", "web development", "SQL"],
            "projects": ["a web or mobile app", "a database-backed system"], "experience": ["software internship"],
            "higher_studies": ["MCA", "M.Sc Data Science"], "entrepreneurship": ["web services for small businesses"]},
    "mca": {"subjects": ["advanced programming", "software engineering", "databases", "cloud"], "skills": ["full-stack development", "system design basics"],
            "projects": ["a production-grade app"], "experience": ["software internship"], "higher_studies": ["research or specialised certifications"],
            "entrepreneurship": ["software products or services"]},
    "bba": {"subjects": ["management principles", "marketing", "finance", "HR", "business law"], "skills": ["Excel", "communication", "presentation", "basic analytics", "sales"],
            "projects": ["a market study for a local business", "a digital-marketing campaign"], "experience": ["sales, marketing or operations internship"],
            "higher_studies": ["MBA", "specialised master's in marketing or finance"], "entrepreneurship": ["customer discovery, unit economics and cash-flow planning before investing"]},
    "bcom": {"subjects": ["accounting", "taxation", "economics", "business law", "finance"], "skills": ["Excel", "Tally/accounting software", "financial analysis"],
             "projects": ["prepare accounts for a small business", "a financial-ratio analysis"], "experience": ["articleship or accounts internship"],
             "higher_studies": ["CA / CMA / CS (professional)", "M.Com", "MBA"], "entrepreneurship": ["accounting or tax services"]},
    "mba": {"subjects": ["strategy", "marketing", "finance", "operations", "people management"], "skills": ["leadership", "analytics", "negotiation"],
            "projects": ["a live consulting project"], "experience": ["summer internship"], "higher_studies": ["executive programmes later"],
            "entrepreneurship": ["structured venture planning"]},
    "law": {"subjects": ["constitutional law", "contracts", "criminal law", "corporate law", "legal research"], "skills": ["legal research", "drafting", "mooting", "argument"],
            "projects": ["moot court competitions", "a legal research paper"], "experience": ["internships with advocates, firms or legal-aid clinics"],
            "higher_studies": ["LL.M", "judicial services exams"], "entrepreneurship": ["independent practice after Bar enrolment"]},
    "pharm": {"subjects": ["pharmaceutics", "pharmacology", "pharmaceutical chemistry", "pharmacognosy"], "skills": ["lab practice", "drug safety", "documentation"],
              "projects": ["a formulation or quality-control project"], "experience": ["hospital pharmacy or industry training"],
              "higher_studies": ["M.Pharm", "MBA (pharma management)"], "entrepreneurship": ["a retail pharmacy — needs pharmacist registration and licences"]},
    "psych": {"subjects": ["general & developmental psychology", "research methods", "statistics", "abnormal psychology"], "skills": ["listening & communication", "research & statistics", "ethics"],
              "projects": ["a small research study"], "experience": ["supervised field work or NGO volunteering"],
              "higher_studies": ["M.A / M.Sc Psychology — needed for most counselling roles; clinical practice needs further regulated qualification"],
              "entrepreneurship": ["wellness or training services, within professional rules"]},
    "allied": {"subjects": ["anatomy", "physiology", "clinical lab methods"], "skills": ["lab accuracy", "patient care", "documentation"], "projects": ["a clinical lab quality project"],
               "experience": ["hospital or diagnostic-lab training"], "higher_studies": ["M.Sc in the specialisation"], "entrepreneurship": ["diagnostic services — licences needed"]},
    "optom": {"subjects": ["optics", "ocular anatomy", "clinical optometry"], "skills": ["eye examination", "patient communication"], "projects": ["a vision-screening camp"],
              "experience": ["clinical training at eye hospitals"], "higher_studies": ["M.Optom"], "entrepreneurship": ["an optical store or vision clinic (as regulations allow)"]},
    "nutrition": {"subjects": ["human nutrition", "food science", "dietetics", "biochemistry"], "skills": ["diet planning", "counselling", "food safety"],
                  "projects": ["a community nutrition survey"], "experience": ["hospital dietetics or food-industry internship"],
                  "higher_studies": ["M.Sc Nutrition"], "entrepreneurship": ["nutrition consulting or food products (food-safety licences needed)"]},
    "media": {"subjects": ["reporting & writing", "media law & ethics", "broadcast & digital media"], "skills": ["writing", "video editing", "social media", "interviewing"],
              "projects": ["a portfolio of published stories or videos"], "experience": ["newsroom, PR or digital-media internship"],
              "higher_studies": ["M.A Journalism & Mass Communication"], "entrepreneurship": ["a content or media studio"]},
    "animation": {"subjects": ["design principles", "2D/3D animation", "visual effects", "media technology"], "skills": ["design and animation software", "storyboarding", "portfolio building"],
                  "projects": ["a short animated film", "a design portfolio"], "experience": ["studio or agency internship", "freelance client work"],
                  "higher_studies": ["specialised master's in design or animation"], "entrepreneurship": ["a freelance or small design studio"]},
    "science": {"subjects": ["core theory in the subject", "laboratory methods", "mathematics"], "skills": ["lab techniques", "data analysis", "scientific writing", "coding basics"],
                "projects": ["a research project with a faculty mentor"], "experience": ["research internship"],
                "higher_studies": ["M.Sc", "PhD", "B.Ed for teaching"], "entrepreneurship": ["research translation with mentorship"]},
    "forensic": {"subjects": ["forensic biology & chemistry", "crime-scene investigation", "fingerprints & documents", "digital forensics"], "skills": ["evidence handling", "lab analysis", "report writing"],
                 "projects": ["a mock crime-scene analysis"], "experience": ["forensic lab or police-department training (where available)"],
                 "higher_studies": ["M.Sc Forensic Science"], "entrepreneurship": ["private verification services (regulated)"]},
    "geo": {"subjects": ["physical & human geography", "remote sensing", "GIS", "cartography"], "skills": ["GIS software", "spatial analysis"], "projects": ["a GIS mapping project"],
            "experience": ["planning or survey internship"], "higher_studies": ["M.Sc Geography / Geoinformatics"], "entrepreneurship": ["GIS consulting"]},
    "env": {"subjects": ["environmental chemistry", "ecology", "pollution control", "sustainability"], "skills": ["field sampling", "impact assessment", "data analysis"],
            "projects": ["an environmental audit"], "experience": ["NGO or consultancy internship"], "higher_studies": ["M.Sc Environmental Science"], "entrepreneurship": ["sustainability consulting"]},
    "maths": {"subjects": ["calculus", "algebra", "statistics", "computing"], "skills": ["mathematical reasoning", "programming", "data analysis"], "projects": ["a modelling project"],
              "experience": ["analytics internship"], "higher_studies": ["M.Sc Mathematics / Data Science", "actuarial exams"], "entrepreneurship": ["tutoring or analytics services"]},
    "econ": {"subjects": ["micro & macro economics", "econometrics", "statistics"], "skills": ["data analysis", "policy writing"], "projects": ["an economic data study"],
             "experience": ["research or banking internship"], "higher_studies": ["M.Sc Economics", "MBA"], "entrepreneurship": ["market research services"]},
    "humanities": {"subjects": ["core texts and theory of the subject", "research methods"], "skills": ["writing", "critical analysis", "communication"],
                   "projects": ["a research essay or publication"], "experience": ["publishing, NGO or policy internship"],
                   "higher_studies": ["M.A", "B.Ed for teaching", "civil-services preparation"], "entrepreneurship": ["content or education services"]},
    "education": {"subjects": ["pedagogy", "educational psychology", "curriculum"], "skills": ["teaching practice", "classroom management"], "projects": ["a lesson-plan portfolio"],
                  "experience": ["school internship / teaching practice"], "higher_studies": ["M.Ed / M.A Education", "TET for school teaching"], "entrepreneurship": ["tutoring or ed-tech"]},
    "agri": {"subjects": ["agronomy", "soil science", "plant protection", "agri-economics"], "skills": ["field work", "farm technology", "data use"], "projects": ["a field trial"],
             "experience": ["farm or agri-business internship"], "higher_studies": ["M.Sc Agriculture"], "entrepreneurship": ["agri-inputs or farm-tech services"]},
    "pg_science": {"subjects": ["advanced topics in the subject", "research methods"], "skills": ["research design", "lab or computational methods", "academic writing"],
                   "projects": ["a dissertation"], "experience": ["research assistantship"], "higher_studies": ["PhD", "NET/SET for teaching"], "entrepreneurship": ["research translation"]},
}


def career_key(course_id: str) -> str:
    from app.knowledge.catalog import CAREERS
    c = COURSE_BY_ID[course_id]
    for k, roles in CAREERS.items():
        if roles == c["career_paths"]:
            return k
    return "science"


def pathway(course_id: str) -> dict[str, Any]:
    c = COURSE_BY_ID.get(course_id)
    if not c:
        return {"ok": False, "error": "Unknown programme"}
    key = career_key(course_id)
    m = P.get(key, P["science"])
    return {
        "ok": True, "course": c["name"], "course_id": course_id,
        "programme_facts": {"duration_years": c["duration_years"], "school": c["school"], "fee_total": c["fee_total"], "offering_status": c["offering_status"],
                            "fact_type": "verified_institutional_fact"},
        "typical_subjects": m["subjects"], "skills": m["skills"], "projects": m["projects"], "practical_experience": m["experience"],
        "career_directions": c["career_paths"], "higher_studies": m["higher_studies"], "entrepreneurship": m["entrepreneurship"],
        "adamas_verified_support": VERIFIED_ADAMAS_SUPPORT,
        "provenance": ("Subjects, skills, projects, experience, careers and higher-study routes are general guidance for this discipline — "
                       "not Adamas's official curriculum or guaranteed offerings. The official curriculum should be confirmed with the department."),
        "fact_type": "general_career_guidance",
    }
