# Tool registry

Generated from `backend/app/integrations/tool_registry.py`, which is built from the backend's own tool implementations (`backend/app/tools/registry.py`): every tool listed has a working handler. Sync creates exactly these tools in the connected Vapi account.

Every entry has: internal name, Vapi name, description, input schema, endpoint, HTTP method, required parameters, authentication, version and active flag.

- **Endpoint**: all tools are executed by `POST /api/vapi/tools` (Vapi's `tool-calls` server message). Vapi sends the function name; the backend dispatches to the handler.
- **Authentication**: header `x-vapi-secret`, a random secret generated for the active connection and stored encrypted. It rotates when the account is replaced, so tools left in an old account stop working.
- **Version**: a hash of name, description and schema. Sync updates a Tara-managed tool in Vapi only when its version, URL or secret changed.
- **Ownership**: each tool Tara creates ends its description with `[Tara-managed tool v<version>]` and points at this backend. Sync only changes tools carrying that marker and URL.
- **Name conflicts**: if the assistant already has an unrelated tool with the same name, Tara creates its own as `tara_<name>`; the backend accepts both names.

30 tools are active. Two more backend tools, `analyze_message` and `save_conversation`, are used only inside the backend and are not exposed to Vapi.

| Tool | Required | Parameters | Version | Description |
|---|---|---|---|---|
| `search_courses` | — | level, query, school | `ab001e6145` | Search Adamas programmes by keyword, level or interest. Returns ids and names. |
| `get_course_details` | course | course | `6a19127450` | Verified details of one programme: duration, school, official eligibility text, official 2027-28 fees, offering status, typical careers. |
| `recommend_courses` | — | budget_amount, budget_period, career_goal, entrance_scores, interests, level, marks_12, marks_ug, open_schooling, qualification, similar_to, stream, subject_marks, subjects, ug_degree | `5af472fb6f` | Rank 3-5 suitable programmes using eligibility, interests, career goal and budget. Pass whatever is known. |
| `compare_courses` | courses | courses | `ab9b8ba6dc` | Side-by-side comparison of 2-3 programmes for this student. |
| `check_eligibility` | course | course, entrance_scores, failed_subject, gap_years, marks_12, marks_obtained, marks_total, marks_ug, open_schooling, qualification, stream, subject_marks, subjects, ug_degree | `cdecd5acad` | Deterministically check a student against the official eligibility rules for a programme. Never decide eligibility yourself. |
| `get_eligibility_requirements` | course | course | `16a1571332` | Official eligibility text and entrance requirements for a programme. |
| `calculate_percentage` | obtained, total | level, obtained, total | `9640ee9979` | Exact percentage from marks obtained and total. |
| `check_lateral_entry` | — | cgpa, marks, qualification, ug_degree | `120c893312` | Check B.Tech 2nd-year lateral entry (diploma / B.Sc with Maths) against the official regulation. |
| `get_admission_information` | topic | topic | `5bfb28dcfc` | Verified admission facts by topic: routes, entrance, documents, gap, lateral, migration, international, payment. |
| `get_admission_process` | — | course | `33fc8431b4` | Step-by-step admission process for a programme (entrance tests included). |
| `get_application_information` | — | — | `e1e97b233c` | How to apply, the portal, booking amount guidance and whether application status can be checked. |
| `get_fee_details` | course | course | `cfcb7193f1` | Official 2027-28 fee schedule for a programme: 1st-semester fee, whole-programme total and calculated yearly average, with source. |
| `get_scholarship_information` | — | auat_percent, cat_percentile, clat_score, course, entrance_scores, jee_main_rank, marks_12, marks_ug, mat_percentile, open_schooling, qualification, stream, subject_marks, subjects, ug_degree, wbjee_rank | `495b9681c5` | Scholarships the student appears to qualify for under the official 2027-28 policy (merit, AUAT, JEE/WBJEE, CAT/MAT, CLAT, Early Bird), with amounts calculated on the 1st-semester fee. Never guarantees an award. |
| `get_campus_information` | — | — | `5e43d8760f` | Verified campus, location, safety and student-life facts. |
| `get_hostel_information` | — | — | `fa7c73057d` | Verified hostel and food facts; hostel fees are not officially published. |
| `get_transport_information` | — | location | `e8a5b1cfdb` | Transport availability. Official routes are not published; returns what is known. |
| `get_placement_information` | — | course | `57d0400c63` | Placement information with verification status. Never present unverified numbers as fact. |
| `get_career_information` | course | course | `002123c2ea` | Typical career paths and further study for a programme (general guidance). |
| `update_student_profile` | — | budget_amount, budget_period, career_goal, concern, entrance_scores, gap_years, interests, location, marks_12, marks_ug, name, open_schooling, qualification, stream, subject_marks, subjects, ug_degree, user_type | `5ab835c4c1` | Save facts the student shared (marks, subjects, interests, name...) so they are never asked again. |
| `get_student_profile` | — | — | `56aca9a377` | Everything already known about this student in this conversation. Check before asking a question. |
| `save_call_summary` | — | next_steps, outcome, summary | `e54e24bae5` | Save the end-of-conversation summary and outcome. |
| `should_offer_human_assistance` | reason | issue, reason | `246e522c8b` | Check the policy before offering to record a request for the admission team. Requests for a person, call-backs and safety concerns are always offered; exceptions to published rules and official decisions are offered only |
| `create_human_assistance_request` | consent, name, phone, reason, summary | consent, email, name, phone, preferred_callback_time, reason, summary | `2559ff02c6` | Record a request for the Adamas admission team to follow up. Only call after the student agreed (consent=true) and gave their name, mobile number and a convenient time. Returns a reference or field errors to fix. It does |
| `check_assistance_request` | reference | reference | `8eb55198c5` | Look up the status of an admission-team request by its reference (TARA-YYMMDD-XXXXX). Reports status, assignment and callback scheduling exactly as recorded. |
| `record_do_not_contact` | — | phone | `56d6e96ae1` | The student does not want further calls or messages. Adds the number (if given) to the do-not-contact list and stops contact collection. |
| `get_career_pathway` | course | course | `38a283488f` | Programme -> typical subjects -> skills -> projects -> practical experience -> career directions -> higher study / entrepreneurship. General guidance, clearly separated from verified Adamas facts. |
| `get_roadmap` | course | course | `739289ed0f` | Build a practical roadmap for one programme: eligibility status, entrance test, how to apply, official fees, likely scholarship, Early Bird and booking terms, then year-by-year skills, projects and experience. |
| `counsel_student` | message | message, speaker | `11dc18688e` | Main counselling tool. Pass the student's latest words verbatim (and who said them). The backend runs the decision engine (intent, context, eligibility, fees, scholarships, recommendations, next question) and returns `sa |
| `resume_conversation` | code | code | `ec8426b678` | A returning student gives the conversation code shown in the web app. Loads their earlier profile into this conversation so nothing is asked again. |
| `get_knowledge` | — | category, query | `22bfcc8c6c` | Search the verified knowledge base. Each item carries its verification status — say 'unverified' when it is. |
