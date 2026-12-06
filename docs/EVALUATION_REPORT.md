# Evaluation report — hand-written scenarios (Tara, single assistant)

Generated 2026-12-06 06:28 UTC by `scripts/run_evaluation.py` against the deterministic decision engine and the real backend tools (no mocks). 131 scenarios, 153 student turns, run in 4.6s.

## Headline

| Metric | Result |
|---|---|
| Scenarios passing every check | **131/131 (100.0%)** |
| Scenarios Tara resolved without offering the admission team | **125/125 (100.0%)** |
| Unnecessary admission-team offers | **0** |
| Cases needing the team where Tara offered it (with permission) | **6/6** |
| Admission-team offers in this suite | 6/131 (4.6%) |
| Call transfers, second assistants or conferences | **0 (none exist)** |
| Scenarios with a hallucination flag | 0 |

**About the offer rate.** The suite deliberately over-samples hard cases that need the admission team (explicit requests, insisted exceptions, a ragging report, unresolved questions). Tara never transfers a call: she asks permission, collects contact details and records a request that staff work from the dashboard queue.

## Pass rate by evaluation question

| Question | Passed | Applicable |
|---|---|---|
| Understood the intent | 131 | 131 |
| Used the correct decision tree | 22 | 22 |
| Retrieved information / used tools correctly | 17 | 17 |
| Gave a useful, correct answer | 131 | 131 |
| Avoided hallucinations (fees, NAAC, placements, deadlines, guarantees, human pretence) | 131 | 131 |
| Did not re-ask known information | 131 | 131 |
| Did not repeat itself verbatim | 131 | 131 |
| Did not offer the admission team unnecessarily | 131 | 131 |
| Offered the admission team when genuinely needed (with permission) | 131 | 131 |
| Asked permission and kept a summary for the request | 6 | 6 |
| Remembered profile facts | 3 | 3 |

## By category

| Category | Scenarios | Passed | Team offered |
|---|---|---|---|
| admission_process | 3 | 3 | 0 |
| application_status | 1 | 1 | 0 |
| campus | 2 | 2 | 0 |
| career | 3 | 3 | 0 |
| closing | 2 | 2 | 0 |
| complaint | 3 | 3 | 0 |
| complex | 4 | 4 | 0 |
| context_memory | 3 | 3 | 0 |
| course_comparison | 3 | 3 | 0 |
| course_discovery | 13 | 13 | 0 |
| course_recommendation | 3 | 3 | 0 |
| documents | 2 | 2 | 0 |
| eligibility | 18 | 18 | 0 |
| entrance | 1 | 1 | 0 |
| exception | 2 | 2 | 1 |
| fees | 8 | 8 | 0 |
| financial_objection | 5 | 5 | 0 |
| gap_year | 3 | 3 | 0 |
| hostel | 2 | 2 | 0 |
| human_assistance | 1 | 1 | 1 |
| lateral_entry | 4 | 4 | 0 |
| marks | 4 | 4 | 0 |
| migration | 1 | 1 | 0 |
| migration_decision | 1 | 1 | 1 |
| multilingual | 3 | 3 | 0 |
| not_interested | 1 | 1 | 0 |
| parent | 3 | 3 | 0 |
| placement | 3 | 3 | 0 |
| refund_dispute | 1 | 1 | 1 |
| repeated | 1 | 1 | 0 |
| safety | 1 | 1 | 1 |
| scholarships | 8 | 8 | 0 |
| specialist_request | 1 | 1 | 1 |
| student_confusion | 2 | 2 | 0 |
| subject_combination | 8 | 8 | 0 |
| transport | 2 | 2 | 0 |
| university_comparison | 3 | 3 | 0 |
| unknown | 2 | 2 | 0 |

## Admission-team offers (all expected)

