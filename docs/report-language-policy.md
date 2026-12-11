# Report language and accessibility / Язык и понятность отчётов

Owner requirement, 11 December 2026. Applies prospectively to new weekly championship intelligence, pre-game briefings, post-match reviews, coaching recommendations and their public website and delivery summaries. Preserve historical archives; no automatic translation/backfill or schema migration of previous editions.

## Audience and writing

HS11 is an amateur volleyball team, not a professional team. Team members are native Russian speakers. Keep the full analytical depth and evidence quality, but make results understandable without specialist scouting vocabulary, statistics training or professional coaching experience.

- Start with the finding and practical implication. Use short sentences, ordinary volleyball language and explain unfamiliar concepts the first time they appear. Prefer «выиграли 12 из 20 очков на приёме (60%)» to unexplained percentages or jargon. Show counts and denominators; do not hide uncertainty or sample limitations in either language.
- Recommendations should be realistic for amateur players, limited training time and available lineup; prioritize a few specific actions, measurable objectives and simple in-match decision triggers. Avoid assuming professional-level technical execution, equipment or staffing.
- Use charts, court diagrams and clear before/after score examples when they genuinely help. Explain what to do with a metric, not just what it is. Use the team's actual rotation numbers from [HS11 rotation reference](hs11-rotation-reference.md).

## English and Russian — equivalent content

New reports must make the **same substantive information** available in English and Russian: conclusions, full analysis, tables, chart titles/labels/legends and accessible descriptions, tactical advice, objectives, caveats, source labels and navigation. A Russian executive summary alone does not satisfy the requirement. Use idiomatic Russian volleyball vocabulary, not literal jargon translations. Keep official team names, shirt numbers (only if separately authorized), source IDs, numerical values, cutoffs and evidence references consistent across languages. English remains available.

## Presentation and archive

Maintain the existing archive structure: one authoritative self-contained report.html and one equivalent report.md per edition, shared metrics.json and metadata.json. The owner selected a **single HTML page with an EN/RU language toggle and shared visualizations** on 11 December 2026. Sequential duplicate translations are not the standard interactive HTML presentation; they are the readable no-JavaScript fallback and the Markdown format.

- Default to Russian on first visit. A valid explicit URL parameter (`?lang=ru` or `?lang=en`) takes precedence over a previously saved preference, which takes precedence over the Russian default. Remember an explicit language choice across reports using browser localStorage where available; handle unavailable or denied storage without breaking the report.
- Place accessible, keyboard-operable EN/RU controls in the report header, expose the selected state, update the document language and mark language-specific content appropriately. Preserve the current section/reading position when switching; keep focus and navigation usable. Translate report navigation, chart labels, legends, tooltips, interactive readouts, accessible descriptions, tactical advice and limitations, not just paragraphs.
- Share chart geometry, tables, layout, data and verified numerical values wherever practical. Render both narratives from the same evidence; do not perform independent calculations for each language. Make longer Russian labels and text fit without clipping or page overflow. Both languages must be readable without JavaScript (e.g. progressive enhancement of paired language content with labelled language sections and equivalent chart data descriptions).
- Markdown contains two complete, clearly labelled language versions sequentially. The short delivery summary / Telegram-ready caption is available in both languages; no automatic posting. No external scripts, translation services, or assets. Follow the established web-only rule.
- Implement the language control and shared rendering/localization helpers once in the reusable report kit, not as a new custom mechanism for every report. The shared toggle becomes mandatory for new HTML editions once that implementation and the language-aware Pages navigation are merged and verified. Until then, authors must still deliver equivalent EN/RU content; an accessible self-contained hand-authored toggle is permitted as an interim solution if verified. If that cannot be delivered reliably, use clearly labelled sequential bilingual sections as a temporary fallback, disclose the missing toggle, and do not describe the edition as satisfying the final interactive UX. Do not delay a useful report solely for the shared renderer. Keep authoring flexible and avoid a mandatory rigid report template. The presentation change does not require separate URLs/archives, new metrics or metadata schemas, or a redesigned finalizer/Pages pipeline. Existing historical editions remain unchanged.
- Published navigation includes markup injected by `scripts/build_site.py` after archive verification. The engineering follow-up to PR #40 must localize those labels and accessible names consistently with the active report language, mark any untranslated content with its actual `lang`, and preserve legacy report navigation. Until that follow-up ships, disclose the injected-navigation limitation rather than claim complete interface localization. Check the deployed copy, not only the archived HTML.

Implementation status: the reusable toggle (`report_kit.Doc(..., bilingual=True)`, `add_bilingual`, `bi_section`, `bi`, `i18n_text`) and the language-aware Pages navigation (`scripts/build_site.py`) are implemented; injected navigation is always language-tagged (explicit `lang="en"` unless it follows the bilingual toggle); see [report kit](report-kit.md#bilingual-enru-pages).

## Acceptance and QA

Check EN/RU content parity, facts, denominators, limitations, and tactical recommendations before finalizing. For the reusable toggle, test first-visit Russian default, URL override in both directions, saved preference across reports, invalid URL value, unavailable storage, switching without losing the current section, keyboard/focus and selected-state accessibility, document/content language, translated chart/readout labels, and readable no-JavaScript fallback. Check both languages at existing mobile and desktop widths with actual browser QA where available; disclose limitations otherwise. Verify the archive with existing finalization and site-build checks. Verify language switching and language attributes in the Pages-transformed/deployed copy, including injected navigation and accessible labels; archive-only QA cannot establish published interface parity. If translation or verification is incomplete, disclose it and do not call the report fully bilingual. No change to public player-data permissions.


## Preferred terminology

| English | Русский | Plain explanation |
|---|---|---|
| Rotation R1–R6 | Расстановка №1–6 | Team service-order formation, not court zone / расстановка по порядку переходов, не номер зоны |
| Side-out | Выигрыш очка на приёме | Points won while receiving serve / очки, выигранные на приёме подачи соперника |
| Break-point | Выигрыш очка на своей подаче | Points won while serving / очки, выигранные на своей подаче |
| First-ball side-out | Съём с первой атаки | Score directly from the first attack after reception / выигрыш очка первой атакой после приёма |
| Serve reception | Приём подачи | Receiving the opponent's serve / приём подачи соперника |
| Transition | Доигровка | Play after the receiving team's first attack / игра после первой атаки принимающей команды |
| Attack efficiency | Эффективность атаки | Explain the exact metric definition and denominator; distinguish from kill rate / пояснять формулу, не путать с долей результативных атак |
| Scoring run | Серия выигранных очков | Consecutive points / несколько выигранных очков подряд |
| Lineup / substitution | Состав / замена | Players on court and changes / игроки на площадке и их замены |
| Setter / opposite | Связующий / диагональный | Use role names familiar to the team |
| Outside hitter / middle blocker / libero | Доигровщик / центральный блокирующий / либеро | Use role names familiar to the team |

Example:
- EN: In rotation 3, we won 4 of 10 receiving points. Practise reception and the first attack in this formation. Ten points are too few to establish a persistent weakness.
- RU: В третьей расстановке мы выиграли 4 из 10 очков на приёме. Стоит отработать приём и первую атаку в этой расстановке. Десяти розыгрышей недостаточно, чтобы считать это устойчивой слабостью.

The example is illustrative, not HS11 match evidence. Statistical and evidence requirements in the briefing and recording contracts remain unchanged.
