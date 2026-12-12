# How interviewers judge candidates — and what that means for the robot's emotions

Topic review, 2026-11-19. Purpose in this project: ground the robot
interviewer's emotional reactions in how real interviewers evaluate answers,
so that each emotion means an interviewer's **appraisal of the answer's
content** (researcher decision 2026-11-19 — a deliberate change to the
2026-11-18 rule that the reaction line never judges the answer). No-Masking
still applies: the appraisal is of content only, never of delivery (tone,
eye contact, fluency, length, structure).

Sources found with Consensus (semantic search over peer-reviewed papers).
Each entry says **what it is used for here**.

## 1. What interviewers look at

- **Two kinds of fit, judged separately.** Recruiters judge person–job fit
  (P-J) mainly from knowledge, skills and abilities, and person–organization
  fit (P-O) mainly from values and personality; each independently predicts
  hiring recommendations [1].
  *Used for:* the two positive appraisal axes (fit to the job, fit to the
  organization) behind HAPPINESS / EXCITED.
- **P-O fit weighs heavily.** Interviewers compare the values they perceive
  in the applicant with the organization's values; perceived (not actual)
  values congruence drives their fit judgment, which had the largest effect
  on hiring recommendations [2].
  *Used for:* values-related content (e.g. how the candidate treats
  colleagues, quality, honesty) as a legitimate trigger for positive or
  negative reactions.
- **What interviews measure.** A taxonomy of 7 construct types; most rated
  are basic personality and applied social skills, then mental capability and
  job knowledge/skills; structured interviews focus more on constructs that
  predict performance [3]. Structured interviews: review of structure,
  probing/follow-up, rating scales [4]; components of structure [5].
  *Used for:* which content counts as evidence (concrete examples of
  knowledge, skills, behavior) — and why a generic answer gives an
  interviewer nothing to appraise (BORED).
- **Interviews have several goals:** a targeted assessment, making a positive
  impression on the applicant, and informing the applicant [6].
  *Used for:* the robot stays an interviewer who also wants the candidate to
  have a good experience — reactions are restrained and professional.

## 2. Bias — why the appraisal must stay on content

- "Fit" is also used to justify excluding groups of candidates [7].
- Autistic candidates were rated lower than neurotypical ones on video, but
  higher when raters read only the transcript [8]; observers use different
  behavioral cues for autistic candidates [9]; adapted questions reduced the
  gap [10].
  *Used for:* the No-Masking rule in the appraisal table (content only), and
  for keeping "fit" about values and skills the candidate describes, never
  about social style.

## 2b. An LLM as the judge of answer content (key paper)

- LLM ratings of interview answers (from the transcript only) reached
  agreement with trained human raters comparable to a single human rater and
  to supervised ML; at the interview level r = .72 (latent .96). Construct
  definitions in the prompt helped; few-shot examples did not; scoring one
  answer per call was clearly better than nine at once; larger, newer models
  and temperature 0 were better; ensembles of several outputs helped. LLM
  scores sometimes showed larger group differences than humans [11].
  *Used for:* grounding that an LLM can judge the content of interview
  answers (the checklist in `prompts/appraisal_prompt.py` and the emotion
  classifier): one answer per call, construct definitions in the prompt, no
  few-shot examples, a large model, text only. Two deliberate differences to
  write up in the thesis: the emotion classifier runs at temperature 0.8 and
  sees the last shown emotions (variety of reactions over reproducibility).
  Replaces Bangerter et al. (2023), removed by the researcher 2026-12-05.

## 3. Proposed appraisal table (for the researcher's approval)

