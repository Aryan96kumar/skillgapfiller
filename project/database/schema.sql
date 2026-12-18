-- ============================================================
-- AI-Based Career Skill Gap Filler - SQLite schema + sample data
-- Run:  python database/init_db.py
-- ============================================================
PRAGMA foreign_keys = OFF;

DROP TABLE IF EXISTS mock_interview_turns;
DROP TABLE IF EXISTS mock_interviews;
DROP TABLE IF EXISTS learning_progress;
DROP TABLE IF EXISTS roadmap_tasks;
DROP TABLE IF EXISTS learning_roadmaps;
DROP TABLE IF EXISTS ai_recommendations;
DROP TABLE IF EXISTS learning_resources;
DROP TABLE IF EXISTS assessment_answers;
DROP TABLE IF EXISTS assessment_attempts;
DROP TABLE IF EXISTS assessment_options;
DROP TABLE IF EXISTS assessment_questions;
DROP TABLE IF EXISTS user_skills;
DROP TABLE IF EXISTS career_skills;
DROP TABLE IF EXISTS skills;
DROP TABLE IF EXISTS student_profiles;
DROP TABLE IF EXISTS users;
DROP TABLE IF EXISTS careers;

PRAGMA foreign_keys = ON;

-- 3. careers (created before users because users.selected_career_id references it)
CREATE TABLE careers (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title VARCHAR(100) NOT NULL UNIQUE,
  description VARCHAR(500) NOT NULL,
  overview TEXT NOT NULL,
  icon VARCHAR(40) NOT NULL DEFAULT 'bi-briefcase',
  is_active INTEGER NOT NULL DEFAULT 1,
  created_at TIMESTAMP NOT NULL DEFAULT (datetime('now','localtime'))
);

-- 1. users
CREATE TABLE users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  full_name VARCHAR(100) NOT NULL,
  email VARCHAR(150) NOT NULL UNIQUE,
  password_hash VARCHAR(255) NOT NULL,
  role TEXT NOT NULL DEFAULT 'student' CHECK (role IN ('student','admin')),
  is_active INTEGER NOT NULL DEFAULT 1,
  selected_career_id INTEGER NULL,
  created_at TIMESTAMP NOT NULL DEFAULT (datetime('now','localtime')),
  last_login TIMESTAMP NULL,
  CONSTRAINT fk_users_career FOREIGN KEY (selected_career_id) REFERENCES careers(id) ON DELETE SET NULL
);

-- 2. student_profiles
CREATE TABLE student_profiles (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL UNIQUE,
  education VARCHAR(100) NULL,
  college_name VARCHAR(150) NULL,
  course VARCHAR(100) NULL,
  graduation_year INTEGER NULL,
  experience_level TEXT NOT NULL DEFAULT 'Beginner' CHECK (experience_level IN ('Beginner','Intermediate','Advanced')),
  technical_interests VARCHAR(500) NULL,
  profile_image VARCHAR(255) NULL,
  updated_at TIMESTAMP NOT NULL DEFAULT (datetime('now','localtime')),
  CONSTRAINT fk_profile_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

-- 4. skills
CREATE TABLE skills (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name VARCHAR(100) NOT NULL UNIQUE,
  category VARCHAR(60) NOT NULL,
  description VARCHAR(300) NULL,
  created_at TIMESTAMP NOT NULL DEFAULT (datetime('now','localtime'))
);

-- 5. career_skills (required level 1-5 and importance 1-5 per career)
CREATE TABLE career_skills (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  career_id INTEGER NOT NULL,
  skill_id INTEGER NOT NULL,
  required_level INTEGER NOT NULL,
  importance INTEGER NOT NULL DEFAULT 3,
  UNIQUE (career_id, skill_id),
  CONSTRAINT chk_cs_level CHECK (required_level BETWEEN 1 AND 5),
  CONSTRAINT chk_cs_importance CHECK (importance BETWEEN 1 AND 5),
  CONSTRAINT fk_cs_career FOREIGN KEY (career_id) REFERENCES careers(id) ON DELETE CASCADE,
  CONSTRAINT fk_cs_skill FOREIGN KEY (skill_id) REFERENCES skills(id) ON DELETE CASCADE
);

-- 6. user_skills (a row exists ONLY once the skill has been assessed)
CREATE TABLE user_skills (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL,
  skill_id INTEGER NOT NULL,
  level INTEGER NOT NULL,
  self_level INTEGER NULL,
  quiz_level INTEGER NULL,
  interview_level INTEGER NULL,
  assessed_at TIMESTAMP NOT NULL DEFAULT (datetime('now','localtime')),
  UNIQUE (user_id, skill_id),
  CONSTRAINT chk_us_level CHECK (level BETWEEN 1 AND 5),
  CONSTRAINT fk_us_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
  CONSTRAINT fk_us_skill FOREIGN KEY (skill_id) REFERENCES skills(id) ON DELETE CASCADE
);

-- 7. assessment_questions
CREATE TABLE assessment_questions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  skill_id INTEGER NOT NULL,
  question_text VARCHAR(500) NOT NULL,
  difficulty TEXT NOT NULL DEFAULT 'medium' CHECK (difficulty IN ('easy','medium','hard')),
  explanation VARCHAR(500) NULL,
  is_active INTEGER NOT NULL DEFAULT 1,
  created_at TIMESTAMP NOT NULL DEFAULT (datetime('now','localtime')),
  CONSTRAINT fk_q_skill FOREIGN KEY (skill_id) REFERENCES skills(id) ON DELETE CASCADE
);

-- 8. assessment_options
CREATE TABLE assessment_options (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  question_id INTEGER NOT NULL,
  option_text VARCHAR(300) NOT NULL,
  is_correct INTEGER NOT NULL DEFAULT 0,
  CONSTRAINT fk_o_question FOREIGN KEY (question_id) REFERENCES assessment_questions(id) ON DELETE CASCADE
);

-- 9. assessment_attempts
CREATE TABLE assessment_attempts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL,
  career_id INTEGER NULL,
  total_questions INTEGER NOT NULL DEFAULT 0,
  correct_answers INTEGER NOT NULL DEFAULT 0,
  score_percent REAL NOT NULL DEFAULT 0,
  mode TEXT NOT NULL DEFAULT 'standard' CHECK (mode IN ('standard','adaptive')),
  created_at TIMESTAMP NOT NULL DEFAULT (datetime('now','localtime')),
  CONSTRAINT fk_att_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
  CONSTRAINT fk_att_career FOREIGN KEY (career_id) REFERENCES careers(id) ON DELETE SET NULL
);
CREATE INDEX idx_attempt_user ON assessment_attempts (user_id, created_at);

-- 10. assessment_answers
CREATE TABLE assessment_answers (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  attempt_id INTEGER NOT NULL,
  question_id INTEGER NOT NULL,
  option_id INTEGER NULL,
  is_correct INTEGER NOT NULL DEFAULT 0,
  UNIQUE (attempt_id, question_id),
  CONSTRAINT fk_ans_attempt FOREIGN KEY (attempt_id) REFERENCES assessment_attempts(id) ON DELETE CASCADE,
  CONSTRAINT fk_ans_question FOREIGN KEY (question_id) REFERENCES assessment_questions(id) ON DELETE CASCADE,
  CONSTRAINT fk_ans_option FOREIGN KEY (option_id) REFERENCES assessment_options(id) ON DELETE SET NULL
);

-- 11. learning_resources (only is_verified = 1 rows are shown to students)
CREATE TABLE learning_resources (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title VARCHAR(200) NOT NULL,
  url VARCHAR(500) NOT NULL UNIQUE,
  resource_type TEXT NOT NULL CHECK (resource_type IN ('youtube','course','documentation','practice','challenge')),
  category VARCHAR(60) NOT NULL,
  skill_id INTEGER NULL,
  description VARCHAR(300) NULL,
  is_verified INTEGER NOT NULL DEFAULT 0,
  created_at TIMESTAMP NOT NULL DEFAULT (datetime('now','localtime')),
  CONSTRAINT fk_res_skill FOREIGN KEY (skill_id) REFERENCES skills(id) ON DELETE SET NULL
);

-- 12. ai_recommendations
CREATE TABLE ai_recommendations (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL,
  career_id INTEGER NULL,
  source TEXT NOT NULL CHECK (source IN ('ai','fallback')),
  summary VARCHAR(1000) NULL,
  payload TEXT NOT NULL,
  note VARCHAR(300) NULL,
  created_at TIMESTAMP NOT NULL DEFAULT (datetime('now','localtime')),
  CONSTRAINT fk_rec_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
  CONSTRAINT fk_rec_career FOREIGN KEY (career_id) REFERENCES careers(id) ON DELETE SET NULL
);
CREATE INDEX idx_rec_user ON ai_recommendations (user_id, created_at);

-- 13. learning_roadmaps
CREATE TABLE learning_roadmaps (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL,
  career_id INTEGER NULL,
  recommendation_id INTEGER NULL,
  title VARCHAR(200) NOT NULL,
  total_weeks INTEGER NOT NULL DEFAULT 1,
  status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','archived')),
  created_at TIMESTAMP NOT NULL DEFAULT (datetime('now','localtime')),
  CONSTRAINT fk_rm_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
  CONSTRAINT fk_rm_career FOREIGN KEY (career_id) REFERENCES careers(id) ON DELETE SET NULL,
  CONSTRAINT fk_rm_rec FOREIGN KEY (recommendation_id) REFERENCES ai_recommendations(id) ON DELETE SET NULL
);
CREATE INDEX idx_rm_user ON learning_roadmaps (user_id, status);

-- 14. roadmap_tasks
CREATE TABLE roadmap_tasks (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  roadmap_id INTEGER NOT NULL,
  week_number INTEGER NOT NULL,
  week_title VARCHAR(200) NULL,
  objective VARCHAR(500) NULL,
  skill_id INTEGER NULL,
  title VARCHAR(200) NOT NULL,
  description VARCHAR(700) NULL,
  topics VARCHAR(500) NULL,
  resource_id INTEGER NULL,
  estimated_hours REAL NOT NULL DEFAULT 2,
  is_completed INTEGER NOT NULL DEFAULT 0,
  completed_at TIMESTAMP NULL,
  sort_order INTEGER NOT NULL DEFAULT 0,
  CONSTRAINT fk_task_roadmap FOREIGN KEY (roadmap_id) REFERENCES learning_roadmaps(id) ON DELETE CASCADE,
  CONSTRAINT fk_task_skill FOREIGN KEY (skill_id) REFERENCES skills(id) ON DELETE SET NULL,
  CONSTRAINT fk_task_resource FOREIGN KEY (resource_id) REFERENCES learning_resources(id) ON DELETE SET NULL
);
CREATE INDEX idx_task_roadmap ON roadmap_tasks (roadmap_id, week_number);

-- 15. learning_progress (activity log: assessments, completed tasks, etc.)
CREATE TABLE learning_progress (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL,
  event_type TEXT NOT NULL CHECK (event_type IN ('assessment','task_completed','task_reopened','roadmap_generated','recommendation','career_selected','profile_updated','mock_interview')),
  skill_id INTEGER NULL,
  level_snapshot INTEGER NULL,
  task_id INTEGER NULL,
  description VARCHAR(300) NOT NULL,
  created_at TIMESTAMP NOT NULL DEFAULT (datetime('now','localtime')),
  CONSTRAINT fk_lp_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
  CONSTRAINT fk_lp_skill FOREIGN KEY (skill_id) REFERENCES skills(id) ON DELETE SET NULL
);
CREATE INDEX idx_lp_user ON learning_progress (user_id, created_at);

