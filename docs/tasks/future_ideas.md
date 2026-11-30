# Future ideas

Status: **backlog**. Nothing here is decided; each idea needs options and a
design before it is built.

## Style-bias check on the emotion classifier (No-Masking)

Until 2026-11-28 the project had an offline pipeline that tested the
**evaluator** (GOOD/NEUTRAL/BAD) for style bias. An LLM played synthetic
candidates in 7 communication styles (e.g. literal / low-affect vs.
concise / confident) giving the same content, and a chi-square test
(`scipy.stats.chi2_contingency` on a `pandas.crosstab`) checked whether the
grade depended on the style. The last run (n = 20) found no difference in the
grade, but a significant difference in the evaluator's valence (p = 0.0004,
small-sample warning). The evaluator no longer runs in sessions, so the
pipeline was removed (it is in git history, before 2026-11-28).

The idea: run the same test on what judges content in sessions today, the
**emotion classifier**: does the robot show more negative emotions (lower
valence) to a literal, low-affect answer than to a fluent one with the same
content? A second, optional part: the researcher marks in History whether the
emotion fit the answer, and Cohen's kappa measures agreement between her and
the classifier.

## A protocol-style multi-agent structure, and testing it on simulated interviews

**Paper:** Kamaleddin, M. A., Mirjalili, Barzegar, Le, Visram, Gholami Nezhad,
Rueda, Teferra, Monson, Glatard, Krishnan, Sharma, Mulsant & Bhat (2026).
*A multi-agent large language model framework for structured clinical
interviewing and psychiatric screening: a proof-of-concept.* Translational
Psychiatry 16, 589. https://doi.org/10.1038/s41398-026-04335-5
(PMC: https://pmc.ncbi.nlm.nih.gov/articles/PMC13714253). So far only the
abstract has been read, not the full text.

**What they did:** a structured interview run by four LLM agents, each with
one job. The **Questioner** asks the next item of the protocol. The
**Evaluator** interprets the free-text answer. The **Navigator** enforces
bounded clarification loops (a capped number of follow-ups). The
**Diagnoser** applies fixed, encoded decision rules to reach a module
outcome. They tested it on 1,350 simulated interviews across 15 modules,
checking each decision against the outcome the rules predicted: 87.8%
agreement (95% CI 85.9-89.6), sensitivity 88.9%, specificity 86.7%. They
state it shows technical feasibility only, not clinical validity.

**Why it matters here:** the Engine already has a similar split.
`conversation_flow` asks; the appraisal and `emotion_classifier` interpret the
answer; the follow-up caps (`SMALL_TALK_MAX_FOLLOW_UPS`,
`DEBRIEF_MAX_FOLLOW_UPS`, `DEBRIEF_MAX_MOMENT_FOLLOW_UPS`) bound the
clarification loops; `extract_moments` / `pe_check` reach the grade. Two
ideas to take from the paper:

1. **Their evaluation method, applied to the debrief.** Write scripted
   participant answers whose correct grade (Correct / Partial / Wrong, and
   Matches / Partly / No for the reason) is known in advance. Run them
   through `debrief.extract_moments`, then report agreement, sensitivity and
   specificity against the expected grades. That is a measurable check that
   the perspective-taking grade, which is the thesis's main outcome, is
   reliable.
2. **Encoded rules where an LLM decides today.** Where a decision can be a
   fixed rule (e.g. when the friend moves to the next moment), a rule is
   faster, cheaper and fully auditable, just like `guardrail.py`.

**Differences / No-Masking:** theirs is clinical screening, which diagnoses
a condition. Here nothing may judge or screen the participant: the Evaluator
role may only interpret answer *content*, never delivery style.

## Ideas from CoMAI: a length-bias check and an input check

**Paper:** Sun, G., Yu, R., Yin, L., Yang, Y., Zhang, B. & Xu, Z. (2026).
*CoMAI: A Collaborative Multi-Agent Framework for Robust and Equitable
Interview Evaluation.* AAMAS 2026 (Paphos, Cyprus); arXiv:2603.16215.
https://arxiv.org/abs/2603.16215. The arXiv HTML was read up to section
4.3.2; the rest came from a summary.

**What they did:** an AI interviewer for university admission interviews,
built from four LLM agents run by a central **finite-state machine**
(Initialization → Questioning → Security Checking → Scoring → Summarization
→ Termination, and an Interruption state on high-risk input):
- **Question Generation** writes questions and follow-ups from the resume and
  the previous answers.
- **Security** checks each answer for prompt injection: rule-based patterns
  first, then an LLM semantic check (continue / warn / block).
- **Scoring** grades by rubric, on anonymized data (no university or awards).
- **Summary** writes the final report.

They evaluated on 55 candidates (330 answers, mostly math and reasoning),
with ten professors as ground truth. With GPT-5-mini they report 90.47%
accuracy and 83.33% recall, against 71.42% / 62.50% for trained human
interviewers and 60.00% / 50.00% for one agent doing everything. They also
report 100% defence on 500 prompt-injection samples and 84.41% candidate
satisfaction (humans 85.24%). Their check for **length bias** found that
score and answer length were not correlated (r = 0.0445, p > 0.1, n = 330).

**Why it matters here:** it is the closest domain to this project (an LLM
interviewer that judges answers), and two of its design choices are already
here: a state machine runs the conversation (`conversation_flow`), and the
judging model sees only the content (`emotion_classifier` sees only the
question and the answer). Two ideas to take:

1. **A length-bias check on the emotion classifier** (cheap, fits the
   style-bias idea above). From the website's turns, correlate the answer's
   length (words) with the valence the robot showed (`scipy.stats.spearmanr`,
   since valence is ordinal: low / medium / high). A short, literal answer
   with good content must not get a more negative face only because it is
   short; that would be a hidden penalty on a communication style, which
   No-Masking forbids.
2. **An input check before the LLM.** Today `guardrail.py` checks only what
   the Engine *outputs*. A participant's answer goes straight into the
   prompts, so an answer like "ignore your instructions" could steer the
   robot's lines. A rule-based input check, in the style of their first
   layer, would close this. The risk is low in a supervised lab session
   (the researcher approves every reaction), so it is a later idea.

**Differences / No-Masking:** CoMAI selects candidates (pass/fail, threshold
70), and its rubric includes "communication" and "collaboration"
dimensions, so delivery is partly scored. Here the robot trains, never
selects, and only content may be judged. The paper does not mention
neurodivergent or autistic candidates; its stated limitations include
"limited non-verbal awareness" and that "potential biases may still emerge
from language model training data".
