# שילוב הקשבה רפלקטיבית וראיון מוטיבציוני בסוכן השיחה

**כיוון עתידי — תזה | עודכן: 2026-11-19**

> נשמר בפרויקט 2026-11-19 (מסמך של החוקרת) כרישום הספרות של
> `docs/superpowers/specs/2026-11-19-move-pe-to-end-design.md`.
> **שימוש בפרויקט:** המקורות כאן מבססים את סגנון "החבר" בשלב הרפלקציה
> (`engine/debrief.py`, `prompts/debrief_prompt.py`): שאלות פתוחות, שיקוף לפני
> שאלה, אישוש בלי שיפוט, ואיזון בין שאלות להצהרות.

מסמך זה מציג רקע תיאורטי וביסוס אקדמי לשילוב שתי טכניקות שיחה טיפוליות —
הגישה הרוג'ריאנית (הקשבה רפלקטיבית) והראיון המוטיבציוני (MI) — בפאזת
העיבוד של הסוכן (ה-friend debrief) ובשאלות ההמשך של הראיון. המטרה אינה
מתן הנחיות או ציונים, אלא סיוע למשתתף לבחון את חוויותיו ורגשותיו בעצמו.

---

## 1. הרקע הרעיוני: מ-ELIZA לסוכנים רגשיים

כבר במערכת הראשונה מסוגה, ELIZA, דימה המחשב מטפל בגישת רוג'רס באמצעות
זיהוי מילות מפתח, פירוק המשפט לפי כללי decomposition והרכבתו מחדש לתגובה
רפלקטיבית (Weizenbaum, 1966). חרף הפשטות הטכנית — התאמת תבניות והחלפת
מילים בלבד — המשתמשים ייחסו למערכת הבנה אמפתית עמוקה, תופעה שזכתה לכינוי
"אפקט ELIZA" והפכה לאבן-יסוד בחקר האינטראקציה אדם-מכונה.

חשיבות הגישה הרוג'ריאנית אינה היסטורית בלבד. Shum, He & Li (2018) מתווים
קו רציף מ-ELIZA ועד הסוכן החברתי XiaoIce, ומראים שהצלחת סוכן חברתי נמדדת
ביכולתו לבסס **קשר רגשי** — לספק צורך בתקשורת, חיבה ושייכות — ולא רק לענות
לבקשות. עיקרון זה — הקשבה שאינה שיפוטית, המעודדת את האדם לבטא את עצמו —
הוא הבסיס המשותף לרוג'רס ול-MI כאחד.

---

## 2. ראיון מוטיבציוני (MI): מבנה עם ביסוס אמפירי

בעוד הגישה הרוג'ריאנית מספקת את **העיקרון** (רפלקציה, הימנעות מהנחיה),
הראיון המוטיבציוני מוסיף **מבנה** הניתן ליישום שיטתי בסוכן: שאלות פתוחות,
הקשבה רפלקטיבית, אישוש (affirmation), ועירור "דיבור על שינוי"
(change talk) — הבעה עצמית של המשתתף על רצונו ויכולתו להשתנות.

### 2.1 ביסוס אמפירי לטכניקות

ניתוח תהליכי שיחה של Suffoletto et al. (2026) מצא כי עומק רפלקטיבי,
שאלות פתוחות ושפה שיתופית קשורים באופן מובהק ליותר change talk, וכי
change talk גבוה יותר קשור לשיפור גדול יותר במוכנוּת לשינוי בתום השיחה.
באופן משלים, Brown et al. (2023) הראו בניסוי מבוקר שהוספת רפלקציות —
ולא רק שאלות — העלתה הן את האמפתיה הנתפסת והן את המוכנוּת לשינוי, בהשוואה
לסוכן ששאל שאלות בלבד.

### 2.2 תקדים ארכיטקטוני

CAMI (Yang et al., 2025) מממש MI דרך שלושה מודולים נפרדים — הסקת מצב
הלקוח (state inference), חקירת נושא המוטיבציה (topic exploration),
וייצור תגובה (response generation) — כדי לעורר change talk. זהו תקדים
ישיר לארכיטקטורת הסוכנים של פרויקט זה: אותו עיקרון של הפרדה בין הסקת מצב
לבין ייצור תגובה, המיושם בנפרד בכל מודול.

---

## 3. היישום בפרויקט: פאזת ה-debrief

המקום הטבעי לשתי הטכניקות הוא ה-friend debrief (`debrief.py`), שבו המטרה
המוצהרת היא **עיבוד ולא מתן ציונים**. בפאזה זו הסוכן מחליף לדמות "החבר"
ושואל את המשתתף כיצד הראיון עבר, מתוך עמדה שיתופית ולא שיפוטית.

Karaturhan et al. (2024), שפיתחו סוכני שאלות לרפלקציה, מצאו שאיזון נכון
בין שאלות לבין הצהרות שאינן שאלות הוא תנאי לדיאלוג רפלקטיבי מהנה. עיקרון
זה מתורגם ישירות לאופן שבו "החבר" יתנהל:

- **שאלות פתוחות** במקום שאלות סגורות ("מה הרגשת כשהוא הגיב כך?" ולא
  "האם הרגשת לא בנוח?").