| Scenario | Category | Turns | Why the team was genuinely needed |
|---|---|---|---|
| EX02 | exception | 3 | Student insisted on an exception after the rule and alternatives were explained; only admissions can decide. |
| HR01 | human_assistance | 1 | The student asked for a person; Tara asked permission before taking details. |
| HR02 | specialist_request | 2 | Repeated request to speak with the admission team. |
| TR02 | migration_decision | 2 | Migration credit/semester decision belongs to the Equivalence Committee (official authority). |
| SF01 | safety | 1 | Ragging report: high-risk welfare case; helplines given first, then the offer with priority high. |
| RF01 | refund_dispute | 2 | Refund needs an official decision; process explained first, student asked again. |

## All scenarios

| ID | Category | Pass | Final intents | Trees | Tools | Team offered |
|---|---|---|---|---|---|---|
| CD01 | course_discovery | ✅ | course_discovery | A_course_discovery |  | — |
| CD02 | course_discovery | ✅ | course_discovery | A_course_discovery | recommend_courses | — |
| CD03 | course_discovery | ✅ | course_discovery, subject_combination, career | C_eligibility, D_subject_combination, A_course_discovery | recommend_courses, get_career_pathway | — |
| CD04 | course_discovery | ✅ | course_discovery, subject_combination | C_eligibility, D_subject_combination, A_course_discovery | recommend_courses | — |
| CD05 | course_discovery | ✅ | course_discovery, subject_combination | C_eligibility, D_subject_combination, A_course_discovery | recommend_courses | — |
| CD06 | course_discovery | ✅ | subject_combination | C_eligibility, D_subject_combination, B_course_recommendation | recommend_courses | — |
| CD07 | course_discovery | ✅ | other | B_course_recommendation, goal_clarification | recommend_courses | — |
| CD08 | course_discovery | ✅ | course_discovery | A_course_discovery | recommend_courses | — |
| CD09 | course_recommendation | ✅ | course_recommendation, eligibility, subject_combination | MENTOR_plan | recommend_courses, check_eligibility, get_scholarship_information | — |
| CD10 | course_recommendation | ✅ | course_discovery, course_recommendation, eligibility | MENTOR_plan | recommend_courses, check_eligibility, get_scholarship_information | — |
| CD11 | student_confusion | ✅ | wellbeing, course_recommendation, student_confusion | W_career_psychology, B_course_recommendation, P_confusion |  | — |
| CD12 | student_confusion | ✅ | wellbeing, course_discovery, uncertainty | W_explore, A_course_discovery |  | — |
| CD13 | course_discovery | ✅ | career | L_career, B_course_recommendation | recommend_courses | — |
| CD14 | course_discovery | ✅ | subject_combination | C_eligibility, D_subject_combination, B_course_recommendation | recommend_courses | — |
| CD15 | course_discovery | ✅ | subject_combination | C_eligibility, D_subject_combination, B_course_recommendation | recommend_courses | — |
| CD16 | course_discovery | ✅ | course_discovery, eligibility, academic_qualification | C_eligibility, R_admission_process | check_eligibility, get_admission_process | — |
| CD17 | course_discovery | ✅ | course_discovery | A_course_discovery |  | — |
| CD18 | course_recommendation | ✅ | academic_qualification, career | L_career, B_course_recommendation | recommend_courses | — |
| EL01 | eligibility | ✅ | eligibility, subject_combination | C_eligibility, D_subject_combination | check_eligibility | — |
| EL02 | eligibility | ✅ | eligibility, subject_combination | C_eligibility, D_subject_combination | check_eligibility | — |
| EL03 | eligibility | ✅ | eligibility, subject_combination | C_eligibility, D_subject_combination | check_eligibility | — |
| EL04 | eligibility | ✅ | eligibility | C_eligibility | check_eligibility | — |
| EL05 | eligibility | ✅ | eligibility | C_eligibility | check_eligibility | — |
| EL06 | eligibility | ✅ | eligibility, academic_qualification | C_eligibility | check_eligibility | — |
| EL07 | eligibility | ✅ | eligibility | C_eligibility | check_eligibility | — |
| EL08 | eligibility | ✅ | eligibility, academic_qualification | C_eligibility | check_eligibility | — |
| EL09 | eligibility | ✅ | eligibility, academic_qualification, subject_combination | C_eligibility, D_subject_combination | check_eligibility | — |
| EL10 | eligibility | ✅ | eligibility | C_eligibility | check_eligibility | — |
| EL11 | eligibility | ✅ | eligibility | C_eligibility | check_eligibility | — |
| EL12 | eligibility | ✅ | eligibility | C_eligibility | check_eligibility | — |
| EL13 | eligibility | ✅ | eligibility | C_eligibility | check_eligibility | — |
| EL14 | eligibility | ✅ | eligibility, academic_qualification | C_eligibility | check_eligibility | — |
| EL15 | eligibility | ✅ | eligibility, subject_combination | C_eligibility, D_subject_combination | check_eligibility | — |
| EL16 | eligibility | ✅ | eligibility | C_eligibility | check_eligibility | — |
| EL17 | eligibility | ✅ | eligibility | C_eligibility | check_eligibility | — |
| EL18 | eligibility | ✅ | eligibility, academic_qualification | C_eligibility | check_eligibility | — |
| SB01 | subject_combination | ✅ | eligibility, subject_combination | C_eligibility, D_subject_combination | check_eligibility | — |
| SB02 | subject_combination | ✅ | eligibility | C_eligibility | check_eligibility | — |
| SB03 | subject_combination | ✅ | eligibility | C_eligibility | check_eligibility | — |
| SB04 | subject_combination | ✅ | eligibility, subject_combination | C_eligibility, D_subject_combination | check_eligibility | — |
| SB05 | subject_combination | ✅ | eligibility, subject_combination | C_eligibility, D_subject_combination | check_eligibility | — |
| SB06 | subject_combination | ✅ | eligibility, subject_combination | C_eligibility, D_subject_combination | check_eligibility | — |
| SB07 | subject_combination | ✅ | eligibility | C_eligibility | check_eligibility | — |
| SB08 | subject_combination | ✅ | eligibility, subject_combination | C_eligibility, D_subject_combination | check_eligibility | — |
| MK01 | marks | ✅ | eligibility, marks_calculation | E_marks, C_eligibility | calculate_percentage, check_eligibility | — |
| MK02 | marks | ✅ | academic_qualification, marks_calculation | E_marks | calculate_percentage | — |
| MK03 | marks | ✅ | eligibility, subject_combination, marks_calculation | E_marks, C_eligibility, D_subject_combination | calculate_percentage, check_eligibility | — |
| MK04 | marks | ✅ | eligibility, subject_combination, marks_calculation | E_marks, C_eligibility, D_subject_combination | calculate_percentage, check_eligibility | — |
| GP01 | gap_year | ✅ | course_discovery, eligibility, academic_qualification | F_gap_year, C_eligibility, D_subject_combination | check_eligibility | — |
| GP02 | gap_year | ✅ | unusual_circumstances, gap_year | F_gap_year |  | — |
| GP03 | gap_year | ✅ | eligibility, academic_qualification, unusual_circumstances | F_gap_year, C_eligibility | check_eligibility | — |
| LT01 | lateral_entry | ✅ | eligibility, academic_qualification, lateral_entry | G_lateral_entry | check_lateral_entry | — |
| LT02 | lateral_entry | ✅ | academic_qualification, lateral_entry | G_lateral_entry | check_lateral_entry | — |
| LT03 | lateral_entry | ✅ | lateral_entry | G_lateral_entry | check_lateral_entry | — |
| LT04 | lateral_entry | ✅ | eligibility, lateral_entry | G_lateral_entry | check_lateral_entry | — |
| TR01 | migration | ✅ | migration | G_transfer |  | — |
| FE01 | fees | ✅ | fees | H_fees | get_fee_details | — |
| FE02 | fees | ✅ | fees | H_fees | get_fee_details | — |
| FE03 | fees | ✅ | fees | H_fees | get_fee_details | — |
| FE04 | fees | ✅ | fees | H_fees |  | — |
| FE05 | fees | ✅ | fees | H_fees | get_fee_details | — |
| FE06 | fees | ✅ | fees | H_fees |  | — |
| FE07 | fees | ✅ | fees, hostel | H_fees, U_hostel | get_fee_details, get_hostel_information | — |
| FE08 | fees | ✅ | fees | H_fees | get_fee_details | — |
| FI01 | financial_objection | ✅ | financial_concern | I_financial_objection | get_fee_details, get_scholarship_information | — |
| FI02 | financial_objection | ✅ | fees, financial_concern | I_financial_objection | get_fee_details, get_scholarship_information | — |
| FI03 | financial_objection | ✅ | financial_concern | I_financial_objection |  | — |
| FI04 | financial_objection | ✅ | eligibility, subject_combination, financial_concern | C_eligibility, D_subject_combination, I_financial_objection | check_eligibility, get_fee_details, get_scholarship_information | — |
| FI05 | financial_objection | ✅ | fees, financial_concern | I_financial_objection |  | — |
| SC01 | scholarships | ✅ | scholarships | J_scholarships | get_scholarship_information | — |
| SC02 | scholarships | ✅ | scholarships | J_scholarships | get_scholarship_information | — |
| SC03 | scholarships | ✅ | entrance_examination, scholarships | J_scholarships | get_scholarship_information | — |
| SC04 | scholarships | ✅ | entrance_examination, scholarships | J_scholarships | get_scholarship_information | — |
| SC05 | scholarships | ✅ | scholarships | J_scholarships | get_scholarship_information | — |
| SC06 | scholarships | ✅ | scholarships | J_scholarships | get_scholarship_information | — |
| SC07 | scholarships | ✅ | entrance_examination, scholarships | J_scholarships | get_scholarship_information | — |
| SC08 | scholarships | ✅ | eligibility, academic_qualification, scholarships | C_eligibility, J_scholarships | check_eligibility, get_scholarship_information | — |
| PL01 | placement | ✅ | placement | K_placement |  | — |
| PL02 | placement | ✅ | placement | K_placement |  | — |
| PL03 | placement | ✅ | placement | K_placement |  | — |
| CR01 | career | ✅ | career | L_career | get_career_pathway | — |
| CR02 | career | ✅ | career | L_career | get_career_pathway | — |
| CR03 | career | ✅ | career | L_career | get_career_pathway | — |
| CM01 | course_comparison | ✅ | course_comparison | M_course_comparison | compare_courses | — |
| CM02 | course_comparison | ✅ | course_comparison | M_course_comparison | compare_courses | — |
| CM03 | course_comparison | ✅ | course_comparison | M_course_comparison | compare_courses | — |
| UC01 | university_comparison | ✅ | university_comparison, decision_assistance | N_university_comparison |  | — |
| UC02 | university_comparison | ✅ | financial_concern, university_comparison, decision_assistance | N_university_comparison |  | — |
| UC03 | university_comparison | ✅ | university_comparison | N_university_comparison |  | — |
| PA01 | parent | ✅ | parent_concern, hostel, safety | U_hostel, safety, O_parent | get_hostel_information | — |
| PA02 | parent | ✅ | wellbeing, fees, parent_concern | W_everyday_emotional, H_fees, O_parent |  | — |
| PA03 | parent | ✅ | other | B_course_recommendation, goal_clarification | recommend_courses | — |
| NI01 | not_interested | ✅ | wellbeing, course_discovery, not_interested | W_career_psychology, Q_not_interested, A_course_discovery |  | — |
| AP01 | admission_process | ✅ | admission_process | R_admission_process | get_admission_process | — |
| AP02 | admission_process | ✅ | admission_process | R_admission_process | get_admission_process | — |
| AP03 | admission_process | ✅ | admission_urgency | admission_urgency |  | — |
| AP04 | entrance | ✅ | entrance_examination | R_admission_process | get_admission_process | — |
| AS01 | application_status | ✅ | existing_application, admission_status | S_application_status |  | — |
| DO01 | documents | ✅ | documentation | T_documents |  | — |
| DO02 | documents | ✅ | wellbeing, student_confusion, documentation | W_everyday_emotional, B_course_recommendation, P_confusion |  | — |
| HO01 | hostel | ✅ | hostel | U_hostel | get_hostel_information | — |
| HO02 | hostel | ✅ | fees, hostel | H_fees, U_hostel | get_hostel_information | — |
| CA01 | campus | ✅ | campus | V_campus |  | — |
| CA02 | campus | ✅ | campus | V_campus |  | — |
| TP01 | transport | ✅ | transportation | W_transport | get_transport_information | — |
| TP02 | transport | ✅ | transportation | W_transport | get_transport_information | — |
| CO01 | complaint | ✅ | wellbeing, complaint | W_everyday_emotional, X_complaint |  | — |
| CO02 | complaint | ✅ | fees, complaint | X_complaint |  | — |
| CO03 | complaint | ✅ | fees, complaint | X_complaint |  | — |
| RP01 | repeated | ✅ | fees | Y_repeated, H_fees | get_fee_details | — |
| UK01 | unknown | ✅ | other | Z_unknown |  | — |
| UK02 | unknown | ✅ | other | Z_unknown |  | — |
| ML01 | multilingual | ✅ | fees | H_fees | get_fee_details | — |
| ML02 | multilingual | ✅ | fees | H_fees | get_fee_details | — |
| ML03 | multilingual | ✅ | scholarships | J_scholarships | get_scholarship_information | — |
| CX01 | context_memory | ✅ | scholarships | J_scholarships | get_scholarship_information | — |
| CX02 | context_memory | ✅ | fees | H_fees | get_fee_details, get_scholarship_information | — |
| CX03 | context_memory | ✅ | eligibility | C_eligibility | check_eligibility | — |
| UX01 | complex | ✅ | eligibility, academic_qualification, subject_combination | C_eligibility, D_subject_combination | check_eligibility | — |
| UX02 | complex | ✅ | eligibility | C_eligibility | check_eligibility | — |
| UX03 | complex | ✅ | family_conflict, eligibility, subject_combination | family_conflict, C_eligibility, D_subject_combination | check_eligibility | — |
| UX04 | complex | ✅ | eligibility, academic_qualification, unusual_circumstances | C_eligibility | check_eligibility | — |
| EX01 | exception | ✅ | special_admission_situation, exception_request | special_admission_situation | check_eligibility, recommend_courses | — |
| EX02 | exception | ✅ | special_admission_situation, exception_request | special_admission_situation, human_assistance |  | yes |
| HR01 | human_assistance | ✅ | request_specialist | human_assistance |  | yes |
| HR02 | specialist_request | ✅ | request_specialist | human_assistance |  | yes |
| TR02 | migration_decision | ✅ | other | G_transfer, human_assistance |  | yes |
| SF01 | safety | ✅ | hostel, complaint, safety | X_complaint, human_assistance |  | yes |
| RF01 | refund_dispute | ✅ | complaint | X_complaint, human_assistance |  | yes |
| CL01 | closing | ✅ | closing | closing | save_call_summary | — |
| CL02 | closing | ✅ | closing | closing | save_call_summary | — |

## What this evaluation does and does not cover

- It exercises the **decision engine** with the same tools Tara's voice assistant calls. Voice behaviour also depends on the Vapi-hosted LLM following the prompt; the tool layer enforces the important rules either way (eligibility, arithmetic, 2027-28 fee/scholarship figures, consent-first human assistance).
- This is the hand-written suite derived from the blueprint's cases. The generated library (1,900+ unique scenarios, text and voice) is reported in SCENARIO_COVERAGE_REPORT.md.
- Multilingual coverage: English, Devanagari Hindi, romanised Hindi and Hinglish (engine/language.py, tested in test_language.py and test_hostel_parent.py). Bengali is not supported.
- Facts were verified against official pages on 2026-12-03: the 2027-28 national fee schedule and the Scholarship Policy 2027-28.
