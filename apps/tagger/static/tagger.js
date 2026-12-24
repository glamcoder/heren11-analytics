/* HS11 video tagger. Talks only to apps/tagger/tagger_server.py; video comes from YouTube or that server. */
"use strict";

const T = {
  en: {
    tagger: "tagger", compile: "Compile & validate", pickTitle: "Pick a match to tag",
    matchesLoading: "Loading matches…",
    pull: "Pull from GitHub", pullRunning: "Pulling the latest matches from GitHub ({step})…",
    pullDone: "Up to date with GitHub.", pullNew: "Updated from GitHub.", pullFailed: "Pull failed",
    pullData: "Match data: {source} {sha}, committed {date}.", pullSourceGithub: "GitHub main", pullSourceDeploy: "deployed copy",
    publish: "Send tags", publishConfirm: "Send everyone's tags for this match for review?\nThey appear on the website after the review. You can keep tagging and send again later.",
    publishRunning: "Sending the tags… You can keep tagging.", publishDone: "Sent for review.", publishPr: "See it on GitHub",
    publishNoChange: "Nothing new to send.", publishEmpty: "This match has no tags to send yet.",
    publishBusy: "Tags are already being sent. Try again in a minute.",
    publishFix: "Not sent yet: a tag needs a fix. {e}",
    publishFailed: "Your tags are saved, but sending them failed. Please tell {who}.", publishWho: "whoever runs the tagger",
    publishDetails: "Technical details", publishSkipped: "Not included:",
    corrected: "This rally was corrected after its tag was published. You see the corrected values.",
    pickHint: "Only published matches are listed. Video plays from the match's unlisted YouTube upload, or from the file in recordings/video/ on the server.",
    date: "Date", opponent: "Opponent", sets: "Sets", rallies: "Rallies logged", tagged: "Tagged", video: "Video",
    noVideo: "No video for this part: no YouTube link in the manifest and no file in recordings/video/ (matched by duration). Map one in recordings/work/<id>/tagging/videos.json.",
    srcYoutube: "YouTube", srcFile: "File", ytLength: "The YouTube video is {d} s {dir} than the recording, so it was probably trimmed: rallies may play at the wrong moment.",
    ytLengthFix: "If the start was cut, try offset {o} s, then fine-tune with Align (A).", tryOffset: "Use {o} s",
    ytOffset: "YouTube offset {o} s", align: "Align (A)",
    ytSetLabel: "YouTube, set {set}:", ytOwn: "offset {o} s", ytFromPart: "offset {o} s (part default)", ytUnaligned: "not aligned",
    ytSkipped: "not in the YouTube video", setStart: "Set start here (Y)", skipSet: "Not on YouTube", unskipSet: "It is on YouTube",
    setStartHow: "Switch the source to YouTube, pause at the first serve of set {set}, then press Set start (Y).",
    setStartConfirm: "Set {set} starts here?\nYouTube {yt} = recording {ref}, the first serve of rally {rally}{approx}.\nSaves offset {o} s for set {set}, for everyone. Fine-tune with Align (A).",
    approx: " (estimated: no serve time recorded)", skipConfirm: "Mark set {set} as missing from the YouTube video, for everyone? Its rallies will play from the file.",
    noVideoSkipped: "Set {set} is not in the YouTube video, and there is no local file for {part}.", setSaved: "Saved for set {set}.",
    ytMultipart: "This match has {n} recording parts and one YouTube video, so each part needs its own offset. {part} is not aligned yet: seek YouTube to the scoreboard change of a rally in this part and press Align (A). Until then, rallies play at the wrong moment; the File source plays them correctly.",
    alignHow: "Seek the YouTube video to the moment the scoreboard changes after this rally (set {set}, rally {rally}), then press Align (A).",
    alignConfirm: "Set the YouTube offset for everyone to {o} s?\nRecording {ref} = YouTube {yt}.", alignNoRef: "This rally has no recorded score-change time: pick another rally to align on.",
    alignSaved: "YouTube offset saved: {o} s",
    longer: "longer", shorter: "shorter", ytFailed: "YouTube player could not load", askInitials: "Your initials (saved with every tag you make):",
    initialsTitle: "Tagging as (click to change)",
    replay: "Replay", autoStop: "stop at point", serveMark: "Serve", endMark: "End",
    reception: "Reception on their serve", unsure: "Not sure (U)",
    clear: "Clear", saveNext: "Save & next ⏎", rotation: "Our rotation", lineup: "Starting six (L)",
    sub: "Substitution (B)", timeout: "Timeout (T)", keys: "Keyboard",
    kSpace: "play / pause", kR: "replay this rally", kArrows: "−2 s / +2 s (with Shift: 0.5 s)", kPage: "−30 s / +30 s",
    kA: "align YouTube: press at the scoreboard change of this rally",
    kY: "set start: press at the first serve of this set on YouTube",
    kUpDown: "previous / next rally", kSE: "mark serve / end of rally at the current frame",
    kDigits: "how the rally ended; while the shirt numbers are open, type one and press Enter", kNumber: "open the shirt numbers",
    kTab: "next player field, top to bottom (Shift: back)", kQ: "cycle reception grade", kU: "mark not sure",
    kEnter: "save and go to the next rally", kLBT: "starting six, substitution, timeout", kSpeed: "slower / faster",
    set: "Set", rally: "Rally", serving: "serving", us: "us", them: "them",
    o_kill: "kill", o_ace: "ace", o_block: "block", o_attack_error: "attack error", o_serve_error: "serve error",
    o_reception_error: "reception error", o_ball_handling: "ball handling", o_net_fault: "net fault",
    o_line_fault: "line fault", o_rotation_fault: "rotation fault", o_other_error: "other error",
    our: "Our", their: "Their",
    f_player: "Player", f_server: "Server", f_receiver: "Receiver",
    p_serve: "Server", p_attack: "Attacker", p_block: "Blocker", p_reception: "Receiver",
    p_reception_opt: "Aced", p_attack_opt: "Blocked attacker",
    g_positive: "good pass", g_difficult: "hard pass", g_error: "pass error",
    needOutcome: "Choose how the rally ended, then save. What you entered stays here until then.", notSaved: "not saved", typeNumber: "Typing #",
    notOnRoster: "is not on the match roster", saved: "Saved", saving: "Saving…", saveFailed: "Save failed",
    lineupTitle: "Starting six, set", zone: "zone", setter: "Setter", libero: "Libero (optional)",
    liberoFor: "replaces at first serve", firstServe: "First serve", atTime: "Taken at video time",
    cancel: "Cancel", save: "Save", subTitle: "Substitution before rally", out: "Out", in: "In",
    timeoutTitle: "Timeout before rally", needLineup: "Enter the starting six (L) to get server suggestions.",
    gap: "Rallies are missing here. If the score does not show who served, the rotation continues once you enter our server.",
    existing: "touches known from the video analysis: {n}, your tag adds to them",
    oldOutcome: "Published outcome", compiling: "Compiling…", compileOk: "Candidate is valid",
    compileBad: "Validation failed", progress: "{t} of {n} logged rallies tagged",
    progressAi: "{t} of {n} rallies done ({h} by people, {a} by AI) · {v} to verify · {o} to tag",
    lgHuman: "tagged", lgAi: "AI, no check needed", lgVerify: "AI, verify", lgTodo: "to tag",
    kN: "next rally that needs you (red or yellow)",
    tutorial: "Tutorial",
    blindOff: "Hide AI suggestions", blindOn: "AI suggestions hidden",
    blindTitle: "Tag without seeing what the AI suggested. Click again to show it.",
    aiHigh: "The AI is sure of this one: no check needed. Change anything that is wrong.",
    aiLow: "The AI is not sure. Please check:",
    aiLineupHigh: "AI line-up (high confidence) used for this set. L to check or change it.",
    aiLineupLow: "AI line-up to verify: press L. In doubt: {d}",
    aiError: "AI pre-tags could not be read: {e}",
    df_outcome: "outcome", df_player: "player", df_server: "server", df_reception: "reception",
    df_t_serve: "serve time", df_t_end: "end time", df_rally: "rally", df_zones: "zones", df_setter: "setter",
    df_libero: "libero", df_libero_for: "libero replaces", df_first_server: "first server", df_lineup: "line-up",
    aiCol: "AI: {h} ✓ · {l} ? · {o} to tag",
    df_details: "extra details", aiDetails: "The optional details below also come from the AI. They count only once you save.",
    serveTheirs: "Their serve", serveOurs: "Our serve",
    st_float: "float", st_force: "power", zoneWhere: "landed", zoneTip: "Zone {z}. The court is drawn as you see it on the video.",
    theyReceived: "They received it", rc_positive: "well", rc_difficult: "badly", rc_overpass: "straight back to us",
    weReceived: "We received it", at_spike: "spike", at_tip: "tip / roll shot", at_setter_dump: "setter dump", at_free_ball: "free ball",
    attackOurs: "Our attack", attackTheirs: "Their attack", from: "from", fromTip: "Where the attack came from, as you see it on the video",
    fr_left: "left", fr_middle: "middle", fr_right: "right", fr_back: "back row",
    miss: "went", ms_net: "into the net", ms_out: "out", setBy: "Set by", touches1: "1 touch", touches2: "2 touches", touches3: "3 touches",
    touchesTip: "How many touches the attacking team used. A block does not count. Click to change.",
    digLost: "Touched in defence by", digBy: "Dug by", blockTouch: "Off the block of", undefended: "nobody went for it", covered: "Blocked, covered by",
    dg_controlled: "good", dg_difficult: "poor", liberoIn: "Libero #{in} plays for #{out}", onCourt: "On court", offCourt: "Others", noPlayer: "No player",
    addOurs: "+ our attack", addTheirs: "+ their attack",
    allListed: "all attacks are here", allTip: "Tick it when no attack of this rally is missing. Only such rallies count towards attack percentages.",
    rallyEnd: "Rally end", wonUs: "We scored", wonThem: "They scored", errorUs: "Our mistake", errorThem: "Their mistake",
    e_attack_error: "attack", e_serve_error: "serve", e_reception_error: "reception", e_ball_handling: "ball handling", e_net_fault: "net",
    e_line_fault: "line", e_rotation_fault: "rotation", e_other_error: "other",
    sideTip: "Click if the other team attacked", removeRow: "Remove",
    positions: "Positions (P)", positionsTitle: "Who plays where in this match", positionsHint: "Filled in from the starting six. Correct it where needed.",
    po_setter: "setter", po_outside: "outside", po_middle: "middle", po_opposite: "opposite", po_libero: "libero", liberoBlock: "A libero cannot serve or block.",
    kF: "serve type: float, power", kShiftDigit: "zone where the serve landed", kZ: "type of the attack: spike, tip, setter dump, free ball",
    kShiftZ: "where it came from: left, middle, right, back row", kM: "error: into the net, out", kK: "add the next attack", kO: "all attacks are here",
    kP: "positions",
    recConflict: "A pass error ends the point: choose \"Our reception error\" or \"Their ace\", or change the grade.",
  },
  ru: {
    tagger: "разметка", compile: "Собрать и проверить", pickTitle: "Выберите матч для разметки",
    matchesLoading: "Загружаю матчи…",
    pull: "Обновить с GitHub", pullRunning: "Загружаю свежие матчи с GitHub ({step})…",
    pullDone: "Данные совпадают с GitHub.", pullNew: "Обновлено с GitHub.", pullFailed: "Обновление не удалось",
    pullData: "Данные матчей: {source} {sha}, коммит от {date}.", pullSourceGithub: "GitHub main", pullSourceDeploy: "развёрнутая копия",
    publish: "Отправить разметку", publishConfirm: "Отправить общую разметку этого матча на проверку?\nНа сайте она появится после проверки. Можно размечать дальше и отправить ещё раз позже.",
    publishRunning: "Отправляю разметку… Можно размечать дальше.", publishDone: "Отправлено на проверку.", publishPr: "Открыть на GitHub",
    publishNoChange: "Нового для отправки нет.", publishEmpty: "В этом матче пока нечего отправлять.",
    publishBusy: "Разметка уже отправляется. Попробуйте через минуту.",
    publishFix: "Пока не отправлено: нужно исправить разметку. {e}",
    publishFailed: "Ваша разметка сохранена, но отправить её не удалось. Кому сообщить: {who}.", publishWho: "администратор разметки",
    publishDetails: "Технические подробности", publishSkipped: "Не вошло:",
    corrected: "Этот розыгрыш исправили после публикации разметки. Показаны исправленные значения.",
    pickHint: "Показаны только опубликованные матчи. Видео идёт с закрытой (по ссылке) загрузки на YouTube или из файла в recordings/video/ на сервере.",
    date: "Дата", opponent: "Соперник", sets: "Партии", rallies: "Розыгрышей в логе", tagged: "Размечено", video: "Видео",
    noVideo: "Для этой части нет видео: в манифесте нет ссылки YouTube, а в recordings/video/ нет файла (поиск по длительности). Укажите его в recordings/work/<id>/tagging/videos.json.",
    srcYoutube: "YouTube", srcFile: "Файл", ytLength: "Видео на YouTube на {d} с {dir} записи, видимо, его обрезали: розыгрыши могут играть не с того места.",
    ytLengthFix: "Если обрезано начало, попробуйте сдвиг {o} с, затем уточните кнопкой «Выровнять» (A).", tryOffset: "Сдвиг {o} с",
    ytOffset: "Сдвиг YouTube {o} с", align: "Выровнять (A)",
    ytSetLabel: "YouTube, партия {set}:", ytOwn: "сдвиг {o} с", ytFromPart: "сдвиг {o} с (общий для части)", ytUnaligned: "не выровнено",
    ytSkipped: "нет в видео YouTube", setStart: "Начало партии здесь (Y)", skipSet: "Нет на YouTube", unskipSet: "Есть на YouTube",
    setStartHow: "Переключите источник на YouTube, поставьте на паузу на первой подаче партии {set} и нажмите «Начало партии» (Y).",
    setStartConfirm: "Партия {set} начинается здесь?\nYouTube {yt} = запись {ref}, первая подача розыгрыша {rally}{approx}.\nСохранить сдвиг {o} с для партии {set} для всех? Уточнить можно кнопкой «Выровнять» (A).",
    approx: " (оценка: время подачи не записано)", skipConfirm: "Отметить, что партии {set} нет в видео YouTube (для всех)? Её розыгрыши будут играть из файла.",
    noVideoSkipped: "Партии {set} нет в видео YouTube, а локального файла для {part} нет.", setSaved: "Сохранено для партии {set}.",
    ytMultipart: "В этом матче {n} части записи и одно видео YouTube, поэтому у каждой части свой сдвиг. {part} ещё не выровнена: перемотайте YouTube на смену счёта любого розыгрыша этой части и нажмите «Выровнять» (A). До этого розыгрыши играют не с того места; источник «Файл» показывает их верно.",
    alignHow: "Перемотайте видео YouTube на момент, когда табло меняется после этого розыгрыша (партия {set}, розыгрыш {rally}), и нажмите «Выровнять» (A).",
    alignConfirm: "Установить сдвиг YouTube {o} с для всех?\nЗапись {ref} = YouTube {yt}.", alignNoRef: "У этого розыгрыша нет времени смены счёта: выберите другой розыгрыш для выравнивания.",
    alignSaved: "Сдвиг YouTube сохранён: {o} с",
    longer: "длиннее", shorter: "короче", ytFailed: "Не удалось загрузить плеер YouTube", askInitials: "Ваши инициалы (сохраняются с каждой разметкой):",
    initialsTitle: "Размечает (нажмите, чтобы сменить)",
    replay: "Повтор", autoStop: "стоп на очке", serveMark: "Подача", endMark: "Конец",
    reception: "Приём на их подаче", unsure: "Не уверен (U)",
    clear: "Очистить", saveNext: "Сохранить и далее ⏎", rotation: "Наша расстановка", lineup: "Стартовая шестёрка (L)",
    sub: "Замена (B)", timeout: "Тайм-аут (T)", keys: "Клавиатура",
    kSpace: "пуск / пауза", kR: "повтор розыгрыша", kArrows: "−2 с / +2 с (с Shift: 0,5 с)", kPage: "−30 с / +30 с",
    kA: "выровнять YouTube: нажмите в момент смены счёта этого розыгрыша",
    kY: "начало партии: нажмите на первой подаче этой партии на YouTube",
    kUpDown: "предыдущий / следующий розыгрыш", kSE: "отметить подачу / конец розыгрыша на текущем кадре",
    kDigits: "чем закончился розыгрыш; если открыты номера игроков, наберите номер и нажмите Enter", kNumber: "открыть номера игроков",
    kTab: "следующее поле игрока, сверху вниз (Shift: назад)", kQ: "оценка приёма", kU: "отметить «не уверен»",
    kEnter: "сохранить и перейти дальше", kLBT: "стартовая шестёрка, замена, тайм-аут", kSpeed: "медленнее / быстрее",
    set: "Партия", rally: "Розыгрыш", serving: "подаёт", us: "мы", them: "они",
    o_kill: "атака", o_ace: "эйс", o_block: "блок", o_attack_error: "ошибка в атаке", o_serve_error: "ошибка подачи",
    o_reception_error: "ошибка приёма", o_ball_handling: "ошибка касания", o_net_fault: "касание сетки",
    o_line_fault: "заступ", o_rotation_fault: "ошибка расстановки", o_other_error: "другая ошибка",
    our: "Мы:", their: "Они:",
    f_player: "Игрок", f_server: "Подающий", f_receiver: "Принимающий",
    p_serve: "Подающий", p_attack: "Атакующий", p_block: "Блокирующий", p_reception: "Принимающий",
    p_reception_opt: "Кому эйс", p_attack_opt: "Кого заблокировали",
    g_positive: "хороший приём", g_difficult: "трудный приём", g_error: "ошибка приёма",
    needOutcome: "Выберите, чем закончился розыгрыш, и сохраните. Введённое пока останется здесь.", notSaved: "не сохранено", typeNumber: "Номер #",
    notOnRoster: "нет в заявке на матч", saved: "Сохранено", saving: "Сохранение…", saveFailed: "Ошибка сохранения",
    lineupTitle: "Стартовая шестёрка, партия", zone: "зона", setter: "Связующий", libero: "Либеро (необязательно)",
    liberoFor: "заменяет на первой подаче", firstServe: "Первая подача", atTime: "Время в видео",
    cancel: "Отмена", save: "Сохранить", subTitle: "Замена перед розыгрышем", out: "Ушёл", in: "Вошёл",
    timeoutTitle: "Тайм-аут перед розыгрышем", needLineup: "Введите стартовую шестёрку (L), чтобы видеть подающего.",
    gap: "Здесь пропущены розыгрыши. Если по счёту не понять, кто подавал, расстановка продолжится, когда вы укажете нашего подающего.",
    existing: "из видеоанализа уже известно касаний: {n}, разметка их дополнит",
    oldOutcome: "Опубликованный исход", compiling: "Сборка…", compileOk: "Кандидат прошёл проверку",
    compileBad: "Проверка не пройдена", progress: "Размечено {t} из {n} розыгрышей в логе",
    progressAi: "Готово {t} из {n} ({h} людьми, {a} ИИ) · {v} проверить · {o} разметить",
    lgHuman: "размечено", lgAi: "ИИ, проверка не нужна", lgVerify: "ИИ, проверить", lgTodo: "разметить",
    kN: "следующий розыгрыш, где нужны вы (красный или жёлтый)",
    tutorial: "Видеоурок",
    blindOff: "Скрыть подсказки ИИ", blindOn: "Подсказки ИИ скрыты",
    blindTitle: "Размечать, не видя подсказок ИИ. Нажмите ещё раз, чтобы показать их.",
    aiHigh: "ИИ уверен: проверка не нужна. Если что-то неверно, исправьте.",
    aiLow: "ИИ не уверен. Проверьте:",
    aiLineupHigh: "Расстановка ИИ (высокая уверенность) используется для партии. L — проверить или изменить.",
    aiLineupLow: "Расстановка ИИ на проверку: нажмите L. Сомнения: {d}",
    aiError: "Не удалось прочитать разметку ИИ: {e}",
    df_outcome: "исход", df_player: "игрок", df_server: "подающий", df_reception: "приём",
    df_t_serve: "время подачи", df_t_end: "время конца", df_rally: "розыгрыш", df_zones: "зоны", df_setter: "связующий",
    df_libero: "либеро", df_libero_for: "либеро вместо", df_first_server: "первая подача", df_lineup: "расстановка",
    aiCol: "ИИ: {h} ✓ · {l} ? · {o} разметить",
    df_details: "подробности", aiDetails: "Необязательные подробности ниже тоже от ИИ. Они учитываются, только когда вы сохраните.",
    serveTheirs: "Их подача", serveOurs: "Наша подача",
    st_float: "планер", st_force: "силовая", zoneWhere: "куда", zoneTip: "Зона {z}. Площадка нарисована так, как вы видите её на видео.",
    theyReceived: "Как приняли", rc_positive: "хорошо", rc_difficult: "плохо", rc_overpass: "сразу вернули нам",
    weReceived: "Наш приём", at_spike: "удар", at_tip: "скидка", at_setter_dump: "скидка связующего", at_free_ball: "перебили",
    attackOurs: "Наша атака", attackTheirs: "Их атака", from: "откуда", fromTip: "Откуда шла атака, как вы видите на видео",
    fr_left: "слева", fr_middle: "центр", fr_right: "справа", fr_back: "задняя линия",
    miss: "мяч ушёл", ms_net: "в сетку", ms_out: "в аут", setBy: "Передача", touches1: "1 касание", touches2: "2 касания", touches3: "3 касания",
    touchesTip: "Сколько касаний сделала атакующая команда. Блок не считается. Нажмите, чтобы изменить.",
    digLost: "В защите коснулся", digBy: "Поднял", blockTouch: "Задел блок", undefended: "никто не пошёл за мячом", covered: "Блок, подстраховал",
    dg_controlled: "хорошо", dg_difficult: "плохо", liberoIn: "Либеро #{in} вместо #{out}", onCourt: "На площадке", offCourt: "Остальные", noPlayer: "Без номера",
    addOurs: "+ наша атака", addTheirs: "+ их атака",
    allListed: "здесь все атаки", allTip: "Отметьте, если в розыгрыше не пропущено ни одной атаки. Только такие розыгрыши идут в проценты атаки.",
    rallyEnd: "Конец розыгрыша", wonUs: "Мы выиграли мяч", wonThem: "Они выиграли мяч", errorUs: "Наша ошибка", errorThem: "Их ошибка",
    e_attack_error: "атака", e_serve_error: "подача", e_reception_error: "приём", e_ball_handling: "касание", e_net_fault: "сетка",
    e_line_fault: "заступ", e_rotation_fault: "расстановка", e_other_error: "другое",
    sideTip: "Нажмите, если атаковала другая команда", removeRow: "Убрать",
    positions: "Амплуа (P)", positionsTitle: "Кто на какой позиции в этом матче", positionsHint: "Заполнено по стартовой шестёрке. Исправьте, где нужно.",
    po_setter: "связующий", po_outside: "доигровщик", po_middle: "центральный", po_opposite: "диагональный", po_libero: "либеро", liberoBlock: "Либеро не может подавать и блокировать.",
    kF: "тип подачи: планер, силовая", kShiftDigit: "зона, куда пришла подача", kZ: "тип атаки: удар, скидка, скидка связующего, перебили",
    kShiftZ: "откуда атака: слева, центр, справа, задняя линия", kM: "ошибка: в сетку, в аут", kK: "добавить следующую атаку", kO: "здесь все атаки",
    kP: "амплуа",
    recConflict: "Ошибка приёма заканчивает очко: выберите «Мы: ошибка приёма» или «Они: эйс», либо смените оценку.",
  },
};