What in the **content** of an answer would make a real interviewer feel each
emotion. Rows EXCITED, FEAR, ANGER refined by the researcher 2026-11-19;
CONTEMPT narrowed so it doesn't overlap ANGER. The classifier picks by this table; the reaction line's second
sentence expresses the appraisal (e.g. HAPPINESS: "this sounds like something
that would really help our team").

| Emotion | An interviewer feels it when the answer's content shows… |
|---|---|
| HAPPINESS | a good fit: relevant skills/experience for the job (P-J), or values that match the organization (P-O) — a positive impression |
| EXCITED | value beyond expectations: an extraordinary achievement, a special and unusual story, initiative or impact that would clearly benefit the company |
| SURPRISE | something that contradicts the interviewer's expectations (an unexpected background, choice or achievement) |
| FEAR | a risk to the organization: a concern the candidate won't fit the company, won't get along with people (e.g. preferring to work alone, avoiding teamwork) or won't manage the task; ignoring safety/procedures, a serious mistake, reliability concerns |
| SADNESS | loss, hardship, failure or a missed opportunity the interviewer empathises with |
| ANGER | a complete mismatch with the company's values, or personal views that clash with them; unfair or harmful behavior toward others or the work (blaming others, breaking commitments) |
| CONTEMPT | belittling or dismissing other people (looking down on colleagues, customers or others' work) — not merely preferring to work alone (that is FEAR) |
| DISGUST | an ethical violation (dishonesty, cheating, mistreating people) |
| BORED | generic content with no concrete example — nothing to assess |
| SLEEPY | content unrelated to the question or the job |

Never from delivery: how long, fluent, confident or structured the answer is.
BORED/SLEEPY are about missing or off-topic *content* only.

## Sources

1. Kristof-Brown, A. L. (2000). Perceived applicant fit: Distinguishing between recruiters' perceptions of person-job and person-organization fit. *Personnel Psychology*. https://consensus.app/papers/details/w:ecf475fc-1c76-476c-995e-ddfda513fd7c/
   Since 2026-12-12: the interviewer layer no longer judges job fit or skills (researcher decision, simpler architecture); only values fit remains.
2. Cable, D. M., & Judge, T. A. (1997). Interviewers' perceptions of person-organization fit and organizational selection decisions. *Journal of Applied Psychology*. https://consensus.app/papers/details/w:91cbae4a-6eda-466e-b544-a805fcf4b270/
3. Huffcutt, A. I., et al. (2001). Identification and meta-analytic assessment of psychological constructs measured in employment interviews. *Journal of Applied Psychology*. https://consensus.app/papers/details/w:c6f2943f-d3b4-4816-a966-88ad755f7275/
   Since 2026-12-12: the interviewer layer's skills checklist (`capabilities`) was removed; the concrete-example check and the face classifier's use stay.
4. Levashina, J., et al. (2013). The structured employment interview: Narrative and quantitative review of the research literature. *Personnel Psychology*. https://consensus.app/papers/details/w:3d193b1e-5aa4-46e6-b690-b46a2283595c/
5. Campion, M. A., et al. (1997). A review of structure in the selection interview. *Personnel Psychology*. https://consensus.app/papers/details/w:56ae8c6c-792a-4926-a6f5-6febe87029d1/
6. Wingate, T. G., et al. (2024). What are interviews for? A qualitative study of employment interview goals and design. *Human Resource Management*. https://consensus.app/papers/details/w:37e038be-05a5-4249-b548-358ca5e57db0/
7. Tholen, G. (2023). Matching candidates to culture: How assessments of organisational fit shape the hiring process. *Work, Employment and Society*. https://consensus.app/papers/details/w:b36a277a-8421-4d62-af3a-c43d8f80e183/
8. Whelpley, C. E., et al. (2022). Seeing is disliking: Evidence of bias against individuals with autism spectrum disorder in traditional job interviews. *Journal of Autism and Developmental Disorders*. https://consensus.app/papers/details/w:c41cc971-d70a-441b-a4c2-4d5a50e3312b/
9. Norris, J. E., et al. (2024). Perceptions of autistic and non-autistic adults in employment interviews: The role of impression management. *Research in Autism*. https://consensus.app/papers/details/w:82155389-6369-4d7b-9abe-b0d7bf2f396d/
10. Maras, K., et al. (2020). Ameliorating the disadvantage for autistic job seekers: An initial evaluation of adapted employment interview questions. *Autism*. https://consensus.app/papers/details/w:9c95c3e3-a7d2-47fb-8673-236c2281fc8c/
11. Stockdale, K., Hickman, L., & Liu, S. (2026). Scoring employment interviews with large language models: Evaluation design components, validity investigations, and best practice recommendations. *Journal of Applied Psychology*, advance online publication. https://doi.org/10.1037/apl0001396 — data, code and prompts (Table S2): https://osf.io/e2w7b/?view_only=178458b721144cc89e3bd3c86fecc4a1
