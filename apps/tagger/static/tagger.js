/* HS11 video tagger. Talks only to apps/tagger/tagger_server.py; video comes from YouTube or that server. */
"use strict";

const T = {
  en: {
    tagger: "tagger", compile: "Compile & validate", pickTitle: "Pick a match to tag",
    matchesLoading: "Loading matches…",
    pull: "Pull from GitHub", pullRunning: "Pulling the latest matches from GitHub ({step})…",
    pullDone: "Up to date with GitHub.", pullNew: "Updated from GitHub.", pullFailed: "Pull failed",
    pullData: "Match data: {source} {sha}, committed {date}.", pullSourceGithub: "GitHub main", pullSourceDeploy: "deployed copy",
    publish: "Send tags", publishConfirm: "Send everyone's new tags for review, from all matches?\nThey appear on the website after the review. You can keep tagging and send again later.",
    publishRunning: "Sending the tags… You can keep tagging.", publishDone: "Sent for review: {m}.", publishUpdated: "Sent for review.", publishPr: "See it on GitHub",
    publishNoChange: "Nothing new to send.", publishEmpty: "There are no tags to send yet.",
    publishBusy: "Tags are already being sent. Try again in a minute.",
    publishFix: "Not sent yet: a tag needs a fix. {e}",
    publishFailed: "Your tags are saved, but sending them failed. Please tell {who}.", publishWho: "whoever runs the tagger",
    publishLeftOut: "{m} was not sent. The tags are saved, please tell {who}.", publishDetails: "Technical details", publishSkipped: "Not included:",
    corrected: "This rally was corrected after its tag was published. You see the corrected values.",
    pickHint: "Only published matches are listed. Video plays from the match's unlisted YouTube upload, or from the file in recordings/video/ on the server.",
    date: "Date", opponent: "Opponent", sets: "Sets", rallies: "Rallies logged", tagged: "Tagged", video: "Video",
    noVideo: "No video for this part: no YouTube link in the manifest and no file in recordings/video/ (matched by duration). Map one in recordings/work/<id>/tagging/videos.json.",
    srcYoutube: "YouTube", srcFile: "File", ytLength: "The YouTube video is {d} s {dir} than the recording, so it was probably trimmed: rallies may play at the wrong moment.",
    ytLengthFix: "If the start was cut, try offset {o} s, then fine-tune with Align (A).", tryOffset: "Use {o} s",
    align: "Align",
    ytSetLabel: "YouTube, set {set}:", ytOwn: "offset {o} s", ytFromPart: "offset {o} s (part default)", ytUnaligned: "not aligned",
    ytSkipped: "not in the YouTube video", setStart: "Set start here", skipSet: "Not on YouTube", unskipSet: "It is on YouTube",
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
    reception: "Reception on their serve", unsure: "Not sure",
    clear: "Clear", saveNext: "Save & next ⏎", rotation: "Our rotation", lineup: "Starting six",
    sub: "Substitution", timeout: "Timeout", keys: "Keyboard",
    kSpace: "play / pause", kR: "replay this rally", kArrows: "−2 s / +2 s (with Shift: 0.5 s)", kPage: "−30 s / +30 s",
    kA: "align YouTube: press at the scoreboard change of this rally",
    kY: "set start: press at the first serve of this set on YouTube",
    kUpDown: "previous / next rally", kSE: "mark serve / end of rally at the current frame",
    kDigits: "how the rally ended; while the shirt numbers are open, type one and press Enter",
    kTab: "next player field, top to bottom (Shift: back)", kQ: "cycle reception grade", kU: "mark not sure",
    kEnter: "save and go to the next rally", kLBT: "starting six, substitution, timeout", kSpeed: "slower / faster",
    set: "Set", rally: "Rally", us: "us", them: "them",
    o_kill: "kill", o_ace: "ace", o_block: "block", o_attack_error: "attack error", o_serve_error: "serve error",
    o_reception_error: "reception error", o_ball_handling: "ball handling", o_net_fault: "net fault",
    o_line_fault: "line fault", o_rotation_fault: "rotation fault", o_other_error: "other error",
    our: "Our", their: "Their",
    f_player: "Player", f_server: "Server", f_receiver: "Receiver",
    p_serve: "Server", p_attack: "Attacker", p_block: "Blocker", p_reception: "Receiver",
    p_reception_opt: "Aced", p_attack_opt: "Blocked attacker",
    g_positive: "good", g_difficult: "poor", g_error: "error",
    needOutcome: "Choose how the rally ended, then save. What you entered stays here until then.", notSaved: "not saved", typeNumber: "Typing #",
    notOnRoster: "is not on the match roster", saved: "Saved", saving: "Saving…", saveFailed: "Save failed",
    lineupTitle: "Starting six, set", zone: "zone", setter: "Setter", libero: "Libero (optional)",
    liberoFor: "replaces at first serve", firstServe: "First serve", atTime: "Taken at video time",
    cancel: "Cancel", save: "Save", subTitle: "Substitution before rally", out: "Out", in: "In",
    timeoutTitle: "Timeout before rally", needLineup: "Enter the starting six (L) to get server suggestions.",
    gap: "Rallies are missing here. If the score does not show who served, the rotation continues once you enter our server or click a zone under “Our rotation”.",
    removeSix: "Remove the starting six", sixLate: "The log of this set starts at rally {n}. Enter the six as they stand there, then click a zone under “Our rotation” in that rally to confirm who stands in it.",
    serveLogged: "The score log says: {who}. If that is wrong, choose the right team here: it corrects rally 1.",
    wrongWinner: "Wrong winner?", wrongWinnerTip: "The scoreboard gave this point to the wrong team",
    winnerTitle: "Who won rally {set}.{rally}?", winnerAsk: "The score log says: {was}. Give this point to: {who}?",
    winnerHow: "The score, who served and our rotation are worked out again from here. Then tag how this rally ended.",
    winnerFixed: "Winner of rally {n} corrected: {who}",
    offHigh: "Set {set} no longer ends on the right score: we have {n} too many. The scoreboard was put right later, so find a rally it gave to us that they won, and correct it too. Until then the tags cannot be sent.",
    offLow: "Set {set} no longer ends on the right score: we have {n} too few. The scoreboard was put right later, so find a rally it gave to them that we won, and correct it too. Until then the tags cannot be sent.",
    staleServer: "Server #{n} was saved here, but that does not fit the score and the rotation. Check who served and save again.", staleTip: "check the server",
    staleEnding: "This does not fit who served, so the rally cannot have ended like this. Choose how it ended and save again.", staleEndTip: "check how it ended",
    whoStands: "Who stands in zone {z}?", standsOne: "One player is enough, the others follow. Not the libero: choose anybody else.",
    standsFix: "Changes the rotation from this rally on. If the whole set is wrong, correct the starting six.",
    rotationOpen: "The log does not show our rotation here. Click a zone and choose who stands there.",
    rotationSeen: "#{player} in zone {zone}", somebodyElse: "Somebody else?",
    existing: "touches known from the video analysis: {n}, your tag adds to them",
    oldOutcome: "Published", compiling: "Compiling…", compileOk: "Candidate is valid",
    compileBad: "Validation failed",
    lgHuman: "tagged", lgAi: "the AI is sure: no check needed", lgVerify: "please check the AI", lgTodo: "to tag",
    kN: "next rally that needs you",
    tutorial: "Tutorial",
    blindOff: "Hide AI suggestions", blindOn: "AI suggestions hidden",
    blindTitle: "Tag without seeing what the AI suggested. Click again to show it.",
    aiLineupHigh: "AI line-up (high confidence) used for this set. L to check or change it.",
    aiLineupLow: "AI line-up to verify: press L. In doubt: {d}",
    aiError: "AI pre-tags could not be read: {e}",
    df_outcome: "outcome", df_player: "player", df_server: "server", df_reception: "reception",
    df_t_serve: "serve time", df_t_end: "end time", df_rally: "rally", df_zones: "zones", df_setter: "setter",
    df_libero: "libero", df_libero_for: "libero replaces", df_first_server: "first server", df_lineup: "line-up",
    aiCol: "AI: {h} ✓ · {l} ? · {o} to tag",
    df_details: "extra details",
    serveTheirs: "Their serve", serveOurs: "Our serve",
    st_float: "float", st_force: "power", zoneWhere: "landed", zoneTip: "Zone {z}. The court is drawn as you see it on the video.",
    theyReceived: "They received it", rc_positive: "good", rc_difficult: "poor", rc_overpass: "straight back to us",
    weReceived: "We received it", at_spike: "spike", at_tip: "tip / roll shot", at_setter_dump: "setter dump", at_free_ball: "free ball",
    attackOurs: "Our attack", attackTheirs: "Their attack", from: "from", fromTip: "Where the attack came from, as you see it on the video",
    fr_left: "left", fr_middle: "middle", fr_right: "right", fr_back: "back row",
    miss: "went", ms_net: "into the net", ms_out: "out", setBy: "Set by", touches1: "1 touch", touches2: "2 touches", touches3: "3 touches",
    touchesTip: "How many touches the attacking team used. A block does not count. Click to change.",
    digLost: "Touched in defence by", digBy: "Dug by", blockTouch: "Off the block of", undefended: "nobody went for it", covered: "Blocked, covered by",
    dg_controlled: "good", dg_difficult: "poor", liberoIn: "Libero #{in} plays for #{out}", offCourt: "Others", noPlayer: "No player",
    addOurs: "+ our attack", addTheirs: "+ their attack",
    allListed: "no attack missing", allTip: "Tick it when no attack of this rally is missing. Only such rallies count towards attack percentages.",
    rallyEnd: "Rally end", wonUs: "We scored", wonThem: "They scored", errorUs: "Our mistake", errorThem: "Their mistake",
    e_attack_error: "attack", e_serve_error: "serve", e_reception_error: "reception", e_ball_handling: "ball handling", e_net_fault: "net",
    e_line_fault: "line", e_rotation_fault: "rotation", e_other_error: "other",
    removeRow: "Remove",
    positions: "Positions", positionsTitle: "Positions in set {set}", positionsHint: "Filled in from the starting six. Correct it where needed, for this set only.",
    positionsNeedSix: "Enter the starting six of this set (L) first.",
    po_setter: "setter", po_outside: "outside", po_middle: "middle", po_opposite: "opposite", po_libero: "libero", liberoBlock: "A libero cannot serve or block.",
    kF: "serve type: float, power", kShiftDigit: "zone where the serve landed", kZ: "type of the attack: spike, tip, setter dump, free ball",
    kShiftZ: "where it came from: left, middle, right, back row", kM: "error: into the net, out", kK: "add the next attack", kO: "no attack is missing",
    kP: "positions in this set",
    kShiftK: "add an attack by the other team",
    legend: "In the list of rallies",
    setLeft: "Set {set}: {left}",
    leftVerify: "{n} to check",
    leftTodo: "{n} to tag",
    leftNone: "all done",
    matchDone: "{t} of {n} rallies done",
    onlyAll: "All",
    onlyOpen: "To do",
    onlyTip: "Show only the rallies that still need you. Saving then goes to the next of those.",
    aiSure: "no check needed",
    aiCheck: "please check:",
    aiDetails: "The optional details below also come from the AI. They count only once you save.",
    saveRight: "Correct, next ⏎",
    undoClear: "↶ Undo clear",
    clearTip: "Delete: empty this rally. You can take it back.",
    allComplete: "All details complete",
    servingUnknown: "The score does not say who served.",
    sync: "Sync",
    source: "Play from",
    wholeVideo: "Whole recording",
    more: "More",
    markTip: "Set to this moment of the video",
    lastAttack: "The attack that ended it",
    lastBlocked: "The attack that was blocked",
    sideUs: "Us",
    sideThem: "Them",
    jumpTip: "See this moment",
    timeSet: "set time",
    timeSetTip: "Save the moment the video is at as the time of this attack",
    orType: "or type the number",
    timeoutBy: "Timeout: {team}",
    subLine: "#{in} in for #{out}",
    receivedBy: "received by",
    alignSwitch: "Choose YouTube under Play from first, then align.",
    recConflict: "A pass error ends the point: choose \"Our reception error\" or \"Their ace\", or change the grade.",
  },
  ru: {
    tagger: "разметка", compile: "Собрать и проверить", pickTitle: "Выберите матч для разметки",
    matchesLoading: "Загружаю матчи…",
    pull: "Обновить с GitHub", pullRunning: "Загружаю свежие матчи с GitHub ({step})…",
    pullDone: "Данные совпадают с GitHub.", pullNew: "Обновлено с GitHub.", pullFailed: "Обновление не удалось",
    pullData: "Данные матчей: {source} {sha}, коммит от {date}.", pullSourceGithub: "GitHub main", pullSourceDeploy: "развёрнутая копия",
    publish: "Отправить разметку", publishConfirm: "Отправить на проверку всю новую разметку, по всем матчам?\nНа сайте она появится после проверки. Можно размечать дальше и отправить ещё раз позже.",
    publishRunning: "Отправляю разметку… Можно размечать дальше.", publishDone: "Отправлено на проверку: {m}.", publishUpdated: "Отправлено на проверку.", publishPr: "Открыть на GitHub",
    publishNoChange: "Нового для отправки нет.", publishEmpty: "Отправлять пока нечего.",
    publishBusy: "Разметка уже отправляется. Попробуйте через минуту.",
    publishFix: "Пока не отправлено: нужно исправить разметку. {e}",
    publishFailed: "Ваша разметка сохранена, но отправить её не удалось. Кому сообщить: {who}.", publishWho: "администратор разметки",
    publishLeftOut: "{m}: не отправлено. Разметка сохранена, кому сообщить: {who}.", publishDetails: "Технические подробности", publishSkipped: "Не вошло:",
    corrected: "Этот розыгрыш исправили после публикации разметки. Показаны исправленные значения.",
    pickHint: "Показаны только опубликованные матчи. Видео идёт с закрытой (по ссылке) загрузки на YouTube или из файла в recordings/video/ на сервере.",
    date: "Дата", opponent: "Соперник", sets: "Партии", rallies: "Розыгрышей в логе", tagged: "Размечено", video: "Видео",
    noVideo: "Для этой части нет видео: в манифесте нет ссылки YouTube, а в recordings/video/ нет файла (поиск по длительности). Укажите его в recordings/work/<id>/tagging/videos.json.",
    srcYoutube: "YouTube", srcFile: "Файл", ytLength: "Видео на YouTube на {d} с {dir} записи, видимо, его обрезали: розыгрыши могут играть не с того места.",
    ytLengthFix: "Если обрезано начало, попробуйте сдвиг {o} с, затем уточните кнопкой «Выровнять» (A).", tryOffset: "Сдвиг {o} с",
    align: "Выровнять",
    ytSetLabel: "YouTube, партия {set}:", ytOwn: "сдвиг {o} с", ytFromPart: "сдвиг {o} с (общий для части)", ytUnaligned: "не выровнено",
    ytSkipped: "нет в видео YouTube", setStart: "Начало партии здесь", skipSet: "Нет на YouTube", unskipSet: "Есть на YouTube",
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
    replay: "Повтор", autoStop: "автостоп", serveMark: "Подача", endMark: "Конец",
    reception: "Приём на их подаче", unsure: "Не уверен",
    clear: "Очистить", saveNext: "Сохранить ⏎", rotation: "Наша расстановка", lineup: "Стартовая шестёрка",
    sub: "Замена", timeout: "Тайм-аут", keys: "Клавиатура",
    kSpace: "пуск / пауза", kR: "повтор розыгрыша", kArrows: "−2 с / +2 с (с Shift: 0,5 с)", kPage: "−30 с / +30 с",
    kA: "выровнять YouTube: нажмите в момент смены счёта этого розыгрыша",
    kY: "начало партии: нажмите на первой подаче этой партии на YouTube",
    kUpDown: "предыдущий / следующий розыгрыш", kSE: "отметить подачу / конец розыгрыша на текущем кадре",
    kDigits: "чем закончился розыгрыш; если открыты номера игроков, наберите номер и нажмите Enter",
    kTab: "следующее поле игрока, сверху вниз (Shift: назад)", kQ: "оценка приёма", kU: "отметить «не уверен»",
    kEnter: "сохранить и перейти дальше", kLBT: "стартовая шестёрка, замена, тайм-аут", kSpeed: "медленнее / быстрее",
    set: "Партия", rally: "Розыгрыш", us: "мы", them: "они",
    o_kill: "атака", o_ace: "эйс", o_block: "блок", o_attack_error: "ошибка в атаке", o_serve_error: "ошибка подачи",
    o_reception_error: "ошибка приёма", o_ball_handling: "ошибка касания", o_net_fault: "касание сетки",
    o_line_fault: "заступ", o_rotation_fault: "ошибка расстановки", o_other_error: "другая ошибка",
    our: "Мы:", their: "Они:",
    f_player: "Игрок", f_server: "Подающий", f_receiver: "Принимающий",
    p_serve: "Подающий", p_attack: "Атакующий", p_block: "Блокирующий", p_reception: "Принимающий",
    p_reception_opt: "Кому эйс", p_attack_opt: "Кого заблокировали",
    g_positive: "хорошо", g_difficult: "плохо", g_error: "ошибка",
    needOutcome: "Выберите, чем закончился розыгрыш, и сохраните. Введённое пока останется здесь.", notSaved: "не сохранено", typeNumber: "Номер #",
    notOnRoster: "нет в заявке на матч", saved: "Сохранено", saving: "Сохранение…", saveFailed: "Ошибка сохранения",
    lineupTitle: "Стартовая шестёрка, партия", zone: "зона", setter: "Связующий", libero: "Либеро (необязательно)",
    liberoFor: "заменяет на первой подаче", firstServe: "Первая подача", atTime: "Время в видео",
    cancel: "Отмена", save: "Сохранить", subTitle: "Замена перед розыгрышем", out: "Ушёл", in: "Вошёл",
    timeoutTitle: "Тайм-аут перед розыгрышем", needLineup: "Введите стартовую шестёрку (L), чтобы видеть подающего.",
    gap: "Здесь пропущены розыгрыши. Если по счёту не понять, кто подавал, расстановка продолжится, когда вы укажете нашего подающего или нажмёте на зону в «Нашей расстановке».",
    removeSix: "Убрать стартовую шестёрку", sixLate: "Запись этой партии начинается с розыгрыша {n}. Введите шестёрку, как она стоит там, затем в этом розыгрыше нажмите на зону в «Нашей расстановке» и подтвердите, кто в ней.",
    serveLogged: "По записи счёта: {who}. Если это неверно, выберите здесь нужную команду: это исправит розыгрыш 1.",
    wrongWinner: "Не тот победитель?", wrongWinnerTip: "На табло очко отдали не той команде",
    winnerTitle: "Кто выиграл розыгрыш {set}.{rally}?", winnerAsk: "По записи счёта: {was}. Отдать это очко: {who}?",
    winnerHow: "Счёт, подача и наша расстановка пересчитаются с этого места. Затем отметьте, чем закончился розыгрыш.",
    winnerFixed: "Победитель розыгрыша {n} исправлен: {who}",
    offHigh: "Партия {set} больше не заканчивается верным счётом: у нас лишних очков — {n}. Табло потом поправили: найдите розыгрыш, который записали нам, а выиграли они, и исправьте его тоже. До этого разметку нельзя отправить.",
    offLow: "Партия {set} больше не заканчивается верным счётом: нам не хватает очков — {n}. Табло потом поправили: найдите розыгрыш, который записали им, а выиграли мы, и исправьте его тоже. До этого разметку нельзя отправить.",
    staleServer: "Здесь сохранён подающий #{n}, но это не сходится со счётом и расстановкой. Проверьте, кто подавал, и сохраните ещё раз.", staleTip: "проверьте подающего",
    staleEnding: "Это не сходится с тем, кто подавал: так розыгрыш закончиться не мог. Выберите, чем он закончился, и сохраните ещё раз.", staleEndTip: "проверьте, чем закончился",
    whoStands: "Кто стоит в зоне {z}?", standsOne: "Достаточно одного игрока, остальные встанут сами. Не либеро: выберите любого другого.",
    standsFix: "Меняет расстановку с этого розыгрыша. Если неверна вся партия, исправьте стартовую шестёрку.",
    rotationOpen: "По записи не видно, как мы стоим. Нажмите на зону и выберите, кто в ней.",
    rotationSeen: "#{player} в зоне {zone}", somebodyElse: "Кто-то другой?",
    existing: "из видеоанализа уже известно касаний: {n}, разметка их дополнит",
    oldOutcome: "Опубликовано", compiling: "Сборка…", compileOk: "Кандидат прошёл проверку",
    compileBad: "Проверка не пройдена",
    lgHuman: "размечено", lgAi: "ИИ уверен: проверка не нужна", lgVerify: "проверьте ИИ", lgTodo: "разметить",
    kN: "следующий розыгрыш, где нужны вы",
    tutorial: "Видеоурок",
    blindOff: "Скрыть подсказки ИИ", blindOn: "Подсказки ИИ скрыты",
    blindTitle: "Размечать, не видя подсказок ИИ. Нажмите ещё раз, чтобы показать их.",
    aiLineupHigh: "Расстановка ИИ (высокая уверенность) используется для партии. L — проверить или изменить.",
    aiLineupLow: "Расстановка ИИ на проверку: нажмите L. Сомнения: {d}",
    aiError: "Не удалось прочитать разметку ИИ: {e}",
    df_outcome: "исход", df_player: "игрок", df_server: "подающий", df_reception: "приём",
    df_t_serve: "время подачи", df_t_end: "время конца", df_rally: "розыгрыш", df_zones: "зоны", df_setter: "связующий",
    df_libero: "либеро", df_libero_for: "либеро вместо", df_first_server: "первая подача", df_lineup: "расстановка",
    aiCol: "ИИ: {h} ✓ · {l} ? · {o} разметить",
    df_details: "подробности",
    serveTheirs: "Их подача", serveOurs: "Наша подача",
    st_float: "планер", st_force: "силовая", zoneWhere: "куда", zoneTip: "Зона {z}. Площадка нарисована так, как вы видите её на видео.",
    theyReceived: "Как приняли", rc_positive: "хорошо", rc_difficult: "плохо", rc_overpass: "сразу вернули нам",
    weReceived: "Наш приём", at_spike: "удар", at_tip: "скидка", at_setter_dump: "скидка связующего", at_free_ball: "перебили",
    attackOurs: "Наша атака", attackTheirs: "Их атака", from: "откуда", fromTip: "Откуда шла атака, как вы видите на видео",
    fr_left: "слева", fr_middle: "центр", fr_right: "справа", fr_back: "задняя линия",
    miss: "мяч ушёл", ms_net: "в сетку", ms_out: "в аут", setBy: "Передача", touches1: "1 касание", touches2: "2 касания", touches3: "3 касания",
    touchesTip: "Сколько касаний сделала атакующая команда. Блок не считается. Нажмите, чтобы изменить.",
    digLost: "В защите коснулся", digBy: "Поднял", blockTouch: "Задел блок", undefended: "никто не пошёл за мячом", covered: "Блок, подстраховал",
    dg_controlled: "хорошо", dg_difficult: "плохо", liberoIn: "Либеро #{in} вместо #{out}", offCourt: "Остальные", noPlayer: "Без номера",
    addOurs: "+ наша атака", addTheirs: "+ их атака",
    allListed: "все атаки указаны", allTip: "Отметьте, если в розыгрыше не пропущено ни одной атаки. Только такие розыгрыши идут в проценты атаки.",
    rallyEnd: "Конец розыгрыша", wonUs: "Мы выиграли мяч", wonThem: "Они выиграли мяч", errorUs: "Наша ошибка", errorThem: "Их ошибка",
    e_attack_error: "атака", e_serve_error: "подача", e_reception_error: "приём", e_ball_handling: "касание", e_net_fault: "сетка",
    e_line_fault: "заступ", e_rotation_fault: "расстановка", e_other_error: "другое",
    removeRow: "Убрать",
    positions: "Амплуа", positionsTitle: "Амплуа в партии {set}", positionsHint: "Заполнено по стартовой шестёрке. Исправьте, где нужно, только для этой партии.",
    positionsNeedSix: "Сначала введите стартовую шестёрку этой партии (L).",
    po_setter: "связующий", po_outside: "доигровщик", po_middle: "центральный", po_opposite: "диагональный", po_libero: "либеро", liberoBlock: "Либеро не может подавать и блокировать.",
    kF: "тип подачи: планер, силовая", kShiftDigit: "зона, куда пришла подача", kZ: "тип атаки: удар, скидка, скидка связующего, перебили",
    kShiftZ: "откуда атака: слева, центр, справа, задняя линия", kM: "ошибка: в сетку, в аут", kK: "добавить следующую атаку", kO: "все атаки указаны",
    kP: "амплуа в этой партии",
    kShiftK: "добавить атаку другой команды",
    legend: "В списке розыгрышей",
    setLeft: "Партия {set}: {left}",
    leftVerify: "проверить {n}",
    leftTodo: "разметить {n}",
    leftNone: "всё готово",
    matchDone: "готово {t} из {n}",
    onlyAll: "Все",
    onlyOpen: "Осталось",
    onlyTip: "Показать только розыгрыши, где нужны вы. После сохранения откроется следующий такой.",
    aiSure: "проверка не нужна",
    aiCheck: "проверьте:",
    aiDetails: "Необязательные подробности ниже тоже от ИИ. Они учитываются, только когда вы сохраните.",
    saveRight: "Верно, далее ⏎",
    undoClear: "↶ Вернуть",
    clearTip: "Delete: очистить розыгрыш. Это можно вернуть.",
    allComplete: "Все подробности указаны",
    servingUnknown: "По счёту не видно, кто подавал.",
    sync: "Синхр.",
    source: "Источник",
    wholeVideo: "Вся запись",
    more: "Ещё",
    markTip: "Поставить на этот момент видео",
    lastAttack: "Атака, которой всё закончилось",
    lastBlocked: "Атака, которую заблокировали",
    sideUs: "Мы",
    sideThem: "Они",
    jumpTip: "Посмотреть этот момент",
    timeSet: "время",
    timeSetTip: "Записать текущий момент видео как время этой атаки",
    orType: "или наберите номер",
    timeoutBy: "Тайм-аут: {team}",
    subLine: "#{in} вместо #{out}",
    receivedBy: "принял",
    alignSwitch: "Сначала выберите YouTube в поле «Источник», затем выравнивайте.",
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
  undo: null, span: null, drag: null, only: localStorage.getItem("tagger.only") === "1",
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
  $("#blindBtn").textContent = t(S.blind ? "blindOn" : "blindOff");
  $("#blindBtn").className = `btn${S.blind ? " on" : ""}`;
  $("#blindBtn").setAttribute("aria-pressed", String(!!S.blind));
  $("#blindState").hidden = !S.blind;  // it stays on in this browser, so it must be easy to see
  $("#blindBtn").title = $("#blindState").title = t("blindTitle");
}

function applyLang() {
  document.documentElement.lang = lang;
  document.querySelectorAll("[data-i18n]").forEach((n) => { n.textContent = t(n.dataset.i18n); });
  document.querySelectorAll("[data-i18n-title]").forEach((n) => { n.title = t(n.dataset.i18nTitle); });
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
  };
}
// Changes what the page holds for a rally (its tag, and whether a person cleared it, which also rejects the AI's tag)
// at once, and sends the event. A failed change goes back to what the server last confirmed, unless a newer change of
// the same rally is on its way. Resolves to false when it went back.
function makeChanger(state, saves, send) {
  const held = (k) => ({ tag: state().rallies[k] ?? null, cleared: state().cleared?.[k] ?? null });
  const hold = (k, { tag, cleared }) => {
    if (tag) state().rallies[k] = tag; else delete state().rallies[k];
    if (cleared) (state().cleared ||= {})[k] = cleared; else delete state().cleared?.[k];
  };
  return { held, async change(k, next, event) {
    const id = saves.begin(k, held(k));
    hold(k, next);
    const undo = saves.done(k, id, next, await send(event));
    if (undo) hold(k, undo.restore);
    return !undo;
  } };
}
/* save-tracker:end */
const rallies = makeChanger(() => S.state, makeSaveTracker(), (ev) => sendEvent(ev));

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
  const seen = Object.fromEntries(Object.values(S.state.rotations || {}).filter((x) => x.set === set).map((x) => [x.rally, x]));
  const out = rotations(lineup, subsFor(set), S.rows.filter((r) => r.set === set), named, seen);
  for (const x of Object.values(out)) x.label = LABEL_BY_SETTER_ZONE[x.setterZone];
  return out;
}
// Who served each rally: from the score log, else who won the rally before, else the line-up's first server.
// Who served first, as a person entered it here, corrects the log (same rule as tag_compile.correct_first_serves).
function fillServing() {
  S.off = correctWinners(S.rows, S.state.winners || {});
  S.rows.forEach((r, i) => {
    const told = r.rally === 1 && S.state.lineups[String(r.set)];
    r.serving = told ? told.first_server : servingOf(r, S.rows[i - 1], lineupFor(r.set)?.first_server);
  });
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
// undefined: not chosen yet, so our setter; null: cleared by hand. Nobody sets their own attack.
const setterOf = (a, setter, attacker) => {
  const by = a.setter === undefined ? setter ?? null : a.setter;
  return by === (attacker ?? null) ? null : by;
};
function attackToSave(side, a, ended, player, setter) {
  const fields = attackFields(side, a, ended), out = {};
  for (const k of fields) if (a[k] != null) out[k] = a[k];
  out.touches = touchesOf(a);
  if (a.t != null) out.t = a.t;
  delete out.setter;
  const by = fields.includes("setter") ? setterOf(a, setter, player) : null;
  if (by != null) out.setter = by;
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
// When an attack that is noted now was hit: the moment the video is at, if it can be that attack. After the attacks
// noted before it, and inside the rally (from, to). Somebody who fills in the list afterwards gets no times.
function momentOf(attacks, end, at, from, to) {
  const last = Math.max(from, ...(attacks || []).map((a) => a.t ?? from));
  return at != null && at > last && at < Math.min(to, end?.t ?? to) ? Math.round(at * 100) / 100 : undefined;
}
// A note about the video, cut at the moments it names: ["Check ", 1045.5, "."]. Only numbers inside the rally count.
function momentsIn(note, from, to) {
  const out = [];
  let rest = 0;
  // Small numbers without a unit or a decimal are shirts and scores.
  for (const m of note.matchAll(/(?<![#\p{L}\d.:])(?:(\d{1,3}):([0-5]\d(?:\.\d+)?)|(\d{1,5}(?:\.\d+)?))(?!\.?\d|:)(\s?s\b)?(?!\p{L})/gu)) {
    const at = m[3] ? Number(m[3]) : 60 * m[1] + Number(m[2]);
    if (at < from || at > to || m[3] && at < 300 && !m[4] && !m[3].includes(".")) continue;
    out.push(note.slice(rest, m.index), at);
    rest = m.index + m[0].length;
  }
  return [...out, note.slice(rest)].filter((x) => x !== "");
}
// What is still open in a rally; [] when every detail is there. role: whom the result names (playerRole). What may
// simply not have happened (a touch on the block, a covered block) is never missing.
function missingDetails(d, r, role, setter) {
  const x = d.details || {}, out = [], need = (ok, name) => { if (!ok) out.push(name); };
  if (!d.outcome) return ["outcome"];
  const serveEnded = SERVE_ENDINGS.includes(d.outcome), serve = x.serve || {};
  if (role) need((role === "serve" ? d.server ?? d.player : d.player ?? (role.startsWith("reception") ? d.reception?.player : null)) != null, "player");
  if (r.serving !== "unknown" || serveEnded) {
    need(serve.type, "serve.type");
    need(d.outcome === "serve_error" ? serve.miss : serve.zone, d.outcome === "serve_error" ? "serve.miss" : "serve.zone");
    if (r.serving === "us" && !serveEnded) need(d.server != null, "server");
  }
  if (serveEnded) return out;
  if (d.outcome !== "reception_error") {
    if (r.serving === "them") need(d.reception?.player != null && d.reception.grade, "reception");
    if (r.serving === "us") {
      need(x.received, "received");
      if (x.received === "overpass") need(x.received_dig?.player != null && x.received_dig.grade, "received_dig");
    }
  }
  const attack = (side, a, ended, name, attacker) => {
    const fields = attackFields(side, a, ended);
    for (const k of ["type", "from", "miss"]) if (fields.includes(k)) need(a[k], `${name}.${k}`);
    if (fields.includes("player")) need(a.player != null, `${name}.player`);
    if (fields.includes("setter")) need(setterOf(a, setter, attacker) != null, `${name}.setter`);
    if (!fields.includes("dig")) return;
    const dug = a.dig?.player != null, touched = a.block_touch?.player != null;
    need(ended ? dug || touched || a.undefended : a.dig ? dug && a.dig.grade : touched, `${name}.dig`);
  };
  (x.attacks || []).forEach((a, i) => attack(a.side, a, null, i, a.player));
  const side = endSide(d.outcome, r.winner);
  if (side) attack(side, x.end || {}, d.outcome, "end", d.player);
  need(x.all_attacks, "all_attacks");
  return out;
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
// Who plays where in each set (same rule as rally_details.positions_by_set).
const SERVICE_ORDER = ["setter", "outside", "middle", "opposite", "outside", "middle"];
function positionsBySet(lineups, subs, matchWide = {}, chosen = {}) {
  const out = {}, seen = {};
  for (const ev of lineups) {
    const at = ev.zones.indexOf(ev.setter);
    let here = {};
    SERVICE_ORDER.forEach((name, i) => { here[ev.zones[(at + i) % 6]] = name; });
    if (ev.libero_for != null && here[ev.libero_for] !== "middle") here = {};
    for (const s of subs.filter((x) => x.set === ev.set).sort((a, b) => a.before_rally - b.before_rally)) {
      if (here[s.out]) here[s.in] ??= here[s.out];
    }
    if (ev.libero != null) here[ev.libero] = "libero";
    out[ev.set] = here;
    for (const [shirt, name] of Object.entries(here)) (seen[shirt] ||= new Set()).add(name);
  }
  for (const ev of lineups) {
    for (const n of playersOf(ev, subs)) if (matchWide[n] && !(seen[n]?.size > 1)) out[ev.set][n] = matchWide[n];
  }
  for (const [set, here] of Object.entries(chosen)) Object.assign(out[set] ||= {}, here);
  return Object.fromEntries(Object.entries(out).filter(([, here]) => Object.keys(here).length));
}
// Everybody who plays in the set of this line-up.
function playersOf(lineup, subs) {
  const all = [...lineup.zones, lineup.libero, ...subs.filter((x) => x.set === lineup.set).map((x) => x.in)];
  return [...new Set(all.filter((n) => n != null))];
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
// Who really won the rallies that the scoreboard gave to the other team (same rule as tag_compile.correct_winners).
// r.log: what the score log says. Works out the scores and who served the next rally again, and returns by how many
// points we end too high in each set, for the sets where the score does not come out.
function correctWinners(rows, winners) {
  const off = {};
  rows.forEach((r, i) => {
    const won = winners[`${r.set}:${r.rally}`]?.winner || r.log.winner, d = off[r.set] || 0, before = rows[i - 1];
    const us = Number(r.log.score_us_before) + d, them = Number(r.log.score_them_before) - d;
    Object.assign(r, { winner: won, score_us_before: us, score_them_before: them, score_us_after: us + (won === "us" ? 1 : 0), score_them_after: them + (won === "them" ? 1 : 0) });
    r.logged = before && before.set === r.set && before.rally === r.rally - 1 && before.winner !== before.log.winner ? before.winner : r.log.serving;
    off[r.set] = d + (won === "us" ? 1 : 0) - (r.log.winner === "us" ? 1 : 0);
  });
  return Object.fromEntries(Object.entries(off).filter(([, d]) => d));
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
// Who holds each place of the service order at a rally: the starting six (zone 1 first) after the substitutions.
function placesAt(lineup, subs, rally) {
  let places = lineup.zones.slice(), covered = coveredByLibero(lineup);
  for (const sb of subs.filter((x) => x.before_rally <= rally).sort((a, b) => a.before_rally - b.before_rally)) {
    places = places.map((p) => (p === sb.out ? sb.in : p));
    covered = covered.map((p) => (p === sb.out ? sb.in : p));
  }
  return { places, covered };
}
// How often we rotated between two logged rallies, or null when the log leaves it open. before: null at the set's start.
function turnsBetween(before, r, firstServer) {
  const p = before || { rally: 0, winner: firstServer, score_us_after: 0, score_them_after: 0 };
  if (before && p.winner === "us" && p.serving === "unknown") return null;  // perhaps a side-out, perhaps not
  const won = before && p.winner === "us" && p.serving === "them" ? 1 : 0, missing = r.rally - p.rally - 1;
  if (missing <= 0) return won;
  const us = Number(r.score_us_before) - Number(p.score_us_after), them = Number(r.score_them_before) - Number(p.score_them_after);
  const n = us + them === missing ? sideOutsMissed(p.winner, us, them, r.serving) : null;
  return n == null ? null : won + n;
}
// Where we stood in each rally of a set, from the starting six, the score and the substitutions. Where the log leaves
// it open, one player whose place is known decides: seen (by rally: {zone, player}, wins over the score), or our server.
// From there it is followed both ways, as far as the log is clear. named(r): the server a person gave.
function rotations(lineup, subs, rows, named, seen = {}) {
  const out = {}, setter = lineup.zones.indexOf(lineup.setter);
  const at = rows.map((r) => placesAt(lineup, subs, r.rally)), turns = rows.map((r, i) => turnsBetween(rows[i - 1], r, lineup.first_server));
  const turned = [];  // rotations since the start, null when unknown
  rows.forEach((r, i) => {
    const mark = seen[r.rally], place = mark?.player != null ? at[i].places.indexOf(mark.player) : -1;
    const before = i ? turned[i - 1] : 0;
    turned[i] = place >= 0 ? place - (mark.zone - 1) : before != null && turns[i] != null ? before + turns[i] : null;
    if (turned[i] == null && r.serving === "us") {
      const server = at[i].places.indexOf(named(r));
      if (server >= 0) turned[i] = server;
    }
  });
  for (let i = rows.length - 1; i > 0; i--) if (turned[i - 1] == null && turned[i] != null && turns[i] != null) turned[i - 1] = turned[i] - turns[i];
  rows.forEach((r, i) => {
    if (turned[i] == null) return;
    const n = ((turned[i] % 6) + 6) % 6, { places, covered } = at[i], zones = places.slice(n).concat(places.slice(0, n));
    const away = liberoReplaces(zones, covered, r.serving);
    out[r.rally] = {
      libero: away == null ? null : { in: lineup.libero, out: away },
      onCourt: zones.map((p) => (p === away ? lineup.libero : p)),
      setter: zones.includes(lineup.setter) ? lineup.setter : null,
      setterZone: ((setter - n + 6) % 6) + 1,  // also when somebody came in for the setter
      zones, server: r.serving === "us" ? zones[0] : null,
    };
  });
  return out;
}
// The middle whom the libero replaces at the first serve, or null: the one in the back row, unless they serve first.
function middleInBack(zones, setter, firstServer) {
  const at = zones.indexOf(setter);
  if (at < 0) return null;
  const i = [(at + 2) % 6, (at + 5) % 6].find((x) => [0, 4, 5].includes(x));
  return i === 0 && firstServer === "us" ? null : zones[i] ?? null;
}
/* details:end */

/* ---------------- AI pre-tags ---------------- */
// human: a person tagged it. ai: AI high confidence, counts as done. verify: AI low.
// todo: nothing yet (red). A person's tag always wins over the AI's.
// The AI's tag for a rally, unless a person cleared the rally (rejecting it).
const aiFor = (r) => (S.state.cleared?.[key(r)] || S.state.winners?.[key(r)]?.winner ? null : S.ai.rallies[key(r)]);
function statusOf(r) {
  if (S.state.rallies[key(r)]) return "human";
  const ai = aiFor(r);
  return ai ? (ai.confidence === "high" ? "ai" : "verify") : "todo";
}
const needsYou = (r) => ["verify", "todo"].includes(statusOf(r));
function nextNeedingYou() {
  for (let n = 1; n < S.rows.length; n++) {
    const i = (S.idx + n) % S.rows.length;
    if (needsYou(S.rows[i])) return go(i);
  }
  return false;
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
  S.open = S.zone = null;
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
    get: () => (nested ? a[field]?.player : field === "setter" ? setterOf(a, ourSetter(), id === "end" ? S.draft.player : a.player) : a[field]) ?? null,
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
const likelySide = () => nextSide(S.draft.details.attacks || [], cur().serving, S.draft.details.received);
function addAttack(side = likelySide()) {
  const d = S.draft, x = d.details;
  if (!canHaveEarlier()) return;
  const rows = (x.attacks ||= []);
  if (rows.length >= 30) return;
  const w = window_(S.idx);
  const t_ = w ? momentOf(rows, x.end, now(), d.t_serve ?? w.start, Math.min(d.t_end ?? Infinity, w.end - 0.5)) : undefined;
  rows.push({ side, t: t_ });
  S.row = rows.length - 1;
  S.live ||= !d.outcome;
  askRow(S.row);
  renderRally();
  reveal($("#attackRows .open"));
  placeNumbers();
}
// Brings a row into view inside the list of fields; the page itself stays where the person is working.
function reveal(node) {
  const box = $("#fields");
  if (!node || box.scrollHeight <= box.clientHeight) return;
  const a = node.getBoundingClientRect(), b = box.getBoundingClientRect();
  if (a.bottom > b.bottom) box.scrollTop += Math.min(a.bottom - b.bottom, a.top - b.top);
  else if (a.top < b.top) box.scrollTop -= b.top - a.top;
}
const canHaveEarlier = () => !SERVE_ENDINGS.includes(S.draft.outcome);

function group(label, title, ...kids) {
  return el("div", { class: "group", title }, label ? el("span", { class: "muted small" }, label) : null, ...kids);
}
// keys: one per value. hint: the key that steps through all of them.
function choice(label, values, value, onPick, prefix, { keys, title, hint } = {}) {
  return group(label, title, hint ? el("span", { class: "kbd" }, hint) : null, el("div", { class: "seg" }, ...values.map((v, i) => el("button", {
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
  const rot = rotationFor(cur().set)[cur().rally], six = rot?.onCourt || [], roster = S.match.roster;
  const liberos = new Set(roster?.liberos || []), value = fieldFor(S.target).get(), noLibero = notForLibero(S.target);
  const button = (n, zone) => el("button", {
    class: `btn num${liberos.has(n) ? " libero" : ""}${value === n ? " on" : ""}`,
    disabled: noLibero && liberos.has(n), title: noLibero && liberos.has(n) ? t("liberoBlock") : null, onclick: () => setNumber(n),
  }, zone ? el("small", {}, String(zone)) : null, String(n));
  const rest = (roster?.numbers || []).filter((n) => !six.includes(n));
  const label = at.firstChild.textContent.trim();
  box.setAttribute("aria-label", label);
  box.replaceChildren(
    el("div", { class: "numbers-head" }, el("b", {}, label),
      S.typed ? el("span", {}, `${t("typeNumber")}${S.typed} ⏎`) : el("span", { class: "muted small or-type" }, t("orType")),
      el("button", { class: "btn small", onclick: () => setNumber(null) }, t("noPlayer"))),
    // The six on court stand as in the small court beside the list.
    six.length ? el("div", { class: "court pick" }, ...[4, 3, 2, 5, 6, 1].map((z) => button(six[z - 1], z))) : "",
    rest.length ? el("div", { class: "numpad" }, six.length ? el("span", { class: "muted small" }, t("offCourt")) : null, ...rest.map((n) => button(n))) : "");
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
  const foot = stuck ? bottom : Math.min(bottom, $(".rally-foot").getBoundingClientRect().top);
  const y = under + box.offsetHeight > foot && over >= (stuck ? top : $("#fields").getBoundingClientRect().top) ? over : stuck ? under : Math.max(top, Math.min(under, bottom - box.offsetHeight));
  box.style.top = `${y - panel.top}px`;
  box.style.left = `${Math.max(8, Math.min(b.left - panel.left, panel.width - box.offsetWidth - 8))}px`;
}
// A click elsewhere in the rally's fields closes the numbers. The video does not: people replay it to read a
// shirt. Neither does the same row, as long as its number is still missing.
function closeNumbers(e) {
  if (!S.open || e.target.closest("#numbers, [data-target], .watch, dialog")) return;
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
    out.push(choice(t("from"), ATTACK_FROM, asSeen(side, a.from), (v) => { S.row = row; pick(a, "from", asSeen(side, v)); }, "fr_", { title: `${t("fromTip")} (Shift + Z X C V)` }));
  }
  if (has("miss")) out.push(choice(t("miss"), MISSES, a.miss, (v) => { S.row = row; pick(a, "miss", v); }, "ms_", { hint: "M" }));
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
// The time of an attack: see it, or set it to the moment the video is at.
const timeOf = (a, set) => [a.t != null ? moment(a.t) : null, set && S.player ? el("button", { class: "set-time", title: t("timeSetTip"), onclick: () => { const at = now(); if (at != null) { a.t = round(at); renderRally(); } } },
  a.t != null ? "⏱" : `⏱ ${t("timeSet")}`) : null];
// The moment of an attack, as a link to it in the video.
const moment = (time, prefix = "") => el("button", { class: "at", title: t("jumpTip"), onclick: (e) => { e.currentTarget.blur(); jumpTo(time); } }, prefix + fmt(time));
function attackSummary(a) {
  const bits = [a.player != null && a.side === "us" ? `#${a.player}` : null, a.type && t("at_" + a.type),
    a.from && t("fr_" + asSeen(a.side, a.from)),
    a.side === "us" && attackFields("us", a, null).includes("setter") && setterOf(a, ourSetter(), a.player) != null ? `${t("setBy")} #${setterOf(a, ourSetter(), a.player)}` : null, a.dig?.player != null ? `${t("digBy")} #${a.dig.player}${a.dig.grade ? ` (${t("dg_" + a.dig.grade)})` : ""}` : null,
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
    choice(null, SERVE_TYPES, serve.type, (v) => pick(serve, "type", v), "st_", { hint: "F" }),
    d.outcome === "serve_error" ? choice(t("miss"), MISSES, serve.miss, (v) => pick(serve, "miss", v), "ms_", { hint: "M" })
      : group(t("zoneWhere"), null, el("div", { class: `mini-court ${receiving}` }, ...zonesAsSeen(receiving).map((z) => el("button", {
        class: serve.zone === z ? "on" : "", title: `${t("zoneTip", { z })} (Shift + ${z})`, "aria-label": t("zoneTip", { z }), "aria-pressed": String(serve.zone === z),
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
    }, "g_", { hint: "Q" })]
      : SERVE_ENDINGS.includes(d.outcome) || d.outcome === "reception_error" ? null : [
        choice(null, RECEIVED, x.received, (v) => { x.received = x.received === v ? undefined : v; askReturned(); renderRally(); }, "rc_", { hint: "Q" }),
        ...(x.received === "overpass" ? [numberButton("received.dig", t("digBy")),
          x.received_dig ? choice(null, ["controlled", "difficult"], x.received_dig.grade, (v) => pick(x.received_dig, "grade", v), "dg_") : ""] : [])];
  flowRow($("#receptionRow"), receiving, t(receiving === "us" ? "weReceived" : "theyReceived"), reception);

  // 3. The attacks, first to last. One is open at a time.
  const rows = canHaveEarlier() ? x.attacks || [] : [], side = endSide(d.outcome, r.winner);
  $("#attackRows").replaceChildren(...rows.map((a, i) => {
    const open = S.row === i, show = () => { S.row = i; askRow(i); renderRally(); };
    return el("li", { class: `flow-row ${a.side}${open ? " open" : ""}` },
      open ? el("div", { class: "flow-name" }, `${i + 1}. `, el("div", { class: "seg sides" }, ...["us", "them"].map((v) => el("button", {
        class: `btn ${v}${a.side === v ? " on" : ""}`, "aria-pressed": String(a.side === v), onclick: () => {
          if (a.side === v) return;
          rows[i] = { side: v, type: a.type, touches: a.touches, t: a.t };
          show();
        } }, t(v === "us" ? "sideUs" : "sideThem")))))
        : el("button", { class: "flow-name", onclick: show }, `${i + 1}. ${t(a.side === "us" ? "attackOurs" : "attackTheirs")}`),
      open ? el("div", { class: "details" }, ...attackControls(i)) : el("button", { class: "summary", onclick: show }, attackSummary(a)),
      el("div", { class: "row-end" }, ...timeOf(a, open),
        el("button", { class: "remove", title: t("removeRow"), "aria-label": t("removeRow"),
          onclick: () => { rows.splice(i, 1); S.row = "end"; S.target = "player"; S.open = null; renderRally(); } }, "×")));
  }));
  const add = $("#addRow"), next = likelySide();
  add.hidden = !canHaveEarlier();
  add.replaceChildren(...["us", "them"].map((v) => el("button", { class: `btn add ${v}${v === next ? " likely" : ""}`, onclick: () => addAttack(v) },
    v === next ? el("span", { class: "kbd" }, "K") : null, t(v === "us" ? "addOurs" : "addTheirs"))));

  // 4. How it ended, with the attack that ended it.
  const outcomes = (list, ...more) => el("div", { class: "outcomes" }, ...list.map((o) => el("button", {
    class: `btn outcome${d.outcome === o.o ? " on" : ""}`, title: outcomeLabel(o.o, o.actor), "aria-pressed": String(d.outcome === o.o),
    onclick: () => chooseOutcome(o.o),
  }, el("span", { class: "kbd" }, o.key), t((EARNED.includes(o.o) ? "o_" : "e_") + o.o))), ...more);
  const all = outcomeOptions(r), earned = all.filter((o) => EARNED.includes(o.o)), errors = all.filter((o) => !EARNED.includes(o.o));
  // What is published counts only until somebody chose, or when it says something else.
  const published = r.outcome === "unknown" || S.blind || d.outcome === r.outcome ? null
    : el("span", { class: `published small ${d.outcome ? "differs" : "muted"}` }, `${t("oldOutcome")}: ${outcomeLabel(r.outcome, r.actor)}`);
  $("#endBlock").className = `end-block ${r.winner}`;
  flowRow($("#endRow"), "", [t("rallyEnd"), published], [
    el("span", { class: "muted small" }, t(r.winner === "us" ? "wonUs" : "wonThem")), outcomes(earned, ...buttons.other),
    el("span", { class: "muted small" }, t(r.winner === "us" ? "errorThem" : "errorUs")), outcomes(errors),
  ]);
  flowRow($("#endAttack"), "", side && [el("span", { class: `side ${side}` }, t(side === "us" ? "sideUs" : "sideThem")),
    t(d.outcome === "block" ? "lastBlocked" : "lastAttack"), el("span", { class: "row-end" }, ...timeOf(x.end ||= {}, true))], side && [...buttons.end, ...attackControls("end")]);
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
    if (dirty()) warn(t("needOutcome")); else if (advance) goNext();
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
  await store(ev, () => { if (!advance || !goNext()) { loadDraft(); renderAll(); } });
}
// Saves a tag for the open rally. The page moves on at once (then). If the save fails, what was entered is still
// there to save again.
async function store(ev, then) {
  const k = `${ev.set}:${ev.rally}`, kept = snapshot();
  const done = rallies.change(k, { tag: ev, cleared: null }, ev);
  S.clean = essence(S.draft);  // saved: nothing to keep when leaving
  delete S.unsaved[k];
  if (S.undo?.k === k) S.undo = null;
  then();
  if (!await done) keepFailed(k, kept);
}
// A change of rally k did not reach the server. kept: what the person had entered. Anything newer wins.
function keepFailed(k, kept) {
  const here = key(cur()) === k;
  if (here && dirty()) S.unsaved[k] = snapshot(); else if (kept) S.unsaved[k] ??= kept;
  if (here) loadDraft();  // compares with what the server has
  renderAll();
}
// Empties the rally. S.undo holds what was there, until something new is entered or saved.
async function clearRally() {
  const r = cur(), k = key(r), before = rallies.held(k), kept = dirty() ? snapshot() : null;
  const saved = !!before.tag || !!aiFor(r);  // else only something that was never saved goes away
  if (!saved && !kept) return;
  S.undo = { k, kept, before: saved ? before : null };
  // Clearing also rejects the AI's tag for this rally: it stays open until someone tags it.
  const clear = { type: "rally", set: r.set, rally: r.rally, outcome: null };
  const done = saved ? rallies.change(k, { tag: null, cleared: clear }, clear) : true;
  delete S.unsaved[k];
  loadDraft();
  renderAll();
  if (await done) return;
  if (S.undo?.k === k) S.undo = null;
  keepFailed(k, kept);
}
const canUndo = () => S.undo?.k === key(cur()) && !S.state.rallies[S.undo.k] && !dirty();
async function undoClear() {
  const { k, kept, before } = S.undo;
  S.undo = null;
  let done = true;
  if (before?.tag) {
    const { by: _, at: __, corrected: ___, ...ev } = before.tag;
    done = rallies.change(k, { tag: ev, cleared: null }, ev);
  } else if (before) done = rallies.change(k, before, { type: "remove", id: `clear:${k}` });
  if (kept) S.unsaved[k] = kept;
  loadDraft();
  renderAll();
  const shown = before?.tag ? snapshot() : kept;
  if (await done) return;
  if (!before.tag) S.undo ??= { k, kept, before };  // to try again
  keepFailed(k, shown);
}


function go(i) {
  if (i < 0 || i >= S.rows.length) return false;
  keepDraft();
  S.idx = i;
  S.drag = null;
  loadDraft();
  renderAll();
  $("#fields").scrollTop = 0;
  playRally();
  return true;
}
const goNext = () => (S.only ? nextNeedingYou() : go(S.idx + 1));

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
    time: () => (live() ? Math.max(0, yt.getCurrentTime() - offset) : null),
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
  $("#sourceRow").hidden = srcs.length < 2;
  sel.replaceChildren(...srcs.map((k) => el("option", { value: k }, t(k === "youtube" ? "srcYoutube" : "srcFile"))));
  if (!srcs.length) {
    // No video for this rally: drop the previous player so its position can't
    // become this rally's serve or end mark.
    S.player?.pause();
    for (const p of Object.values(S.players)) p.node.hidden = true;
    S.player = null;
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
  const had = !!S.player, seen = ensureVideo(cur());
  S.stopAt = null;
  if (had === !!S.player) renderLine(); else renderRally();  // some buttons need a video
  if (!seen) return;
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
  if (!v?.youtube) return;
  if (S.player?.kind !== "youtube") return warn(t("alignSwitch"));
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
// Moves the video. Playing on from there still stops at the end of the rally, unless that lies behind us.
function seekTo(x) {
  if (!S.player) return;
  const w = window_(S.idx);
  S.stopAt = w && x < w.end ? w.end : null;
  S.player.seek(x);
}
function nudge(d) { seekTo(Math.max(0, (now() ?? 0) + d)); }
// Shows one moment of the rally, from just before it.
function jumpTo(x) { if (S.player) { seekTo(Math.max(0, x - 1.5)); S.player.play(); } }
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
  const x = S.drag ?? S.player.time();
  if (x == null) return;
  if (!S.seeking) $("#clock").textContent = fmt(x);
  const icon = S.player.paused() ? "▶" : "❚❚";
  if ($("#playIcon").textContent !== icon) $("#playIcon").textContent = icon;
  const bar = $("#seek"), v = S.match.videos.find((y) => y.video_id === cur()?.video_id);
  if (v && !S.seeking) { bar.max = String(Math.round(v.duration)); bar.value = String(Math.round(x)); }
  if (S.span) {
    const at = `${Math.max(0, Math.min(100, placeOf(x)))}%`;
    $("#lineHead").style.left = $("#linePlayed").style.width = at;
  }
  if ($("#autoStop").checked && S.stopAt != null && S.drag == null && x >= S.stopAt && !S.player.paused()) {
    S.player.pause(); S.stopAt = null;
  }
}

/* ---------------- the rally as a line ---------------- */
// Marks for the serve, each attack with a time, the end, and the moments the AI asks about.
const placeOf = (x) => (100 * (x - S.span.from)) / (S.span.to - S.span.from);
function renderLine() {
  const r = cur(), d = S.draft, w = window_(S.idx), x = d.details;
  $("#line").hidden = !w || !S.player;
  S.span = null;
  if (!w || !S.player) { S.drag = null; return; }
  const rows = canHaveEarlier() ? x.attacks || [] : [], side = endSide(d.outcome, r.winner), marks = [];
  const mark = (at, cls, label, title) => { if (at != null && at > w.start - 60 && at < w.end + 60) marks.push({ at, cls, label, title }); };
  for (const m of aiDoubts(r).flatMap((y) => y.parts.filter((z) => typeof z === "number"))) mark(m, "ask", "?", t("jumpTip"));
  mark(d.t_serve, r.serving, lang === "ru" ? "П" : "S", t("serveMark"));
  rows.forEach((a, i) => mark(a.t, a.side, String(i + 1), t(a.side === "us" ? "attackOurs" : "attackTheirs")));
  if (side) mark(x.end?.t, side, String(rows.length + 1), t("lastAttack"));
  mark(d.t_end, "flag", t("endMark"), t("rallyEnd"));
  S.span = { from: Math.max(0, Math.min(w.start, ...marks.map((m) => m.at - 1))), to: Math.max(w.end, ...marks.map((m) => m.at + 1)) };
  $("#lineFrom").textContent = fmt(S.span.from); $("#lineTo").textContent = fmt(S.span.to);
  $("#lineMarks").replaceChildren(...marks.map((m) => {
    const b = el("button", { class: `mark ${m.cls}`, title: `${m.title} · ${fmt(m.at)}`, onclick: () => { b.blur(); jumpTo(m.at); } }, m.label);
    b.style.left = `${placeOf(m.at)}%`;
    return b;
  }));
  tick();
}
function lineDrag(line) {
  let sent = 0;
  const at = (e) => {
    const b = line.getBoundingClientRect();
    return S.span.from + Math.max(0, Math.min(1, (e.clientX - b.left) / b.width)) * (S.span.to - S.span.from);
  };
  line.addEventListener("pointerdown", (e) => {
    if (e.button || !S.span || !S.player || e.target.closest("button")) return;
    line.setPointerCapture(e.pointerId);
    S.drag = at(e); tick();
  });
  line.addEventListener("pointermove", (e) => {
    if (S.drag == null || !S.span) return;
    S.drag = at(e); tick();
    if (Date.now() - sent > 150) { sent = Date.now(); S.player?.seek(S.drag); }  // follow the hand, but not with every pixel
  });
  const drop = () => { const x = S.drag; S.drag = null; if (x != null) seekTo(x); };
  for (const end of ["pointerup", "pointercancel", "lostpointercapture"]) line.addEventListener(end, drop);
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
    el("span", { class: r.winner }, sc(r.score_us_after, r.score_them_after)),
    el("button", { class: "btn small", title: t("wrongWinnerTip"), onclick: winnerDialog }, t("wrongWinner")));
  const off = S.off[r.set];
  $("#scoreOff").hidden = !off;
  $("#scoreOff").textContent = off ? t(off > 0 ? "offHigh" : "offLow", { n: Math.abs(off), set: r.set }) : "";
  const n = S.match.existing_actions[key(r)], tag = S.state.rallies[key(r)];
  $("#rallyTitle").title = n && !tag && !S.blind ? t("existing", { n }) : "";
  $("#rallyMeta").textContent = r.serving === "unknown" ? t("servingUnknown") : "";
  for (const [id, at] of [["#tServe", d.t_serve], ["#tEnd", d.t_end]]) $(id).textContent = at == null ? "–" : fmt(at).split(".")[0];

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
  $("#lineupHint").replaceChildren(...(lineupFor(r.set) ? [] : [aiSix ? t("aiLineupLow", { d: doubtsText(aiSix.doubts) }) : t("needLineup"),
    el("button", { class: "btn", onclick: lineupDialog }, el("span", { class: "kbd" }, "L"), " ", t("lineup"))]), lineupFor(r.set) && !rot ? t("rotationOpen") : "");
  $("#unsure").checked = !!d.unsure;
  $("#allRow").hidden = !d.outcome || !canHaveEarlier();
  $("#allAttacks").checked = !!d.details.all_attacks;
  const open = missingDetails(d, r, role, ourSetter());
  $("#complete").textContent = open.length ? "" : `✓ ${t("allComplete")}`;
  const undo = canUndo(), clear = $("#clearBtn");
  clear.textContent = t(undo ? "undoClear" : "clear");
  clear.title = undo ? "" : t("clearTip");
  clear.disabled = !undo && !tag && !ai && !dirty();
  $("#saveBtn").textContent = t(statusOf(r) === "verify" && !dirty() ? "saveRight" : "saveNext");

  warn(staleEnding(tag, r) ? t("staleEnding") : staleServer(tag, r, rot) ? t("staleServer", { n: tag.server }) : tag?.corrected ? t("corrected") : "");
  $("#rallyList .cur")?.classList.remove("cur");
  $(`#rallyList li[data-i="${S.idx}"]`)?.classList.add("cur");
  showCurrent();
  renderCourt(rot);
  renderLine();
  renderNumbers();
}

// Scrolls the list only: on a phone the page itself must stay where the person is working.
function showCurrent() {
  const list = $("#rallyList"), li = $("#rallyList .cur");
  if (!li) return;
  const a = li.getBoundingClientRect(), b = list.getBoundingClientRect();
  const ahead = Math.min(3 * a.height, (b.height - a.height) / 2), behind = Math.min(ahead, a.height);  // its neighbours stay in view too
  if (a.top - behind < b.top) list.scrollTop -= b.top - a.top + behind;
  else if (a.bottom + ahead > b.bottom) list.scrollTop += a.bottom + ahead - b.bottom;
}

function renderAiBox(ai, r) {
  const box = $("#aiBox");
  const lineup = S.ai.lineups[String(r.set)];
  const lineupNote = !S.state.lineups[String(r.set)] && !S.sheet.lineups[String(r.set)] && lineup?.confidence === "high" && r.rally === 1 ? t("aiLineupHigh") : "";
  if (S.match.ai_error) {
    box.hidden = false; box.className = "ai-box low";
    return box.replaceChildren(t("aiError", { e: S.match.ai_error }));
  }
  const doubts = aiDoubts(r);
  if (!ai) { box.hidden = !lineupNote; box.className = "ai-box"; return box.replaceChildren(lineupNote); }
  const low = ai.confidence !== "high";
  box.hidden = false;
  box.className = `ai-box${low ? " low" : ""}`;
  const shirt = (n) => (n == null ? "" : ` #${n}`), rec = ai.reception;
  const says = [ai.server != null && playerRole(ai.outcome, actorOf(ai.outcome, r.winner)) !== "serve" ? `${t("f_server")}${shirt(ai.server)}` : null,
    rec && rec.grade !== "error" ? `${t("receivedBy")}${shirt(rec.player)} (${t("g_" + rec.grade)})` : null,
    `${outcomeLabel(ai.outcome, actorOf(ai.outcome, r.winner))}${shirt(ai.player)}`].filter(Boolean).join(" · ");
  box.replaceChildren(
    el("div", {}, el("span", { class: `ai-tag${low ? " low" : ""}` }, "AI"), el("b", {}, says), ` · ${t(low ? "aiCheck" : "aiSure")}`),
    low ? el("ul", {}, ...doubts.map((x) => el("li", {}, el("span", { class: "doubt-field" }, `${t("df_" + x.field)}: `),
      ...x.parts.map((y) => (typeof y === "number" ? moment(y, "▶ ") : y))))) : "",
    ai.details ? el("div", { class: "small" }, t("aiDetails")) : "",
    lineupNote ? el("div", { class: "small" }, lineupNote) : "");
}
// What the AI is not sure about, with the moments of this rally that it names.
function aiDoubts(r) {
  const ai = S.state.rallies[key(r)] ? null : aiFor(r), w = window_(S.idx);
  return (ai?.doubts || []).map((x) => ({ field: x.field, parts: w ? momentsIn(x.note, w.start - 10, w.end + 10) : [x.note] }));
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
  if (!again) { reveal($("#endBlock")); placeNumbers(); }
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
  $("#court").replaceChildren(...order.map((zone) => el("button", {
    class: `cell${zone === 1 && rot?.server ? " srv" : ""}`, "aria-expanded": String(S.zone === zone), title: t("whoStands", { z: zone }),
    onclick: () => { if (!lineupFor(cur().set)) return lineupDialog(); S.zone = S.zone === zone ? null : zone; renderCourt(rot); },
  }, el("small", {}, String(zone)), z ? String(z[zone - 1]) : "·",
    swap && z[zone - 1] === swap.in ? el("small", { class: "swap", title: t("liberoIn", swap) }, `L ↔ ${swap.out}`) : "")));
  $("#rotLabel").textContent = rot?.label || "";
  renderCourtPick(rot);
}
// Who stands in the zone somebody clicked. The order never changes within a set, so one player places all six.
function renderCourtPick(rot) {
  const box = $("#courtPick"), r = cur(), zone = S.zone;
  box.hidden = !zone;
  if (!zone) return;
  const { places } = placesAt(lineupFor(r.set), subsFor(r.set), r.rally), here = rot?.zones[zone - 1];
  box.replaceChildren(el("b", {}, t("whoStands", { z: zone })),
    el("div", { class: "numpad" }, ...places.slice().sort((a, b) => a - b).map((n) => el("button", {
      class: `btn num${n === here ? " on" : ""}`, onclick: () => (n === here ? closeCourtPick() : placePlayer(r, zone, n)),
    }, String(n)))),
    el("div", { class: "muted small" }, t(rot ? "standsFix" : "standsOne")),
    el("div", { class: "row small" }, t("somebodyElse"), el("button", { class: "btn small", onclick: subDialog }, t("sub"))));
  // Under the court, or over it when the window ends there.
  box.style.marginTop = "";
  const b = box.getBoundingClientRect();
  if (b.bottom > innerHeight && $("#court").getBoundingClientRect().top > b.height + 12) box.style.marginTop = `${-($("#court").offsetHeight + b.height + 6)}px`;
}
function closeCourtPick() { S.zone = null; $("#courtPick").hidden = true; for (const x of document.querySelectorAll("#court .cell")) x.setAttribute("aria-expanded", "false"); }
// player null takes the note back.
async function placePlayer(r, zone, player) {
  const i = S.rows.findIndex((x) => key(x) === key(r)), w = i >= 0 ? window_(i) : null, at = now(), seen = w && at != null && at >= w.start && at <= w.end + 5;
  const ev = { type: "rotation", set: r.set, rally: r.rally, zone: player == null ? null : zone, player, video_id: r.video_id, time: seen ? round(at) : null };
  if (await sendEvent(ev)) { (S.state.rotations ||= {})[key(r)] = ev; keepDraft(); loadDraft(); renderAll(); }
}

// "35 to check, 3 to tag", or "all done".
function whatIsLeft(rows) {
  const count = (x) => rows.filter((r) => statusOf(r) === x).length, verify = count("verify"), todo = count("todo");
  return [verify && t("leftVerify", { n: verify }), todo && t("leftTodo", { n: todo })].filter(Boolean).join(", ") || t("leftNone");
}
function renderSetPanel() {
  const r = cur();
  $("#setTabs").replaceChildren(...S.match.sets.map((score, i) => {
    const rows = S.rows.filter((x) => x.set === i + 1), done = rows.length && !rows.some(needsYou);
    return el("button", {
      class: `btn${i + 1 === r.set ? " on" : ""}`, title: rows.length ? `${score.join("–")} · ${whatIsLeft(rows)}` : score.join("–"), disabled: !rows.length,
      onclick: () => { const at = S.rows.findIndex((x) => x.set === i + 1); if (at >= 0) go(at); },
    }, el("span", { class: "word" }, `${t("set")} `), `${i + 1}${done ? " ✓" : ""}`);
  }));
  const v = videoOf(r), box = $("#setYoutube");
  box.hidden = !v?.youtube;
  if (!v?.youtube) return;
  const own = v.youtube.sets?.[String(r.set)], yt = ytFor(v, r.set);
  const state = !yt ? t("ytSkipped") : own?.offset != null ? t("ytOwn", { o: signed(yt.offset) })
    : v.youtube.aligned ? t("ytFromPart", { o: signed(yt.offset) }) : t("ytUnaligned");
  const btn = (label, fn, k, title) => el("button", { class: "btn", title, onclick: (e) => { e.currentTarget.blur(); fn(); } },
    k ? el("span", { class: "kbd" }, k) : null, ` ${label}`);
  box.replaceChildren(el("div", {}, el("span", { class: "muted" }, t("ytSetLabel", { set: r.set })), " ", el("b", {}, state)),
    ...(yt ? [btn(t("setStart"), setStartHere, "Y", t("kY")), btn(t("align"), alignHere, "A", t("alignHow", { set: r.set, rally: r.rally }))] : []),
    btn(t(yt ? "skipSet" : "unskipSet"), toggleSkipSet));
}

// A saved server who cannot have served, now that the score or the rotation says otherwise.
const staleServer = (tag, r, rot) => tag?.server != null && (r.serving === "them" || (rot?.server != null && rot.server !== tag.server));
// A saved ending that cannot be right with the team that, by the corrected score, served.
const staleEnding = (tag, r) => !!tag && r.serving !== "unknown" && (SERVE_ENDINGS.includes(tag.outcome) ? actorOf(tag.outcome, r.winner) !== r.serving
  : tag.outcome === "reception_error" && actorOf(tag.outcome, r.winner) === r.serving);
function renderList() {
  const rots = {}, rotAt = (r) => (rots[r.set] ||= rotationFor(r.set))[r.rally];
  const total = S.rows.length, st = S.rows.map(statusOf), left = S.rows.filter(needsYou).length, set = cur().set;
  $("#progressBar").style.width = `${(100 * (total - left)) / Math.max(1, total)}%`;
  $("#progressText").textContent = `${t("setLeft", { set, left: whatIsLeft(S.rows.filter((r) => r.set === set)) })} · ${t("matchDone", { t: total - left, n: total })}`;
  $("#onlyTabs").replaceChildren(...[[false, t("onlyAll")], [true, `${t("onlyOpen")} ${left}`]].map(([only, label]) => el("button", {
    class: `btn${S.only === only ? " on" : ""}`, "aria-pressed": String(S.only === only), title: only ? t("onlyTip") : null,
    onclick: () => { S.only = only; localStorage.setItem("tagger.only", only ? "1" : ""); renderAll(); },
  }, label)));
  // Timeouts and substitutions stand before the rally they came before.
  const events = [...subsFor(set).map((x) => ({ ...x, text: `⇄ ${t("subLine", x)}`, bucket: x.source === "sheet" ? null : "subs" })),
    ...Object.values(S.state.timeouts).map((x) => ({ ...x, text: `⏸ ${t("timeoutBy", { team: t(x.team) })}`, bucket: "timeouts" })),
    ...Object.values(S.state.rotations || {}).filter((x) => x.player != null).map((x) => ({ ...x, before_rally: x.rally, text: `⟳ ${t("rotationSeen", x)}`, bucket: "rotations" })),
    ...S.rows.filter((r) => r.winner !== r.log.winner).map((r) => ({ set: r.set, rally: r.rally, before_rally: r.rally, text: `⚑ ${t("winnerFixed", { n: r.rally, who: t(r.winner) })}`, bucket: "winners" }))]
    .filter((x) => x.set === set).sort((a, b) => a.before_rally - b.before_rally);
  const eventLine = (x) => el("li", { class: "ev" }, x.text,
    x.bucket ? el("button", { title: t("removeRow"), "aria-label": t("removeRow"), onclick: () => (x.bucket === "winners" ? setWinner(x, null) : x.bucket === "rotations" ? placePlayer(x, null, null) : removeEvent(x.id, x.bucket)) }, "×") : null);
  const items = [];
  S.rows.forEach((r, i) => {
    const s = st[i], tag = S.state.rallies[key(r)] || aiFor(r), prev = S.rows[i - 1];
    if (prev?.set === set && r.set !== set) for (const x of events.splice(0)) if (!S.only) items.push(eventLine(x));
    if (S.only && !needsYou(r) && i !== S.idx && !S.unsaved[key(r)]) {
      while (r.set === set && events[0]?.before_rally <= r.rally) events.shift();  // it belongs to a rally that is not shown
      return;
    }
    if (r.set === set) while (events[0]?.before_rally <= r.rally) items.push(eventLine(events.shift()));
    const gap = prev && prev.set === r.set && prev.rally !== r.rally - 1;
    const what = tag ? `${outcomeLabel(tag.outcome, actorOf(tag.outcome, r.winner))}${tag.player != null ? ` #${tag.player}` : ""}` : "";
    const old = s === "todo" && r.outcome !== "unknown" && !S.blind;  // published, but nobody has checked it here
    const [mark, cls, title] = s === "verify" ? ["?", "verify", "lgVerify"] : s === "todo" ? [old ? "•" : "", old ? "old" : "todo", "lgTodo"]
      : staleEnding(S.state.rallies[key(r)], r) ? ["✓ !", "unsure", "staleEndTip"] : staleServer(S.state.rallies[key(r)], r, rotAt(r)) ? ["✓ !", "unsure", "staleTip"] : tag.unsure ? ["✓ ?", "unsure", "unsure"] : ["✓", "done", s === "ai" ? "lgAi" : "lgHuman"];
    items.push(el("li", { "data-i": i, class: `${i === S.idx ? "cur" : ""}${gap ? " gap" : ""}`, title: gap ? t("gap") : "", onclick: () => go(i) },
      el("span", { class: "muted" }, `${r.set}.${r.rally}`),
      el("span", { class: `w-${r.winner}` }, `${r.score_us_after}–${r.score_them_after}`),
      el("span", { class: "small" }, S.unsaved[key(r)] ? el("b", { class: "unsaved" }, `✎ ${t("notSaved")} `) : "",
        s === "ai" || s === "verify" ? el("span", { class: `ai-tag${s === "verify" ? " low" : ""}` }, "AI") : "", what),
      el("span", { class: `st ${cls}`, title: t(title) }, mark)));
  });
  $("#rallyList").replaceChildren(...items, ...(S.only ? [] : events.map(eventLine)));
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

// Our usual setter and libero, filled in when they are on the match roster.
const USUAL = { setter: 243, libero: 200 };
function lineupDialog() {
  const r = cur();
  const told = S.state.lineups[String(r.set)] || S.sheet.lineups[String(r.set)];
  const ai = told ? null : S.ai.lineups[String(r.set)];
  const old = told || ai;
  const first = S.rows.find((x) => x.set === r.set && x.rally === 1);
  const at = round(now() ?? 0);
  const doubted = new Set(ai?.confidence === "low" ? ai.doubts.map((x) => x.field) : []);
  const mark = (input, field) => { if (doubted.has(field)) input.classList.add("doubt"); return input; };
  const usual = (role) => (S.match.roster?.numbers.includes(USUAL[role]) ? USUAL[role] : null);
  const zone = [1, 2, 3, 4, 5, 6].map((z) => mark(shirtInput(`z${z}`, old?.zones[z - 1]), "zones"));
  const setter = mark(shirtInput("setter", told || (ai && !ai.zones.includes(usual("setter"))) ? old.setter : usual("setter") ?? ai?.setter), "setter");
  const libero = shirtInput("libero", told ? told.libero : ai?.libero ?? usual("libero"), false);
  const liberoFor = shirtInput("libero_for", old?.libero_for, false);
  const firstServe = el("select", { name: "first_server" }, ...["us", "them"].map((s) => el("option", {
    value: s, selected: (old?.first_server || (first?.serving !== "unknown" ? first?.serving : "us")) === s,
  }, t(s))));
  let byHand = old?.libero_for != null;  // somebody chose whom the libero replaces: keep it while it is possible
  const follow = (changed) => {
    const zones = zone.map((x) => num(x.value));
    if (changed !== setter) {
      if (!zones.includes(null) && !zones.includes(num(setter.value))) setter.value = "";
      if (!setter.value && zones.includes(usual("setter"))) setter.value = usual("setter");
    }
    if (zones.includes(num(libero.value))) libero.value = "";
    if (changed === liberoFor) byHand = true;
    if (!libero.value || (liberoFor.value && !zones.includes(num(liberoFor.value)))) byHand = false;
    if (!byHand) liberoFor.value = (libero.value && middleInBack(zones, num(setter.value), firstServe.value)) || "";
  };
  for (const x of [...zone, setter, libero, liberoFor, firstServe]) x.addEventListener("change", () => follow(x));
  if (!told) follow();
  const zoneCell = (z) => el("label", {}, `${t("zone")} ${z}`, zone[z - 1]);
  const remove = async () => {
    $("#dlg").close();
    if (S.match.sheet_from_tags?.includes(String(r.set))) {  // the stored sheet holds this line-up: it was sent from here
      delete S.sheet.lineups[String(r.set)];
      for (const [id, x] of Object.entries(S.sheet.subs)) if (x.set === r.set) delete S.sheet.subs[id];
    }
    await removeEvent(`lineup:${r.set}`, "lineups", String(r.set));
  };
  dialog(`${t("lineupTitle")} ${r.set}`, [
    first ? "" : el("p", { class: "muted small" }, t("sixLate", { n: S.rows.find((x) => x.set === r.set).rally })),
    ...(ai ? [el("div", { class: `ai-box${ai.confidence === "high" ? "" : " low"}` },
      el("span", { class: `ai-tag${ai.confidence === "high" ? "" : " low"}` }, "AI"),
      ai.confidence === "high" ? t("aiLineupHigh") : doubtsText(ai.doubts))] : []),
    el("div", { class: "zones" }, ...[4, 3, 2, 5, 6, 1].map(zoneCell)),
    el("div", { class: "row" }, `${t("setter")}:`, setter),
    el("div", { class: "row" }, `${t("libero")}:`, libero, t("liberoFor"), liberoFor),
    el("div", { class: "row" }, `${t("firstServe")}:`, firstServe),
    first && first.logged !== "unknown" ? el("p", { class: "muted small" }, t("serveLogged", { who: t(first.logged) })) : "",
    el("div", { class: "row muted small" }, `${t("atTime")}: ${fmt(old?.time ?? at)} (${r.video_id})`),
    S.state.lineups[String(r.set)] ? el("button", { class: "btn small", type: "button", onclick: remove }, t("removeSix")) : "",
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
// The scoreboard gave the point to the wrong team.
function winnerDialog() {
  const r = cur(), other = r.winner === "us" ? "them" : "us";
  dialog(t("winnerTitle", { set: r.set, rally: r.rally }), [
    el("p", {}, t("winnerAsk", { was: t(r.winner), who: t(other) })), el("p", { class: "muted small" }, t("winnerHow")),
  ], () => setWinner(r, other === r.log.winner ? null : other));
}
async function setWinner({ set, rally }, winner) {
  const k = `${set}:${rally}`;
  if (!await sendEvent({ type: "winner", set, rally, winner })) return;
  keepDraft();
  (S.state.winners ||= {})[k] = { set, rally, winner };
  delete S.state.rallies[k]; delete S.unsaved[k];  // how it ended was said about a point for the other team
  if (S.undo?.k === k) S.undo = null;
  loadDraft(); renderAll();
}
// Who plays where in this set. Only what a person changed is saved; the rest follows the starting six.
function positionsDialog() {
  const set = cur().set, lineup = lineupFor(set), sets = S.match.sets.map((_, i) => i + 1);
  const now_ = positionsBySet(sets.map(lineupFor).filter(Boolean), sets.flatMap(subsFor), S.state.positions, S.state.set_positions)[set] || {};
  const numbers = [...new Set([...(lineup ? playersOf(lineup, subsFor(set)) : []), ...Object.keys(now_).map(Number)])].sort((a, b) => a - b);
  dialog(t("positionsTitle", { set }), [
    el("p", { class: "muted small" }, t(lineup ? "positionsHint" : "positionsNeedSix")),
    el("div", { class: "positions" }, ...numbers.map((n) => el("label", {}, el("b", {}, `#${n}`),
      el("select", { name: `p${n}` }, now_[n] ? null : el("option", { value: "" }, "–"),
        ...POSITIONS.map((x) => el("option", { value: x, selected: now_[n] === x }, t("po_" + x))))))),
  ], async (f) => {
    const positions = Object.fromEntries(numbers.map((n) => [String(n), f.get(`p${n}`)]).filter(([n, v]) => v && v !== now_[n]));
    if (!Object.keys(positions).length) return;
    if (await sendEvent({ type: "positions", set, positions })) Object.assign((S.state.set_positions ||= {})[set] ||= {}, positions);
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
async function removeEvent(id, bucket, at = id) {
  if (await sendEvent({ type: "remove", id })) { delete S.state[bucket][at]; keepDraft(); loadDraft(); renderAll(); }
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
    await api("/api/publish", { by: S.by, match_id: S.match?.match_id });
  } catch (e) {
    btn.disabled = false;
    return showPublish({ state: "failed", error: e.message, kind: e.status === 409 ? "busy" : null });
  }
  pollPublish();
}
async function pollPublish() {
  let st;
  try { st = await api("/api/publish"); } catch (e) { st = { state: "failed", error: e.message }; }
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
    const skipped = st.skipped?.length ? ` ${t("publishSkipped")} ${st.skipped.join("; ")}` : "";
    const said = st.changed === false ? t("publishNoChange")
      : st.matches.length ? t("publishDone", { m: st.matches.join("; ") }) : t("publishUpdated");
    // A match that could not be sent doesn't hold back the others.
    const failed = st.failed.map((m) => m.kind === "tags"
      ? el("p", { class: "err" }, t("publishFix", { e: `${m.title}: ${m.error}` }))
      : el("div", { class: "err" }, t("publishLeftOut", { m: m.title, who: S.config.contact || t("publishWho") }),
        el("details", {}, el("summary", {}, t("publishDetails")), el("p", {}, m.error))));
    box.replaceChildren(said, " ", link ?? "", skipped, ...failed);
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
  if (e.shiftKey && e.code === "KeyK" && canHaveEarlier()) { addAttack(likelySide() === "us" ? "them" : "us"); return true; }
  if (e.shiftKey) return false;
  switch (e.code) {
    case "KeyF": if ($("#serveRow").hidden) return false; x.serve.type = cycle(SERVE_TYPES, x.serve.type); break;
    case "KeyM": {
      const a = d.outcome === "serve_error" ? x.serve : d.outcome === "attack_error" ? attackAt("end") : null;
      if (!a) return false;
      a.miss = cycle(MISSES, a.miss); break;
    }
    case "KeyK": if (!canHaveEarlier()) return false; addAttack(); return true;
    case "KeyO": if ($("#allRow").hidden) return false; x.all_attacks = !x.all_attacks; break;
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
    case "Escape": closeCourtPick(); if (S.open) { S.open = null; renderRally(); } break;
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
      if (r.serving === "us" && !$("#receptionRow").hidden) { d.details.received = cycle(RECEIVED, d.details.received); askReturned(); renderRally(); }
      if (r.serving !== "them" || !targetsFor(r, d).includes("receiver")) break;  // no grade to give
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
    case "Delete": if (!canUndo()) clearRally(); break;
    case "l": case "L": lineupDialog(); break;
    case "p": case "P": positionsDialog(); break;
    case "b": case "B": subDialog(); break;
    case "t": case "T": timeoutDialog(); break;
    case "[": setRate(-1); break;
    case "]": setRate(1); break;
    case "?": $("#help").showModal(); break;
    default: return;
  }
}

/* ---------------- menus ---------------- */
// One menu at a time. A choice closes it. "Sync" stays open while somebody moves the video, which it needs.
function closeMenus(e) {
  for (const menu of document.querySelectorAll(".menu[open]")) {
    if (menu.querySelector("summary").contains(e.target)) continue;
    if (menu.id === "syncMenu" ? !e.target.closest(".watch") : !menu.contains(e.target) || e.target.closest("button")) menu.open = false;
  }
  e.target.closest("summary")?.blur();  // keys stay with the page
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
  $("#blindBtn").onclick = $("#blindState").onclick = (e) => {
    e.currentTarget.blur();
    setBlind(!S.blind);
    if (S.match) { keepDraft(); loadDraft(); renderAll(); }
  };
  document.addEventListener("click", closeMenus);
  applyLang();
  S.config = await api("/api/config");
  if (S.config.tutorial) Object.assign($("#tutorialLink"), { href: S.config.tutorial, hidden: false });
  if (S.config.publish) {
    $("#publishBtn").hidden = false;
    $("#publishBtn").onclick = (e) => { e.currentTarget.blur(); publishNow(); };
    pollPublish();  // show the last result, or follow a job already running
  }
  const id = new URLSearchParams(location.search).get("m");
  if (!id) return showPicker();
  S.match = await api(`/api/match/${id}`);
  if (S.config.user) S.by = S.config.user;
  renderInitials();
  S.state = S.match.state;
  setBlind(S.blind);  // now that the match and its AI tags are loaded
  S.sheet = S.match.sheet || { lineups: {}, subs: {} };
  S.rows = S.match.rows.map((r) => ({ ...r, set: Number(r.set), rally: Number(r.rally), logged: r.serving, log: r }));
  S.players = { file: filePlayer($("#video")), youtube: youtubePlayer($("#ytWrap")) };
  $("#source").onchange = (e) => { localStorage.setItem("tagger.source", e.target.value); e.target.blur(); playRally(); };
  $("#ytShield").onclick = togglePlay;
  $("#clearBtn").onclick = (e) => { e.currentTarget.blur(); if (canUndo()) undoClear(); else clearRally(); };
  $("#byBtn").onclick = () => { askInitials(); renderInitials(); };
  $("#app").hidden = false;
  $("#compileBtn").hidden = false;
  $("#compileBtn").onclick = compileNow;
  $("#matchTitle").textContent = `${S.match.date} · ${S.match.opponent} · ${S.match.sets.map((s) => s.join("–")).join(", ")}`;
  document.addEventListener("keydown", onKey);
  document.addEventListener("click", closeNumbers, true);
  document.addEventListener("click", (e) => { if (S.zone && !e.target.closest("#courtPick, #court, .watch, dialog")) closeCourtPick(); }, true);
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
    save: () => saveRally(true),
    lineup: lineupDialog, sub: subDialog, timeout: timeoutDialog, positions: positionsDialog,
  })[b.dataset.act]?.()));
  $("#autoStop").onchange = (e) => e.target.blur();
  $("#unsure").onchange = (e) => { S.draft.unsure = e.target.checked; e.target.blur(); renderRally(); };
  $("#allAttacks").onchange = (e) => { S.draft.details.all_attacks = e.target.checked || undefined; e.target.blur(); renderRally(); };
  $("#fields").addEventListener("scroll", placeNumbers);
  lineDrag($("#line"));
  new ResizeObserver(showCurrent).observe($("#rallyList"));
  setInterval(tick, 100);
  // The whole recording, in "Sync": to find a set when the video is not aligned yet.
  const bar = $("#seek");
  bar.addEventListener("input", () => { S.seeking = true; $("#clock").textContent = fmt(Number(bar.value)); });
  bar.addEventListener("change", () => {
    S.seeking = false; bar.blur();
    seekTo(Number(bar.value));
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
