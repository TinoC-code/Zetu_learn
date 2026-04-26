from flask import Flask, render_template, request, jsonify, session, redirect, url_for
import csv, os, json, hashlib
from datetime import datetime

app = Flask(__name__)
app.secret_key = 'zetu_learn_zimsec_2025'

DATA_DIR = os.path.join(os.path.dirname(__file__), 'data')
USERS_FILE = os.path.join(DATA_DIR, 'users.csv')
PROGRESS_FILE = os.path.join(DATA_DIR, 'progress.csv')

def hash_pw(pw):
    return hashlib.sha256(pw.encode()).hexdigest()

def load_users():
    users = {}
    if not os.path.exists(USERS_FILE):
        return users
    with open(USERS_FILE, newline='', encoding='utf-8') as f:
        for row in csv.DictReader(f):
            users[row['username']] = row
    return users

def save_user(username, password, role='student', name=''):
    os.makedirs(DATA_DIR, exist_ok=True)
    exists = os.path.exists(USERS_FILE)
    with open(USERS_FILE, 'a', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=['username','password','role','name','created'])
        if not exists:
            w.writeheader()
        w.writerow({'username':username,'password':hash_pw(password),'role':role,'name':name,'created':datetime.now().strftime('%Y-%m-%d')})

def load_progress(username=None):
    rows = []
    if not os.path.exists(PROGRESS_FILE):
        return rows
    with open(PROGRESS_FILE, newline='', encoding='utf-8') as f:
        for row in csv.DictReader(f):
            if username is None or row['username'] == username:
                rows.append(row)
    return rows

def save_progress(username, subject, topic, paper, correct, total, weak_topics):
    os.makedirs(DATA_DIR, exist_ok=True)
    exists = os.path.exists(PROGRESS_FILE)
    with open(PROGRESS_FILE, 'a', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=['username','subject','topic','paper','correct','total','weak_topics','date'])
        if not exists:
            w.writeheader()
        w.writerow({'username':username,'subject':subject,'topic':topic,'paper':paper,'correct':correct,'total':total,'weak_topics':json.dumps(weak_topics),'date':datetime.now().strftime('%Y-%m-%d %H:%M')})

def get_user_stats(username):
    rows = load_progress(username)
    stats = {}
    for r in rows:
        s = r['subject']
        if s not in stats:
            stats[s] = {'correct':0,'total':0,'topics':{}}
        stats[s]['correct'] += int(r['correct'])
        stats[s]['total'] += int(r['total'])
        t = r['topic']
        if t not in stats[s]['topics']:
            stats[s]['topics'][t] = {'correct':0,'total':0}
        stats[s]['topics'][t]['correct'] += int(r['correct'])
        stats[s]['topics'][t]['total'] += int(r['total'])
    return stats

def get_weak_topics(username, subject):
    stats = get_user_stats(username)
    if subject not in stats:
        return []
    weak = []
    for topic, d in stats[subject]['topics'].items():
        if d['total'] > 0:
            pct = d['correct'] / d['total'] * 100
            if pct < 60:
                weak.append({'topic': topic, 'pct': round(pct)})
    return sorted(weak, key=lambda x: x['pct'])

def init_data():
    os.makedirs(DATA_DIR, exist_ok=True)
    users = load_users()
    if 'admin' not in users:
        save_user('admin', 'admin123', 'admin', 'Administrator')

init_data()

@app.route('/')
def index():
    if 'username' in session:
        return redirect(url_for('admin_dash') if session.get('role') == 'admin' else url_for('dashboard'))
    return render_template('login.html')

@app.route('/register', methods=['POST'])
def register():
    data = request.get_json()
    username = data.get('username','').strip().lower()
    password = data.get('password','')
    name = data.get('name','').strip()
    if not username or not password or not name:
        return jsonify({'ok':False,'msg':'All fields required'})
    if len(password) < 4:
        return jsonify({'ok':False,'msg':'Password must be at least 4 characters'})
    if username in load_users():
        return jsonify({'ok':False,'msg':'Username already taken'})
    save_user(username, password, 'student', name)
    return jsonify({'ok':True})

