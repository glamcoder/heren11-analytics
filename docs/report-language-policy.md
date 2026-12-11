# Report language and accessibility / Язык и понятность отчётов

Owner requirement, 11 December 2026. Applies prospectively to new weekly championship intelligence, pre-game briefings, post-match reviews, coaching recommendations and their public website and delivery summaries. Preserve historical archives; no automatic translation/backfill or schema migration of previous editions.

## Audience and writing

HS11 is an amateur volleyball team, not a professional team. Team members are native Russian speakers. Keep the full analytical depth and evidence quality, but make results understandable without specialist scouting vocabulary, statistics training or professional coaching experience.

- Start with the finding and practical implication. Use short sentences, ordinary volleyball language and explain unfamiliar concepts the first time they appear. Prefer «выиграли 12 из 20 очков на приёме (60%)» to unexplained percentages or jargon. Show counts and denominators; do not hide uncertainty or sample limitations in either language.
- Recommendations should be realistic for amateur players, limited training time and available lineup; prioritize a few specific actions, measurable objectives and simple in-match decision triggers. Avoid assuming professional-level technical execution, equipment or staffing.
- Use charts, court diagrams and clear before/after score examples when they genuinely help. Explain what to do with a metric, not just what it is. Use the team's actual rotation numbers from [HS11 rotation reference](hs11-rotation-reference.md).

## English and Russian — equivalent content

New reports must make the **same substantive information** available in English and Russian: conclusions, full analysis, tables, chart titles/labels/legends and accessible descriptions, tactical advice, objectives, caveats, source labels and navigation. A Russian executive summary alone does not satisfy the requirement. Use idiomatic Russian volleyball vocabulary, not literal jargon translations. Keep official team names, shirt numbers (only if separately authorized), source IDs, numerical values, cutoffs and evidence references consistent across languages. English remains available.

Maintain the existing archive structure: one authoritative self-contained report.html and one equivalent report.md per edition, shared metrics.json and metadata.json. Use a language switch with accessible controls and a readable no-JavaScript fallback, or clear English/Russian sections; do not require external translation services or assets. Mark language with HTML lang attributes, make each language readable on mobile, and ensure static charts or equivalent data descriptions are available in both. Avoid duplicate independent computations: both languages share the same verified data. The short delivery summary / Telegram-ready caption should be available in both languages; no automatic posting. Follow the established web-only rule.

Check EN/RU content parity, facts, denominators, limitations, and tactical recommendations before finalizing. Browser QA (where available) includes both language views and keyboard navigation. If translation or verification is incomplete, disclose it and do not call the report fully bilingual. No change to public player-data permissions.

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