-- 16. mock_interviews (AI / rubric-evaluated skill verification sessions)
CREATE TABLE mock_interviews (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL,
  career_id INTEGER NULL,
  skill_id INTEGER NOT NULL,
  source TEXT NOT NULL DEFAULT 'fallback' CHECK (source IN ('ai','fallback')),
  status TEXT NOT NULL DEFAULT 'in_progress' CHECK (status IN ('in_progress','completed')),
  total_questions INTEGER NOT NULL DEFAULT 3,
  avg_score REAL NULL,
  awarded_level INTEGER NULL,
  overall_summary VARCHAR(800) NULL,
  created_at TIMESTAMP NOT NULL DEFAULT (datetime('now','localtime')),
  completed_at TIMESTAMP NULL,
  CONSTRAINT fk_mi_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
  CONSTRAINT fk_mi_career FOREIGN KEY (career_id) REFERENCES careers(id) ON DELETE SET NULL,
  CONSTRAINT fk_mi_skill FOREIGN KEY (skill_id) REFERENCES skills(id) ON DELETE CASCADE
);
CREATE INDEX idx_mi_user ON mock_interviews (user_id, created_at);

-- 17. mock_interview_turns (question + answer + evaluation per turn)
CREATE TABLE mock_interview_turns (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  interview_id INTEGER NOT NULL,
  turn_number INTEGER NOT NULL,
  difficulty TEXT NOT NULL DEFAULT 'medium' CHECK (difficulty IN ('easy','medium','hard')),
  question_text VARCHAR(700) NOT NULL,
  expected_concepts VARCHAR(500) NULL,
  user_answer TEXT NULL,
  score INTEGER NULL,
  feedback VARCHAR(800) NULL,
  strengths VARCHAR(400) NULL,
  missing_points VARCHAR(400) NULL,
  answered_at TIMESTAMP NULL,
  CONSTRAINT fk_mit_interview FOREIGN KEY (interview_id) REFERENCES mock_interviews(id) ON DELETE CASCADE
);
CREATE INDEX idx_mit_interview ON mock_interview_turns (interview_id, turn_number);

-- ============================================================
-- SAMPLE DATA
-- (An admin account is created automatically on first app start from ADMIN_EMAIL / ADMIN_PASSWORD in .env)
-- ============================================================

INSERT INTO careers (id, title, description, overview, icon) VALUES
(1, 'Web Developer', 'Build responsive, interactive websites and web applications.', 'Web developers design and build the pages people see in the browser and the logic behind them. You will work with HTML, CSS and JavaScript, use frameworks like React, connect to APIs and databases, and care about performance, accessibility and security. Typical roles: Front-end, Back-end or Full-stack Developer.', 'bi-globe2'),
(2, 'Python Developer', 'Write clean back-end code, APIs and automation with Python.', 'Python developers build server-side applications, REST APIs, automation scripts and data-driven services. Strong fundamentals, object-oriented design, a web framework such as Flask or Django, databases and automated testing are the core of the role.', 'bi-braces'),
(3, 'Data Analyst', 'Turn raw data into insights, dashboards and decisions.', 'Data analysts collect, clean and analyse data to answer business questions. You will use Excel, SQL, Python (Pandas) and BI tools such as Power BI, apply statistics, and communicate findings through clear visualisations.', 'bi-bar-chart-line'),
(4, 'Software Developer', 'Design, build and test reliable software systems.', 'Software developers solve problems with code. The role needs strong data structures and algorithms, object-oriented design, version control, testing and an understanding of how systems scale. Typical employers range from startups to large product companies.', 'bi-cpu'),
(5, 'UI/UX Designer', 'Design intuitive, accessible and beautiful digital products.', 'UI/UX designers research users, map flows, create wireframes and prototypes, and build visual interfaces. You will use tools like Figma, apply typography and colour theory, maintain design systems and validate designs with usability testing.', 'bi-palette');

INSERT INTO skills (id, name, category, description) VALUES
(1, 'HTML', 'Web Development', 'Semantic markup, forms and document structure.'),
(2, 'CSS', 'Web Development', 'Styling, layout with Flexbox and Grid, animations.'),
(3, 'JavaScript', 'Web Development', 'Core language, DOM, async programming.'),
(4, 'Responsive Design', 'Web Development', 'Mobile-first layouts and media queries.'),
(5, 'React', 'Web Development', 'Component-based UI development with React.'),
(6, 'Web Security', 'Web Development', 'Common web vulnerabilities and secure coding.'),
(7, 'Git & GitHub', 'Tools', 'Version control, branching and collaboration.'),
(8, 'REST APIs', 'Backend', 'Designing and consuming HTTP APIs.'),
(9, 'SQL', 'Databases', 'Querying and designing relational databases.'),
(10, 'Python Basics', 'Python', 'Syntax, data types, functions and control flow.'),
(11, 'OOP', 'Programming', 'Classes, inheritance, encapsulation and polymorphism.'),
(12, 'Flask', 'Python', 'Building web apps and APIs with Flask.'),
(13, 'Unit Testing', 'Quality', 'Writing automated tests.'),
(14, 'Excel', 'Data Analysis', 'Formulas, lookups and pivot tables.'),
(15, 'Pandas & NumPy', 'Data Analysis', 'Data manipulation with Python libraries.'),
(16, 'Statistics', 'Data Analysis', 'Descriptive and inferential statistics.'),
(17, 'Data Visualization', 'Data Analysis', 'Choosing and building effective charts.'),
(18, 'Data Cleaning', 'Data Analysis', 'Handling missing, duplicate and inconsistent data.'),
(19, 'Power BI', 'Data Analysis', 'Dashboards, DAX and Power Query.'),
(20, 'Data Structures & Algorithms', 'Programming', 'Core structures, complexity and problem solving.'),
(21, 'System Design', 'Programming', 'Scalable architecture fundamentals.'),
(22, 'Figma', 'Design', 'Interface design and prototyping in Figma.'),
(23, 'Wireframing', 'Design', 'Low-fidelity layouts and prototypes.'),
(24, 'User Research', 'Design', 'Interviews, personas and research synthesis.'),
(25, 'Typography & Color', 'Design', 'Type hierarchy, colour theory and contrast.'),
(26, 'Design Systems', 'Design', 'Reusable components, tokens and guidelines.'),
(27, 'Usability Testing', 'Design', 'Planning and running usability tests.'),
(28, 'Accessibility', 'Design', 'Inclusive design and WCAG basics.');

INSERT INTO career_skills (career_id, skill_id, required_level, importance) VALUES
(1, 1, 4, 5),
(1, 2, 4, 5),
(1, 3, 4, 5),
(1, 4, 4, 4),
(1, 5, 3, 4),
(1, 7, 3, 4),
(1, 8, 3, 4),
(1, 9, 2, 3),
(1, 6, 2, 3),
(1, 28, 2, 2),
(2, 10, 4, 5),
(2, 11, 4, 4),
(2, 12, 3, 4),
(2, 8, 3, 4),
(2, 9, 3, 4),
(2, 7, 3, 4),
(2, 13, 3, 3),
(2, 20, 3, 3),
(2, 6, 2, 2),
(3, 14, 4, 4),
(3, 9, 4, 5),
(3, 10, 3, 4),
(3, 15, 4, 5),
(3, 16, 3, 5),
(3, 17, 4, 5),
(3, 18, 4, 4),
(3, 19, 3, 3),
(4, 20, 4, 5),
(4, 11, 4, 5),
(4, 10, 3, 3),
(4, 7, 4, 4),
(4, 9, 3, 3),
(4, 13, 3, 4),
(4, 21, 3, 4),
(4, 8, 3, 3),
(5, 22, 4, 5),
(5, 23, 4, 5),
(5, 24, 4, 4),
(5, 25, 4, 4),
(5, 26, 3, 3),
(5, 27, 3, 4),
(5, 28, 3, 3),
(5, 1, 2, 2),
(5, 2, 2, 2);

INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (1, 1, 'Which HTML element is the most appropriate for a page''s main navigation links?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (1, '<nav>', 1), (1, '<links>', 0), (1, '<aside>', 0), (1, '<navigate>', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (2, 1, 'Which attribute provides alternative text for an image?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (2, 'alt', 1), (2, 'caption', 0), (2, 'label', 0), (2, 'name', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (3, 2, 'Which property adds space OUTSIDE an element''s border?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (3, 'margin', 1), (3, 'padding', 0), (3, 'spacing', 0), (3, 'border-gap', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (4, 2, 'Which declaration turns an element into a flex container?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (4, 'display: flex;', 1), (4, 'flex: container;', 0), (4, 'position: flex;', 0), (4, 'flex-direction: container;', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (5, 3, 'What does typeof null return in JavaScript?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (5, '"object"', 1), (5, '"null"', 0), (5, '"undefined"', 0), (5, '"number"', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (6, 3, 'Which array method adds an element to the END of an array?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (6, 'push()', 1), (6, 'pop()', 0), (6, 'shift()', 0), (6, 'unshift()', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (7, 4, 'Which meta tag is essential for responsive pages on mobile devices?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (7, '<meta name="viewport" content="width=device-width, initial-scale=1">', 1), (7, '<meta name="responsive" content="true">', 0), (7, '<meta charset="mobile">', 0), (7, '<meta name="device" content="auto">', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (8, 4, 'Which CSS feature applies styles only at certain screen widths?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (8, 'Media queries', 1), (8, 'Pseudo-classes', 0), (8, 'Keyframes', 0), (8, 'CSS variables', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (9, 5, 'Which hook is used to keep local state inside a function component?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (9, 'useState', 1), (9, 'useFetch', 0), (9, 'useRender', 0), (9, 'useProps', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (10, 5, 'In React, what are props?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (10, 'Inputs passed from a parent component to a child component', 1), (10, 'Internal mutable state of a component', 0), (10, 'Lifecycle methods', 0), (10, 'CSS properties', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (11, 6, 'Which attack injects malicious scripts into pages that other users view?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (11, 'Cross-Site Scripting (XSS)', 1), (11, 'SQL injection', 0), (11, 'DNS spoofing', 0), (11, 'Brute force', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (12, 6, 'What is the recommended way to store user passwords?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (12, 'As salted hashes using a slow algorithm such as bcrypt, Argon2 or PBKDF2', 1), (12, 'In plain text', 0), (12, 'Base64 encoded', 0), (12, 'Encrypted with a key stored in the front-end code', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (13, 7, 'Which command records staged changes as a new commit?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (13, 'git commit', 1), (13, 'git push', 0), (13, 'git add', 0), (13, 'git stash', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (14, 7, 'Which command creates a new branch and switches to it?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (14, 'git checkout -b feature', 1), (14, 'git branch -d feature', 0), (14, 'git merge feature', 0), (14, 'git clone feature', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (15, 8, 'Which HTTP method is normally used to create a new resource?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (15, 'POST', 1), (15, 'GET', 0), (15, 'DELETE', 0), (15, 'HEAD', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (16, 8, 'What does HTTP status code 404 mean?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (16, 'The requested resource was not found', 1), (16, 'Internal server error', 0), (16, 'Unauthorized', 0), (16, 'Resource created', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (17, 9, 'Which clause filters groups AFTER aggregation?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (17, 'HAVING', 1), (17, 'WHERE', 0), (17, 'ORDER BY', 0), (17, 'LIMIT', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (18, 9, 'Which join returns only rows that have matches in both tables?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (18, 'INNER JOIN', 1), (18, 'LEFT JOIN', 0), (18, 'FULL OUTER JOIN', 0), (18, 'CROSS JOIN', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (19, 10, 'Which of these Python data types is mutable?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (19, 'list', 1), (19, 'tuple', 0), (19, 'str', 0), (19, 'int', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (20, 10, 'What does len({1, 2, 2, 3}) return?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (20, '3', 1), (20, '4', 0), (20, '2', 0), (20, 'It raises an error', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (21, 11, 'What is encapsulation?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (21, 'Bundling data with the methods that operate on it and restricting direct access to internal state', 1), (21, 'A child class reusing a parent class', 0), (21, 'Different classes sharing a method name with different behaviour', 0), (21, 'Converting an object into a string', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (22, 11, 'What lets a subclass provide its own version of a method defined in its parent class?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (22, 'Method overriding', 1), (22, 'Encapsulation', 0), (22, 'Serialization', 0), (22, 'Garbage collection', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (23, 12, 'Which decorator maps a URL to a view function in Flask?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (23, '@app.route', 1), (23, '@app.url', 0), (23, '@app.view', 0), (23, '@app.get_page', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (24, 12, 'Which Flask function renders a Jinja2 template?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (24, 'render_template()', 1), (24, 'render_page()', 0), (24, 'send_template()', 0), (24, 'jinja_run()', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (25, 13, 'What is the purpose of a unit test?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (25, 'To verify that a small piece of code works correctly in isolation', 1), (25, 'To test the whole system with real users', 0), (25, 'To measure network speed', 0), (25, 'To check the visual design', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (26, 13, 'Which module in Python''s standard library is used for writing tests?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (26, 'unittest', 1), (26, 'testkit', 0), (26, 'checkit', 0), (26, 'assertlib', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (27, 14, 'Which function looks up a value in the first column of a range and returns a value from another column?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (27, 'VLOOKUP', 1), (27, 'SUMIF', 0), (27, 'CONCAT', 0), (27, 'COUNTA', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (28, 14, 'Which Excel feature summarises large datasets interactively?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (28, 'PivotTable', 1), (28, 'Goal Seek', 0), (28, 'Data Validation', 0), (28, 'Freeze Panes', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (29, 15, 'Which pandas method shows the first rows of a DataFrame?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (29, 'head()', 1), (29, 'top()', 0), (29, 'start()', 0), (29, 'peek()', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (30, 15, 'What is the main pandas structure for two-dimensional tabular data?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (30, 'DataFrame', 1), (30, 'ndarray', 0), (30, 'Tensor', 0), (30, 'Matrix', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (31, 16, 'What is the median of a dataset?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (31, 'The middle value when the data is sorted', 1), (31, 'The arithmetic average', 0), (31, 'The most frequent value', 0), (31, 'The difference between max and min', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (32, 16, 'A p-value below 0.05 is conventionally interpreted as:');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (32, 'Statistically significant at the 5% level, so the null hypothesis is rejected', 1), (32, 'Proof that the null hypothesis is true', 0), (32, 'A very large effect size', 0), (32, 'A biased sample', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (33, 17, 'Which chart is best for showing a trend over time?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (33, 'Line chart', 1), (33, 'Pie chart', 0), (33, 'Donut chart', 0), (33, 'Word cloud', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (34, 17, 'Which chart shows the relationship between two numeric variables?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (34, 'Scatter plot', 1), (34, 'Pie chart', 0), (34, 'Histogram', 0), (34, 'Stacked bar chart', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (35, 18, 'What is imputation?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (35, 'Filling in missing values with estimated values', 1), (35, 'Removing duplicate rows', 0), (35, 'Changing text to lower case', 0), (35, 'Splitting a dataset into train and test sets', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (36, 18, 'Which of these may indicate an outlier?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (36, 'A value far outside the typical range of the other values', 1), (36, 'A column with a missing header', 0), (36, 'Two identical rows', 0), (36, 'A date written in ISO format', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (37, 19, 'Which language is used to write calculated measures in Power BI?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (37, 'DAX', 1), (37, 'VBA', 0), (37, 'XQuery', 0), (37, 'LaTeX', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (38, 19, 'Which Power BI component is used to clean and transform data before loading it?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (38, 'Power Query', 1), (38, 'Power Apps', 0), (38, 'Power Automate', 0), (38, 'Power Virtual Agents', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (39, 20, 'What is the time complexity of binary search on a sorted array?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (39, 'O(log n)', 1), (39, 'O(n)', 0), (39, 'O(n log n)', 0), (39, 'O(1)', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (40, 20, 'Which data structure follows Last-In-First-Out (LIFO)?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (40, 'Stack', 1), (40, 'Queue', 0), (40, 'Heap', 0), (40, 'Graph', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (41, 21, 'What is the main purpose of a load balancer?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (41, 'To distribute incoming traffic across multiple servers', 1), (41, 'To store database backups', 0), (41, 'To compile source code', 0), (41, 'To encrypt the database', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (42, 21, 'Caching primarily improves:');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (42, 'Read latency by keeping frequently used data in fast storage', 1), (42, 'Data durability', 0), (42, 'Database schema design', 0), (42, 'Write consistency', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (43, 22, 'Which Figma feature lets you create reusable UI elements with variants?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (43, 'Components', 1), (43, 'Frames', 0), (43, 'Comments', 0), (43, 'Slices', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (44, 22, 'Which Figma feature makes layouts resize automatically with their content?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (44, 'Auto Layout', 1), (44, 'Boolean operations', 0), (44, 'Masks', 0), (44, 'Slices', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (45, 23, 'A low-fidelity wireframe focuses mainly on:');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (45, 'Layout and structure rather than visual styling', 1), (45, 'Final colours and imagery', 0), (45, 'Production code', 0), (45, 'Brand voice', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (46, 23, 'What is a prototype?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (46, 'An interactive simulation of a product''s screens and flows', 1), (46, 'The final production code', 0), (46, 'A marketing plan', 0), (46, 'A style guide', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (47, 24, 'Which method collects qualitative insights through one-on-one conversations?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (47, 'User interviews', 1), (47, 'A/B testing', 0), (47, 'Heatmap analysis', 0), (47, 'Web analytics', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (48, 24, 'What is a user persona?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (48, 'A fictional but research-based profile of a typical user', 1), (48, 'A real customer''s account', 0), (48, 'An actor in a video', 0), (48, 'A competitor analysis', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (49, 25, 'What is the WCAG AA minimum contrast ratio for normal-size text?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (49, '4.5:1', 1), (49, '3:1', 0), (49, '7:1', 0), (49, '2:1', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (50, 25, 'What is typographic hierarchy used for?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (50, 'Guiding the reader''s attention using size, weight and spacing', 1), (50, 'Reducing file size', 0), (50, 'Choosing a colour palette', 0), (50, 'Aligning images', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (51, 26, 'What is a design system?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (51, 'A collection of reusable components, standards and guidelines', 1), (51, 'A single page mockup', 0), (51, 'A marketing plan', 0), (51, 'A database schema', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (52, 26, 'What are design tokens?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (52, 'Named values such as colours, spacing and type sizes that store design decisions', 1), (52, 'Authentication tokens', 0), (52, 'Digital currency', 0), (52, 'Screens in a prototype', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (53, 27, 'In a think-aloud test, participants:');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (53, 'Verbalise their thoughts while performing tasks', 1), (53, 'Fill in a survey afterwards only', 0), (53, 'Stay silent throughout', 0), (53, 'Are never recorded', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (54, 27, 'Roughly how many participants are often cited as enough to uncover most usability problems in one round?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (54, 'About 5', 1), (54, 'About 100', 0), (54, 'Exactly 1', 0), (54, 'About 1000', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (55, 28, 'Which attribute gives an accessible name to an element that has no visible text?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (55, 'aria-label', 1), (55, 'data-label', 0), (55, 'alt-text', 0), (55, 'title-hidden', 0);
INSERT INTO assessment_questions (id, skill_id, question_text) VALUES (56, 28, 'What does WCAG stand for?');
INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (56, 'Web Content Accessibility Guidelines', 1), (56, 'Web Compliance and Accessibility Grid', 0), (56, 'Website Contrast and Audio Guide', 0), (56, 'World Content Access Group', 0);

UPDATE assessment_questions SET difficulty = CASE WHEN id % 2 = 1 THEN 'easy' ELSE 'medium' END;
UPDATE assessment_questions SET explanation = '<nav> semantically marks the primary navigation block for browsers and screen readers.' WHERE id = 1;
UPDATE assessment_questions SET explanation = 'The alt attribute provides fallback text when an image fails to load and is read aloud by screen readers.' WHERE id = 2;
UPDATE assessment_questions SET explanation = 'Margin creates outer spacing outside the border, whereas padding adds space inside the border.' WHERE id = 3;
UPDATE assessment_questions SET explanation = 'Setting display: flex on a parent element turns it into a flex container for its direct children.' WHERE id = 4;
UPDATE assessment_questions SET explanation = 'In JavaScript, typeof null returns "object" due to a long-standing historical quirk in the language.' WHERE id = 5;
UPDATE assessment_questions SET explanation = 'push() appends to the end of an array; unshift() prepends to the start, while pop()/shift() remove items.' WHERE id = 6;
UPDATE assessment_questions SET explanation = 'The viewport meta tag tells mobile browsers to match the layout width to the device width at 1x scale.' WHERE id = 7;
UPDATE assessment_questions SET explanation = 'CSS media queries (@media) conditionally apply layout rules based on viewport width, orientation, or features.' WHERE id = 8;
UPDATE assessment_questions SET explanation = 'useState returns a stateful value and a setter function to manage local state in function components.' WHERE id = 9;
UPDATE assessment_questions SET explanation = 'Props (properties) are read-only inputs passed downward from a parent component to a child component.' WHERE id = 10;
UPDATE assessment_questions SET explanation = 'XSS happens when untrusted input is rendered unescaped in the browser and executes as JavaScript.' WHERE id = 11;
UPDATE assessment_questions SET explanation = 'Slow salted password hashes (bcrypt, Argon2, PBKDF2) resist brute-force and rainbow-table attacks.' WHERE id = 12;
UPDATE assessment_questions SET explanation = 'git commit records the currently staged snapshot in the repository history.' WHERE id = 13;
UPDATE assessment_questions SET explanation = 'git checkout -b <name> (or git switch -c <name>) creates a new branch and switches HEAD to it.' WHERE id = 14;
UPDATE assessment_questions SET explanation = 'POST submits data to create a new resource; GET reads, DELETE removes, and HEAD fetches headers only.' WHERE id = 15;
UPDATE assessment_questions SET explanation = 'HTTP 404 Not Found means the server could not locate a resource matching the requested URL.' WHERE id = 16;
UPDATE assessment_questions SET explanation = 'WHERE filters individual rows before grouping, whereas HAVING filters grouped results after GROUP BY.' WHERE id = 17;
UPDATE assessment_questions SET explanation = 'INNER JOIN keeps only rows where the join condition matches in both tables.' WHERE id = 18;
UPDATE assessment_questions SET explanation = 'Python lists can be modified in place (mutable), while tuple, str, and int are immutable.' WHERE id = 19;
UPDATE assessment_questions SET explanation = 'A set automatically deduplicates elements, so {1, 2, 2, 3} contains three unique items: 1, 2, and 3.' WHERE id = 20;
UPDATE assessment_questions SET explanation = 'Encapsulation groups data and behavior together while hiding internal state behind a controlled interface.' WHERE id = 21;
UPDATE assessment_questions SET explanation = 'Method overriding lets a subclass redefine a method inherited from its parent class.' WHERE id = 22;
UPDATE assessment_questions SET explanation = '@app.route (or @bp.route) binds a URL rule to a Python view function in Flask.' WHERE id = 23;
UPDATE assessment_questions SET explanation = 'render_template() loads a Jinja2 HTML template, injects context variables, and returns HTML.' WHERE id = 24;
UPDATE assessment_questions SET explanation = 'Unit tests verify a small unit (function or class) in isolation so bugs are caught early and quickly.' WHERE id = 25;
UPDATE assessment_questions SET explanation = 'unittest is built into Python''s standard library; pytest is a popular third-party alternative.' WHERE id = 26;
UPDATE assessment_questions SET explanation = 'VLOOKUP searches the leftmost column of a table and returns a matching value from a specified column.' WHERE id = 27;
UPDATE assessment_questions SET explanation = 'PivotTables let analysts slice, group, and aggregate large spreadsheets dynamically without manual formulas.' WHERE id = 28;
UPDATE assessment_questions SET explanation = 'df.head(n) previews the first n rows (5 by default) of a pandas DataFrame.' WHERE id = 29;
UPDATE assessment_questions SET explanation = 'A DataFrame is pandas'' 2D labeled tabular structure with rows and columns.' WHERE id = 30;
UPDATE assessment_questions SET explanation = 'The median is the middle value of a sorted dataset and is much less sensitive to outliers than the mean.' WHERE id = 31;
UPDATE assessment_questions SET explanation = 'A p-value under 0.05 indicates the observed result is unlikely under the null hypothesis at alpha = 0.05.' WHERE id = 32;
UPDATE assessment_questions SET explanation = 'Line charts clearly depict continuous changes and trends across ordered time intervals.' WHERE id = 33;
UPDATE assessment_questions SET explanation = 'Scatter plots map two numeric variables onto X and Y axes to reveal correlations or clusters.' WHERE id = 34;
UPDATE assessment_questions SET explanation = 'Imputation replaces missing values with estimates (such as mean, median, or model predictions).' WHERE id = 35;
UPDATE assessment_questions SET explanation = 'Outliers are extreme data points that fall far outside the main distribution of values.' WHERE id = 36;
UPDATE assessment_questions SET explanation = 'DAX (Data Analysis Expressions) is used for calculated columns and dynamic measures in Power BI.' WHERE id = 37;
UPDATE assessment_questions SET explanation = 'Power Query handles ETL (cleaning, shaping, and transforming) before data enters the Power BI model.' WHERE id = 38;
UPDATE assessment_questions SET explanation = 'Binary search halves the remaining sorted search space on every comparison, yielding O(log n) time.' WHERE id = 39;
UPDATE assessment_questions SET explanation = 'A stack pops the most recently pushed element first (Last-In, First-Out).' WHERE id = 40;
UPDATE assessment_questions SET explanation = 'A load balancer distributes client requests across healthy backend servers to improve capacity and uptime.' WHERE id = 41;
UPDATE assessment_questions SET explanation = 'Caching stores hot data in fast memory (e.g., Redis) to reduce database load and read latency.' WHERE id = 42;
UPDATE assessment_questions SET explanation = 'Figma Components and Variants allow teams to reuse consistent UI elements across screens.' WHERE id = 43;
UPDATE assessment_questions SET explanation = 'Auto Layout dynamically adjusts spacing, alignment, and frame sizes as text or child elements change.' WHERE id = 44;
UPDATE assessment_questions SET explanation = 'Low-fidelity wireframes validate information hierarchy and layout before investing in visual polish.' WHERE id = 45;
UPDATE assessment_questions SET explanation = 'A prototype simulates interactive screen transitions and user flows for testing prior to coding.' WHERE id = 46;
UPDATE assessment_questions SET explanation = 'User interviews gather rich qualitative context about goals, pain points, and mental models.' WHERE id = 47;
UPDATE assessment_questions SET explanation = 'Personas synthesize user research into representative archetypes to keep design decisions user-centered.' WHERE id = 48;
UPDATE assessment_questions SET explanation = 'WCAG 2.1 Level AA requires at least a 4.5:1 contrast ratio for normal text (3:1 for large text).' WHERE id = 49;
UPDATE assessment_questions SET explanation = 'Typographic hierarchy uses scale, weight, and spacing so users can scan headings and body text effortlessly.' WHERE id = 50;
UPDATE assessment_questions SET explanation = 'A design system unifies reusable UI components, tokens, and usage guidelines across products.' WHERE id = 51;
UPDATE assessment_questions SET explanation = 'Design tokens store platform-agnostic design values (colors, spacing, fonts) as named variables.' WHERE id = 52;
UPDATE assessment_questions SET explanation = 'Think-aloud testing asks participants to narrate what they expect and notice while completing tasks.' WHERE id = 53;
UPDATE assessment_questions SET explanation = 'Jakob Nielsen''s research showed ~5 users uncover roughly 85% of major usability issues per testing round.' WHERE id = 54;
UPDATE assessment_questions SET explanation = 'aria-label provides an accessible label to assistive tech for icon-only buttons or unlabeled controls.' WHERE id = 55;
UPDATE assessment_questions SET explanation = 'WCAG stands for Web Content Accessibility Guidelines, published by the W3C.' WHERE id = 56;

INSERT INTO assessment_questions (id, skill_id, question_text, difficulty, explanation) VALUES
(57, 1, 'Why should a single HTML page normally have only one <main> landmark element?', 'hard', 'Screen readers use <main> to jump directly to the primary content; multiple visible <main> landmarks confuse assistive navigation.'),
(58, 2, 'Which CSS Grid function lets columns wrap automatically while keeping each column at least 240px wide?', 'hard', 'repeat(auto-fit, minmax(240px, 1fr)) creates a responsive grid without explicit media queries.'),
(59, 3, 'In the JavaScript event loop, which queue runs BEFORE the next macrotask (like setTimeout)?', 'hard', 'Microtasks (Promise .then callbacks) are drained completely after the current call stack before the next macrotask runs.'),
(60, 4, 'Why are rem units often preferred over px for responsive typography?', 'hard', 'rem scales relative to the root html font size, respecting user browser zoom and accessibility text-size preferences.'),
(61, 5, 'Why should you avoid using array index as a React list key when items can be reordered or deleted?', 'hard', 'Index keys cause React to reuse component state and DOM nodes with the wrong item when list order changes.'),
(62, 6, 'How does SameSite=Lax on a session cookie help mitigate Cross-Site Request Forgery (CSRF)?', 'hard', 'SameSite=Lax withholds cookies on cross-site POST requests while allowing top-level GET navigations.'),
(63, 7, 'What is the main difference between git merge and git rebase on a feature branch?', 'hard', 'Merge preserves branching history with a merge commit; rebase replays your commits onto the target branch for a linear history.'),
(64, 8, 'Which HTTP status code is most appropriate when a client submits valid JSON that fails business validation?', 'hard', '422 Unprocessable Entity (or 400 Bad Request) signals semantic/validation errors rather than auth (401/403) or server failure (500).'),
(65, 9, 'When does a composite index on (user_id, created_at) speed up a query filtering ONLY on created_at?', 'hard', 'Standard B-tree composite indexes follow the leftmost prefix rule, so filtering solely on the second column usually cannot use the index efficiently.'),
(66, 10, 'Why is using a mutable default argument like def add(x, items=[]): dangerous in Python?', 'hard', 'Default argument objects are evaluated once at function definition time, so the same list is shared across all calls.'),
(67, 11, 'What does the Liskov Substitution Principle (L in SOLID) require?', 'hard', 'Subclasses must be substitutable for their base class without breaking correctness or expectations of callers.'),
(68, 12, 'Why should Flask use the application factory pattern (create_app()) in larger apps?', 'hard', 'create_app() enables creating isolated app instances with different configs for development, testing, and production.'),
(69, 13, 'When writing unit tests, what is the purpose of mocking an external API client?', 'hard', 'Mocking isolates the unit under test from slow, flaky, or paid external network calls so tests stay deterministic and fast.'),
(70, 14, 'Why is INDEX/MATCH or XLOOKUP often preferred over VLOOKUP in complex Excel workbooks?', 'hard', 'XLOOKUP and INDEX/MATCH can look up leftwards and do not break when columns are inserted or reordered.'),
(71, 15, 'In pandas, why does df[df["a"] > 0]["b"] = 1 trigger a SettingWithCopyWarning?', 'hard', 'Chained indexing may operate on a temporary copy rather than the original DataFrame; use df.loc[df["a"] > 0, "b"] = 1 instead.'),
(72, 16, 'When analyzing heavily right-skewed income data, which pair best summarizes center and spread?', 'hard', 'Median and Interquartile Range (IQR) are robust against extreme high values that inflate mean and standard deviation.'),
(73, 17, 'Why are pie charts generally discouraged when comparing more than 4–5 categories with close values?', 'hard', 'Human perception judges angles and areas poorly compared to aligned bar lengths, making small differences hard to read.'),
(74, 18, 'Why should imputation parameters (like mean or median) be fitted ONLY on training data rather than the full dataset?', 'hard', 'Fitting on the full dataset leaks test-set distribution statistics into training (data leakage) and inflates validation scores.'),
(75, 19, 'In Power BI DAX, what is the primary difference between a calculated column and a measure?', 'hard', 'Calculated columns are computed row-by-row at refresh time and stored in memory, whereas measures are evaluated dynamically at query time under filter context.'),
(76, 20, 'What is the amortized time complexity of looking up a key in a hash table, and what causes worst-case O(n)?', 'hard', 'Average lookup is O(1); excessive hash collisions degrade lookup to O(n).'),
(77, 21, 'Why do distributed systems use an idempotency key for payment or order-creation APIs?', 'hard', 'Idempotency keys let servers safely deduplicate retried requests caused by network timeouts without charging or creating twice.'),
(78, 22, 'In Figma, why should you bind colors and spacing to Variables instead of hardcoding hex values?', 'hard', 'Variables allow instant theme switching (e.g., light/dark mode) and keep design tokens synced with engineering.'),
(79, 23, 'Why is defining clear user flows before drawing high-fidelity screens critical?', 'hard', 'User flows uncover missing edge cases, error states, and navigation dead ends early when changes are cheap.'),
(80, 24, 'Why is asking "Would you use this feature?" a weak user-research interview question?', 'hard', 'Hypothetical future questions produce polite speculation; asking about past actual behavior reveals real habits and pain points.'),
(81, 25, 'Why should error states never rely on red color alone without an icon or descriptive text?', 'hard', 'Color-blind users and screen-reader users need redundant visual and textual cues to perceive errors accurately.'),
(82, 26, 'What happens if a design system ships components without clear accessibility or usage documentation?', 'hard', 'Teams misuse components inconsistently or rebuild custom variants, breaking both consistency and accessibility.'),
(83, 27, 'In usability testing, why must the facilitator avoid leading questions like "Was that button easy to find?"', 'hard', 'Leading questions bias participants toward pleasing the facilitator instead of exposing real confusion.'),
(84, 28, 'Why does keyboard-focus visibility (:focus-visible) matter for WCAG compliance?', 'hard', 'Keyboard-only and switch-device users rely on a clear visible focus indicator to know which interactive element is currently selected.');

INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES
(57, 'Screen readers use a single <main> landmark to jump straight to primary content', 1), (57, 'HTML fails to render if two <main> tags exist', 0), (57, 'CSS Flexbox only works inside one <main> tag', 0), (57, 'Browsers block JavaScript outside <main>', 0),
(58, 'repeat(auto-fit, minmax(240px, 1fr))', 1), (58, 'repeat(auto, fixed(240px))', 0), (58, 'grid-wrap: 240px', 0), (58, 'flex-basis: grid(240px)', 0),
(59, 'Microtask queue (Promise callbacks)', 1), (59, 'Animation frame queue only', 0), (59, 'I/O polling queue', 0), (59, 'Web Worker message queue', 0),
(60, 'rem scales with the root font size and respects user browser accessibility settings', 1), (60, 'rem loads faster than px', 0), (60, 'rem automatically converts fonts to bold on mobile', 0), (60, 'px is deprecated in CSS3', 0),
(61, 'Component state and DOM nodes can bind to the wrong items when the list changes', 1), (61, 'React refuses to compile index keys', 0), (61, 'Array indexes cannot be numbers in JSX', 0), (61, 'It disables CSS styling on child elements', 0),
(62, 'Browsers withhold the cookie on cross-site POST form submissions', 1), (62, 'It encrypts the HTML body', 0), (62, 'It blocks all JavaScript from reading cookies', 0), (62, 'It disables CORS headers', 0),
(63, 'Merge keeps branch history with a merge commit; rebase replays commits into a linear history', 1), (63, 'Rebase deletes remote branches automatically', 0), (63, 'Merge overwrites uncommitted local files', 0), (63, 'There is no difference in commit history', 0),
(64, '422 Unprocessable Entity (or 400 Bad Request)', 1), (64, '401 Unauthorized', 0), (64, '502 Bad Gateway', 0), (64, '304 Not Modified', 0),
(65, 'Normally it cannot be used efficiently because B-tree indexes follow the leftmost prefix rule', 1), (65, 'It always scans twice as fast as a single-column index', 0), (65, 'MySQL automatically converts it to a hash index', 0), (65, 'It works only when using SELECT *', 0),
(66, 'The mutable list is created once at definition time and shared across every call', 1), (66, 'Python raises a SyntaxError at runtime', 0), (66, 'It clears the list before each call', 0), (66, 'It converts the list into a tuple', 0),
(67, 'Subtypes must be substitutable for their base types without breaking expected behavior', 1), (67, 'Every class must have at most one method', 0), (67, 'Functions must never accept interfaces', 0), (67, 'Classes cannot use inheritance', 0),
(68, 'It lets you build isolated app instances with different configs for testing and deployment', 1), (68, 'It removes the need for Jinja2 templates', 0), (68, 'It automatically creates MySQL tables', 0), (68, 'It bypasses WSGI in production', 0),
(69, 'To keep tests fast, offline, and deterministic by avoiding real network calls', 1), (69, 'To skip writing assertions in tests', 0), (69, 'To deploy the app without credentials', 0), (69, 'To measure external server bandwidth', 0),
(70, 'They handle leftward lookups and do not break when columns are inserted', 1), (70, 'VLOOKUP cannot work with numbers', 0), (70, 'XLOOKUP automatically sends data to SQL', 0), (70, 'INDEX/MATCH only works on unsorted text', 0),
(71, 'Chained indexing may modify a temporary copy instead of the original DataFrame; use .loc', 1), (71, 'pandas forbids filtering columns with > 0', 0), (71, 'Integer 1 cannot be assigned to DataFrames', 0), (71, 'DataFrames are strictly immutable', 0),
(72, 'Median and Interquartile Range (IQR)', 1), (72, 'Mean and range', 0), (72, 'Mode and sum', 0), (72, 'Variance and z-score', 0),
(73, 'Humans judge angles and areas less accurately than aligned bar lengths', 1), (73, 'Pie charts cannot display percentages', 0), (73, 'Chart libraries block more than 4 slices', 0), (73, 'Pie charts only support time-series data', 0),
(74, 'To prevent test-set data leakage from artificially inflating evaluation metrics', 1), (74, 'Because test sets cannot contain numbers', 0), (74, 'To reduce CSV file size on disk', 0), (74, 'Because pandas dropna() only runs on training data', 0),
(75, 'Calculated columns evaluate row-by-row at refresh; measures evaluate dynamically under filter context', 1), (75, 'Measures cannot use SUM or COUNT', 0), (75, 'Calculated columns can only return text', 0), (75, 'Measures are stored permanently in SQL Server', 0),
(76, 'Average O(1); worst-case O(n) occurs when many keys collide into the same bucket', 1), (76, 'Average O(log n); worst-case O(1)', 0), (76, 'Average O(n); worst-case O(n^2) on empty tables', 0), (76, 'Always O(1) regardless of hash collisions', 0),
(77, 'So retried requests after network timeouts do not duplicate side effects like double charges', 1), (77, 'To compress JSON payloads', 0), (77, 'To bypass HTTPS certificates', 0), (77, 'To replace database primary keys', 0),
(78, 'Variables enable theme switching and consistent design-token handoff to code', 1), (78, 'Figma forbids hex colors in components', 0), (78, 'Variables automatically generate Flask routes', 0), (78, 'Hex colors do not export to PNG', 0),
(79, 'It reveals edge cases, error states, and navigation gaps before visual polish begins', 1), (79, 'It replaces the need for usability testing', 0), (79, 'It automatically generates database schemas', 0), (79, 'User flows are required to pick a font', 0),
(80, 'Hypothetical questions invite polite guesses instead of revealing real past behavior', 1), (80, 'Participants are not allowed to answer yes/no questions', 0), (80, 'It violates GDPR privacy rules', 0), (80, 'Feature adoption cannot be studied qualitatively', 0),
(81, 'Color-blind and screen-reader users need icons or text to perceive the error', 1), (81, 'Red does not render in dark mode', 0), (81, 'HTML forms ignore red borders', 0), (81, 'WCAG forbids using red on websites', 0),
(82, 'Teams misuse components or create one-off variants, hurting consistency and accessibility', 1), (82, 'Browsers refuse to load un-documented CSS', 0), (82, 'Figma deletes components without descriptions', 0), (82, 'Design tokens stop compiling', 0),
(83, 'Leading questions bias participants and hide genuine usability friction', 1), (83, 'Participants forget how to use a mouse', 0), (83, 'It makes sessions run too fast', 0), (83, 'Think-aloud tests forbid talking', 0),
(84, 'Keyboard and assistive-tech users need a clear outline to see which control has focus', 1), (84, 'It improves JPEG image compression', 0), (84, 'Mouse users cannot click buttons without focus rings', 0), (84, 'Browsers block form submission without :focus-visible', 0);

INSERT INTO learning_resources (title, url, resource_type, category, skill_id, description, is_verified) VALUES
('MDN: HTML', 'https://developer.mozilla.org/en-US/docs/Web/HTML', 'documentation', 'Web Development', 1, 'Official-quality reference and guides for HTML.', 1),
('freeCodeCamp: Learn to Code', 'https://www.freecodecamp.org/learn', 'course', 'Web Development', 1, 'Free interactive curriculum covering HTML, CSS and JavaScript.', 1),
('MDN: CSS', 'https://developer.mozilla.org/en-US/docs/Web/CSS', 'documentation', 'Web Development', 2, 'Complete CSS reference and tutorials.', 1),
('Flexbox Froggy', 'https://flexboxfroggy.com/', 'practice', 'Web Development', 2, 'Game that teaches CSS Flexbox.', 1),
('CSS Grid Garden', 'https://cssgridgarden.com/', 'practice', 'Web Development', 2, 'Game that teaches CSS Grid.', 1),
('Kevin Powell (YouTube)', 'https://www.youtube.com/@KevinPowell', 'youtube', 'Web Development', 2, 'Clear video tutorials on modern CSS and responsive design.', 1),
('MDN: JavaScript', 'https://developer.mozilla.org/en-US/docs/Web/JavaScript', 'documentation', 'Web Development', 3, 'JavaScript guide and reference.', 1),
('The Modern JavaScript Tutorial', 'https://javascript.info/', 'course', 'Web Development', 3, 'In-depth free JavaScript course from basics to advanced.', 1),
('freeCodeCamp (YouTube)', 'https://www.youtube.com/@freecodecamp', 'youtube', 'Web Development', 3, 'Long-form video courses on web development and programming.', 1),
('Exercism: JavaScript Track', 'https://exercism.org/tracks/javascript', 'challenge', 'Web Development', 3, 'Practice exercises with mentoring.', 1),
('web.dev: Learn Responsive Design', 'https://web.dev/learn/design/', 'documentation', 'Web Development', 4, 'Google''s free course on responsive design.', 1),
('React: Learn', 'https://react.dev/learn', 'documentation', 'Web Development', 5, 'The official React tutorial and guide.', 1),
('OWASP Top Ten', 'https://owasp.org/www-project-top-ten/', 'documentation', 'Security', 6, 'The most critical web application security risks.', 1),
('PortSwigger Web Security Academy', 'https://portswigger.net/web-security', 'course', 'Security', 6, 'Free interactive web security training with labs.', 1),
('Pro Git Book', 'https://git-scm.com/book/en/v2', 'documentation', 'Tools', 7, 'The official free book about Git.', 1),
('Learn Git Branching', 'https://learngitbranching.js.org/', 'practice', 'Tools', 7, 'Visual, interactive Git practice.', 1),
('GitHub Skills', 'https://skills.github.com/', 'course', 'Tools', 7, 'Short hands-on courses from GitHub.', 1),
('MDN: HTTP', 'https://developer.mozilla.org/en-US/docs/Web/HTTP', 'documentation', 'Backend', 8, 'HTTP methods, status codes and headers explained.', 1),
('Postman Learning Center', 'https://learning.postman.com/', 'documentation', 'Backend', 8, 'Learn to design, test and document APIs.', 1),
('SQLBolt', 'https://sqlbolt.com/', 'practice', 'Databases', 9, 'Interactive SQL lessons and exercises.', 1),
('W3Schools: SQL Tutorial', 'https://www.w3schools.com/sql/', 'course', 'Databases', 9, 'Beginner-friendly SQL tutorial with examples.', 1),
('MySQL Reference Manual', 'https://dev.mysql.com/doc/refman/8.0/en/', 'documentation', 'Databases', 9, 'Official MySQL documentation.', 1),
('HackerRank: SQL', 'https://www.hackerrank.com/domains/sql', 'challenge', 'Databases', 9, 'SQL coding challenges from easy to hard.', 1),
('The Python Tutorial', 'https://docs.python.org/3/tutorial/', 'documentation', 'Python', 10, 'Official Python tutorial.', 1),
('Corey Schafer (YouTube)', 'https://www.youtube.com/@coreyms', 'youtube', 'Python', 10, 'Well-explained Python, Flask and Django tutorials.', 1),
('Automate the Boring Stuff with Python', 'https://automatetheboringstuff.com/', 'course', 'Python', 10, 'Free book for beginners with practical projects.', 1),
('HackerRank: Python', 'https://www.hackerrank.com/domains/python', 'challenge', 'Python', 10, 'Python practice problems.', 1),
('Exercism: Python Track', 'https://exercism.org/tracks/python', 'challenge', 'Python', 10, 'Exercises with community mentoring.', 1),
('Real Python: OOP in Python', 'https://realpython.com/python3-object-oriented-programming/', 'documentation', 'Programming', 11, 'Guide to classes and objects in Python.', 1),
('Flask Documentation', 'https://flask.palletsprojects.com/', 'documentation', 'Python', 12, 'The official Flask documentation.', 1),
('The Flask Mega-Tutorial', 'https://blog.miguelgrinberg.com/post/the-flask-mega-tutorial-part-i-hello-world', 'course', 'Python', 12, 'Step-by-step tutorial building a full Flask application.', 1),
('unittest Documentation', 'https://docs.python.org/3/library/unittest.html', 'documentation', 'Quality', 13, 'Python''s built-in testing framework.', 1),
('pytest Documentation', 'https://docs.pytest.org/', 'documentation', 'Quality', 13, 'Popular Python testing framework.', 1),
('Microsoft Excel Help', 'https://support.microsoft.com/excel', 'documentation', 'Data Analysis', 14, 'Official Excel help and training.', 1),
('ExcelIsFun (YouTube)', 'https://www.youtube.com/@excelisfun', 'youtube', 'Data Analysis', 14, 'Large library of Excel video tutorials.', 1),
('pandas: 10 Minutes to pandas', 'https://pandas.pydata.org/docs/user_guide/10min.html', 'documentation', 'Data Analysis', 15, 'Quick introduction to pandas.', 1),
('NumPy Quickstart', 'https://numpy.org/doc/stable/user/quickstart.html', 'documentation', 'Data Analysis', 15, 'Official NumPy quickstart.', 1),
('Kaggle Learn: Pandas', 'https://www.kaggle.com/learn/pandas', 'course', 'Data Analysis', 15, 'Free short course with exercises.', 1),
('Kaggle Learn: Data Cleaning', 'https://www.kaggle.com/learn/data-cleaning', 'course', 'Data Analysis', 18, 'Handling missing values, scaling and parsing.', 1),
('Kaggle Learn: Data Visualization', 'https://www.kaggle.com/learn/data-visualization', 'course', 'Data Analysis', 17, 'Make charts with Python.', 1),
('Khan Academy: Statistics and Probability', 'https://www.khanacademy.org/math/statistics-probability', 'course', 'Data Analysis', 16, 'Free statistics lessons.', 1),
('StatQuest (YouTube)', 'https://www.youtube.com/@statquest', 'youtube', 'Data Analysis', 16, 'Statistics and machine learning explained simply.', 1),
('Microsoft Learn: Power BI', 'https://learn.microsoft.com/en-us/power-bi/', 'documentation', 'Data Analysis', 19, 'Official Power BI documentation and training.', 1),
('Alex The Analyst (YouTube)', 'https://www.youtube.com/@AlexTheAnalyst', 'youtube', 'Data Analysis', 19, 'Data analyst career tutorials including SQL, Excel and Power BI.', 1),
('NeetCode', 'https://neetcode.io/', 'challenge', 'Programming', 20, 'Curated coding interview problems with video explanations.', 1),
('LeetCode', 'https://leetcode.com/', 'challenge', 'Programming', 20, 'Large collection of algorithm problems.', 1),
('CS50: Introduction to Computer Science', 'https://cs50.harvard.edu/x/', 'course', 'Programming', 20, 'Harvard''s free introductory computer science course.', 1),
('VisuAlgo', 'https://visualgo.net/', 'practice', 'Programming', 20, 'Visualisations of data structures and algorithms.', 1),
('System Design Primer', 'https://github.com/donnemartin/system-design-primer', 'documentation', 'Programming', 21, 'Open-source guide to designing large-scale systems.', 1),
('Figma Help Center', 'https://help.figma.com/', 'documentation', 'Design', 22, 'Official Figma guides.', 1),
('Figma (YouTube)', 'https://www.youtube.com/@Figma', 'youtube', 'Design', 22, 'Official tutorials from Figma.', 1),
('Nielsen Norman Group', 'https://www.nngroup.com/', 'documentation', 'Design', 23, 'Research-based UX articles and guidance.', 1),
('Interaction Design Foundation', 'https://www.interaction-design.org/', 'course', 'Design', 24, 'UX courses and encyclopedia.', 1),
('Usability.gov', 'https://www.usability.gov/', 'documentation', 'Design', 27, 'Guidelines for user research and usability testing.', 1),
('Google Fonts Knowledge', 'https://fonts.google.com/knowledge', 'documentation', 'Design', 25, 'Learn typography fundamentals.', 1),
('Coolors', 'https://coolors.co/', 'practice', 'Design', 25, 'Generate and explore colour palettes.', 1),
('Material Design 3', 'https://m3.material.io/', 'documentation', 'Design', 26, 'Google''s open design system.', 1),
('Apple Human Interface Guidelines', 'https://developer.apple.com/design/human-interface-guidelines/', 'documentation', 'Design', 26, 'Apple''s design guidance and components.', 1),
('W3C WAI: Accessibility Fundamentals', 'https://www.w3.org/WAI/fundamentals/accessibility-intro/', 'documentation', 'Design', 28, 'Introduction to web accessibility from the W3C.', 1),
('web.dev: Learn Accessibility', 'https://web.dev/learn/accessibility', 'course', 'Design', 28, 'Practical accessibility course.', 1);

-- === EXPANSION SEED (20 additional careers, 12 skills, 36 questions, resources) ===
INSERT OR IGNORE INTO skills (id, name, category, description) VALUES
(29, 'Linux & Shell Scripting', 'DevOps & Cloud', 'Command line, permissions, processes and Bash scripting.'),
(30, 'Docker & Containers', 'DevOps & Cloud', 'Container images, Dockerfiles, volumes and Compose.'),
(31, 'CI/CD Pipelines', 'DevOps & Cloud', 'Automated builds, testing and deployment workflows.'),
(32, 'Cloud Fundamentals', 'DevOps & Cloud', 'Core compute, storage, IAM and networking on AWS/Azure/GCP.'),
(33, 'Machine Learning', 'AI & Data', 'Supervised/unsupervised models, feature engineering and evaluation.'),
(34, 'Deep Learning', 'AI & Data', 'Neural networks, backpropagation, CNNs and PyTorch/TensorFlow.'),
(35, 'Natural Language Processing', 'AI & Data', 'Text tokenization, embeddings, transformers and LLM workflows.'),
(36, 'TypeScript', 'Web Development', 'Static typing, interfaces, generics and safer JavaScript.'),
(37, 'Node.js & Express', 'Backend', 'Event-driven server-side JavaScript, middleware and APIs.'),
(38, 'Mobile App Development', 'Mobile', 'Cross-platform mobile UI, navigation and state (Flutter/React Native).'),
(39, 'Network Security & Cryptography', 'Security', 'TLS, encryption, firewalls, hashing and threat modeling.'),
(40, 'Product Management & Agile', 'Product', 'Roadmapping, user stories, prioritization and sprint execution.');

INSERT OR IGNORE INTO careers (id, title, description, overview, icon) VALUES
(6, 'Full-Stack Developer', 'Build end-to-end web apps covering frontend UI, backend APIs and databases.', 'Full-stack developers bridge client-side interfaces and server-side architecture. You will build responsive React/TypeScript frontends, design REST APIs with Node.js or Python, model SQL databases and deploy secure applications.', 'bi-layers'),
(7, 'Frontend Developer', 'Craft fast, accessible and interactive browser experiences.', 'Frontend engineers turn designs into responsive, accessible web interfaces using HTML, CSS, JavaScript, TypeScript and React while optimizing performance and component architecture.', 'bi-window'),
(8, 'Backend Developer', 'Design scalable APIs, services, authentication and data pipelines.', 'Backend developers power business logic, databases, security and service integrations using Python, Node.js, SQL, REST APIs, caching and automated testing.', 'bi-server'),
(9, 'Data Scientist', 'Extract predictive insights using statistics, Python and machine learning.', 'Data scientists combine statistical rigor, data cleaning, Pandas/NumPy and machine learning models to forecast outcomes and guide product and business strategy.', 'bi-graph-up'),
(10, 'Machine Learning Engineer', 'Train, evaluate and productionize scalable machine learning models.', 'ML engineers take models from notebooks to production by building clean data pipelines, tuning algorithms, packaging services with Docker and monitoring model performance.', 'bi-cpu-fill'),
(11, 'AI / LLM Engineer', 'Build intelligent applications powered by deep learning, NLP and LLMs.', 'AI engineers apply deep learning, natural language processing, prompt engineering, evaluation harnesses and backend APIs to deliver reliable AI-powered products.', 'bi-robot'),
(12, 'DevOps Engineer', 'Automate infrastructure, CI/CD pipelines, containers and deployments.', 'DevOps engineers streamline software delivery using Linux, Git, Docker, CI/CD automation and cloud infrastructure so teams ship reliable updates rapidly.', 'bi-infinity'),
(13, 'Cloud Architect', 'Design resilient, secure and cost-effective cloud systems.', 'Cloud architects plan multi-tier cloud topologies, IAM security, networking, container orchestration and high-availability architectures across AWS, Azure or GCP.', 'bi-cloud-check'),
(14, 'Cybersecurity Analyst', 'Protect applications, networks and user data from modern threats.', 'Cybersecurity analysts audit web vulnerabilities, harden authentication, analyze network security and cryptography, and enforce secure engineering practices.', 'bi-shield-lock'),
(15, 'Mobile App Developer', 'Create smooth cross-platform mobile apps for Android and iOS.', 'Mobile developers build responsive native-feel interfaces, manage offline state, integrate REST APIs and ship tested apps with Flutter or React Native.', 'bi-phone'),
(16, 'QA / Test Automation Engineer', 'Ensure software quality with automated test suites and CI verification.', 'QA automation engineers write comprehensive unit, API and end-to-end tests, integrate quality gates into CI/CD pipelines and catch regressions early.', 'bi-bug'),
(17, 'Database Administrator (DBA)', 'Optimize relational schemas, indexing, backups and query performance.', 'DBAs safeguard data integrity and speed through normalization, query tuning, indexing strategies, access control and reliable backup/recovery workflows.', 'bi-database'),
(18, 'BI Developer', 'Build enterprise data models, DAX metrics and interactive dashboards.', 'Business Intelligence developers transform raw transactional data into star-schema data warehouses, SQL transformations and executive Power BI dashboards.', 'bi-pie-chart'),
(19, 'Product Designer', 'Own end-to-end UX research, interaction flows and visual design systems.', 'Product designers blend user research, wireframing, Figma prototyping, design systems and usability testing to solve real customer problems.', 'bi-vector-pen'),
(20, 'Technical Product Manager', 'Define product strategy, prioritize backlogs and align engineering teams.', 'Technical PMs translate user research and business goals into clear roadmaps, PRDs, API/system trade-offs and data-backed success metrics.', 'bi-kanban'),
(21, 'Site Reliability Engineer (SRE)', 'Keep production systems fast, observable, automated and highly available.', 'SREs combine Linux systems mastery, cloud architecture, containers, CI/CD and system design to eliminate toil and uphold reliability SLOs.', 'bi-activity'),
(22, 'API & Microservices Developer', 'Architect clean, versioned, secure and high-throughput service APIs.', 'API developers focus on REST contracts, idempotency, authentication, containerization, automated testing and scalable backend patterns.', 'bi-diagram-3'),
(23, 'Data Engineer', 'Build reliable ETL/ELT pipelines, data lakes and analytical warehouses.', 'Data engineers ingest, clean and transform large datasets using Python, SQL, Linux and cloud/container infrastructure for analytics and ML teams.', 'bi-hdd-network'),
(24, 'Accessibility Specialist', 'Champion inclusive digital products meeting WCAG standards.', 'Accessibility specialists audit HTML/ARIA semantics, keyboard navigation, color contrast and usability testing so every user can access the web.', 'bi-universal-access'),
(25, 'Business Analyst', 'Bridge stakeholders and engineering with SQL, Excel, stats and process clarity.', 'Business analysts gather requirements, analyze KPIs in Excel and SQL, visualize trends and partner with product teams to deliver measurable value.', 'bi-clipboard-data');

INSERT OR IGNORE INTO career_skills (career_id, skill_id, required_level, importance) VALUES
-- 6 Full-Stack Developer
(6, 1, 4, 4), (6, 2, 4, 4), (6, 3, 4, 5), (6, 5, 4, 5), (6, 36, 3, 4), (6, 37, 4, 5), (6, 8, 4, 5), (6, 9, 3, 4), (6, 7, 4, 4), (6, 6, 3, 4),
-- 7 Frontend Developer
(7, 1, 5, 5), (7, 2, 5, 5), (7, 3, 4, 5), (7, 4, 4, 5), (7, 5, 4, 5), (7, 36, 4, 4), (7, 28, 3, 4), (7, 7, 3, 3),
-- 8 Backend Developer
(8, 10, 4, 4), (8, 11, 4, 5), (8, 12, 3, 4), (8, 37, 4, 4), (8, 8, 5, 5), (8, 9, 4, 5), (8, 6, 4, 4), (8, 21, 3, 4), (8, 13, 4, 4),
-- 9 Data Scientist
(9, 10, 4, 5), (9, 15, 5, 5), (9, 16, 5, 5), (9, 18, 4, 4), (9, 17, 4, 4), (9, 33, 4, 5), (9, 9, 4, 4),
-- 10 Machine Learning Engineer
(10, 10, 5, 5), (10, 15, 4, 5), (10, 33, 5, 5), (10, 34, 4, 5), (10, 20, 4, 4), (10, 30, 4, 4), (10, 31, 3, 3), (10, 8, 3, 4),
-- 11 AI / LLM Engineer
(11, 10, 5, 5), (11, 33, 4, 4), (11, 34, 4, 4), (11, 35, 5, 5), (11, 8, 4, 5), (11, 12, 3, 4), (11, 30, 3, 3),
-- 12 DevOps Engineer
(12, 29, 5, 5), (12, 30, 5, 5), (12, 31, 5, 5), (12, 32, 4, 5), (12, 7, 4, 5), (12, 10, 3, 4), (12, 39, 3, 3),
-- 13 Cloud Architect
(13, 32, 5, 5), (13, 21, 5, 5), (13, 30, 4, 4), (13, 29, 4, 4), (13, 39, 4, 5), (13, 31, 3, 3), (13, 8, 3, 4),
-- 14 Cybersecurity Analyst
(14, 6, 5, 5), (14, 39, 5, 5), (14, 29, 4, 5), (14, 8, 3, 4), (14, 9, 3, 4), (14, 10, 3, 3), (14, 32, 3, 4),
-- 15 Mobile App Developer
(15, 38, 5, 5), (15, 3, 4, 4), (15, 36, 4, 4), (15, 8, 4, 5), (15, 7, 4, 4), (15, 13, 3, 3), (15, 22, 3, 3),
-- 16 QA / Test Automation Engineer
(16, 13, 5, 5), (16, 10, 4, 4), (16, 3, 3, 4), (16, 8, 4, 5), (16, 31, 4, 5), (16, 7, 4, 4), (16, 9, 3, 3),
-- 17 Database Administrator (DBA)
(17, 9, 5, 5), (17, 29, 4, 4), (17, 21, 4, 4), (17, 39, 3, 4), (17, 32, 3, 3), (17, 18, 3, 3),
-- 18 BI Developer
(18, 19, 5, 5), (18, 9, 5, 5), (18, 14, 4, 4), (18, 17, 4, 5), (18, 18, 4, 4), (18, 16, 3, 4),
-- 19 Product Designer
(19, 22, 5, 5), (19, 23, 5, 5), (19, 24, 4, 5), (19, 26, 4, 5), (19, 27, 4, 4), (19, 25, 4, 4), (19, 28, 4, 4), (19, 40, 3, 3),
-- 20 Technical Product Manager
(20, 40, 5, 5), (20, 24, 4, 5), (20, 23, 3, 4), (20, 16, 3, 4), (20, 9, 3, 3), (20, 8, 3, 4), (20, 21, 3, 4),
-- 21 Site Reliability Engineer (SRE)
(21, 29, 5, 5), (21, 32, 4, 5), (21, 30, 4, 5), (21, 31, 4, 4), (21, 21, 5, 5), (21, 10, 3, 4), (21, 39, 3, 4),
-- 22 API & Microservices Developer
(22, 8, 5, 5), (22, 21, 4, 5), (22, 12, 4, 4), (22, 37, 4, 4), (22, 30, 4, 4), (22, 6, 4, 4), (22, 13, 4, 4), (22, 9, 3, 4),
-- 23 Data Engineer
(23, 9, 5, 5), (23, 10, 4, 5), (23, 15, 4, 4), (23, 18, 4, 5), (23, 29, 3, 4), (23, 30, 3, 4), (23, 32, 4, 4), (23, 21, 3, 4),
-- 24 Accessibility Specialist
(24, 28, 5, 5), (24, 1, 5, 5), (24, 2, 4, 4), (24, 3, 3, 4), (24, 25, 4, 4), (24, 27, 4, 5), (24, 26, 3, 4),
-- 25 Business Analyst
(25, 14, 5, 5), (25, 9, 4, 5), (25, 17, 4, 4), (25, 16, 4, 4), (25, 19, 3, 4), (25, 40, 4, 5), (25, 24, 3, 3);

INSERT OR IGNORE INTO assessment_questions (id, skill_id, question_text, difficulty, explanation) VALUES
(85, 29, 'Which Linux command changes file permissions (read, write, execute)?', 'easy', 'chmod modifies file permission bits for owner, group, and others.'),
(86, 29, 'In a Bash script, what does "grep -rn pattern src/" do?', 'medium', 'grep -rn recursively searches src/ and prints matching lines with line numbers.'),
(87, 29, 'Why should production shell scripts start with "set -euo pipefail"?', 'hard', 'It exits immediately on command errors (-e), unset variables (-u), and failed commands inside pipes (pipefail).'),
(88, 30, 'What is the difference between a Docker image and a Docker container?', 'easy', 'An image is an immutable template; a container is a live running instance of that image.'),
(89, 30, 'Why do Dockerfiles place dependency installation (e.g. pip install) BEFORE copying application source code?', 'medium', 'Putting dependencies earlier lets Docker reuse cached dependency layers when only app source files change.'),
(90, 30, 'Why is a multi-stage Dockerfile recommended for production containers?', 'hard', 'Multi-stage builds discard compilers and build tools from the final image, shrinking size and attack surface.'),
(91, 31, 'What is the main goal of Continuous Integration (CI)?', 'easy', 'CI automatically builds and tests code on every commit/PR to catch integration bugs early.'),
(92, 31, 'Why should a CI pipeline run linting and unit tests BEFORE building and pushing a release artifact?', 'medium', 'Fail-fast ordering gives developers rapid feedback and prevents broken artifacts from reaching registries.'),
(93, 31, 'How does a blue-green deployment strategy reduce release downtime and risk?', 'hard', 'Traffic switches from the live blue environment to a verified green environment, enabling instant rollback.'),
(94, 32, 'In cloud computing, what does IaaS stand for?', 'easy', 'Infrastructure as a Service provides virtualized compute, storage, and networking over the cloud.'),
(95, 32, 'Why should cloud IAM roles follow the principle of least privilege?', 'medium', 'Limiting permissions to only required actions minimizes blast radius if credentials are compromised.'),
(96, 32, 'Why deploy a web application across multiple Availability Zones (AZs) behind a load balancer?', 'hard', 'Multi-AZ deployment isolates single data-center power/network failures so the app stays available.'),
(97, 33, 'Which type of machine learning uses labeled target outputs during training?', 'easy', 'Supervised learning trains models on input-output pairs where ground-truth labels are known.'),
(98, 33, 'When evaluating a heavily imbalanced fraud dataset (1% positive), why is accuracy misleading?', 'medium', 'Predicting all-negative achieves 99% accuracy while catching 0 fraud; precision, recall, F1, or PR-AUC are better.'),
(99, 33, 'How do L1 (Lasso) and L2 (Ridge) regularization help prevent overfitting?', 'hard', 'Both penalize large weights; L1 encourages sparsity (zeroing weak features) while L2 shrinks weights smoothly.'),
(100, 34, 'What role does an activation function (such as ReLU) play in a neural network?', 'easy', 'Non-linear activation functions allow neural networks to learn complex non-linear relationships.'),
(101, 34, 'Why are Convolutional Neural Networks (CNNs) effective for image recognition?', 'medium', 'Convolutional filters share weights across spatial locations to capture edges, textures, and shapes efficiently.'),
(102, 34, 'What problem do residual skip connections (ResNet) solve in very deep networks?', 'hard', 'Skip connections provide direct gradient paths, mitigating vanishing gradients during backpropagation.'),
(103, 35, 'What is tokenization in Natural Language Processing?', 'easy', 'Tokenization splits raw text into smaller units (words, subwords, or characters) for model input.'),
(104, 35, 'Why are dense vector embeddings preferred over bag-of-words for semantic search?', 'medium', 'Embeddings encode contextual meaning so synonyms and related phrases lie close together in vector space.'),
(105, 35, 'How does Retrieval-Augmented Generation (RAG) reduce LLM hallucinations?', 'hard', 'RAG retrieves grounded, up-to-date documents from an external store and injects them into the prompt context.'),
(106, 36, 'What is the primary benefit of TypeScript over plain JavaScript?', 'easy', 'TypeScript adds static type checking at compile time, catching type bugs before runtime.'),
(107, 36, 'What is the difference between "any" and "unknown" in TypeScript?', 'medium', '"any" disables type checking, while "unknown" forces type narrowing before using the value safely.'),
(108, 36, 'Why use TypeScript generics (e.g. function first<T>(arr: T[]): T | undefined)?', 'hard', 'Generics preserve caller type information across reusable functions and components without losing type safety.'),
(109, 37, 'In Express.js, what is middleware?', 'easy', 'Middleware functions execute during the request-response cycle and can inspect/modify req, res, or call next().'),
(110, 37, 'Why should CPU-heavy synchronous loops be avoided on the Node.js main thread?', 'medium', 'Node.js uses a single-threaded event loop; blocking CPU work stalls all concurrent I/O requests.'),
(111, 37, 'How do you handle errors cleanly in async Express route handlers?', 'hard', 'Forward rejected promises to next(err) (or use an async wrapper / Express 5) so centralized error middleware catches them.'),
(112, 38, 'Why should long scrollable lists in mobile apps use virtualized lists (e.g., FlatList / ListView.builder)?', 'easy', 'Virtualized lists render only visible items, keeping memory usage low and scrolling smooth.'),
(113, 38, 'How should sensitive auth tokens be stored on a mobile device?', 'medium', 'Store tokens in encrypted OS keystores (iOS Keychain / Android Keystore), never plain SharedPreferences/AsyncStorage.'),
(114, 38, 'Why design mobile API syncing with offline-first caching and retry queues?', 'hard', 'Mobile networks drop frequently; local caching and idempotent retries keep the UX responsive and prevent lost edits.'),
(115, 39, 'What does TLS/HTTPS guarantee between a browser and server?', 'easy', 'TLS provides encryption in transit, data integrity, and server identity verification via certificates.'),
(116, 39, 'What is the key difference between symmetric (AES) and asymmetric (RSA/ECDH) encryption?', 'medium', 'Symmetric uses one shared secret key for fast bulk encryption; asymmetric uses a public/private key pair for key exchange and signatures.'),
(117, 39, 'Why must cryptographic salts be unique per user password hash?', 'hard', 'Unique salts ensure identical passwords produce different hashes, defeating precomputed rainbow tables.'),
(118, 40, 'What is the purpose of a product backlog in Agile development?', 'easy', 'It is a prioritized list of user stories, bugs, and tasks representing upcoming work for the team.'),
(119, 40, 'How does the RICE framework prioritize product features?', 'medium', 'RICE scores initiatives using (Reach × Impact × Confidence) / Effort to compare value objectively.'),
(120, 40, 'Why define leading product metrics alongside lagging business metrics before launching a feature?', 'hard', 'Leading metrics (activation, task completion) show early user behavior signals long before lagging revenue shifts.');

INSERT OR IGNORE INTO assessment_options (question_id, option_text, is_correct) VALUES
(85, 'chmod', 1), (85, 'mkdir', 0), (85, 'grep', 0), (85, 'tar', 0),
(86, 'Recursively searches src/ for pattern and shows line numbers', 1), (86, 'Renames files matching pattern in src/', 0), (86, 'Deletes lines containing pattern', 0), (86, 'Compresses src/ into an archive', 0),
(87, 'To fail fast on command errors, undefined variables, and broken pipe stages', 1), (87, 'To run every command in the background', 0), (87, 'To grant root privileges automatically', 0), (87, 'To disable standard output logging', 0),
(88, 'An image is a read-only blueprint; a container is a running instance of it', 1), (88, 'A container is stored in git; an image cannot run code', 0), (88, 'They are identical terms for virtual machines', 0), (88, 'Images only work on Windows', 0),
(89, 'Docker can cache the dependency layer across source-code edits', 1), (89, 'Docker forbids copying code before pip', 0), (89, 'It encrypts requirements.txt automatically', 0), (89, 'It removes the need for a base image', 0),
(90, 'It keeps build tools out of the final image, reducing size and attack surface', 1), (90, 'It forces containers to run on two ports', 0), (90, 'It compiles Python into C++', 0), (90, 'It bypasses Docker Hub rate limits', 0),
(91, 'Automatically building and testing code changes on every push or PR', 1), (91, 'Replacing version control systems', 0), (91, 'Manually deploying zip files once a year', 0), (91, 'Disabling unit tests in production', 0),
(92, 'Fast checks fail early and block broken builds from reaching deployment', 1), (92, 'Linting can only run inside Kubernetes', 0), (92, 'Unit tests modify production databases', 0), (92, 'Artifacts cannot be tested after building', 0),
(93, 'Traffic shifts from live blue to tested green, allowing instant rollback', 1), (93, 'It deletes all user sessions before deploy', 0), (93, 'It compiles CSS into two colors', 0), (93, 'It turns off database backups during rollout', 0),
(94, 'Infrastructure as a Service', 1), (94, 'Internet as a Software', 0), (94, 'Internal Application Access System', 0), (94, 'Integrated Analytics and Storage', 0),
(95, 'To limit damage if a credential or role is compromised', 1), (95, 'To give every developer admin access', 0), (95, 'To bypass network firewalls', 0), (95, 'To disable audit logging', 0),
(96, 'To stay online if one data center zone suffers power or network failure', 1), (96, 'To double monthly storage fees intentionally', 0), (96, 'Because browsers block single-zone apps', 0), (96, 'To avoid using HTTPS certificates', 0),
(97, 'Supervised learning', 1), (97, 'Unsupervised clustering', 0), (97, 'Random guessing', 0), (97, 'Dimensionality reduction only', 0),
(98, 'Predicting the majority class scores 99% accuracy while missing all fraud', 1), (98, 'Accuracy cannot be computed on binary labels', 0), (98, 'Imbalanced datasets make Python crash', 0), (98, 'Precision is always equal to 1.0', 0),
(99, 'They penalize large weights; L1 drives sparsity while L2 shrinks weights smoothly', 1), (99, 'They delete all training rows automatically', 0), (99, 'They increase model variance intentionally', 0), (99, 'They convert classification into clustering', 0),
(100, 'It introduces non-linearity so the network can learn complex patterns', 1), (100, 'It stores SQL queries inside weights', 0), (100, 'It replaces the need for training data', 0), (100, 'It converts images into audio', 0),
(101, 'Shared spatial filters detect local features like edges and textures across images', 1), (101, 'CNNs ignore pixel neighborhoods completely', 0), (101, 'CNNs only accept plain text strings', 0), (101, 'CNNs require zero matrix multiplication', 0),
(102, 'Vanishing gradients in deep architectures during backpropagation', 1), (102, 'HTTP timeout errors in browsers', 0), (102, 'Missing CSV headers in pandas', 0), (102, 'Lack of RAM in SQLite', 0),
(103, 'Splitting text into words, subwords, or character units', 1), (103, 'Encrypting passwords with bcrypt', 0), (103, 'Sorting rows alphabetically in SQL', 0), (103, 'Compressing PNG images', 0),
(104, 'Embeddings capture semantic similarity so related concepts are close in vector space', 1), (104, 'Bag-of-words cannot count word frequencies', 0), (104, 'Embeddings only work for integers', 0), (104, 'Vector embeddings require no training', 0),
(105, 'It retrieves relevant grounded documents and supplies them in the prompt context', 1), (105, 'It disables the model''s tokenizer', 0), (105, 'It trains a brand-new LLM on every user click', 0), (105, 'It hides errors by returning blank responses', 0),
(106, 'Compile-time static type checking catches type bugs before runtime', 1), (106, 'TypeScript runs natively in BIOS firmware', 0), (106, 'It removes HTML from web pages', 0), (106, 'It forbids using functions', 0),
(107, '"any" disables type checks; "unknown" requires type narrowing before use', 1), (107, '"unknown" is faster at runtime than "any"', 0), (107, 'They are identical aliases', 0), (107, '"unknown" only allows numbers', 0),
(108, 'They preserve caller type information across reusable functions and classes', 1), (108, 'They convert TypeScript into Python', 0), (108, 'They disable strict mode in tsconfig', 0), (108, 'They automatically generate CSS styles', 0),
(109, 'Functions in the request-response pipeline that inspect/modify req/res or call next()', 1), (109, 'A SQL database engine', 0), (109, 'A CSS preprocessor', 0), (109, 'A browser extension', 0),
(110, 'Blocking the single-threaded event loop stalls all concurrent requests', 1), (110, 'Node.js cannot execute loops over 10 items', 0), (110, 'Synchronous loops delete session cookies', 0), (110, 'JavaScript lacks a while loop', 0),
(111, 'Pass rejected errors to next(err) so centralized error middleware handles them', 1), (111, 'Ignore all promise rejections silently', 0), (111, 'Restart the OS server on every 400 error', 0), (111, 'Return HTML inside SQL queries', 0),
(112, 'They recycle and render only visible items, saving memory and keeping scroll smooth', 1), (112, 'They download the whole internet offline', 0), (112, 'They disable touch scrolling', 0), (112, 'They convert images to SVG', 0),
(113, 'In secure OS storage (iOS Keychain / Android Keystore)', 1), (113, 'Hardcoded in public GitHub READMEs', 0), (113, 'Inside unencrypted URL query parameters', 0), (113, 'In plain text log files', 0),
(114, 'Mobile networks fluctuate; local cache + idempotent retries protect UX and data', 1), (114, 'Phones cannot make HTTP GET requests', 0), (114, 'Offline mode disables battery usage completely', 0), (114, 'It eliminates backend databases', 0),
(115, 'Encryption in transit, integrity, and server identity verification', 1), (115, 'Automatic SQL injection immunity', 0), (115, 'Unlimited server CPU speed', 0), (115, 'Free domain registration', 0),
(116, 'Symmetric uses one shared key; asymmetric uses a public/private key pair', 1), (116, 'Asymmetric is only used for PNG images', 0), (116, 'Symmetric encryption has no keys', 0), (116, 'RSA is faster than AES for 10 GB video files', 0),
(117, 'Unique salts prevent identical passwords from sharing hashes and defeat rainbow tables', 1), (117, 'Salts make hashes shorter than 4 characters', 0), (117, 'Salts allow plaintext recovery by admins', 0), (117, 'Salts replace HTTPS certificates', 0),
(118, 'A prioritized list of upcoming work items and user stories for the team', 1), (118, 'A list of deleted production databases', 0), (118, 'A compiler error log', 0), (118, 'An encrypted password vault', 0),
(119, '(Reach × Impact × Confidence) / Effort', 1), (119, 'Revenue + Bugs - Developers', 0), (119, 'Randomly picking tickets each Friday', 0), (119, 'Sorting alphabetically by title', 0),
(120, 'Leading metrics give fast behavioral feedback before lagging business KPIs move', 1), (120, 'Lagging metrics are illegal in Agile', 0), (120, 'Leading metrics eliminate user interviews', 0), (120, 'They replace unit tests in CI', 0);

INSERT OR IGNORE INTO learning_resources (title, url, resource_type, category, skill_id, description, is_verified) VALUES
('The Linux Command Line', 'https://linuxcommand.org/tlcl.php', 'documentation', 'DevOps & Cloud', 29, 'Free comprehensive guide to Linux shell and scripting.', 1),
('Missing Semester of CS (Shell & Tools)', 'https://missing.csail.mit.edu/', 'course', 'DevOps & Cloud', 29, 'MIT course on shell scripting, Git, and command-line fluency.', 1),
('Docker Official Get Started', 'https://docs.docker.com/get-started/', 'documentation', 'DevOps & Cloud', 30, 'Official interactive guide to containers, images, and Compose.', 1),
('GitHub Actions Documentation', 'https://docs.github.com/en/actions', 'documentation', 'DevOps & Cloud', 31, 'Learn CI/CD workflows, testing pipelines, and automation.', 1),
('AWS Cloud Practitioner Essentials', 'https://aws.amazon.com/training/digital/', 'course', 'DevOps & Cloud', 32, 'Core cloud concepts, IAM, compute, and storage.', 1),
('Microsoft Learn: Azure Fundamentals', 'https://learn.microsoft.com/en-us/training/paths/microsoft-azure-fundamentals-describe-cloud-concepts/', 'course', 'DevOps & Cloud', 32, 'Beginner-friendly cloud architecture and services path.', 1),
('Scikit-learn User Guide', 'https://scikit-learn.org/stable/user_guide.html', 'documentation', 'AI & Data', 33, 'Practical machine learning algorithms and model evaluation.', 1),
('Google Machine Learning Crash Course', 'https://developers.google.com/machine-learning/crash-course', 'course', 'AI & Data', 33, 'Interactive ML fundamentals with exercises.', 1),
('PyTorch Tutorials', 'https://pytorch.org/tutorials/', 'documentation', 'AI & Data', 34, 'Official hands-on deep learning tutorials.', 1),
('DeepLearning.AI Courses', 'https://www.deeplearning.ai/courses/', 'course', 'AI & Data', 34, 'Structured courses on neural networks and AI systems.', 1),
('Hugging Face NLP Course', 'https://huggingface.co/learn/nlp-course', 'course', 'AI & Data', 35, 'Free course on transformers, tokenizers, and NLP.', 1),
('TypeScript Handbook', 'https://www.typescriptlang.org/docs/handbook/intro.html', 'documentation', 'Web Development', 36, 'Official TypeScript language guide.', 1),
('Total TypeScript Beginners Tutorial', 'https://www.totaltypescript.com/tutorials/beginners-typescript', 'practice', 'Web Development', 36, 'Interactive TypeScript exercises.', 1),
('Node.js Official Guides', 'https://nodejs.org/en/learn/getting-started/introduction-to-nodejs', 'documentation', 'Backend', 37, 'Official Node.js learning guides.', 1),
('Express.js Documentation', 'https://expressjs.com/en/starter/installing.html', 'documentation', 'Backend', 37, 'Routing, middleware, and error handling in Express.', 1),
('Flutter Documentation', 'https://docs.flutter.dev/get-started/learn-more', 'documentation', 'Mobile', 38, 'Official Flutter cross-platform mobile guides.', 1),
('React Native Learn the Basics', 'https://reactnative.dev/docs/getting-started', 'documentation', 'Mobile', 38, 'Core React Native components and navigation.', 1),
('Cloudflare Learning: Cryptography & TLS', 'https://www.cloudflare.com/learning/ssl/what-is-tls/', 'documentation', 'Security', 39, 'Clear explanations of TLS, encryption, and network security.', 1),
('Atlassian Agile Coach', 'https://www.atlassian.com/agile', 'documentation', 'Product', 40, 'Practical Agile, Scrum, and backlog prioritization guides.', 1),
('Product School Resources', 'https://productschool.com/resources', 'course', 'Product', 40, 'Product strategy, metrics, and roadmapping guides.', 1);