@app.route('/login', methods=['POST'])
def login():
    data = request.get_json()
    username = data.get('username','').strip().lower()
    password = data.get('password','')
    users = load_users()
    if username not in users:
        return jsonify({'ok':False,'msg':'User not found'})
    if users[username]['password'] != hash_pw(password):
        return jsonify({'ok':False,'msg':'Wrong password'})
    session['username'] = username
    session['role'] = users[username]['role']
    session['name'] = users[username]['name']
    return jsonify({'ok':True,'role':users[username]['role']})

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))

@app.route('/dashboard')
def dashboard():
    if 'username' not in session or session.get('role') == 'admin':
        return redirect(url_for('index'))
    stats = get_user_stats(session['username'])
    return render_template('dashboard.html', name=session['name'], stats=json.dumps(stats))

@app.route('/study/<subject>')
def study(subject):
    if 'username' not in session or session.get('role') == 'admin':
        return redirect(url_for('index'))
    weak = get_weak_topics(session['username'], subject)
    return render_template('study.html', subject=subject, name=session['name'], weak=json.dumps(weak))

@app.route('/admin')
def admin_dash():
    if session.get('role') != 'admin':
        return redirect(url_for('index'))
    users = load_users()
    students = [u for u in users.values() if u['role'] == 'student']
    all_stats = {s['username']: get_user_stats(s['username']) for s in students}
    return render_template('admin.html', students=students, all_stats=json.dumps(all_stats))

