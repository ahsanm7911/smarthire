# Interview Question Generation Evaluation

- Provider: **kie** (gemini-3-8-flash-openai)
- Candidate profiles: 5 (synthetic resumes parsed by the Module 2 parser)
- Sessions planned: 15, failed after repair: 0 (**valid output: 100%**), repairs needed: 0
- Questions generated: 100
- **Personalised technical questions** (mention the candidate's own skill/project): 85% of 55
- **Technical domains covered:** 6 — Backend Development, Cloud & DevOps, Data Science & Analytics, Databases, Mobile Development, Software Testing & QA
- Near-duplicate question pairs within a session: 0
- Urdu questions in Urdu script: 100% of 20
- Adaptive turns: 30, failed: 0; follow-up decision as expected: 100% (follow-up asked after strong answer: 0/15, after vague answer: 15/15)
- Follow-ups the model wrote on a 4-5 rated answer (dropped by the engine): 0; turns without a next question (planned question used): 0
- Mean answer rating: strong answer 4.9/5, vague answer 1.0/5
- Latency per call: median 7.7s, max 49.1s
- Credits used: 5.51
- Errors: none

## Sample turns

- **strong answer** (en) to: Why did you choose software engineering, and what kind of role are you looking for in your first job?
  - rated 5/5: The candidate clearly explained their motivation with a concrete project example and articulated specific goals for their first role.
  - follow-up: —
- **vague answer** (en) to: During your internship at Saffron Digital Agency, how did you structure the reporting module for 24 staff members? What trade-offs did you make around data refresh and performance?
  - rated 1/5: The candidate gave a non-answer without explaining how they built the reporting module or handled performance.
  - follow-up: Let's narrow it down: what kind of data did the reporting module display for the staff, and how did the app fetch it?
- **strong answer** (en) to: Why did you choose software engineering, and what kind of role are you looking for in your first job?
  - rated 5/5: Clear, specific answer backed by a concrete project example and well-defined goals for the first role.
  - follow-up: —
- **vague answer** (en) to: When you built the reporting module used by twenty-four staff members at Saffron Digital Agency, how did you balance data freshness against app performance? Why did you choose that approach?
  - rated 1/5: The candidate gave a vague non-answer without addressing how the reporting module handled data or performance.
  - follow-up: Let's narrow it down: in that reporting module, did the app fetch fresh data from the server every time someone opened a screen, or did it cache older data locally?
- **strong answer** (ur) to: Why did you choose software engineering, and what kind of role are you looking for in your first job?
  - rated 5/5: Clearly explains motivation with a concrete leadership example and defines specific goals for a first role.
  - follow-up: —
- **vague answer** (ur) to: Library Management System پر کام کرتے ہوئے جب team members کی ترجیحات یا کام کے طریقے مختلف ہوں تو آپ ہم آہنگی کیسے قائم کرتے ہیں؟ کوئی ایسی صورتحال بتائیں جہاں آپ نے مشترکہ ہدف کے لیے اپنا اپروچ بدلا ہو؟
  - rated 1/5: The candidate gave a non-answer without addressing teamwork or providing any example.
  - follow-up: کوئی بات نہیں، اسے سادہ رکھتے ہیں: Library Management System بناتے وقت آپ اور آپ کے ساتھیوں کے درمیان کام تقسیم کرنے یا کسی فیچر پر اتفاق کرنے کا کیا طریقہ تھا؟

## Sample sessions (for manual relevance review)

### mixed · en · domains: Mobile Development
1. How has your Data Science degree shaped the way you approach mobile development problems? What drew you toward building mobile apps as you start your career?
2. During your internship at Saffron Digital Agency, how did you structure the reporting module for 24 staff members? What trade-offs did you make around data refresh and performance?
3. In your Student Result Analyzer project, how did you model data in Firebase to support reliable updates? What trade-offs did you consider when structuring reads, writes, and access rules?
4. When building the E-Voting System with React Native and Dart, how did you manage UI state across report and chart views? What trade-offs came up between shared cross-platform code and platform behavior?
5. In your Library Management System, how did you organize Jetpack Compose UI state across multi-step order flows? Why did you choose that approach over alternatives?
6. Tell me about a time you integrated third-party services into an existing codebase during your internship. How did you handle unexpected errors or API constraints without disrupting active workflows?
7. Tell me about a time a Git merge conflict or branch issue slowed down your project work. How did you resolve it and keep your team aligned?
8. Looking ahead to your first full-time role after your internship, what kind of team environment helps you do your best work? How do you see yourself contributing in your first few months?

### technical · en · domains: Mobile Development
1. Coming from a Data Science degree with eighteen months of mobile experience, what drew you to mobile development? How do you see your background shaping the way you build apps?
2. When you built the reporting module used by twenty-four staff members at Saffron Digital Agency, how did you balance data freshness against app performance? Why did you choose that approach?
3. While integrating third-party services at Saffron Digital Agency, what reliability or error-handling issues did you have to watch out for? How would you isolate a failure when an external service misbehaves?
4. In your Library Management System built with Jetpack Compose, how did you structure UI state so updates stayed predictable? What trade-offs came up with that state pattern?
5. On Student Result Analyzer, how did you structure Firebase data and access rules to keep user records accurate and protected? What trade-offs did you weigh in that design?
6. When building E-Voting System with React Native, how did you handle complex report and chart views across screen sizes? Why did you pick that layout and state approach?
7. Working with Git on projects like E-Voting System, how do you structure branches and merges to avoid broken builds? What do you do when a merge conflict gets tricky?
8. When translating Figma designs into working screens, how do you handle spacing or interaction details that are ambiguous? Looking ahead, what kind of mobile engineering problems do you want to tackle next?

### behavioural · ur · domains: Mobile Development
1. آپ کی Data Science کی ڈگری اور Saffron Digital Agency میں Mobile Developer Intern کے تجربے نے آپ کے کیریئر کے رخ کو کیسے شکل دی ہے؟ آپ کسی نئی entry-level ٹیم میں کس طرح کی قدر شامل کرنے کی توقع رکھتے ہیں؟
2. Library Management System پر کام کرتے ہوئے جب team members کی ترجیحات یا کام کے طریقے مختلف ہوں تو آپ ہم آہنگی کیسے قائم کرتے ہیں؟ کوئی ایسی صورتحال بتائیں جہاں آپ نے مشترکہ ہدف کے لیے اپنا اپروچ بدلا ہو؟
3. Saffron Digital Agency میں 24 internal staff کے لیے reporting module بناتے وقت اگر کسی فیچر یا deadline پر دباؤ آیا ہو تو آپ نے اسے کیسے سنبھالا؟ اس میں آپ کے فیصلوں نے نتیجے پر کیا اثر ڈالا؟
4. E-Voting System مکمل کرنے کے بعد آپ نے ٹیم ورک یا پراجیکٹ پلاننگ کے حوالے سے کیا سبق سیکھا؟ آگے بڑھتے ہوئے آپ اپنی اس صلاحیت کو مزید کیسے بہتر بنانا چاہتے ہیں؟

### mixed · en · domains: Mobile Development, Databases
1. Walk me through how your Computer Engineering degree and early mobile engineering internships shaped your interest in building mobile products.
2. In your Real-Time Chat Application, how did you manage UI state and avoid unnecessary recompositions in Jetpack Compose?
3. At Vertex IT Services, you reduced Firestore query times by eighteen percent. What schema design choices or indexing strategies made the biggest difference?
4. Having built features in both React Native and native iOS, how do you decide which approach fits a mobile product best?
5. When building mobile apps that need reliable offline support, how do you structure local storage with SQLite alongside a cloud backend?
6. Tell me about a time at Kodex Consulting when close teamwork helped you deliver a challenging feature or hit a tight deadline.
7. At Nexora Technologies, you integrated third-party services into an existing iOS codebase. Describe an unexpected obstacle you hit and how you resolved it.
8. As you look toward your next mobile engineering role, what kind of technical challenges or product environment are you hoping to grow into?

### technical · en · domains: Mobile Development, Databases
1. As a recent Computer Engineering graduate with experience across both native and cross-platform mobile tools, what drew you toward mobile development as your primary career path?
2. When building your Real-Time Chat Application with Jetpack Compose, how did you manage UI state so that real-time updates didn't cause unnecessary recompositions?
3. At Vertex IT Services, you reduced average Firestore query time by 18%. What specific schema design choices or indexing strategies helped you achieve that improvement?
4. Having worked with both native iOS and React Native at Kodex Consulting, how do you decide which approach is better suited for a feature like an internal reporting module?
5. When designing a mobile app that needs to work reliably offline before syncing to the cloud, how would you structure your local SQLite tables to handle data conflicts?
6. You improved page load times by 39% while working with Dart at Nexora Technologies. What bottlenecks did you identify in the UI or data layer, and how did you resolve them?
7. In your Hospital Management Portal, you used Firestore to let users track daily progress. How did you structure your listeners and queries to keep data fresh without driving up read costs?
8. To wrap up our technical discussion, when you integrated third-party services into an existing iOS codebase at Nexora Technologies, what steps did you take to keep the app stable and maintainable?

### behavioural · ur · domains: Mobile Development, Databases
1. کمپیوٹر انجینئرنگ کی ڈگری مکمل کرنے کے بعد آپ نے Junior Mobile Engineer کے طور پر کام جاری رکھنے کا انتخاب کیوں کیا؟ اپنے تجربے سے بتائیں کہ اس فیلڈ میں کیا چیز آپ کو سب سے زیادہ دلچسپ لگتی ہے۔
2. Nexora Technologies میں کئی نئے features بناتے ہوئے اپنی team کے ساتھ کام کرتے وقت آپ نے ہم آہنگی کیسے برقرار رکھی؟ کوئی ایک چیلنج بتائیں جس پر آپ نے مل کر قابو پایا۔
3. Kodex Consulting میں React Native کے ساتھ reporting module بناتے وقت جب requirements یا وقت کا دباؤ بڑھا تو آپ نے کام کو کیسے منظم کیا؟ اس تجربے سے آپ نے کیا سبق سیکھا؟
4. Hospital Management Portal جیسے project مکمل کرنے کے بعد آپ عام طور پر اپنی کارکردگی کا جائزہ کیسے لیتے ہیں؟ اپنی کسی ایسی غلطی یا کمی کا ذکر کریں جسے آپ نے اگلے کام میں بہتر بنایا۔

