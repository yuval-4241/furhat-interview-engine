# Interviewer emotion layer — literature

Added 2026-11-19 from the researcher's spec (the entries exactly as given;
`[VERIFY]` flags kept). Keys are cited in code and prompts as `[LIT: <key>]`.
"Used in" lists the planned components of `docs/emotion_layer_plan.md`
(nothing is built yet — conflicts C1–C8 there wait for decisions).

- `barrick2010`: Barrick, M. R., Swider, B. W., & Stewart, G. L. (2010). Initial evaluations in the interview: Relationships with subsequent interviewer evaluations and employment offers. *Journal of Applied Psychology, 95*(6), 1163–1172. https://doi.org/10.1037/a0019918
  Used in: `initial_impression`. (Until 2026-11-29 also `liking` kept separate from `competence_impression`; `liking` was removed.) Since 2026-12-12: built from values fit only (researcher decision).
- `barrick2012`: Barrick, M. R., Dustin, S. L., Giluk, T. L., Stewart, G. L., Shaffer, J. A., & Swider, B. W. (2012). Candidate characteristics driving initial impressions during rapport building: Implications for employment interview validity. *Journal of Occupational and Organizational Psychology, 85*(2), 330–352. https://doi.org/10.1111/j.2044-8325.2011.02036.x
  Used in: `initial_impression` (pending C1: No-Masking). Since 2026-12-12: `competence_impression` removed; the first impression is built from values fit only.
- `swider2016`: Swider, B. W., Barrick, M. R., & Harris, T. B. (2016). Initial impressions: What they are, what they are not, and how they influence structured interview outcomes. *Journal of Applied Psychology, 101*(5), 625–638. https://doi.org/10.1037/apl0000077
  Used in: `initial_weight`; Perspective Conversation §2 (first impression and its weight). Since 2026-12-12: `initial_weight` and its decay removed (researcher decision); the first impression itself stays (Perspective Conversation §2).
- `dougherty1994`: Dougherty, T. W., Turban, D. B., & Callender, J. C. (1994). Confirming first impressions in the employment interview: A field study of interviewer behavior. *Journal of Applied Psychology, 79*(5), 659–665. https://doi.org/10.1037/0021-9010.79.5.659
  Used in: expression layer (positive impression → warmer, selling, fewer probes); Perspective Conversation §7 (bias awareness). Since 2026-12-11: `sell_role` removed; still Perspective Conversation §6 (first-impression bias; was §7). Since 2026-12-12: the bias section (§6) was removed, so used in nothing.
- `frieder2016`: Frieder, R. E., Van Iddekinge, C. H., & Raymark, P. H. (2016). How quickly do interviewers reach decisions? An examination of interviewers' decision-making time across applicants. *Journal of Occupational and Organizational Psychology, 89*(2), 223–248. https://doi.org/10.1111/joop.12118
  Used in: `confidence` and decision timing; expression (low confidence → keep gathering evidence); Perspective Conversation §6. **Rejected by the researcher 2026-12-11** (Scientific basis review): may not be cited. `confidence`, the decision, `gather_evidence` and Perspective Conversation §6 removed from the code.
- `zhao2023`: Zhao, S. (2023). *Exploring and monitoring interviewers' cognitive processes of decision making using think aloud method* [Doctoral thesis, University of Strathclyde]. https://stax.strath.ac.uk/concern/theses/tt44pn33c (note: doctoral thesis, not peer-reviewed article)
  Used in: per-turn private notes (think-aloud trace).
- `bangerter2014`: Bangerter, A., Corvalan, P., & Cavin, C. (2014). Storytelling in the selection interview? How applicants respond to past behavior questions. *Journal of Business and Psychology, 29*(4), 593–604.
  Used in: response-form classification (logged; chooses which probe to ask; since 2026-11-29 it changes no value); Perspective Conversation §3.
- `bangerter2023`: Bangerter, A., Mayor, E., Muralidhar, S., Kleinlogel, E. P., Gatica-Perez, D., & Schmid Mast, M. (2023). Automatic identification of storytelling responses to past-behavior interview questions via machine learning. *International Journal of Selection and Assessment.* [VERIFY volume/pages] — confirmed 2026-11-19 (journal, year, authors, content): https://consensus.app/papers/details/w:9998572b-d25a-4f43-b285-e516bdc49dc4/ — ML identified stories (78%) and situation / task-action / result utterances.
  Used in: S-A-R check and the missing action / result probes (since 2026-11-29 a probe only, no value change); Perspective Conversation §3. **Rejected by the researcher 2026-12-11** (Scientific basis review): may not be cited. Its tags in the code were replaced by `bangerter2014` / `brosy2020`; the logic stays.