@app.route('/api/generate_questions', methods=['POST'])
def generate_questions():
    if 'username' not in session:
        return jsonify({'error':'Not logged in'}), 401
    data = request.get_json()
    subject   = data.get('subject','')
    topic     = data.get('topic','')
    paper     = data.get('paper','paper1')
    weak_topics = data.get('weak_topics',[])
    count     = data.get('count', 5)
    username  = session['username']
    weak_str  = ', '.join([w['topic'] for w in weak_topics[:4]]) if weak_topics else 'none identified yet'

    if paper == 'paper1':
        fmt_instructions = f"""Generate exactly {count} ZIMSEC-style Paper 1 MULTIPLE CHOICE questions.
Each question has exactly 4 options labelled A, B, C, D.
Return JSON array:
[{{"question":"...","options":["A. ...","B. ...","C. ...","D. ..."],"correct":0,"explanation":"...","topic":"..."}}]
"correct" is 0-based index. No markdown, no extra text."""
    else:
        fmt_instructions = f"""Generate exactly {count} ZIMSEC-style Paper 2 STRUCTURED questions.
Paper 2 has short-answer and extended-answer questions worth 2-8 marks each.
Include sub-parts (a), (b), (c) where appropriate. Include mark allocations.
Return JSON array:
[{{"question":"...","sub_questions":[{{"part":"(a)","question":"...","marks":2,"answer":"...","hint":"..."}}],"topic":"...","total_marks":6}}]
No markdown, no extra text."""

    subject_context = {
        'maths': """ZIMSEC Grade 7 Mathematics Paper 1 & 2 full syllabus:
NUMBER: whole numbers to 10,000,000; place value; rounding; LCM; HCF; prime factorisation; squares & square roots; cubes; number sequences; rational numbers; integers (positive & negative); order of operations (BODMAS); fractions (proper, improper, mixed numbers); operations with fractions; decimals (4 dp); percentages; percentage increase/decrease; ratio & proportion; direct & inverse proportion; simple interest; profit & loss; foreign exchange.
MEASURES: length (mm,cm,m,km); mass (mg,g,kg,t); capacity (ml,cl,dl,l); time (12hr/24hr clock, timetables); temperature (°C); perimeter of regular & irregular shapes; circumference of circle (C=πd); area (rectangle, triangle, parallelogram, trapezium, circle A=πr²); surface area of cuboid; volume of cuboid & cylinder (V=πr²h); speed, distance, time (SDT triangle).
SHAPE & SPACE: types of angles (acute, obtuse, reflex, right); angles on a line, at a point, in a triangle, in a quadrilateral; properties of triangles (equilateral, isosceles, scalene, right-angled); properties of quadrilaterals (square, rectangle, parallelogram, rhombus, trapezium, kite); circles (radius, diameter, chord, arc, sector, tangent); 3D shapes (cube, cuboid, cylinder, cone, sphere, pyramid); nets of 3D shapes; symmetry (line and rotational); transformations (reflection, rotation, translation, enlargement); bearings; scale drawing; construction (bisectors, perpendiculars); Pythagoras theorem (basic).
ALGEBRA: algebraic notation; simplifying expressions; expanding brackets; factorising; substitution; solving linear equations (one & two steps); forming equations from word problems; inequalities; sequences (nth term); coordinates (all 4 quadrants); straight line graphs (y=mx+c, gradient, intercept); distance-time graphs; travel graphs.
DATA HANDLING: collecting data; tally charts; frequency tables; pictograms; bar charts (simple & compound); pie charts (calculating angles); line graphs; mean, median, mode, range; probability (0 to 1 scale, simple events, combined events).""",

        'english': """ZIMSEC Grade 7 English Language Paper 1 & 2 full syllabus:
PAPER 1 READING COMPREHENSION: factual questions; vocabulary in context; inference; author's purpose; tone and mood; summary skills (identifying main ideas); figurative language (simile, metaphor, personification, alliteration, onomatopoeia, hyperbole); reading strategies.
PAPER 2 WRITING: continuous writing (narrative, descriptive, argumentative, expository essays 300-400 words); functional writing (formal letters — complaint/application/request; informal letters; reports; speeches; notices; invitations; diary entries; minutes of meetings; CVs); summary writing (reduce passage to specified words).
GRAMMAR: all parts of speech (noun, pronoun, verb, adjective, adverb, preposition, conjunction, interjection); noun types (proper, common, collective, abstract, countable, uncountable); pronoun types (personal, possessive, reflexive, relative, interrogative); verb types (action, linking, auxiliary/modal); tenses (simple present/past/future; present/past continuous; present/past perfect); active and passive voice; direct and indirect (reported) speech; subject-verb agreement; articles (a, an, the); degrees of comparison (positive, comparative, superlative); punctuation (full stop, comma, colon, semi-colon, apostrophe, inverted commas, exclamation mark, question mark, hyphen, brackets); sentence types (simple, compound, complex); clauses and phrases; conditional sentences (if clauses); relative clauses; question tags.
VOCABULARY: synonyms; antonyms; homophones; homonyms; prefixes and suffixes; word formation; idiomatic expressions; proverbs; spelling rules.""",

        'shona': """ZIMSEC Grade 7 ChiShona Paper 1 & 2 full syllabus:
TSUMO (PROVERBS): Chara chimwe hachitswanyi inda (teamwork); Muromo haupi uri (actions speak louder); Ukama igasva hunozadziswa nokudya (relationships need nurturing); Kuramba wakadya nyama yedzimba hairevi usimbe (pride not poverty); Chero wakura sei musha haugari usina munhu (community always exists); Tsoka haitsike pasi imwe (cooperation); Chakafukidza dzimba matenga (family secrets stay home); Kugara nhaka huona dzevamwe (learning from others); Nhamo yemumwe hairambirwi sadza (do not rejoice in others' suffering); Kugarisana ndiko kuzivana (living together brings understanding).
MADIMIKIRA/ZVIRAHWE (RIDDLES): traditional riddles and their answers; riddles about nature, animals, household items; structure of riddles (opener: "Ndepfiyo ye...?"); cultural significance.
NYAUDZOSINGWI (TONGUE TWISTERS): Shumba shanu dzakashanya musango shanu; Mbeva mbiri dzakabata mbichana mbiri; cultural and linguistic functions; improving pronunciation.
NGANO (FOLKTALES): Tsuro naShumba; Tsuro naGudo; Mwana washe muranda kumwe; Gasura naNyangara; Hare and Baboon tales; Hurongwa hwengano (structure: kutanga, pakati, kupera); Zvidzidzo (moral lessons); Vamiriri (characters and their traits).
NHETEMBO (POETRY): Nhetembo dzeChiShona traditional and modern; zvifananidzo (imagery); maitiro enhetembo (verse structure); kuburikidza nemashoko (expressing through words); Chenjerai Hove, Solomon Mutswairo (Feso) literary references.
GRAMMAR YECHISHONA: Mabatiro emashoko — Zita (noun classes: mu-/va-, mu-/mi-, i-/dzi-, ri-/ma-, chi-/zvi-, u-/n-, ku-); Chiito (verb tenses: present achiita, simple past akaita, remote past akamboita, future achaita, negative haana); Mufananidzo wezita (adjectives agreeing with noun class); Adverb (mazwi anoreba); Mhedziso (sentences: simple, compound, complex in Shona); Direct/indirect speech in Shona; Tsamba (letter writing: formal — Dear Sir; informal — Mhoro); Rondedzero (narrative writing); Dudziro (comprehension and interpretation); Nhau (news writing); Ndima (paragraph structure).
KUTAURA NOKUNZWISISA: oral skills; listening comprehension; formal and informal speech registers; debate and discussion; storytelling techniques.""",

        'agst': """ZIMSEC Grade 7 Agriculture, Science & Technology + ICT Paper 1 & 2 full syllabus:
AGRICULTURE (50%):
Soils: soil formation; soil profile (horizons A,B,C); soil texture (sandy/clay/loam/silt); soil structure; water-holding capacity; pH (acid/alkaline/neutral); soil organisms; soil erosion types (sheet, rill, gully, wind); soil conservation methods (contour ridges, terracing, windbreaks, cover crops, mulching).
Crop Production: major crops in Zimbabwe (maize, tobacco, soya, cotton, wheat, groundnuts, sunflower, sorghum); crop classification (cereals, legumes, root crops, vegetables, cash crops, food crops); land preparation (primary tillage — mouldboard plough, disc plough; secondary tillage — disc harrow, cultivator); planting methods (row, broadcasting, transplanting, dibbling); seed selection criteria; planting date and plant population; fertilisers (organic — compost, manure; inorganic — basal/AN/urea; NPK roles); irrigation methods (furrow, overhead, drip); weed control (hand weeding, herbicides, cultivation, mulching); pests and diseases of crops; harvesting methods; post-harvest handling and storage (cribs, silos, chemical treatment); crop rotation and its benefits.
Animal Husbandry: cattle breeds in Zimbabwe (Mashona, Hereford, Brahman, Friesian); dairy vs beef cattle; sheep, goat, pig, rabbit, poultry production; livestock housing requirements; feeds and feeding (roughage vs concentrates); water requirements; common diseases — cattle (FMD, anthrax, East Coast Fever, lumpy skin disease, black quarter); poultry (Newcastle, Marek's, gumboro, fowl typhoid); external parasites (ticks, mites, lice) and control (dipping, spraying); internal parasites (roundworms, tapeworms) and control (drenching); vaccination schedules; castration; dehorning; record keeping in livestock farming.
Farm Safety & Tools: identification and use of farm tools (hoe, spade, fork, wheelbarrow, sprayer, cultivator); safety rules on the farm; first aid for farm injuries.
SCIENCE & TECHNOLOGY (30%):
Living Things: cell structure — plant (cell wall, cell membrane, nucleus, cytoplasm, chloroplast, vacuole, mitochondria) vs animal cell; unicellular and multicellular organisms; classification (kingdom — animals, plants, fungi, bacteria, protists); vertebrates (fish, amphibians, reptiles, birds, mammals) and invertebrates; plant classification (flowering/non-flowering); food chains and food webs; ecosystems; adaptation; photosynthesis equation (6CO₂ + 6H₂O + light → C₆H₁₂O₆ + 6O₂); respiration equation (C₆H₁₂O₆ + 6O₂ → 6CO₂ + 6H₂O + energy); human body systems — digestive (organs and functions), respiratory (lungs, diaphragm, breathing mechanism), circulatory (heart structure, blood vessels, blood components), skeletal (bones, joints, cartilage), reproductive (puberty, menstruation, fertilisation, pregnancy).
Matter & Properties: states of matter (solid, liquid, gas); properties; changes of state (melting, freezing, evaporation, condensation, sublimation); physical vs chemical changes; elements, compounds, mixtures; separating mixtures (filtering, evaporation, distillation, magnetic separation, sieving, decanting); atoms and molecules (basic); acids and bases (pH scale, indicators, neutralisation); common chemicals (water, salt, vinegar, bicarbonate).
Forces & Energy: types of forces (gravity, friction, magnetic, electrostatic, upthrust/buoyancy, tension, compression, normal); Newton's laws (basic); speed = distance/time; acceleration; simple machines (lever — 3 classes; pulley; inclined plane; screw; wheel and axle; wedge); mechanical advantage; forms of energy (kinetic, potential, heat, light, sound, electrical, chemical, nuclear); energy transformation; conservation of energy; renewable (solar, wind, hydro, biomass) vs non-renewable energy sources (coal, oil, gas); electricity — circuit components (battery, bulb, wire, switch, resistor); series vs parallel circuits; conductors and insulators; magnetism (poles, magnetic field, electromagnets); sound (vibration, medium needed, echo, pitch, amplitude); light (reflection, refraction, spectrum, shadow, opaque/transparent/translucent).
Earth & Environment: solar system (planets in order, moon phases, eclipses, seasons, day/night); atmosphere layers; weather instruments (thermometer, barometer, rain gauge, anemometer, wind vane); water cycle; rock types (igneous, sedimentary, metamorphic); natural disasters; pollution (air, water, land — causes, effects, solutions); conservation; climate change; deforestation; Zimbabwe's natural resources.
ICT (20%):
Hardware: input devices (keyboard, mouse, scanner, digital camera, microphone, touchscreen, barcode reader); output devices (monitor, printer — inkjet/laser, speakers, projector, plotter); processing (CPU, RAM, ROM, motherboard, hard drive, SSD); storage devices (HDD, USB flash drive, CD/DVD, memory card, cloud storage).
Software: system software (operating systems — Windows, Android, Linux, MacOS); application software (word processors — MS Word; spreadsheets — MS Excel; presentations — PowerPoint; databases; web browsers — Chrome, Firefox); programming basics (algorithm, flowchart, sequence, selection, repetition); file management (folders, file types — .docx, .xlsx, .pdf, .jpg, .mp3).
Networks & Internet: types of networks (LAN, WAN, internet); internet services (email, WWW, social media, e-commerce, e-learning); internet safety and security (passwords, personal data, cyberbullying, phishing, malware, firewalls, antivirus); ethical use of ICT (copyright, plagiarism, privacy).
Using Applications: word processing skills (formatting — font, size, bold, italic, underline, alignment; tables; mail merge basics); spreadsheet skills (entering data, formulas — SUM, AVERAGE, MAX, MIN; charts); presentation skills (slides, transitions, animations); database concepts (records, fields, queries).""",

        'social': """ZIMSEC Grade 7 Social Sciences Paper 1 & 2 full syllabus:
FAMILY, RELIGION & MORAL EDUCATION — FAREME (50%):
Family: types (nuclear, extended, single-parent, blended, foster); family roles and responsibilities; family values (love, respect, care, unity, communication); family challenges (divorce, death, poverty, migration, HIV/AIDS); rights of children (UNCRC — right to education, health, protection, identity, play); child abuse types (physical, emotional, sexual, neglect); reporting abuse; gender equality; disabilities — acceptance and inclusion.
Religion: major world religions in Zimbabwe — Christianity (beliefs, Bible, Jesus, church denominations — Catholic, Anglican, Methodist, Pentecostal, Seventh Day Adventist, AFM); Islam (beliefs, Quran, Five Pillars — shahada, salat, zakat, sawm, hajj; Prophet Muhammad); traditional African religion in Zimbabwe (spirit mediums/svikiro, ancestral spirits/midzimu, totems/mitupo, sacred sites); religious tolerance and co-existence; role of religion in community.
Moral Education: Ubuntu/Unhu/Vumunhu philosophy; moral values (honesty, integrity, compassion, responsibility, hard work, justice, fairness); effects of immorality (corruption, crime, dishonesty); peer pressure and decision-making; conflict resolution; human rights and responsibilities; civic responsibility; community service.
HERITAGE & SOCIAL STUDIES (40%):
Zimbabwe History: San/Bushmen (first inhabitants — rock art at Matopos, Domboshawa); Bantu migrations; Kingdom of Mapungubwe; Great Zimbabwe State (11th–15th century — stone buildings, gold trade, Shona builders); Rozvi Empire (Changamire Dombo); Mutapa Empire (gold trade with Swahili coast, Portuguese contact); Ndebele kingdom (Mzilikazi, Bulawayo); colonialism — Pioneer Column 1890; BSAC (British South Africa Company — Cecil John Rhodes); First Chimurenga/Umvukela 1896-97 (Nehanda Charwe Nyakasikana, Sekuru Kaguvi, Lobengula); Second Chimurenga/Umvukela 1966-79 (ZANU, ZAPU, liberation struggle, Chitepo, Tongogara); Independence 18 April 1980 (Robert Mugabe first PM, Canaan Banana first President); post-independence development; Constitution of Zimbabwe (2013); ZIDERA; land reform.
Geography of Zimbabwe: location (landlocked, southern Africa, 15°S-22°S, 26°E-34°E); provinces (10 provinces — Harare, Bulawayo, Mashonaland East/West/Central, Manicaland, Midlands, Masvingo, Matabeleland North/South); major cities (Harare, Bulawayo, Mutare, Gweru, Kwekwe, Kadoma, Masvingo, Victoria Falls); rivers (Zambezi, Limpopo, Save, Manyame, Mazowe, Gwayi, Sanyati); lakes (Kariba, Chivero, Mutirikwi/Kyle); dams; mountains (Eastern Highlands — Nyangani highest peak 2592m, Chimanimani, Bvumba); climate zones; vegetation (savanna, miombo woodland, Eastern Highlands forests); natural resources (gold, diamonds, platinum, chrome, coal, iron ore, asbestos, granite, tobacco, wildlife); national parks (Hwange, Gonarezhou, Mana Pools, Matobo, Nyanga, Chimanimani); Victoria Falls (Mosi-oa-Tunya) — UNESCO World Heritage Site.
Africa & Global Studies: colonisation of Africa (Berlin Conference 1884-85); African independence movements; Organisation of African Unity (OAU) → African Union (AU — 55 members, Addis Ababa); SADC (16 members, Gaborone, promotes trade and peace); COMESA; United Nations (UN — 193 members, New York, Security Council, General Assembly, UNICEF, WHO, UNESCO); Commonwealth of Nations; major African leaders (Nkrumah, Mandela, Nyerere, Mugabe, Machel); apartheid in South Africa; Rwanda genocide; current global issues (climate change, terrorism, refugee crisis, food security).
Civics & Government: Zimbabwe government structure (Executive — President, Cabinet; Legislature — Parliament: Senate + National Assembly; Judiciary — courts); democracy; elections (ZEC); constitution; human rights (UDHR — 1948); citizen's rights and responsibilities; national symbols (Zimbabwe Bird, flag, anthem, coat of arms, public seal); public holidays; local government (urban councils, rural district councils); taxes and government revenue.
GUIDANCE & COUNSELLING (10%):
Career Education: self-awareness (strengths, interests, values, personality); career pathways (STEM, humanities, arts, technical/vocational, commerce); job market; CV writing; job interview skills; entrepreneurship; work ethics.
Life Skills: decision-making models (DECIDE); problem-solving; communication skills; assertiveness; peer pressure resistance; stress management; time management; study skills.
Health Education: HIV/AIDS (transmission, prevention — ABC, PMTCT; ARV treatment; reducing stigma); STIs; reproductive health; puberty (physical, emotional, social changes in boys and girls); personal hygiene; mental health awareness; substance abuse (alcohol, tobacco, cannabis, glue sniffing — causes, effects, prevention); nutrition (food groups, balanced diet, malnutrition).""",

        'pea': """ZIMSEC Grade 7 Physical Education & Arts Paper 1 full syllabus (ONE paper only — all MCQ):
VISUAL & PERFORMING ARTS — VPA (50%):
Visual Arts — Elements & Principles: 7 Elements of Art (line, shape, form, colour, texture, space, value/tone); 7 Principles of Design (balance, contrast, emphasis, movement, pattern, rhythm, unity); colour theory (primary — red/yellow/blue; secondary — orange/green/purple; tertiary colours; warm vs cool colours; colour wheel; tints and shades; complementary colours); art media and techniques (drawing pencil grades; painting — watercolour, tempera, acrylic; printing — relief, screen; pottery/ceramics; sculpture; collage; batik; tie-dye; weaving; photography basics).
African & Zimbabwean Art: Shona stone sculpture (world-renowned; serpentine/springstone/cobalt; artists — Henry Munyaradzi, Nicholas Mukomberanwa, Sylvester Mubayi; Tengenenge art community); San/Bushmen rock paintings (Matopos, Domboshawa — ochre, charcoal; hunting scenes, spiritual significance); traditional crafts (basketry, beadwork, pottery, weaving, carving); National Gallery of Zimbabwe; Chitungwiza Arts Centre; art in cultural ceremonies.
Music: traditional Zimbabwean instruments — chordophone (mbira dzavadzimu — UNESCO 2020; hösho gourds; chipendani/musical bow; ngoma drums; marimba); instrument classification (chordophone, aerophone, membranophone, idiophone); musical concepts (beat, rhythm, melody, harmony, tempo, dynamics, pitch, timbre); sol-fa notation (doh, re, mi, fah, soh, lah, ti); staff notation basics (treble clef, notes — semibreve/4 beats, minim/2, crotchet/1, quaver/½; time signatures 2/4, 3/4, 4/4); traditional songs (Nhemamusasa, Taireva, Chemutengure); call-and-response; ZIMFEST (Zimbabwe Music Festival).
Dance: traditional Zimbabwean dances — Jerusarema/Mbirira (Zezuru Shona — UNESCO 2008; energetic, no instruments); Muchongoyo (Ndebele/Kalanga — Matabeleland, stick dance, celebration); Dinhe (Korekore Shona — rain-making ceremony); Mbende (Budya people); contemporary and hip-hop dance; dance elements (space, time, force/dynamics, body, relationships); choreography basics; dance in ceremonies (rain-making, harvest, initiation, funerals).
Drama & Theatre: drama elements (plot, character, setting, conflict, theme, resolution, dialogue); types of drama (tragedy, comedy, melodrama, farce); theatre conventions (stage directions — upstage, downstage, stage left/right, centre stage; wings; proscenium arch; thrust stage); mime and movement; improvisation; script reading and performance; drama in education; Zimbabwean playwrights and theatre groups; storytelling (ngano performance techniques — voice modulation, facial expressions, gestures, audience participation).
PHYSICAL EDUCATION, SPORT & MASS DISPLAYS — PE (50%):
Health & Fitness Theory: components of health-related fitness (cardiovascular/cardiorespiratory endurance, muscular strength, muscular endurance, flexibility, body composition); components of skill-related fitness (speed, agility, balance, coordination, power, reaction time); FITT principle (Frequency, Intensity, Time, Type); types of exercise (aerobic vs anaerobic); warming up (pulse raiser, mobility exercises, stretching) and cooling down; RICE (Rest, Ice, Compression, Elevation) for injuries; common sports injuries (sprain, strain, fracture, dislocation, blister, stitch); nutrition for sport (carbohydrates for energy, proteins for muscle repair, hydration); drugs in sport (doping — anabolic steroids, EPO; banned substances; WADA); personal hygiene in sport; training principles (overload, progression, specificity, reversibility, variation).
Athletics: track events — sprints (100m, 200m, 400m; starting commands: "On your marks, Set, Go/Bang"; relay baton exchange zones); middle distance (800m, 1500m); hurdles (technique — lead leg, trail leg); field events — long jump (approach, take-off, flight — hang/hitch-kick, landing pit); high jump (Fosbury Flop technique); triple jump; shot put (grip, glide technique, safety); discus; javelin; records and rules for each event; scoring in athletics.
Football/Soccer: Laws of the Game (FIFA) — field dimensions; 11 players per team; match duration (2 x 45 min + injury time; extra time 2 x 15 min; penalty shootout); offside rule; free kicks (direct vs indirect); penalty kick (12 yards/11m); corner kick; throw-in; goal kick; yellow card (caution); red card (sent off); handball; goalkeeper rules; positions (goalkeeper, defenders, midfielders, forwards); skills (dribbling, passing, shooting, heading, tackling, trapping); formations (4-4-2, 4-3-3, 3-5-2); ZIFA (Zimbabwe Football Association); CAF; FIFA.
Netball: Rules — court dimensions; 7 positions (GS, GA, WA, C, WD, GD, GK) and their zones; match duration (4 x 15-min quarters); no running with ball (footwork rule); held ball (3 seconds); obstruction (0.9m); contact rule; centre pass; toss-up; out of court; scoring; umpire signals; skills (passing — chest/bounce/shoulder/overhead; catching; footwork; shooting technique); ZANA (Zimbabwe Netball Association).
Cricket: format of the game; batting (grip, stance, backlift, strokes — cover drive, pull shot, cut shot, sweep); bowling (run-up, delivery stride, seam/swing/spin); fielding positions (slip, gully, mid-on, mid-off, square leg, deep fine leg, point); dismissals (bowled, caught, LBW, run out, stumped, hit wicket); scoring (runs, extras — wides, no-balls, byes, leg byes); over = 6 balls; Test, ODI, T20 formats; ICC; ZC (Zimbabwe Cricket); fielding skills.
Basketball: court dimensions; 5 players per team; match (4 x 10-min quarters); scoring (2-point, 3-point, free throw/1-point); violations (travelling, double dribble, shot clock 24 sec, backcourt, 3-second lane violation); fouls (personal, technical, flagrant); skills (dribbling, passing — chest/bounce/overhead; lay-up; jump shot; rebounding; defense — man-to-man, zone); positions (point guard, shooting guard, small forward, power forward, centre); FIBA.
Volleyball: court and net dimensions; 6 players per team; scoring (rally point — 25 points/set, 15 in deciding set; best of 5 sets); skills (serve — underarm/overarm/jump serve; forearm pass/dig; set/volley; spike/attack; block; receive); rotations; positions; libero; FIVB.
Swimming: strokes (freestyle/front crawl, backstroke, breaststroke, butterfly); starts and turns; safety in/around water; water rescue basics; Zimbabwe aquatics.
Tennis/Table Tennis: basic rules and scoring (love, 15, 30, 40, deuce, advantage, game, set, match); court/table dimensions; serving rules; strokes (forehand, backhand, serve, volley, smash); singles vs doubles.
Mass Displays: definition (synchronised group physical movements); purposes (national events — Independence Day, Heroes Day; school events); elements (unison, formation, choreography, costumes, music); Zimbabwe mass display traditions; organisation and planning of a mass display; safety in mass displays."""
    }

    context = subject_context.get(subject, '')
    weak_instruction = f"\n\nIMPORTANT: The student is STRUGGLING with these topics (score below 60%): {weak_str}. Generate questions that specifically target these weak areas to help the student improve." if weak_topics else ""

    prompt = f"""You are an expert ZIMSEC Grade 7 examiner for Zimbabwe.
{context}
{weak_instruction}

Topic requested: {topic}
Paper type: {'Paper 1 — Multiple Choice Questions' if paper=='paper1' else 'Paper 2 — Structured Questions'}

{fmt_instructions}

Important rules:
- Questions must be appropriate for 12-13 year old Zimbabwean students
- Use Zimbabwean context, names, places and examples
- Match actual ZIMSEC difficulty and style exactly
- For Shona: include actual tsumo, madimikira, nyaudzosingwi, ngano references
- For Paper 2: include realistic mark schemes with model answers
- Cover different cognitive levels: recall, understanding, application, analysis
"""
    try:
        import urllib.request
        body = json.dumps({
            "model": "claude-sonnet-4-20250514",
            "max_tokens": 3000,
            "messages": [{"role":"user","content":prompt}]
        }).encode()
        req = urllib.request.Request(
            'https://api.anthropic.com/v1/messages',
            data=body,
            headers={'Content-Type':'application/json'},
            method='POST'
        )
        with urllib.request.urlopen(req, timeout=40) as resp:
            result = json.loads(resp.read())
        text = result['content'][0]['text'].strip()
        if text.startswith('```'):
            text = text.split('\n',1)[1]
            text = text.rsplit('```',1)[0]
        questions = json.loads(text)
        return jsonify({'ok':True,'questions':questions})
    except Exception as e:
        return jsonify({'ok':False,'error':str(e)})

@app.route('/api/save_progress', methods=['POST'])
def api_save_progress():
    if 'username' not in session:
        return jsonify({'error':'Not logged in'}), 401
    data = request.get_json()
    save_progress(session['username'], data.get('subject',''), data.get('topic',''),
                  data.get('paper','paper1'), data.get('correct',0), data.get('total',0),
                  data.get('weak_topics',[]))
    return jsonify({'ok':True})

@app.route('/api/my_stats')
def my_stats():
    if 'username' not in session:
        return jsonify({}), 401
    return jsonify(get_user_stats(session['username']))

if __name__ == '__main__':
    app.run(debug=True, port=5000)