const EARNED = ["kill", "ace", "block"];
const ERRORS = ["attack_error", "serve_error", "reception_error", "ball_handling", "net_fault", "other_error", "line_fault", "rotation_fault"];
const KEYS = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "-"];
const GRADES = ["positive", "difficult", "error"];
const LABEL_BY_SETTER_ZONE = { 1: "R1", 6: "R2", 5: "R3", 4: "R4", 3: "R5", 2: "R6" };

let lang = localStorage.getItem("tagger.lang") || "en";
const t = (k, vars) => (T[lang][k] ?? T.en[k] ?? k).replace(/\{(\w+)\}/g, (_, v) => vars?.[v] ?? "");
const $ = (s) => document.querySelector(s);
const el = (tag, attrs = {}, ...kids) => {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") n.className = v;
    else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
    else if (v !== false && v != null) n.setAttribute(k, v === true ? "" : v);
  }
  for (const c of kids.flat()) if (c != null) n.append(c);
  return n;
};
const fmt = (s) => {
  if (s == null || Number.isNaN(s)) return "–";
  const m = Math.floor(s / 60), r = s - m * 60;
  return `${m}:${r.toFixed(1).padStart(4, "0")}`;
};
const key = (r) => `${r.set}:${r.rally}`;
const num = (v) => (v === "" || v == null ? null : Number(v));

const S = {
  match: null, rows: [], idx: 0, state: null, draft: null, target: "player", open: null, typed: "",
  live: false, folded: null, parked: null, stamped: null, suggested: null, unsaved: {}, clean: "",
  stopAt: null, player: null, players: {}, config: { user: null },
  ai: { rallies: {}, lineups: {} },
  sheet: { lineups: {}, subs: {} },
  by: localStorage.getItem("tagger.by") || null,
};

/* ---------------- i18n ---------------- */
// Hides every AI suggestion and earlier published ending, for tags that will test the AI.
// Remembered in this browser; ?blind=1 or ?blind=0 in a link sets it.
function setBlind(on) {
  S.blind = on;
  localStorage.setItem("tagger.blind", on ? "1" : "");
  if (S.match) S.ai = (!on && S.match.ai) || { rallies: {}, lineups: {} };
  renderBlind();
}
function renderBlind() {
  const b = $("#blindBtn");
  b.textContent = t(S.blind ? "blindOn" : "blindOff");
  b.title = t("blindTitle");
  b.className = `btn ${S.blind ? "on" : "ghost"}`;
  b.setAttribute("aria-pressed", String(!!S.blind));
}

function applyLang() {
  document.documentElement.lang = lang;
  document.querySelectorAll("[data-i18n]").forEach((n) => { n.textContent = t(n.dataset.i18n); });
  $("#langBtn").textContent = lang === "en" ? "RU" : "EN";
  renderBlind();
  if (S.match) renderAll();
}