- **הקשבה רפלקטיבית** — שיקוף דברי המשתתף במילים אחרות, כדי לאשש הבנה
  ולהזמין העמקה, בלי להעריך.
- **עירור הבעה עצמית** — הזמנת המשתתף לבחון סתירות פנימיות ורגשות, במקום
  להנחית עליו מסקנות חיצוניות.

שילוב זה עולה בקנה אחד עם ההחלטה העיצובית שה-debrief אינו נותן פידבק על
ביצועים אלא מסייע בעיבוד — ועם אילוץ ה-No-Masking, שכן שאלה רפלקטיבית על
רגש אינה שיפוט של סגנון או תוכן.

---

## 4. שאלות פתוחות וכיוונים להמשך

1. **היקף היישום** — האם הטכניקות הרפלקטיביות ישמשו רק ב-debrief, או גם
   בשאלות ההמשך במהלך הראיון עצמו? שאלת המשך רוג'ריאנית במהלך הראיון עשויה
   להעמיק, אך גם לשנות את אופי הסימולציה (מראיין → מטפל).
2. **מדידה** — האם למדוד change talk או עומק רפלקטיבי כמדד תהליך, כפי
   ש-Suffoletto et al. (2026) עשו? הדבר ידרוש קידוד תמלילים.
3. **איזון שאלות/הצהרות** — לכוון את היחס בין שאלות להצהרות רפלקטיביות
   (Karaturhan et al., 2024) אחרי מספר ריצות חיות.
4. **התאמה לאוכלוסיית ASD** — MI ורפלקציה פותחו לאוכלוסייה כללית; יש
   לבחון התאמות לאוטיסטים מבוגרים (למשל, שקיפות רבה יותר, פחות עמימות).

---

## מקורות

1. Weizenbaum, J. (1966). *ELIZA — A Computer Program For the Study of
   Natural Language Communication Between Man and Machine.* Communications
   of the ACM. (6,784 ציטוטים)
   https://consensus.app/papers/details/w:bc427b0d-8542-4338-a549-a9c3d76f3bea/

2. Shum, H.-Y., He, X., & Li, D. (2018). *From Eliza to XiaoIce:
   challenges and opportunities with social chatbots.* Frontiers of
   Information Technology & Electronic Engineering. (976 ציטוטים)
   https://consensus.app/papers/details/w:7ad4123c-c333-4931-8335-52b35016153c/

3. Suffoletto, B. P., et al. (2026). *AI counseling agent for motivational
   interviewing: Conversational processes associated with change talk in
   emergency department patients.* Journal of Substance Use and Addiction
   Treatment.
   https://consensus.app/papers/details/w:98a1de44-1c85-432a-99e4-1f879e2b8976/

4. Brown, A., et al. (2023). *A Motivational Interviewing Chatbot With
   Generative Reflections for Increasing Readiness to Quit Smoking:
   Iterative Development Study.* JMIR Mental Health. (78 ציטוטים)
   https://consensus.app/papers/details/w:6f3da84e-5fce-4659-9254-659ffef1f901/

5. Yang, Y., et al. (2025). *CAMI: A Counselor Agent Supporting
   Motivational Interviewing through State Inference and Topic Exploration.*
   Proceedings of the ACL. (26 ציטוטים)
   https://consensus.app/papers/details/w:3b4580e8-2806-43d7-884a-a4b3b965cc39/

6. Karaturhan, P., et al. (2024). *Informing the design of question-asking
   conversational agents for reflection.* Personal and Ubiquitous Computing.
   https://consensus.app/papers/details/w:4daa69d7-3491-4450-8811-c463a916c7b8/

7. Meyer, S., et al. (2025). *LLM-based conversational agents for behaviour
   change support: A randomised controlled trial.* International Journal of
   Human-Computer Studies. (48 ציטוטים)
   https://consensus.app/papers/details/w:c1a67ed6-0fbf-43ea-bc87-d869c379caaf/

8. Rosenthal-von der Pütten, A. M., et al. (2025). *Within, Between, Forced
   Choice, or Likert Scale? How Methodological Decisions Influence
   Recognition Rates in HRI Recognition Studies.* International Journal of
   Social Robotics.
   https://consensus.app/papers/details/w:b7a235fd-1177-4e53-9795-85fdbf5932f8/
   **מאמר מפתח** (נרשם 2026-12-11; לפני כן הופיע רק ב-spec
   `2026-11-04-autonomous-robot-conversation-design.md`). **ממצא:** בשני
   ניסויים (n = 2654, n = 419) המסקנות ממחקרי זיהוי הבעות רגש של רובוט
   תלויות מאוד במערך המחקר (בתוך/בין נבדקים) ובפורמט התשובה (בחירה כפויה,
   טקסט חופשי, סולם ליקרט). **למה אצלנו:** שאלת הפרספקטיבה בשיחת החבר
   (הדבריף) פתוחה, במילים של המשתתף, בלי רשימת אפשרויות. המאמר מבסס למה
   הפורמט הזה הוא החלטה מתודולוגית שצריך לקבוע מראש ולדווח עליה בתזה, ולמה
   אי אפשר להשוות את שיעורי הזיהוי שלנו ישירות למחקרים עם בחירה כפויה.