- `brosy2020`: Brosy, J., Bangerter, A., & Ribeiro, S. (2020). Encouraging the production of narrative responses to past-behaviour interview questions: Effects of probing and information. [VERIFY journal, volume, pages] — found 2026-11-19: *European Journal of Work and Organizational Psychology*, listed as **2019** (the spec says 2020; check online vs. print year). https://consensus.app/papers/details/w:69bc7b2c-708e-46dd-a94a-ece79b177491/ — only ~50% of real answers to past-behavior questions were stories; probing produced more stories.
  Used in: one probe before penalising a non-story answer; targeted probes (pending C3).
- `brosy_thesis`: Brosy, J. *A glimpse into social interactions in the selection interview: Disfluencies, storytelling, laughter and their impact on interview outcomes* [Doctoral thesis, Université de Neuchâtel]. [VERIFY year] — not found in Consensus (2026-11-19). A related peer-reviewed paper from the same work: Brosy, J., et al. (2020). Laughter in the selection interview: impression management or honest signal? *European Journal of Work and Organizational Psychology.* https://consensus.app/papers/details/w:7a3f2ad5-eb94-4e46-bac2-48b99ac04640/
  Used in: rule B, delivery cues (pending C1, C8); expression (light humor).
- `roulin2014`: Roulin, N., Bangerter, A., & Levashina, J. (2014). Interviewers' perceptions of impression management in employment interviews. *Journal of Managerial Psychology, 29*(2), 141–163. https://doi.org/10.1108/JMP-10-2012-0295
  Used in: `trust`; rule C (authenticity, skepticism); expression (skepticism → specific follow-ups); Perspective Conversation §4.
- `cable_judge1997`: Cable, D. M., & Judge, T. A. (1997). Interviewers' perceptions of person-organization fit and organizational selection decisions. *Journal of Applied Psychology, 82*(4), 546–561. https://doi.org/10.1037/0021-9010.82.4.546
  Used in: `po_fit` from values in stories (also in `interviewer_judgment.md`). Since 2026-12-12: `ethics_violated` removed; an honesty violation is a plain values violation.
- `kristof_brown2000`: Kristof-Brown, A. L. (2000). Perceived applicant fit: Distinguishing between recruiters' perceptions of person-job and person-organization fit. *Personnel Psychology, 53*(3), 643–671. https://doi.org/10.1111/j.1744-6570.2000.tb00217.x
  Used in: `pj_fit` vs `po_fit` kept separate; Perspective Conversation §5 (also in `interviewer_judgment.md`). Since 2026-12-12 (researcher decision, simpler architecture): `pj_fit` and the skills evidence removed, so the P-J / P-O split is gone; `po_fit` (values fit) stays, grounded by `cable_judge1997`.
- `rivera2012`: Rivera, L. A. (2012). Hiring as cultural matching: The case of elite professional service firms. *American Sociological Review, 77*(6), 999–1022. https://doi.org/10.1177/0003122412463213
  Used in: nothing since 2026-11-29 (`liking`, `pp_spark` and the similarity rule were removed; kept here as the source for a possible later bias condition).
- `higgins_judge2004`: Higgins, C. A., & Judge, T. A. (2004). The effect of applicant influence tactics on recruiter perceptions of fit and hiring recommendations: A field study. *Journal of Applied Psychology, 89*(4), 622–632. [VERIFY DOI] — confirmed 2026-11-19: https://consensus.app/papers/details/w:dd26bf60-f4a2-4553-addf-304da3036566/ — **note:** the effect is of applicant *ingratiation* (an influence tactic) on perceived fit; self-promotion had weak, non-significant effects.
  Used in: rule D (interest in the company / agreement → `po_fit` slight ↑). Since 2026-12-12: `interest_in_company` removed (never fired in the logged sessions; researcher decision), so used in nothing.
- `wilhelmy2016`: Wilhelmy, A., Kleinmann, M., König, C. J., Melchers, K. G., & Truxillo, D. M. (2016). How and why do interviewers try to make impressions on applicants? A qualitative study. *Journal of Applied Psychology, 101*(3), 313–332. https://doi.org/10.1037/apl0000046
  Used in: expression layer signaling modes (attractiveness, authenticity, closeness, professional distance, superiority distance). **Rejected by the researcher 2026-12-11** (Scientific basis review): may not be cited. Signaling modes removed.
- `graves_karren1992`: Graves, L. M., & Karren, R. J. (1992). Interviewer decision processes and effectiveness: An experimental policy-capturing investigation. *Personnel Psychology, 45*(2), 313–340. https://doi.org/10.1111/j.1744-6570.1992.tb00852.x
  Used in: personas weight criteria differently; "effective interviewer" flag; Perspective Conversation §7. **Rejected by the researcher 2026-12-11** (Scientific basis review): may not be cited. Persona weights, `effective_interviewer` and the persona test removed.