/* ---------------- API ---------------- */
async function api(path, body) {
  const res = await fetch(path, body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  const data = await res.json();
  if (!res.ok) throw Object.assign(new Error(data.error || res.statusText), { status: res.status });
  return data;
}

/* save-tracker:start */
// Per-rally bookkeeping for optimistic saves. Saves complete in queue order, so
// `confirmed` is the last tag the server accepted (null = untagged). done()
// returns {restore} only when a failed save is still the newest edit of its rally.
function makeSaveTracker() {
  const confirmed = {}, latest = {};
  let seq = 0;
  return {
    begin(k, current) {
      if (!(k in confirmed)) confirmed[k] = current ?? null;
      latest[k] = ++seq;
      return seq;
    },
    done(k, id, ev, ok) {
      if (ok) { confirmed[k] = ev; return null; }
      return latest[k] === id ? { restore: confirmed[k] } : null;
    },
    isLatest: (k, id) => latest[k] === id,
  };
}
/* save-tracker:end */
const saves = makeSaveTracker();

// Events are sent in order through one queue so fast typing never races a save.
let queue = Promise.resolve();
let pending = 0;
function sendEvent(ev) {
  const st = $("#saveState");
  pending++;
  st.className = "save-state"; st.textContent = t("saving");
  if (S.by) ev = { ...ev, by: S.by };
  const p = queue.then(() => api(`/api/match/${S.match.match_id}/event`, ev)).then(
    () => { if (--pending === 0 && !st.classList.contains("err")) st.textContent = t("saved"); return true; },
    (e) => { pending--; st.className = "save-state err"; st.textContent = `${t("saveFailed")}: ${e.message}`; return false; });
  queue = p;
  return p;
}

/* ---------------- picker ---------------- */
async function showPicker() {
  $("#picker").hidden = false;
  if (S.config.update) {
    $("#pullBtn").hidden = false;
    $("#pullBtn").onclick = pullNow;
    pollPull(false);  // show what the data is, or follow a pull already running
  }
  await renderMatches();
}

async function pullNow() {
  const btn = $("#pullBtn");
  if (btn.disabled) return;
  btn.disabled = true;
  try {
    showPull(await api("/api/update", { by: S.by }));
  } catch (e) {
    showPull({ state: "failed", error: e.message });
  }
  pollPull(true);
}

async function pollPull(reload) {
  let st;
  try { st = await api("/api/update"); } catch (e) { st = { state: "failed", error: e.message }; }
  showPull(st);
  if (st.state === "running") { $("#pullBtn").disabled = true; return setTimeout(() => pollPull(true), 1500); }
  $("#pullBtn").disabled = false;
  if (reload && st.state === "done") await renderMatches();
}

function showPull(st) {
  const box = $("#pullState");
  box.hidden = false;
  box.className = `pull-state small${st.state === "failed" ? " err" : " muted"}`;
  const cur = st.current?.sha ? t("pullData", {
    source: t(st.current.source === "github" ? "pullSourceGithub" : "pullSourceDeploy"),
    sha: st.current.sha.slice(0, 7), date: (st.current.date || "?").slice(0, 16).replace("T", " "),
  }) : "";
  if (st.state === "running") return box.replaceChildren(t("pullRunning", { step: st.step }));
  if (st.state === "failed") return box.replaceChildren(`${t("pullFailed")}: ${st.error} `, cur);
  if (st.state === "done") return box.replaceChildren(`${t(st.changed ? "pullNew" : "pullDone")} `, cur);
  box.replaceChildren(cur);
  box.hidden = !cur;
}

async function renderMatches() {
  const tb = $("#matchRows");  // holds the loading row until the first list arrives
  let rows;
  try { rows = await api("/api/matches"); } catch (e) { tb.querySelector(".loading")?.remove(); throw e; }
  // Which matches also have a video file comes later: finding out can be slow.
  const cells = rows.map((m) => [m, el("td", {})]);
  const showVideo = (found) => cells.forEach(([m, td]) => {
    const n = found?.[m.match_id] || 0;
    const parts = [m.youtube === m.videos ? "YouTube" : m.youtube ? `YouTube ${m.youtube}/${m.videos}` : null,
      n === m.videos ? t("srcFile") : n ? `${t("srcFile")} ${n}/${m.videos}` : null].filter(Boolean).join(" · ");
    td.replaceChildren(parts || (found ? "–" : el("span", { class: "spinner" })));
  });
  showVideo(null);
  tb.replaceChildren(...cells.map(([m, video]) => el("tr", { onclick: () => { location.search = `?m=${m.match_id}`; } },
    el("td", {}, m.date), el("td", {}, m.opponent),
    el("td", {}, m.sets.map((s) => s.join("–")).join("  ")),
    el("td", {}, `${m.logged_rallies} / ${m.expected_rallies}`),
    el("td", {}, `${m.tagged}${m.lineups ? ` · ${m.lineups} ✓6` : ""}`,
      m.has_ai ? el("div", { class: "small muted" }, t("aiCol", { h: m.ai_high, l: m.ai_low, o: m.todo })) : ""),
    video)));
  api("/api/videos").catch(() => ({})).then(showVideo);
}

/* ---------------- rotation tracking ---------------- */
// Per set: walk logged rallies in order from the starting six. Rotate when we
// win a rally on their serve. Stops at the first gap in the rally log.
// The set's starting six: one entered here, else the team sheet's, else an AI one with high confidence.
function lineupFor(set) {
  const own = S.state.lineups[String(set)] || S.sheet.lineups[String(set)];
  if (own) return own;
  const ai = S.ai.lineups[String(set)];
  return ai?.confidence === "high" ? ai : null;
}
// Substitutions entered here, plus the team sheet's (same rule as tag_compile.with_sheet).
function subsFor(set) {
  const own = Object.values(S.state.subs).filter((s) => s.set === set);
  if (S.state.lineups[String(set)]) return own;
  return own.concat(Object.values(S.sheet.subs).filter((s) => s.set === set
    && !own.some((o) => o.out === s.out && o.in === s.in)));
}
function rotationFor(set) {
  const lineup = lineupFor(set);
  if (!lineup) return {};
  const named = (r) => S.state.rallies[key(r)]?.server;
  const out = rotations(lineup, subsFor(set), S.rows.filter((r) => r.set === set), named);
  for (const x of Object.values(out)) x.label = LABEL_BY_SETTER_ZONE[x.zones.indexOf(lineup.setter) + 1] ?? null;
  return out;
}
// Who served each rally: from the score log, else who won the rally before, else the line-up's first server.
function fillServing() {
  S.rows.forEach((r, i) => { r.serving = servingOf(r, S.rows[i - 1], lineupFor(r.set)?.first_server); });
}

/* ---------------- rally timing ---------------- */
function anchor(r) {
  for (const k of ["t_score_change", "t_end"]) if (r[k] !== "" && r[k] != null) return Number(r[k]);
  return null;
}
function window_(i) {
  const r = S.rows[i];
  const tag = S.state.rallies[key(r)];
  const a = anchor(r) ?? interpolate(i);
  if (a == null) return null;
  const prev = S.rows[i - 1];
  let start = a - 25;
  if (prev && prev.set === r.set && prev.video_id === r.video_id && prev.rally === r.rally - 1) {
    const pa = anchor(prev) ?? interpolate(i - 1);
    if (pa != null && pa < a) start = Math.max(pa + 1, a - 45);
  }
  if (tag?.t_serve != null) start = Math.min(start, tag.t_serve - 3);
  return { start: Math.max(0, start), end: a + 2 };
}
const RALLY_SECONDS = 30; // typical time from one score change to the next
// Estimate the score-change time of a rally without one: between the nearest timed
// rallies of the same set and video part, or 30 s per rally from one side
// (e.g. rally 1 of a set, whose first score change was not recorded).
function interpolate(i) {
  const r = S.rows[i];
  const same = (x) => x.set === r.set && x.video_id === r.video_id && anchor(x) != null;
  let lo = i - 1, hi = i + 1;
  while (lo >= 0 && S.rows[lo].set === r.set && !same(S.rows[lo])) lo--;
  while (hi < S.rows.length && S.rows[hi].set === r.set && !same(S.rows[hi])) hi++;
  const L = lo >= 0 && same(S.rows[lo]) ? S.rows[lo] : null;
  const H = hi < S.rows.length && same(S.rows[hi]) ? S.rows[hi] : null;
  if (L && H) return anchor(L) + ((anchor(H) - anchor(L)) * (r.rally - L.rally)) / (H.rally - L.rally);
  if (H) return Math.max(0, anchor(H) - RALLY_SECONDS * (H.rally - r.rally));
  if (L) return anchor(L) + RALLY_SECONDS * (r.rally - L.rally);
  return null;
}

/* ---------------- outcomes ---------------- */
function actorOf(outcome, winner) {
  if (EARNED.includes(outcome)) return winner;
  return winner === "us" ? "them" : "us";
}
function playerRole(outcome, actor) {
  if (actor === "us") {
    return { ace: "serve", serve_error: "serve", kill: "attack", block: "block", attack_error: "attack", reception_error: "reception" }[outcome] || null;
  }
  return { ace: "reception_opt", block: "attack_opt" }[outcome] || null;
}
function outcomeOptions(r) {
  const loser = r.winner === "us" ? "them" : "us";
  const list = [];
  for (const o of [...EARNED, ...ERRORS]) {
    const actor = actorOf(o, r.winner);
    if (r.serving !== "unknown") {
      if ((o === "ace" || o === "serve_error") && r.serving !== actor) continue;
      if (o === "reception_error" && r.serving === actor) continue;
    }
    list.push({ o, actor });
  }
  void loser;
  return list.map((x, i) => ({ ...x, key: KEYS[i] }));
}
function outcomeLabel(o, actor) {
  return `${actor === "us" ? t("our") : t("their")} ${t("o_" + o)}`;
}

/* details:start */
// Optional details of a rally (scripts/rally_details.py has the format). Which fields a
// person sees follows from what they already chose, and only those are saved.
const ATTACK_ENDINGS = ["kill", "attack_error", "block"], SERVE_ENDINGS = ["ace", "serve_error"];
const SERVE_TYPES = ["float", "force"], RECEIVED = ["positive", "difficult", "overpass"], MISSES = ["net", "out"];
const ATTACK_TYPES = ["spike", "tip", "setter_dump", "free_ball"], ATTACK_FROM = ["left", "middle", "right", "back"];
const POSITIONS = ["setter", "outside", "middle", "opposite", "libero"];
// Who made the attack that ended the rally, or null when no attack did.
function endSide(outcome, winner) {
  if (!ATTACK_ENDINGS.includes(outcome)) return null;
  const other = winner === "us" ? "them" : "us";
  return outcome === "kill" ? winner : other;
}
// The fields that make sense for one attack. ended: the outcome when it ended the rally, else null.
function attackFields(side, a, ended) {
  const list = ["type"];
  if (a.type !== "setter_dump") list.push("from");
  if (ended === "attack_error") list.push("miss");
  if (side === "us" && touchesOf(a) === 3 && a.type !== "setter_dump") list.push("setter");
  list.push("touches");
  if (side === "them" && (!ended || ended === "kill")) list.push("block_touch", "dig");
  if (side === "them" && ended === "kill") list.push("undefended");
  if (side === "us" && !ended) list.push("player", "cover");
  return list;
}
// Three touches unless somebody says otherwise; a setter dump is the second touch.
const touchesOf = (a) => a.touches ?? (a.type === "setter_dump" ? 2 : 3);
// undefined: not chosen yet, so our setter; null: cleared by hand.
const setterOf = (a, setter) => (a.setter === undefined ? setter ?? null : a.setter);
function attackToSave(side, a, ended, player, setter) {
  const fields = attackFields(side, a, ended), out = {};
  for (const k of fields) if (a[k] != null) out[k] = a[k];
  out.touches = touchesOf(a);
  delete out.setter;
  const by = fields.includes("setter") ? setterOf(a, setter) : null;
  if (by != null && by !== player) out.setter = by;
  return out;
}
// What a save stores, or null. d: the draft. setter: our setter when on court.
function detailsToSave(d, r, setter) {
  const x = d.details || {}, out = {}, serveEnded = SERVE_ENDINGS.includes(d.outcome);
  const serve = {};
  if (x.serve?.type) serve.type = x.serve.type;
  if (x.serve?.zone && d.outcome !== "serve_error") serve.zone = x.serve.zone;
  if (x.serve?.miss && d.outcome === "serve_error") serve.miss = x.serve.miss;
  if (Object.keys(serve).length) {
    if (r.logged === "unknown" && !serveEnded && r.serving !== "unknown") serve.side = r.serving;  // the log does not say whose serve it was
    out.serve = serve;
  }
  if (serveEnded) return Object.keys(out).length ? out : null;
  if (x.received && r.serving === "us") out.received = x.received;
  if (out.received === "overpass" && x.received_dig) out.received_dig = x.received_dig;
  const side = endSide(d.outcome, r.winner);
  if (side) out.end = attackToSave(side, x.end || {}, d.outcome, side === "us" ? d.player : null, setter);
  const rows = (x.attacks || []).map((a) => ({ side: a.side, ...attackToSave(a.side, a, null, a.player, setter) }));
  if (rows.length) out.attacks = rows;
  if (x.all_attacks) out.all_attacks = true;
  return Object.keys(out).length ? out : null;
}
// Attacks are noted while the rally runs. Once its result is known, the last one is the attack that ended it, if
// the right team made it and nobody kept that ball up. Returns { end, player, attacks } or null.
function foldLast(attacks, outcome, winner) {
  const side = endSide(outcome, winner), last = attacks?.[attacks.length - 1];
  if (!side || !last || last.side !== side || last.cover || last.dig?.grade) return null;
  if (outcome !== "kill" && (last.dig || last.block_touch)) return null;  // touched by us, so not the ball that they lost
  const { side: _, player, ...end } = last;
  return { side, end, player: side === "us" ? player ?? null : null, attacks: attacks.slice(0, -1) };
}
// The way back, when the result is taken away or changes.
function unfold(attacks, side, end, player) {
  const { miss: _, undefended: __, ...rest } = end || {};
  return [...(attacks || []), { side, ...(side === "us" ? { player } : {}), ...rest }];
}
// What a draft holds, to tell whether somebody changed it.
function essence(d) {
  const strip = (v) => {
    if (typeof v !== "object" || v === null) return v;
    const kept = Object.entries(v).map(([k, x]) => [k, strip(x)])
      .filter(([k, x]) => (k === "setter" ? x !== undefined : x != null && x !== false));  // setter null: removed by hand
    return kept.length ? (Array.isArray(v) ? kept.map(([, x]) => x) : Object.fromEntries(kept)) : undefined;
  };
  const x = d.details;
  return JSON.stringify(strip(x?.received_dig && x.received !== "overpass" ? { ...d, details: { ...x, received_dig: null } } : d)) ?? "";
}
// Who probably attacked next: the receiving team first, then the other one, except after a block we covered.
function nextSide(rows, serving, received) {
  const last = rows[rows.length - 1];
  if (last) return last.cover ? last.side : last.side === "us" ? "them" : "us";
  if (serving === "us") return received === "overpass" ? "us" : "them";
  return serving === "them" ? "us" : "them";
}
// The camera stands behind us, so the opponent's left is the right of the picture. Stored: their own left.
const asSeen = (side, from) => (side === "them" ? { left: "right", right: "left" }[from] || from : from);
// Zones of the receiving court, row by row, as seen on the video.
const zonesAsSeen = (receiving) => (receiving === "us" ? [4, 3, 2, 5, 6, 1] : [1, 6, 5, 2, 3, 4]);
// Positions from the starting sixes (same rule as rally_details.positions_from).
const SERVICE_ORDER = ["setter", "outside", "middle", "opposite", "outside", "middle"];
function positionsFrom(lineups, subs) {
  const found = {};
  for (const ev of lineups) {
    const at = ev.zones.indexOf(ev.setter), here = {};
    SERVICE_ORDER.forEach((name, i) => { here[ev.zones[(at + i) % 6]] = name; });
    if (ev.libero_for != null && here[ev.libero_for] !== "middle") continue;
    for (const s of subs.filter((x) => x.set === ev.set).sort((a, b) => a.before_rally - b.before_rally)) {
      if (here[s.out]) here[s.in] ??= here[s.out];
    }
    if (ev.libero != null) here[ev.libero] = "libero";
    for (const [shirt, name] of Object.entries(here)) (found[shirt] ||= new Set()).add(name);
  }
  return Object.fromEntries(Object.entries(found).filter(([, v]) => v.size === 1).map(([k, v]) => [k, [...v][0]]));
}
// The libero plays for the two middles while they are in the back row (same rule as team_sheet.states):
// for the player named in the line-up and the one opposite, or else for the middles by the usual order.
function coveredByLibero(lineup) {
  if (lineup.libero == null) return [];
  const z = lineup.zones, at = lineup.libero_for != null ? z.indexOf(lineup.libero_for) : (z.indexOf(lineup.setter) + 2) % 6;
  return [z[at], z[(at + 3) % 6]];
}
// Whom the libero replaces now, or null. A middle who serves (or may be serving) stays on.
function liberoReplaces(zones, covered, serving) {
  const at = [0, 5, 4].find((i) => covered.includes(zones[i]) && !(i === 0 && serving !== "them"));
  return at === undefined ? null : zones[at];
}
// The winner of a rally serves the next one. r.logged: what the score log says.
function servingOf(r, before, firstServer) {
  if (r.logged !== "unknown") return r.logged;
  if (before && before.set === r.set && before.rally === r.rally - 1) return before.winner;
  return r.rally === 1 && firstServer ? firstServer : "unknown";
}
// How often we won the serve back (and rotated) in rallies the log misses, or null when the score leaves more than
// one answer. last: who won the rally before them; next: who served after them.
function sideOutsMissed(last, us, them, next) {
  if (us < 0 || them < 0 || us + them > 12) return null;
  const found = new Set();
  (function walk(won, u, t, n) {
    if (!u && !t) { if (next === "unknown" || won === next) found.add(n); return; }
    if (u) walk("us", u - 1, t, n + (won === "them" ? 1 : 0));
    if (t) walk("them", u, t - 1, n);
  })(last, us, them, 0);
  return found.size === 1 ? [...found][0] : null;
}
// Where we stood in each rally of a set, from the starting six, the score and the substitutions. Unknown after missing
// rallies that the score does not explain, until somebody names our server. named(r): the server a person gave.
function rotations(lineup, subs, rows, named) {
  const out = {}, turn = (z) => z.slice(1).concat(z[0]);
  let zones = lineup.zones.slice(), covered = coveredByLibero(lineup), known = true;
  let prev = { rally: 0, winner: lineup.first_server, us: 0, them: 0 };
  for (const r of rows) {
    const missing = r.rally - prev.rally - 1;
    if (missing > 0 && known) {
      const us = Number(r.score_us_before) - prev.us, them = Number(r.score_them_before) - prev.them;
      const n = us + them === missing ? sideOutsMissed(prev.winner, us, them, r.serving) : null;
      if (n == null) known = false; else for (let i = 0; i < n; i++) zones = turn(zones);
    }
    for (const sb of subs.filter((x) => x.before_rally > prev.rally && x.before_rally <= r.rally).sort((a, b) => a.before_rally - b.before_rally)) {
      zones = zones.map((p) => (p === sb.out ? sb.in : p));
      covered = covered.map((p) => (p === sb.out ? sb.in : p));
    }
    if (!known && r.serving === "us" && zones.includes(named(r))) {
      while (zones[0] !== named(r)) zones = turn(zones);
      known = true;
    }
    if (known) {
      const away = liberoReplaces(zones, covered, r.serving);
      out[r.rally] = {
        libero: away == null ? null : { in: lineup.libero, out: away },
        onCourt: zones.map((p) => (p === away ? lineup.libero : p)),
        setter: zones.includes(lineup.setter) ? lineup.setter : null,
        zones, server: r.serving === "us" ? zones[0] : null,
      };
      if (r.winner === "us" && r.serving === "unknown") known = false;  // perhaps a side-out, perhaps not
      if (r.winner === "us" && r.serving === "them") zones = turn(zones);
    }
    prev = { rally: r.rally, winner: r.winner, us: Number(r.score_us_after), them: Number(r.score_them_after) };
  }
  return out;
}
/* details:end */

/* ---------------- AI pre-tags ---------------- */
// human: a person tagged it. ai: AI high confidence, counts as done. verify: AI low.
// todo: nothing yet (red). A person's tag always wins over the AI's.
// The AI's tag for a rally, unless a person cleared the rally (rejecting it).
const aiFor = (r) => (S.state.cleared?.[key(r)] ? null : S.ai.rallies[key(r)]);
function statusOf(r) {
  if (S.state.rallies[key(r)]) return "human";
  const ai = aiFor(r);
  return ai ? (ai.confidence === "high" ? "ai" : "verify") : "todo";
}
const needsYou = (r) => ["verify", "todo"].includes(statusOf(r));
function nextNeedingYou() {
  for (let n = 1; n <= S.rows.length; n++) {
    const i = (S.idx + n) % S.rows.length;
    if (needsYou(S.rows[i])) return go(i);
  }
}
const AI_KEYS = ["source", "confidence", "doubts", "model", "at"];
function doubtsText(doubts) {
  return (doubts || []).map((x) => `${t("df_" + x.field)}: ${x.note}`).join("; ");
}

/* ---------------- current rally ---------------- */
function cur() { return S.rows[S.idx]; }
function loadDraft() {
  fillServing();
  const r = cur();
  const saved = S.state.rallies[key(r)] || aiFor(r);
  S.draft = saved ? JSON.parse(JSON.stringify(saved)) : {
    type: "rally", set: r.set, rally: r.rally, outcome: null, player: null, server: null,
    reception: null, t_serve: null, t_end: null, unsure: false,
  };
  for (const k of AI_KEYS) delete S.draft[k];
  S.draft.details ||= {};
  // A setter somebody removed stays removed; otherwise ours is filled in.
  if (S.state.rallies[key(r)]?.details) {
    for (const a of [S.draft.details.end, ...(S.draft.details.attacks || [])]) if (a && a.setter === undefined) a.setter = null;
  }
  S.row = "end";
  S.draft.unsure = !!S.draft.unsure;
  const rot = rotationFor(r.set)[r.rally];
  // Our server follows from the rotation, also when an AI or an earlier tag left the server out.
  S.suggested = null;  // the server that the page filled in, as long as nobody chose another
  if (S.draft.server == null) {
    const ours = S.draft.outcome && playerRole(S.draft.outcome, actorOf(S.draft.outcome, r.winner)) === "serve";
    const ended = ours ? S.draft.player : null;
    S.draft.server = ended ?? rot?.server ?? null;
    if (ended == null) S.suggested = S.draft.server;
  }
  S.typed = "";
  S.target = "player";
  S.open = null;
  S.live = false; S.folded = S.parked = S.stamped = null;
  S.clean = essence(S.draft);
  const kept = S.unsaved[key(r)];
  if (kept) {
    const suggested = S.suggested;
    Object.assign(S, structuredClone(kept));
    // A new line-up or substitution changes the suggestion, never what a person chose or removed.
    if (S.draft.server === S.suggested) S.draft.server = S.suggested = suggested;
  }
}
const snapshot = () => structuredClone({ draft: S.draft, live: S.live, folded: S.folded, parked: S.parked, stamped: S.stamped, row: S.row, suggested: S.suggested });
const dirty = () => essence(S.draft) !== S.clean;
// Leaving a rally, or reloading it after a new line-up, keeps what was entered but not saved.
function keepDraft() {
  if (!S.draft) return;
  const k = key(cur());
  if (dirty()) S.unsaved[k] = snapshot();
  else delete S.unsaved[k];
}
function targetsFor(r, d) {
  const list = [];
  const role = d.outcome ? playerRole(d.outcome, actorOf(d.outcome, r.winner)) : null;
  if (role && !(role === "serve")) list.push("player");
  // Our ace or serve error shows we served even when the published log doesn't know.
  const weServed = r.serving === "us" || (r.serving === "unknown" && role === "serve");
  if (weServed) list.push("server");
  if (r.serving === "them" && !(d.outcome === "ace") && !(d.outcome === "reception_error" && actorOf(d.outcome, r.winner) === "us")
      && !(d.outcome === "serve_error")) list.push("receiver");
  return list;
}
/* ---------------- optional details ---------------- */
// S.target can also name a number inside the details: "end.setter", "0.dig" (row 0 of the earlier attacks).
const isDetail = (target) => target.includes(".");
function attackAt(row) {
  const x = S.draft.details;
  return row === "end" ? (x.end ||= {}) : x.attacks?.[row];
}
function sideOf(row) { return row === "end" ? endSide(S.draft.outcome, cur().winner) : attackAt(row)?.side; }
const ourSetter = () => rotationFor(cur().set)[cur().rally]?.setter ?? null;
function detailTarget(target) {
  if (target === "received.dig") {  // who of us played their pass that came straight back
    const x = S.draft.details;
    return { valid: x.received === "overpass" && cur().serving === "us" && !SERVE_ENDINGS.includes(S.draft.outcome), row: S.row, field: "dig", get: () => x.received_dig?.player ?? null,
      set(n) { if (n == null) delete x.received_dig; else x.received_dig = { ...x.received_dig, player: n }; } };
  }
  const [row, field] = target.split("."), id = row === "end" ? "end" : Number(row), a = attackAt(id), nested = ["dig", "block_touch", "cover"].includes(field);
  const valid = !!a && (id === "end" || S.row === id && canHaveEarlier()) && !!sideOf(id) && attackFields(sideOf(id), a, id === "end" ? S.draft.outcome : null).includes(field);
  return {
    valid, row: id, field,
    get: () => (nested ? a[field]?.player : field === "setter" ? setterOf(a, ourSetter()) : a[field]) ?? null,
    set(n) {
      if (nested) {
        if (n == null) delete a[field]; else a[field] = { ...a[field], player: n };
        if (field === "dig" && n != null) delete a.undefended;
      } else a[field] = n;
    },
  };
}
function pick(obj, field, value) { obj[field] = obj[field] === value ? undefined : value; renderRally(); }
const cycle = (list, value) => list[list.indexOf(value) + 1];  // after the last one: nothing chosen
function chooseType(row, type) {
  const a = attackAt(row);
  S.row = row;
  a.type = a.type === type ? undefined : type;
  delete a.touches;  // back to what is usual for this type
  // A setter dump is made by the setter.
  if (a.type === "setter_dump" && sideOf(row) === "us") {
    const who = row === "end" ? S.draft : a;
    if (who.player == null && (row !== "end" || S.draft.outcome !== "block")) who.player = ourSetter();
  }
  renderRally();
}
function addAttack() {
  const x = S.draft.details, r = cur();
  if (!canHaveEarlier()) return;
  const rows = (x.attacks ||= []);
  if (rows.length >= 30) return;
  rows.push({ side: nextSide(rows, r.serving, x.received) });
  S.row = rows.length - 1;
  S.live ||= !S.draft.outcome;
  askRow(S.row);
  renderRally();
  $("#attackRows .open")?.scrollIntoView({ block: "nearest" });
  placeNumbers();
}
const canHaveEarlier = () => !SERVE_ENDINGS.includes(S.draft.outcome);

function group(label, title, ...kids) {
  return el("div", { class: "group", title }, label ? el("span", { class: "muted small" }, label) : null, ...kids);
}
function choice(label, values, value, onPick, prefix, { keys, title } = {}) {
  return group(label, title, el("div", { class: "seg" }, ...values.map((v, i) => el("button", {
    class: `btn${v === value ? " on" : ""}`, "aria-pressed": String(v === value), onclick: () => onPick(v),
  }, keys ? el("span", { class: "kbd" }, keys[i]) : null, t(prefix + v)))));
}
/* ---------------- choosing a player ---------------- */
// A button per player; the shirt numbers open next to the one that was clicked. S.target is the field
// that typed digits fill. S.open: null, "click" (right under the button), "row" (under its whole row)
// or "ask": opened by the page because this number comes next, and only while it is empty.
function fieldFor(target) {
  if (isDetail(target)) return detailTarget(target);
  const r = cur(), d = S.draft;
  const role = d.outcome ? playerRole(d.outcome, actorOf(d.outcome, r.winner)) : null;
  const valid = targetsFor(r, d).includes(target);
  if (target === "player" && role?.startsWith("reception")) {
    return { valid, get: () => d.player ?? d.reception?.player ?? null, set(n) { d.player = n; if (d.reception) d.reception.player = n; } };
  }
  if (target === "receiver") {
    return { valid, get: () => d.reception?.player ?? null, set(n) { d.reception = { player: n, grade: d.reception?.grade || "positive" }; } };
  }
  if (target === "server" || role === "serve") {
    return { valid, get: () => d.server ?? null, set(n) { d.server = n; S.suggested = false; if (role === "serve") d.player = n; } };
  }
  return { valid, get: () => d.player ?? null, set(n) { d.player = n; } };
}
// The rules, and the compiler: a libero neither serves nor blocks.
function notForLibero(target) {
  const d = S.draft, role = d.outcome ? playerRole(d.outcome, actorOf(d.outcome, cur().winner)) : null;
  return target === "server" || target.endsWith(".block_touch") || target === "player" && role === "block";
}
function ask(target) { S.target = target; S.open = "ask"; S.typed = ""; }
const askReturned = () => { if (S.draft.details.received === "overpass") ask("received.dig"); else S.open = null; };
const askRow = (i) => ask(`${i}.${attackAt(i).side === "us" ? "player" : "dig"}`);
function numberButton(target, label, doubt) {
  const n = fieldFor(target).get(), open = !!S.open && S.target === target;
  return el("button", {
    class: `btn target${open ? " on" : ""}${doubt ? " doubt" : ""}`, "data-target": target, "aria-expanded": String(open),
    onclick: () => {
      if (isDetail(target)) S.row = detailTarget(target).row;
      S.open = open ? null : "click"; S.target = target; S.typed = ""; renderRally();
    },
  }, `${label} `, el("b", {}, n != null ? `#${n}` : "–"));
}
function renderNumbers() {
  const box = $("#numbers"), at = S.open ? $(`[data-target="${S.target}"]`) : null;
  box.hidden = !at;
  if (!at) { S.shown = S.open = null; S.typed = ""; return; }
  const onCourt = new Set(rotationFor(cur().set)[cur().rally]?.onCourt || []), roster = S.match.roster;
  const all = roster ? roster.numbers : [...onCourt], liberos = new Set(roster?.liberos || []), value = fieldFor(S.target).get();
  const noLibero = notForLibero(S.target);
  const here = all.filter((n) => onCourt.has(n)), rest = all.filter((n) => !onCourt.has(n));
  const pad = (label, list) => (list.length ? [el("span", { class: "muted small" }, label),
    el("div", { class: "numpad" }, ...list.map((n) => el("button", {
      class: `btn num${liberos.has(n) ? " libero" : ""}${onCourt.has(n) ? " oncourt" : ""}${value === n ? " on" : ""}`,
      disabled: noLibero && liberos.has(n), title: noLibero && liberos.has(n) ? t("liberoBlock") : null, onclick: () => setNumber(n),
    }, String(n))))] : []);
  const label = at.firstChild.textContent.trim();
  box.setAttribute("aria-label", label);
  box.replaceChildren(
    el("div", { class: "numbers-head" }, el("b", {}, label), S.typed ? el("span", {}, `${t("typeNumber")}${S.typed} ⏎`) : "",
      el("button", { class: "btn small", onclick: () => setNumber(null) }, t("noPlayer"))),
    ...pad(t("onCourt"), here), ...pad(here.length ? t("offCourt") : "", rest));
  placeNumbers();
  const now_ = `${S.idx} ${S.target}`;
  if (S.shown !== now_) box.scrollIntoView({ block: "nearest" });  // once, when it opens
  S.shown = now_;
}
const rowOf = (button) => button.closest(".flow-row");
function placeNumbers() {
  const box = $("#numbers"), at = S.open ? $(`[data-target="${S.target}"]`) : null;
  if (!at || box.hidden) return;
  const panel = box.offsetParent.getBoundingClientRect(), b = at.getBoundingClientRect(), row = rowOf(at).getBoundingClientRect();
  // Under the button, or over its row when there is no room (a row of many lines, on a phone: over the button).
  const under = (S.open === "click" ? b : row).bottom + 6;
  const over = (S.open === "click" && row.height > 100 ? b : row).top - 6 - box.offsetHeight;
  const scroller = $(".entry").getBoundingClientRect();
  const video = $(".video-wrap"), stuck = getComputedStyle(video).position === "sticky" ? video.getBoundingClientRect().bottom : 0;
  const top = Math.max(0, stuck, scroller.top), bottom = Math.min(innerHeight, scroller.bottom) - parseFloat(getComputedStyle(box).scrollMarginBottom);
  const y = under + box.offsetHeight > bottom && over >= top ? over : under;
  box.style.top = `${y - panel.top}px`;
  box.style.left = `${Math.max(8, Math.min(b.left - panel.left, panel.width - box.offsetWidth - 8))}px`;
}
// A click elsewhere in the rally's fields closes the numbers. The video does not: people replay it to read a
// shirt. Neither does the same row, as long as its number is still missing.
function closeNumbers(e) {
  if (!S.open || e.target.closest("#numbers, [data-target], .video-wrap, .seek, .transport, .marks, dialog")) return;
  const at = $(`[data-target="${S.target}"]`);
  if (at && rowOf(at).contains(e.target) && fieldFor(S.target).get() == null) return;
  // Only hidden here: a new render now would take away the button that this click is for.
  S.open = null; S.typed = "";
  $("#numbers").hidden = true;
  at?.classList.remove("on");
  at?.setAttribute("aria-expanded", "false");
}
function attackControls(row) {
  const a = attackAt(row), side = sideOf(row), ended = row === "end" ? S.draft.outcome : null;
  const fields = new Set(attackFields(side, a, ended)), active = S.row === row, out = [];
  const has = (k) => fields.has(k);
  if (has("player")) out.push(numberButton(`${row}.player`, t("p_attack")));
  if (has("setter")) out.push(numberButton(`${row}.setter`, t("setBy")));
  out.push(choice(null, ATTACK_TYPES, a.type, (v) => chooseType(row, v), "at_", { keys: active ? ["Z", "X", "C", "V"] : null }));
  if (has("from")) {
    out.push(choice(t("from"), ATTACK_FROM, asSeen(side, a.from), (v) => { S.row = row; pick(a, "from", asSeen(side, v)); }, "fr_", { title: t("fromTip") }));
  }
  if (has("miss")) out.push(choice(t("miss"), MISSES, a.miss, (v) => { S.row = row; pick(a, "miss", v); }, "ms_"));
  out.push(el("button", { class: `btn small${a.touches ? " chosen" : ""}`, title: t("touchesTip"),
    onclick: () => { S.row = row; a.touches = touchesOf(a) === 1 ? 3 : touchesOf(a) - 1; renderRally(); } }, t(`touches${touchesOf(a)}`)));
  if (has("block_touch")) out.push(numberButton(`${row}.block_touch`, t("blockTouch")));
  if (has("dig")) {
    out.push(numberButton(`${row}.dig`, t(ended ? "digLost" : "digBy")));
    if (!ended && a.dig) out.push(choice(null, ["controlled", "difficult"], a.dig.grade, (v) => { S.row = row; pick(a.dig, "grade", v); }, "dg_"));
  }
  if (has("undefended") && !a.dig) {
    out.push(el("button", { class: `btn small${a.undefended ? " on" : ""}`, "aria-pressed": String(!!a.undefended),
      onclick: () => { S.row = row; pick(a, "undefended", true); } }, t("undefended")));
  }
  if (has("cover")) out.push(numberButton(`${row}.cover`, t("covered")));
  return out;
}
function attackSummary(a) {
  const bits = [a.player != null && a.side === "us" ? `#${a.player}` : null, a.type && t("at_" + a.type),
    a.from && t("fr_" + asSeen(a.side, a.from)),
    a.side === "us" && attackFields("us", a, null).includes("setter") && setterOf(a, ourSetter()) != null ? `${t("setBy")} #${setterOf(a, ourSetter())}` : null, a.dig?.player != null ? `${t("digBy")} #${a.dig.player}` : null,
    a.cover?.player != null ? `${t("covered")} #${a.cover.player}` : null];
  return bits.filter(Boolean).join(" · ") || "…";
}
// One line of the rally, in the order of the game: a name on the left, its fields on the right.
function flowRow(node, side, name, kids) {
  node.hidden = !kids;
  node.className = `flow-row ${side || ""}`;
  node.replaceChildren(...(kids ? [el("div", { class: "flow-name" }, name), el("div", { class: "details" }, ...kids)] : []));
}
function renderFlow(r, d, buttons) {
  const x = d.details, other = { us: "them", them: "us" };
  // 1. The serve. Who served comes from the score log, or from how the point ended.
  const serving = r.serving !== "unknown" ? r.serving : SERVE_ENDINGS.includes(d.outcome) ? actorOf(d.outcome, r.winner) : null;
  const serve = (x.serve ||= {}), receiving = other[serving];
  flowRow($("#serveRow"), serving, t(serving === "us" ? "serveOurs" : "serveTheirs"), serving && [
    ...buttons.serve,
    choice(null, SERVE_TYPES, serve.type, (v) => pick(serve, "type", v), "st_"),
    d.outcome === "serve_error" ? choice(t("miss"), MISSES, serve.miss, (v) => pick(serve, "miss", v), "ms_")
      : group(t("zoneWhere"), null, el("div", { class: `mini-court ${receiving}` }, ...zonesAsSeen(receiving).map((z) => el("button", {
        class: serve.zone === z ? "on" : "", title: t("zoneTip", { z }), "aria-label": t("zoneTip", { z }), "aria-pressed": String(serve.zone === z),
        onclick: () => pick(serve, "zone", z),
      }, String(z))))),
  ]);

  // 2. The reception. No grade when the pass (or an ace) ended the rally: that says it.
  const passEnded = buttons.reception.length && buttons.reception[0].dataset.target === "player", g = d.reception?.grade;
  const reception = !serving || d.outcome === "serve_error" ? null
    : serving === "them" ? [...buttons.reception, passEnded ? "" : choice(null, GRADES, g, (v) => {
      d.reception = v === g ? null : { player: d.reception?.player ?? null, grade: v };
      if (d.reception) ask("receiver"); else S.open = null;
      renderRally();
    }, "g_")]
      : d.outcome === "ace" ? null : [
        choice(null, RECEIVED, x.received, (v) => { x.received = x.received === v ? undefined : v; askReturned(); renderRally(); }, "rc_"),
        ...(x.received === "overpass" ? [numberButton("received.dig", t("digBy")),
          x.received_dig ? choice(null, ["controlled", "difficult"], x.received_dig.grade, (v) => pick(x.received_dig, "grade", v), "dg_") : ""] : [])];
  flowRow($("#receptionRow"), receiving, t(receiving === "us" ? "weReceived" : "theyReceived"), reception);

  // 3. The attacks, first to last. One is open at a time.
  const rows = canHaveEarlier() ? x.attacks || [] : [], next = nextSide(rows, r.serving, x.received);
  const side = endSide(d.outcome, r.winner), names = { us: "attackOurs", them: "attackTheirs" };
  $("#attackRows").replaceChildren(...rows.map((a, i) => {
    const open = S.row === i;
    return el("li", { class: `flow-row ${a.side}${open ? " open" : ""}` },
      el("button", { class: "flow-name", title: t("sideTip"), onclick: () => {
        rows[i] = { side: other[a.side], type: a.type, touches: a.touches };
        S.row = i; askRow(i); renderRally();
      } }, `${i + 1}. ${t(names[a.side])} `, el("span", { class: "swap-side" }, "⇄")),
      open ? el("div", { class: "details" }, ...attackControls(i))
        : el("button", { class: "summary", onclick: () => { S.row = i; askRow(i); renderRally(); } }, attackSummary(a)),
      el("button", { class: "remove", title: t("removeRow"), "aria-label": t("removeRow"),
        onclick: () => { rows.splice(i, 1); S.row = "end"; S.target = "player"; S.open = null; renderRally(); } }, "×"));
  }));
  flowRow($("#addRow"), "", "", canHaveEarlier() && [
    el("button", { class: `btn add ${next}`, onclick: addAttack }, el("span", { class: "kbd" }, "K"), t(next === "us" ? "addOurs" : "addTheirs")),
    rows.length || side ? el("label", { class: "chk", title: t("allTip") },
      el("input", { type: "checkbox", checked: !!x.all_attacks, onchange: (e) => { x.all_attacks = e.target.checked || undefined; e.target.blur(); renderRally(); } }),
      `${t("allListed")} (O)`) : "",
  ]);

  // 4. How it ended, and the attack that ended it.
  const outcomes = (list, ...more) => el("div", { class: "outcomes" }, ...list.map((o) => el("button", {
    class: `btn outcome${d.outcome === o.o ? " on" : ""}`, title: outcomeLabel(o.o, o.actor), "aria-pressed": String(d.outcome === o.o),
    onclick: () => chooseOutcome(o.o),
  }, el("span", { class: "kbd" }, o.key), t((EARNED.includes(o.o) ? "o_" : "e_") + o.o))), ...more);
  const all = outcomeOptions(r), earned = all.filter((o) => EARNED.includes(o.o)), errors = all.filter((o) => !EARNED.includes(o.o));
  flowRow($("#endRow"), r.winner, t("rallyEnd"), [
    el("span", { class: "muted small" }, t(r.winner === "us" ? "wonUs" : "wonThem")), outcomes(earned, ...buttons.other),
    el("span", { class: "muted small" }, t(r.winner === "us" ? "errorThem" : "errorUs")), outcomes(errors),
  ]);
  flowRow($("#endAttack"), side, side && `${rows.length + 1}. ${t(names[side])}`, side && [...buttons.end, ...attackControls("end")]);
}

function setNumber(n) {
  const roster = S.match.roster;
  if (n != null && roster && !roster.numbers.includes(n)) {
    warn(`#${n} ${t("notOnRoster")}`); return;
  }
  const x = fieldFor(S.target);
  if (notForLibero(S.target) && roster?.liberos.includes(n)) { warn(t("liberoBlock")); return; }
  x.set(n);
  S.typed = "";
  S.open = null;
  renderRally();
}

async function saveRally(advance = true) {
  const d = S.draft;
  if (!d.outcome) {
    if (dirty()) warn(t("needOutcome")); else if (advance) go(S.idx + 1);
    return;
  }
  const r = cur();
  const role = playerRole(d.outcome, actorOf(d.outcome, r.winner));
  if (role?.startsWith("reception")) {  // the pass that lost the point
    d.player = fieldFor("player").get();
    d.reception = d.reception && d.player != null ? { player: d.player, grade: "error" } : null;
  }
  const ev = {
    type: "rally", set: r.set, rally: r.rally, outcome: d.outcome,
    player: role ? d.player : null,
    server: r.serving === "us" || role === "serve" ? d.server : null,
    reception: r.serving === "them" && d.reception?.player != null ? d.reception : null,
    t_serve: d.t_serve, t_end: d.t_end, unsure: !!d.unsure,
  };
  const details = detailsToSave(d, r, ourSetter());
  if (details) ev.details = details;
  if (ev.t_serve != null && ev.t_end != null && ev.t_serve > ev.t_end) ev.t_serve = null;
  if (role === "serve") ev.player = ev.server = d.server ?? d.player;
  const recEnds = (d.outcome === "reception_error" && actorOf(d.outcome, r.winner) === "us")
    || (d.outcome === "ace" && actorOf(d.outcome, r.winner) === "them");
  if (ev.reception?.grade === "error" && !recEnds) { warn(t("recConflict")); return; }
  // Optimistic: move on now. A failed save rolls back only if it is still the
  // newest edit of this rally, and then to the last tag the server confirmed.
  const k = key(r), id = saves.begin(k, S.state.rallies[k]);
  // A clear the server has recorded (rejecting the AI tag) only lifts once this save lands.
  const tomb = S.state.cleared?.[k];
  S.state.rallies[k] = ev;
  if (tomb) delete S.state.cleared[k];
  const kept = snapshot();
  S.clean = essence(d);  // saved: nothing to keep when leaving
  delete S.unsaved[k];
  if (advance) go(S.idx + 1); else renderAll();
  const undo = saves.done(k, id, ev, await sendEvent(ev));
  if (undo) {
    S.unsaved[k] = kept;  // not saved after all: it is still there to save again
    if (undo.restore) S.state.rallies[k] = undo.restore;
    else { delete S.state.rallies[k]; if (tomb) S.state.cleared[k] = tomb; }
    renderList();
  }
}
async function clearRally() {
  const r = cur();
  const k = key(r);
  // Clearing also rejects the AI's tag for this rally: it turns red until someone tags it.
  if (S.state.rallies[k] || aiFor(r)) {
    const id = saves.begin(k, S.state.rallies[k]);
    const clear = { type: "rally", set: r.set, rally: r.rally, outcome: null };
    const ok = await sendEvent(clear);
    const undo = saves.done(k, id, null, ok);
    if (ok) {
      // A tag saved after this clear was queued is newer: keep it.
      if (saves.isLatest(k, id)) { delete S.state.rallies[k]; (S.state.cleared ||= {})[k] = clear; }
    } else if (undo) {
      // Failed and still the newest edit: show the last tag the server confirmed.
      if (undo.restore) S.state.rallies[k] = undo.restore; else delete S.state.rallies[k];
    }
  }
  delete S.unsaved[k];
  if (key(cur()) === k) loadDraft(); // don't reset a draft on another rally
  renderAll();
}

function go(i) {
  if (i < 0 || i >= S.rows.length) return;
  keepDraft();
  S.idx = i;
  loadDraft();
  renderAll();
  playRally();
}

/* ---------------- video ---------------- */
// Both players speak recording time (the manifest timeline the rally log uses).
// For YouTube, player time = recording time + offset.
function filePlayer(v) {
  return {
    kind: "file", node: v,
    load(src) { if (v.getAttribute("src") !== src) v.src = src; },
    ready(cb) { if (v.readyState >= 1) cb(); else v.addEventListener("loadedmetadata", cb, { once: true }); },
    time: () => v.currentTime || 0,
    seek: (x) => { v.currentTime = Math.max(0, x); },
    play: () => v.play().catch(() => {}),
    pause: () => v.pause(),
    paused: () => v.paused,
    rate(r) { if (r != null) v.playbackRate = r; return v.playbackRate; },
  };
}
let ytApi = null;
function youtubeApi() {
  ytApi ??= new Promise((resolve, reject) => {
    window.onYouTubeIframeAPIReady = () => resolve(window.YT);
    const sc = document.createElement("script");
    sc.src = "https://www.youtube.com/iframe_api";
    sc.onerror = () => { ytApi = null; reject(new Error(t("ytFailed"))); };
    document.head.append(sc);
  });
  return ytApi;
}
function youtubePlayer(wrap) {
  let yt = null, id = null, offset = 0, ready = null, rate = 1;
  const live = () => yt && typeof yt.getCurrentTime === "function";
  return {
    kind: "youtube", node: wrap,
    load(videoId, off) {
      offset = off || 0;
      if (videoId === id) return;
      id = videoId;
      ready = youtubeApi().then((YT) => new Promise((resolve) => {
        if (yt) { yt.cueVideoById(videoId); resolve(); return; }
        yt = new YT.Player("yt", {
          videoId, host: "https://www.youtube-nocookie.com",
          playerVars: { controls: 0, disablekb: 1, rel: 0, playsinline: 1, iv_load_policy: 3, fs: 0 },
          events: { onReady: () => resolve() },
        });
      }));
      ready.catch((e) => warn(e.message));
    },
    ready(cb) { ready?.then(cb, () => {}); },
    time: () => (live() ? Math.max(0, yt.getCurrentTime() - offset) : 0),
    rawTime: () => (live() ? yt.getCurrentTime() : 0),
    setOffset(off) { offset = off; },
    seek: (x) => live() && yt.seekTo(Math.max(0, x + offset), true),
    play: () => live() && yt.playVideo(),
    pause: () => live() && yt.pauseVideo(),
    paused: () => !live() || ![1, 3].includes(yt.getPlayerState()),
    rate(r) { if (r != null && live()) { yt.setPlaybackRate(r); rate = r; } return live() ? yt.getPlaybackRate() : rate; },
    duration: () => (live() ? yt.getDuration() - offset : NaN),
  };
}
// YouTube timing for one set of a part: the set's own offset, else the part's;
// null when the set is marked as missing from the upload.
function ytFor(v, set) {
  if (!v?.youtube) return null;
  const own = v.youtube.sets?.[String(set)];
  if (own?.skip) return null;
  return { id: v.youtube.id, offset: own?.offset ?? v.youtube.offset, own: own?.offset != null,
           aligned: own?.offset != null || v.youtube.aligned };
}
function sourcesFor(v, set) { return [ytFor(v, set) && "youtube", v?.available && "file"].filter(Boolean); }
const videoOf = (r) => S.match.videos.find((x) => x.video_id === r.video_id);
function ensureVideo(r) {
  const v = videoOf(r), yt = ytFor(v, r.set);
  const srcs = sourcesFor(v, r.set);
  $("#noVideo").hidden = srcs.length > 0;
  $("#noVideo").textContent = v?.youtube && !yt ? t("noVideoSkipped", { set: r.set, part: r.video_id }) : t("noVideo");
  const sel = $("#source");
  sel.hidden = srcs.length < 2;
  sel.replaceChildren(...srcs.map((k) => el("option", { value: k }, t(k === "youtube" ? "srcYoutube" : "srcFile"))));
  if (!srcs.length) {
    // No video for this rally: drop the previous player so its position can't
    // become this rally's serve or end mark.
    S.player?.pause();
    for (const p of Object.values(S.players)) p.node.hidden = true;
    S.player = null;
    $("#alignBtn").hidden = $("#ytOffset").hidden = true;
    return false;
  }
  const kind = srcs.includes(localStorage.getItem("tagger.source")) ? localStorage.getItem("tagger.source") : srcs[0];
  sel.value = kind;
  const next = S.players[kind];
  if (S.player && S.player !== next) S.player.pause();
  for (const p of Object.values(S.players)) p.node.hidden = p !== next;
  const rate = S.player?.rate();
  S.player = next;
  if (kind === "youtube") next.load(yt.id, yt.offset);
  else next.load(`/video/${S.match.match_id}/${encodeURIComponent(r.video_id)}`);
  $("#alignBtn").hidden = $("#ytOffset").hidden = kind !== "youtube";
  if (kind === "youtube") $("#ytOffset").textContent = t("ytOffset", { o: signed(yt.offset) }) + (yt.own ? ` · ${r.set}` : "");
  $("#srcNote").hidden = true;
  if (kind === "youtube") next.ready(() => {
    // duration() is already in recording time, so d is what the offset leaves unexplained.
    const d = next.duration() - v.duration;
    if (yt.aligned || Object.keys(v.youtube.sets || {}).length || S.player !== next) return;
    const note = $("#srcNote"), o = Math.round((yt.offset + d) * 10) / 10;
    if (S.match.videos.length > 1) {  // one upload, several parts: no length guess applies
      note.replaceChildren(t("ytMultipart", { n: S.match.videos.length, part: v.video_id }));
      note.hidden = false;
      return;
    }
    if (Math.abs(d) <= 2) return;
    note.replaceChildren(t("ytLength", { d: Math.abs(d).toFixed(1), dir: t(d > 0 ? "longer" : "shorter") }), " ",
      ...(d < 0 ? [t("ytLengthFix", { o: signed(o) }), " ",
        el("button", { class: "btn", onclick: (e) => { e.currentTarget.blur(); saveOffset(v, o); } }, t("tryOffset", { o: signed(o) }))] : []));
    note.hidden = false;
  });
  if (rate && rate !== 1) next.ready(() => next.rate(rate));
  return true;
}
function playRally() {
  const r = cur();
  if (!ensureVideo(r)) return;
  const w = window_(S.idx);
  if (!w) return;
  S.stopAt = w.end;
  const p = S.player;
  p.ready(() => { p.seek(w.start); p.play(); });
}
const signed = (x) => (x > 0 ? `+${x}` : `${x}`);
async function saveYoutube(v, body, msg) {
  const res = await api(`/api/match/${S.match.match_id}/youtube-offset`, { video_id: v.video_id, by: S.by, ...body });
  v.youtube = res.youtube;
  $("#srcNote").hidden = true;
  renderSetPanel();
  playRally();  // reloads the source and offset for the current set
  warn(msg);
}
const saveOffset = (v, offset) => saveYoutube(v, { offset }, t("alignSaved", { o: signed(offset) })).catch((e) => warn(e.message));
// Align: the user has put YouTube on the scoreboard change of the current rally.
async function alignHere() {
  const r = cur(), v = S.match.videos.find((x) => x.video_id === r.video_id);
  if (S.player?.kind !== "youtube" || !v?.youtube) return;
  const ref = num(r.t_score_change);
  if (ref == null) return warn(t("alignNoRef"));
  S.player.pause();
  const yt = S.player.rawTime(), o = Math.round((yt - ref) * 100) / 100;
  if (!confirm(t("alignConfirm", { o: signed(o), ref: fmt(ref), yt: fmt(yt) }))) return warn(t("alignHow", { set: r.set, rally: r.rally }));
  try { await saveYoutube(v, { set: r.set, offset: o }, t("alignSaved", { o: signed(o) }) + " " + t("setSaved", { set: r.set })); }
  catch (e) { warn(e.message); }
}
// Set start: the user has paused YouTube at the first serve of the current set.
async function setStartHere() {
  const r = cur(), v = videoOf(r);
  if (!v?.youtube) return;
  if (S.player?.kind !== "youtube") return warn(t("setStartHow", { set: r.set }));
  const i = S.rows.findIndex((x) => x.set === r.set && x.video_id === r.video_id), first = S.rows[i];
  const served = num(S.state.rallies[key(first)]?.t_serve) ?? num(first.t_serve);
  const est = anchor(first) ?? interpolate(i);
  const ref = served ?? (est == null ? null : Math.max(0, est - 12));  // serve is ~12 s before the score change
  if (ref == null) return warn(t("alignNoRef"));
  S.player.pause();
  const yt = S.player.rawTime(), o = Math.round((yt - ref) * 100) / 100;
  if (!confirm(t("setStartConfirm", { set: r.set, yt: fmt(yt), ref: fmt(ref), rally: first.rally,
                                      approx: served == null ? t("approx") : "", o: signed(o) }))) return;
  try { await saveYoutube(v, { set: r.set, offset: o }, t("setSaved", { set: r.set })); go(i); }
  catch (e) { warn(e.message); }
}
async function toggleSkipSet() {
  const r = cur(), v = videoOf(r);
  if (!v?.youtube) return;
  const skip = !v.youtube.sets?.[String(r.set)]?.skip;
  if (skip && !confirm(t("skipConfirm", { set: r.set }))) return;
  try { await saveYoutube(v, { set: r.set, skip }, t("setSaved", { set: r.set })); } catch (e) { warn(e.message); }
}
function togglePlay() { if (S.player) S.player.paused() ? S.player.play() : S.player.pause(); }
function now() { return S.player ? S.player.time() : null; }  // null: no video for this rally
function nudge(d) {
  if (!S.player) return;
  const x = Math.max(0, (now() ?? 0) + d);
  if (S.stopAt != null && x >= S.stopAt) S.stopAt = null; // moved past the rally end by hand
  S.player.seek(x);
}
function setRate(m) {
  if (!S.player) return;
  const rates = [0.25, 0.5, 0.75, 1, 1.25, 1.5, 2];
  let i = rates.indexOf(S.player.rate()); if (i < 0) i = 3;
  const r = rates[Math.max(0, Math.min(rates.length - 1, i + m))];
  S.player.rate(r);
  $("#rate").textContent = `${r}×`;
}
function tick() {
  if (!S.player) return;
  const x = S.player.time();
  $("#clock").textContent = fmt(x);
  const bar = $("#seek"), v = S.match.videos.find((y) => y.video_id === cur()?.video_id);
  if (v && !S.seeking) { bar.max = String(Math.round(v.duration)); bar.value = String(Math.round(x)); }
  if ($("#autoStop").checked && S.stopAt != null && x >= S.stopAt && !S.player.paused()) {
    S.player.pause(); S.stopAt = null;
  }
}

/* ---------------- render ---------------- */
function warn(msg) { const w = $("#warn"); w.hidden = !msg; w.textContent = msg || ""; }

function renderAll() {
  renderSetPanel();
  renderList();
  renderRally();
}

function renderRally() {
  const r = cur(), d = S.draft;
  const sc = (u, th) => `${u}–${th}`;
  $("#rallyTitle").replaceChildren(
    `${t("set")} ${r.set} · ${t("rally")} ${r.rally} · ${sc(r.score_us_before, r.score_them_before)} → `,
    el("span", { class: r.winner }, sc(r.score_us_after, r.score_them_after)));
  const old = r.outcome !== "unknown" && !S.blind ? `${t("oldOutcome")}: ${outcomeLabel(r.outcome, r.actor)}` : null;
  const n = S.match.existing_actions[key(r)], tag = S.state.rallies[key(r)];
  $("#rallyMeta").textContent = [r.serving === "unknown" ? `${t("serving")}: ?` : null, old, n && !tag ? t("existing", { n }) : null].filter(Boolean).join(" · ");
  $("#tServe").textContent = fmt(d.t_serve);
  $("#tEnd").textContent = fmt(d.t_end);

  const targets = targetsFor(r, d);
  if (!fieldFor(S.target).valid) { S.target = targets[0] || "player"; S.open = null; }
  if (S.open === "ask" && !S.typed && fieldFor(S.target).get() != null) S.open = null;
  const role = d.outcome ? playerRole(d.outcome, actorOf(d.outcome, r.winner)) : null;
  const tl = {
    player: role ? t("p_" + role) : t("f_player"), server: t("f_server"), receiver: t("f_receiver"),
  };
  const ai = !S.state.rallies[key(r)] ? aiFor(r) : null;
  const doubted = new Set((ai?.doubts || []).map((x) => (x.field === "reception" ? "receiver" : x.field)));
  renderAiBox(ai, r);
  // Each player's button stands in the row it belongs to.
  const buttons = { end: [], serve: [], reception: [], other: [] };
  for (const k of targets) {
    const passed = k === "receiver" || role?.startsWith("reception") && (r.serving !== "unknown" || d.outcome === "ace");
    const place = k === "server" ? "serve" : k === "player" && !passed ? (role?.startsWith("attack") ? "end" : "other") : passed ? "reception" : "other";
    buttons[place].push(numberButton(k, tl[k], doubted.has(k)));
  }
  renderFlow(r, d, buttons);

  const rot = rotationFor(r.set)[r.rally];
  const aiSix = S.ai.lineups[String(r.set)];
  $("#lineupHint").textContent = lineupFor(r.set) ? "" : aiSix ? t("aiLineupLow", { d: doubtsText(aiSix.doubts) }) : t("needLineup");
  $("#unsure").checked = !!d.unsure;

  warn(tag?.corrected ? t("corrected") : "");
  $("#rallyList .cur")?.classList.remove("cur");
  const li = $(`#rallyList li[data-i="${S.idx}"]`);
  if (li) {
    li.classList.add("cur");
    // Scrolls the list only: on a phone the page itself must stay where the person is working.
    const list = $("#rallyList"), a = li.getBoundingClientRect(), b = list.getBoundingClientRect();
    if (a.top < b.top) list.scrollTop -= b.top - a.top; else if (a.bottom > b.bottom) list.scrollTop += a.bottom - b.bottom;
  }
  renderCourt(rot);
  renderNumbers();
}

function renderAiBox(ai, r) {
  const box = $("#aiBox");
  const lineup = S.ai.lineups[String(r.set)];
  const lineupNote = !S.state.lineups[String(r.set)] && !S.sheet.lineups[String(r.set)] && lineup?.confidence === "high" && r.rally === 1 ? t("aiLineupHigh") : "";
  if (S.match.ai_error) {
    box.hidden = false; box.className = "ai-box low";
    return box.replaceChildren(t("aiError", { e: S.match.ai_error }));
  }
  if (!ai) { box.hidden = !lineupNote; box.className = "ai-box"; return box.replaceChildren(lineupNote); }
  const low = ai.confidence !== "high";
  box.hidden = false;
  box.className = `ai-box${low ? " low" : ""}`;
  box.replaceChildren(
    el("span", { class: `ai-tag${low ? " low" : ""}` }, "AI"), t(low ? "aiLow" : "aiHigh"),
    low ? el("ul", {}, ...(ai.doubts || []).map((x) => el("li", {},
      el("span", { class: "doubt-field" }, `${t("df_" + x.field)}: `), x.note))) : "",
    ai.details ? el("div", { class: "small" }, t("aiDetails")) : "",
    lineupNote ? el("div", { class: "small" }, lineupNote) : "");
}

function chooseOutcome(o) {
  const d = S.draft, r = cur(), x = d.details;
  const again = d.outcome === o;  // a second click takes the result away
  const base = (x_) => (x_ && playerRole(x_, actorOf(x_, r.winner)) || "").replace("_opt", "");
  const was = d.outcome, side = endSide(was, r.winner);
  if (S.folded) {
    x.attacks = unfold(x.attacks, S.folded, x.end, d.player);
    x.end = {}; d.player = null;
    S.folded = null; S.row = x.attacks.length - 1;
  } else if (was) {
    // The attack belonged to that result. It comes back with a result that the same team's attack ended.
    if (side) { S.parked = { ...S.parked, [side]: { end: x.end, player: side === "us" ? d.player : null } }; x.end = {}; }
    if (again || base(was) !== base(o)) {
      d.player = null;
      if (base(was) === "serve" && r.serving !== "us") d.server = null;  // only that result said that we served
    }
  }
  d.outcome = again ? null : o;
  S.open = null; S.typed = "";
  if (again) {
    if (S.stamped != null && d.t_end === S.stamped) d.t_end = null;
    S.stamped = null;
  } else {
    const at = now();
    if (d.t_end == null && at) { markEnd(d, at); S.stamped = d.t_end; }
    const parked = S.parked?.[endSide(o, r.winner)];
    const last = S.live ? foldLast(x.attacks, o, r.winner) : null;
    if (last) { x.attacks = last.attacks; x.end = last.end; d.player = last.player; S.folded = last.side; }
    else if (parked) {
      x.end = parked.end || {};
      if (endSide(o, r.winner) === "us") d.player = parked.player;
    }
    if (endSide(o, r.winner)) S.row = "end";
    ask(playerRole(o, actorOf(o, r.winner)) === "serve" ? "server" : "player");
  }
  renderRally();
}
const round = (x) => Math.round(x * 100) / 100;
// An end mark before the serve mark means the serve mark is stale (e.g. after a replay): drop it.
function markServe(d, time) {
  if (time == null) return;  // no video, nothing to mark
  d.t_serve = round(time);
  if (d.t_end != null && d.t_end < d.t_serve) d.t_end = null;
}
function markEnd(d, time) {
  if (time == null) return;
  d.t_end = round(time);
  if (d.t_serve != null && d.t_serve > d.t_end) d.t_serve = null;
}

function renderCourt(rot) {
  const z = rot?.onCourt, swap = rot?.libero;
  const order = [4, 3, 2, 5, 6, 1];
  $("#court").replaceChildren(...order.map((zone) => el("div", { class: zone === 1 && rot?.server ? "srv" : "" },
    el("small", {}, String(zone)), z ? String(z[zone - 1]) : "·",
    swap && z[zone - 1] === swap.in ? el("small", { class: "swap", title: t("liberoIn", swap) }, `L ↔ ${swap.out}`) : "")));
  $("#rotLabel").textContent = rot?.label || "";
}

function setCounts(s) {
  const rows = S.rows.filter((x) => x.set === s);
  const todo = rows.filter((x) => statusOf(x) === "todo").length;
  const verify = rows.filter((x) => statusOf(x) === "verify").length;
  if (!todo && !verify) return el("span", { class: "counts" }, "✓");
  return el("span", { class: "counts" },
    verify ? el("b", { class: "c-verify" }, `${verify}?`) : "", verify && todo ? " " : "",
    todo ? el("b", { class: "c-todo" }, `${todo}●`) : "");
}
function renderSetPanel() {
  const r = cur();
  const nsets = S.match.sets.length;
  $("#setTabs").replaceChildren(...Array.from({ length: nsets }, (_, i) => i + 1).map((s) => el("button", {
    class: `btn${s === r.set ? " on" : ""}`,
    onclick: () => { const i = S.rows.findIndex((x) => x.set === s); if (i >= 0) go(i); },
    title: S.match.sets[s - 1].join("–"),
  }, `${t("set")} ${s}`, setCounts(s))));
  const chips = [];
  for (const sb of subsFor(r.set).sort((a, b) => a.before_rally - b.before_rally)) {
    chips.push(el("span", { class: "chip" }, `⇄ R${sb.before_rally}: #${sb.out} → #${sb.in}`,
      sb.source === "sheet" ? "" : el("button", { onclick: () => removeEvent(sb.id, "subs") }, "×")));
  }
  for (const to of Object.values(S.state.timeouts).filter((x) => x.set === r.set).sort((a, b) => a.before_rally - b.before_rally)) {
    chips.push(el("span", { class: "chip" }, `⏸ R${to.before_rally}: ${t(to.team)}`,
      el("button", { onclick: () => removeEvent(to.id, "timeouts") }, "×")));
  }
  $("#setEvents").replaceChildren(...chips);
  const v = videoOf(r), box = $("#setYoutube");
  box.hidden = !v?.youtube;
  if (!v?.youtube) return;
  const own = v.youtube.sets?.[String(r.set)], yt = ytFor(v, r.set);
  const state = !yt ? t("ytSkipped") : own?.offset != null ? t("ytOwn", { o: signed(yt.offset) })
    : v.youtube.aligned ? t("ytFromPart", { o: signed(yt.offset) }) : t("ytUnaligned");
  const btn = (label, fn) => el("button", { class: "btn", onclick: (e) => { e.currentTarget.blur(); fn(); } }, label);
  box.replaceChildren(el("span", { class: "muted" }, t("ytSetLabel", { set: r.set })), " ", el("b", {}, state), " ",
    ...(yt ? [btn(t("setStart"), setStartHere), " "] : []), btn(t(yt ? "skipSet" : "unskipSet"), toggleSkipSet));
}

function renderList() {
  const total = S.rows.length;
  const st = S.rows.map(statusOf);
  const count = (x) => st.filter((y) => y === x).length;
  const done = count("human") + count("ai");
  $("#progressBar").style.width = `${(100 * done) / Math.max(1, total)}%`;
  const hasAi = Object.keys(S.ai.rallies).length > 0;
  $("#progressText").textContent = hasAi
    ? t("progressAi", { t: done, n: total, h: count("human"), a: count("ai"), v: count("verify"), o: count("todo") })
    : t("progress", { t: done, n: total });
  document.querySelector(".legend").hidden = !hasAi;
  const items = S.rows.map((r, i) => {
    const tag = S.state.rallies[key(r)] || aiFor(r);
    const prev = S.rows[i - 1];
    const gap = prev && prev.set === r.set && prev.rally !== r.rally - 1;
    const s = st[i];
    const dot = s === "human" ? (tag.unsure ? "dot unsure" : "dot done")
      : hasAi ? `dot ${s}` : r.outcome !== "unknown" && !S.blind ? "dot old" : "dot";
    const what = tag ? `${outcomeLabel(tag.outcome, actorOf(tag.outcome, r.winner))}${tag.player != null ? ` #${tag.player}` : ""}` : "";
    const aiTag = s === "ai" || s === "verify" ? el("span", { class: `ai-tag${s === "verify" ? " low" : ""}` }, "AI") : "";
    return el("li", { "data-i": i, class: `${i === S.idx ? "cur" : ""}${gap ? " gap" : ""}`, title: gap ? t("gap") : "", onclick: () => go(i) },
      el("span", { class: "muted" }, `${r.set}.${r.rally}`),
      el("span", { class: `w-${r.winner}` }, `${r.score_us_after}–${r.score_them_after}`),
      el("span", { class: "small" }, S.unsaved[key(r)] ? el("b", { class: "unsaved" }, `✎ ${t("notSaved")} `) : "", aiTag, what), el("span", { class: dot }));
  });
  $("#rallyList").replaceChildren(...items);
}

/* ---------------- dialogs ---------------- */
function dialog(title, body, onSave) {
  const dlg = $("#dlg"), form = $("#dlgForm");
  form.replaceChildren(el("h2", {}, title), ...body,
    el("div", { class: "actions" },
      el("button", { class: "btn", value: "cancel", formnovalidate: true }, t("cancel")),
      el("button", { class: "btn primary", value: "save" }, t("save"))));
  dlg.onclose = async () => { if (dlg.returnValue === "save") await onSave(new FormData(form)); renderAll(); };
  dlg.returnValue = "";  // Escape keeps the previous value; never let it count as Save
  dlg.showModal();
}
function shirtInput(name, value, required = true) {
  const roster = S.match.roster;
  if (roster) {
    return el("select", { name, required },
      el("option", { value: "" }, "–"),
      ...roster.numbers.map((n) => el("option", { value: n, selected: n === value }, `#${n}${roster.liberos.includes(n) ? " L" : ""}`)));
  }
  return el("input", { type: "number", name, min: 0, max: 999, value: value ?? "", required });
}

function lineupDialog() {
  const r = cur();
  const told = S.state.lineups[String(r.set)] || S.sheet.lineups[String(r.set)];
  const ai = told ? null : S.ai.lineups[String(r.set)];
  const old = told || ai;
  const first = S.rows.find((x) => x.set === r.set && x.rally === 1);
  const at = round(now() ?? 0);
  const doubted = new Set(ai?.confidence === "low" ? ai.doubts.map((x) => x.field) : []);
  const mark = (input, field) => { if (doubted.has(field)) input.classList.add("doubt"); return input; };
  const zoneCell = (z) => el("label", {}, `${t("zone")} ${z}`, mark(shirtInput(`z${z}`, old?.zones[z - 1]), "zones"));
  dialog(`${t("lineupTitle")} ${r.set}`, [
    ...(ai ? [el("div", { class: `ai-box${ai.confidence === "high" ? "" : " low"}` },
      el("span", { class: `ai-tag${ai.confidence === "high" ? "" : " low"}` }, "AI"),
      ai.confidence === "high" ? t("aiLineupHigh") : doubtsText(ai.doubts))] : []),
    el("div", { class: "zones" }, ...[4, 3, 2, 5, 6, 1].map(zoneCell)),
    el("div", { class: "row" }, `${t("setter")}:`, mark(shirtInput("setter", old?.setter), "setter")),
    el("div", { class: "row" }, `${t("libero")}:`, shirtInput("libero", old?.libero, false),
      t("liberoFor"), shirtInput("libero_for", old?.libero_for, false)),
    el("div", { class: "row" }, `${t("firstServe")}:`,
      el("select", { name: "first_server" }, ...["us", "them"].map((s) => el("option", {
        value: s, selected: (old?.first_server || (first?.serving !== "unknown" ? first?.serving : "us")) === s,
      }, t(s))))),
    el("div", { class: "row muted small" }, `${t("atTime")}: ${fmt(old?.time ?? at)} (${r.video_id})`),
  ], async (f) => {
    const zones = [1, 2, 3, 4, 5, 6].map((z) => num(f.get(`z${z}`)));
    const ev = {
      type: "lineup", set: r.set, zones, setter: num(f.get("setter")),
      libero: num(f.get("libero")), libero_for: num(f.get("libero_for")),
      first_server: f.get("first_server"), video_id: r.video_id, time: old?.time ?? at,
    };
    if (ev.libero == null) ev.libero_for = null;
    if (await sendEvent(ev)) { S.state.lineups[String(r.set)] = ev; keepDraft(); loadDraft(); renderAll(); }
  });
}
function positionsDialog() {
  const roster = S.match.roster;
  const lineups = S.match.sets.map((_, i) => lineupFor(i + 1)).filter(Boolean);
  const subs = S.match.sets.flatMap((_, i) => subsFor(i + 1));
  // A saved list is complete; otherwise the starting sixes and the match form fill it in.
  const saved = Object.keys(S.state.positions || {}).length ? S.state.positions : null;
  const now_ = saved ? { ...saved } : positionsFrom(lineups, subs);
  if (!saved) for (const n of roster?.liberos || []) now_[n] ??= "libero";
  const numbers = roster ? roster.numbers : Object.keys(now_).map(Number).sort((a, b) => a - b);
  dialog(t("positionsTitle"), [
    el("p", { class: "muted small" }, t(lineups.length ? "positionsHint" : "needLineup")),
    el("div", { class: "positions" }, ...numbers.map((n) => el("label", {}, el("b", {}, `#${n}`),
      el("select", { name: `p${n}` }, el("option", { value: "" }, "–"),
        ...POSITIONS.map((x) => el("option", { value: x, selected: now_[n] === x }, t("po_" + x))))))),
  ], async (f) => {
    const positions = Object.fromEntries(numbers.map((n) => [String(n), f.get(`p${n}`)]).filter(([, v]) => v));
    if (await sendEvent({ type: "positions", positions })) S.state.positions = positions;
  });
}
function subDialog() {
  const r = cur();
  dialog(`${t("subTitle")} ${r.set}.${r.rally}`, [
    el("div", { class: "row" }, `${t("out")}:`, shirtInput("out"), `${t("in")}:`, shirtInput("in")),
  ], async (f) => {
    const ev = { type: "sub", id: `sub-${Date.now()}`, set: r.set, before_rally: r.rally, out: num(f.get("out")), in: num(f.get("in")) };
    if (await sendEvent(ev)) { S.state.subs[ev.id] = ev; keepDraft(); loadDraft(); }
  });
}
function timeoutDialog() {
  const r = cur();
  dialog(`${t("timeoutTitle")} ${r.set}.${r.rally}`, [
    el("div", { class: "row" }, el("select", { name: "team" }, ...["us", "them"].map((s) => el("option", { value: s }, t(s))))),
  ], async (f) => {
    const ev = { type: "timeout", id: `to-${Date.now()}`, set: r.set, before_rally: r.rally, team: f.get("team") };
    if (await sendEvent(ev)) S.state.timeouts[ev.id] = ev;
  });
}
async function removeEvent(id, bucket) {
  if (await sendEvent({ type: "remove", id })) { delete S.state[bucket][id]; keepDraft(); loadDraft(); renderAll(); }
}

async function compileNow() {
  const btn = $("#compileBtn");
  if (btn.disabled) return;
  btn.disabled = true;
  try { await compileOnce(); } finally { btn.disabled = false; }
}
async function compileOnce() {
  const st = $("#saveState");
  st.textContent = t("compiling");
  await queue;  // compile only after every queued save has reached the log
  try {
    const res = await api(`/api/match/${S.match.match_id}/compile`, {});
    st.textContent = res.valid ? t("compileOk") : t("compileBad");
    dialog(res.valid ? t("compileOk") : t("compileBad"), [
      el("pre", { class: "report" }, JSON.stringify({ candidate: res.candidate, ...res.report, validation: res.validation, error: res.error }, null, 2)),
    ], async () => {});
  } catch (e) {
    st.className = "save-state err"; st.textContent = e.message;
  }
}

/* ---------------- publish ---------------- */
async function publishNow() {
  const btn = $("#publishBtn");
  if (btn.disabled || !confirm(t("publishConfirm"))) return;
  btn.disabled = true;
  await queue;  // publish only after every queued save has reached the log
  try {
    await api(`/api/match/${S.match.match_id}/publish`, { by: S.by });
  } catch (e) {
    btn.disabled = false;
    return showPublish({ state: "failed", error: e.message, kind: e.status === 409 ? "busy" : null });
  }
  pollPublish();
}
async function pollPublish() {
  let st;
  try { st = await api(`/api/match/${S.match.match_id}/publish`); } catch (e) { st = { state: "failed", error: e.message }; }
  showPublish(st);
  if (st.state === "running") setTimeout(pollPublish, 2000);
  else $("#publishBtn").disabled = false;
}
function showPublish(st) {
  const box = $("#publishState");
  box.hidden = st.state === "idle";
  box.className = `publish-state small${st.state === "failed" ? " err" : ""}`;
  box.title = st.state === "running" ? st.step || "" : "";
  if (st.state === "running") return box.replaceChildren(t("publishRunning"));
  if (st.state === "failed") {
    // What the person can act on, in plain words; anything else goes to whoever runs the tagger.
    if (st.kind === "busy") return box.replaceChildren(t("publishBusy"));
    if (st.kind === "empty") return box.replaceChildren(t("publishEmpty"));
    if (st.kind === "tags") return box.replaceChildren(t("publishFix", { e: st.error }));
    return box.replaceChildren(t("publishFailed", { who: S.config.contact || t("publishWho") }),
      el("details", {}, el("summary", {}, t("publishDetails")), el("p", {}, st.error)));
  }
  if (st.state === "done") {
    const link = st.pr_url ? el("a", { href: st.pr_url, target: "_blank", rel: "noopener noreferrer" }, t("publishPr")) : null;
    const skipped = st.report?.skipped?.length ? ` ${t("publishSkipped")} ${st.report.skipped.join("; ")}` : "";
    box.replaceChildren(st.changed === false ? t("publishNoChange") : t("publishDone"), " ", link ?? "", skipped);
  }
}

/* ---------------- keyboard ---------------- */
// Keys for the optional details; true when the key did something.
function extraKey(e) {
  const d = S.draft, r = cur(), x = d.details;
  const i = ["KeyZ", "KeyX", "KeyC", "KeyV"].indexOf(e.code);
  if (i >= 0) {
    if (!sideOf(S.row)) return false;
    const a = attackAt(S.row), side = sideOf(S.row);
    if (!e.shiftKey) chooseType(S.row, ATTACK_TYPES[i]);
    else if (attackFields(side, a, S.row === "end" ? d.outcome : null).includes("from")) pick(a, "from", asSeen(side, ATTACK_FROM[i]));
    return true;
  }
  if (e.shiftKey) return false;
  switch (e.code) {
    case "KeyF": if ($("#serveRow").hidden) return false; x.serve.type = cycle(SERVE_TYPES, x.serve.type); break;
    case "KeyM": {
      const a = d.outcome === "serve_error" ? x.serve : d.outcome === "attack_error" ? attackAt("end") : null;
      if (!a) return false;
      a.miss = cycle(MISSES, a.miss); break;
    }
    case "KeyK": if (!canHaveEarlier()) return false; addAttack(); return true;
    case "KeyO": if (!$("#addRow input")) return false; x.all_attacks = !x.all_attacks; break;
    case "KeyP": positionsDialog(); return true;
    default: return false;
  }
  renderRally();
  return true;
}
function onKey(e) {
  if (document.querySelector("dialog[open]")) return;
  if (e.target.matches("input, select, textarea")) return;
  const r = cur(), d = S.draft;
  const k = e.key;
  const digit = /^[0-9]$/.test(k);
  if (S.typed && (digit || k === "Backspace" || k === "Enter" || k === "Escape")) {
    e.preventDefault();
    if (digit && S.typed.length < 3) S.typed += k;
    else if (k === "Backspace") S.typed = S.typed.slice(0, -1);
    else if (k === "Escape") { S.typed = ""; S.open = null; }
    else if (k === "Enter") return setNumber(Number(S.typed));
    return renderRally();
  }
  // Extras go by the key's place on the keyboard, so they also work with a Russian layout.
  const place = /^(?:Digit|Numpad)([1-6])$/.exec(e.code);
  if (e.shiftKey && place) {
    e.preventDefault();
    if ($("#serveRow").hidden || d.outcome === "serve_error") return;
    return pick(d.details.serve, "zone", Number(place[1]));
  }
  if (!e.ctrlKey && !e.metaKey && !e.altKey && extraKey(e)) return e.preventDefault();
  if (k === "#" || (digit && S.open && !e.altKey)) {
    // While the numbers are open, digits type one. Otherwise they choose how the rally ended.
    e.preventDefault();
    S.typed = digit ? k : "";
    S.open ||= "row";
    return renderRally();
  }
  const opt = outcomeOptions(r).find((x) => x.key === k);
  if (opt) { e.preventDefault(); return opt.o === d.outcome ? undefined : chooseOutcome(opt.o); }
  switch (k) {
    case "Escape": if (S.open) { S.open = null; renderRally(); } break;
    case " ": e.preventDefault(); togglePlay(); break;
    case "r": case "R": playRally(); break;
    case "a": case "A": alignHere(); break;
    case "y": case "Y": setStartHere(); break;
    case "PageUp": e.preventDefault(); nudge(-30); break;
    case "PageDown": e.preventDefault(); nudge(30); break;
    case "ArrowLeft": e.preventDefault(); nudge(e.shiftKey ? -0.5 : -2); break;
    case "ArrowRight": e.preventDefault(); nudge(e.shiftKey ? 0.5 : 2); break;
    case "ArrowUp": e.preventDefault(); go(S.idx - 1); break;
    case "ArrowDown": e.preventDefault(); go(S.idx + 1); break;
    case "n": case "N": nextNeedingYou(); break;
    case "s": case "S": markServe(d, now()); renderRally(); break;
    case "e": case "E": markEnd(d, now()); renderRally(); break;
    case "u": case "U": d.unsure = !d.unsure; renderRally(); break;
    case "q": case "Q": {
      if (r.serving === "us" && !SERVE_ENDINGS.includes(d.outcome)) { d.details.received = cycle(RECEIVED, d.details.received); askReturned(); renderRally(); }
      if (r.serving !== "them") break;
      const i = GRADES.indexOf(d.reception?.grade);
      d.reception = i === GRADES.length - 1 ? null : { player: d.reception?.player ?? null, grade: GRADES[i + 1] };
      if (d.reception) ask("receiver"); else S.open = null;
      renderRally(); break;
    }
    case "Tab": {
      e.preventDefault();
      // Every player field, top to bottom.
      const ts = [...document.querySelectorAll("[data-target]")].map((b) => b.dataset.target), at = ts.indexOf(S.target);
      if (ts.length) {
        S.target = ts[(Math.max(at, 0) + (!S.open || at < 0 ? 0 : e.shiftKey ? ts.length - 1 : 1)) % ts.length];
        if (isDetail(S.target)) S.row = detailTarget(S.target).row;
        S.open = "row"; S.typed = "";
      }
      renderRally(); break;
    }
    case "Enter": e.preventDefault(); saveRally(true); break;
    case "Delete": clearRally(); break;
    case "l": case "L": lineupDialog(); break;
    case "b": case "B": subDialog(); break;
    case "t": case "T": timeoutDialog(); break;
    case "[": setRate(-1); break;
    case "]": setRate(1); break;
    case "?": $("#help").showModal(); break;
    default: return;
  }
}

/* ---------------- who is tagging ---------------- */
function askInitials() {
  const v = (prompt(t("askInitials"), S.by || "") || "").trim();
  if (/^[\p{L}\p{N}._-]{1,16}$/u.test(v)) { S.by = v; localStorage.setItem("tagger.by", v); }
}
function renderInitials() {
  const b = $("#byBtn");
  const user = S.config.user;  // signed in through Cloudflare: the server sets the author
  b.hidden = !S.by;
  b.disabled = !!user;
  b.textContent = user ? user.split("@")[0] : `✎ ${S.by}`;
  b.title = user || t("initialsTitle");
}

/* ---------------- boot ---------------- */
async function boot() {
  $("#langBtn").onclick = () => { lang = lang === "en" ? "ru" : "en"; localStorage.setItem("tagger.lang", lang); applyLang(); };
  $("#helpBtn").onclick = () => $("#help").showModal();
  const link = new URLSearchParams(location.search).get("blind");
  setBlind(link == null ? localStorage.getItem("tagger.blind") === "1" : link === "1");
  $("#blindBtn").onclick = (e) => {
    e.currentTarget.blur();
    setBlind(!S.blind);
    if (S.match) { keepDraft(); loadDraft(); renderAll(); }
  };
  applyLang();
  S.config = await api("/api/config");
  if (S.config.tutorial) Object.assign($("#tutorialLink"), { href: S.config.tutorial, hidden: false });
  const id = new URLSearchParams(location.search).get("m");
  if (!id) return showPicker();
  S.match = await api(`/api/match/${id}`);
  if (S.config.user) S.by = S.config.user;
  renderInitials();
  S.state = S.match.state;
  setBlind(S.blind);  // now that the match and its AI tags are loaded
  S.sheet = S.match.sheet || { lineups: {}, subs: {} };
  S.rows = S.match.rows.map((r) => ({ ...r, set: Number(r.set), rally: Number(r.rally), logged: r.serving }));
  S.players = { file: filePlayer($("#video")), youtube: youtubePlayer($("#ytWrap")) };
  $("#source").onchange = (e) => { localStorage.setItem("tagger.source", e.target.value); e.target.blur(); playRally(); };
  $("#ytShield").onclick = togglePlay;
  $("#alignBtn").onclick = (e) => { e.currentTarget.blur(); alignHere(); };
  $("#alignBtn").title = t("alignHow", { set: "…", rally: "…" });
  $("#byBtn").onclick = () => { askInitials(); renderInitials(); };
  $("#app").hidden = false;
  $("#compileBtn").hidden = false;
  $("#compileBtn").onclick = compileNow;
  if (S.config.publish) {
    $("#publishBtn").hidden = false;
    $("#publishBtn").onclick = (e) => { e.currentTarget.blur(); publishNow(); };
    pollPublish();  // show the last result, or follow a job already running
  }
  $("#matchTitle").textContent = `${S.match.date} · ${S.match.opponent} · ${S.match.sets.map((s) => s.join("–")).join(", ")}`;
  document.addEventListener("keydown", onKey);
  document.addEventListener("click", closeNumbers, true);
  window.addEventListener("resize", placeNumbers);
  // Unsent saves live only in this page's queue: warn before leaving while any are pending.
  window.addEventListener("beforeunload", (e) => { if (pending > 0 || dirty() || Object.keys(S.unsaved).length) { e.preventDefault(); e.returnValue = ""; } });
  document.querySelectorAll("[data-act]").forEach((b) => b.addEventListener("click", () => (b.blur(), {
    replay: playRally, back: () => nudge(-2), fwd: () => nudge(2),
    play: togglePlay,
    slower: () => setRate(-1), faster: () => setRate(1),
    prev: () => go(S.idx - 1), next: () => go(S.idx + 1),
    markServe: () => { markServe(S.draft, now()); renderRally(); },
    markEnd: () => { markEnd(S.draft, now()); renderRally(); },
    save: () => saveRally(true), clear: clearRally,
    lineup: lineupDialog, sub: subDialog, timeout: timeoutDialog, positions: positionsDialog,
  })[b.dataset.act]?.()));
  $("#unsure").onchange = (e) => { S.draft.unsure = e.target.checked; };
  setInterval(tick, 100);
  // Seek bar: the YouTube frame takes no clicks (keys stay with the page), so this is how to scrub.
  const bar = $("#seek");
  bar.addEventListener("input", () => { S.seeking = true; $("#clock").textContent = fmt(Number(bar.value)); });
  bar.addEventListener("change", () => {
    S.seeking = false; bar.blur();
    if (S.stopAt != null && Number(bar.value) >= S.stopAt) S.stopAt = null;
    S.player?.seek(Number(bar.value));
  });
  // ?m=<id>&r=<set>.<rally> opens that rally (a link to send a teammate); else the first one that needs you.
  const [ls, lr] = (new URLSearchParams(location.search).get("r") || "").split(".").map(Number);
  const linked = S.rows.findIndex((r) => r.set === ls && r.rally === lr);
  const firstOpen = S.rows.findIndex(needsYou);
  S.idx = linked >= 0 ? linked : firstOpen >= 0 ? firstOpen : 0;
  loadDraft();
  renderAll();
  playRally();
}
boot().catch((e) => { document.body.append(el("pre", { class: "warn" }, String(e))); });