- `highhouse2008`: Highhouse, S. (2008). Stubborn reliance on intuition and subjectivity in employee selection. *Industrial and Organizational Psychology, 1*(3), 333–342. https://doi.org/10.1111/j.1754-9434.2008.00058.x
  Used in: Charmer / Challenger hold gut judgments with high confidence. Since 2026-12-11: used in nothing (the personas and `confidence` were removed).
- `papalia2024`: Papalia, A. (2024). *Interviewology: The new science of interviewing.* Harper Business. (note: practitioner framework, not peer-reviewed)
  Used in: the four persona labels only (Charmer, Examiner, Harmonizer, Challenger) — never as grounding for a rule. Thesis future direction (2026-12-11): the four styles as experimental conditions (weights + decision timing); note in the thesis folder `כיוונים עתידיים/סגנונות-מראיין-ותזמון-החלטה-Papalia.md`. **Rejected by the researcher 2026-12-11** (Scientific basis review): may not be cited. The personas removed from the code; the future-direction note stays (researcher decision 2026-12-11).

## Company values (added 2026-11-19, researcher-approved; found with Consensus)

The five company values the interviewer compares against for `po_fit`
(`config/emotion.yaml` → `company_values`). Not in the spec's list: added at
the researcher's request after a literature search.

- `judge_bretz1992`: Judge, T. A., & Bretz, R. D. (1992). Effects of work values on job choice decisions. *Journal of Applied Psychology.* https://consensus.app/papers/details/w:af123c58-c346-4956-aed6-f18083ade383/
  Used in: the four most salient work values — achievement (incl. learning new skills), concern for others, honesty, fairness (reporting Ravlin & Meglino, 1987) → company values 1, 3, 4, 5. **Rejected by the researcher 2026-12-11** (Scientific basis review): may not be cited. The values stay (researcher decision 2026-12-11): fairness and achievement are now the researcher's [DESIGN] choice, with no paper.
- `sackett_walmsley2014`: Sackett, P. R., & Walmsley, P. T. (2014). Which personality attributes are most important in the workplace? *Perspectives on Psychological Science.* https://consensus.app/papers/details/w:ebc40b38-f4d9-4d2b-aa11-f10d0f54241a/
  Used in: conscientiousness- and agreeableness-related attributes matter across jobs → company values 2 (responsibility) and 3 (cooperation).
- `dunn1995`: Dunn, W. S., et al. (1995). Relative importance of personality and general mental ability in managers' judgments of applicant qualifications. *Journal of Applied Psychology.* https://consensus.app/papers/details/w:fc96998d-59a5-4639-9348-19a18af25155/
  Used in: managers weight conscientiousness heavily in hirability → company value 2.
- `sackett1996`: Sackett, P. R., et al. (1996). New developments in the use of measures of honesty, integrity, conscientiousness, dependability, trustworthiness, and reliability for personnel selection. *Personnel Psychology.* https://consensus.app/papers/details/w:45a33f53-6d54-43be-bf88-3bd456dfb106/
  Used in: honesty/integrity and dependability as selection criteria → company values 1, 2.
- `klotz2013`: Klotz, A. C., et al. (2013). The role of trustworthiness in recruitment and selection: A review and guide for future research. *Journal of Organizational Behavior.* https://consensus.app/papers/details/w:00785520-d76b-405d-95d8-153a91854bbb/
  Used in: integrity as part of perceived trustworthiness → company value 1.
- `wehner2020`: Wehner, C., et al. (2020). Do recruiters select workers with different personality traits for different tasks? A discrete choice experiment. https://consensus.app/papers/details/w:7eaf919b-6279-4295-87e0-62cdf4ebdcec/
  Used in: recruiters prefer conscientious and agreeable applicants → company values 2, 3.
- `moy2006`: Moy, J. W. (2006). Are employers assessing the right traits in hiring? Evidence from Hong Kong companies. *The International Journal of Human Resource Management.* https://consensus.app/papers/details/w:03d6f7b7-f7f5-4a51-a20f-e88478ff526e/
  Used in: recruiters call conscientiousness ideal but assess extraversion in interviews → why extraversion / social style is deliberately not a company value (No-Masking, decision C1). **Rejected by the researcher 2026-12-11** (Scientific basis review): may not be cited. No code was built on it.


## Found while verifying (2026-11-19) — relevant to decision C1, not yet used

- Clin, É., et al. (2023). Listener- versus speaker-oriented disfluencies in autistic adults. *Journal of Speech, Language, and Hearing Research.* https://consensus.app/papers/details/w:82df5fdd-e2d2-41ec-88e1-e1416512d159/
  Would support: autistic and neurotypical adults produce different disfluency patterns (fewer "uh/um", more prolongations), so disfluency-based rules (the spec's rule B) would treat autistic candidates differently — the rationale for C1 (content only). Add to the thesis only if the researcher wants it.
